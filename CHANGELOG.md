# Changelog

Release notes for Unio. Between releases, each task writes a short
fragment in `changelog.d/`; the fragments are rolled into this file when a
version is released.

## 0.5.36 — focused save inspection — 2026-12-05

- Save inspection removes a duplicate metadata pass while retaining full validation of the selected save.
- The save lookup tests run from a source archive without private Git history.
- This release includes the Apache-2.0 licensing and attribution already on the main branch.

## 0.5.35 — automatic lead effort and managed recovery — 2026-11-30

- Opt in to automatic Low and XHigh on a supported, already open Codex conversation. A verified worker wait selects Low. An exact worker completion selects XHigh for a future turn, within the owner’s ceiling.
- Confirm requested effort against the loaded thread and its physical workspace. Keep uncertain updates and owner choices visible. A routine turn alone leaves the current setting in place.
- Add quick onboarding, clearer managed-session recovery, current Copilot proposal compatibility and worker branch safeguards.

All 137 release checks and seven isolated installation checks passed. A live Codex conversation reported XHigh → Low → XHigh using a local test worker. See [what changed and how to try it](docs/RELEASE-0.5.35.md).

## 0.5.34 — reliable worker launches and clearer failure reports — 2026-11-23

- Background runs report when the runner has acknowledged startup. Use `unio wait TASK` to get the exact attempt's recorded exit. It can also wait for several tasks, return after the first result, or apply a deadline.
- Failure reports retain the worker's real exit and show interrupted Git operations and likely quota or balance problems when there is evidence. Quota hints leave manual holds under your control.
- Verification locates damaged run-history records by file and line number, without displaying their contents or altering the history.
- Task reports can include a short integration handoff. Worker guidance explains how to report a blocked Git operation.

Independent scoped reviews, the lead assessment, all 130 release checks and six private installation checks passed. See [what changed and how to test it](docs/RELEASE-0.5.34.md).

## 0.5.33 — focused checks and existing-session controls — 2026-11-16

- Select focused development-check lanes, list their exact commands and record per-command timings. The default full gate retains the original coverage; partial and fixture runs identify themselves clearly.
- Connect the experimental lead controls to an already-open Codex conversation on its running shared server. Keep the same thread and history while requesting LOW/XHIGH for future turns through explicit phase signals.
- Honour manual choices, persisted ceilings and queued effort changes. Keep unknown/rejected setting attempts in bounded journals, make inspection read-only, and reuse saved connection settings.
- Expand the command guide with the actual controls, flags and defaults.

Focused checks, fresh current-code Gemini HIGH review and the existing OpenAI lead assessment passed. The combined full gate and six private-installation checks passed. Live effort-setting acceptance and a complete automatic scheduler remain unverified. See [scope and limits](docs/RELEASE-0.5.33.md).

## 0.5.32 — managed lead startup and truthful completion — 2026-11-16

- Fix the first turn of the experimental owned Codex lead: prepare the session without an empty provider thread, then create the thread alongside its first real turn. Later turns resume that exact thread. There is no bootstrap model request, input resend or silent replacement after a resume failure.
- Keep a genuinely completed turn's exit 0 and completed JSON when post-completion waiting cleanup cannot acquire its lock; emit a bounded warning. Failed, interrupted and unknown work keeps its own outcome.
- Explain safe rollback for the newer control state, concrete requested effort first, and the remaining display-only stale-waiting limitation.

Focused checks, fresh-context Opus 5.5 XHIGH reviews and the existing OpenAI lead assessment passed. The worker reviewers used the same AI lab as the authors; this is not cross-lab worker coverage. The owner-authorized native smoke completed three requests LOW/XHIGH/LOW across two managed sessions after a lead test-checker mistake; the last two showed requested XHIGH→LOW on one thread. Effective settings remain Unknown. The full quality gate and six private-installation checks passed; runtime, installer and test bytes stayed unchanged through release preparation. See [scope, evidence and limits](docs/RELEASE-0.5.32.md).

## 0.5.31 — clearer lead controls and durable review defaults — 2026-11-15

- Inspect implementation-task scope before spending a worker run with `unio verify WORKER TASK --preview [--json]`. It runs no declared checks or provider and does not establish admission, delivery, verification PASS or acceptance.
- Use the experimental, opt-in `unio lead-session` Codex backend for explicit turns with requested LOW or XHIGH effort. The current requested level is primary; adaptive/manual policy and queued next-turn changes are separate. Waiting and uncertain delivery are labelled honestly. This does not adopt an existing AI CLI or provide a complete autonomous scheduler.
- Keep owned turns alive until completion or a configured deadline. Exact-thread interruption and recovery preserve partial work and distinguish acknowledgement, process exit and observed terminal state. Rejected requests retain pending effort and review wakeups; unknown ownership fails closed.
- Use Fast, Balanced and Thorough as public work-pace names. Legacy `yolo` input and stored schema-1 values remain compatible; pace does not grant permissions.
- Carry review and budget guidance into new projects through the managed `LEAD-REVIEW-POLICY.md`, fresh lead templates and an idempotent project-startup pointer. Prefer OpenAI↔Claude/Opus review, delegate substantial work when the lead has little allowance, and label a fresh same-model/higher-effort fallback honestly as same-lab. Preserve stronger project approvals and existing custom configuration. These are cooperating-lead defaults, not an automatic reviewer selector.
- Record installed Vibe and Antigravity CLI versions as provenance rather than rejecting an unlisted version. Actual model, argument, effort and protocol failures still fail. Starter guides distinguish ordinary fixed-effort sessions from an explicit managed-lead trial.

