# Turning a rule into a check

Use the first option that works:

1. **A setting in a tool the repo already has.** Formatter, linter, type checker.
2. **A test.** Good for "X must always produce Y".
3. **A script in CI or pre-commit.** Good for rules about files: generated files, naming, banned imports.
4. **An agent hook.** For things that must be stopped before they happen, or that never reach a commit.

## A Claude Code hook that blocks an edit

`.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write|Bash",
        "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py\""}]
      }
    ]
  }
}
```

The hook reads JSON on stdin. `tool_name` is the tool, and `tool_input` has `file_path` for Edit and Write or `command` for Bash. Exit 2 blocks the call and shows stderr to the agent, so say what to do instead: "schema.json is generated. Edit models.py and run `make schema`."

## What goes wrong

- **Covering Edit and forgetting Bash.** Agents also change files with `sed -i`, redirects and Python heredocs. Matching commands is best effort, so back it up with a CI check on the result.
- **Matching too much.** A pattern for `jobs.json` also hits `removed-jobs.json`. Test the near misses.
- **Using a deny rule with the sandbox on.** Path deny rules can also stop your own CLI from writing the file. A hook only sees the agent's tool calls.
- **Assuming hooks travel.** A Claude Code hook does nothing in another agent. If the team uses several, put the rule in CI.
- **Never watching it fire.** Feed the hook a violation and a normal call, and keep both as tests.
