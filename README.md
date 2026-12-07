# User Calibration

A lightweight, harness-agnostic, epistemically falsifiable **"sleep-time" user
calibration protocol** for persistent AI agents.

Instead of letting a `USER.md` or built-in auto-memory decay into static bio
facts, flattering boilerplate, or self-confirming psychological horoscopes, this
skill maintains a compact, Git-tracked `CALIBRATION.md` inside each
participating agent's repository—built around concrete **Playbook** adjustments
that draw out the user's best thinking, judgment, and follow-through.

---

## Why This Exists

Out-of-the-box human-AI collaboration routinely underperforms both human-only
and AI-only baselines because of two compounding dynamics:

1. **System 1 overreliance:** When an agent is right ~90% of the time, expert
   users rationally skim past caveats buried in dense replies.
2. **Myopic preference optimization:** Single-turn RLHF optimizes for immediate
   conversational agreement rather than 30-day decision quality, while naive
   "challenge everything" prompts overcorrect into reflexive contrarianism.

This protocol sits in the white space between heavy Theory-of-Mind servers and
naive static `USER.md` files: zero external dependencies, one flat Markdown file
per agent repo, and strict anti-confirmation-bias mechanics.

---

## Architecture (Two-Artifact Split)

Live interactive sessions do not load background reflection skills. Splitting
live rules from offline reflection makes both halves enforceable:

```text
Live Session (every turn)                   Nightly Reflection (silent background)
─────────────────────────                   ──────────────────────────────────────
AGENTS.md (6-line live snippet)             Trigger Prompt (<=6 lines, harness-scoped)
  ├── Precedence > harness auto-memory        └── invokes skills/user-calibration/SKILL.md
  ├── Act via Playbook only                         ├── 1. Preflight & deterministic gate
  ├── Live challenge threshold                      ├── 2. Blind episode extraction (14d)
  └── 1-line self-resolved assumptions              ├── 3. Minimal-diff update (<=3 entries)
            │                                       ├── 4. Lint & genericity checks
            └── reads ──▶ CALIBRATION.md ◀── writes ┘   (path-limited local git commit)
```

### What Lives in `CALIBRATION.md` (3 Sections, Hard Caps)

- **`## Playbook` (max 10, applied live):** Concrete, room-specific changes to
  *how the agent communicates, formats caveats, and structures trade-offs*.
- **`## Patterns` (max 7, priors only):** Observable recurring behaviors
  (no trait or clinical labels), linked to `>=1` Playbook ID, backed by `<=3`
  citation pointers, an agent-contribution note, a **countable falsifier**, and
  a `review_by` retirement date.
- **`## Hypotheses` (max 5, never acted on):** Unconfirmed candidates requiring
  `>=3` independent episodes across `>=2` days/tasks and **`>=1` prospective
  episode** after creation before promotion.

---

## Repository Layout

```text
user-calibration/
├── skills/user-calibration/SKILL.md   # Canonical, harness-agnostic reflection skill
├── templates/
│   ├── AGENTS-live-snippet.md         # Static live rules installed once in AGENTS.md
│   ├── CALIBRATION.md                 # Clean v3 starter template
│   └── trigger-prompts.md             # <=6-line recurring triggers by harness
├── scripts/
│   ├── extract_transcript.py          # Stdlib Evidence Contract extractor (Antigravity, Codex, Claude Code, generic)
│   └── lint_calibration.py            # Stdlib validator (schema, caps, Playbook links, ban-lists, secret scan)
├── docs/design-spec.md                # Full v3 design specification & epistemic rationale
└── tests/                             # Zero-dependency unittest suites
```

---

## Quickstart (30-Day Single-Agent Pilot)

1. **Install the live snippet once** into one participating agent repo's
   `AGENTS.md` using [templates/AGENTS-live-snippet.md](templates/AGENTS-live-snippet.md).
2. **Initialize `CALIBRATION.md`** at the root of that agent's repo from
   [templates/CALIBRATION.md](templates/CALIBRATION.md), setting
   `reflector_harness` and `evidence_sources` to your active harness.
3. **Make the skill reachable** by your harness (e.g., symlink
   `skills/user-calibration` into `~/.agents/skills/user-calibration` or
   `~/.codex/skills/user-calibration`, or reference its absolute path).
4. **Schedule a silent nightly run** using the matching `<=6`-line trigger in
   [templates/trigger-prompts.md](templates/trigger-prompts.md).
5. **Verify the Evidence Contract before enabling** by dry-running the
   extractor:

```bash
python3 scripts/extract_transcript.py \
  --harness antigravity \
  --source /path/to/brain/<conversation-id>/.system_generated/logs/transcript.jsonl \
  --days 14 \
  --gate-only
```

And validate any `CALIBRATION.md` deterministically:

```bash
python3 scripts/lint_calibration.py /path/to/agent-repo/CALIBRATION.md
```

---

## Running Tests

Zero external dependencies (Python 3.9+ standard library only):

```bash
python3 -m unittest discover -s tests -v
```

---

## Evaluation Bar

Judge the pilot after ~30 days strictly by observable improvements in real
work—bad assumptions caught earlier, fewer missed caveats and rework loops, and
cleaner user-owned decisions with trade-offs exposed up front.

> **Hard failure condition:** If `CALIBRATION.md` sounds more perceptive (or
> `Patterns` keep churning while `Playbook` stays static) while the actual work
> stays the same, the skill has failed.

---

## License

[MIT](LICENSE)