Fresh current-code correction review, the lead assessment, the full combined quality gate and six isolated installation checks passed. Managed-lead controls remain experimental and live-provider behavior is unverified. See [scope, evidence and limits](docs/RELEASE-0.5.31.md).

## 0.5.30 — review evidence and bounded archive maintenance — 2026-11-14

- Prepare exact code packets before separately assigned report-only reviews; bind complete verified reports to those packets and inspect their freshness with `unio reviews --reports`. Semantic verdicts, findings, coverage and native readiness remain separate; attachment never grants owner acceptance.
- Preserve other workers' pending review evidence and publish complete local packets and report links atomically under native worker locks. Include a portable genuine 0.5.29-reader regression fixture.
- Configure the explicit worker archive application's shared deadline with `UNIO_SAVE_ARCHIVE_TIMEOUT` (1..900 whole seconds, default 60). Keep the plan's 30-second bound, integrity checks, caps and explicit confirmation; no automatic cleanup or retry.
- Preserve confirmed login context and require fresh actual authentication evidence before repeating a login request. Add a reusable lead-to-Fable product research prompt with roadmap context and explicit model selection.

Independent scoped current-code reviews, the lead composition assessment, the full combined quality gate and an isolated installation with six offline smoke checks passed. The original failed gate and corrected completion assertion remain documented. See [scope and limits](docs/RELEASE-0.5.30.md); official assets identify publication and distribution.

## 0.5.29 — clearer setup and reusable launch recipes — 2026-11-13

- Add optional `unio routes` inventory/show/compile for typed Vibe3.1.1/GLM5.3 launch recipes. Compilation is offline/read-only and emits one existing `agents.conf` entry for deliberate manual use, with canonical adapter bounds and safe input/path handling. Requested settings remain separate from effective Unknowns, account grouping and actual access.
- Give fresh installs neutral lead instructions, conditional CodeGraph guidance and supported score/experience commands. Preserve existing custom MASTER templates and project routers; reject unsafe template targets. Correct the medium coordination-tier label while keeping balanced work mode distinct.
- Explain recognized Vibe setup failures using bounded fixed text and allowlisted aliases/arguments. Raw upstream messages, credentials and available-model lists are not copied; real exits, Unknown usage and limit classifications stay intact.

Independent scoped source reviews, the lead composition assessment, the single full combined quality gate and the isolated installation check passed. See [scope and limits](docs/RELEASE-0.5.29.md); published assets identify the official source and distribution.

## 0.5.28 — installation and startup safety — 2026-11-13

- Refuse accidental sourcing of the installer before installation writes or caller-shell changes; print a quoted command that works with paths containing spaces.
- Publish the main runtime through a private staging file and atomic file replacement, preserving existing readers and the previous runtime on pre-publication failure.
- Preserve existing live or Unknown Git index locks and refuse worker startup before provider invocation instead of deleting a potentially active writer's lock.
- Append a distinct dated startup-refusal explanation to the task report and log when Git-lock or Gitdir checks stop a background child before provider launch.
- Keep test fixtures under explicit scratch/TMPDIR destinations and keep the README's stable-release link current without a hardcoded version.

See [release scope and limits](docs/RELEASE-0.5.28.md). The full combined quality gate and isolated installation checks passed. Independent scoped reviews and the lead assessment completed; official assets identify delivery.

## 0.5.27 — recovery and checkpoint maintenance — 2026-11-12

Admission diagnostic tests now use a bounded content-test window while retaining explicit deadline checks. Production admission behavior is unchanged; the historical timeout cause remains unproven.

- Produce explicitly incomplete context handoffs from bound failed report-only runs, preserving failures and strict acceptance gates.
- Preview and explicitly confirm archival for an inactive worker's unclaimed checkpoints, including its latest, without deletion or changes to ordinary retention.
- Report actual moved/remaining/Unknown state after archive helper, bookkeeping or receipt failures; preserve exact IDs and restore access.
- Package compact worker/reviewer startup cards and add short native prompt pointers while retaining original task bytes and custom project guides.
- Diagnose experience-binding drift precisely and document original-profile, final-assessment and inherited-scope workflow requirements.

See [scope and limits](docs/RELEASE-0.5.27.md). The required combined gate passed, scoped independent reviews and the lead assessment completed, and the private installation recovered context from a real failed Fable task. No measured token-saving or bug-free claim is made.

## 0.5.26 — host reliability, recovery and CLI awareness — 2026-11-11

- Check the physical Windows volume backing WSL before admitting work; refuse known-critical space and preserve Unknown observations.
- Reconcile current interrupted-run observations without inventing exits or rewriting original receipts.
- Inventory inactive generated build caches as a read-only dry run, protecting tracked files and benchmark evidence.
- Refuse a provably full protected checkpoint store before expensive capture work; keep metadata and capture allowances separate.
- Add cached daily AI CLI version awareness and `unio update clis --check`. Applying updates remains manual until maintenance/admission coordination exists.
- Support the tested Vibe 3.1.1 route alongside 2.26.1, explicit model selection, bounded response/usage parsing and optional native task caps. Keep model, requested effort, effective Unknowns and delivery separate.
- Correct CLI-update completion and isolate its configuration-dependent regression test.

See [scope and operating limits](docs/RELEASE-0.5.26.md). Original failed and interrupted runs remain preserved; a successful process is not accepted delivery.

## 0.5.25 — checkpoint lookup and worker-effort clarity — 2026-10-26

Independent reviews, lead assessment and the one full combined quality gate
passed. Owner-authorized delivery includes installation and smoke checks before
publication, with configuration preserved. See
[candidate scope, evidence and known limits](docs/RELEASE-0.5.25.md).

