# GitHub Copilot Free / Balanced Integration

This document records the exact machine-readable delivery contract, capability
admission, receipt compatibility, and terminal usage validation for the optional
Copilot routine-proposal adapter (`tools/copilot-worker.py`).

For setup and operating limits, see the [Copilot integration guide](GITHUB-COPILOT.md),
[worker outcomes](../WORKER-OUTCOMES.md), and [remote policy](../REMOTE-POLICY.md).

## Capability admission and preflight controls

Rather than pinning a single CLI version string, `tools/copilot-worker.py`
passes `--no-auto-update` on every CLI call and verifies required safety and
remote-sync controls from bounded offline `copilot --no-auto-update --help`
output before creating a run receipt:

- **Required safety flags**: All mandatory flags (`--no-auto-update`, `--model`,
  `--auto-tier`, `--max-ai-credits`, `--usage-output-file`, `--log-dir`,
  `--log-level`, `--stream`, `--output-format`, `--silent`,
  `--no-custom-instructions`, `--no-ask-user`, `--no-experimental`,
  `--no-bash-env`, `--disable-builtin-mcps`, `--secret-env-vars`,
  `--disable-mcp-server`, `--available-tools`, `--excluded-tools`,
  `--deny-tool`, `--allow-all-tools`) must be present; otherwise the adapter
  refuses with `missing_safety_control` (exit 2) before invoking the model.
  If `--help` exits non-zero or is empty, it refuses with `unsupported_cli`.
- **Remote-sync layouts**:
  - Current CLIs (`1.0.108`, `1.0.114` verified offline): `--sync-session=off`
    (`remote_sync_mode: "sync_session_off"`), paired with explicit offline
    `config` checks on `remoteSessions` and
    `ahpEnvironment.acceptRemoteConnections` (refusing `remote_control_enabled`
    or `unrecognized_remote_control_setting` when enabled or unrecognized).
  - Legacy CLIs (such as historical `1.0.95`): `--no-remote` and
    `--no-remote-export` (`remote_sync_mode: "legacy_no_remote"`).
  - Missing both layouts refuses with `missing_remote_sync_control` (exit 2).
- **Plugins and extensions**: `copilot --no-auto-update plugin list --json`
  admits explicitly disabled plugins (`"enabled": false` with valid non-empty
  `"name"` and `"source"` identifiers) and records their sorted names in
  `disabled_plugins` with `plugins: 0`. Any active plugin (`"enabled": true`)
  is refused (`plugins_present`), and non-list or malformed entries are refused
  (`invalid_plugin_metadata`). Extensions under `COPILOT_HOME/extensions` (or
  `~/.copilot/extensions`) are refused (`extensions_present`) if present,
  non-empty, or symlinked.
- **Proposal-only restrictions**: The adapter passes `--available-tools=view`,
  excludes agent/skill/ask tools, denies `read,write,shell,url,memory`, and
  refuses a task with a `## Outcome` heading and `implementation` on its own
  line with `blocked_no_repo_access` before any native CLI call.

## Receipt schema 1 compatibility and additive transport metadata

Under `schema_version: 1`, receipts preserve `output_transport:
"copilot_jsonl_1.0.95"` for legacy reader compatibility and expose current
transport metadata additively:

- `output_transport_format`: `"copilot_jsonl"`
- `cli_version`: actual reported version from `copilot --no-auto-update --version`
  (or `"unknown"` when unrecognized or unavailable)
- `remote_sync_mode`: `"sync_session_off"` or `"legacy_no_remote"`
- `disabled_plugins`: sorted list of admitted disabled plugin names (with
  `plugins: 0`)
- `effective_model`, `effective_ai_lab`, `effective_effort`, and
  `remaining_allowance`: always `"unknown"` under native Auto Balance
  (`--model auto --auto-tier balance`, `requested_effort: "not_configurable_auto"`).

## Delivery contract and terminal usage shape

The adapter invokes GitHub Copilot CLI in non-interactive prompt mode with
`--output-format json` (which emits line-delimited JSONL), `--stream off`, and
`--silent`. Standard output is captured privately to `native-stdout.jsonl`.
The adapter parses each line as a bounded JSON object without rewriting decoded
character contents.

Prompt mode concludes with a single terminal `result` event. The accepted
shape for this terminal record is:

```json
{
  "type": "result",
  "timestamp": "2026-10-15T13:03:25Z",
  "sessionId": "fixture-session",
  "exitCode": 0,
  "usage": {
    "premiumRequests": 1,
    "totalApiDurationMs": 31994,
    "sessionDurationMs": 37936,
    "codeChanges": {
      "linesAdded": 0,
      "linesRemoved": 0,
      "filesModified": []
    }
  }
}
```

### Usage and code changes validation

