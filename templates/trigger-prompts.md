# Recurring Trigger Prompt Templates

Keep every harness trigger prompt to <=6 lines. The trigger prompt supplies
environment-specific bindings (repo path, harness, exact repo-scoped evidence
source, and optional read-only baseline memory allowlist) while `SKILL.md`
remains 100% generic.

---

## 1. Antigravity (Scheduled Task / Cron)

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=antigravity. Write only if CALIBRATION.md reflector_harness matches; else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness antigravity --source <abs-brain-dir>/.system_generated/logs/transcript.jsonl --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Validate with `python3 <abs-path-to>/scripts/lint_calibration.py <abs-repo-path>/CALIBRATION.md` before committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 2. Codex (Heartbeat / Automation)

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=codex. Write only if CALIBRATION.md reflector_harness matches; else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness codex --source ~/.codex/sessions --repo-cwd <abs-repo-path> --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Validate with `python3 <abs-path-to>/scripts/lint_calibration.py <abs-repo-path>/CALIBRATION.md` before committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 3. Claude Code (Scheduled / Headless Run)

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=claude-code. Write only if CALIBRATION.md reflector_harness matches; else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness claude-code --source ~/.claude/projects/<project-slug> --repo-cwd <abs-repo-path> --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Validate with `python3 <abs-path-to>/scripts/lint_calibration.py <abs-repo-path>/CALIBRATION.md` before committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```

## 4. Other Harnesses (Grok Bots / Custom)

Do **not** deploy on a harness until you verify that scheduled runs can read
repo-scoped transcripts from recent sessions. If verified, export or point
`--harness generic` at a JSONL transcript (`{timestamp, role, content}`):

```text
Run skill: <abs-path-to>/skills/user-calibration/SKILL.md in repo <abs-repo-path>. TZ=<IANA-timezone>.
Harness=<harness-name>. Write only if CALIBRATION.md reflector_harness matches; else read-only NOOP.
Evidence: extract via `python3 <abs-path-to>/scripts/extract_transcript.py --harness generic --source <abs-transcript-jsonl> --days 14`. Unreadable -> ERROR, never synthesize.
Optional baseline_memory_allowlist (read-only contrast): <comma-separated paths or "none">.
Validate with `python3 <abs-path-to>/scripts/lint_calibration.py <abs-repo-path>/CALIBRATION.md` before committing.
Silent to the user. Final output exactly one line: NOOP | EDIT <ids> | ERROR <reason>.
```