- Look up a worker's latest checkpoint by validating requested-worker
  candidates from bounded manifest hints before visiting unrelated body
  pools, with a conservative fallback to the preserved original scan at most
  once. Selection, validation, retention and STOP behavior are unchanged.
  Shallow (`deep=False`) measurements on the 13-save D: fixture show medians
  604→649ms with four bodies (slower), 1398→746ms with 41 bodies and
  9881→1465ms with 401 bodies; deep lookup performance and full-save
  deadlines remain unmeasured, and no universal speedup is claimed.
- Surface truthful read-only configuration facts for
  `unio worker-effort WORKER [--json]` when no active supported control
  channel exists, explaining channel absence and tagging discovered
  configuration as future-launch provenance. This distinguishes current
  future-launch configuration from frozen startup settings, live channel
  state, pending requests and effective Unknown; it makes no universal
  live-control or model-identity claim. Native effort control shipped in
  0.5.17; this release adds clarity, not new control.
- An existing malformed deeply nested JSON RecursionError predates this
  candidate and stays tracked separately; generic evidence-failure wording
  and timeout cleanup remain backlog.

## 0.5.24 — operational reliability and quality of life — 2026-10-25

Independent component reviews, lead assessment and the complete quality gate passed.
See [scope, evidence and known limits](docs/development/OPERATIONAL-QUALITY-2026-10-25.md).

- Keep a new review collection's actual dispatch outcome separate from historical
  approvals, retaining current change requests, unknowns and original failures.
- Reuse successful checkpoint metadata under the real save-store lock, removing
  a redundant traversal while preserving validation, retention and restoration.
  Focused checks, independent reviews and the combined quality gate passed;
  this does not establish that every mounted-workspace capture meets its deadline.
- Add an explicit `unio experience record --timeout SECONDS` bound (1–300,
  default30), preserving result validation and recording nothing on timeout.
  The candidate completed one real assessment lookup in46.58s with a120s bound
  after earlier30s timeouts; this is not a general speedup claim.
- Explain foreground run phases on stderr: checkpoint attempts, provider command
  completion, cleanup and finalization. Keep failed exits and save evidence
  separate; safe best-effort output preserves shared stream flags. Background
  `-b` runs do not retain these human phase lines.
- Prioritize core operating improvements before managed lead ownership, dashboard
  expansion, phone pairing or native desktop interfaces. Their reviewed internal
  foundations remain preserved without claiming a usable managed lead feature.

## 0.5.23 — clearer admission, reviews and delivery — 2026-10-23

Owner-authorized release; the complete quality gate and independent runtime review
passed. See [scope, evidence and known limits](docs/RELEASE-0.5.23.md).

- Configure the admission handshake with `UNIO_ADMISSION_TIMEOUT` (1–300 seconds,
  default30), distinguish deadline/EOF/partial/holder/storage failures and retain
  atomic slots, owner grants, STOP and zero provider calls after refusal.
- Preserve the reviewed first managed-session CLI slice: inspect recorded output
  and deliberately steer an existing authorized active Codex turn. Full multi-turn
  lead ownership, phone access and native desktop support remain later work.


- Add an additive current review observation to result and handoff, keeping legacy records, current/stale receipts, findings completeness and acceptance distinct. Current change requests remain blocking alongside incomplete review collections.
- Document the highest permitted free-worker effort default, exact current route variants and the continuing role/spending restrictions.
- Add optional required text artifacts bound to the exact Source run, task, command and revision. Keep missing or changed delivery separate from actual process exits, verification and human acceptance; preserve partial evidence and refuse unsafe paths.
- Preserve manual machine verification for undeclared legacy tasks without inventing a successful Source. Keep declared artifacts mandatory and verdict-only review findings explicitly incomplete.

- Keep Source outcomes readable with linked configuration, wider native reviewer IDs
  and configuration observation failures; preserve strict artifact and public-input rules.
- Avoid review-only material work for unreviewed results while retaining exact
  reviewed evidence checks and explicit review diagnostics. Local timing evidence
  is documented without a general performance guarantee.
- Refresh bundled operating guides from their canonical copies and document the
  owner's one-independent-reviewer-plus-lead workflow across Unio projects.

## 0.5.22 — clearer runs and route contracts — 2026-10-19

Published and installed. Seven reliability improvements from a heavy real-world
operator session; independent reviews, full gate, artifact/upgrade checks and
all six official download hashes passed.
See [scope, evidence and limits](docs/RELEASE-0.5.22.md).

- Record tokens, turns and estimated/reported USD against per-run caps, with
  explicit provenance and supported stop reasons; unsupported usage stays Unknown.
- Check known adapter arguments against their actual parsers before dispatch,
  including valid Vibe12M-token routes and unchanged thinking controls.
- Make `unio tail` print the last40 lines and exit; use `-f` to follow.
- Warn about supported scope annotations while preserving literal paths.
- Refuse declared implementation work on known proposal-only routes with a
  distinct blocked reason; add explicit, Source-bound report-only verification.
- Detect unwritable run-record storage before admission, with storage-specific
  errors and preserved legacy exit behavior.
- Document observed Antigravity Opus/GPT-OSS routes and per-model effort controls,
  keeping actual artifacts, operational failures and approval separate.

## 0.5.21 — bounded continuous delegation — 2026-10-17

Published and installed; see [evidence and limits](docs/RELEASE-0.5.21.md).

- Add an optional finite scheduler over explicitly approved existing jobs,
  retaining native shared-account limits, STOP and one-use lead consent.
