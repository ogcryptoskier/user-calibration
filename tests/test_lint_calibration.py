import datetime as dt
import io
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lint_calibration as lc  # noqa: E402


VALID_SAMPLE = """---
schema: user-calibration/v3
last_evidence_incorporated: 2026-12-07T22:15:00+09:00 | antigravity:step-142
reflector_harness: antigravity
evidence_sources: [antigravity]
---
# Working Model of the User — Agent-Internal (User May Read)
Precedence: Live user instruction > AGENTS.md/SOUL.md > this file > harness auto-memory/summaries. Live evidence overrides.
Act via Playbook. Patterns = priors, not verdicts. Never act on Hypotheses.

## Playbook (apply live) — max 10
- [P1] Put recommendation and top caveat in first 2 lines before detail. targets: B1. live_since: 2026-12-07

## Patterns (behavior -> condition; no trait labels) — max 7
- [B1] Approves multi-part proposals after opening block when replies exceed ~300 words.
  mechanism: Fast scanning in this room; may also reflect outside time constraints.
  ev: 2026-11-28 antigravity:step-41 "approved past buried fee caveat" | 2026-12-02 antigravity:step-88 "missed second-half risk note" | 2026-12-06 antigravity:step-130 "asked question answered in paragraph 4"
  agent_share: Caveats were mid-message in 2/2 prior cases; P1 deployed to test fix.
  playbook: P1
  falsifier: >=3 multi-part proposals in 14d with caveat engaged unprompted.
  status: active · review_by: 2026-12-28

## Hypotheses (unconfirmed; never act on) — max 5
- [H1] Expands secondary script scope while core constraint remains unresolved.
  ev: 1 episode (2026-12-06 antigravity:step-138 "added helper flags before settling constraint") · promote: >=3 episodes across >=2 days/tasks (>=1 after 2026-12-07) · drop_by: 2026-12-21
"""


