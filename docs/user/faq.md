# FAQ

## Do I have to pay for anything extra?

No. Unio is free and open source under Apache-2.0. It works with the AI plans you already have, each signed in its
own way, so you need no separate API keys. The rehearsal (`unio selftest`) makes no AI calls at all. Real tasks use
your plans' normal allowance; optional extras, such as a second AI reviewing the work, use a little more.

## How is this different from calling the AI tools myself?

You can call any AI tool directly, and for a quick question that is fine. Unio matters once AIs change your code:

| | Calling AI tools directly | Through Unio |
|---|---|---|
| Where the AI works | Wherever you point it; two at once can collide | Its own copy on its own branch |
| When it is "done" | When the AI says so | When the task's checks pass and only allowed files changed |
| Failures | Easy to miss | Recorded: a run that timed out stays "failed" |
| Reviews | An opinion | Tied to the exact version; a later change makes it stale |
| Memory | Lives in one chat | Files any AI or person can read and continue from |
| Safety | Each tool on its own | A stop switch, paused agents, one run per worker, time limits |

The AIs were always reachable. Unio makes their work isolated, checked, recorded and easy to hand over.

## Which AI tools do I need?

One is enough to start. Settings are included for Claude Code, Codex, Antigravity, OpenCode (for models such as GLM
and Kimi) and Grok. Any command-line AI that can take a task without a chat window can join with one line in
`~/.config/unio/agents.conf`, for example `mycli=mycli -p "$(cat "$TASKFILE")"`. Prefer a supported stdin or file
option for large tasks; see the [transport guidance](../SETUP.md). An agent from another AI lab can review the work
independently.

## Does it work on Windows or Mac?

Linux, yes. Windows, yes, through WSL (Ubuntu works well). Mac is not supported yet: Unio relies on Linux tools such
as `flock`. Native desktop support for Windows and macOS is on the [roadmap](../development/ROADMAP.md).

## Do the AIs talk to each other?

Not directly, and they share no memory. They coordinate through files in your project: task orders, reports, results
and handoff notes. Each AI starts fresh, reads what the others left, and writes down what it did, so another AI can
continue from those notes.

## Is it safe? Will it change my project without asking?

Helpers are given their own copies on their own branches, and their work reaches your main branch when you merge it.
The lead AI works in your main copy, so tell it not to merge for you (the starter prompt does). Nothing enforces those
boundaries, though: every AI runs commands on your computer with your rights, and the copies are not a security
sandbox. Use a spare Linux machine or virtual machine without important passwords or keys, keep secrets out of tasks
and repositories, and remember that each AI sends your prompts and code to its provider. `unio stop` blocks new runs;
`unio kill T7` ends task T7 if it is running.

## How do I know the AI's work is actually right?

Every task names the files it may change and the checks that must pass. `unio verify` re-runs those checks and fails
the task if one fails or anything changed outside the allowed files; nothing is undone, so you can inspect it. Once
verify passes, `unio review` can ask an agent from another AI lab to judge the committed change. The result records
separately whether the AI finished, the checks passed and the review approved. Your own decision comes last: a
finished run is never taken as proof the work is right.

## What happens when an AI hits its usage limit?

Pause it and give the next task to an agent from another AI lab. `unio off codex 5h` stops new tasks from going to
Codex for five hours, and `unio handoff codex T7` writes a context note about task T7: what was done, what passed and
what is left. The lead then gives the work to another AI with that note. The note is context only: unfinished,
uncommitted changes stay in Codex's copy. [Handoff packets](../QUALITY-USAGE.md#handoff-packets) explain the details.
Unio does not get around limits or share plans; each tool keeps its own.

Unio includes [automatic recovery saves](../WORK-SAVING.md) before, during and after native worker runs, plus manual
restore. These preserve unfinished files without a final AI answer. It also supports one separately authorized task
from an exact restored save, with account limits and replay protection.

An owner-enabled [lead cooldown supervisor](../LEAD-COOLDOWN.md) is experimental for the supported Codex CLI. Its
automated checks passed, but a genuine lead usage limit followed by automatic restart remains unverified. It is
disabled until explicitly enabled. Worker limit handling stays unchanged. See the
[current recovery validation](../development/RECOVERY-ACCEPTANCE-2026-10-08.md) for completed checks and the remaining
live cooldown validation.

## My lead AI keeps asking for permission, or a run is refused. What now?

First check who refused. Unio's own refusals say why, for example `STOP is active`, an agent that is `OFF`, or a
worker that is `already running a task`; `unio status` shows the state. If instead the AI tool asks or refuses, that
is its own safety system. For Claude Code, allow the `unio` commands once in a small settings file and restart it;
[setup step 9](../SETUP.md#9-lead-ai-permissions) shows the file and what it does and does not allow. Other tools have
similar approval settings. Do not add rules for pushes or merges into your main branch; approve those yourself, one at
a time. Turning all safety checks off is only sensible on a throwaway virtual machine.
