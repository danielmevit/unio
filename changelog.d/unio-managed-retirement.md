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
