# Build from source and contribute

Unio is mostly Bash with Python helpers. There is no compile step: the installer copies the commands into
`~/.local/bin` and the settings into `~/.config/unio`.

## Install from a clone

You need Linux or WSL with Bash, Git, Python 3 and standard tools such as `flock`.

```bash
git clone https://github.com/damt-xyz/unio.git
cd unio
bash unio-install.sh
export PATH="$HOME/.local/bin:$PATH"
unio selftest
```

Run `bash unio-install.sh` again after you change the source, so the installed commands match your clone.

## Checks

None of these call a live provider:

```bash
bash tools/quality-check.sh   # everything below plus selftest and ShellCheck
bash tests/unio-quality.sh
bash tests/unio-branding.sh
bash tests/unio-probes.sh
bash tools/check-docs.sh
```

`tools/check-docs.sh` enforces the [doc conventions](../DOC-CONVENTIONS.md). CodeGraph is optional; an unindexed
project stays unindexed. Pandoc is only needed to rebuild the Word manuals with `tools/make-docx.sh`.

## Changelog fragments

Changes are described in short Markdown fragments in `changelog.d/`, which feed the release notes in
[CHANGELOG.md](../../CHANGELOG.md).

## Where to read next

| I want to... | Start here |
|---|---|
| Work on Unio itself | [Development index](README.md) · [Maintainer handoff](../HANDOFF.md) · [Doc conventions](../DOC-CONVENTIONS.md) |
| Test the engine's guardrails | [Test plan](../TESTPLAN.md) · [Word copy](../TESTPLAN.docx) |
| Read the background research | [Architecture research](../../research/multi-agent-claude-review.md) · [Original plan](../MASTER-PLAN.md) |
| See what is planned | [Roadmap](ROADMAP.md) · [UX direction](../UX-DIRECTION.md) · [Brand notes](../BRAND.md) |
| See current status and findings | [M1 status](../M1-STATUS.md) · [Findings index](../RESEARCH-FINDINGS.md) |

The roadmap tracks planned work and its order: more reliable recovery and lead-session continuity, scoped phone
access, then native desktop support for Windows and macOS. Planned features are separate from the capabilities
available today.

## Continuing development with another AI

Paste the prompt from [continue-with-ai-prompt.md](continue-with-ai-prompt.md) and follow the
[workspace rules](WORKSPACE-RULES.md).
