#!/usr/bin/env python3
"""Read-only inventory of the instruction files a coding agent loads. Stdlib only.

  inventory.py [REPO] [--json]

Lists each file with its size, then flags what a script can see: named paths that
don't exist, make/npm targets that don't exist, lines repeated across files, dated
to-do sections, possible secrets, and "never/always/must" lines that might be better
as a hook or a test. It changes nothing. The flags are leads to check, not verdicts.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "vendor", "target", "__pycache__", ".agents-audit"}
ROOT_FILES = {"AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md", ".cursorrules", ".windsurfrules"}
IMPORT = re.compile(r"(?<![\w`@])@((?:~/|\.{0,2}/)?[\w./-]+\.\w+)")
PATH = re.compile(r"`((?:~/|\.{1,2}/)?[\w.-]+(?:/[\w.-]+)+/?)`")
MAKE = re.compile(r"`make ([\w-]+)`")
NPM = re.compile(r"`(?:npm|pnpm|yarn|bun) run ([\w:-]+)`")
RULE = re.compile(r"\b(never|always|must|do not|don't|only ever|make sure)\b", re.I)
DATED = re.compile(r"^#{1,6} .*(\bas of\b|follow-?ups|to-?do|changelog|recent changes|current status)", re.I)
SECRET = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY|\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bAKIA[0-9A-Z]{16}\b|\bxox[abprs]-[\w-]{10,}")


def kind(rel: str) -> str | None:
    """'always' = in context from the start, 'nested' = when working in that folder, 'on demand' = loaded when relevant."""
    p = Path(rel)
    if p.name in ROOT_FILES:
        return "always" if len(p.parts) == 1 or rel == ".claude/CLAUDE.md" else "nested"
    if rel == ".github/copilot-instructions.md":
        return "always"
    if p.name == "SKILL.md" or (".cursor" in p.parts and p.suffix == ".mdc"):
        return "on demand"
    if ".claude" in p.parts and "rules" in p.parts and p.suffix == ".md":
        return "always"
    return None


def find(root: Path) -> dict[Path, str]:
    out: dict[Path, str] = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = Path(d) / f
            k = kind(p.relative_to(root).as_posix())
            if k:
                out[p] = k
    queue = [p for p in out if p.name.startswith("CLAUDE")]
    while queue:  # CLAUDE.md pulls in @imports, so they cost context too
        p = queue.pop()
        for m in IMPORT.finditer(strip_code(p.read_text(errors="replace"))):
            t = Path(os.path.normpath(p.parent / Path(m.group(1)).expanduser()))
            if t.is_file() and t.is_relative_to(root) and (t not in out or out[t] == "on demand"):
                out[t] = out[p]
                queue.append(t)
    return out


def strip_code(text: str) -> str:
    """Blank out fenced blocks and keep line numbers."""
    return re.sub(r"^```.*?^```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.M | re.S)


def targets(root: Path) -> tuple[set[str] | None, set[str] | None]:
    make = npm = None
    mk = root / "Makefile"
    if mk.is_file():
        make = set(re.findall(r"^([\w.-]+)\s*:(?!=)", mk.read_text(errors="replace"), re.M))
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            npm = set(json.loads(pkg.read_text()).get("scripts", {}))
        except (json.JSONDecodeError, AttributeError):
            pass
    return make, npm


def audit(root: Path) -> dict:
    root = root.resolve()
    files = find(root)
    make, npm = targets(root)
    rows, flags, seen = [], [], {}
    for p in sorted(files):
        rel = p.relative_to(root).as_posix()
        raw = p.read_text(errors="replace")
        size = len(raw.encode())
        rows.append({"file": rel, "bytes": size, "tokens_estimate": size // 4, "loaded": files[p]})
        if p.is_symlink():
            continue  # same text under another name

        def flag(line: int, what: str, detail: str) -> None:
            flags.append({"file": rel, "line": line, "flag": what, "detail": detail})

        for n, line in enumerate(raw.splitlines(), 1):
            if SECRET.search(line):
                flag(n, "possible secret", "value not shown")
        for n, line in enumerate(strip_code(raw).splitlines(), 1):
            for m in PATH.finditer(line):
                t = Path(m.group(1)).expanduser()
                if not any((b / t).exists() for b in (root, p.parent)):
                    flag(n, "missing path", m.group(1))
            for rx, have, name in ((MAKE, make, "make"), (NPM, npm, "npm script")):
                for m in rx.finditer(line):
                    if m.group(1) not in (have or set()):
                        flag(n, "missing command", f"{name} {m.group(1)}")
            if DATED.search(line):
                flag(n, "dated section", line.strip())
            norm = re.sub(r"\W+", " ", line).strip().lower()
            if len(norm) >= 40:
                if norm in seen and seen[norm][0] != rel:
                    flag(n, "repeated line", f"also {seen[norm][0]}:{seen[norm][1]}")
                seen.setdefault(norm, (rel, n))
            if RULE.search(line) and not SECRET.search(line):
                flag(n, "could be a check?", line.strip()[:140])
    return {"root": str(root), "files": rows, "always_loaded_bytes": sum(r["bytes"] for r in rows if r["loaded"] == "always"), "flags": flags}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = Path(a.repo)
    if not root.is_dir():
        print(f"not a folder: {root}", file=sys.stderr)
        return 2
    r = audit(root)
    if a.json:
        print(json.dumps(r, indent=2))
        return 0
    if not r["files"]:
        print("No agent instruction files found.")
        return 0
    for f in sorted(r["files"], key=lambda f: -f["bytes"]):
        print(f"{f['bytes']:>8,} bytes  ~{f['tokens_estimate']:>6,} tokens  {f['loaded']:<9}  {f['file']}")
    b = r["always_loaded_bytes"]
    print(f"\nIn context from the first turn: {b:,} bytes, roughly {b // 4:,} tokens (estimated at 4 bytes a token).")
    order = ["possible secret", "missing path", "missing command", "repeated line", "dated section", "could be a check?"]
    for what in order:
        hits = [f for f in r["flags"] if f["flag"] == what]
        if hits:
            print(f"\n{what} ({len(hits)})")
            for h in hits:
                print(f"  {h['file']}:{h['line']}  {h['detail']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
