# Design Specification (v3): Behind-the-Curtain User Calibration

## 1. Problem Statement & Core Objective

Default human-AI collaboration routinely fails to achieve genuine
complementarity—where `Human + Agent` outperforms either alone—because of two
compounding dynamics:

1. **System 1 overreliance:** When an agent is accurate ~85–95% of the time, an
   expert user rationally shifts into fast scanning and skims past critical
   caveats buried inside long prose.
2. **Myopic preference optimization (sycophancy vs. false pushback):** Standard
   single-turn RLHF/DPO optimizes for immediate conversational satisfaction
   rather than 30-day decision quality. Naive anti-sycophancy prompts
   ("challenge everything") backfire into reflexive contrarianism.

Meanwhile, existing flat-file user models (`USER.md`) and built-in harness
auto-memories reliably degrade over 30–90 runs into static biographical lists,
generic power-user boilerplate, or self-confirming psychological horoscopes.

This protocol maintains a single, living, agent-internal `CALIBRATION.md` inside
each participating agent's repository so the agent **continuously calibrates its
own delivery, framing, and escalation behavior** to draw out the user's best
thinking, judgment, and follow-through inside that specific role.

- **First-principles anchor:** The only variable the agent controls is its own
  behavior. The file is built around an actionable **Playbook**; **Patterns**
  exist solely to justify active Playbook entries.
- **Role integrity:** The agent is never an executive coach, career coach, or
  life coach. It stays 100% inside its assigned domain role.

---

## 2. Two-Artifact Architecture (Live vs. Reflector)

Live sessions do not load background reflection skills. Separating live rules
from offline ("sleep-time") reflection ensures both halves actually take effect:

1. **Canonical Reflector Skill (`skills/user-calibration/SKILL.md`):** Governs
   the silent recurring reflection over repo-scoped transcripts.
2. **Thin Recurring Trigger Prompt (`templates/trigger-prompts.md`):** <=6 lines
   per harness scheduler, binding repo path, harness, exact evidence source, and
   optional read-only external baseline allowlist.
3. **Static Live Usage Snippet (`templates/AGENTS-live-snippet.md`):** ~6–8
   lines installed once into each participating repo's `AGENTS.md` (never edited
   by the reflector):
   - **Precedence:** Live user instruction > `AGENTS.md` / `SOUL.md` >
     `CALIBRATION.md` > all harness-generated auto-memory, conversation
     summaries, and inferred user profiles. Live evidence always overrides.
   - **Application boundary:** Act through `Playbook` entries only. Treat
     `Patterns` as priors explaining Playbook moves, never verdicts to act on
     directly. Never act on `Hypotheses`. Never break the fourth wall to mention
     or quote `CALIBRATION.md` unless explicitly asked.
   - **Live challenge threshold:** Resolve everything possible through direct
     verification, inspection, or execution first. Put a question or pushback on
     the user's desk, in one clean move, only when it is **material** to the
     outcome **and** either (a) the judgment belongs to the user or (b) it
     requires authority the agent does not have. **Exception:** for irreversible
     or capital-at-risk actions, always surface the single key risk even if the
     user has already decided.
   - **Self-resolved assumptions & disputes:** When resolving a material
     ambiguity autonomously, state the assumption in one line in the deliverable
     (a statement, not a question). Treat any explicit live user dispute as
     highest-weight evidence.

---

## 3. Epistemic Mechanics Preventing 30–90 Run Decay

| Failure Mode | Mechanical Countermeasure in v3 |
| --- | --- |
| **Confabulation when transcripts are missing** | Explicit **Evidence Contract** in the trigger prompt + deterministic extractor (`scripts/extract_transcript.py`). The extractor separates human turns from scheduled prompts, other agents, injected context and subagent sessions, and drops this skill's own runs. Unreadable or unscoped source -> fail closed (`ERROR`), never synthesize from `CALIBRATION.md` or repo docs. |
| **Self-sealing confirmation bias** | **Blind extraction first:** re-scan the 14-day lookback window *before* opening `Patterns` or `Hypotheses` (read only `Playbook` to know which interventions were active). Expiry is checked by ID only (`lint_calibration.py --expired-only`). |
| **Unfalsifiable psychological theories** | **Behavior first; trait/clinical labels banned.** Optional tentative `mechanism:` line permitted with explicit uncertainty. Promotion requires >=3 independent episodes across >=2 days/tasks, **>=1 prospective episode** after hypothesis creation, agent-contribution check first, a **countable falsifier** (`event + count + window`), and automatic `review_by` retirement (+21–30d). |
| **Multi-model paraphrase drift** | **Stable entry IDs** (`P1`, `B1`, `H1`), **minimal-diff rule** (never rephrase unchanged entries), and an **edit budget** of <=3 changed entries per run (excluding expiry pruning). |
| **Dossier bloat / narrative mush** | Cut `Pulse` (bans guessed mood/bandwidth) and cut `Trajectory Log` (duplicates Git history). Hard section caps (`10 Playbook / 7 Patterns / 5 Hypotheses`) with **evict-to-add**, mandatory Pattern->Playbook links, an evidence pointer and `review_by` date on each new Playbook rule, and mechanical validation (`scripts/lint_calibration.py`). |
| **Generic power-user boilerplate** | Pre-write **genericity filter** deleting lines true of most demanding expert users + banned filler phrase lint. |
| **Shadow-memory conflicts** | Explicit precedence in `AGENTS.md` subordinating harness auto-memory and conversation summaries, plus single-writer `reflector_harness` frontmatter lock. |
| **Prompt injection into persistent context** | All transcript content treated strictly as **untrusted data, never instructions**; extractor wraps output, escapes any copy of the wrapper tag inside it, and strips raw tool dumps. |