`require_result` strictly validates the terminal `result` event:
- Top-level keys must equal `{"type", "timestamp", "sessionId", "exitCode", "usage"}`.
- `type` must be `"result"`.
- `timestamp` and `sessionId` must be non-empty identifiers up to 512 characters.
- `exitCode` must be integer `0` for success (a result-level `1` is refused as `empty_or_invalid_response`, adapter exit 2; a nonzero CLI process exit is recorded separately as `native_failed`).
- `usage` must contain exactly `{"premiumRequests", "totalApiDurationMs", "sessionDurationMs", "codeChanges"}`.
- Numeric usage metrics (`premiumRequests`, `totalApiDurationMs`, `sessionDurationMs`) must be finite numbers; these checks do not impose a non-negative range on those three fields.
- `codeChanges` must contain exactly `{"linesAdded", "linesRemoved", "filesModified"}`.
- `linesAdded` and `linesRemoved` must be finite whole numbers (integers `>= 0`).
- `filesModified` must be either:
  1. A JSON array (list) of non-empty strings (`0 < len(entry) <= 512`), including the empty collection `[]` when no files are modified. Only type and length are checked; whitespace and control characters are not path-validated. Values are discarded rather than used as paths. Filesystem existence and authenticity are not checked.
  2. A whole number count (`integer >= 0` and finite), retained for compatibility with earlier adapter fixtures. The inspected native schema uses an array; its separate `filesModifiedCount` key is not accepted by this exact-key contract.

Malformed or wrong-typed values (e.g. `None`, boolean, dictionary, nested non-string array entries or empty strings), non-finite numbers (`NaN`, `Infinity` or exponent overflow), and negative line/count fields fail closed as an `empty_or_invalid_response` (adapter exit 2).

## Historical 1.0.95 native source anchors

The JSONL collection contract was statically verified from the historical
locally installed Copilot CLI package (`@github/copilot` 1.0.95, build `f5ba5057`):

1. **Terminal result generator (`cli-main.js`)**:
   Function `Gan(e, t, n, r, o)` formats the final stream result record:
   `usage` contains `codeChanges: {linesAdded: r.codeChanges.linesAdded, linesRemoved: r.codeChanges.linesRemoved, filesModified: r.codeChanges.filesModified}`.
   `r` is provided by `be.usage.getMetrics()`.
2. **Schema definitions (`schemas/session-events.schema.json`)**:
   - `ShutdownCodeChanges` (lines 19629–19645):
     `linesAdded`: integer `>= 0`.
     `linesRemoved`: integer `>= 0`.
     `filesModified`: `type: "array"`, `items: {"type": "string"}` ("List of file paths that were modified during the session").
   - `UsageMetricsCodeChanges` (lines 24610–24621):
     `filesModifiedCount`: integer `>= 0`.
     `filesModified`: `type: "array"`, `items: {"type": "string"}` ("Distinct file paths modified during the session").
3. **TypeScript declarations (`copilot-sdk/generated/session-events.d.ts`)**:
   Lines 3273 and 3433 explicitly type `filesModified: string[]`.

## Proposal extraction and boundaries

Root assistant proposals are extracted strictly from `assistant.message` events:
- Intermediate root assistant events with empty content (such as preliminary thinking or turnaround notices) are skipped.
- Exactly one non-empty root completion without `toolRequests` must be present on the plain-message path. This path does not enforce a shared `turnId` across other empty messages. Multiple eligible non-empty completions without chunking are rejected as ambiguous; messages carrying tool requests are excluded.
- Chunked messages must have matching group identifiers (`turnId`, `originatingMessageId`) and contiguous chunk indexes (`0..chunkCount-1`).
- Subagent messages (`agentId` or non-empty `parentToolCallId`), user message echoes, deltas (`assistant.message_delta`), and tool outputs are not proposals and are never used as fallbacks.
- Reasoning fields are excluded from `proposal.md` and public adapter output. The verbatim native stream may contain them and remains in the private raw capture (mode 0600); do not publish that capture or credentials.

## Truthful trial status and field evidence

- **Current offline capability and metadata verification**:
  - Stock Copilot CLI `1.0.114` passed offline metadata verification against the
    capability-based route (`sync_session_off`, `auto_fallback: unset`,
    `remote: accepted`, `plugins.explicitly_disabled: 1`, `extensions: accepted`,
    `mcp.names_count: 1`, `provider_calls: 0`).
  - Copilot CLI `1.0.108` also passed offline capability verification.
  - No live Copilot inference is claimed for these offline metadata and
    mocked-CLI checks.
- **Historical observed failure (2026-10-15, CLI 1.0.95)**: Copilot CLI 1.0.95 returned native exit 0, one final result event, and a non-empty assistant proposal, but the previous parser rejected the terminal usage metadata because `codeChanges.filesModified` was `[]` instead of an integer. The adapter exited with code 2 (`empty_or_invalid_response`).
- **No live re-execution or quota claims**: The original failed run was not claimed successful and was not replayed against the live provider. No quota failure is established.
- **Offline verification**: The fix was validated offline against the sanitized actual terminal stream, verified populated collection shapes (`["file.py"]`), invalid entries and types, metadata-only streams, and existing test fixtures.
- **Base commit**: `e66b4844b69374b3ff19078fc72a7c89320b99dd` (Unio 0.5.18 delivery, pending 0.5.19).
- **Execution bounds**: Text proposals only under Balanced routing (`--model auto --auto-tier balance`); the native `view` tool may read local files, while read/write/shell/url/memory tools are denied. The adapter does not execute proposed commands or apply patches. This is trusted-host execution, not an OS sandbox; no automatic paid fallback.
