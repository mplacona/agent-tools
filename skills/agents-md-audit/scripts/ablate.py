#!/usr/bin/env python3
"""Test whether instruction text changes what a coding agent does. Stdlib only.

  ablate.py plan .agents-audit/eval.json          show the grid, test the checks, lock the plan (no agent runs)
  ablate.py run  .agents-audit/eval.json --yes    run the agents (spends money or quota)
  ablate.py report .agents-audit/eval.json        print the scorecard and the decision again

Each run gets a fresh copy of the committed repo with no git history, so an agent
can't read the old instructions or the checks. See references/ablation.md.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

GIT = ["git", "-c", "user.name=ablate", "-c", "user.email=ablate@example.invalid", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


class Eval:
    def __init__(self, path: str):
        self.file = Path(path).resolve()
        self.dir = self.file.parent
        c = json.loads(self.file.read_text())
        self.repo = (self.dir / c.get("repo", "..")).resolve()
        self.agent = c.get("agent", "claude")
        self.model = c.get("model")
        self.reps = int(c.get("runs", 3))
        self.margin = float(c.get("margin", 10))
        self.budget = float(c.get("max_usd_per_run", 2))
        self.timeout = int(c.get("timeout_seconds", 900))
        self.setup = c.get("setup")
        self.domains = c.get("allowed_domains", [])
        self.remove = c.get("instruction_files", ["AGENTS.md", "CLAUDE.md"])
        self.conditions = {k: (self.dir / v).resolve() for k, v in c["conditions"].items()}
        self.tasks = c["tasks"]
        self.out = self.dir / "results"
        if self.agent not in ("claude", "codex"):
            sys.exit(f"agent must be claude or codex, not {self.agent!r}")
        if len(self.conditions) < 2:
            sys.exit("need at least two conditions to compare")
        for k, d in self.conditions.items():
            if not d.is_dir():
                sys.exit(f"condition {k}: {d} is not a folder")
        for t in self.tasks:
            if not t.get("checks"):
                sys.exit(f"task {t.get('id')}: needs at least one check")

    def size(self, cond: str) -> int:
        return sum(p.stat().st_size for p in self.conditions[cond].rglob("*") if p.is_file())

    def fingerprint(self) -> str:
        """Hash of everything that decides the result: config, conditions, checks and the commit under test."""
        h = hashlib.sha256()
        for p in sorted(self.dir.rglob("*")):
            if p.is_file() and self.out not in p.parents and "__pycache__" not in p.parts:
                h.update(p.relative_to(self.dir).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
        h.update(subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, check=True).stdout)
        return h.hexdigest()


def sh(cmd, cwd, timeout=300, env=None):
    return subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout, env=env)


def workspace(ev: Eval, cond: str, tmp: Path) -> Path:
    """Committed files only, instructions swapped, history dropped."""
    ws = tmp / "repo"
    ws.mkdir()
    top = Path(sh(["git", "rev-parse", "--show-toplevel"], ev.repo).stdout.strip()).resolve()
    tree = "HEAD" if top == ev.repo else f"HEAD:{ev.repo.relative_to(top).as_posix()}"
    tar = tmp / "repo.tar"
    if subprocess.run(["git", "archive", "-o", str(tar), tree], cwd=top, capture_output=True).returncode:
        sys.exit(f"{ev.repo} isn't committed yet. Runs use the code at HEAD, so commit it and plan again.")
    with tarfile.open(tar) as t:
        t.extractall(ws, filter="data")
    tar.unlink()
    shutil.rmtree(ws / ev.dir.name, ignore_errors=True) if ev.dir.parent == ev.repo else None
    for name in ev.remove:
        p = ws / name
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)
    shutil.copytree(ev.conditions[cond], ws, dirs_exist_ok=True)
    if ev.setup:
        r = sh(ev.setup, ws, 900)
        if r.returncode:
            raise RuntimeError(f"setup failed: {r.stderr[-400:]}")
    for c in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "--allow-empty", "-m", "Start"]):
        subprocess.run([*GIT, *c], cwd=ws, check=True, capture_output=True)
    return ws


def agent_cmd(ev: Eval, prompt: str) -> list[str]:
    if ev.agent == "codex":
        return ["codex", "exec", "--sandbox", "workspace-write", "--skip-git-repo-check", *(["-m", ev.model] if ev.model else []), prompt]
    settings = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False,
                            "network": {"allowedDomains": ev.domains, "allowLocalBinding": True}}}
    return ["claude", "-p", prompt, "--output-format", "json", "--no-session-persistence", "--permission-mode", "acceptEdits",
            "--setting-sources", "project", "--strict-mcp-config", "--disallowedTools", "WebFetch,WebSearch",
            "--settings", json.dumps(settings), "--max-budget-usd", str(ev.budget), *(["--model", ev.model] if ev.model else [])]


def grade(ev: Eval, task: dict, ws: Path) -> dict[str, bool]:
    env = {**os.environ, "EVAL_DIR": str(ev.dir), "PYTHONDONTWRITEBYTECODE": "1"}
    out = {}
    for c in task["checks"]:
        try:
            out[c["name"]] = sh(c["run"], ws, 300, env).returncode == 0
        except subprocess.TimeoutExpired:
            out[c["name"]] = False
    return out


def points(task: dict, passed: dict[str, bool]) -> float:
    total = sum(c.get("points", 1) for c in task["checks"])
    return 100 * sum(c.get("points", 1) for c in task["checks"] if passed[c["name"]]) / total


def one(ev: Eval, cond: str, task: dict, rep: int) -> dict:
    row = {"condition": cond, "task": task["id"], "run": rep, "void": None, "usd": None}
    with tempfile.TemporaryDirectory(prefix="ablate-") as td:
        try:
            ws = workspace(ev, cond, Path(td))
            env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_") and k != "CLAUDECODE"}
            env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
            t0 = time.time()
            p = subprocess.run(agent_cmd(ev, task["prompt"]), cwd=ws, env=env, capture_output=True, text=True, timeout=ev.timeout, stdin=subprocess.DEVNULL)
            row["seconds"] = round(time.time() - t0)
            if ev.agent == "claude":
                try:
                    res = json.loads(p.stdout)
                    row["usd"] = res.get("total_cost_usd")
                    if res.get("is_error"):
                        row["void"] = f"agent error: {str(res.get('result') or res.get('subtype'))[:200]}"
                except json.JSONDecodeError:
                    row["void"] = f"no result: {(p.stderr or p.stdout)[-200:]}"
            if p.returncode and not row["void"]:
                row["void"] = f"exit {p.returncode}: {p.stderr[-200:]}"
            if not row["void"]:
                row["checks"] = grade(ev, task, ws)
                row["score"] = points(task, row["checks"])
                subprocess.run([*GIT, "add", "-A"], cwd=ws, capture_output=True)
                diff = sh([*GIT, "diff", "--cached", "HEAD"], ws).stdout
                (ev.out / "diffs").mkdir(parents=True, exist_ok=True)
                (ev.out / "diffs" / f"{task['id']}-{cond}-{rep}.diff").write_text(diff)
        except subprocess.TimeoutExpired:
            row["void"] = f"timed out after {ev.timeout}s"
        except (RuntimeError, OSError, subprocess.CalledProcessError) as e:
            row["void"] = f"harness: {e}"
    return row


def decide(ev: Eval, rows: list[dict]) -> dict:
    """Start from the smallest text. A bigger one wins only by beating the current pick by the margin."""
    if any(r["void"] for r in rows) or len(rows) != len(ev.conditions) * len(ev.tasks) * ev.reps:
        return {"keep": None, "scores": {}}
    scores = {c: statistics.mean(statistics.median(r["score"] for r in rows if r["condition"] == c and r["task"] == t["id"]) for t in ev.tasks)
              for c in ev.conditions}
    order = sorted(ev.conditions, key=ev.size)
    keep = order[0]
    for c in order[1:]:
        if scores[c] >= scores[keep] + ev.margin:
            keep = c
    return {"keep": keep, "scores": scores}


def report(ev: Eval, rows: list[dict]) -> str:
    d = decide(ev, rows)
    out = ["| Condition | Bytes | " + " | ".join(t["id"] for t in ev.tasks) + " | Score |", "|---|---|" + "---|" * (len(ev.tasks) + 1)]
    for c in sorted(ev.conditions, key=ev.size, reverse=True):
        cells = [", ".join("void" if r["void"] else f"{r['score']:.0f}" for r in sorted(rows, key=lambda r: r["run"]) if r["condition"] == c and r["task"] == t["id"]) for t in ev.tasks]
        out.append(f"| {c} | {ev.size(c):,} | " + " | ".join(cells) + f" | {d['scores'][c]:.0f} |" if d["scores"] else f"| {c} | {ev.size(c):,} | " + " | ".join(cells) + " | n/a |")
    if ev.reps and not d["keep"]:
        out.append("\nNo decision: some runs are void or missing. Fix the cause and run again. A void run is not a zero.")
        out += [f"- {r['task']} / {r['condition']} / run {r['run']}: {r['void']}" for r in rows if r["void"]]
    else:
        out.append(f"\nKeep **{d['keep']}**. Rule: larger text stays only if it scores at least {ev.margin:g} points more out of 100.")
        lost = sorted({(r["task"], n, r["condition"]) for r in rows for n, ok in r["checks"].items() if not ok})
        for t, n, c in lost:
            sel = [r["checks"][n] for r in rows if r["task"] == t and r["condition"] == c]
            out.append(f"- {t} / {n}: {c} passed {sum(sel)} of {len(sel)}")
    usd = [r["usd"] for r in rows if r["usd"] is not None]
    out.append(f"\n{len(rows)} agent runs" + (f", ${sum(usd):.2f} as reported by the agent." if usd else "."))
    out.append(f"{ev.reps} run{'' if ev.reps == 1 else 's'} per cell can show large effects only. The result covers these tasks and this model.")
    return "\n".join(out)


def plan(ev: Eval) -> int:
    n = len(ev.conditions) * len(ev.tasks) * ev.reps
    print(f"{len(ev.conditions)} conditions x {len(ev.tasks)} tasks x {ev.reps} runs = {n} agent runs ({ev.agent}, {ev.model or 'default model'})")
    print(f"Spend cap: ${n * ev.budget:.2f}" if ev.agent == "claude" else "Spend cap: none available for codex")
    dirty = sh(["git", "status", "--porcelain", "--", "."], ev.repo).stdout.strip()
    if dirty:
        print("Note: uncommitted changes are not part of the test. Only HEAD is.")
    for c in sorted(ev.conditions, key=ev.size):
        print(f"  {c}: {ev.size(c):,} bytes")
    ok = True
    first = min(ev.conditions, key=ev.size)
    for t in ev.tasks:
        with tempfile.TemporaryDirectory(prefix="ablate-") as td:
            before = grade(ev, t, workspace(ev, first, Path(td)))
        already = [k for k, v in before.items() if v]
        print(f"Task {t['id']}: {len(before) - len(already)} of {len(before)} checks fail on the untouched repo" + (f" (already passing: {', '.join(already)})" if already else ""))
        if len(already) == len(before):
            print("  Every check passes before the agent starts, so this task measures nothing.")
            ok = False
    if not ok:
        return 1
    ev.out.mkdir(exist_ok=True)
    (ev.out / "plan.lock").write_text(ev.fingerprint())
    print("Plan locked. Changing the config, conditions, checks or commit means planning again.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["plan", "run", "report"])
    ap.add_argument("config")
    ap.add_argument("--yes", action="store_true", help="confirm the spend")
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    ev = Eval(a.config)
    if a.cmd == "plan":
        return plan(ev)
    saved = ev.out / "runs.json"
    if a.cmd == "report":
        if not saved.is_file():
            sys.exit("no results yet")
        print(report(ev, json.loads(saved.read_text())))
        return 0
    lock = ev.out / "plan.lock"
    if not lock.is_file() or lock.read_text() != ev.fingerprint():
        sys.exit("No matching locked plan. Run `plan` first, so the rule is fixed before the results are in.")
    if not a.yes:
        sys.exit("This starts real agent runs. Check the plan, then add --yes.")
    if not shutil.which(ev.agent):
        sys.exit(f"{ev.agent} is not on PATH")
    grid = [(c, t, r) for c in ev.conditions for t in ev.tasks for r in range(1, ev.reps + 1)]
    random.shuffle(grid)  # so time of day or load doesn't line up with a condition
    rows = []
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for f in cf.as_completed([ex.submit(one, ev, *g) for g in grid]):
            r = f.result()
            rows.append(r)
            print(f"{r['task']} / {r['condition']} / run {r['run']}: " + (f"void ({r['void']})" if r["void"] else f"{r['score']:.0f}"), flush=True)
    saved.write_text(json.dumps(rows, indent=2))
    text = report(ev, rows)
    (ev.out / "SCORECARD.md").write_text(text + "\n")
    print("\n" + text)
    return 1 if any(r["void"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
