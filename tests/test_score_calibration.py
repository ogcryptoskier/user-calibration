import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import score_calibration as sc  # noqa: E402


def _make_cal(
    *,
    watermark: str,
    playbook_lines: list[str],
    pattern_lines: list[str],
    hyp_lines: list[str],
) -> str:
    pb = "\n".join(playbook_lines) if playbook_lines else "<!-- empty -->"
    pat = "\n".join(pattern_lines) if pattern_lines else "<!-- empty -->"
    hyp = "\n".join(hyp_lines) if hyp_lines else "<!-- empty -->"
    return (
        "---\n"
        "schema: user-calibration/v3\n"
        f"last_evidence_incorporated: {watermark}\n"
        "reflector_harness: antigravity\n"
        "evidence_sources: [antigravity]\n"
        "---\n"
        "# Working Model of the User — Agent-Internal (User May Read)\n"
        "Precedence: Live user instruction > AGENTS.md/SOUL.md > this file > harness auto-memory/summaries.\n\n"
        "## Playbook (apply live) — max 10\n"
        f"{pb}\n\n"
        "## Patterns (behavior -> condition; no trait labels) — max 7\n"
        f"{pat}\n\n"
        "## Hypotheses (unconfirmed; never act on) — max 5\n"
        f"{hyp}\n"
    )


