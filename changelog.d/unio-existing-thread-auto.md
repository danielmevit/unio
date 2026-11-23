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
files, envelopes or model text; worker completion evidence is only the
exact registered native attempt id in coord/retries/<task>/state.json plus
its immutable terminal receipt under coord/results/<worker>/<task>.attempts/
(the validated 0.5.34 startup/wait binding layout, read-only local observed
state). A matching terminal receipt queues/applies XHIGH before substantive
continuation; obsolete (superseded-id) receipts are ignored; an attempt
without receipt and live ownership is interrupted-Unknown and keeps the
switches pending with an actionable status (the original cap exit and
evidence are preserved; exit zero is never treated as accepted delivery).
At an acknowledged idle boundary the controller selects concrete requested
LOW while waiting and XHIGH for the next substantive turn, through the
existing guarded thread/settings/update setter with the new `auto` source
(intent journaled before the RPC; the capacity-bound refusal before any
settings call is unchanged). While a turn runs the choice is only queued as
pending (the running turn is never relabelled). STOP means no connection and
no mutation, never auto-resumed; native manual changes and `auto manual`
pin/suspend automation; `auto resume` is authority only. Additive attach
surface: metadata-only read_latest_turn, read-only feature_probe, the `auto`
journal source. Effective provider effort remains Unknown; no feature flag
is flipped; no turn/start, thread resume/start/fork, no new thread, no
extra inference during a wait. Proven by tests/unio-lead-session-auto.py and
tests/unio-lead-session-auto-lifecycle.py (deterministic fake transport,
offline fixtures): LOW waiting, exact-attempt wake for XHIGH before
substantive work, obsolete completion ignored, manual override,
interrupted Unknown, failed setter (unavailable + uncertain with no blind
retry), same-thread history, request-mode display, no extra calls,
bounded transient state/lock handling, non-flooding retryable admission
skips, managed-owner guard and post-spawn rollback on start, truthful dead
observer status, and fresh locked history retention on stop.
Live activation in the owner's real conversation remains a separate lead
check after independent review.
