# Adaptive lead effort (experimental)

Status: experimental vertical slice for contracts
`docs/development/contracts/0532-ADAPTIVE-LEAD-EFFORT-V1.md` and the
owner correction `...-V2.md`, with the final review corrections of
`0531-ADAPTIVE-REVIEW-CORRECTIONS-V7.md`. First shipped in 0.5.31; 0.5.32
fixes the first owned turn, see
`docs/development/contracts/0532-FIRST-TURN-PERSISTENCE.md`. `unio
lead-session` is an opt-in managed lead session with adaptive requested
effort. The concrete requested effort of each turn (`low` or `xhigh`) is
the primary fact; the adaptive or manual policy that chose it is secondary. It is not a replacement dashboard, it never adopts an unmanaged
TUI or connection, and `unio lead` keeps its existing budget-reservation
meaning. Per V2, this first adaptive interface exposes only AUTO plus
LOW and XHIGH: no intermediate effort levels are choices in adaptive
mode, while advertised sets containing medium/high and fixed legacy
worker/core settings remain compatible.

## What it does

- One managed lead session per workspace, started explicitly by the owner
  with a goal file and model. The session records the workspace, an opaque
  shared-budget label, route, model, baseline effort and Unknown effective
  settings. No credentials or account ids are stored.
- Automatic effort selection: routine coordination turns request `low`;
  substantive planning and review turns request the ceiling (default and
  maximum `xhigh`; `low` is the only other allowed ceiling). The supported
  model efforts are queried exactly once per session on an explicitly
  authorized owned connection (the `model/list` seam); anything not
  advertised — or outside the known rank `low`, `medium`, `high`, `xhigh`
  (for example `max` or `ultra`) — is refused. There is no fallback
  effort. Medium and high may be advertised (legacy models list them)
  but are not selectable in this interface.
- Every turn is one explicit `run` command. The decided effort is sent
  explicitly as the `effort` override of that one `turn/start` on the same
  owned thread. The app-server schema has no effort override on `turn/steer`,
  so an effort change is only ever applied by the next turn start; the
  effective provider-side effort remains Unknown everywhere.
- No inference while waiting: nothing is ever sent automatically. Status,
  effort, worker, stop and output commands open no provider connection at
  all. `run` and `recover` make control RPCs (initialize, account check,
  thread resume/read, and `turn/interrupt` when requested); control RPCs
  are not inference. Only `turn/start` starts a model turn.
- Work kind is never recognized from prose. A turn is `planning` or
  `review` only when the owner passes `--kind`, or `review` when a recorded
  worker terminal wakeup is pending; everything else is `coordination`.
  Worker events are recorded by the owner (`worker register`, `worker
  terminal`); nothing watches workers, and there is no continuous or
  autonomous phase scheduler.
- Each worker terminal event queues at most one review wakeup; the next
  turn without an explicit work kind consumes exactly one wakeup.
  Heartbeat or status polling can never create a wakeup or trigger
  inference.
- Manual override suspends automatic selection until `effort auto` is
  selected again. `effort request` records a pending effort that is applied
  only by the next turn, never mid-turn.
- STOP blocks new turns without killing workers, and nothing resumes it
  automatically. No command in this slice clears a STOP; a stopped session
  stays stopped and a new session must be started explicitly.
- Per-turn decisions (turn id, kind, effort, source, reason) are immutable and
  visible in `status`, together with all limits.

## CLI

```sh
unio lead-session start --goal FILE --model MODEL [--ceiling low|xhigh]
                        [--effort auto|low|xhigh]
                        [--max-requests N] [--max-mappings N]
                        [--transport fake] [--fake-efforts low,medium,high,xhigh]
                        [--json]
unio lead-session run --file FILE --request-id ID
                      [--kind coordination|planning|review] [--reason R]
                      [--turn-wait SECONDS] [--interrupt-drain SECONDS] [--json]
unio lead-session recover [--interrupt] [--drain SECONDS] [--json]
unio lead-session status [--json]
unio lead-session effort show|auto|manual low|xhigh|request low|xhigh [--reason R]
unio lead-session worker register ID|wait|terminal ID [--json]
unio lead-session stop [--json]
unio lead-session retire --session ID --reason TEXT [--json]
unio lead-session output [--after N] [--limit N] [--json]
# existing-session attach (experimental). NOTE the nesting: the command
# is `lead-session attach`; its `attach` subcommand performs the INITIAL
# attachment to an already-running shared-daemon thread, so
# `unio lead-session attach attach ...` is "attach to the existing
# session now" (the double word is deliberate, not a typo).
unio lead-session attach inspect --thread-id ID
                      [--codex-binary BIN] [--sock PATH]
                      [--rpc-timeout SECONDS] [--json]
unio lead-session attach attach --thread-id ID
                      [--ceiling low|xhigh] [--effort low|xhigh]
                      [--reason R] [--budget-label LABEL]
                      [--codex-binary BIN] [--sock PATH]
                      [--rpc-timeout SECONDS] [--json]
unio lead-session attach phase [--thread-id ID]
                      [--effort low|xhigh]
                      [--kind coordination|planning|review] [--reason R]
                      [--codex-binary BIN] [--sock PATH]
                      [--rpc-timeout SECONDS] [--json]
unio lead-session attach manual --effort low|xhigh [--thread-id ID]
                      [--reason R] [--codex-binary BIN] [--sock PATH]
                      [--rpc-timeout SECONDS] [--json]
unio lead-session attach auto [--thread-id ID] [--reason R] [--json]
unio lead-session attach status [--thread-id ID] [--json]
unio lead-session attach detach [--thread-id ID] [--json]
```