- Keep attempts durable before launch, with no automatic replay after failure
  or uncertainty; expose pause, resume, stop and plain waiting reasons.
- Retain subprocess ownership through all cleanup signals before reaping.
- Require two independent current-code worker reviews plus lead assessment.
- Correct stale availability text for the already shipped planner and dispatcher.

## 0.5.20 — protect budgets, work and publication — 2026-10-16

See [scope, current evidence and limits](docs/RELEASE-0.5.20.md).

- Require explicit one-use consent before native work spends the lead's shared
  subscription budget; preserve real account grouping and concurrency limits.
- Add opt-in failed-worker WIP commits after confirmed cleanup, preserving
  failed exits and refusing unsupported or unsafe states.
- Surface bound plain adapter outcomes while missing or unsupported evidence
  remains Unknown; never infer quota or acceptance from output text.
- Add opt-in development/release remote roles and ref guards, with canonical
  embedded enforcement for standalone engines and thin configuration profiles.
- Require leads to answer questions and continue authorized work, start shared
  model/subscription workers at low supported effort, and track model/effort
  results separately using existing native experience profiles.

## 0.5.19 — safer stopping and measured saving — 2026-10-16

See [scope, evidence and limits](docs/RELEASE-0.5.19.md).
The complete quality gate and seven final native checks passed. Independent
review failures remain disclosed; the lead accepted the inspected code.
Installation, upgrade/rollback and official download checks accompany delivery.

- Sweep owned Linux Source provider sessions across nested process groups and reparented
  children. Confirm cleanup before the final save; keep worker/account ownership
  when cleanup is Unknown. Detached sessions remain outside this boundary.
  Confirm completed cancellation after the runner removes its control files,
  preserving cancellation status and the final-save attempt.
- Bind verification to the full engine-recorded dispatch revision, preserving
  true task-mutation refusal even when provider diagnostics contain fake hashes.
  Legacy results remain readable; native verification needs trustworthy dispatch
  data. Preserve machine-only checks for never-run tasks, without fabricating
  process success or readiness for human review. Refuse cached legacy PASS in
  new review admission and readiness when native dispatch binding is missing
  or mismatched, while retaining readable historical evidence.
- Isolate runtime ownership per worker. Refused or concurrent same-task runs
  cannot overwrite or remove another worker's active controls.
- Fold duplicate active-save metadata/deep reads into one full validation pass,
  preserving corrupt evidence, newest saves, claim pins and caps. Isolated
  retention averaged 16.14 seconds before and 9.91 seconds after on one fixture;
  full captures showed no clear wall-time reduction or default-budget guarantee.
- Accept Copilot CLI 1.0.95 filename-string arrays, including `[]`, plus legacy
  integer fixture counts. Preserve exact root proposal text and malformed-result
  refusal. Evidence includes native schemas, saved-stream replay and offline
  fixtures; a new live call through the corrected parser was not run.
- Document full-fleet status, requested subscription/model/effort provenance and
  owner holds. Add the selected Eqho transcript/history plan after Windows
  foundations, with a fresh owner-approved source assessment before adoption.

## 0.5.18 — worker reliability — 2026-10-14

See [candidate scope and trial limits](docs/RELEASE-0.5.18.md).
0.5.18 was published and installed on 2026-10-14.

- Report fixed Vibe progress labels and a distinct liveness heartbeat.
  One live GLM 5.3 high run showed a safe event at 12:09:17 and a
  heartbeat at 12:12:18, then Source 0. Lead acceptance is the later
  checked correction.
- Package the Antigravity adapter as the fourth optional helper. It
  refuses tasks above 64 KiB and separates process exit from the
  structured verdict. One later live call on the frozen adapter finished
  native 0 with terminal SUCCESS. The correction is accepted after six native
  checks and four independent cases.
- Keep Copilot proposal files as exact native JSONL content. Evidence for
  this transport is offline only. The included input/group correction rejects
  wrong-typed IDs, out-of-range usage and conflicting chunk ownership.
- Preserve earlier native 3 at a local 4M cap, process 0 with terminal
  ERROR, native 2 with infrastructure_failure, and the unknown Go
  diagnosis. None of them proves remaining allowance or a model ranking.

## 0.5.17 — managed workers and safer project selection — 2026-10-14

- Add an opt-in managed Codex Source and `unio worker-effort` over an owned
  private channel, retaining native task, account and cancellation boundaries.
- Separate requested, configured, pending-next-turn and effective Unknown.
  A settings acknowledgement does not establish changed in-flight reasoning.
- Add explicit startup sandbox and approval choices; omitted settings remain
  inherited, and effort requests cannot grant permissions.
- Fix repeated-signal cleanup and long-path fixtures; test the documented
  shared-account setup through the installed backend.
- Pass focused native checks and a genuine writable-task/commit acceptance
  with an acknowledged same-level low request. Cross-level requests are
  covered offline. Full bundle release checks and publication remain pending.

- Refuse accidental enclosing-project selection across unrelated nested Git
  repositories; preserve physical main/worker paths and logical shell symlinks.
- Ignore copied worker markers outside the supported clone/wt layout and add
  installed regressions for policy/STOP preservation. This is a layout guard,
  not repository authentication or an OS sandbox.
- Document the checked local save-store recovery without deleting snapshots.

## 0.5.16 — recovery performance and worker diagnostics — 2026-10-14

See [measured results and limits](docs/RELEASE-0.5.16.md).

- Add local unio doctor --commands [--json] to inspect worker command settings
  before a run, preserving Unknowns and explaining legacy transport/flag hints.
