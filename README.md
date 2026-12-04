<p align="center">
  <a href="https://unio.damt.xyz/">
    <img src="docs/brand/logo/single/unio-logo_animated-dark.svg" height="80" alt="Unio logo, written in dots" />
  </a>
</p>

<h1 align="center">Unio</h1>

<p align="center">Your AIs, in sync.</p>

<p align="center">
  <a href="https://github.com/damt-xyz/unio/releases/latest">Download</a> ·
  <a href="https://unio.damt.xyz/">Website</a> ·
  <a href="docs/README.md">Docs</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <img src="assets/readme/hero-dark.png" width="100%" alt="The Unio dashboard's work map: each AI worker and its tasks, with a finished task open: run, checks and review done, approved by another lab" />
</p>

Unio brings AI agents from different AI labs together to build and improve your project. A lead delegates the work,
other agents review the changes, and you stay in control. It works with the AI coding tools and plans you already
have, and it is free and open source.

## What you get

- **One team from many labs.** Connect Claude Code, Codex, Grok, Antigravity, OpenCode and other command-line AIs,
  and give them one shared workspace for your project.
- **A lead that delegates.** One AI turns your goal into small tasks, chooses workers and coordinates them within the
  plan you approved.
- **Parallel work, kept apart.** Each worker builds in its own copy of the project on its own branch, so changes
  never get mixed up.
- **Checks and cross-lab reviews.** A task is done when its checks pass and only allowed files changed. An agent from
  another lab can review the exact change.
- **Work that survives limits.** Written handoffs and recovery saves let another agent continue when a session ends
  or a plan runs out.
- **A live dashboard.** A local browser view of tasks, workers, live output, budgets and history. What it cannot
  confirm stays Unknown.
- **You decide.** Pick the review depth, reasoning effort and pace, pause new work at any time, and choose what gets
  merged.

<p align="center">
  <img src="assets/readme/app-dark.png" width="100%" alt="The dashboard's task list: tasks that need you, each with its run, checks and review and the next command" />
</p>

## Install

Unio runs on Linux and on Windows through WSL (Ubuntu works well). It needs Bash, Git, Python 3 and `flock`. macOS is
not supported yet.

```bash
git clone https://github.com/damt-xyz/unio.git
cd unio
bash unio-install.sh
export PATH="$HOME/.local/bin:$PATH"
unio selftest   # a full rehearsal with pretend AIs: no AI account, no allowance used
```

Each [GitHub release](https://github.com/damt-xyz/unio/releases/latest) also ships the installer and a source archive.
Then open your AI coding tool in your project and paste the [lead prompt](docs/user/start-with-your-ai.md), or run
`unio onboard` for a guided setup. [Install Unio](docs/user/install.md) covers the first real task, where files live
and updates.

## Good to know

Unio does not get around usage limits or pool subscriptions; each tool keeps its own plan and terms. Helper AIs run
commands on your computer and their project copies are not a security sandbox, so use a spare machine or virtual
machine without important keys. AI tools send your prompts and code to their providers.

## Documentation

- [Install Unio](docs/user/install.md)
- [Start with your AI](docs/user/start-with-your-ai.md)
- [Features and dashboard screenshots](docs/user/features.md)
- [How Unio works](docs/user/how-it-works.md)
- [Choose how Unio works](docs/user/workflow-choices.md)
- [FAQ](docs/user/faq.md)

[All docs](docs/README.md) has the full list, including the complete guide, the handbook and building from source.

## Contributing

- Issues and ideas are welcome.
- Keep `bash tools/quality-check.sh` passing; none of the checks call a live provider.
- [Build from source and contribute](docs/development/build-from-source.md) has the steps; the
  [development index](docs/development/README.md) has the project's working rules.

## Development & AI disclosure

Unio is designed, directed and maintained by [damt.xyz](https://damt.xyz) with extensive use of generative AI tools, from start to finish: most of the code and tests, the documentation, packaging and build automation, the website, other marketing materials, and ongoing maintenance.

Unlike damt.xyz's other apps, Unio is itself an AI tool: when you run it, it coordinates the AI coding agents you choose, and they work with your code through their providers. See the [privacy page](https://unio.damt.xyz/privacy/) for what that means for your data.

Throughout, a real person steers the work and decides what is released.

## License

Unio is licensed under the [Apache License, Version 2.0](LICENSE) (`Apache-2.0`); see [NOTICE](NOTICE), run
`unio license`, or read the [licensing guide](docs/LICENSING.md). Keep copyright and `NOTICE` attributions intact, and
use a distinct name and logo for forks. Using Unio to build an independent project does not place that project under
Unio's license. The software comes without warranty, and liability limits apply subject to applicable law.

Copyright © 2026 [damt.xyz](https://damt.xyz) and contributors. The license covers the code; it doesn't cover the Unio and damt.xyz names and logos (Apache-2.0, section 6), so forks should use their own.