Attach subcommand defaults and flag notes: the transport flags
(`--codex-binary`, omitted resolves to the `codex` found on PATH for
the pre-attach `attach attach`/`inspect` commands, while every later
record-bound control re-uses the transport selection persisted in the
attach record — an explicitly GIVEN value, including an explicit
`codex`, is always a real explicit choice that refuses on conflict;
`--sock`, default
the codex home control socket; `--rpc-timeout`, default 8 seconds,
range 0.5..60) select the shared-daemon control transport;
`attach attach --ceiling` accepts `low` or `xhigh` and defaults to
`xhigh`; `attach attach --effort` is optional (an attach without it
changes no settings); `attach manual --effort` is required. The
`--thread-id` flag is optional for every control after the initial
attach (the one active record is selected automatically) and required
for `inspect` and `attach attach`.

- `start` requires an explicit owner goal file (bounded, private, regular,
  UTF-8, at most 8 KiB) and model. `--ceiling` bounds planning/review; in
  this first interface it accepts only `low` or `xhigh` (default `xhigh`).
  `--effort auto` records the ceiling as the baseline requested effort;
  an explicit `low` or `xhigh` starts in manual mode; `medium` and `high`
  refuse as not exposed in this first adaptive interface. `--max-mappings`
  is the explicit provider-turn mapping bound (1..64; the legacy bridge
  default of four is unchanged for non-lead use).
- `run` submits one bounded owner turn (at most 8 KiB). Without `--kind`,
  the turn is review when a wakeup is pending, else coordination. Request
  ids are idempotent: an identical replay returns the recorded result and
  starts no new turn (no `turn/start`, no inference). On the owned
  transport a replay still passes admission (STOP, holds, capacity) and
  makes control RPCs (initialize, account, thread resume, possibly thread
  read); it never waits for or interrupts the recorded turn. Changed
  content refuses.
- The JSON payload separates the submission acknowledgement (`status`:
  accepted/rejected/uncertain), the actual turn outcome (`turn_status`:
  completed/failed/interrupted, or null when no terminal was observed;
  `turn_completed`), the wait (`wait.seconds`, `wait.outcome`: `terminal`,
  `deadline`, `provider_exited` or `replay_not_waited`), any deadline
  interrupt (`interrupt`), restored consumption (`restored`) and the
  observed native exit (`provider_exited`, plus a bounded private
  `stderr_tail` when the owned process died). `delivery` is one of
  `completed`, `failed`, `interrupted`, `rejected`, `uncertain` or
  `unknown`. Exit codes: 0 only for an observed completed turn; 1
  controlled refusal; 2 rejected; 3 uncertain; 4 failed; 5 interrupted;
  6 unknown (accepted, no terminal observed). A process exit or an
  interrupt acknowledgement is never inferred as a turn outcome.

### Waiting, deadline and interrupt (owned transport)

- The owned app-server process belongs to the `run` command and is
  terminated when the command ends; terminating it ends that local
  app-server, so the command keeps it alive while the turn runs.
  `--turn-wait` (default 3600 seconds, 1..86400) bounds that wait.
  `--turn-wait 0` is refused before launch: an asynchronous
  acknowledgement would be killed by the same command.
- At the deadline, `run` sends one `turn/interrupt` with the exact proven
  `threadId` and provider `turnId` (the local schema requires both; the
  `{}` response only acknowledges the request). It then drains terminal
  events for `--interrupt-drain` seconds (default 30, 1..600) and reads
  the provider's own thread state once. An observed `turn/completed` or
  terminal thread status is recorded (usually `interrupted`, exit 5).
  Without one, the turn stays active in the session and the outcome is
  `unknown` (exit 6) — an acknowledgement is not terminal proof. Partial
  output, the original request, the thread and the provider-turn mapping
  are kept; nothing is resent.
- What Codex reports later for a turn whose app-server was killed is
  Unknown (no live evidence in this slice). The run never assumes it kept
  computing or finished.

### First turn and the owned thread lifecycle

The native Codex app-server writes a thread's rollout only with that
thread's first turn. A zero-inference control with codex-cli 0.169.0 showed
`thread/start` returning a rollout `path` that did not exist after 1s or
after a clean exit, and `thread/resume` refusing with `-32600 no rollout
found` even in the process that created the thread. Unio 0.5.31 `start`
created the thread and then closed its process, so the first `run` could
never resume it (the confirmed live failure).

So `start` now checks admission, ownership, the subscription account and
the model catalog, and creates **no thread** (`thread_lifecycle:
deferred`, `thread_id: null`). The first `run` creates the exact thread in
its own process, after every local refusal and right before its first
`turn/start`. It saves the new id under the control lock before sending,
and never resumes it in that process. Later runs resume that same id. No
bootstrap or dummy model request is ever sent.

| `thread_lifecycle` | Meaning | Next `run` |
|---|---|---|
| `deferred` | No thread yet | Creates it with the first turn |
| `started` | Id saved; first `turn/start` not acknowledged | Resumes the exact id. If that refuses, recorded replays still answer and new sends refuse before `turn/start` |
| `acknowledged` | A `turn/start` on this thread was acknowledged | Resumes the exact id |
| `legacy` | State written before this fix | Resumes the exact id. A thread that never ran a turn refuses with the native error and a stop/start hint |

A thread is never replaced after a resume refusal. There is one narrow
exception. If the command that created the thread gets a proven
never-delivered first attempt (a typed rejection or a local refusal), the
thread never carried a turn. The session then returns to `deferred` and
the run payload reports `discarded_unused_thread_id`. Run payloads also
show `thread_created`, `thread_unavailable` and this command's verbatim
`not_sent_reason`.

