# User Calibration

Most agent setups treat the model as the moving part and the human as a static config file. In reality, the human is every bit as much a variable as the model: sharp some days, tired or skimming past key details others. Static `USER.md` files go stale fast.

`user-calibration` is a silent nightly skill that reads your recent agent conversations and keeps one short, Git-tracked `CALIBRATION.md`, so the agent adapts how it works with you.

## Why build this?

Working with the same agent every day exposes a simple mismatch: models improve fast, yet most setups still treat the human on the other side of the keyboard as fixed. How humans work changes over weeks and months, and their focus shifts from Tuesday morning to Friday night. When an agent never adapts to how a specific person actually reads, skims, and makes decisions, collaboration quietly degrades into repeating the same corrections.

Research on human-AI teams finds they often underperform the better of the two working alone ([Vaccaro, Almaatouq & Malone, *Nature Human Behaviour*, 2024](https://doi.org/10.1038/s41562-024-02024-1)). In day-to-day agent work, I keep running into two habits:

- **Skimming past caveats:** When an agent gets things right most of the time, scanning fast makes sense to the human—and as a result, a buried caveat or a bundled risky step gets missed easily. Testing an agent-side delivery fix first (isolating the risky step or moving the caveat to line two) solves the problem at the source before blaming the human.
- **Agreeing too easily vs. nitpicking everything:** Models trained on human preferences lean toward agreeing with shaky premises ([Sharma et al., 2023](https://arxiv.org/abs/2310.13548)), while blunt "challenge me" prompts turn them into nags. Clear live rules—verify everything verifiable on its own, state assumptions in one line, and put only material human-owned or irreversible calls on the table—keep pushback rare and earned.

Built-in harness memories and manual `USER.md` files often drift over a few weeks into static bios, generic flattery (*"values directness"*), or self-confirming horoscopes. Dedicated memory systems like Honcho and Letta ([Lin et al., 2025](https://arxiv.org/abs/2504.13171)) address parts of this by running separate servers or databases. This repo tests how far a flat Markdown file and a few hard rules can go.

## How it works

`CALIBRATION.md` splits into three sections that act as a filter:

- **Playbook (max 10):** Concrete rules the live agent follows when structuring replies, flagging caveats, or deciding when to push back. This is the only section that changes live behavior. Each new rule cites the friction behind it and carries a `review_by` date so stale rules do not linger forever.
- **Patterns (max 7):** Recurring collaboration habits backed by repeated evidence and paired with an active `Playbook` rule. They explain why a rule exists and carry a `review_by` date for retirement if the habit fades.
- **Hypotheses (max 5):** Early observations waiting to be confirmed or disproved. The live agent ignores them, and they carry a `drop_by` date if they fail to recur.

Entries never expire on their own: the automated checker flags past-due dates, and the nightly model renews or removes those entries on the next run.

Live sessions skip background reflection skills, so the setup splits into two pieces: a 6-line static block in a repo's `AGENTS.md` (or `CLAUDE.md`) and a silent nightly run invoking [skills/user-calibration/SKILL.md](skills/user-calibration/SKILL.md).

1. **During live work:** The agent reads `CALIBRATION.md` alongside repo rules, follows `Playbook` entries quietly (never bringing up the file in chat unless asked), resolves verifiable questions on its own, and escalates only material human-owned or irreversible calls.
2. **At night (silent):** A scheduled check looks for new messages **from the human** since the last run (scheduled prompts, other agents, and this skill's own runs are ignored), or any past-due entries. If nothing qualifies, it touches zero files and exits with no operation (`NOOP`).
3. **When new human messages exist:** `extract_transcript.py` removes raw command output, injected context, and subagent chats, labels automated prompts so they serve only as context, and pulls the last 14 days of dialogue. Messages over 1,200 characters are shortened from the middle and marked with their full length so the model can read the whole message before judging a missed detail. The nightly pass extracts collaboration breakdowns *before* reading existing `Patterns` or `Hypotheses` (blocking confirmation bias), validates a temporary candidate file with `lint_calibration.py` before replacing `CALIBRATION.md`, and commits locally on the default branch.

### Guardrails that stop memory rot

- **How a Hypothesis becomes a Pattern:** An early observation graduates to a `Pattern` only after showing up in 3 separate examples across at least 2 different days or tasks—including at least 1 new example seen *after* the hypothesis was first written. That keeps the agent from inventing patterns just by re-reading old chats.
- **How Patterns connect to the Playbook:** A `Pattern` explains *why* a collaboration habit happens, while the `Playbook` holds the concrete rule the agent actually follows. Every `Pattern` must pair with an active `Playbook` rule (unlinked patterns get deleted), and straightforward delivery fixes—like returning a full updated draft—can enter the `Playbook` directly without waiting for a `Pattern`.
- **How entries get reviewed or retired:** New `Playbook` rules cite the friction that prompted them and get a `review_by` date. Before blaming the human, each `Pattern` records how the agent's own delivery contributed, names a countable sign that the habit has gone away (for example, 3 proposals in 14 days where the risky step was caught unprompted), and sets a `review_by` date. Past-due entries are flagged for the nightly model to renew with fresh evidence or remove.
- **What a script enforces vs. what the model is asked to follow:**
  - *Enforced by `lint_calibration.py` (run on a temporary copy before replacing `CALIBRATION.md`):* section caps (`10` Playbook / `7` Patterns / `5` Hypotheses), strict entry formatting so no rule can sit outside the counted `- [ID]` layout, valid `Playbook` links on every `Pattern`, **exactly 3 distinct evidence pointers per `Pattern`**, **at most 15 words per evidence note**, banned personality or clinical labels (`avoidant`, `lazy`, `impatient`, `scattered`), banned generic fluff (`values directness`), banned daily-mood (`Pulse`) sections, and common API/private key formats.
  - *Warned about, but not blocked:* a `Playbook` rule with no evidence or no `review_by` date, and any entry past its date.
  - *Asked of the nightly model in `SKILL.md` (unchecked by script):* spreading examples across 2+ days or tasks, waiting for 1 new example after the hypothesis was written, checking agent delivery first, changing at most 3 entries per night, dropping the weakest entry when a section is full, and leaving untouched lines unedited.

## What `CALIBRATION.md` looks like

Here is an annotated example of the `CALIBRATION.md` file loaded into an agent's context (`//` notes added for readers):

```text
## Playbook (apply live) — max 10
// Live sessions act ONLY on this section; rules carry evidence and a review date
- [P1] Split any irreversible or external step (DB migration, tag push, file deletion) into its own 1-line confirmation with blast radius, separate from routine code diffs. targets: B1. live_since: 2026-12-07
  ev: 2026-12-06 codex:9f3a:ord-130 "missed config deletion at bottom of 5-item plan" · review_by: 2027-01-06
// Pure delivery fixes can enter Playbook directly without waiting for a Pattern
- [P2] When iterating on a short spec or doc across turns, return the full updated text every turn so it can be reviewed in one read. targets: delivery-only. live_since: 2026-12-11
  ev: 2026-12-10 codex:9f3a:ord-140 "asked for full draft after partial diff snippet" · review_by: 2027-01-10

## Patterns (behavior -> condition; no trait labels) — max 7
// Priors only; needs 3 distinct episodes (>=1 after hypothesis creation) and a linked Playbook rule
- [B1] Approves bundled multi-step plans with a 1–2 word reply ("ship it", "do it") when routine edits sit above an irreversible step.
  mechanism: Fast approval scanning late in a session; may also reflect mobile triage.
  ev: 2026-11-28 codex:9f3a:ord-41 "approved schema drop bundled under lint cleanup" | 2026-12-02 codex:9f3a:ord-88 "greenlit tag push buried in test summary" | 2026-12-06 codex:9f3a:ord-130 "missed config deletion at bottom of 5-item plan"
  // Agent delivery checked first before blaming the user
  agent_share: Bundled irreversible steps inside routine summaries in 3/3 cases; P1 deployed 2026-12-07 to isolate them.
  playbook: P1
  // Countable retirement condition + review date (flagged when past due)
  falsifier: >=3 bundled proposals in 14d where user explicitly splits or questions the high-risk step unprompted.
  status: active · review_by: 2026-12-28

## Hypotheses (unconfirmed; never act on) — max 5
// Waiting room; flagged for removal at drop_by if it fails to recur
- [H1] Expands secondary CLI flags or refactors before locking the core output schema.
  ev: 1 episode (2026-12-06 codex:9f3a:ord-138 "added 3 export flags before deciding JSON fields") · promote: >=3 independent episodes across >=2 days/tasks (>=1 after 2026-12-07) · drop_by: 2026-12-21
```

## Supported harnesses

Works in any Git repo with an `AGENTS.md` or `CLAUDE.md` (`SOUL.md` and `IDENTITY.md` are optional). Runs on Python 3.9+ standard library only—zero external packages or background servers.

| Harness | Where conversation history lives | How it stays limited to one project |
| --- | --- | --- |
| **Codex (CLI & ChatGPT macOS desktop)** | Local `~/.codex/sessions` logs *(local code sessions only; cloud-only ChatGPT sessions have no local logs, and automated review and subagent sessions are skipped)* | Filters session logs to the target repo's folder path |
| **Claude Code** | Local `~/.claude/projects/<project-slug>` logs | Filters session logs to the target repo's folder path |
| **Antigravity** | One local `<brain-dir>/<conversation-id>/.system_generated/logs/transcript.jsonl` file *(passing a folder holding several conversations is refused)* | Reads that single conversation file |
| **Grok Bots** | Native bot conversation history via scheduled routine *(no supported local log; the scoring script can check Git history there, while conversation-friction scoring is unavailable)* | Limited to that bot's primary conversation |
| **Other / custom** | Any local JSONL log with `{timestamp, role, content}` | Optional folder-path filter |

Always confirm the agent can read real recent logs before turning on a nightly schedule. When a scheduled run cannot access real conversation history, an LLM asked to reflect will quietly make things up from `CALIBRATION.md` itself.

## Quickstart (30-day pilot)

Start with **one** active repo so it is easy to tell after 2–4 weeks whether corrections and redos with the agent actually drop. Setting it up takes four steps—and the coding agent itself can handle all of them:

1. **Verify log access:** Confirm the agent can read recent conversation history for this specific repo.
2. **Add the live rules once:** Append the 6-line block from [templates/AGENTS-live-snippet.md](templates/AGENTS-live-snippet.md) to the repo's `AGENTS.md` (or `CLAUDE.md`). The nightly pass never modifies that file.
3. **Link the skill:** Make `skills/user-calibration` reachable from the harness's skills directory.
4. **Schedule the silent nightly run:** Wire up a recurring nightly trigger from [templates/trigger-prompts.md](templates/trigger-prompts.md). The first run creates `CALIBRATION.md` automatically with initial `Playbook` defaults and `Hypotheses` (or, if [templates/CALIBRATION.md](templates/CALIBRATION.md) is copied in beforehand, replaces its starter `unclaimed` harness tag automatically).

To have **Codex / ChatGPT macOS desktop** set this up automatically, paste the prompt below into a session inside the target repo. Matching setup prompts for **Claude Code**, **Antigravity**, and **Grok Bots** live in [templates/quickstart-prompts.md](templates/quickstart-prompts.md).

```text
Set up `user-calibration` (from https://github.com/ogcryptoskier/user-calibration or my local clone at <path-to-user-calibration>) for this repository:

1. Verify local transcript access first by running `scripts/extract_transcript.py` against `~/.codex/sessions` scoped to this repo (14-day window, gate-only check). Stop and tell me if it cannot read recent sessions.
2. Append `templates/AGENTS-live-snippet.md` to this repo's `AGENTS.md` (creating it if needed) without modifying unrelated rules.
3. Symlink `skills/user-calibration` into `~/.codex/skills/user-calibration` (or `~/.agents/skills/user-calibration`).
4. Help me schedule a silent nightly automation using the Codex trigger in `templates/trigger-prompts.md` with my local timezone and exact paths.
5. Do not create or populate `Patterns` manually—let the first nightly run start cleanly in cold-start mode.
```

## Measuring effectiveness

After 2–4 weeks, run a read-only check (`scripts/score_calibration.py`, zero LLM calls, no fake overall grade) to look at two things:

- **History and health of `CALIBRATION.md`:** Checks whether the file passes validation, whether `Playbook` rules are actually evolving, whether the nightly pass is pointlessly rewriting untouched lines, and whether `Patterns` are churning while `Playbook` stays frozen (waits for at least 4 commits over 14 days before calling it).
- **Conversation friction over time:** Counts **human messages only** (skipping automated prompts, injected context, subagents, and this skill's own runs) across two rough phrase-matching buckets per 100 human messages—explicit correction/redo phrases and negative frustration cues—after stripping code blocks, quotes, and casual positive slang. Because phrase matching is rough, it misses some subtle corrections and catches occasional false ones. Compares weekly rates and before-vs-after rates, requiring at least 20 human messages per window before showing a change.

The defaults work out of the box—paste this prompt into the agent inside the calibrated repo:

```text
Run a read-only effectiveness check on `CALIBRATION.md` for this repository using `scripts/score_calibration.py` from `user-calibration`:

1. Audit this repo's `CALIBRATION.md` Git history and current lint status, plus the last 60 days of local conversation logs for this repo using default settings.
2. Show me the full plain-text report and summarize in 3–4 plain sentences whether `Playbook` rules are stabilizing and whether correction or frustration rates are moving.
3. Do not print raw message text and do not edit any files.
```

Running that prompt lets the agent produce a report along these lines (synthetic 28-day example):

```text
User Calibration Evaluation (2026-12-22)
Repo: /path/to/repo

Stream A — CALIBRATION.md History & Lint
  Lint: PASS (2410B)
  Git history: 14 commit(s) over 28d (3.5/wk, last substantive edit 4d ago)
  Playbook: active=3/10 [P1(2026-11-24), P2(2026-12-01), P3(2026-12-09)] · added=4, retired=1, post-init edits=4
  Patterns: active=2/7 · resolved=1, post-init edits=3 (3 commits), lingering=none, repeat-edited=none
  Hypotheses: active=1/5 · total seen=5, dropped/promoted=4
  Minimal-diff paraphrase churn: 0
  Kill criterion: OK — Playbook activity and Pattern lifecycle within healthy bounds.

Stream B — Transcript Friction Proxies (codex, last 60d)
  Overall: user_turns=112, assistant_turns=118 | correction_rework=7 (6.2/100) | frustration_signal=2 (1.8/100)
  Not counted as human: 31 automated prompt(s), 12 injected message(s)
  Split date: 2026-11-24
    Pre-calibration:  user_turns=48, assistant_turns=50 | corr=10.4/100 | frust=4.2/100
    Calibrated post:  user_turns=64, assistant_turns=68 | corr=3.1/100 | frust=0.0/100
    Post vs Pre delta: corr=-7.3/100 | frust=-4.2/100
  Weekly breakdown:
    2026-W47: user=48, asst=50 | corr=5 (10.4/100) | frust=2 (4.2/100)
    2026-W48: user=18, asst=19 | corr=1 (5.6/100) | frust=0 (0.0/100)
    2026-W49: user=16, asst=17 | corr=0 (0.0/100) | frust=0 (0.0/100)
    2026-W50: user=16, asst=17 | corr=1 (6.2/100) | frust=0 (0.0/100)
    2026-W51: user=14, asst=15 | corr=0 (0.0/100) | frust=0 (0.0/100)

Caveat: transcript friction rates are correlational proxies; they cannot separate calibration effects from user adaptation or shifting task mix without an ablation/off-week.
```

From that report, the agent gives a plain-English assessment of whether collaboration is actually improving.

**Optional checks worth knowing about:** To test whether friction genuinely comes back without calibration, move `CALIBRATION.md` out of the repo for a week without committing the removal—nightly runs will see its prior Git history and exit `NOOP paused` instead of recreating a fresh file—then move it back afterwards and ask the agent to compare that off-week against calibrated weeks. The agent can also show which phrases triggered friction matches (dates and rule names only, never raw message text) to audit false positives.

**One thing to watch out for:** It is easy to mistake a smart-sounding file for real progress—a classic placebo effect. If collaboration feels smoother even though `Playbook` has barely changed over time, calibration is probably not what is driving the improvement. Likewise, if `Patterns` keep churning while corrections and redos with the agent stay just as frequent, the loop is generating commentary without earning its keep.

## Privacy, cost, and status

- **Built-in security (no third-party packages):** Every script runs on Python's built-in standard library alone—zero third-party packages to audit, no background servers, and no external databases. Nightly reflection uses only whichever model provider the harness already runs.
- **Minimal stored data:** The skill instructs the model to omit raw chat blocks, and `lint_calibration.py` enforces a 15-word cap on every evidence note. Before replacing `CALIBRATION.md`, the checker scans for common API-key, token, and private-key formats (covering common providers, though no regex scan catches every possible secret), and conversation logs are wrapped as untrusted data to guard against prompt injection.
- **Full human visibility:** Everything stays in one plain, Git-tracked Markdown file that a human can read, edit, or delete at any time.
- **Cost:** A quiet night (`NOOP`) still uses one small scheduled prompt turn to run the gate check while skipping reflection. On nights with new human messages, reflection size scales with how busy the last 14 days were (an active repo can run to hundreds of thousands of characters).
- **Project status:** Early release. Expect rough edges, and pilot it on one active repo for 30 days before rolling it out further.

## Repository layout and tests

Full failure-mode analysis, epistemic rules, and exact nightly run order live in [docs/design-spec.md](docs/design-spec.md).

```text
user-calibration/
├── skills/user-calibration/SKILL.md   # Canonical nightly reflection skill
├── templates/
│   ├── AGENTS-live-snippet.md         # Static live rules for AGENTS.md / CLAUDE.md
│   ├── CALIBRATION.md                 # Optional starter file (any harness; 'unclaimed' set on Run 1)
│   ├── quickstart-prompts.md          # Copy-paste setup and evaluation prompts per harness
│   └── trigger-prompts.md             # Short recurring nightly triggers per harness
├── scripts/
│   ├── extract_transcript.py          # Stdlib transcript extractor and no-op gate
│   ├── lint_calibration.py            # Stdlib schema, cap, ban-list, and secret linter
│   └── score_calibration.py           # Read-only Git lifecycle and transcript friction evaluator
├── docs/design-spec.md                # Full design specification and rationale
└── tests/                             # Zero-dependency unittest suites (33 tests)
```

```bash
python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
