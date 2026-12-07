import datetime as dt
import pathlib
import sys
import unittest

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
  ev: 2026-11-28 antigravity:step-41 "approved past buried fee caveat" | 2026-12-02 antigravity:step-88 "missed second-half risk note"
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


if __name__ == "__main__":
    unittest.main()