class TestLintCalibration(unittest.TestCase):
    def test_starter_template_passes(self) -> None:
        template = (REPO_ROOT / "templates" / "CALIBRATION.md").read_text(encoding="utf-8")
        res = lc.lint_calibration_text(template)
        self.assertTrue(res["ok"], f"Template failed lint: {res['errors']}")
        self.assertEqual(res["counts"], {"Playbook": 0, "Patterns": 0, "Hypotheses": 0})

    def test_valid_populated_sample_passes(self) -> None:
        res = lc.lint_calibration_text(VALID_SAMPLE, today=dt.date(2026, 12, 8))
        self.assertTrue(res["ok"], f"Valid sample failed: {res['errors']}")
        self.assertEqual(res["counts"], {"Playbook": 1, "Patterns": 1, "Hypotheses": 1})
        self.assertEqual(res["expired"], [])

    def test_rejects_banned_trait_label(self) -> None:
        bad = VALID_SAMPLE.replace("Fast scanning", "Classic avoidant scanning")
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("avoidant" in e.lower() for e in res["errors"]))

    def test_rejects_banned_filler_phrase(self) -> None:
        bad = VALID_SAMPLE.replace(
            "Put recommendation and top caveat in first 2 lines before detail.",
            "User seems to value short summaries.",
        )
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("seems to value" in e.lower() for e in res["errors"]))

    def test_rejects_unlinked_pattern(self) -> None:
        bad = VALID_SAMPLE.replace("playbook: P1", "playbook: P99")
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("P99" in e for e in res["errors"]))

    def test_rejects_banned_sections(self) -> None:
        bad = VALID_SAMPLE + "\n## Pulse\n- [U1] Busy week\n"
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("Banned section" in e for e in res["errors"]))

    def test_rejects_extra_frontmatter_keys(self) -> None:
        bad = VALID_SAMPLE.replace("evidence_sources: [antigravity]", "evidence_sources: [antigravity]\nlast_run_at: 2026-12-07")
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("last_run_at" in e for e in res["errors"]))

    def test_rejects_secret_tokens(self) -> None:
        bad = VALID_SAMPLE + "\n<!-- leaked ghp_1234567890abcdefghij1234567890 -->\n"
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("secret" in e.lower() for e in res["errors"]))

    def test_enforces_section_caps(self) -> None:
        extra_pb = "\n".join(
            f"- [P{i}] Room-specific rule {i}. targets: delivery-fix. live_since: 2026-12-07"
            for i in range(2, 13)
        )
        bad = VALID_SAMPLE.replace(
            "- [P1] Put recommendation and top caveat in first 2 lines before detail. targets: B1. live_since: 2026-12-07",
            "- [P1] Put recommendation and top caveat in first 2 lines before detail. targets: B1. live_since: 2026-12-07\n"
            + extra_pb,
        )
        res = lc.lint_calibration_text(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("cap is 10" in e for e in res["errors"]))

    def test_flags_expired_entries(self) -> None:
        res = lc.lint_calibration_text(VALID_SAMPLE, today=dt.date(2026, 12, 29))
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["expired"]), 2)

    def assertRejects(self, text: str, fragment: str) -> None:
        res = lc.lint_calibration_text(text)
        self.assertTrue(any(fragment in e for e in res["errors"]), res["errors"])

    def test_rejects_rules_the_entry_parser_would_skip(self) -> None:
        head = "## Playbook (apply live) — max 10\n"
        for hidden in ("* [P20] Extra rule.\n", "Always do this instead.\n", "  - [P20] Extra rule.\n"):
            self.assertRejects(VALID_SAMPLE.replace(head, head + hidden), "is not a '- [ID]' entry")
        self.assertRejects(VALID_SAMPLE.replace("  mechanism:", "  * [B9] Hidden.\n  mechanism:"), "Nested list item")
        self.assertRejects(VALID_SAMPLE.replace("Act via Playbook.", "- Extra rule.\nAct via Playbook."), "before the first section")

    def test_pattern_needs_three_distinct_episodes(self) -> None:
        third = ' | 2026-12-06 antigravity:step-130 "asked question answered in paragraph 4"'
        self.assertRejects(VALID_SAMPLE.replace(third, ""), "exactly 3")
        dup = ' | 2026-12-02 antigravity:step-88 "missed second-half risk note"'
        self.assertRejects(VALID_SAMPLE.replace(third, dup), "repeats the same episode")

    def test_evidence_note_word_limit(self) -> None:
        for note in ("missed second-half risk note", "added helper flags before settling constraint"):
            self.assertRejects(VALID_SAMPLE.replace(note, "word " * 16), "max 15")

    def test_playbook_evidence_and_review_date(self) -> None:
        res = lc.lint_calibration_text(VALID_SAMPLE)
        self.assertTrue(res["ok"])
        self.assertEqual(len([w for w in res["warnings"] if "[P1]" in w]), 2)
        full = VALID_SAMPLE.replace(
            "live_since: 2026-12-07\n",
            'live_since: 2026-12-07\n  ev: 2026-12-06 antigravity:step-130 "missed caveat" · review_by: 2026-12-20\n',
        )
        res = lc.lint_calibration_text(full, today=dt.date(2026, 12, 21))
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["warnings"], ["[P1] Playbook review_by 2026-12-20 is past 2026-12-21."])

    def test_detects_more_key_formats(self) -> None:
        for key in ("AIza" + "A" * 35, "sk_live_" + "a" * 24, "xai-" + "b" * 30):
            self.assertRejects(VALID_SAMPLE + f"\n<!-- {key} -->\n", "secret")

    def test_unclaimed_harness_only_before_first_run(self) -> None:
        bad = VALID_SAMPLE.replace("antigravity\nevidence_sources: [antigravity]", "unclaimed\nevidence_sources: [unclaimed]")
        self.assertRejects(bad, "still 'unclaimed'")

    def test_expired_only_prints_ids_not_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp = pathlib.Path(td) / "CALIBRATION.md"
            fp.write_text(VALID_SAMPLE, encoding="utf-8")
            for today, want, code in (("2026-12-29", "EXPIRED B1,H1", 0), ("2026-12-08", "NONE_EXPIRED", 3)):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(lc.main([str(fp), "--today", today, "--expired-only"]), code)
                self.assertEqual(out.getvalue().strip(), want)


if __name__ == "__main__":
    unittest.main()
