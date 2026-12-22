# Testing whether the text does anything

`scripts/ablate.py` gives the same task to fresh agents that differ only in their instruction files, then runs your checks on what each one built. It needs Python 3.12 or later, git, and `claude` or `codex` installed and signed in.

## Layout

```
.agents-audit/
  eval.json
  conditions/full/AGENTS.md
  conditions/minimal/AGENTS.md
  checks/            scripts your checks call
  results/           written by the runner; don't commit
```

```json
{
  "agent": "claude",
  "model": "sonnet",
  "runs": 3,
  "margin": 10,
  "max_usd_per_run": 2,
  "instruction_files": ["AGENTS.md", "CLAUDE.md"],
  "conditions": {"full": "conditions/full", "minimal": "conditions/minimal"},
  "tasks": [{
    "id": "add-field",
    "prompt": "Add an optional gift note to orders.",
    "checks": [
      {"name": "tests pass", "run": "make test", "points": 1},
      {"name": "accepts a note", "run": "python3 \"$EVAL_DIR/checks/accepts_note.py\"", "points": 2}
    ]
  }]
}
```

- `instruction_files` are removed from every copy, then the condition's folder is copied in. List **every** file under test. If `CLAUDE.md` only imports `AGENTS.md`, put it in each condition folder.
- Checks run in the agent's copy of the repo. Exit 0 passes. `$EVAL_DIR` points at `.agents-audit`.
- Optional: `setup` (a shell command run in each copy, such as `npm ci`), `allowed_domains`, `timeout_seconds`, `repo`.
- Commit the checks and hooks you built before planning. Runs use the committed code at HEAD.

## Writing a fair task

- Ask the way a person would. Don't repeat the rule you are testing in the prompt.
- Pick a task where the instructions could matter. If nothing in the text bears on it, a tie means nothing.
- Check results, not style. Test behaviour through the public interface, so a different but correct solution passes.
- Put the task's own tests in `.agents-audit/checks`. The agent never sees that folder.
- `plan` runs the checks on the untouched repo. If they all pass already, the task measures nothing.

## Reading the result

- The rule is fixed before the runs: start from the smallest text, and keep a bigger one only if it wins by the margin. `run` refuses to start if you change anything after `plan`.
- Void means the agent or the runner broke. Any void run blocks the decision. If every run scores zero, suspect the setup before the agents.
- Three runs show large differences only.
- A result covers those tasks and that model. Test again when you change model.
- Rules your tasks never touch were not tested. Don't delete them on this evidence.

## Isolation

Each run gets a temporary copy with no git history and no `.agents-audit` folder. For Claude, the runner turns on the Bash sandbox, blocks web tools, ignores user settings and MCP servers, and allows network access only to `allowed_domains`. For Codex, it uses the `workspace-write` sandbox, and your global Codex instructions still load in every condition.

This limits accidents. It is not a security boundary. Don't point it at a repo you don't trust or one with production credentials in it.
