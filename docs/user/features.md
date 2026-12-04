# Features

Unio brings AI agents from different AI labs together to build and improve your project. A lead delegates the work,
other agents review the changes, and you stay in control.

## What Unio does

- **Bring your AI agents into one team.** Connect agents from different AI labs through tools such as Claude Code,
  Codex, Grok, Antigravity and OpenCode. Give them a shared workspace for your project.
- **Give one AI agent the lead.** The lead turns your goal into manageable tasks, chooses workers and delegates the
  work. It coordinates their next steps within the plan you have approved.
- **Work on several tasks at once.** Workers can build separate parts of the project in parallel, each in its own
  copy. The lead moves independent tasks forward while other workers are busy, keeps related tasks in order and
  brings their results together for review.
- **Strengthen code and security with worker reviews.** AI agent workers from different AI labs can check one
  another's changes independently. Multiple review rounds help find bugs, security issues and ways to improve the code
  and product before you accept the work.
- **See what is finished and what needs attention.** Keep tasks, progress, checks and review findings together. See
  which changes passed their checks and which still need fixes or a decision.
- **Carry work forward when limits interrupt.** Clear handoffs record completed work, checks and next steps. The lead
  can pass the next task to another available agent when a session ends or an agent reaches its usage limit, reducing
  the need to explain the project again.
- **Keep control from start to finish.** You set the direction and decide how much freedom the lead has. Pause new
  work when needed, ask for changes and choose what becomes part of your project.

## Tools for everyday work

- **Plan and delegate.** Explain dependencies and file conflicts with the [task planner](../TASK-PLAN.md), then start
  an [explicitly approved task](../TASK-DISPATCH.md).
- **Keep an approved batch moving.** [Continuous delegation](../CONTINUOUS-DELEGATION.md) starts ready, disjoint jobs
  as account slots become available. You grant a finite batch; Unio records each attempt durably and never silently
  retries an uncertain launch. Pause or stop new attempts without stopping active workers.
- **Follow the team.** The [browser dashboard](../../bridge/README.md) brings together the work map, task filters,
  live worker output and activity history. [Fleet status](../FLEET-STATUS.md) shows shared-account slots and recorded
  allowance readings; missing or stale readings stay Unknown.
- **Review changes independently.** Collect [reviews in parallel](../REVIEW-COLLECTION.md) and inspect
  [structured findings](../REVIEW-FINDINGS.md), preserving each reviewer's evidence and disagreement. Reviews leave
  acceptance with you. [Report-review links](../REVIEW-REPORTS.md) attach separately assigned reports to exact code
  packets and expose stale evidence without changing acceptance. [Task scope preview](../TASK-PREVIEW.md)
  (`unio verify --preview`) shows inherited scope surprises before another model call; it does not run Validate
  commands or claim acceptance.
- **Preserve unfinished work.** [Recovery saves](../WORK-SAVING.md) keep local snapshots before, during and after
  worker runs, with inspection, restore and separately authorized continuation. Saves are not off-device backups.
- **Protect shared subscription budgets.** [Lead-budget consent](../development/LEAD-BUDGET-CONSENT.md) requires
  explicit permission before a worker spends the lead's declared account. It preserves concurrency limits and does
  not create extra allowance.
- **Save eligible failed work as a commit.** Enable [WIP preservation](../WORK-WIP.md) before a run. It commits
  scoped, supported changes after confirmed cleanup, keeping the failed result and leaving acceptance with you.
- **Understand worker stops.** [Plain outcomes](../WORKER-OUTCOMES.md) explain supported adapter results; missing or
  unsupported evidence stays Unknown.
- **Control publication destinations.** Opt into [remote policy](../REMOTE-POLICY.md) to separate development and
  release pushes, while preserving owner hooks.
- **Choose your workflow.** Set Fast, Balanced or Thorough review, choose reasoning effort, and control concurrency per
  shared account. See [Choose how Unio works](workflow-choices.md).
- **Use the right worker.** [Packaged integrations](../development/AGENT-FLEET.md) connect implementation agents and
  research/proposal tools. A [local command audit](../WORKER-CONNECTIONS.md) helps catch setup problems;
  [task experience](../MODEL-EXPERIENCE.md) records checked outcomes to guide future assignments.
- **Optional subscription adapters.** [Adapters](../integrations/README.md) connect Mistral Vibe workers and
  Perplexity Pro research. Perplexity can research a task and propose code; an implementation agent reviews the
  proposal, makes suitable changes and tests them. The installer packages both adapter scripts; they require their own
  installed, signed-in tools and explicit configuration.
- **Route profiles.** [Route profiles](../integrations/ROUTE-PROFILES.md) turn reusable Vibe launch settings into an
  existing route command for you to review and add. Compilation is local and read-only; it does not start an AI or
  change your configuration.
- **Lead cooldown restart (experimental).** [Lead cooldown restart](../LEAD-COOLDOWN.md) must be explicitly enabled.
  Its genuine subscription-limit-to-restart cycle remains unverified.

## A look around the dashboard

The [website](https://unio.damt.xyz/) runs the real dashboard on a demo project that you can drag, zoom and click.

**Who works on what, on a map.** Each AI worker and its tasks; here a finished task is open: run, checks and review
done, approved by another lab.

![The Unio dashboard's work map: each AI worker and its tasks, with a finished task open](../screenshots/dashboard-work-map.png)

**What needs you.** Every task with its run, checks and review, its state and the next command to copy.

![The dashboard's task list: four tasks that need you, each with its run, checks and review and the next command](../screenshots/dashboard-tasks.png)

**Who works on what.** Every configured AI agent, its budget and what it is running. What the page cannot confirm
stays Unknown.

![The dashboard's agent cards: each AI agent with its budget, running work, tool, sign-in and allowance](../screenshots/dashboard-agents.png)

**What happened.** Failed attempts, and one row per task run: started, ran, checked, reviewed and merged.

![The dashboard's tools and activity log: failed attempts, and one row per task run](../screenshots/dashboard-activity.png)

These screenshots show the demo project. On your computer, `unio dashboard ensure --open-browser` opens the same view
of your own work.