def _git_commit_file(repo: pathlib.Path, content: str, iso_date: str, msg: str) -> None:
    (repo / "CALIBRATION.md").write_text(content, encoding="utf-8")
    env = dict(os.environ)
    env["GIT_AUTHOR_DATE"] = iso_date
    env["GIT_COMMITTER_DATE"] = iso_date
    subprocess.run(["git", "-C", str(repo), "add", "--", "CALIBRATION.md"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", msg, "--", "CALIBRATION.md"],
        check=True,
        capture_output=True,
        env=env,
    )


def _init_git_repo(repo: pathlib.Path) -> None:
    subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test Author"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True, capture_output=True)


class TestScoreCalibration(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sc.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_healthy_stabilization_and_pattern_retirement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = pathlib.Path(td)
            _init_git_repo(repo)

            # Commit 0: cold start
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-01T10:00:00Z | antigravity:step-10",
                    playbook_lines=["- [P1] Put recommendation and top caveat in first 2 lines. targets: delivery-fix. live_since: 2026-11-01"],
                    pattern_lines=[],
                    hyp_lines=[
                        '- [H1] Skips caveats placed below line 10.\n  ev: 1 episode (2026-11-01 antigravity:step-8 "missed note") · drop_by: 2026-11-15'
                    ],
                ),
                "2026-11-01T22:00:00+00:00",
                "cold start",
            )
            # Commit 1: B1 promoted and P2 added
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-08T10:00:00Z | antigravity:step-40",
                    playbook_lines=[
                        "- [P1] Put recommendation and top caveat in first 2 lines. targets: B1. live_since: 2026-11-01",
                        "- [P2] State self-resolved assumptions in one line at top. targets: delivery-fix. live_since: 2026-11-08",
                    ],
                    pattern_lines=[
                        "- [B1] Approves multi-part briefs without addressing mid-body caveats.\n"
                        '  ev: 2026-11-01 antigravity:step-8 "missed note" | 2026-11-05 antigravity:step-25 "skipped fee"\n'
                        "  agent_share: Caveat was buried in paragraph 3.\n"
                        "  playbook: P1\n"
                        "  falsifier: >=3 proposals in 14d with caveat engaged.\n"
                        "  status: active · review_by: 2026-12-01"
                    ],
                    hyp_lines=[],
                ),
                "2026-11-08T22:00:00+00:00",
                "promote B1 add P2",
            )
            # Commit 2: B1 fading
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-16T10:00:00Z | antigravity:step-70",
                    playbook_lines=[
                        "- [P1] Put recommendation and top caveat in first 2 lines. targets: B1. live_since: 2026-11-01",
                        "- [P2] State self-resolved assumptions in one line at top. targets: delivery-fix. live_since: 2026-11-08",
                    ],
                    pattern_lines=[
                        "- [B1] Approves multi-part briefs without addressing mid-body caveats.\n"
                        '  ev: 2026-11-01 antigravity:step-8 "missed note" | 2026-11-05 antigravity:step-25 "skipped fee"\n'
                        "  agent_share: P1 active since 2026-11-01; 2 caveats engaged since.\n"
                        "  playbook: P1\n"
                        "  falsifier: >=3 proposals in 14d with caveat engaged.\n"
                        "  status: fading · review_by: 2026-12-01"
                    ],
                    hyp_lines=[],
                ),
                "2026-11-16T22:00:00+00:00",
                "B1 fading",
            )
            # Commit 3: B1 retired and P1 retired, leaving P2
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-24T10:00:00Z | antigravity:step-95",
                    playbook_lines=[
                        "- [P2] State self-resolved assumptions in one line at top. targets: delivery-fix. live_since: 2026-11-08",
                    ],
                    pattern_lines=[],
                    hyp_lines=[],
                ),
                "2026-11-24T22:00:00+00:00",
                "retire B1 and P1",
            )

            code, out, err = self._run_cli(["--repo", str(repo), "--now", "2026-11-28", "--json", "--strict"])
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            sa = data["stream_a"]
            self.assertEqual(sa["commits"], 4)
            self.assertEqual(sa["kill_criterion"]["status"], "OK")
            self.assertEqual(sa["patterns"]["resolved_count"], 1)
            self.assertEqual(sa["playbook"]["total_added"], 2)
            self.assertEqual(sa["playbook"]["total_retired"], 1)
            self.assertEqual(sa["paraphrase_churn"]["count"], 0)
            # Split date stays anchored to earliest commit even though P1 was later retired.
            self.assertEqual(sa["recommended_split_date"], "2026-11-01")
            self.assertEqual(sa["earliest_live_since"], "2026-11-01")

    def test_kill_criterion_and_paraphrase_churn_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = pathlib.Path(td)
            _init_git_repo(repo)
            static_pb = ["- [P1] Put top caveat in line 1. targets: B1. live_since: 2026-11-01"]

            # Commit 0
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-01T10:00:00Z | antigravity:step-1",
                    playbook_lines=static_pb,
                    pattern_lines=[],
                    hyp_lines=[],
                ),
                "2026-11-01T22:00:00+00:00",
                "init",
            )
            # Commit 1: add B1
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-06T10:00:00Z | antigravity:step-20",
                    playbook_lines=static_pb,
                    pattern_lines=[
                        "- [B1] Skips caveats in long proposals.\n"
                        '  ev: 2026-11-02 antigravity:step-5 "skipped caveat"\n'
                        "  agent_share: Long intro.\n"
                        "  playbook: P1\n"
                        "  falsifier: >=3 engaged in 14d.\n"
                        "  status: active · review_by: 2026-12-10"
                    ],
                    hyp_lines=[],
                ),
                "2026-11-06T22:00:00+00:00",
                "add B1",
            )
            # Commit 2: pure paraphrase churn on B1 (ev/status/playbook/review_by unchanged)
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-12T10:00:00Z | antigravity:step-40",
                    playbook_lines=static_pb,
                    pattern_lines=[
                        "- [B1] Frequently overlooks caveats inside lengthy proposals.\n"
                        '  ev: 2026-11-02 antigravity:step-5 "skipped caveat"\n'
                        "  agent_share: Long intro.\n"
                        "  playbook: P1\n"
                        "  falsifier: >=3 engaged in 14d.\n"
                        "  status: active · review_by: 2026-12-10"
                    ],
                    hyp_lines=[],
                ),
                "2026-11-12T22:00:00+00:00",
                "reword B1",
            )
            # Commit 3: add B2 while Playbook still static
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-20T10:00:00Z | antigravity:step-60",
                    playbook_lines=static_pb,
                    pattern_lines=[
                        "- [B1] Frequently overlooks caveats inside lengthy proposals.\n"
                        '  ev: 2026-11-02 antigravity:step-5 "skipped caveat"\n'
                        "  agent_share: Long intro.\n"
                        "  playbook: P1\n"
                        "  falsifier: >=3 engaged in 14d.\n"
                        "  status: active · review_by: 2026-12-10",
                        "- [B2] Expands scope mid-thread.\n"
                        '  ev: 2026-11-18 antigravity:step-55 "added side task"\n'
                        "  agent_share: Offered extra options.\n"
                        "  playbook: P1\n"
                        "  falsifier: >=3 closed threads in 14d.\n"
                        "  status: active · review_by: 2026-12-15",
                    ],
                    hyp_lines=[],
                ),
                "2026-11-20T22:00:00+00:00",
                "add B2",
            )

            # Default exit code is 0 even with warning
            code, out, err = self._run_cli(["--repo", str(repo), "--now", "2026-11-22", "--json"])
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            sa = data["stream_a"]
            self.assertEqual(sa["kill_criterion"]["status"], "KILL_CRITERION_WARNING")
            self.assertEqual(sa["playbook"]["post_init_edits"], 0)
            self.assertGreaterEqual(sa["patterns"]["post_init_edits"], 3)
            self.assertEqual(sa["paraphrase_churn"]["count"], 1)
            self.assertEqual(sa["paraphrase_churn"]["events"][0]["id"], "B1")

            # Strict mode returns exit 1
            s_code, _, _ = self._run_cli(["--repo", str(repo), "--now", "2026-11-22", "--strict"])
            self.assertEqual(s_code, 1)

    def test_stream_b_pre_post_ablation_and_privacy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = pathlib.Path(td) / "agent-repo"
            repo.mkdir()
            _init_git_repo(repo)
            _git_commit_file(
                repo,
                _make_cal(
                    watermark="2026-11-20T10:00:00Z | antigravity:step-50",
                    playbook_lines=["- [P1] Lead with caveat. targets: delivery-fix. live_since: 2026-11-20"],
                    pattern_lines=[],
                    hyp_lines=[],
                ),
                "2026-11-20T10:00:00+00:00",
                "init",
            )

            canary = "SECRET_CANARY_TOKEN_987654"
            records = []
            step = 1

            def add_pair(iso_ts: str, user_msg: str) -> None:
                nonlocal step
                records.append({"type": "USER_INPUT", "step_index": step, "created_at": iso_ts, "content": user_msg})
                step += 1
                records.append({"type": "PLANNER_RESPONSE", "step_index": step, "created_at": iso_ts, "content": "Ack."})
                step += 1

            # 22 pre-calibration turns (Nov 05 - Nov 18): 6 correction hits, 2 frustration hits
            for i in range(22):
                day = 5 + (i % 13)
                iso = f"2026-11-{day:02d}T10:{i:02d}:00Z"
                if i < 4:
                    add_pair(iso, f"You missed the main requirement {canary}")
                elif i < 6:
                    add_pair(iso, f"Not what I asked, what the fuck happened {canary}")
                elif i == 6:
                    # Code block & quote false-positive check (must NOT trigger)
                    add_pair(iso, "Review this log:\n```\nyou missed a semicolon\nwtf error\n```\n> I already said that")
                elif i == 7:
                    # Casual/positive profanity & 'try again' must NOT trigger
                    add_pair(iso, "Fuck yeah that worked! Let's try again with port 8080 and let him schedule his own shit.")
                else:
                    add_pair(iso, f"Normal pre turn {i}")

            # 1 automated reflection turn (must be skipped)
            records.append(
                {
                    "type": "USER_INPUT",
                    "step_index": step,
                    "created_at": "2026-11-21T22:30:00Z",
                    "content": "Run skill: /path/user-calibration/SKILL.md — check if you missed anything.",
                }
            )
            step += 1

            # 24 calibrated post turns (Nov 21 - Nov 30): 1 correction hit, 0 frustration hits
            for i in range(24):
                day = 21 + (i % 10)
                iso = f"2026-11-{day:02d}T11:{i:02d}:00Z"
                if i == 0:
                    add_pair(iso, f"I already told you to keep it short {canary}")
                else:
                    add_pair(iso, f"Clean calibrated turn {i}")

            # 20 ablation turns (Dec 01 - Dec 07): 4 correction hits, 1 frustration hit
            for i in range(20):
                day = 1 + (i % 7)
                iso = f"2026-12-{day:02d}T12:{i:02d}:00Z"
                if i < 3:
                    add_pair(iso, f"Wrong file again {canary}")
                elif i == 3:
                    add_pair(iso, f"Start over, wtf is this {canary}")
                else:
                    add_pair(iso, f"Normal ablation turn {i}")

            transcript = pathlib.Path(td) / "transcript.jsonl"
            transcript.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

            argv = [
                "--repo",
                str(repo),
                "--harness",
                "antigravity",
                "--source",
                str(transcript),
                "--ablation-window",
                "2026-12-01..2026-12-07",
                "--days",
                "60",
                "--now",
                "2026-12-08",
                "--show-matches",
            ]
            # Plain text check + privacy check
            code_txt, out_txt, err_txt = self._run_cli(argv)
            self.assertEqual(code_txt, 0, err_txt)
            self.assertNotIn(canary, out_txt)
            self.assertIn("Caveat: transcript friction rates are correlational proxies", out_txt)
            self.assertIn("correction_rework:you_missed", out_txt)

            # JSON check + privacy check
            code_js, out_js, err_js = self._run_cli([*argv, "--json"])
            self.assertEqual(code_js, 0, err_js)
            self.assertNotIn(canary, out_js)
            data = json.loads(out_js)
            sb = data["stream_b"]
            self.assertEqual(sb["skipped_automated_turns"], 1)
            self.assertEqual(sb["pre_calibration"]["user_turns"], 22)
            self.assertEqual(sb["pre_calibration"]["correction_rework_hits"], 6)
            self.assertEqual(sb["pre_calibration"]["frustration_signal_hits"], 2)
            self.assertEqual(sb["calibrated_post"]["user_turns"], 24)
            self.assertEqual(sb["calibrated_post"]["correction_rework_hits"], 1)
            self.assertEqual(sb["calibrated_post"]["frustration_signal_hits"], 0)
            self.assertEqual(sb["ablation"]["user_turns"], 20)
            self.assertEqual(sb["ablation"]["correction_rework_hits"], 4)
            self.assertEqual(sb["ablation"]["frustration_signal_hits"], 1)
            # Deltas should be negative (calibrated < pre and calibrated < ablation)
            self.assertEqual(sb["post_vs_pre"]["status"], "OK")
            self.assertLess(sb["post_vs_pre"]["correction_rework_delta_per_100"], 0)
            self.assertEqual(sb["calibrated_vs_ablation"]["status"], "OK")
            self.assertLess(sb["calibrated_vs_ablation"]["correction_rework_delta_per_100"], 0)

    def test_insufficient_data_guard_and_non_git_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = pathlib.Path(td) / "no-git-repo"
            repo.mkdir()
            (repo / "CALIBRATION.md").write_text(
                _make_cal(
                    watermark="2026-12-01T10:00:00Z | generic:f1:L1",
                    playbook_lines=["- [P1] Lead with caveat. targets: delivery-fix. live_since: 2026-12-01"],
                    pattern_lines=[],
                    hyp_lines=[],
                ),
                encoding="utf-8",
            )
            transcript = pathlib.Path(td) / "small.jsonl"
            recs = [
                {"timestamp": "2026-11-28T10:00:00Z", "role": "user", "content": "You missed one line."},
                {"timestamp": "2026-12-03T10:00:00Z", "role": "user", "content": "Looks good."},
            ]
            transcript.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")

            code, out, err = self._run_cli(
                [
                    "--repo",
                    str(repo),
                    "--harness",
                    "generic",
                    "--source",
                    str(transcript),
                    "--now",
                    "2026-12-08",
                    "--json",
                ]
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            self.assertFalse(data["stream_a"]["git_available"])
            self.assertEqual(data["stream_a"]["kill_criterion"]["status"], "TOO_EARLY")
            self.assertEqual(data["stream_b"]["post_vs_pre"]["status"], "INSUFFICIENT_DATA")
            self.assertIsNone(data["stream_b"]["post_vs_pre"]["correction_rework_delta_per_100"])

    def test_default_rules_on_ordinary_phrases(self) -> None:
        rules = {**sc.DEFAULT_CORRECTION_RULES, **sc.DEFAULT_FRUSTRATION_RULES}

        def hit(text: str) -> bool:
            cleaned = sc._clean_text_for_matching(text)
            return any(re.search(p, cleaned, re.IGNORECASE) for p in rules.values())

        for text in (
            "No, that\u2019s wrong. Fix it.",
            "You ignored my instruction",
            "I told you to use tabs",
            "Nope, revert that",
            "You didn't read the file",
        ):
            self.assertTrue(hit(text), text)
        for text in (
            "Sorry, I didn't read that yet",
            "The login page is down, this is broken in Safari",
            "Why did you add a retry here? Just curious",
        ):
            self.assertFalse(hit(text), text)

    def test_list_rules_and_custom_rules_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rf = pathlib.Path(td) / "rules.json"
            rf.write_text(
                json.dumps(
                    {
                        "mode": "extend",
                        "correction_rework": {"custom_phrase": r"\bcustom\s+correction\b"},
                    }
                ),
                encoding="utf-8",
            )
            code, out, err = self._run_cli(["--list-rules", "--rules-file", str(rf), "--json"])
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            self.assertIn("custom_phrase", data["correction_rework"])
            self.assertIn("you_missed", data["correction_rework"])


if __name__ == "__main__":
    unittest.main()
