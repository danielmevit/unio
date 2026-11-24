MANAGED-RETIREMENT: add explicit `unio lead-session retire --session ID --reason TEXT`
to retire an exact proved-inactive managed lead session without starting a
replacement session. Reuses the existing workspace owner record, owned lease
lock (`coord/.locks/lead-session.lock`), owner and per-session control locks,
worker terminal receipts, and core turn state; enforces explicit session STOP,
free lease, terminal status on every registered worker, and no unresolved or
unacknowledged turn with no force or override option.

`status` and `recover` report structured and human-readable missing evidence
plus the narrower supported action whenever inactivity cannot be proved,
keeping local process activity and unproved remote turns separate. Retiring
clears `coord/lead-effort/owner.json` while preserving `<session>.json`,
`coord/sessions/<session>.json`/`.jsonl`, partial output, decisions, `Unknown`
outcomes, `stopped`, `coord/STOP`, and account mappings intact; repeated
identical dispositions are idempotent, and subsequent `start` follows normal
owner, budget, and STOP checks. Event-driven AUTO, Ocy, rollout, and desktop
remain separate.

CORRECTION (truthful partial owner clearance): the retirement record is now
persisted with `owner_cleared=false` before the owner record is touched, and
`owner_cleared=true` is written only after the exact owner record (`owner.json`
naming exactly the retired session) was durably removed (unlink plus directory
sync). A refused unlink keeps the owner reservation and the original failure,
leaves the record at `owner_cleared=false`, and refuses with a recovery hint,
so a failed attempt is never reported as a durable owner clearance. A failure
after the unlink (directory sync, durability Unknown) likewise keeps
`owner_cleared=false`; `status` and the `retire` report make an incomplete
clear explicit. An identical retry, or a crash between the two storage writes,
reconciles only the exact old owner and never touches a newer owner. The
strict native lease lock and owner/control lock order, exact owner matching,
active and Unknown refusals, backward-compatible old retirement records, and
the no-forced-cleanup guarantee are unchanged; still zero provider calls and
no started or replayed provider turn.
