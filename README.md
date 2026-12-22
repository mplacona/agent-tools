# agent-tools

Small tools for people who build software with coding agents. Each one started as something I needed, and its README says what I tested and where it falls short.

| Tool | What it does | Install |
|---|---|---|
| [agents-md-audit](skills/agents-md-audit) | Finds out which parts of your `AGENTS.md` or `CLAUDE.md` are doing anything, and turns rules into checks | `npx skills add mplacona/agent-tools --skill agents-md-audit` |

Skills work with Claude Code, Codex and other agents that read `SKILL.md`. They run with your agent's permissions, so read one before you install it.

Found a problem? [Open an issue](https://github.com/mplacona/agent-tools/issues).

## Development

```bash
python3 -m unittest discover -s tests
```

Each skill lives in `skills/<name>`, with its sample project in `examples/<name>`.

MIT licensed. Made by [Marcos Placona](https://placona.co.uk).
