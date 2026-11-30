# Unio 0.5.35

Unio can adjust requested reasoning effort in an already open Codex conversation.
While a verified worker is still running, Unio can request Low at an idle
boundary. When that exact worker attempt finishes, Unio can request XHigh for
the next turn, within the owner’s configured ceiling. Manual effort choices
and the project’s STOP switch stay in control.

## What changed

- Quick onboarding shows a proposed setup for work pace, worker accounts and
  the coordination budget.
- Managed-session recovery clears obsolete worker waiting state and supports
  explicit retirement of a proved inactive session.
- The Copilot adapter recognizes the current CLI’s proposal output and preserves
  receipt compatibility.
- Workers must be on their registered Git branches before Unio dispatches them.

## Try automatic effort

Automatic effort is experimental and opt-in. Use a supported Codex conversation
already loaded in a shared app-server. Its native working directory must belong
to the Unio workspace. Start at an idle boundary.

Run `unio lead-session attach inspect --thread-id ID` first. When the workspace
is ready and the loaded conversation is idle, use
`unio lead-session auto start --thread-id ID`. Check the requested effort with
`unio lead-session auto status --json`. Stop the observer with
`unio lead-session auto stop --thread-id ID`.

See the [adaptive lead effort guide](ADAPTIVE-LEAD-EFFORT.md) for attachment,
manual overrides, supported evidence and recovery.

## Release verification

All 137 release checks and seven isolated installation checks passed. On a live
Codex CLI 0.172.0 conversation, native readback showed XHigh → Low → XHigh as
a local fixture worker started and finished. The trial used no additional model
turns and restored the original working directory. Effective provider effort
remains unknown. The lead reviewed this release and the project owner authorized
publication before the pending independent review.
