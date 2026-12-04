# Choose how Unio works

Three independent choices control the workflow. Start with Low reasoning effort and low coordination tier, then
change either when needed.

| Choice | Options | What changes |
| --- | --- | --- |
| Review protocol | Fast / Balanced / Thorough | The depth of checks and independent reviews. |
| Reasoning effort | Low / Medium / Max | How the lead chooses supported reasoning settings for itself, workers and reviewers. |
| Coordination tier | low / medium / high | 1 / 2 / 4 independent workflows per shared account, including the lead. |

Use `fast`, `balanced` and `thorough` for the review protocol. The older `yolo`, `medium` and `safe` aliases remain
accepted. See the [work modes guide](../WORK-MODES.md).

```bash
unio mode fast
unio mode balanced
unio mode thorough
unio tier low                     # account concurrency; separate from reasoning effort
unio lead codex                   # register the lead reservation in its budget group
unio account opencode go-primary  # aliases sharing one budget
unio policy                       # current state (--json for machines)
```

## Reasoning effort: Low, Medium or Max

- **Low (default):** workers sharing the lead model or subscription start at the lowest supported effort; other
  routes use their approved defaults. Raise effort gradually from checked results, with max off.
- **Medium:** the lead adjusts effort to difficulty, including supported xhigh/max for hard reasoning and lower
  settings for routine work.
- **Max:** request each model route's highest permitted, verified supported effort for every new controllable
  assignment.

These are lead instructions, with model-specific controls explained in the
[reasoning guide](../ai/REASONING-PROFILES.md); there is no `unio effort` command yet. Change the prompt's Reasoning
effort field or tell the lead:

```text
Keep Balanced review and low coordination tier. Switch reasoning effort to
Medium for future tasks, using supported max only when difficulty warrants it.
```

Any combination works: Fast + Max and Thorough + Low are valid. Changes apply to new assignments; existing runs keep
their settings and evidence. The lead must remember your choice, preserve the other settings and explain any route
that cannot change effort. Higher effort or concurrency never adds quota or authorizes extra token charges.

Mode and tier let you choose the pace and protect shared subscription budgets. Unio counts its native worker and
review workflows and the registered lead. Sessions launched outside Unio remain uncounted.

New projects include instructions for the lead to read the active policy before delegating. Verified-free OpenCode
models handle routine support; they never become the lead, main feature owner or final approver.

## Manual allowance tracking

`unio capacity` keeps a local record of the remaining allowance you saw for each shared budget group, with its age
and optional reset time. You type the reading; Unio never asks a provider. Inside a workspace it uses that project;
elsewhere pass `--project PATH`.

```bash
unio capacity record --group codex --window five-hour --window-minutes 300 \
    --remaining-percent 42 --observed-at 2026-10-09T14:00:00+02:00 \
    --reset-at 2026-10-09T17:30:00+02:00
unio capacity show --group codex   # --json for machines
```

Only a fresh reading (default: under 15 minutes old) counts as usable. A missing, stale, expired or invalid reading
shows as Unknown, never as 100%. A passed reset is not proof of a refill: record a new reading. Other clients can
spend the same budget. Details: [manual capacity readings](../development/CAPACITY-READINGS.md).

Codex has an optional automatic allowance source. You run it explicitly; neither the browser nor `show` ever starts
it:

```bash
unio capacity refresh codex --group codex   # one read-only metadata request
unio capacity show --provider codex          # local cache only
```

The refresh asks the installed `codex app-server` for account and rate-limit metadata only: no model turn, login or
token refresh. It stores the 5h and weekly windows separately from your manual readings. A failed refresh turns that
group Unknown and keeps the earlier reading as history only. Other providers stay manual or Unknown.
