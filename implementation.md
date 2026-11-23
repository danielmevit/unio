# Implementation notes — merge composition

## Merge mechanics

- `git merge --no-commit --no-ff 1e4d74b734a52e6cbad206901e9efac48cb2c117`
  from HEAD `20cf1550089019c756b97f6952f67b256cbf1506`.
- Auto-merged cleanly: `changelog.d/unio-managed-recovery-wait.md` (new),
  `docs/ADAPTIVE-LEAD-EFFORT.md` (both sides' hunks: stale-wait recover/register
  wording + retirement `retire` wording), and the `_cmd_worker` region of
  `tools/lead-session.py` (retirement's `_require_not_retired` + stale-wait's
  obsolete-flag clear and truthful `waiting` payload).
- Conflicts resolved in exactly the three known files:
  1. `tools/lead-session.py` — `_cmd_recover` (2 hunks, see below).
  2. `tests/unio-lead-session.py` — both end-of-suite tests kept, renumbered
     #15 (retirement) and #16 (stale waiting).
  3. `unio-install.sh` — took the retirement side, then regenerated the
     embedded managed-lead block from the reconciled sources with
     `python3 -B tools/embed-managed-lead.py`.

## Conflict resolutions (exact)

`tools/lead-session.py::_cmd_recover`:

- After the outcome/missing-evidence if-chain (retirement side kept verbatim),
  inserted the stale-wait block verbatim:
  `housekeeping = None; if turn_status == 'completed':
  housekeeping = _clear_waiting_after_completion(root, state['session_id'])`
  placed before `_assess_inactivity` so the payload assembly order is stable.
- Payload: kept `missing_evidence` and `inactivity`; added
  `if housekeeping: payload['warning'] = housekeeping` after the
  `stderr_tail` block.
- Human line composed so both diagnostics can appear:
  `missing_note = '; missing evidence: ...' if missing_evidence else ''` and
  `warning_note = '; warning: ' + housekeeping if housekeeping else ''`, emitted
  as `'recover %s: %s (provider status before %s, turn status %s)%s%s'` with
  `(turn_id, outcome, before, turn_status, missing_note, warning_note)`
  (6 placeholders, 6 args).

`tests/unio-lead-session.py`: HEAD's retirement test kept as `# 15.`, the
merged-in stale-wait test appended after it as `# 16.` — both at the end of
`run_suite`.

`tests/unio-lead-session-retirement.py` (new small test, `# 10.` at the end of
`run_suite`): start, register/wait/terminal `w1`, run the review (consumes the
wakeup), manually persist a stale `waiting: true` (the exact contention
leftover), then hold a second turn locally (`hold` + `--turn-wait 1
--interrupt-drain 1`, exit 6, `delivery unknown`, proven provider turn id),
flip that provider turn to `completed` in the fake app-server's durable state,
and `recover` (no `--interrupt`): asserts exit 0, `outcome reconciled`,
`turn_status completed`, `missing_evidence == []`, `turn_starts == 0` and the
fake log shows no new `turn/start`, no `warning` (lock free → silent cleanup),
persisted `waiting` cleared to `false`, and status `waiting` false / session
terminal with `last_turn.status == completed`.

## Verification that nothing was lost

- `git diff 20cf155 -- tools/lead-session.py` shows exactly the stale-wait
  hunks (housekeeping block, warning payload/emit, worker-register clear,
  truthful waiting payload).
- `git diff 1e4d74b -- tools/lead-session.py` shows only retirement-side
  changes (618 +/- lines, all retirement features).
- Same parent-diff check for `tests/unio-lead-session.py` (retirement test
  present, stale-wait test present as #16).
- Embedded `unio-install.sh` block is byte-identical to the merged sources
  (`embed-managed-lead.py --check`).

## Probe: recover-completed coverage before the new test

Instrumented `_clear_waiting_after_completion` with a stack-caller probe while
running both owned suites: 27 calls, all from `_cmd_run_owned`, 0 from
`_cmd_recover` → no existing test hit same-thread recover completed, hence the
new test.