### Recovering a stale turn

`unio lead-session recover` handles a turn that was acknowledged (its
provider id is proven) but whose end was never observed, on the SAME
thread:

1. It passes normal admission (project STOP refuses), then opens one owned
   process, resumes the exact thread and reads the provider's own turn
   status.
2. A terminal provider status is recorded (exit 0); when `completed` is
   recorded, best-effort post-completion waiting-flag cleanup runs under the
   short control lock (adding a housekeeping warning on contention without
   failing the reconciled result; `failed` and `interrupted` keep existing
   behavior).
3. If the provider still reports the turn in progress, plain `recover`
   changes nothing (exit 6). `recover --interrupt` sends one
   `turn/interrupt` for that exact turn, drains terminal events for
   `--drain` seconds and reads the thread again; it records a terminal
   only from that evidence (exit 0), otherwise it stays Unknown (exit 6).
4. It never sends `turn/start`, never resends the request, never fabricates
   a terminal and never replaces or resets the thread. An unacknowledged
   (`outcome_unknown`, unproven) turn refuses before any process starts.

Session STOP does not block `recover` (it starts no turn); project STOP
does.

### Rejected and never-sent turns

A turn that was provably never delivered — a typed `turn/start` rejection
with no contradicting provider activity, or a local refusal before any
`turn/start` (for example the provider-turn mapping bound) — does not use
up the pending effort request or the review wakeup it would have consumed.
The attempted decision stays visible in `status` with outcome `rejected`,
and the `run` payload reports what was kept under `restored`. Newer
pending, manual/auto or wakeup changes written while the attempt ran are
kept. An uncertain attempt (malformed acknowledgement, lost connection,
contradicting activity) is never restored.

### Session lifetime limits

- A session records at most `--max-requests` request ids (default 64),
  including rejected and replayed attempts; then `run` refuses with
  `request history exhausted`.
- The provider-turn mapping bound (`--max-mappings`, default and maximum
  64) and the core history of 32 recorded turns bound how many turns one
  session can hand over. Reaching the mapping bound returns `rejected`
  (no turn sent) with a note, never `uncertain`.
- To continue past a limit, `stop` the session and `start` a new one. The
  new session starts a new thread; the earlier conversation context is
  not carried over.

- `effort manual` suspends auto; `effort auto` resumes it; `effort request`
  is pending for the next turn only (a newer request replaces an older
  pending one; manual clears it). Both accept only `low` or `xhigh` in
  this first interface; `medium` and `high` refuse.
- `worker register` records a worker (clearing any obsolete persisted
  `waiting` flag when every existing worker is terminal and no wakeup
  remains, so registration alone without `worker wait` never resurrects a
  stale wait while genuine active waits and pending wakeups stay intact);
  `worker wait` marks the lead as waiting; `worker terminal` records one
  terminal event and queues one review wakeup. Duplicate terminal events
  for the same worker refuse.
- `stop` sets STOP. Workers keep running; new turns refuse; there is no
  automatic or manual resume in this slice.
- `retire --session ID --reason TEXT` explicitly retires an exact
  proved-inactive session without starting a new session (zero provider
  calls, zero process signals, no force/override option). It reuses the
  recorded `coord/lead-effort/owner.json`, `coord/.locks/lead-session.lock`,
  `coord/lead-effort/owner.lock`, `coord/lead-effort/<session>.lock`,
  worker terminal receipts, and core turn state: retirement succeeds only
  when the session is the current owner, the owned lease is free, session
  `stopped` is true, every registered worker has a terminal receipt, and
  no turn is `pending`, `running`, or `outcome_unknown`. `status` and
  `recover` report which evidence is missing and the narrower supported
  action whenever inactivity cannot be proved (treating an active local
  lease and an unproved remote/unacknowledged turn separately).
  The retirement is persisted with `owner_cleared=false` before the owner
  record is touched; `coord/lead-effort/owner.json` is removed only when it
  still names exactly this session, and `owner_cleared` becomes `true` only
  after that removal (unlink plus directory sync) succeeded. A failed unlink
  keeps the owner reservation, refuses with the original failure, and leaves
  the record at `owner_cleared=false` — a failed attempt never claims durable
  owner clearance. If the failure happens after the unlink (directory sync),
  the file may be visibly absent but durability stays Unknown and the record
  still reports `owner_cleared=false`; `status` and the `retire` report make
  this incomplete clear explicit. An identical retry (or a crash between the
  two storage writes) reconciles only the exact old owner; a newer owner is
  left untouched. Retiring keeps `<session>.json`,
  `coord/sessions/<session>.json`/`.jsonl` (conversation, partial output,
  control choices, `Unknown` outcomes), session `stopped`, `coord/STOP`,
  and account mappings intact; the historical session remains readable via
  `--session`, and repeated identical `retire` calls are idempotent.
  A later `start` follows normal owner, budget, and STOP checks. Event-driven
  AUTO, Ocy, rollout, and desktop remain separate.
- `recover` reconciles, and with `--interrupt` interrupts, one proven
  stale turn on the same thread (see below).
- `output` reads the bounded ordered journal with explicit gap and
  truncation flags (same limits as managed sessions).

## Ownership, authority and native project admission