- Keep the audit read-only under STOP and outside projects; never execute a
  configured command, read sign-in stores or rewrite settings.
- Add installed poison/privacy/bounds/state coverage with portable fixtures.


- Reduce redundant pathname lookups when deeply validating recovery saves;
  check private metadata on the exact no-follow descriptor supplying the bytes.
- Retain every stored-content hash, both worktree observations, metadata-only
  scans, retention pins and corrupt/newest protection. Capture budgets stay unchanged.
- Add installed recovery and adversarial-file checks, and record alternating
  populated-history measurements with refusals preserved separately.
- Completed populated-fixture captures took 304.93 seconds on the baseline and
  249.01 seconds on the candidate. Storage variation remains uncontrolled;
  this does not establish a universal speedup or success at the default 30 seconds.

## 0.5.15 — review findings in one place — 2026-10-13

See [usage, compatibility and limits](docs/RELEASE-0.5.15.md).

- Add local `unio reviews WORKER TASK --findings [--json]` to collect structured
  findings with exact source citations and deterministic grouping.
- Preserve recorded verdict disagreement, missing/failed/stale evidence and
  explicit incompleteness; finding text never authorizes execution or acceptance.
- Bind new review instructions inside protocol-2 material and retain exact
  protocol-1 receipts without rewriting historical evidence.
- Bound parsing/output and detect stdout replacement or worker revision drift.
- Add 19 focused installed findings checks and dated readiness results for
  subscription and verified-free workers. Keep failures separate from coding ranks.
- Plan per-worker effort control for a later milestone; no live switch added.

## 0.5.14 — configurable recovery-save budgets — 2026-10-13

See [release scope and usage](docs/RELEASE-0.5.14.md).

- Add optional `UNIO_SAVE_CAPTURE_TIMEOUT`: whole seconds 1–300, default 30,
  shared by manual and automatic capture helpers and their controller.
- Refuse invalid capture settings before save effects while keeping worker exits,
  inspection/usage and restoration independent.
- Explain controller-evidenced deadline failures alongside actual helper exits;
  preserve last-good saves and the original cancellation cleanup ceiling.
- Add 70 focused runtime checks and a matched populated-store measurement:
  the explicitly configured capture succeeded in 217.33 seconds. This is a
  reliability option, not a general performance improvement.
- Document dedicated Sol correction routing and preserve all other payloads.

## 0.5.13 — matching protocols and clearer effort — 2026-10-12

See [release scope and usage](docs/RELEASE-0.5.13.md).

- Use matching `unio mode yolo`, `balanced` and `thorough` commands. Keep
  `medium`/`safe` aliases and stored schema-1 compatibility values.
- Show public protocol names in human output and new worker instructions;
  add `protocol` to policy JSON while preserving machine-readable `mode`.
- Give each new-project prompt separate Low / Medium / Max reasoning and
  coordination-tier fields. Explain independent changes during a project,
  verified model controls, fixed routes and frozen running tasks.
- Put a dedicated effort section in the README and package the canonical
  reasoning guide. Effort profiles remain lead instructions, not an
  automatic native effort controller or a new `unio effort` command.
- Preserve account limits, configuration, owner templates and frontend work.

## 0.5.12 — choose workers from experience — 2026-10-12

See [release scope and usage](docs/RELEASE-0.5.12.md).

- Record a final operator assessment of an exact native task revision with
  `unio experience record`; preserve Source/check facts separately from
  reported acceptance, code issues, operational failures and unaccepted work.
- Inspect local task-specific profiles with `unio experience show`, retaining
  sample counts, age, correction burden and unknown metadata.
- Get conditional worker options with `unio experience suggest`, respecting
  STOP, shared slots including the lead, bench/binary facts and fresh cached
  sign-in/allowance. Sparse samples receive no recommendation; free/proposal
  routes remain eligible for routine advice only.
- Package the dependency-free helper, strict immutable storage, command help
  and completion, operator/lead guidance and focused offline regression cases.
- Preserve the shipped dashboard, website, brand assets and prior releases.

## 0.5.11 — plan, dispatch and review together — 2026-10-12

See [release scope and usage](docs/RELEASE-0.5.11.md).

- Batch sibling Git ignore queries during recovery capture. Matched fixtures
  improved from timed-out baseline attempts to roughly 26-second saves; broad
  real-workspace timeout elimination remains unproven. Include an offline probe.
- Explain local fleet blocks, cached readiness and shared-account slots with
  `unio fleet`; inspect dependencies, task material and write conflicts with
  `unio plan` without launching agents.
- Prepare, explicitly approve and start one saved task with `unio dispatch`.
  Bind grants and reservations to exact material; preserve replay and Unknown.
- Preserve immutable individual review receipts and inspect same-revision
  evidence with read-only `unio reviews`. Explicit `unio review-set` launches
  two to eight reviewers concurrently on identical frozen common material.
- Preserve refusal, interruption and request-changes evidence without automatic
  retries, substitutions, merging or human acceptance.
- Include the latest owner dashboard refinements and mandatory lead estimates,
  proactive progress summaries and continuity through authorized delivery.

## 0.5.10 — safer recovery and daily-use improvements — 2026-10-12

See [release scope and usage](docs/RELEASE-0.5.10.md).

- Archive eligible older recovery saves instead of deleting history, including
  under project-wide pressure. Protect each worker's newest valid save, claims
  and corrupt evidence; refuse new saves when bounded archival cannot proceed.
- Inspect, restore and separately authorize continuation from archived save IDs.
  Add read-only `unio save usage [--json]` for counts, limits and actual file bytes;
  unavailable or unsafe observations remain Unknown.
