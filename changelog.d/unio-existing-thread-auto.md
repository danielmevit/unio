0534-AUTOMATIC-LEAD-EFFORT: optional automatic effort switching on the
SAME already-attached existing shared-daemon thread, enabled only by an
explicit owner opt-in at an idle exact-session boundary (`unio lead-session
auto start|status|stop|manual|resume`). Recovered components from the
incomplete checkpoint ec8f36b (identity-bound controller record, append-only
auto journal, own-process-group observer lifecycle with PID+kernel start
time, guarded connection allowlist, persisted-endpoint transport namespace,
native-manual precedence anchors, STOP hold, dwell/dedup, CLI shape) — with
its activation premise REJECTED: the old demonstrated worker wake read
generic Codex rollout tool output. The new controller never reads rollout
files, envelopes or model text; worker evidence binds the 0.5.34 scoped
ownership (`coord/reports/.owners/<worker>/<task>.own` with `boot_id`,
shell and provider identity for both foreground and background runs, plus
nonblocking regular reads of public `.own`/`.pid` when present) to the
latest native attempt id in `coord/retries/<task>/state.json` and its
immutable terminal receipt under `coord/results/<worker>/<task>.attempts/`
(bounded active-attempt tracking independent of old retry directories,
with FIFO receipt retention and no lexicographic eviction). LOW waiting
requires a verified currently waiting attempt linked to the attached
owner and workspace (idle without workers does not lower); stale (wrong
boot/dead owner), unresolved (missing receipt), ambiguous, malformed
(nonregular PID file), or over-bound evidence exposes Unknown. A matching
terminal receipt wakes XHIGH once per watched exact generation before
substantive continuation; obsolete (superseded-id) receipts are ignored;
an attempt without receipt and live ownership is interrupted-Unknown and
keeps the switches pending with an actionable status (the original cap
exit and evidence are preserved; exit zero is never treated as accepted
delivery). At an acknowledged idle boundary the controller selects
concrete requested LOW while waiting and XHIGH for the next substantive
turn, through the existing guarded thread/settings/update setter with
the new `auto` source (intent journaled before the RPC; the
capacity-bound refusal before any settings call is unchanged). A
routine active or unseen turn never promotes any turn_in_progress
XHIGH: mere activity only resets the quiet count. The exact-receipt
wake is latched: it survives routine activity, turns missed between
polls, apply deferrals, nonacknowledged native results and stale
pending intent, and retires only after the concrete acknowledged
native requested level for the wake target (clamped to the owner
ceiling) plus a subsequent observed turn boundary — never on
pending-consumption or `_settled` alone (`unavailable` includes no
native application). While a turn runs an already-decided choice is
only queued as pending (the running turn is never relabelled, and no
setting is claimed to take effect before its idle acknowledgement; a
pending field is intent only and is never consumed while a latched
wake is outstanding). STOP means no connection and no mutation, never
auto-resumed; native manual changes and `auto manual` pin/suspend
automation; `auto resume` is authority only. Additive attach surface:
metadata-only read_latest_turn, read-only feature_probe, the `auto`
journal source. Effective provider effort remains Unknown; no feature flag
is flipped; no turn/start, thread resume/start/fork, no new thread, no
extra inference during a wait. Proven by tests/unio-lead-session-auto.py,
tests/unio-lead-session-auto-native-events.py, and
tests/unio-lead-session-auto-lifecycle.py (deterministic fake transport,
packaged-CLI mock workers, and offline fault fixtures): idle without
workers, live foreground and background owners, 537 prior retries,
alternate receipt order, reused tasks, restart, wrong boot, missing
receipt, nonregular PID file, FIFO seen_receipts, exact-attempt wake for
XHIGH before substantive work, acknowledged wake latch (routine active
quiet, receipt during an active turn, stale pending LOW and dwell
retention, retirement only at the next observed turn boundary),
obsolete completion ignored, manual
override, interrupted Unknown, failed setter (unavailable + uncertain with
no blind retry), same-thread history, request-mode display, no extra calls,
bounded transient state/lock handling, non-flooding retryable admission
skips, managed-owner guard and post-spawn rollback on start, truthful dead
observer status, and fresh locked history retention on stop.
Live activation in the owner's real conversation remains a separate lead
check after independent review.


Protocol draft evidence preserved separately: bounded experimentalFeature/list
uses the daemon response schema and separates empty wire acknowledgements
from confirmation. Native workspace membership and readback remain unverified
until the next correction and exact qualification.
