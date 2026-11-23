Fix the managed lead registration and completion-recovery waiting boundary.
When post-completion waiting-flag cleanup could not acquire its short control
lock (or when `recover` reconciles a completed turn), a stale persisted
`waiting: true` flag could remain on disk while every prior worker was terminal
and no review wakeup remained. `unio lead-session worker register` now clears
any obsolete `waiting` flag (`waiting` set while `_waiting_on_workers` is
false) before registering the new worker, and returns truthful waiting status,
so registration alone without `worker wait` never resurrects stale waiting
intent. `unio lead-session recover` also runs best-effort post-completion
waiting cleanup when reconciling a `completed` turn. Genuine active waits on
non-terminal workers, unconsumed wakeups, failed/Unknown outcomes, idempotent
replays, ownership locks, STOP and attached-session controls are unchanged. The
canonical managed lead embedding in `unio-install.sh` was regenerated and
verified, and a native mock-transport CLI regression was added to
`tests/unio-lead-session.py`.
