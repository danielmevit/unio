# UNIO-MANAGED-RECOVERY-COMPOSE-VIBE-20261123 — delivery summary

Private worker composition in worktree
`/mnt/d/Vibe Coding/_vm/unio/wt/vibe-managed-recovery-composition-20261123`
(branch `agent/vibe-managed-recovery-composition-20261123`). One merge commit
combines the two independently accepted commits with these exact histories:

- parent 1: `20cf1550089019c756b97f6952f67b256cbf1506` — strict retirement
  (`owner_cleared` must be `type bool`)
- parent 2: `1e4d74b734a52e6cbad206901e9efac48cb2c117` — stale-wait fix
  (clear obsolete waiting on worker register and completed recover)

No reset, no rebase, no base change, no other worktree touched. Only the three
known conflicts were resolved: `tools/lead-session.py`,
`tests/unio-lead-session.py`, `unio-install.sh` (regenerated from the
reconciled source via `tools/embed-managed-lead.py`).

## What the merged code does

- `_cmd_recover` keeps every inactive/interrupt missing-evidence diagnostic
  from the retirement side (`missing_evidence` for
  `provider_does_not_report_turn`, `still_in_progress`,
  `interrupt_unconfirmed` incl. error vs silent-ack variants, the
  `inactivity` assessment, and the unproven-turn refusal) and adds exactly
  the stale-wait cleanup: when the reconciled turn status is `completed`,
  `_clear_waiting_after_completion` runs best-effort. The human line now
  composes both diagnostics: `... turn status %s)%s%s` reports
  `; missing evidence: ...` and `; warning: ...` together; the JSON payload
  can carry both `missing_evidence` and `warning`.
- `_cmd_worker register` still requires the current owner and a
  non-retired session, and now clears an obsolete persisted `waiting` flag
  (all prior workers terminal, no unconsumed wakeup) before registering, and
  reports truthful `'waiting': _waiting_on_workers(state)`.
- A still-pending wait, and retirement's exact owner, lock, malformed-record
  (`type(owner_cleared) is not bool` refuses; JSON `0`/`1` refuse), held
  lease, inactive-work, STOP, and current-state rules are all unchanged.
- Both independent focused tests sit at the end of the main managed suite
  (`tests/unio-lead-session.py` #15 retirement, #16 stale waiting), and a new
  small test at the end of `tests/unio-lead-session-retirement.py` proves
  same-thread `recover` of an observed `completed` turn clears the stale wait
  with zero new turns (no existing test hit that path — verified by
  instrumentation: all prior housekeeping calls came from `_cmd_run_owned`).
- The managed embedding in `unio-install.sh` was regenerated from the
  reconciled source and verifies byte-identical (`--check`).

## Checks

All frozen Validate commands pass (see `checks.json`): both test suites,
`tools/embed-managed-lead.py --check`, `bash -n unio-install.sh`,
`git diff --check` (and `--cached`). Independent review of the exact merged
code: see `checks.json` / `next-steps.md`.

No AUTO, Copilot, onboarding, release, install, push, Ocy, or external
provider calls were touched.