- `coord/lead-effort/owner.json` records the one managed lead session per
  workspace. A second `start` refuses while the recorded session is live;
  a stopped session may be replaced by an explicit new start. Unknown or
  mismatched ownership refuses every control operation. `retire` removes this
  record only when it names exactly the retired session, and the session's
  retirement record reports `owner_cleared=true` only after that removal was
  confirmed durable (`false` means the clear is incomplete or its durability
  is Unknown, and the reservation is kept whenever the record is present).
- Project STOP (`coord/STOP`), real installed off holds with expiry semantics
  (`$UNIO_CONF_DIR/off/<agent>`, `$HOME/.config/unio/off/<agent>`), read-only
  compatibility observation of `coord/off/<agent>`, and initialized project policy
  (`coord/work-policy.json`) are enforced before any owned child process spawn or
  turn execution (per contracts V4 and V5). The production `unio lead-session`
  entrypoint exports the resolved configuration to its helper, and direct helper
  use defaults consistently to `~/.config/unio`.
- The registered lead agent in project work-policy must match the expected lead
  (`codex`). Absent, mismatched or malformed policy rejects admission before
  child launch. Arbitrary `--budget-label` arguments or fabricated groups are
  refused; the lead's group is resolved from real policy accounts with strict
  native label validation.
- Under `tier: low` (limit 1), the lead reservation is counted exactly once
  (`active_native + 1 <= cap`). Active native workflows are counted with the full
  native 4096-byte slot metadata bound and fail-closed validation for unreadable,
  oversized or corrupted slot directories and files. If active native workflows
  occupy the group, admission refuses with capacity limit without creating a
  duplicate slot.
- Short policy transaction and owned lease lock: admission acquires non-blocking
  `coord/.locks/lead-session.lock` first, then briefly acquires
  `coord/.locks/work-policy.lock` to check policy and slot counts. It releases
  `work-policy.lock` immediately so other groups are never blocked during lead
  model inference. The owned lease lock is held during command execution.
  Lead and account setters (`unio set-lead`, `unio set-account`) check the
  owned lease lock with non-blocking flock, preventing races with active owned
  lead turns.
- Read-only status, effort query and pending controls make zero provider calls
  and remain accessible even when project STOP is active.
- Provider turn ids validated by acknowledgements are recorded durably
  outside the core and handed explicitly to the next bridge instance. A
  handoff is proven only when it covers exactly the session's recorded
  non-rejected turns with matching generations; anything missing, extra or
  mismatched refuses. An unacknowledged (outcome_unknown) turn can never be
  handed over: the session reopens for inspection only, an identical replay
  still returns its recorded result, and every new turn refuses. There is
  no id eviction, rebinding, automatic resend or new thread.

## Concurrent controls, ownership and diagnostics

- Control-state changes are short locked transactions. A per-session
  control lock (`coord/lead-effort/<session_id>.lock`) is held only for
  the bounded read-modify-write of the control state — never across a
  model/RPC turn — so concurrent commands never wait on an active turn.
- A `run` never writes its stale pre-turn snapshot back: at persist time
  it re-reads the current control state under the control lock and merges
  only its own effects (proven provider mappings, its immutable decision
  records, its at-most-one pending-effort consumption and at-most-one
  wakeup consumption). A pending effort request, worker terminal wakeup
  or STOP arriving during an active turn therefore survives; a pending
  effort arriving after the current turn's decision applies only from
  the next turn on.
- Mutating controls (`run`, `effort auto|manual|request`, `worker`,
  `stop`) require the current workspace owner session recorded under
  `coord/lead-effort/owner.json`, even when `--session` is supplied
  explicitly. Read-only `status`, `output` and `effort show` stay
  available for a retired session but are explicitly labelled
  `historical: true`.
- An explicit typed provider rejection on initialize/account/model/thread
  operations is a controlled refusal that preserves the method, code and
  bounded reason — never a raw traceback. Typed `turn/start` rejection
  stays distinct from missing or uncertain acknowledgements.
- If the owned process dies mid-turn, the wait stops promptly (no busy
  loop until the deadline), the final buffered terminal events and a
  bounded private stderr tail are drained, the outcome stays
  `unknown` with `provider_exited: true` (exit 6), and no terminal status
  is ever inferred from the process exit. Use `recover` afterwards.

## Permissions, approvals and owner setup

- The owned connection answers every provider server-to-client request
  (command, file-change and permission approvals, user-input and tool
  requests) with an error (`-32601`). Nothing is auto-approved.
- `thread/start` sets no sandbox or approval policy, so the turn inherits
  the user's own Codex configuration. Whether a managed lead turn can run
  a command such as `unio run ...` without an approval prompt depends on
  that configuration; a turn that needs an approval will see it rejected.
  Unio does not widen permissions, and this slice does not change Codex
  settings.
- Owner setup: a ChatGPT-subscription Codex login (`account/read` must
  report `chatgpt`; `OPENAI_API_KEY`/`CODEX_API_KEY` in the environment
  refuse), an initialized project policy whose registered lead is `codex`
  with a real account group, and no other Codex lead session open on that
  account. Close any existing AI CLI lead session before a separate
  terminal-driven managed trial.
- Live evidence (0.5.32 candidate, owner-authorized): three tiny real turns
  completed through codex-cli 0.169.0 with requested `gpt-6.1-sol` and
  requested LOW, XHIGH, LOW, with zero bootstrap turns. They span two
  managed sessions: a test-harness error, not a product failure, stopped
  the first session after its LOW turn, and the second session ran XHIGH
  then LOW on one native thread. A full LOW→XHIGH→LOW sequence on one
  thread was not run live. Live `turn/interrupt`, approval handling,
  stale-turn reporting after a killed app-server, native persistence after
  an interrupted first turn and the effective model/effort are Unknown.