- Add explicit `unio readiness refresh claude` and local-only `show`, with private
  cached observations and bounded native metadata commands for Claude Code 2.1.296.
  The dashboard displays the cache without signing in or refreshing a provider;
  authentication does not establish allowance or permission to start work.
- Remember task search, worker, lifecycle and category filters across reloads of
  the same dashboard URL. Reconcile vanished restored choices after live data
  arrives; reset retains theme and list/map preferences.
- Add a practical daily-use guide and record real worker outcomes separately
  from connection failures and model-quality claims.

## 0.5.9 — clearer dashboard and agent fleet — 2026-10-10

See [release scope and usage](docs/RELEASE-0.5.9.md).

- Bring the website's interface language into the installed dashboard: dot-U
  branding, clear task rows, muted agent tones and responsive layouts.
- Start with a readable task list, remember the selected list/map view and
  show Run, Checks and Review separately, with safely quoted next-step commands.
- Show one allowance card per agent and separate cards for genuinely shared
  budgets; keep missing or stale readings Unknown.
- Replace raw activity output with a readable timeline, retain expandable
  technical evidence and simplify work-map connections and phone filters.
- Package the optional Copilot Auto Balance proposal adapter and persistent
  fleet guide. Local/BYOK models stay excluded; proposals require inspection.
- Keep packaged model-role and task-fit guides synchronized with their source,
  and include lead-routing and effort instructions without replacing owner copies.

## 0.5.8 — optional subscription adapters — 2026-10-10

See [release scope and setup](docs/RELEASE-0.5.8.md).

- Package the exact Mistral Vibe and Perplexity adapter scripts in the standalone
  installer, with generator checks preventing source/payload drift.
- Add read-only `unio integrations [--json]` with adapter paths, roles and setup
  guides; authentication and capacity remain Unknown.
- Support explicitly pinned Vibe implementation workers and Perplexity research
  or selected-context code proposals, with bounded calls and private receipts.
- Request proposed code and tests inline, preserve real failures and incomplete
  answers, and require implementation review and actual validation before use.
- Preserve existing configuration and custom templates; include offline checks
  for copied installers, JSON escaping and unsafe adapter targets.
- Record genuine model-task outcomes and the separate recovery-save retention
  follow-up. Preserve the owner-built project website.

## 0.5.7 — dashboard and AI allowance overview — 2026-10-09

See [release scope and usage](docs/RELEASE-0.5.7.md).

- Start, reuse, inspect and stop one managed local dashboard per workspace.
- Show AI routes, shared budgets, lead reservation, mode/tier and allowance
  windows with source, age, reset and truthful Unknown handling.
- Add explicit read-only Codex metadata refresh; browser polling reads only
  cached local snapshots. Preserve manual readings and failed refresh history.
- Share task search, lifecycle, worker and category filters across map and list;
  correct detail-pane layout, pagination and whole-token category detection.
- Reject malformed nested limits metadata, extreme percentages and timestamps
  without crashing. Synchronize standalone installer payloads and lead guidance.
- Document future temporary lead handover separately from current instructions.

## 0.5.6 — manual allowance tracking — 2026-10-09

