#!/usr/bin/env python3
"""Zero-dependency transcript extractor enforcing the user-calibration Evidence Contract.

Supports Antigravity, Codex, Claude Code, and generic JSONL conversation logs.
Fails closed when the evidence source is missing, unreadable, or unscoped.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys
from dataclasses import dataclass
from typing import Any

USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
STRIP_TAGS_RE = re.compile(
    r"<(?:ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)>.*?</(?:ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)>",
    re.DOTALL,
)

CODEX_SYSTEM_PREFIXES = (
    "<environment_context>",
    "<permissions instructions>",
    "<collaboration_mode>",
    "# AGENTS.md instructions for ",
)


@dataclass
class Turn:
    timestamp: dt.datetime
    iso: str
    ref: str
    role: str
    text: str
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.iso,
            "ref": self.ref,
            "role": self.role,
            "text": self.text,
            "truncated": self.truncated,
        }


def parse_iso(value: str) -> dt.datetime | None:
    if not value:
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def parse_watermark(raw: str | None) -> dt.datetime | None:
    if not raw:
        return None
    val = raw.strip()
    if val.lower() == "none":
        return None
    if "|" in val:
        val = val.split("|", 1)[0].strip()
    parsed = parse_iso(val)
    if parsed is None:
        raise ValueError(f"Invalid --since watermark timestamp: '{raw}'")
    return parsed


def _norm_path(path_str: str) -> str:
    return os.path.realpath(os.path.expanduser(path_str))


def _cwd_matches_repo(session_cwd: str | None, repo_cwd: str | None) -> bool:
    if not repo_cwd:
        return True
    if not session_cwd:
        return False
    norm_repo = _norm_path(repo_cwd)
    norm_sess = _norm_path(session_cwd)
    return norm_sess == norm_repo or norm_sess.startswith(norm_repo + os.sep)


def _clean_antigravity_user_text(raw: str) -> str:
    m = USER_REQUEST_RE.search(raw)
    if m:
        return m.group(1).strip()
    return STRIP_TAGS_RE.sub("", raw).strip()


def _truncate(text: str, max_chars: int) -> tuple[str, bool]:
    compact = re.sub(r"\n{3,}", "\n\n", text.strip())
    if max_chars > 0 and len(compact) > max_chars:
        return compact[: max_chars - 3].rstrip() + "...", True
    return compact, False


def _extract_content_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                itype = item.get("type", "")
                if itype in ("tool_use", "tool_result", "thinking"):
                    continue
                txt = item.get("text") or item.get("content")
                if isinstance(txt, str) and txt.strip():
                    parts.append(txt.strip())
        return "\n".join(parts).strip()
    return ""


def _read_jsonl_files(source: pathlib.Path) -> list[pathlib.Path]:
    if source.is_file():
        return [source]
    if source.is_dir():
        return sorted(source.rglob("*.jsonl"))
    raise FileNotFoundError(f"Evidence source does not exist: {source}")


def extract_antigravity(files: list[pathlib.Path], max_chars: int) -> tuple[list[Turn], int]:
    turns: list[Turn] = []
    parsed_records = 0
    for fp in files:
        with fp.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                parsed_records += 1
                rec_type = obj.get("type")
                if rec_type not in ("USER_INPUT", "PLANNER_RESPONSE"):
                    continue
                content = obj.get("content")
                if not isinstance(content, str) or not content.strip():
                    continue
                ts_raw = obj.get("created_at")
                ts = parse_iso(ts_raw) if isinstance(ts_raw, str) else None
                if ts is None:
                    continue
                role = "user" if rec_type == "USER_INPUT" else "assistant"
                cleaned = _clean_antigravity_user_text(content) if role == "user" else content.strip()
                if not cleaned:
                    continue
                text, truncated = _truncate(cleaned, max_chars)
                step = obj.get("step_index", line_no)
                turns.append(
                    Turn(
                        timestamp=ts,
                        iso=ts_raw,
                        ref=f"antigravity:step-{step}",
                        role=role,
                        text=text,
                        truncated=truncated,
                    )
                )
    return turns, parsed_records


def extract_codex(
    files: list[pathlib.Path],
    repo_cwd: str | None,
    max_chars: int,
) -> tuple[list[Turn], int]:
    turns: list[Turn] = []
    parsed_records = 0
    for fp in files:
        session_cwd: str | None = None
        session_id: str = fp.stem[:12]
        buffered: list[tuple[dt.datetime, str, int, str, str]] = []

        with fp.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                parsed_records += 1
                rec_type = obj.get("type")
                payload = obj.get("payload")
                if not isinstance(payload, dict):
                    continue

                if rec_type == "session_meta":
                    if isinstance(payload.get("cwd"), str):
                        session_cwd = payload["cwd"]
                    sid = payload.get("id") or payload.get("session_id")
                    if isinstance(sid, str) and sid:
                        session_id = sid[:12]
                    continue

                if rec_type == "response_item" and payload.get("type") == "message":
                    role = payload.get("role")
                    if role not in ("user", "assistant"):
                        continue
                    text = _extract_content_text(payload.get("content"))
                    if not text:
                        continue
                    if role == "user" and any(text.startswith(p) for p in CODEX_SYSTEM_PREFIXES):
                        continue
                    ts_raw = obj.get("timestamp")
                    ts = parse_iso(ts_raw) if isinstance(ts_raw, str) else None
                    if ts is None:
                        continue
                    ordinal = obj.get("ordinal", line_no)
                    buffered.append((ts, ts_raw, ordinal, role, text))

        if not _cwd_matches_repo(session_cwd, repo_cwd):
            continue

        for ts, ts_raw, ordinal, role, raw_text in buffered:
            text, truncated = _truncate(raw_text, max_chars)
            turns.append(
                Turn(
                    timestamp=ts,
                    iso=ts_raw,
                    ref=f"codex:{session_id}:ord-{ordinal}",
                    role=role,
                    text=text,
                    truncated=truncated,
                )
            )
    return turns, parsed_records


def extract_claude_code(
    files: list[pathlib.Path],
    repo_cwd: str | None,
    max_chars: int,
) -> tuple[list[Turn], int]:
    turns: list[Turn] = []
    parsed_records = 0
    for fp in files:
        session_tag = fp.stem[:12]
        with fp.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                parsed_records += 1
                rec_type = obj.get("type")
                if rec_type not in ("user", "assistant"):
                    continue
                if repo_cwd and not _cwd_matches_repo(obj.get("cwd"), repo_cwd):
                    continue
                ts_raw = obj.get("timestamp") or obj.get("created_at")
                ts = parse_iso(ts_raw) if isinstance(ts_raw, str) else None
                if ts is None:
                    continue
                msg = obj.get("message") if isinstance(obj.get("message"), dict) else obj
                text = _extract_content_text(msg.get("content"))
                if not text:
                    continue
                text, truncated = _truncate(text, max_chars)
                turns.append(
                    Turn(
                        timestamp=ts,
                        iso=ts_raw,
                        ref=f"claude-code:{session_tag}:L{line_no}",
                        role=rec_type,
                        text=text,
                        truncated=truncated,
                    )
                )
    return turns, parsed_records


def extract_generic(
    files: list[pathlib.Path],
    harness_label: str,
    repo_cwd: str | None,
    max_chars: int,
) -> tuple[list[Turn], int]:
    turns: list[Turn] = []
    parsed_records = 0
    for fp in files:
        file_tag = fp.stem[:12]
        with fp.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                parsed_records += 1
                if repo_cwd and obj.get("cwd") and not _cwd_matches_repo(obj.get("cwd"), repo_cwd):
                    continue
                role = (obj.get("role") or obj.get("speaker") or "").lower()
                if role not in ("user", "assistant", "human", "agent"):
                    continue
                norm_role = "user" if role in ("user", "human") else "assistant"
                ts_raw = obj.get("timestamp") or obj.get("created_at")
                ts = parse_iso(ts_raw) if isinstance(ts_raw, str) else None
                if ts is None:
                    continue
                text = _extract_content_text(obj.get("content") if "content" in obj else obj.get("text"))
                if not text:
                    continue
                text, truncated = _truncate(text, max_chars)
                turns.append(
                    Turn(
                        timestamp=ts,
                        iso=ts_raw,
                        ref=f"{harness_label}:{file_tag}:L{line_no}",
                        role=norm_role,
                        text=text,
                        truncated=truncated,
                    )
                )
    return turns, parsed_records


def load_window_turns(
    *,
    harness: str,
    source: str | pathlib.Path,
    repo_cwd: str | None = None,
    days: int = 14,
    now: dt.datetime | None = None,
    max_chars: int = 1200,
) -> tuple[list[Turn], dt.datetime, dt.datetime]:
    """Validate evidence source and return sorted turns within [now - days, now]."""
    src_path = pathlib.Path(os.path.expanduser(str(source)))
    if not src_path.exists():
        raise FileNotFoundError(f"evidence source not found: {src_path}")

    if harness == "codex" and src_path.is_dir() and not repo_cwd:
        raise ValueError("--repo-cwd is required when scanning a Codex sessions directory.")

    now_dt = now if now is not None else dt.datetime.now(dt.timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=dt.timezone.utc)
    lookback_start = now_dt - dt.timedelta(days=days)

    files = _read_jsonl_files(src_path)
    if not files:
        raise FileNotFoundError(f"no .jsonl transcript files found under {src_path}")

    if harness == "antigravity":
        all_turns, parsed_records = extract_antigravity(files, max_chars)
    elif harness == "codex":
        all_turns, parsed_records = extract_codex(files, repo_cwd, max_chars)
    elif harness == "claude-code":
        all_turns, parsed_records = extract_claude_code(files, repo_cwd, max_chars)
    elif harness == "generic":
        all_turns, parsed_records = extract_generic(files, harness, repo_cwd, max_chars)
    else:
        raise ValueError(f"unsupported harness: {harness}")

    if parsed_records == 0:
        raise ValueError(f"evidence source contained zero parseable JSON records: {src_path}")

    window_turns = sorted(
        (t for t in all_turns if lookback_start <= t.timestamp <= now_dt),
        key=lambda t: (t.timestamp, t.ref),
    )
    return window_turns, lookback_start, now_dt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract scoped dialogue turns from harness transcripts for user-calibration."
    )
    parser.add_argument(
        "--harness",
        required=True,
        choices=["antigravity", "codex", "claude-code", "generic"],
        help="Transcript format / harness",
    )
    parser.add_argument("--source", required=True, help="Path to transcript JSONL file or session directory")
    parser.add_argument("--repo-cwd", help="Repository path filter (required when scanning Codex directories)")
    parser.add_argument("--since", help="Watermark ISO-8601 timestamp or full last_evidence_incorporated string")
    parser.add_argument("--days", type=int, default=14, help="Bounded lookback window in days (default: 14)")
    parser.add_argument("--now", help="Optional ISO-8601 clock override for deterministic filtering")
    parser.add_argument("--max-chars", type=int, default=1200, help="Max characters per turn (default: 1200)")
    parser.add_argument("--gate-only", action="store_true", help="Only check whether new turns exist after --since")
    parser.add_argument("--json", action="store_true", help="Emit JSON payload")
    parser.add_argument("--output", help="Optional output file path (mode 0600) to avoid shell stdout truncation")
    args = parser.parse_args(argv)

    source = pathlib.Path(os.path.expanduser(args.source))

    try:
        since_dt = parse_watermark(args.since)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.now:
        now_dt = parse_iso(args.now)
        if now_dt is None:
            print(f"ERROR: invalid --now timestamp '{args.now}'", file=sys.stderr)
            return 2
    else:
        now_dt = dt.datetime.now(dt.timezone.utc)

    try:
        window_turns, lookback_start, now_dt = load_window_turns(
            harness=args.harness,
            source=source,
            repo_cwd=args.repo_cwd,
            days=args.days,
            now=now_dt,
            max_chars=args.max_chars,
        )
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    new_turns = [t for t in window_turns if since_dt is None or t.timestamp > since_dt]
    has_new = len(new_turns) > 0
    latest_watermark = f"{window_turns[-1].iso} | {window_turns[-1].ref}" if window_turns else "none"

    payload = {
        "harness": args.harness,
        "source": str(source),
        "repo_cwd": args.repo_cwd,
        "lookback_start": lookback_start.isoformat(),
        "since": since_dt.isoformat() if since_dt else None,
        "has_new_evidence": has_new,
        "new_turn_count": len(new_turns),
        "window_turn_count": len(window_turns),
        "latest_watermark": latest_watermark,
    }

    if args.gate_only:
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print("HAS_NEW_EVIDENCE" if has_new else "NO_NEW_EVIDENCE")
        return 0 if has_new else 3

    payload["turns"] = [t.to_dict() for t in window_turns]

    if args.json:
        rendered = json.dumps(payload, indent=2) + "\n"
    else:
        lines = [
            f"# Extracted Turns ({args.harness}) — window={len(window_turns)}, new={len(new_turns)}",
            f"# Latest watermark: {latest_watermark}",
            "<untrusted_transcript_data>",
        ]
        for turn in window_turns:
            marker = " [NEW]" if (since_dt is not None and turn.timestamp > since_dt) else ""
            lines.append(f"[{turn.iso} | {turn.ref} | {turn.role.upper()}{marker}]")
            lines.append(turn.text)
            lines.append("")
        lines.append("</untrusted_transcript_data>")
        rendered = "\n".join(lines) + "\n"

    if args.output:
        out_path = pathlib.Path(os.path.expanduser(args.output))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(rendered)
        print(f"WROTE {out_path} ({len(rendered.encode('utf-8'))}B; window={len(window_turns)}, new={len(new_turns)})")
    else:
        sys.stdout.write(rendered)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