## Honest boundary of this slice

Native project policy admission, STOP, off-holds, tier slot counting with 4096-byte
metadata bound and fail-closed validation, strict label validation matching native
policy, lock-backed owned lease and the owned app-server connection lifecycle are
wired and verified via executable fake app-server and genuine offline policy
fixtures (contracts V4 and V5).
Deadline interrupt, recovery and rejected-attempt restoration are exercised the
same way: the executable fake app-server only progresses a turn while its own
process lives, so a killed turn stays in progress unless an explicit interrupt
or the provider's own thread state ends it.
Automated tests and checks make no real model calls and use no billing or
credentials. Apart from the three owner-authorized live turns described
above, real Codex behavior, paid credits/billing and cross-workspace or
unmanaged visibility remain Unknown.

## Existing-session attach (shared daemon, experimental)

The `attach` subcommands extend the SAME controller to an existing,
already valuable conversation that lives on the CURRENT RUNNING shared
Codex app-server daemon, without restarting, forking, replaying or
summarizing it. They speak only to that daemon through `codex
app-server proxy`, which is a raw stdio-to-unix-socket byte pump; the
daemon's control socket is a websocket listener, so the connector
implements the minimal RFC 6455 client on top of the proxy (HTTP
`Upgrade` handshake, masked TEXT frames out, unmasked frames in, one
JSON-RPC message per frame). This exact transport was diagnosed from
the official 0.169.0 sources and proven live on 2026-11-16 with
bounded zero-inference probes: an `initialize` handshake plus a
`thread/loaded/list` metadata call both answered on the running daemon,
with zero model calls, zero account reads and no thread resumed.

- `unio lead-session attach inspect --thread-id ID` is READ-ONLY: it
  reports whether the exact requested thread is loaded in the shared
  daemon, its status (idle, active, notLoaded, systemError), the
  native requested effort it currently records and whether effort
  control is tested, available, unavailable or uncertain. It never
  resumes, starts or creates a thread, and it works during a STOP
  (it explains the STOP instead of enforcing it). It is read-only on
  disk too: `inspect` (and `status`) never create, chmod or write
  `coord/lead-session-attach/` — an absent attach store is reported
  honestly as "no record" and stays absent.
- `attach attach --thread-id ID` performs the explicit initial
  attachment. Native admission runs first (project STOP, off holds,
  the configured registered lead, account-group mapping, tier slot
  counting that counts the lead exactly once and the owned lead lease),
  then the workspace checks refuse a duplicate attachment, a second
  concurrent attached thread and an unstopped managed owned lead. The
  thread must be loaded in the daemon, acknowledged with the exact
  requested id and IDLE; a running turn is never touched, interrupted
  or relabelled. `--ceiling low|xhigh` (default `xhigh`, the top of
  this first interface) is the promised automatic bound persisted with
  the attach record. An optional `--effort low|xhigh` requests the
  effort for FUTURE turns through one `thread/settings/update` whose
  params are exactly `threadId` and `effort`: the requested level must
  not exceed the requested `--ceiling` and must be advertised by the
  thread's own native model (`model/list`, read-only) or the attach
  refuses with no record and no settings call. When the optional
  effort IS acknowledged, the record persists the FRESH post-apply
  native anchor (a failed post-apply reread persists an explicitly
  Unknown anchor, never the stale pre-apply value), so a later native
  manual change back to the pre-attach level is still detected. The
  transport selection of this command (`--codex-binary`, `--sock`) is
  persisted with the record and governs every later phase/manual
  control (see the transport paragraph below).
- `attach phase` is the explicit cooperating-lead signal:
  `--kind coordination` requests low, `--kind planning` or `--kind
  review` request EXACTLY the persisted ceiling recorded at attach
  (never a per-command default), and an explicit `--effort low|xhigh`
  requests that concrete level only within the same promised bound —
  a request above the configured ceiling refuses instead of silently
  exceeding it. Native manual changes take precedence: before every
  apply the freshly read native effort is compared with the record's
  last acknowledged request and last observation, and a detected
  native manual change suspends AUTO and refuses to overwrite it. A
  suspended automatic phase STAYS suspended across commands: every
  later `phase` signal (kind or explicit) refuses with NO setter and
  NO pending automatic write until the owner explicitly re-enables
  with `attach auto`. A running turn is never relabelled; the request
  is shown as pending and applies at the next explicit idle `phase`
  command. When THAT later command carries no explicit `--kind` and no
  explicit `--effort`, the queued pending choice itself is consumed and
  applied (an explicit new choice intentionally wins, and a queued
  choice is never silently replaced by the coordination default or
  dropped at a still-active boundary); the consume revalidates the
  persisted ceiling, the manual pin/suspension state, admission (STOP
  and holds) and the thread's model advertisement at the apply
  boundary, and the queued level stays separate from the current
  requested level until it applies. The requested level must be
  advertised by the thread's own
  native model (`model/list`, read-only); medium and high are never
  substituted for low or xhigh.
- `attach manual --effort low|xhigh` is the explicit owner manual
  override: it applies one concrete owner level for future turns (the
  same advertisement check applies) AND pins/suspends automatic phase
  selection until the owner re-enables it with `attach auto` — the
  owner requirement that a manual choice keeps winning over every
  later automatic signal. It is distinct from the one-off cooperating
  lead phase signal, it works while AUTO is suspended (the owner, not
  the stored flag, is the authority) and it is the one explicit path
  that may exceed the configured ceiling — always reported in its
  output, never silent. During a running turn it pins without any
  settings call and applies at the next explicit idle invocation.