[Release and downloads](https://github.com/danielmevit/unio/releases/tag/v0.5.6).
See the [usage and release scope](docs/RELEASE-0.5.6.md).

- Add installed `unio capacity record` and `show`, with explicit project selection,
  shared-budget groups, multiple windows, JSON output, age and optional reset time.
- Keep missing, invalid, stale and expired readings unusable; a passed reset
  does not imply refill. All readings are manual, with zero provider calls.
- Preserve malformed state, bound and validate every loaded field, refuse
  storage symlinks and merge concurrent writes under a lock. Handle extreme
  integer and UTC timestamp inputs without crashing.
- Package the store and CLI independently, verify exact installer payload bytes,
  and preserve readings and agent configuration on reinstall.
- Add bounded CLI-auth readiness research and a local documentation-link audit;
  update task-fit evidence without equating Source success with acceptance.

## 0.5.5 — browser launcher and clearer work map — 2026-10-09

[Official release](https://github.com/danielmevit/unio/releases/tag/v0.5.5).
The complete automated gate passed. Final publication edits preserve every
runtime, asset and test byte from the tested candidate.

- Packaged the installed browser launcher, available natively via `unio browser` with its own explicit configuration and startup options.
- Delivered the left-to-right interactive work map featuring an active-first presentation and a neutral hub.
- Redesigned cards to include quarter-width local AI logos/names, clear task titles, and muted outcome strips.


## 0.5.4 — recoverable work and live work map — 2026-10-09

[Official release](https://github.com/danielmevit/unio/releases/tag/v0.5.4).
The complete automated gate and installer upgrade/restore checks passed.
Lead cooldown restart is experimental and requires explicit enablement: its
genuine subscription-limit-to-restart cycle remains unverified. The owner
approved publication with that limitation disclosed.

- Save exact committed, staged and unstaged work with manual create, inspect
  and restore commands. Refuse unsupported or unsafe state and preserve the
  original worker, receipts and last good save.
- Capture baseline, changed periodic and final recovery saves around native
  runs, including failure and interruption. Keep real provider exits and
  bounded cleanup of the actual owned processes.
- Continue one explicitly restored save under a separately authorized task.
  Freeze task and effective prompt authority, retain current account admission
  and prevent replay after completion, refusal or an unknown launch.
- Add an experimental, owner-enabled lead cooldown supervisor for Codex CLI 0.161.0 on
  Linux with Python 3.11+ and an individual first-party ChatGPT subscription.
  Wait on authoritative allowance evidence; use five hours and one minute
  for a confirmed five-hour limit with no useful reset. Every launch requires
  fresh ordinary-usage permission. Stop, pause and completion remain explicit.
- Add Light/Dark themes, responsive radial work-map navigation with zoom and
  pan, every-node details, semantic status strips and repository/license links.
- Give browser observation a configurable 30-second default budget, bounded
  from 1 through 120 seconds. This fixes scan availability, not scan speed.
- Keep installed model guidance synchronized with checked task outcomes and
  document worker escalation, effort defaults and truthful agent attribution.
- Correct completion expectations, continuation test deadlines and interruption
  fixture startup budgets. Preserve
  all default release assertions and clearly label partial diagnostic modes.

## 0.5.3 — browser workspace and work policies — 2026-10-08

[Official release](https://github.com/danielmevit/unio/releases/tag/v0.5.3). Published from exact source `ae61bf3d11ff` after the full release gate, packaged installer checks and upgrade/rollback checks.

- Observe actual native launch attempts across timeout/replay tests. Keep real
  deadlines and Unknown/no-retry behavior when a Python mock is killed before
  it can write its entry log. Production launch deadlines remain unchanged.
- Measure provider timeout from the mock's own monotonic start; require live
  parent and child identity/session observations and bounded termination. Keep
  startup/final bookkeeping separate from the provider limit, bound the whole
  test harness and prove the next same-budget run can obtain its released slot.
- Document the owner preference for Grok on nuanced reasoning, observed Gemini
  review gaps and native AGY Opus's supported model default without an effort flag.
- Upgrade cleanup recognizes the exact markerless v0.4.0 completion and removes
  aliases only when their target is an owned legacy install. Preserve unrelated
  targets, their aliases and modified completion files.
- Run a real task from the local browser: save a draft, preview its frozen scope
  and checks, approve spending, start once, verify, review and accept the current
  revision. Immutable ownership, action intents and revision binding prevent a
  refresh from silently repeating a spending action.
- Follow short worker updates, open protected Source output and browse tracked
  worktree text files. Output and files require explicit startup grants and never
  dispatch another worker. Git observation has bounded output and deadlines,
  with cleanup of the exact owned process group and a confirmed worktree root.
- Add `unio mode yolo|medium|safe`, `unio tier low|medium|high`, `unio lead`,
  `unio account` and `unio policy`. Persist strict atomic state, group aliases
  sharing a budget, include the declared lead and enforce native capacities
  of one, two or four independent workflows per group. Frozen checks and owner
  permissions remain unchanged; reported subscription capacity stays Unknown.
- Admission requires a complete bounded reply before any provider starts.
  Slots remain visible and locked while the provider runs, then release and reap
  the actual holder. Run and review stop their owned provider on interruption;
  quality-start failures retain their original status. Bounded mock regressions
  cover the shared budgets, partial replies, failure, timeout and signal cleanup.
- Preserve caller stderr after closing control descriptors and keep EXIT cleanup
  roots/pidfiles as quoted data after their function locals expire. Generated
  runtime ShellCheck passes; a new check proves fd closure and stderr visibility.
- Preserve the loop-brake overlap scenario with explicit two-slot mock capacity,
  then restore low tier. The real low-tier contract remains enforced.
- Transport large UTF-8 tasks and review material without placing the entire
  file in one command argument. Claude and Codex use stdin, Grok uses
  `--prompt-file`, OpenCode uses `--file`, and Antigravity receives a short file
  pointer. Existing custom agent configuration is preserved; doctor reports
  legacy substitutions without changing or running them.
- Keep whole-file transport regressions current with the effective policy header:
  compare delivered bytes and the unchanged original separately for all five
  source/reviewer routes, preserving bounds and no-shell-execution checks.
- Validate and bound browser storage documents before recording ownership;
  store request/scope/check companions as UTF-8 JSON. HTTP errors use fixed public
  mappings and browser recovery reads state without automatic POST retries.
- Clarify main implementation and routine free-worker roles, correct Gemini Pro
  to its native High/Low variants, document 90–120-minute implementation budgets,
  and use the new tagline across README, installed help, version and attribution.
  Document a ready queue so independent tasks continue across available accounts
  while other workers are busy; low tier remains one workflow per shared account.

The browser remains a local source preview. See [the release overview](docs/RELEASE-0.5.3.md)
and [startup guide](bridge/README.md). Automatic recovery saves and lead cooldown
restart are planned for v0.5.4.

## 0.5.2 — durable queue approval — 2026-10-06

[Official release](https://github.com/danielmevit/unio/releases/tag/v0.5.2). Published from the original gated milestone; tag and source history are preserved.

- Added schema-2 queue job store with durable approve, reserve, unknown and cancel states.

- Fixed the queue job store: it now refuses unknown or under-constrained schema-1 and schema-2 layouts and corrupt legacy records without changing the database, and identical approve/reserve replays recheck the current draft.

Reject impossible queue state metadata and unknown CHECK/generated layouts unchanged; preserve recognized migrations and valid replays with exhaustive corruption regressions.

## 0.5.1 — truthful limit observations — 2026-10-06

[Official release](https://github.com/danielmevit/unio/releases/tag/v0.5.1). Published from the original gated milestone; tag and source history are preserved.

Unio 0.5.1: a run now counts as failed for the limit helper
only on a nonzero actual exit or the empty-work rule (zero commits against
the base and zero uncommitted files), preserving the real exit in every
receipt, and one normalized final 60-line window (ANSI/control escapes and
carriage returns stripped, never executing log text) drives both the
report display and matching while the raw log is kept. The warning and
ledger wall=1 mean suspected limit language, never a confirmed quota, and
a successful run with work stays wall=0. Worker text never benches an
agent or writes availability/configuration state: UNIO_AUTO_OFF is
accepted for compatibility and has no effect, while explicit unio off/on
remains the operator's control. Help, docs/PROTOCOL.md with its embedded
copy and docs/QUALITY-USAGE.md are updated, and tests/unio-limit-wall.py
replaces the automatic-bench expectations with regressions for genuine
phrases, printed repository text, exit-zero empty work, successful and
failed committed work, ANSI/carriage returns, a phrase 50 lines from the
end, and AUTO_OFF=1 with unchanged availability/config files.

Unio 0.5.1: guarantee 5 checks the failed mock's real exit and suspected-limit warning, unchanged availability with UNIO_AUTO_OFF=1, and explicit off/refusal/on behavior.
The adversarial demo honors UNIO_BIN_DIR and the incoming UNIO_CONF_DIR for its engine and template source while retaining isolated mock configuration and existing defaults.

## 0.5.0 — Unio rename — 2026-10-06

[Official release](https://github.com/danielmevit/unio/releases/tag/v0.5.0). Published from the original gated milestone; tag and source history are preserved.

- The project is renamed to Unio.
- The command is `unio` (all old aliases like `frugal-flock` and `agentteam` are removed).
- Configuration folder is now `~/.config/unio`. Environment variables are prefixed with `UNIO_`.
- Updated installer to `unio-install.sh`.
- The installer copies existing default configuration into `~/.config/unio`, preserving the original. The development workspace migrated to Unio 0.5.0 with owner approval on 2026-10-05; the completed milestone was published on 2026-10-06.

## 0.4.0 — 2026-10-04 — trustworthy results (M1)

The first published release under the Frugal Flock name. It completes M1,
the quality milestone, which the owner accepted on 2026-10-04. Frozen
contract: [QUALITY-M1-CONTRACT.md](docs/QUALITY-M1-CONTRACT.md); evidence
per clause: [M1-ACCEPTANCE-AUDIT.md](docs/M1-ACCEPTANCE-AUDIT.md).

### Upgrade notes

- **Stricter verification.** `verify` passes only with at least one
  `- path` line under `## Allowed scope` and at least one `$ command` line
  under `## Validate`. A task missing either now ends INCOMPLETE (exit 2)
  instead of PASS. Real failures exit 1.
- **Review is gated.** `review` needs a current passing `verify` and clean,
  committed, text-only work of at most 300000 bytes, and accepts exactly one
  standalone `VERDICT:` line from the reviewer's stdout. Exits 0/1/2.
- **Python 3 is required** (standard library only, nothing downloaded) for
  run, verify, review, smoke, agents, result and handoff.
- Existing commands, `agentteam`, `AGENTTEAM_*` variables, config paths and
  the Linux `flock` dependency all keep working.

### Name and commands

- The product is now Frugal Flock: "Small plans. Big ideas." New commands
  `frugal-flock` and the short `frgl-flc`, with completion; `agentteam`
  remains as a compatible alias. The GitHub repository is now
  `danielmevit/frugal-flock`, with a plain-language README.

### Reliability (M1)

- `verify` fails closed: missing scope or checks are INCOMPLETE, never PASS;
  a missing base branch is a failure. With `AGENTTEAM_AUTO_VERIFY`, a worker
  failure keeps its own exit and failed or incomplete checks make a
  successful run nonzero.
- Structured results: each worker/task gets a schema-versioned JSON result in
  `coord/results/`, read with `result`. Process, validation and review
  states are separate and bound to a revision of the commit, base, task file
  and worktree contents, so any change marks old evidence stale.
  `ready_for_human_review` is never human acceptance.
- `review` parses the verdict conservatively and records it per revision.
- `agents --json` reports local availability without running agents or
  probing sign-in or quota; programs are resolved past quoted shell syntax.
  `doctor` checks for Python 3 and handles environment-prefixed agent lines.
- `handoff` writes a same-checkout context packet for the next AI. It is
  context, not a backup.
- Live commands state the `trusted_host` boundary: worktrees are not OS
  sandboxes.
- Unsupported worktree states fail closed: assume-unchanged/skip-worktree
  index flags (they hid edits from scope and review), FIFOs, devices,
  sockets, nested repositories and submodules. If the snapshot fails right
  after a run, `run` still records the worker's real exit, report and
  ledger line (`snapshot_failed`).
- Scratch left by an interrupted handoff or a killed result write is
  removed by the next locked operation.

### Engine fixes and tests

- `init` no longer blocks on CodeGraph indexing; it is detached and
  time-boxed (CG-1).
- A sandboxed adversarial probe suite (`tests/agentteam-probes.sh`, 14
  probes) demonstrated 11 defects, all closed (SABAT-1).
- `tools/quality-check.sh` runs every check in temporary directories:
  40 selftests, 120 mock-only quality checks, the probes, branding,
  ShellCheck and docs lint. Timing-dependent tests and a selftest cleanup
  race no longer fail on slow drives.

### Documentation

- Help, completion and the operational protocol cover the new commands and
  exits. `docs/QUALITY-USAGE.md` is the complete M1 reference; SETUP,
  HANDBOOK, GUIDEBOOK (and its Word file) and the README match the release.
- A single living continuation prompt (`continue-with-ai-prompt.md`), the
  one-folder workspace rules, the agent-log rule, research findings and the
  UX direction preserve context across AI tools and usage limits.
