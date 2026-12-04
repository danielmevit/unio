# Start with your AI

You start the conversation with one AI coding tool, the lead. The lead uses Unio to plan the work, delegate it to
workers and check the results.

## A new project from scratch

Use the [new-project prompt](../ai/NEW-PROJECT-PROMPT.md): open an empty folder, describe your idea, and let your lead
set up Unio and coordinate the workers. You do not need an existing repository or a clone of Unio's source.

Choose a complete startup protocol: [Fast](../ai/NEW-PROJECT-PROMPT.md#fast-prompt),
[Balanced](../ai/NEW-PROJECT-PROMPT.md#balanced-prompt) or [Thorough](../ai/NEW-PROJECT-PROMPT.md#thorough-prompt).
They range from focused checks and lead review to two independent reviews from different AI labs, followed by the
lead's assessment. All keep the coordination budget separate from the work mode.

Choose Low, Medium or Max reasoning effort separately from the protocol and account tier. Every
[startup prompt](../ai/NEW-PROJECT-PROMPT.md#choose-reasoning-effort-independently) has editable fields; you can change
any one later while keeping the others. See [Choose how Unio works](workflow-choices.md).

## An existing project

Open your AI coding CLI in your project's `repo/` folder. Choose a capable lead, such as Claude Code, Codex,
Antigravity/Gemini or Mistral Vibe, and paste this prompt followed by the task you want done:

```text
Lead this project using Unio. Read AGENTS.md and MASTER.md if present,
then docs/ai/START_HERE.md or ../coord/docs/LEAD-ROUTING.md.
Read this project's handoff and coordination log if they exist.
If Unio is not initialized here, inspect the layout and help me set up
this project's own workspace without overwriting existing work.
Check the local setup and preserve my chosen review protocol, reasoning
effort and coordination tier. For a new project, default to Low reasoning
and low coordination tier. I can change any one independently for future
assignments; record my choice in the project instructions and handoff.
Workers sharing your model or subscription start at low effort where supported.
Increase it gradually from task evidence, preserving attempts and retry rules.
Track results by route, model and effort.
Register your configured lead alias for this project. Do not replace an active lead.
Open the managed dashboard and show me its link.
For the task I give you, estimate the time, delegate through Unio,
verify the changes and keep me updated. Preserve work and leave a clear
handoff. Answer my status questions briefly and continue the authorized work;
stop when I ask or when a real blocker requires it. Ask only for missing
decisions or authority.
```

Typing `unio` shows command help. `unio lead` records the lead's budget reservation; it does not launch an AI or
transfer a conversation.

## Another project at the same time

Open a new terminal in that project's workspace and use the prompt above with its own task. Your other AI sessions
can stay open. Each project has its own lead reservation, tasks and dashboard; see
[separate project sessions](../ai/START_HERE.md#start-a-separate-project-session).

## Replacing the lead

Finish that lead's work and handoff first, then start the new CLI in the same folder. The
[AI startup guide](../ai/START_HERE.md#switch-to-a-different-lead) explains the checks, lead registration and
shared-account limits. Your task files, results and handoffs stay in the workspace.

## Guides for the lead

- [How Unio assigns model roles](../ai/MODEL-ROLES.md): main implementation agents build the features;
  verified-free workers handle routine support.
- [How the lead keeps work moving](../development/PARALLEL-WORK.md): low tier allows one workflow per shared account,
  while independent accounts work together.
- [Agent fleet guide](../development/AGENT-FLEET.md): maps approved accounts to implementation, research and routine
  work, including Copilot Free / Balanced.
- [Model scoreboard](../development/MODEL-SCOREBOARD.md): helps the lead choose workers from actual project results.
- [Bounded escalation guide](../ai/LEAD-ESCALATION.md): how to preserve unfinished work and choose a correction route
  when a worker cannot finish, following your project instructions.
- [Routing and spending policy](../development/LEAD-ROUTING.md) and [model effort guide](../development/MODEL-EFFORT.md):
  read these before assigning work.
- [Fable research prompt](../ai/PRODUCT-ASSESSMENT-PROMPT.md): have your lead brief a research worker from the
  current code, to-do list and roadmap to assess a product and its direction.