- `attach auto` re-enables AUTO control and lifts an owner manual
  pin. An owner re-enable acknowledges AUTHORITY to continue, never
  delivery: an earlier Unknown attempt keeps its uncertain
  acknowledgement on the record (an `owner_acknowledged` timestamp is
  kept separately) and its byte-identical journal receipt; it never
  becomes a successful delivery because the owner chose auto.
- `attach status` is a zero-connection local record view: the last
  requested effort with its acknowledgement (acknowledged, typed
  unavailable, or preserved uncertain with its separate owner
  authority acknowledgement), any pending request, any owner manual
  pin, whether AUTO is on or suspended, the last observed native
  effort and the always-Unknown effective effort. The concrete
  requested level comes first, the AUTO control state second, and the
  effective provider effort is always Unknown. Like `inspect`, it is
  read-only on disk: it never creates, chmods or writes the attach
  store, reports an absent store honestly and refuses instead of
  silently repairing a present but unsafe (non-private) store.
- `attach detach` releases the record; the shared daemon and the
  owner TUI are never touched. Detach also works during a STOP.

Every settings attempt also keeps a durable, crash-aware two-line
receipt in the thread's append-only attempt journal
(`coord/lead-session-attach/attempts-*.jsonl`, 0600, bounded): durable
room for BOTH lines is reserved BEFORE the attempt — the entry count
and the byte headroom for the intent line plus the bounded worst-case
serialized result line (JSON escaping and multibyte error text
included) — so every capacity-bound refusal happens BEFORE the
mutating RPC and is truthfully zero calls. The intent entry (requested
effort, exact thread id, request timestamp) persists before the RPC —
a refusal to record is a refusal to call — and the result entry
records the actual acknowledgement (acknowledged,
rejected-unavailable or Unknown) afterward, with the provider error
bounded to VALID UTF-8 BYTES at a character boundary (never by
character count), so a multibyte rejection message keeps a valid
bounded receipt and the rejection stays a rejection instead of
turning into an 'invalid journal' failure. Old
unknown/rejected/acknowledged attempts stay separate from the current
control state and byte-identical through re-enables, later successes,
detaches and re-attaches; nothing is ever truncated, deleted or
rewritten, and a full journal refuses new attempts instead of dropping
history. Should a result receipt nevertheless fail to persist after
the request crossed the wire, the failure is reported truthfully as
happening AFTER the request with the attempt outcome Unknown — never
as 'no settings call was made'; the visibly dangling intent then
blocks further updates until the owner resolves it explicitly; no
completion is invented. Every journal entry, record and record
FILENAME is identity-bound to the exact request: an entry or record
is trusted only when its own stored thread id matches the requested
thread, its own stored workspace is this workspace and its hashed
filename matches its content; a wrong-id, wrong-workspace, misnamed,
misplaced or foreign valid-shaped record (or journal) refuses BEFORE
any mutating RPC with zero settings calls, never silently selects
another record, thread or endpoint, and is never 'repaired' by
copying, rewriting or deleting evidence — the genuine v1 prototype
record migration for this exact thread and workspace keeps working
and restoring or archiving the right file deliberately resumes
control.

Transport selection is persisted and honoured. The codex binary and
control socket used at the initial `attach attach` are saved with the
record: every later record-bound control (`phase`, `manual`) re-uses
that exact selection by default, so omitted later flags cannot silently
talk to a DIFFERENT local daemon or spawn a default `codex` from PATH
when the attachment was made through another binary or socket. An
endpoint that explicitly conflicts with the persisted selection refuses
with zero settings calls until the owner deliberately detaches and
re-attaches; repeating the SAME flags as the attachment stays allowed,
and explicitness is decided by whether the flag was GIVEN, not by
comparing its text against the default binary name — an explicit
`--codex-binary codex` is a real explicit choice that must not be
silently absorbed by a saved custom endpoint.
Two honest qualifications: the saved selection is a NAME preserved only
by convention — an implicit `codex` PATH default is resolved again at
every command (the native CLI keeps updating normally on PATH; there is
no binary-hash, version or allowlist check, and continuity of an
implicit default across installations cannot be established), and the
connector NEVER starts a daemon, fallback server or extra history — the
record-bound control only spawns its own `codex app-server proxy` child
to the persisted endpoint. `inspect` keeps free transport flags: it may
look at another endpoint on purpose (it is the pre-attach exploration
command).

Store purity and this slice's limits. Only mutating writes (attach,
phase, manual, auto, detach) create or change
`coord/lead-session-attach/` (private 0700, records and attempt journal
0600, fail closed on unsafe paths and recording failures);
`inspect`/`status` and every pre-record refusal leave the filesystem
exactly as they found it, and an absent store stays absent under a
STOP. This slice remains the FUTURE-TURN, explicit-phase slice: control
happens only at explicit `attach phase`/`manual` command boundaries and
applies only to FUTURE turns of the attached thread — it is distinct
from a full AUTO scheduler (no continuous monitoring, no per-turn phase
classification) and from mid-turn control (a running turn is never
relabelled, interrupted or steered).

