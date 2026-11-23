# Next steps

- The composition merge commit is ready in this worktree (parents
  `20cf1550089019c756b97f6952f67b256cbf1506` +
  `1e4d74b734a52e6cbad206901e9efac48cb2c117`). It is a private worker
  composition only: no push, no install, no release integration was done or
  authorized here.
- Independent exact-current-code review of the merged tree was run (child
  reviewer `merged-reviewer`); verdict recorded in `checks.json`
  (`independent_review` field). Any defect it reports must be fixed in this
  worktree and the frozen Validate commands re-run before the merge commit is
  finalized.
- Frozen Validate commands all pass — see `checks.json` (`all_passed: true`):
  - `python3 -B tests/unio-lead-session.py` (both end-of-suite tests: #15
    retire, #16 stale waiting)
  - `python3 -B tests/unio-lead-session-retirement.py` (incl. new #10
    same-thread recover-completed cleanup, zero new turns)
  - `python3 -B tools/embed-managed-lead.py --check`
  - `bash -n unio-install.sh`
  - `git diff --check` (plus `--cached`)
- Out of scope (untouched, as required): AUTO, Copilot, onboarding, release
  details, Ocy, install/push, external tests, live Codex or any provider calls.
- If this composition is later accepted upstream, regenerate
  `unio-install.sh` (`python3 -B tools/embed-managed-lead.py`) after any
  further source edit and re-run the frozen Validate set; release gating
  remains a separate decision.
