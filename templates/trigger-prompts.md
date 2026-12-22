# Recurring Trigger Prompt Templates

Keep every harness trigger prompt to <=6 lines. The trigger prompt supplies
environment-specific bindings (repo path, harness, exact repo-scoped evidence
source, and optional read-only baseline memory allowlist) while `SKILL.md`
remains 100% generic. Keep the `Run skill: ...user-calibration...` first line as
written: the extractor uses it to leave this skill's own runs out of the evidence.

---

## 1. Antigravity (Scheduled Task / Cron)

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=antigravity. Write only if CALIBRATION.md reflector_harness matches (or on Cold-Start Run 1); else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness antigravity --source <abs-brain-dir>/.system_generated/logs/transcript.jsonl --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Lint a temp candidate with `python3 <abs-path-to>/scripts/lint_calibration.py <candidate>` before replacing CALIBRATION.md and committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 2. Codex (Heartbeat / Automation)

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=codex. Write only if CALIBRATION.md reflector_harness matches (or on Cold-Start Run 1); else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness codex --source ~/.codex/sessions --repo-cwd <abs-repo-path> --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Lint a temp candidate with `python3 <abs-path-to>/scripts/lint_calibration.py <candidate>` before replacing CALIBRATION.md and committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 3. Claude Code (Scheduled / Headless Run)

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=claude-code. Write only if CALIBRATION.md reflector_harness matches (or on Cold-Start Run 1); else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness claude-code --source ~/.claude/projects/<project-slug> --repo-cwd <abs-repo-path> --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Lint a temp candidate with `python3 <abs-path-to>/scripts/lint_calibration.py <candidate>` before replacing CALIBRATION.md and committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 4. Grok Bots (Native Routine)

Grok Bots do not store local JSONL transcripts on disk. Verify with one manual
test run that the scheduled routine can read the last 14 days of the bot's
primary conversation (not just an empty routine thread), then schedule:

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=grok. Write only if CALIBRATION.md reflector_harness matches (or on Cold-Start Run 1); else read-only NOOP.
Evidence: review the last 14 days of this bot's primary conversation history natively (or export to a temp JSONL file, run `extract_transcript.py --harness generic`, and delete the temp file). Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Lint a temp candidate with `python3 <abs-path-to>/scripts/lint_calibration.py <candidate>` before replacing CALIBRATION.md and committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 5. Generic / Custom Harness

Do **not** deploy on a harness until you verify that scheduled runs can read
repo-scoped transcripts from recent sessions. If verified, export or point
`--harness generic` at a JSONL transcript (`{timestamp, role, content}`):

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=<harness-name>. Write only if CALIBRATION.md reflector_harness matches (or on Cold-Start Run 1); else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness generic --source <abs-transcript-jsonl> --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Lint a temp candidate with `python3 <abs-path-to>/scripts/lint_calibration.py <candidate>` before replacing CALIBRATION.md and committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```