Honest boundary: the TUI keeps full manual control and its manual
turns are not Unio-admitted turns; effective model, service tier and
effort stay Unknown; no continuous manual-change monitoring exists
while no command is connected (the comparison happens at each command
boundary); a typed settings rejection is `unavailable`, a timed-out
update is `uncertain` and is never retried blindly. A proxy EOF is
diagnosed by its ACTUAL stage: an exit before the websocket handshake
completed means the transport is unreachable, a close after the
completed handshake means the daemon connection dropped mid-RPC — the
stage is never misreported. The opt-in 0534 automatic controller (below)
adds hands-free effort switching driven by exact worker-attempt events;
full per-turn classification from model output remains deliberately
absent (no model text ever sets policy), and broader mobile/dashboard/
desktop ownership and the Rust pilot stay separate follow-ups. Attach state is strictly additive under
`coord/lead-session-attach/` (0700, records and attempt journal 0600)
and never rewrites the owned session state under `coord/lead-effort/`.

## Automatic effort on the existing thread (0534, experimental)

`unio lead-session auto ...` is the OPTIONAL automatic controller on top of
the 0.5.33 attach connector. It is not a new alias for the manual phase
commands: once the owner has enabled it at an IDLE exact-session boundary
of the SAME already-attached native thread, it observes the native
lifecycle without per-turn lead commands and drives the REQUESTED effort
low/xhigh of that one thread.

- `auto start --thread-id ID` is the explicit owner opt-in. It enforces the
  active managed-owner guard (`coord/lead-effort/owner.json`), admission
  (STOP, off holds, lead registration, group capacity, the owned lease),
  and auto-journal capacity before spawning ONE observer child in its own
  process group. It reuses the existing attach record (or creates one at an
  idle boundary with ZERO settings calls; the thread must be loaded and
  idle — a running turn refuses the start and is never touched), verifies
  the observer's launch acknowledgement (PID + kernel start time), and on
  any post-spawn launch or journal failure terminates the spawned child and
  clears the running record so no orphaned observer or false running state
  remains.
- `auto status` is local-only (zero connections): it checks whether the
  recorded observer process is actually alive (`observer_alive`) and shows
  the mode (`automatic`, `observer dead`, `suspended (owner|native|stop|journal_full)`,
  or `disabled`), a structured `condition` distinguishing expected temporary
  state/lock/admission refusals from unsupported transport and uncertain
  setter outcomes, the concrete current REQUESTED effort with its source
  and acknowledgement, the queued pending choice, the native observed
  anchor, the exact worker-attempt evidence, the feature probe and
  `effective: Unknown` — a dead observer never displays as running
  automatic effort.
- `auto stop` signals ONLY the controller's own observer process group and
  reloads the controller record under its lock after observer exit so
  concurrently saved observer history is retained; the shared daemon, the
  owner TUI, workers and the attach record are never touched.
  `auto manual [--effort low|xhigh]` suspends automatic mutations (with
  `--effort` it applies one concrete owner level through the 0.5.33 owner
  manual override and pins automation off). `auto resume` is owner
  AUTHORITY only — it never claims retroactive delivery of an earlier
  Unknown attempt.

Execution lifecycle: each poll cycle is one bounded burst — the
observer's own `codex app-server proxy` child, `initialize`, one
metadata-only `thread/read (includeTurns false)`, one metadata-only
`thread/turns/list (limit 1, desc, itemsView notLoaded)`, a cached
read-only `experimentalFeature/list` probe (bounded typed pagination,
never toggled), a read-only scan of the local attempt evidence, and
at most ONE mutation. The mutation is always the existing guarded
setter `thread/settings/update (threadId, effort)` with the new source
name `auto`, journaled intent-before-RPC through the unchanged attach
attempt journal (the capacity-bound refusal before any settings call is
preserved). The setter requires readback confirmation: wire acknowledgment
is distinguished from confirmed matching native requested effort on the
exact idle thread and workspace identity; stale, absent, or mismatching
readbacks stay uncertain without blind retries or further automatic writes.
At an idle boundary a safe decision is applied concretely: LOW only while waiting on a verified currently waiting
attempt linked to this explicitly attached owner and current workspace
(after a known completed turn and sustained quiet idle polls — idle
without workers never lowers to LOW), and XHIGH for the next substantive
turn after a matching exact receipt. While a turn runs, an
already-decided choice is only QUEUED as the attach record's pending
choice — the running turn is never relabelled, and no setting is
claimed to take effect before its actual idle acknowledgement — and a
queued pending field is intent only: it is consumed at the next idle
boundary, never while a latched wake is outstanding (a stale pending
LOW can never erase the XHIGH). A routine active or unseen turn never
selects or queues XHIGH on its own — no `turn_in_progress` promotion
exists; mere activity only resets the quiet count. The exact-receipt
wake is latched: it survives routine activity, turns missed between
polls, apply deferrals, nonacknowledged native results and stale
pending choices, and retires only after the concrete acknowledged
native requested level for the wake target (clamped to the ceiling)
plus a subsequent observed turn boundary — never on intent or an
unanswered/failed setter alone (`unavailable` is not application).
Identical decisions and settled
(requested, ack) pairs are never re-sent (a dwell bounds mutating
attempts); retryable admission skips and transient state/lock refusals
stay bounded, report their condition without crashing or filling
`auto-attempts-<hash>.jsonl` one row per poll, and a quiet observer costs
exactly one bounded read burst per
cycle and no extra calls.

