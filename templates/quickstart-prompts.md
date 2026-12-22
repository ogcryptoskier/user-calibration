# Quickstart & Evaluation Prompts

Paste the matching prompt into an agent session inside the target repo. The agent handles verifying transcript access, adding the live rules snippet, linking the skill, and wiring the nightly schedule.

---

## Setup Prompts

### 1. Codex (CLI & ChatGPT macOS desktop)

*(Local sessions only—requires local session logs under `~/.codex/sessions`.)*

```text
Set up `user-calibration` (from https://github.com/ogcryptoskier/user-calibration or my local clone at <path-to-user-calibration>) for this repository:

1. Verify local transcript access first by running `scripts/extract_transcript.py` against `~/.codex/sessions` scoped to this repo (14-day window, gate-only check). Stop and tell me if it cannot read recent sessions.
2. Append `templates/AGENTS-live-snippet.md` to this repo's `AGENTS.md` (creating it if needed) without modifying unrelated rules.
3. Symlink `skills/user-calibration` into `~/.codex/skills/user-calibration` (or `~/.agents/skills/user-calibration`).
4. Help me schedule a silent nightly automation using the Codex trigger in `templates/trigger-prompts.md` with my local timezone and exact paths.
5. Do not create or populate `Patterns` manually—let the first nightly run start cleanly in cold-start mode.
```

### 2. Claude Code

```text
Set up `user-calibration` (from https://github.com/ogcryptoskier/user-calibration or my local clone at <path-to-user-calibration>) for this repository:

1. Locate this project's session directory under `~/.claude/projects/` and verify `scripts/extract_transcript.py` can read recent sessions scoped to this repo (14-day window, gate-only check). Stop and tell me if unreadable.
2. Append `templates/AGENTS-live-snippet.md` to this repo's `CLAUDE.md` (or `AGENTS.md`) without altering existing instructions.
3. Link `skills/user-calibration` where Claude Code can invoke it.
4. Set up a silent nightly scheduled run using the Claude Code trigger in `templates/trigger-prompts.md` with my local timezone and exact paths.
5. Leave `Patterns` empty on setup so the first nightly run starts cleanly in cold-start mode.
```

### 3. Antigravity

```text
Set up `user-calibration` (from https://github.com/ogcryptoskier/user-calibration or my local clone at <path-to-user-calibration>) for this repository:

1. Verify `scripts/extract_transcript.py` can read this conversation's `transcript.jsonl` (14-day window, gate-only check). Stop and tell me if unreadable.
2. Append `templates/AGENTS-live-snippet.md` to this repo's `AGENTS.md` without modifying unrelated rules.
3. Ensure `skills/user-calibration` is linked under `~/.agents/skills/user-calibration`.
4. Schedule a silent nightly automation using the Antigravity trigger in `templates/trigger-prompts.md` with my local timezone and exact paths.
5. Let the first nightly run initialize `CALIBRATION.md` in cold-start mode.
```

### 4. Grok Bots

*(Grok Bots do not store local JSONL transcripts on disk.)*

```text
Set up `user-calibration` (from https://github.com/ogcryptoskier/user-calibration) for this repo/workspace:

1. Run one manual test first to confirm a scheduled routine can actually read the last 14 days of this bot's primary conversation history (not an empty routine thread). Stop and tell me if it cannot.
2. Add the live rules from `templates/AGENTS-live-snippet.md` to the bot's repo instructions.
3. Schedule a silent nightly routine using the Grok Bots trigger in `templates/trigger-prompts.md`.
```

---

## Measuring Effectiveness Prompt

After 2–4 weeks, paste this into the agent inside the calibrated repo (works across Codex, Claude Code, and Antigravity; Grok Bots have no local logs, so only the Git history half runs):

```text
Run a read-only effectiveness check on `CALIBRATION.md` for this repository using `scripts/score_calibration.py` from `user-calibration`:

1. Audit this repo's `CALIBRATION.md` Git history and current lint status, plus the last 60 days of local conversation logs for this repo using default settings.
2. Show me the full plain-text report and summarize in 3–4 plain sentences whether `Playbook` rules are stabilizing and whether correction or frustration rates are moving.
3. Do not print raw message text and do not edit any files.
```

To run an off-week, move `CALIBRATION.md` out of the repo for a week without committing the removal. Nightly runs then exit `NOOP paused` instead of creating a new file. Move it back afterwards and add: *"Also isolate `<start-date>` to `<end-date>` as an uncalibrated off-week and compare it against the calibrated weeks."*
