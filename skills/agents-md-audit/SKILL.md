---
name: agents-md-audit
description: Audit AGENTS.md, CLAUDE.md and other agent instruction files. Finds text that is stale or repeats the code, turns enforceable rules into hooks, lints or tests, then runs an A/B test to see whether the remaining text changes what the agent does. Use for "audit my AGENTS.md", "shrink my CLAUDE.md", "is my CLAUDE.md doing anything" or "turn these rules into hooks".
---

# AGENTS.md audit

Find out which instructions earn their place, turn what you can into code, and measure the rest. Smaller is not the goal by itself: text that helps stays.

Follow the phases in order. Stop where a phase says to stop.

`<skill>` below is the folder this file is in.

## 1. Inventory (read-only)

Run `python3 <skill>/scripts/inventory.py <repo>`. Then read every file it lists, in full. The flags are leads. Check each one before relying on it.

## 2. Classify every claim (read-only)

Split the text into single claims and give each one label:

| Label | Test | What happens |
|---|---|---|
| Restates | The agent would find it in the code, config or another loaded file | Delete |
| Stale | The code or live system disagrees. Show the evidence | Delete |
| Enforce | A script could tell whether it was followed | Build the check, then delete the text |
| Judgment | No script could check it, and getting it wrong matters | Keep, in one short sentence |

Be careful with:
- **Rules about money, credentials, deleting data, messaging people or production.** Never delete one because a test didn't notice it missing. It goes only when a working check replaces it, or the user says so by name.
- **Rules you can't explain.** Ask. An odd rule often records an old incident. `git log -S "<text>" -- <file>` may show why.

Report the total size, a table of claims, and the size you expect at the end. Give the table four columns: line, label, claim and evidence, with a few words in each so it fits a terminal. Put related lines in one row. Ask any questions after the table. **Stop. Change nothing until the user approves.**

## 3. Build the checks first

For each approved Enforce claim, read `references/checks.md` and pick the cheapest thing that works: an existing linter setting, a test, a CI or pre-commit check, or an agent hook.

Prove each check both ways, **including checks that were already there**: break the rule on purpose and watch it fail, undo that, and watch it pass. Show both results. Only then delete the text it replaces. Make one command run all the checks and mention that command in the instructions. Agents don't run a check nobody told them about.

Then make the approved deletions on a branch, in a separate commit so they are easy to undo.

## 4. Measure what's left

Offer this step and say what it costs before running it. It starts real agent runs. Read `references/ablation.md`, then:

1. Write one or two tasks the user's team really does, with checks that look at the result.
2. Set up the conditions: `full` (the original text) and `minimal` (what is left), plus one in between if useful. Every condition gets the new checks.
3. Run `python3 <skill>/scripts/ablate.py plan <config>` and show the user the number of runs, the spend cap and the rule for deciding. **Stop until they agree.**
4. Run `python3 <skill>/scripts/ablate.py run <config> --yes`.

If the bigger text wins, look at which checks it won on. If that behaviour can be a hook, build the hook and test again. If it can't, keep the text.

## 5. Report

Give bytes before and after, what became code, the scorecard with every run, what was kept and why, and what the tasks did not cover. Never report a void run as a zero. If step 4 was skipped, say the text was trimmed but not tested.
