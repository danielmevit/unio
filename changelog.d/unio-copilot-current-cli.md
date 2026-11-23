### Changed
- Updated `tools/copilot-worker.py` to replace the guessed `1.0.95` CLI version pin with bounded offline `--help` capability verification.
- Preserved legacy `--no-remote --no-remote-export` flags when advertised by older CLIs, and adopted `--sync-session=off` plus explicit `remoteSessions` / `ahpEnvironment.acceptRemoteConnections` config checks for current GitHub Copilot CLI releases (`1.0.108+`).
- Updated `refuse_plugins` in `tools/copilot-worker.py` to admit explicitly disabled plugins (`"enabled": false` with valid `"name"` and `"source"`), while continuing to refuse active, malformed, or ambiguous plugin metadata.
- Updated `tests/unio-copilot.py` to cover current and legacy switch behavior, missing safety control refusals without model invocation, disabled vs active/malformed plugin metadata, and remote control config refusals; regenerated embedded adapters in `unio-install.sh`.