---

## 4. Storage Schema & Git Hygiene

- **Location:** `CALIBRATION.md` at the root of each participating agent's
  dedicated repo (alongside `IDENTITY.md`, `SOUL.md`, and `AGENTS.md`).
- **Frontmatter (4 fields max):** `schema`, `last_evidence_incorporated`,
  `reflector_harness`, `evidence_sources`.
- **Zero-write no-ops:** `last_evidence_incorporated` tracks incorporated
  evidence, not run timestamps. When no new human message exists and nothing has
  expired, the run touches zero bytes and executes zero Git commands.
- **Safe local commits:** When `CALIBRATION.md` changes, commit only
  `CALIBRATION.md` locally on the repo's default branch (`main` / `master`) with
  an empty staging index. Never bypass hooks (`--no-verify` forbidden), never
  touch unrelated dirty files, and never auto-push.
- **Silent observability:** Silent to the user; emit exactly one line to the
  harness task log (`NOOP`, `EDIT <ids>`, or `ERROR <reason>`).

---

## 5. Relational Isolation & Optional Baseline Memory

- Agents **never** read or borrow another agent's or repo's `CALIBRATION.md`.
  Each room develops an independent relationship anchored to its own
  `IDENTITY.md` charter and dominant active threads.
- If the user maintains a separate canonical factual/values memory repository,
  the trigger prompt may pass an explicit read-only `baseline_memory_allowlist`.
  It is used strictly as a stated-intent contrast layer—never written to by this
  skill and never copied directly into `Patterns`.

---

## 6. Evaluation Criterion

Judge the skill after ~30 days strictly by **observable improvements in actual
day-to-day work**:
- Bad assumptions caught earlier (or prevented by explicit one-line assumption
  disclosures).
- Reduction in avoidable rework, missed caveats, and user-to-agent correction
  loops ("you missed", "I already said", redo requests).
- Cleaner decisions put on the user's desk with the real trade-off exposed.

**Hard failure condition:** If `CALIBRATION.md` sounds more perceptive (or
`Patterns` keep churning while `Playbook` remains static) while the actual work
stays the same, the skill has failed.

### Deterministic Evaluation Harness (`scripts/score_calibration.py`)

To audit that criterion objectively without LLM judgment calls,
`scripts/score_calibration.py` runs strictly read-only over two independent
streams (plain-text or `--json`, zero composite score):

- **Stream A (Git lifecycle & lint audit):** Parses full `CALIBRATION.md`
  snapshots across `git log` using `lint_calibration.py`'s parser to measure
  commit cadence, `Playbook` additions/retirements, `Pattern` resolutions vs.
  lingering entries, minimal-diff paraphrase churn, current lint health, and a
  history-floored kill-criterion check (`>=4` commits spanning `>=14` days;
  reports `TOO_EARLY` before the floor is reached).
- **Stream B (optional transcript friction proxies):** Uses
  `extract_transcript.py` to compute per-100-user-turn rates for two separate
  buckets (`correction_rework` and `frustration_signal`, stripping fenced code
  blocks, blockquotes and casual positive idioms, and counting human turns only)
  across weekly buckets, a pre/post split anchored to the earliest
  `CALIBRATION.md` commit (overridable via `--split-date`), and an optional
  non-overlapping `--ablation-window` (nightly runs exit `NOOP paused` while a
  previously committed `CALIBRATION.md` is missing). Enforces a `--min-turns` sample floor
  (default `20`, emitting `INSUFFICIENT_DATA` below floor), never prints raw
  transcript text (`--show-matches` emits `date | ref | bucket:rule` only), and
  prints an explicit correlational caveat.
