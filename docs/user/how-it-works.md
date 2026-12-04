# How Unio works

Unio is a Bash orchestration layer around existing coding CLIs, not a new model or a hosted service. Each tool uses
its own sign-in; there is no shared API-key service.

## A task, step by step

Say you want to add search to a small website:

1. **Describe it** to the lead AI: "Help people find an article by title."
2. **Approve the plan.** The lead splits the work into small tasks and says who does each one, which files may
   change, and how it will be checked.
3. **The helpers work**, each in a separate copy of the project, so their changes never get mixed up.
4. **The work is checked.** Unio runs the agreed checks and keeps the evidence. An agent from another AI lab can
   review the changes too.
5. **You decide.** Keep the changes, ask for fixes, or drop them. A finished AI run is not proof the work is right;
   the checks and your review are.

## Under the hood

- **Separate workspaces:** each worker gets a Git worktree on an `agent/NAME` branch. A worktree shares the
  repository's history; it is not an isolated virtual machine.
- **Explicit task contracts:** Markdown task files hold instructions, allowed paths, validation commands, and a
  definition of done.
- **Inspectable evidence:** diffs, append-only reports, live logs, a JSONL event ledger, and a revision-bound JSON
  result per task.
- **Cross-provider options:** independent reviews, competing attempts, and rotating bug hunts. They use extra
  provider capacity and are optional.
- **Availability controls:** bench a provider by hand or for a set time. Limit-message detection flags failed runs;
  it is not a quota meter.

The AIs do not talk to each other directly and share no memory. They coordinate through files in your project: task
orders, reports, results and handoff notes. Working together here means coordinated tasks and reviewed handoffs, not
shared conversation memory. The [plain-English workflow guide](../AI-TEAM-WORKFLOWS.md) explains which patterns work
today.

## Layered reviews

For a layered review workflow, the lead can assign several reviewers from different AI labs to the same complete
change. Run their reviews independently and compare findings before deciding what needs a correction. Each native
review records a decision for the exact task, base and committed change; a later edit makes that evidence stale. The
tool provides these checks and records, while the lead coordinates additional review rounds.

Reviewers can disagree or miss the same defect. Use executable checks and inspect actual evidence alongside their
findings. More calls consume more allowance; bounded tasks and written handoffs help avoid repeated work, but lower
total usage depends on the results. Automatic checkpoint recovery and universal multi-review enforcement are not
shipped features.

## Everyday commands

Once a project is set up:

```bash
unio help             # discover commands
unio status           # tasks, reports, review queue, running work
unio tail             # print recent log tail (use -f to follow live)
unio score            # per-worker scorecard from the event ledger
unio result codex T7  # stored run/verify/review evidence as JSON
unio handoff codex T7 # context packet for the next AI, same checkout
unio agents --json    # local availability; no login or quota probe
unio off codex 5h     # bench a provider for your chosen interval
unio on codex         # make it available again
```

A finished process, passing checks, a reviewer's approval, and your own acceptance are separate results. `verify`
exits 2 (INCOMPLETE) when a task has no scope or Validate lines, and `review` runs only after a current passing
`verify`. `stop` blocks new runs; `kill TASK_ID` ends a running one. Every exit code and field is in the
[quality reference](../QUALITY-USAGE.md). [Everyday use](../DAILY-USE.md) walks through a normal day.

## Limits and safety

- Unio does not get around usage limits or pool subscriptions. Each tool keeps its own plan, limits, and terms.
- Switching AIs after a limit is supervised today: the next AI gets a written handoff, not the previous one's memory.
  Automatic continuation is on the roadmap.
- Helper AIs can run commands on your computer, and separate project copies are not a security sandbox. Use a spare
  Linux machine or virtual machine without important passwords or keys.
- AI tools send your prompts and code to their providers. Keep secrets out of tasks and repositories. The
  [privacy page](https://unio.damt.xyz/privacy/) explains what that means for your data.

## Find the right level of detail

| I want to... | Start here |
|---|---|
| Understand the workflow step by step | [Complete guide](../GUIDEBOOK.md) · [Word copy](../GUIDEBOOK.docx) |
| Look up commands or troubleshoot | [Handbook](../HANDBOOK.md) |
| See a worked example | [Replayable tour](../EXAMPLE.md) |
| Understand task contracts and coordination | [Agent protocol](../PROTOCOL.md) |
| Read the release notes | [Changelog](../../CHANGELOG.md) |
