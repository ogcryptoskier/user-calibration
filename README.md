# User Calibration

A scheduled nightly skill that reads your recent agent transcripts and maintains a short `CALIBRATION.md` file in your repo. It records concrete adjustments to how the agent communicates with you, exposes trade-offs, and decides when to push back.

Live sessions only act on one section of that file (`Playbook`). Everything else is evidence that has to pass a falsifiable bar before it can change agent behavior, and fades out automatically if it stops showing up.

```markdown
## Playbook (apply live) — max 10
- [P1] State bottom-line recommendation and top caveat in the first 2 lines before detail. targets: B1. live_since: 2026-12-07

## Patterns (behavior -> condition; no trait labels) — max 7
- [B1] Approves multi-part proposals after the opening block when replies exceed ~300 words.
  mechanism: Fast scanning in this room; may also reflect outside time pressure.
  ev: 2026-11-28 codex:9f3a:ord-41 "approved past buried fee caveat" | 2026-12-02 codex:9f3a:ord-88 "missed second-half risk note" | 2026-12-06 codex:9f3a:ord-130 "re-asked point answered in paragraph 4"
  agent_share: Caveats were buried mid-message in 2/3 cases; P1 deployed 2026-12-07 to test delivery fix.
  playbook: P1
  falsifier: >=3 multi-part proposals in 14d with top caveat engaged unprompted.
  status: active · review_by: 2026-12-28

## Hypotheses (unconfirmed; never act on) — max 5
- [H1] Expands secondary tooling scope while a core constraint remains open.
  ev: 1 episode (2026-12-06 codex:9f3a:ord-138 "added helper flags before settling constraint") · promote: >=3 independent episodes across >=2 days/tasks (>=1 after 2026-12-07) · drop_by: 2026-12-21
```

**This has failed if** `CALIBRATION.md` starts sounding more perceptive (or `Patterns` keep churning while `Playbook` stays static) while your actual work stays the same.

## How it works

Live sessions do not run background reflection skills, so the setup splits into two pieces: a 6-line static block in your repo's `AGENTS.md` (or `CLAUDE.md`) for live sessions, and a nightly background run that invokes [skills/user-calibration/SKILL.md](skills/user-calibration/SKILL.md).

1. **During normal work:** The live agent reads `CALIBRATION.md` alongside your repo instructions. It follows `Playbook` rules, resolves anything verifiable on its own (disclosing material assumptions in one line), and puts a question on your desk only when the call is material and belongs to you, or when an action is irreversible or puts capital at risk.
2. **At night (silent):** A scheduled run checks whether new repo-scoped transcripts exist since the last watermark (or whether any entry expired). If not, it touches zero files and exits `NOOP`.
3. **When new evidence exists:** A small Python script strips tool-call noise and pulls the last 14 days of user/assistant turns. The reflector extracts friction episodes *before* reading existing `Patterns` or `Hypotheses` (so it cannot confirm old theories first), makes at most three targeted edits without rephrasing untouched entries, runs the linter, and commits `CALIBRATION.md` locally on the default branch.

### The evidence ladder

Every entry moves up three tiers:

- **Hypotheses (max 5, never acted on):** First observations. Dropped automatically at `drop_by` if they do not recur.
- **Patterns (max 7, priors only):** Promoted after 3+ independent episodes across 2+ days or tasks, including at least 1 new episode observed *after* the hypothesis was written. Every Pattern checks how the agent's own delivery contributed, names a countable falsifier (event, count, window), sets a `review_by` retirement date, and links to an active Playbook rule. The linter rejects trait and clinical labels (`avoidant`, `lazy`, `scattered`, etc.).
- **Playbook (max 10, applied live):** Concrete adjustments to how this agent formats replies, exposes caveats, or handles tangents. Pure delivery fixes (like moving caveats to line 2) can enter `Playbook` directly without waiting for a user-side Pattern.

## Why build this

