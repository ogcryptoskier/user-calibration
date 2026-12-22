#!/usr/bin/env python3
"""Zero-dependency validator for user-calibration/v3 CALIBRATION.md files."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
from typing import Any

EXPECTED_SCHEMA = "user-calibration/v3"
REQUIRED_FM_KEYS = {
    "schema",
    "last_evidence_incorporated",
    "reflector_harness",
    "evidence_sources",
}
SECTION_CAPS = {
    "Playbook": 10,
    "Patterns": 7,
    "Hypotheses": 5,
}
VALID_STATUSES = {"emerging", "active", "fading", "retired"}
BANNED_SECTION_PREFIXES = ("Pulse", "Current Pulse", "Trajectory", "Compact Trajectory")

BANNED_TRAIT_RE = re.compile(
    r"\b("
    r"avoidant|lazy|laziness|scattered|procrastinator|narcissistic|"
    r"neurotic|defensive|adhd|bipolar|depressed|anxious|impatient"
    r")\b",
    re.IGNORECASE,
)

BANNED_FILLER_PHRASES = (
    "seems to value",
    "is passionate about",
    "may benefit from",
    "tends to appreciate",
    "values directness",
    "appreciates pushback",
)

SECRET_PATTERNS = (
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("API secret token", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Google OAuth token", re.compile(r"\bya29\.[0-9A-Za-z_-]{20,}")),
    ("Stripe key", re.compile(r"\b[rs]k_(?:live|test)_[0-9A-Za-z]{16,}\b")),
    ("xAI key", re.compile(r"\bxai-[0-9A-Za-z]{20,}\b")),
    ("JSON web token", re.compile(r"\beyJ[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{10,}\.[0-9A-Za-z_-]{10,}")),
    ("PEM private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

UNCLAIMED_HARNESS = "unclaimed"  # Starter-template value; the first run replaces it.
MAX_PREAMBLE_LINES = 3
MAX_EV_WORDS = 15
MIN_PATTERN_EV = 3
NESTED_BULLET_RE = re.compile(r"^\s+(?:[-*+]|\d+[.)])\s")
EV_REF_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b[a-z][a-z0-9_-]*:[^\s,;)]+")

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HARNESS_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def _valid_date(value: str) -> dt.date | None:
    if not DATE_RE.match(value):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _valid_iso_timestamp(value: str) -> bool:
    norm = value.strip()
    if norm.endswith("Z"):
        norm = norm[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(norm)
    except ValueError:
        return False
    return "T" in value or " " in value or isinstance(parsed, dt.datetime)


def _parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str, list[str]]:
    errors: list[str] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, ["Missing opening YAML frontmatter delimiter ('---') on line 1."]
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, text, ["Missing closing YAML frontmatter delimiter ('---')."]

    fm: dict[str, str] = {}
    for line_no, raw in enumerate(lines[1:end_idx], start=2):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            errors.append(f"Frontmatter line {line_no}: expected 'key: value'.")
            continue
        key, val = stripped.split(":", 1)
        key = key.strip()
        val = val.strip()
        if key in fm:
            errors.append(f"Frontmatter line {line_no}: duplicate key '{key}'.")
        fm[key] = val

    body = "\n".join(lines[end_idx + 1 :])
    return fm, body, errors


def _parse_inline_list(value: str) -> list[str] | None:
    stripped = value.strip()
    if not (stripped.startswith("[") and stripped.endswith("]")):
        return None
    inner = stripped[1:-1].strip()
    if not inner:
        return []
    return [item.strip().strip("'\"") for item in inner.split(",") if item.strip()]


def _split_sections(body: str) -> tuple[dict[str, list[str]], list[str]]:
    cleaned = HTML_COMMENT_RE.sub("", body)
    sections: dict[str, list[str]] = {}
    errors: list[str] = []
    current: str | None = None

    for raw_line in cleaned.splitlines():
        if raw_line.startswith("## "):
            heading = raw_line[3:].strip()
            matched_key = None
            for banned in BANNED_SECTION_PREFIXES:
                if heading.lower().startswith(banned.lower()):
                    errors.append(f"Banned section heading found: '## {heading}'.")
                    matched_key = "__BANNED__"
                    break
            if matched_key == "__BANNED__":
                current = None
                continue
            for allowed in SECTION_CAPS:
                if heading == allowed or heading.startswith(f"{allowed} ") or heading.startswith(f"{allowed}("):
                    matched_key = allowed
                    break
            if matched_key is None:
                errors.append(f"Unexpected section heading: '## {heading}'. Allowed: Playbook, Patterns, Hypotheses.")
                current = None
                continue
            if matched_key in sections:
                errors.append(f"Duplicate section heading for '{matched_key}'.")
            else:
                sections[matched_key] = []
            current = matched_key
        elif current is not None:
            sections[current].append(raw_line)

    return sections, errors


def _parse_entries(lines: list[str]) -> list[tuple[str, list[str]]]:
    entries: list[tuple[str, list[str]]] = []
    current_head: str | None = None
    current_sub: list[str] = []

    for line in lines:
        if line.startswith("- "):
            if current_head is not None:
                entries.append((current_head, current_sub))
            current_head = line
            current_sub = []
        elif line.strip():
            if current_head is not None:
                current_sub.append(line.strip())
    if current_head is not None:
        entries.append((current_head, current_sub))
    return entries


def _check_layout(body: str) -> list[str]:
    """Reject text the entry parser would skip, so no rule can escape the caps and bans."""
    errors: list[str] = []
    section: str | None = None
    in_entry = False
    preamble = 0
    for raw in HTML_COMMENT_RE.sub("", body).splitlines():
        if not raw.strip():
            continue
        if raw.startswith("## "):
            section, in_entry = raw[3:].strip(), False
        elif section is None:
            preamble += 1
            if re.match(r"\s*(?:[-*+]|\d+[.)])\s", raw):
                errors.append(f"List item before the first section: {raw.strip()[:60]}")
        elif raw.startswith("- "):
            in_entry = True
        elif not in_entry or not raw[0].isspace():
            errors.append(f"Line in '{section}' is not a '- [ID]' entry or an indented field: {raw.strip()[:60]}")
        elif NESTED_BULLET_RE.match(raw):
            errors.append(f"Nested list item in '{section}'; one rule per '- [ID]' entry: {raw.strip()[:60]}")
    if preamble > MAX_PREAMBLE_LINES:
        errors.append(f"{preamble} lines before the first section; max {MAX_PREAMBLE_LINES}.")
    return errors


def _long_pointer(pointer: str) -> int:
    """Return the word count of an evidence note if over the limit, else 0."""
    words = len(re.findall(r"\w[\w'-]*", EV_REF_RE.sub(" ", pointer)))
    return words if words > MAX_EV_WORDS else 0


def _norm_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def parse_calibration_structure(text: str) -> dict[str, Any]:
    """Parse a CALIBRATION.md snapshot into structured entries keyed by stable ID."""
    fm, body, _ = _parse_frontmatter(text)
    sections, _ = _split_sections(body)

    playbook: dict[str, dict[str, Any]] = {}
    for head, subs in _parse_entries(sections.get("Playbook", [])):
        m = re.match(r"^- \[(P\d+)\]\s+(.+)$", head)
        if not m:
            continue
        eid, rest = m.group(1), m.group(2)
        combined = _norm_ws(" ".join([rest, *subs]))
        ls_m = re.search(r"\blive_since:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        live_since = ls_m.group(1) if (ls_m and _valid_date(ls_m.group(1))) else None
        targets = sorted(set(re.findall(r"\bB\d+\b", combined)))
        playbook[eid] = {
            "id": eid,
            "raw": combined,
            "live_since": live_since,
            "targets": targets,
        }

    patterns: dict[str, dict[str, Any]] = {}
    for head, subs in _parse_entries(sections.get("Patterns", [])):
        m = re.match(r"^- \[(B\d+)\]\s+(.+)$", head)
        if not m:
            continue
        eid, rest = m.group(1), m.group(2)
        field_map: dict[str, str] = {}
        for sub in subs:
            fm_match = re.match(r"^([a-z_]+):\s*(.+)$", sub)
            if fm_match:
                field_map[fm_match.group(1)] = _norm_ws(fm_match.group(2))
        combined = "\n".join([_norm_ws(rest), *(_norm_ws(s) for s in subs)])
        st_raw = field_map.get("status", "")
        st_m = re.match(r"^([a-z]+)", st_raw)
        status = st_m.group(1) if st_m else ""
        rb_m = re.search(r"\breview_by:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        review_by = rb_m.group(1) if (rb_m and _valid_date(rb_m.group(1))) else None
        playbook_refs = sorted(set(re.findall(r"\bP\d+\b", field_map.get("playbook", ""))))
        prose_parts = [
            _norm_ws(rest),
            field_map.get("mechanism", ""),
            field_map.get("agent_share", ""),
            field_map.get("falsifier", ""),
        ]
        patterns[eid] = {
            "id": eid,
            "raw": combined,
            "ev": field_map.get("ev", ""),
            "status": status,
            "playbook_refs": playbook_refs,
            "review_by": review_by,
            "prose_signature": " | ".join(prose_parts),
        }

    hypotheses: dict[str, dict[str, Any]] = {}
    for head, subs in _parse_entries(sections.get("Hypotheses", [])):
        m = re.match(r"^- \[(H\d+)\]\s+(.+)$", head)
        if not m:
            continue
        eid, rest = m.group(1), m.group(2)
        combined = "\n".join([_norm_ws(rest), *(_norm_ws(s) for s in subs)])
        ev_m = re.search(r"\bev:\s*(.+?)(?:\s*·\s*(?:promote|drop_by):|$)", combined)
        ev_val = _norm_ws(ev_m.group(1)) if ev_m else ""
        db_m = re.search(r"\bdrop_by:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        drop_by = db_m.group(1) if (db_m and _valid_date(db_m.group(1))) else None
        hypotheses[eid] = {
            "id": eid,
            "raw": combined,
            "ev": ev_val,
            "drop_by": drop_by,
            "prose_signature": _norm_ws(rest),
        }

    return {
        "frontmatter": fm or {},
        "playbook": playbook,
        "patterns": patterns,
        "hypotheses": hypotheses,
    }


def lint_calibration_text(
    text: str,
    *,
    max_bytes: int = 12288,
    today: dt.date | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    expired: list[str] = []

    byte_len = len(text.encode("utf-8"))
    if byte_len > max_bytes:
        errors.append(f"File size {byte_len} bytes exceeds limit of {max_bytes} bytes.")

    # Scan raw file (including comments) for secrets.
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            errors.append(f"Potential secret detected ({label}). Remove credentials before writing.")

    fm, body, fm_errors = _parse_frontmatter(text)
    errors.extend(fm_errors)

    if fm is not None:
        missing = sorted(REQUIRED_FM_KEYS - set(fm.keys()))
        extra = sorted(set(fm.keys()) - REQUIRED_FM_KEYS)
        if missing:
            errors.append(f"Missing required frontmatter key(s): {', '.join(missing)}.")
        if extra:
            errors.append(f"Unexpected frontmatter key(s): {', '.join(extra)}. Max 4 allowed.")

        if fm.get("schema") != EXPECTED_SCHEMA:
            errors.append(f"Frontmatter 'schema' must be '{EXPECTED_SCHEMA}', got '{fm.get('schema', '')}'.")

        harness = fm.get("reflector_harness", "")
        if not HARNESS_RE.match(harness):
            errors.append(f"Frontmatter 'reflector_harness' must be a lowercase slug, got '{harness}'.")
        if harness == UNCLAIMED_HARNESS and fm.get("last_evidence_incorporated") != "none":
            errors.append("Frontmatter 'reflector_harness' is still 'unclaimed'; set it to the active harness.")

        ev_sources = _parse_inline_list(fm.get("evidence_sources", ""))
        if ev_sources is None or not ev_sources:
            errors.append("Frontmatter 'evidence_sources' must be a non-empty inline list, e.g. [antigravity].")
        else:
            for item in ev_sources:
                if not HARNESS_RE.match(item):
                    errors.append(f"Invalid harness slug in 'evidence_sources': '{item}'.")
            if harness and harness not in ev_sources:
                errors.append(f"'reflector_harness' ('{harness}') must appear in 'evidence_sources'.")

        wm = fm.get("last_evidence_incorporated", "")
        if wm != "none":
            if "|" not in wm:
                errors.append(
                    "Frontmatter 'last_evidence_incorporated' must be 'none' or '<ISO-8601> | <harness>:<ref>'."
                )
            else:
                ts_part, ref_part = [p.strip() for p in wm.split("|", 1)]
                if not _valid_iso_timestamp(ts_part):
                    errors.append(f"Invalid ISO-8601 timestamp in 'last_evidence_incorporated': '{ts_part}'.")
                if not ref_part or ":" not in ref_part:
                    errors.append(
                        f"Invalid evidence ref in 'last_evidence_incorporated' (expected '<harness>:<ref>'): '{ref_part}'."
                    )

    sections, sec_errors = _split_sections(body)
    errors.extend(sec_errors)
    if fm is not None:
        errors.extend(_check_layout(body))

    for required_sec in SECTION_CAPS:
        if required_sec not in sections:
            errors.append(f"Missing required section: '## {required_sec}'.")

    seen_ids: set[str] = set()
    playbook_ids: set[str] = set()
    counts: dict[str, int] = {}

    def check_text_hygiene(entry_id: str, combined: str) -> None:
        m = BANNED_TRAIT_RE.search(combined)
        if m:
            errors.append(f"[{entry_id}] Contains banned trait/clinical label '{m.group(0)}'. Use observable behavior.")
        lower = combined.lower()
        for phrase in BANNED_FILLER_PHRASES:
            if phrase in lower:
                errors.append(f"[{entry_id}] Contains banned generic/filler phrase '{phrase}'.")

    def check_expiry(entry_id: str, kind: str, field: str, value: str) -> None:
        date = _valid_date(value)
        if today is not None and date is not None and date < today:
            msg = f"[{entry_id}] {kind} {field} {value} is past {today.isoformat()}."
            expired.append(msg)
            warnings.append(msg)

    # 1. Playbook
    pb_entries = _parse_entries(sections.get("Playbook", []))
    counts["Playbook"] = len(pb_entries)
    if len(pb_entries) > SECTION_CAPS["Playbook"]:
        errors.append(f"Playbook has {len(pb_entries)} entries; cap is {SECTION_CAPS['Playbook']}.")

    for head, subs in pb_entries:
        m = re.match(r"^- \[(P\d+)\]\s+(.+)$", head)
        if not m:
            errors.append(f"Playbook entry must start with '- [P<n>] ': {head[:60]}")
            continue
        eid, rest = m.group(1), m.group(2)
        if eid in seen_ids:
            errors.append(f"Duplicate entry ID '{eid}'.")
        seen_ids.add(eid)
        playbook_ids.add(eid)
        combined = " ".join([rest, *subs])
        check_text_hygiene(eid, combined)
        ls = re.search(r"\blive_since:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        if not ls or _valid_date(ls.group(1)) is None:
            errors.append(f"[{eid}] Playbook entry missing valid 'live_since: YYYY-MM-DD'.")
        # Warnings, not errors: files written before these fields existed stay valid.
        ev_match = re.search(r"\bev:\s*(.+?)(?=\s*(?:·\s*)?\b(?:targets|live_since|review_by):|$)", combined)
        if not ev_match:
            warnings.append(f"[{eid}] Playbook entry has no 'ev:' pointer.")
        else:
            for pointer in ev_match.group(1).split("|"):
                if _long_pointer(pointer):
                    errors.append(f"[{eid}] Evidence note has {_long_pointer(pointer)} words; max {MAX_EV_WORDS}.")
        rb = re.search(r"\breview_by:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        if not rb or _valid_date(rb.group(1)) is None:
            warnings.append(f"[{eid}] Playbook entry has no 'review_by: YYYY-MM-DD'.")
        else:
            check_expiry(eid, "Playbook", "review_by", rb.group(1))

    # 2. Patterns
    pat_entries = _parse_entries(sections.get("Patterns", []))
    counts["Patterns"] = len(pat_entries)
    if len(pat_entries) > SECTION_CAPS["Patterns"]:
        errors.append(f"Patterns has {len(pat_entries)} entries; cap is {SECTION_CAPS['Patterns']}.")

    for head, subs in pat_entries:
        m = re.match(r"^- \[(B\d+)\]\s+(.+)$", head)
        if not m:
            errors.append(f"Pattern entry must start with '- [B<n>] ': {head[:60]}")
            continue
        eid, rest = m.group(1), m.group(2)
        if eid in seen_ids:
            errors.append(f"Duplicate entry ID '{eid}'.")
        seen_ids.add(eid)
        combined = "\n".join([rest, *subs])
        check_text_hygiene(eid, combined)

        field_map: dict[str, str] = {}
        for sub in subs:
            fm_match = re.match(r"^([a-z_]+):\s*(.+)$", sub)
            if fm_match:
                field_map[fm_match.group(1)] = fm_match.group(2).strip()

        for req_field in ("ev", "agent_share", "playbook", "falsifier", "status"):
            if req_field not in field_map or not field_map[req_field]:
                errors.append(f"[{eid}] Pattern missing required field '{req_field}:'.")

        if "ev" in field_map:
            ev_items = [p.strip() for p in field_map["ev"].split("|") if p.strip()]
            if len(ev_items) != MIN_PATTERN_EV:
                errors.append(
                    f"[{eid}] Pattern 'ev:' must cite exactly {MIN_PATTERN_EV} '|' separated episodes, got {len(ev_items)}."
                )
            elif len(set(ev_items)) < MIN_PATTERN_EV:
                errors.append(f"[{eid}] Pattern 'ev:' repeats the same episode.")
            for pointer in ev_items:
                if _long_pointer(pointer):
                    errors.append(f"[{eid}] Evidence note has {_long_pointer(pointer)} words; max {MAX_EV_WORDS}.")

        if "playbook" in field_map:
            refs = re.findall(r"\bP\d+\b", field_map["playbook"])
            if not refs:
                errors.append(f"[{eid}] Pattern 'playbook:' must reference >=1 Playbook ID (e.g. P1).")
            else:
                for ref in refs:
                    if ref not in playbook_ids:
                        errors.append(f"[{eid}] Pattern references unknown Playbook ID '{ref}'.")

        if "status" in field_map:
            st_match = re.match(r"^([a-z]+)", field_map["status"])
            st_val = st_match.group(1) if st_match else ""
            if st_val not in VALID_STATUSES:
                errors.append(
                    f"[{eid}] Pattern 'status:' must start with one of {sorted(VALID_STATUSES)}, got '{st_val}'."
                )

        rb_match = re.search(r"\breview_by:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        if not rb_match or _valid_date(rb_match.group(1)) is None:
            errors.append(f"[{eid}] Pattern missing valid 'review_by: YYYY-MM-DD'.")
        else:
            check_expiry(eid, "Pattern", "review_by", rb_match.group(1))

    # 3. Hypotheses
    hyp_entries = _parse_entries(sections.get("Hypotheses", []))
    counts["Hypotheses"] = len(hyp_entries)
    if len(hyp_entries) > SECTION_CAPS["Hypotheses"]:
        errors.append(f"Hypotheses has {len(hyp_entries)} entries; cap is {SECTION_CAPS['Hypotheses']}.")

    for head, subs in hyp_entries:
        m = re.match(r"^- \[(H\d+)\]\s+(.+)$", head)
        if not m:
            errors.append(f"Hypothesis entry must start with '- [H<n>] ': {head[:60]}")
            continue
        eid, rest = m.group(1), m.group(2)
        if eid in seen_ids:
            errors.append(f"Duplicate entry ID '{eid}'.")
        seen_ids.add(eid)
        combined = "\n".join([rest, *subs])
        check_text_hygiene(eid, combined)

        if not re.search(r"\bev:\s*.+", combined):
            errors.append(f"[{eid}] Hypothesis missing required 'ev:' pointer.")
        db_match = re.search(r"\bdrop_by:\s*(\d{4}-\d{2}-\d{2})\b", combined)
        if not db_match or _valid_date(db_match.group(1)) is None:
            errors.append(f"[{eid}] Hypothesis missing valid 'drop_by: YYYY-MM-DD'.")
        else:
            check_expiry(eid, "Hypothesis", "drop_by", db_match.group(1))
        for note in re.findall(r'"([^"]*)"', combined):
            if _long_pointer(note):
                errors.append(f"[{eid}] Evidence note has {_long_pointer(note)} words; max {MAX_EV_WORDS}.")

    return {
        "ok": len(errors) == 0,
        "bytes": byte_len,
        "counts": counts,
        "errors": errors,
        "warnings": warnings,
        "expired": expired,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a user-calibration/v3 CALIBRATION.md file.")
    parser.add_argument("path", help="Path to CALIBRATION.md")
    parser.add_argument("--max-bytes", type=int, default=12288, help="Maximum allowed byte size (default: 12288)")
    parser.add_argument("--today", help="YYYY-MM-DD reference date for expired entries (default: today, local time)")
    parser.add_argument(
        "--expired-only",
        action="store_true",
        help="Print only the IDs of expired entries (exit 0 if any, 3 if none); shows no entry text",
    )
    parser.add_argument("--fail-on-expired", action="store_true", help="Treat expired entries as errors")
    parser.add_argument("--json", action="store_true", help="Emit JSON result")
    args = parser.parse_args(argv)

    target = pathlib.Path(args.path)
    if not target.is_file():
        msg = f"ERROR: file not found: {target}"
        if args.json:
            print(json.dumps({"ok": False, "errors": [msg]}))
        else:
            print(msg, file=sys.stderr)
        return 2

    today_date: dt.date = dt.date.today()
    if args.today:
        parsed_today = _valid_date(args.today)
        if parsed_today is None:
            print(f"ERROR: invalid --today date '{args.today}' (expected YYYY-MM-DD)", file=sys.stderr)
            return 2
        today_date = parsed_today

    text = target.read_text(encoding="utf-8")
    result = lint_calibration_text(text, max_bytes=args.max_bytes, today=today_date)
    if args.expired_only:
        ids = [m.group(1) for m in (re.match(r"\[(\w+)\]", e) for e in result["expired"]) if m]
        print(f"EXPIRED {','.join(ids)}" if ids else "NONE_EXPIRED")
        return 0 if ids else 3
    if args.fail_on_expired and result["expired"]:
        result["errors"].extend(result["expired"])
        result["ok"] = False

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result["ok"]:
            c = result["counts"]
            print(
                f"OK: {target} ({result['bytes']}B; "
                f"Playbook={c.get('Playbook', 0)}/10, Patterns={c.get('Patterns', 0)}/7, "
                f"Hypotheses={c.get('Hypotheses', 0)}/5)"
            )
        for warn in result["warnings"]:
            print(f"WARN: {warn}", file=sys.stderr)
        for err in result["errors"]:
            print(f"ERROR: {err}", file=sys.stderr)

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