Exact activity evidence (no model text ever sets policy): active runs
are discovered from the validated 0.5.34 scoped ownership records
`coord/reports/.owners/<worker>/<task>.own` (written for BOTH foreground
and background runs, carrying `schema_version`, `boot_id`, shell and
optional provider identity) plus public background
`coord/reports/<task>.own`/`.pid` when present (always read via
nonblocking regular file reads), bound with same-generation verification
to `coord/retries/<task>/state.json` and tracked in a bounded watched-attempt
lifecycle independent of historical task directories in `coord/retries/`.
An immutable per-attempt terminal receipt
`coord/results/<worker>/<task>.attempts/<id>.json` wakes XHIGH once per
watched exact generation before substantive continuation (seen receipts
use chronological FIFO retention, never lexicographic eviction); a
receipt for a superseded id is obsolete and ignored; stale (wrong boot
or dead owner), unresolved (missing receipt), ambiguous, malformed
(such as a nonregular PID file), or over-bound evidence exposes Unknown
with switches pending — never inferred from generic log text. An attempt's
exit code (including 0) is reported only as its exit, never treated as
accepted delivery. Rollout files, envelopes, tool output and model text
are NEVER read by the controller.

Permissions and boundaries: the observer may only use the guarded
connection allowlist (metadata reads plus the single future-turns
settings update); `turn/start`, `turn/steer`, `turn/interrupt`,
`thread/resume`, `thread/start`, `thread/fork`, any rollout read and any
feature toggle (`experimentalFeature/enablement/set`) are unreachable.
Same-thread retention: every thread-scoped RPC carries the exact attached
thread id; the controller never adopts a newly loaded or forked
session. While project STOP is active the observer makes NO connection
and NO mutation at all, and when STOP lifts, mutations stay paused until
the explicit `auto resume` (STOP never auto-resumes). Native manual
changes suspend automation on a fresh reading outside the
acknowledged/observed anchors and are never overwritten. The effective
provider effort remains Unknown everywhere; `step_model_switching` is
only probed read-only (observed underDevelopment/disabled) and reported
honestly. Uncertain or dangling setter attempts keep their receipts, are
never blindly retried, and block until the owner resolves them.

State is strictly additive under `coord/lead-session-attach/`
(`auto-<hash>.json`, `auto-attempts-<hash>.jsonl`, a bounded observer
log; 0700/0600, identity-bound to the exact thread id and workspace).
The 0.5.33 attach records, their journal and all existing readers are
unchanged.

Test limits: the suites (`tests/unio-lead-session-auto.py`,
`tests/unio-lead-session-auto-native-events.py`, and
`tests/unio-lead-session-auto-lifecycle.py`) drive the real CLI and
packaged `unio` runtime (`unio-install.sh`) against a deterministic fake
`codex app-server proxy`, mocked workers, and real/hand-built 0.5.34
ownership and receipt layouts (foreground and background owners, idle
without workers, 537 prior retries, alternate receipt order, reused
tasks, restart, wrong boot, missing receipt, nonregular PID file, FIFO
receipt tracking, transient state/lock contention, non-flooding
admission skips, managed-owner exclusion, start rollback, dead observer
status, and concurrent stop history retention); they never edit the owner's real Codex thread, send a
model turn, flip feature flags or change live settings in a real session,
and make no provider, account or model call. Actual live activation in
the owner's real conversation is a SEPARATE lead check after independent
review. Broader mobile/dashboard/desktop ownership and the Rust
supervisor pilot stay separate.

## Upgrading and rolling back

- State written by 0.5.31 is read as `legacy`. A legacy thread that never
  ran a turn refuses with the native error; stop it and start a new
  session.
- 0.5.31 cannot read control state written by 0.5.32: it fails closed and
  refuses a new `start`. A safe rollback needs the matching 0.5.31 binary
  and a backup of the project state taken before the upgrade, restored
  only while the managed lead is idle and every turn is reconciled.
  Without such a backup, keep 0.5.32, or use 0.5.31 only in a separate
  isolated trial project.
- Do not delete or casually move `coord/lead-effort/`, override STOP, or
  replace an owner whose ownership or pending turn is unresolved; that
  state is the history and evidence. There is no automatic migration,
  downgrade or retry.

## Components

- `tools/lead-effort.py` — importable adaptive effort policy (query once,
  rank and ceiling, manual/pending controls, wakeups, immutable decisions).
- `tools/lead-session-policy.py` — native project policy admission, STOP, off holds,
  tier slot counting, lock-backed lease and setter guards.
- `tools/managed-lead.py` — managed lead session core (unchanged).
- `tools/managed-lead-codex.py` — owned Codex bridge with opt-in per-turn
  effort and explicit handoff; legacy defaults preserved, except the
  intentional V7 change that local mapping-capacity exhaustion returns
  `rejected` (known non-delivery) instead of `uncertain`.
- `tools/lead-session-codex.py` — owned Codex connection lifecycle and notification
  pumps.
- `tools/lead-session.py` — the `unio lead-session` CLI controller.
- `tools/lead-session-attach.py` — existing-session attach connector:
  the websocket-over-proxy shared-daemon transport, the strictly
  additive attach record store with the append-only attempt journal,
  the inspect/attach/phase/manual/auto/status/detach controls, and the
  additive 0534 metadata operations (`read_latest_turn`,
  `feature_probe`, the `auto` journal source).
- `tools/lead-session-auto.py` — the optional 0534 automatic effort
  controller for the same attached thread (owner-opt-in observer,
  exact-attempt worker evidence, guarded setter, manual/STOP precedence).
- Tests: `tests/unio-lead-effort.py`, `tests/unio-lead-session.py`,
  `tests/unio-lead-session-codex.py`, `tests/unio-lead-session-policy.py`,
  `tests/unio-lead-session-attach.py`, `tests/unio-lead-session-auto.py`,
  `tests/unio-lead-session-auto-native-events.py`,
  `tests/unio-lead-session-auto-lifecycle.py`,
  `tests/unio-managed-lead.py`, `tests/unio-managed-lead-codex.py`.