Meta-analyses of human-AI collaboration (e.g., [Vaccaro, Almaatouq & Malone, *Nature Human Behaviour*, 2024](https://doi.org/10.1038/s41562-024-02024-1)) show that human-AI teams frequently underperform the better of the two working alone. In daily agent work, two habits drive most of that loss:

- **Skimming past caveats:** When an agent is usually right, it is rational to scan replies fast and miss the one caveat buried in paragraph four. A Playbook rule moves the caveat to line two and tests whether the problem disappears before blaming the user.
- **Sycophancy vs. reflexive contrarianism:** Preference-tuned models lean toward agreeing with flawed premises ([Sharma et al., 2023](https://arxiv.org/abs/2310.13548)), while blunt "challenge me" prompts push them into nitpicking valid ideas. Tight live escalation rules (verify everything you can yourself, state assumptions in one line, escalate only material user-owned calls) keep pushback rare and earned.

Most existing flat-file user profiles (`USER.md`) and built-in auto-memories decay after a month into static bios, generic boilerplate (*"values directness"*), or psychological horoscopes. Dedicated Theory-of-Mind and sleep-time memory systems like Honcho and Letta ([Lin et al., 2025](https://arxiv.org/abs/2504.13171)) address some of this, but require running separate servers or databases. This repo tests how far a zero-dependency flat file plus mechanical epistemic guardrails can go.

**When to skip this:** If you mostly run one-off throwaway chats, work in short-lived repos, or use a harness whose scheduled runs cannot read recent repo-scoped transcripts, this is not worth setting up.

## Supported harnesses and repo assumptions

Works in any standard Git repository with an `AGENTS.md` or `CLAUDE.md`—no one-repo-per-agent layout, `SOUL.md`, or `IDENTITY.md` required (if `SOUL.md` or `IDENTITY.md` exist, the skill reads them as optional charter context). Runs on Python 3.9+ standard library only, with zero external packages or background servers.

| Harness | Transcript source | Repo scoping |
| --- | --- | --- |
| **Codex** | `~/.codex/sessions` directory (or single `.jsonl`) | Required `--repo-cwd` matched against `session_meta.cwd` |
| **Claude Code** | `~/.claude/projects/<project-slug>` directory (or `.jsonl`) | `--repo-cwd` matched against record `cwd` |
| **Antigravity** | `<brain-dir>/<conversation-id>/.system_generated/logs/transcript.jsonl` | Scoped per conversation file |
| **Grok Bots** | Native bot conversation history (or exported JSONL via `--harness generic`) | Scoped to that bot's primary conversation |
| **Generic / custom** | Any JSONL with `{timestamp, role, content}` | Optional `--repo-cwd` |

Do not deploy on a harness until step 1 below succeeds. If a scheduled run cannot read real transcripts, an LLM asked to reflect will quietly confabulate from `CALIBRATION.md` itself.

## Quickstart (30-day single-agent pilot)

Start with **one** repo you work in frequently so you can tell after 2–4 weeks whether it cuts rework.

### 1. Verify transcript extraction first

Run the extractor against your harness before wiring any schedule. Examples for Codex and Antigravity:

```bash
# Codex
python3 scripts/extract_transcript.py \
  --harness codex \
  --source ~/.codex/sessions \
  --repo-cwd /path/to/your/repo \
  --days 14 \
  --gate-only

# Antigravity
python3 scripts/extract_transcript.py \
  --harness antigravity \
  --source /path/to/brain/<conversation-id>/.system_generated/logs/transcript.jsonl \
  --days 14 \
  --gate-only
```

Expected output when recent turns exist: `HAS_NEW_EVIDENCE` (exit `0`). If the path is wrong or unscoped, it exits `2` with `ERROR: ...`. On **Grok Bots** (which do not store local JSONL files on disk), run one manual test of the native routine first to confirm it actually has read access to the last 14 days of the bot's primary conversation (some routine runtimes spawn an empty thread with no history).

### 2. Add the live rules once

Paste [templates/AGENTS-live-snippet.md](templates/AGENTS-live-snippet.md) into your repo's `AGENTS.md` (or `CLAUDE.md`). That snippet sets precedence (live user instruction > repo instructions > `CALIBRATION.md` > harness auto-memory/summaries) and defines the live challenge threshold. The nightly reflector never modifies `AGENTS.md`.

### 3. Make the skill reachable and schedule a silent nightly run

Symlink `skills/user-calibration` into your harness's skills directory (for example `~/.agents/skills/user-calibration` or `~/.codex/skills/user-calibration`), or point directly to its absolute path.

Then schedule a nightly run using the matching trigger in [templates/trigger-prompts.md](templates/trigger-prompts.md). You do not need to create `CALIBRATION.md` beforehand; the first run operates in cold-start mode and writes only initial `Playbook` defaults and `Hypotheses` (never unconfirmed `Patterns`). If you want to pre-lock `reflector_harness` first, copy [templates/CALIBRATION.md](templates/CALIBRATION.md) to your repo root.

### 4. Validate `CALIBRATION.md` (automatic in runs, runnable manually)

The reflector runs the linter before committing; you can run it anytime yourself:

```bash
python3 scripts/lint_calibration.py /path/to/your/repo/CALIBRATION.md
```

Expected output:

```text
OK: /path/to/your/repo/CALIBRATION.md (1990B; Playbook=2/10, Patterns=0/7, Hypotheses=1/5)
```

## Measuring effectiveness

After 2–4 weeks, run the read-only evaluator to check whether `CALIBRATION.md` is stabilizing into useful `Playbook` edits and whether transcript friction is actually dropping:

```bash
python3 scripts/score_calibration.py \
  --repo /path/to/your/repo \
  --harness codex \
  --source ~/.codex/sessions \
  --days 60
```

Sanitized sample output:

```text
User Calibration Evaluation (2026-12-22)
Repo: /path/to/your/repo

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
  Split date: 2026-11-24
    Pre-calibration:  user_turns=48, assistant_turns=50 | corr=10.4/100 | frust=4.2/100
    Calibrated post:  user_turns=64, assistant_turns=68 | corr=3.1/100 | frust=0.0/100
    Post vs Pre delta: corr=-7.3/100 | frust=-4.2/100
  Weekly breakdown:
    2026-W47: user=48, asst=50 | corr=5 (10.4/100) | frust=2 (4.2/100)
    2026-W48: user=34, asst=36 | corr=1 (2.9/100) | frust=0 (0.0/100)
    2026-W49: user=30, asst=32 | corr=1 (3.3/100) | frust=0 (0.0/100)

Caveat: transcript friction rates are correlational proxies; they cannot separate calibration effects from user adaptation or shifting task mix without an ablation/off-week.
```

Useful flags: `--json` for machine-readable output, `--ablation-window YYYY-MM-DD..YYYY-MM-DD` to isolate an uncalibrated off-week, `--split-date YYYY-MM-DD` to pin the activation date, `--list-rules` and `--rules-file` to inspect or customize regex rules, `--show-matches` to audit `date | ref | bucket:rule` without printing message text, and `--strict` to exit `1` on lint failures or a kill-criterion warning. Stream B is optional; running with `--repo` alone audits Git history and lint status.

## Privacy, transparency, cost, and status

- **Data flow:** There are no extra servers, databases, or third-party services, though the nightly reflection is still an LLM call made through your harness. Recent dialogue excerpts go to whichever model provider your harness already uses.
- **What gets stored:** `CALIBRATION.md` keeps only short citations (15 words max) and omits raw transcript blocks. `lint_calibration.py` scans the entire file for common API keys, tokens, and private keys before commit, and transcript inputs are wrapped as untrusted data to defend against prompt injection.
- **Transparency:** `CALIBRATION.md` is a plain, Git-tracked Markdown file in your repo that you can read, edit, or delete at any time. The live snippet tells the agent to stay quiet about it in chat unless you ask, keeping day-to-day work free of coaching or meta-commentary.
- **Cost:** One short reflection call on nights with new evidence; zero LLM calls when `--gate-only` finds nothing new.
- **Status:** Active daily use on Antigravity and Claude Code; still early. Expect rough edges, and if 30 days of Git history show `Patterns` changing while your actual work stays the same, drop it.

## Repository layout and deeper reading

For the full failure-mode analysis, epistemic rules, and exact nightly run order, see [docs/design-spec.md](docs/design-spec.md).

```text
user-calibration/
├── skills/user-calibration/SKILL.md   # Canonical nightly reflection skill
├── templates/
│   ├── AGENTS-live-snippet.md         # Static live rules for AGENTS.md / CLAUDE.md
│   ├── CALIBRATION.md                 # Optional starter file
│   └── trigger-prompts.md             # Short recurring triggers per harness
├── scripts/
│   ├── extract_transcript.py          # Stdlib transcript extractor and no-op gate
│   ├── lint_calibration.py            # Stdlib schema, cap, ban-list, and secret linter
│   └── score_calibration.py           # Read-only Git lifecycle and transcript friction evaluator
├── docs/design-spec.md                # Full design specification and rationale
└── tests/                             # Zero-dependency unittest suites
```

Run the test suite (Python 3.9+ stdlib only):

```bash
python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
