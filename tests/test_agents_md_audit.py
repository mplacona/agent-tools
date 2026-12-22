import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "skills/agents-md-audit/scripts"
sys.path.insert(0, str(SCRIPTS))
import ablate  # noqa: E402
import inventory  # noqa: E402


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


class Inventory(unittest.TestCase):
    def run_on(self, files):
        with tempfile.TemporaryDirectory() as d:
            write(Path(d), files)
            return inventory.audit(Path(d))

    def flags(self, files, what):
        return [f["detail"] for f in self.run_on(files)["flags"] if f["flag"] == what]

    def test_missing_path_and_command(self):
        files = {"AGENTS.md": "See `src/gone.py` and `src/here.py`. Run `make lint` or `make test`.", "src/here.py": "", "Makefile": "test:\n\ttrue\n"}
        self.assertEqual(self.flags(files, "missing path"), ["src/gone.py"])
        self.assertEqual(self.flags(files, "missing command"), ["make lint"])

    def test_fenced_code_is_ignored(self):
        self.assertEqual(self.flags({"AGENTS.md": "```\n`src/gone.py` never\n```\n"}, "missing path"), [])

    def test_imports_count_as_loaded(self):
        r = self.run_on({"CLAUDE.md": "@docs/rules.md\nmail me@example.com", "docs/rules.md": "x" * 100})
        self.assertEqual({f["file"]: f["loaded"] for f in r["files"]}, {"CLAUDE.md": "always", "docs/rules.md": "always"})

    def test_skills_are_not_always_loaded(self):
        r = self.run_on({"AGENTS.md": "hi", "skills/a/SKILL.md": "y" * 500})
        self.assertEqual(r["always_loaded_bytes"], 2)

    def test_secret_value_is_never_printed(self):
        key = "sk-" + "a1" * 15
        r = self.run_on({"AGENTS.md": f"Always use {key}"})
        self.assertIn("possible secret", [f["flag"] for f in r["flags"]])
        self.assertNotIn(key, json.dumps(r))

    def test_repeats_across_files(self):
        line = "Always run the full test suite before you open a pull request."
        self.assertEqual(self.flags({"AGENTS.md": line, "sub/AGENTS.md": line}, "repeated line"), ["also AGENTS.md:1"])


class Ablate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        cfg = {"runs": 1, "conditions": {"full": "conditions/full", "minimal": "conditions/minimal"},
               "tasks": [{"id": "t", "prompt": "p", "checks": [{"name": "done", "run": "test -f done.txt"}]}]}
        write(self.root, {"AGENTS.md": "secret old text", "app.py": "x = 1\n", ".agents-audit/eval.json": json.dumps(cfg),
                          ".agents-audit/conditions/full/AGENTS.md": "long " * 50, ".agents-audit/conditions/minimal/AGENTS.md": "short"})
        for c in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run([*ablate.GIT, *c], cwd=self.root, check=True)
        self.ev = ablate.Eval(str(self.root / ".agents-audit/eval.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, full, minimal, void=None):
        mk = lambda c, s: {"condition": c, "task": "t", "run": 1, "void": void, "usd": None, "score": s, "checks": {"done": s > 50}}
        return [mk("full", full), mk("minimal", minimal)]

    def test_workspace_hides_checks_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            ws = ablate.workspace(self.ev, "minimal", Path(d))
            self.assertEqual((ws / "AGENTS.md").read_text(), "short")
            self.assertFalse((ws / ".agents-audit").exists())
            log = subprocess.run(["git", "log", "-p"], cwd=ws, capture_output=True, text=True).stdout
            self.assertNotIn("secret old text", log)

    def test_uncommitted_repo_gets_a_plain_message(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "sub").mkdir()
            subprocess.run(["git", "init", "-q", d], check=True)
            self.ev.repo = Path(d).resolve() / "sub"
            with self.assertRaisesRegex(SystemExit, "isn't committed yet"):
                ablate.workspace(self.ev, "minimal", Path(self.tmp.name))

    def test_smaller_text_wins_ties_and_near_ties(self):
        self.assertEqual(ablate.decide(self.ev, self.rows(90, 90))["keep"], "minimal")
        self.assertEqual(ablate.decide(self.ev, self.rows(99, 90))["keep"], "minimal")
        self.assertEqual(ablate.decide(self.ev, self.rows(100, 90))["keep"], "full")

    def test_void_blocks_the_decision(self):
        self.assertIsNone(ablate.decide(self.ev, self.rows(90, 90, void="boom"))["keep"])
        self.assertIn("No decision", ablate.report(self.ev, self.rows(90, 90, void="boom")))

    def test_missing_run_blocks_the_decision(self):
        self.assertIsNone(ablate.decide(self.ev, self.rows(90, 90)[:1])["keep"])

    def test_run_needs_an_unchanged_plan(self):
        cfg = str(self.ev.file)
        with mock.patch.object(sys, "argv", ["x", "run", cfg, "--yes"]), self.assertRaises(SystemExit):
            ablate.main()
        self.assertEqual(ablate.plan(self.ev), 0)
        (self.root / ".agents-audit/conditions/full/AGENTS.md").write_text("changed")
        with mock.patch.object(sys, "argv", ["x", "run", cfg, "--yes"]), self.assertRaises(SystemExit):
            ablate.main()

    def test_plan_rejects_a_task_that_already_passes(self):
        self.ev.tasks[0]["checks"][0]["run"] = "true"
        self.assertEqual(ablate.plan(self.ev), 1)

    def test_run_scores_the_agents_work(self):
        fake = ["sh", "-c", "touch done.txt; echo '{\"total_cost_usd\": 0.01}'"]
        with mock.patch.object(ablate, "agent_cmd", return_value=fake):
            row = ablate.one(self.ev, "full", self.ev.tasks[0], 1)
        self.assertIsNone(row["void"])
        self.assertEqual(row["score"], 100)

    def test_failed_agent_is_void_not_zero(self):
        with mock.patch.object(ablate, "agent_cmd", return_value=["sh", "-c", "exit 3"]):
            row = ablate.one(self.ev, "full", self.ev.tasks[0], 1)
        self.assertTrue(row["void"])
        self.assertNotIn("score", row)


if __name__ == "__main__":
    unittest.main()
