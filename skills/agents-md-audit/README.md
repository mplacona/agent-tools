# agents-md-audit

A skill for coding agents that finds out which parts of your `AGENTS.md` or `CLAUDE.md` are doing anything.

## Install

```bash
git clone https://github.com/mplacona/agent-tools.git
mkdir -p ~/.claude/skills
cp -R agent-tools/skills/agents-md-audit ~/.claude/skills/
```

That's for Claude Code. For Codex, use `~/.agents/skills` instead of `~/.claude/skills`.

If you prefer the skills.sh CLI, this does the same job:

```bash
npx skills add mplacona/agent-tools --skill agents-md-audit
```

Then ask your agent: **"Audit my AGENTS.md"**.

## What it does

1. **Lists what gets loaded.** Every instruction file and its size, plus paths and commands that don't exist, repeated lines and old to-do sections.
2. **Labels every rule.** It repeats the code, it's stale, a check could enforce it, or it's a real judgement call. You get a table with evidence, and nothing changes until you approve it.
3. **Turns rules into checks.** Hooks, lints or tests, each shown to fire on a violation and stay quiet otherwise. Only then does the text go.
4. **Tests what's left (optional).** Fresh agents do the same task with the long file and the short one. A rule fixed before the runs decides which stays. If the long file wins, you keep it.

Step 4 starts real agent runs, so it costs money or quota. You see the number of runs first, and a spend cap if you use Claude Code.

## Where it comes from

The method is [@poteto's audit prompt](https://x.com/poteto/status/2128595523787431957). I ran it on my own agent workspace and [posted the results](https://x.com/marcos_placona/status/2128823884699062446): 27.8 KB of instructions became 192 bytes plus a set of checks. That took 53 agent runs and cost $7.76.

This skill packages the steps, along with fixes for what went wrong on my run:

- **My first batch was void.** Two bugs in my test setup made every run of one task score zero. Here a broken run is void, and any void run blocks the decision.
- **The first short version lost, 10 to 19 out of 20.** Two missing behaviours caused it. Both became hooks, and the retest came out close enough to drop the long text. So the skill builds the checks before it tests the text.
- **Blocking the Edit tool wasn't enough.** Agents changed the same file from Bash. The hook notes cover both.

It was two tasks in one repo with three runs each. It doesn't mean your file should be 192 bytes.

## Try it on the sample

[`examples/agents-md-audit`](../../examples/agents-md-audit) is a small made-up project with a bloated `AGENTS.md`. From the root of this repo:

```bash
python3 skills/agents-md-audit/scripts/inventory.py examples/agents-md-audit
python3 skills/agents-md-audit/scripts/ablate.py plan examples/agents-md-audit/.agents-audit/eval.json
python3 skills/agents-md-audit/scripts/ablate.py run examples/agents-md-audit/.agents-audit/eval.json --yes   # starts 6 agent runs
```

When I ran it with Sonnet on 22 December 2026, the original 1,392 bytes and the 103 bytes left after an audit both scored 100 in all three runs, so the short file stayed. The six runs cost $0.43. It's one easy task, there to show the tool working rather than to prove a point.

## Limits

- The inventory flags are leads. It can't tell a wrong path from one that lives on another machine.
- A few runs per version only show big differences, for those tasks and that model.
- Rules your tasks never touch haven't been tested. The skill won't drop rules about money, credentials, deleting data or production on the strength of a test.
- Runs use a temporary copy and the agent's own sandbox. That limits accidents but isn't a security boundary, so don't use it on a repo you don't trust.

Needs Python 3.12+ and git. The A/B test also needs Claude Code or Codex, signed in. No other dependencies.

MIT licensed. Made by [Marcos Placona](https://placona.co.uk).
