import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import extract_transcript as et  # noqa: E402


class TestExtractTranscript(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = et.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_antigravity_extract_strips_noise_and_enforces_window(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp = pathlib.Path(td) / "transcript.jsonl"
            records = [
                {
                    "type": "USER_INPUT",
                    "step_index": 1,
                    "created_at": "2026-11-01T10:00:00Z",
                    "content": "<USER_REQUEST>Too old turn</USER_REQUEST>",
                },
                {
                    "type": "USER_INPUT",
                    "step_index": 10,
                    "created_at": "2026-12-05T10:00:00Z",
                    "content": "<USER_REQUEST>Check the simulator logic.</USER_REQUEST>\n<ADDITIONAL_METADATA>ignored</ADDITIONAL_METADATA>",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "step_index": 11,
                    "created_at": "2026-12-05T10:00:05Z",
                    "thinking": "internal thought only",
                    "tool_calls": [{"name": "run_command"}],
                },
                {
                    "type": "GENERIC",
                    "step_index": 12,
                    "created_at": "2026-12-05T10:00:06Z",
                    "content": "raw tool output noise",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "step_index": 13,
                    "created_at": "2026-12-05T10:00:10Z",
                    "content": "Found overlapping positions in simulator.py.",
                },
            ]
            fp.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

            code, out, err = self._run_cli(
                [
                    "--harness",
                    "antigravity",
                    "--source",
                    str(fp),
                    "--days",
                    "14",
                    "--now",
                    "2026-12-07T12:00:00Z",
                    "--json",
                ]
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            self.assertEqual(data["window_turn_count"], 2)
            self.assertEqual(data["turns"][0]["ref"], "antigravity:step-10")
            self.assertEqual(data["turns"][0]["text"], "Check the simulator logic.")
            self.assertEqual(data["turns"][1]["role"], "assistant")
            self.assertEqual(
                data["latest_watermark"],
                "2026-12-05T10:00:10Z | antigravity:step-13",
            )

            # Gate check with matching watermark -> NO_NEW_EVIDENCE (exit 3)
            g_code, g_out, _ = self._run_cli(
                [
                    "--harness",
                    "antigravity",
                    "--source",
                    str(fp),
                    "--since",
                    data["latest_watermark"],
                    "--now",
                    "2026-12-07T12:00:00Z",
                    "--gate-only",
                ]
            )
            self.assertEqual(g_code, 3)
            self.assertEqual(g_out.strip(), "NO_NEW_EVIDENCE")

    def test_codex_directory_enforces_repo_cwd_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            repo_a = root / "repo-a"
            repo_b = root / "repo-b"
            repo_a.mkdir()
            repo_b.mkdir()
            sess_dir = root / "sessions"
            sess_dir.mkdir()

            def write_session(path: pathlib.Path, sid: str, cwd: pathlib.Path, user_text: str) -> None:
                recs = [
                    {"type": "session_meta", "timestamp": "2026-12-06T01:00:00Z", "payload": {"id": sid, "cwd": str(cwd)}},
                    {
                        "type": "response_item",
                        "timestamp": "2026-12-06T01:00:01Z",
                        "ordinal": 1,
                        "payload": {
                            "type": "message",
                            "role": "user",
                            "content": [{"type": "input_text", "text": "<environment_context>skip</environment_context>"}],
                        },
                    },
                    {
                        "type": "response_item",
                        "timestamp": "2026-12-06T01:00:02Z",
                        "ordinal": 2,
                        "payload": {
                            "type": "message",
                            "role": "user",
                            "content": [{"type": "input_text", "text": user_text}],
                        },
                    },
                ]
                path.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")

            write_session(sess_dir / "s1.jsonl", "sess-aaaa-1111", repo_a, "Repo A prompt")
            write_session(sess_dir / "s2.jsonl", "sess-bbbb-2222", repo_b, "Repo B prompt")

            # Missing --repo-cwd on Codex directory must fail closed (exit 2)
            fail_code, _, fail_err = self._run_cli(["--harness", "codex", "--source", str(sess_dir)])
            self.assertEqual(fail_code, 2)
            self.assertIn("--repo-cwd", fail_err)

            # Scoped to repo_a must exclude repo_b and skip environment_context
            ok_code, ok_out, ok_err = self._run_cli(
                [
                    "--harness",
                    "codex",
                    "--source",
                    str(sess_dir),
                    "--repo-cwd",
                    str(repo_a),
                    "--now",
                    "2026-12-07T12:00:00Z",
                    "--json",
                ]
            )
            self.assertEqual(ok_code, 0, ok_err)
            data = json.loads(ok_out)
            self.assertEqual(data["window_turn_count"], 1)
            self.assertEqual(data["turns"][0]["text"], "Repo A prompt")

    def test_missing_source_fails_closed(self) -> None:
        code, _, err = self._run_cli(["--harness", "antigravity", "--source", "/nonexistent/path/transcript.jsonl"])
        self.assertEqual(code, 2)
        self.assertIn("ERROR:", err)

    def test_output_file_mode_and_contents(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp = pathlib.Path(td) / "transcript.jsonl"
            out_fp = pathlib.Path(td) / "extracted.txt"
            fp.write_text(
                json.dumps(
                    {
                        "type": "USER_INPUT",
                        "step_index": 5,
                        "created_at": "2026-12-06T10:00:00Z",
                        "content": "<USER_REQUEST>Hello pilot</USER_REQUEST>",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            code, out, err = self._run_cli(
                [
                    "--harness",
                    "antigravity",
                    "--source",
                    str(fp),
                    "--now",
                    "2026-12-07T12:00:00Z",
                    "--output",
                    str(out_fp),
                ]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("WROTE", out)
            self.assertIn("Hello pilot", out_fp.read_text(encoding="utf-8"))
            self.assertEqual(out_fp.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
