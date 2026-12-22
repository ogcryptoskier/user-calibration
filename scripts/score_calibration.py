#!/usr/bin/env python3
"""Read-only, zero-dependency evaluation harness for user-calibration.

Stream A: Audits CALIBRATION.md Git history (entry lifecycles, stabilization,
paraphrase churn, kill-criterion check, and linter status).
Stream B: Computes optional, privacy-safe transcript friction proxies
(correction_rework and frustration_signal per 100 user turns) across weekly,
pre/post, and optional ablation windows.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
from collections import Counter
from typing import Any

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import extract_transcript as et  # noqa: E402
import lint_calibration as lc  # noqa: E402

EPISTEMIC_CAVEAT = (
    "Caveat: transcript friction rates are correlational proxies; they cannot "
    "separate calibration effects from user adaptation or shifting task mix "
    "without an ablation/off-week."
)

KILL_MIN_COMMITS = 4
KILL_MIN_DAYS = 14

DEFAULT_CORRECTION_RULES: dict[str, str] = {
    "you_missed": r"\byou\s+(?:completely\s+)?missed\b",
    "already_said": r"\bi\s+(?:already\s+(?:said|mentioned|answered|gave\s+you)|(?:already\s+)?told\s+you)\b",
    "you_ignored": r"\byou\s+(?:just\s+|still\s+)?(?:ignored|forgot|skipped|overlooked)\b",
    "thats_wrong": r"\b(?:that|this)(?:'s|s|\s+is)\s+(?:just\s+|still\s+)?(?:wrong|incorrect|not\s+(?:right|correct))\b|\bthis\s+isn't\s+(?:right|correct)\b",
    "revert_that": r"\b(?:revert|undo)\s+(?:this|that|it|(?:the|your)\s+last)\b",
    "not_what_asked": r"\b(?:not\s+what\s+i\s+(?:asked|meant|wanted)|that(?:'s|\s+is)\s+not\s+what\s+i)\b",
    "didnt_read": r"\byou\s+(?:clearly\s+|still\s+)?didn'?t\s+(?:read|check|look\s+at)\b",
    "redo_start_over": r"\b(?:redo\s+(?:this|that|it)|start\s+over|throw\s+(?:this|that)\s+away)\b",
    "wrong_target": r"\bwrong\s+(?:file|repo|branch|directory|path|assumption)\b",
    "stop_repeating": r"\b(?:stop\s+(?:asking|repeating)|i\s+said\s+not\s+to)\b",
}

DEFAULT_FRUSTRATION_RULES: dict[str, str] = {
    "explicit_wtf": r"\b(?:wtf|what\s+the\s+(?:fuck|hell))\b",
    "explicit_bs": r"\b(?:this\s+is\s+(?:bullshit|useless|garbage)|(?:total|complete)\s+bullshit)\b",
    "directed_profanity": (
        r"\b(?:fuck(?:ing)?\s+(?:hell|sake|broken|wrong|useless)|"
        r"goddammit|god\s+dammit|dammit|for\s+fuck(?:'s|\s+s)\s+sake)\b"
    ),
    "why_did_you": r"\bwhy\s+(?:on\s+earth\s+)?did\s+you\s+(?:ignore|skip|delete|break|do\s+that)\b",
    "are_you_kidding": r"\bare\s+you\s+(?:kidding|joking)\s+me\b",
}

DEFAULT_IGNORE_IDIOMS: tuple[str, ...] = (
    r"\bfuck(?:ing)?\s+(?:yeah|yes|awesome|great|brilliant|amazing|love)\b",
    r"\bholy\s+shit\b",
    r"\bno\s+shit\b",
    r"\b(?:my|his|her|their|your|our)\s+own\s+shit\b",
    r"\b(?:good|cool|nice)\s+shit\b",
)

FENCED_CODE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
BLOCKQUOTE_LINE_RE = re.compile(r"(?m)^\s*>.*$")


def _parse_now(raw: str | None) -> dt.datetime:
    if not raw:
        return dt.datetime.now(dt.timezone.utc)
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw.strip()):
        d = dt.date.fromisoformat(raw.strip())
        return dt.datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=dt.timezone.utc)
    parsed = et.parse_iso(raw)
    if parsed is None:
        raise ValueError(f"invalid --now value '{raw}' (expected YYYY-MM-DD or ISO-8601)")
    return parsed


def _parse_date_arg(raw: str, flag_name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValueError(f"invalid {flag_name} date '{raw}' (expected YYYY-MM-DD)") from exc


def _parse_ablation_window(raw: str) -> tuple[dt.date, dt.date]:
    if ".." not in raw:
        raise ValueError(f"invalid --ablation-window '{raw}' (expected YYYY-MM-DD..YYYY-MM-DD)")
    start_s, end_s = raw.split("..", 1)
    start_d = _parse_date_arg(start_s, "--ablation-window start")
    end_d = _parse_date_arg(end_s, "--ablation-window end")
    if end_d < start_d:
        raise ValueError(f"--ablation-window end ({end_d}) precedes start ({start_d})")
    return start_d, end_d


def load_rules(rules_file: str | None) -> tuple[dict[str, str], dict[str, str], list[str]]:
    corr = dict(DEFAULT_CORRECTION_RULES)
    frust = dict(DEFAULT_FRUSTRATION_RULES)
    ignores = list(DEFAULT_IGNORE_IDIOMS)

    if not rules_file:
        return corr, frust, ignores

    fp = pathlib.Path(os.path.expanduser(rules_file))
    if not fp.is_file():
        raise FileNotFoundError(f"rules file not found: {fp}")
    data = json.loads(fp.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("rules file must contain a JSON object")

    mode = str(data.get("mode", "extend")).lower()
    if mode not in ("extend", "replace"):
        raise ValueError("rules file 'mode' must be 'extend' or 'replace'")

    if "correction_rework" in data:
        if not isinstance(data["correction_rework"], dict):
            raise ValueError("'correction_rework' in rules file must be an object of {rule_id: regex}")
        if mode == "replace":
            corr = {}
        corr.update({str(k): str(v) for k, v in data["correction_rework"].items()})

    if "frustration_signal" in data:
        if not isinstance(data["frustration_signal"], dict):
            raise ValueError("'frustration_signal' in rules file must be an object of {rule_id: regex}")
        if mode == "replace":
            frust = {}
        frust.update({str(k): str(v) for k, v in data["frustration_signal"].items()})

    if "ignore_idioms" in data:
        if not isinstance(data["ignore_idioms"], list):
            raise ValueError("'ignore_idioms' in rules file must be a list of regex strings")
        if mode == "replace":
            ignores = []
        ignores.extend(str(item) for item in data["ignore_idioms"])

    # Validate regex compilation upfront.
    for bucket, mapping in (("correction_rework", corr), ("frustration_signal", frust)):
        for rid, pat in mapping.items():
            try:
                re.compile(pat, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"invalid regex in {bucket}.{rid}: {exc}") from exc
    for pat in ignores:
        try:
            re.compile(pat, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"invalid regex in ignore_idioms: {exc}") from exc

    return corr, frust, ignores


def _git_cmd(repo: pathlib.Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _is_git_repo(repo: pathlib.Path) -> bool:
    res = _git_cmd(repo, ["rev-parse", "--is-inside-work-tree"])
    return res.returncode == 0 and res.stdout.strip() == "true"


def _load_git_snapshots(repo: pathlib.Path, rel_file: str) -> list[dict[str, Any]]:
    log_res = _git_cmd(repo, ["log", "--reverse", "--format=%H %aI", "--", rel_file])
    if log_res.returncode != 0 or not log_res.stdout.strip():
        return []

    snapshots: list[dict[str, Any]] = []
    for line in log_res.stdout.splitlines():
        line = line.strip()
        if not line or " " not in line:
            continue
        sha, iso = line.split(" ", 1)
        ts = et.parse_iso(iso)
        if ts is None:
            continue
        show_res = _git_cmd(repo, ["show", f"{sha}:{rel_file}"])
        if show_res.returncode != 0:
            continue
        parsed = lc.parse_calibration_structure(show_res.stdout)
        snapshots.append(
            {
                "sha": sha,
                "short_sha": sha[:7],
                "iso": iso,
                "date": ts.date(),
                "parsed": parsed,
            }
        )
    return snapshots


def _empty_parsed() -> dict[str, Any]:
    return {"frontmatter": {}, "playbook": {}, "patterns": {}, "hypotheses": {}}


def audit_stream_a(
    repo: pathlib.Path,
    *,
    rel_file: str = "CALIBRATION.md",
    today: dt.date,
) -> dict[str, Any]:
    target = repo / rel_file
    file_exists = target.is_file()
    current_text = target.read_text(encoding="utf-8") if file_exists else None
    current_parsed = lc.parse_calibration_structure(current_text) if current_text is not None else _empty_parsed()

    lint_result = (
        lc.lint_calibration_text(current_text, today=today)
        if current_text is not None
        else {"ok": False, "bytes": 0, "counts": {}, "errors": [f"File not found: {rel_file}"], "warnings": [], "expired": []}
    )
    # Strip prose from expired notices to keep only IDs + dates.
    expired_ids = sorted(set(re.findall(r"\[([PBH]\d+)\]", " ".join(lint_result.get("expired", [])))))

    git_available = _is_git_repo(repo)
    snapshots = _load_git_snapshots(repo, rel_file) if git_available else []

    playbook_ever: set[str] = set()
    playbook_retired: set[str] = set()
    playbook_live_since_history: dict[str, str] = {}
    playbook_edits = 0

    pattern_ever: set[str] = set()
    pattern_resolved: set[str] = set()
    pattern_edit_counts: dict[str, int] = {}
    pattern_edits = 0
    pattern_edit_commits = 0

    hyp_ever: set[str] = set()
    hyp_dropped: set[str] = set()
    paraphrase_churn: list[dict[str, str]] = []

    substantive_commit_dates: list[dt.date] = []

    prev = _empty_parsed()
    for idx, snap in enumerate(snapshots):
        curr = snap["parsed"]
        snap_date: dt.date = snap["date"]
        short_sha: str = snap["short_sha"]
        is_post_init = idx > 0

        # Track live_since across all historical Playbook snapshots.
        for pid, pdata in curr["playbook"].items():
            playbook_ever.add(pid)
            if pdata["live_since"] and pid not in playbook_live_since_history:
                playbook_live_since_history[pid] = pdata["live_since"]

        pb_added = set(curr["playbook"]) - set(prev["playbook"])
        pb_removed = set(prev["playbook"]) - set(curr["playbook"])
        pb_modified = {
            pid
            for pid in set(curr["playbook"]) & set(prev["playbook"])
            if curr["playbook"][pid]["raw"] != prev["playbook"][pid]["raw"]
        }
        playbook_retired.update(pb_removed)

        pat_added = set(curr["patterns"]) - set(prev["patterns"])
        pat_removed = set(prev["patterns"]) - set(curr["patterns"])
        pat_modified = {
            bid
            for bid in set(curr["patterns"]) & set(prev["patterns"])
            if curr["patterns"][bid]["raw"] != prev["patterns"][bid]["raw"]
        }
        pattern_ever.update(curr["patterns"].keys())

        hyp_added = set(curr["hypotheses"]) - set(prev["hypotheses"])
        hyp_removed = set(prev["hypotheses"]) - set(curr["hypotheses"])
        hyp_modified = {
            hid
            for hid in set(curr["hypotheses"]) & set(prev["hypotheses"])
            if curr["hypotheses"][hid]["raw"] != prev["hypotheses"][hid]["raw"]
        }
        hyp_ever.update(curr["hypotheses"].keys())
        hyp_dropped.update(hyp_removed)

        if pb_added or pb_removed or pb_modified or pat_added or pat_removed or pat_modified or hyp_added or hyp_removed or hyp_modified:
            substantive_commit_dates.append(snap_date)

        # Track resolved patterns: status -> fading/retired, or removed after a linked Playbook rule went live.
        for bid, bdata in curr["patterns"].items():
            if bdata["status"] in ("fading", "retired"):
                pattern_resolved.add(bid)

        for bid in pat_removed:
            linked = prev["patterns"][bid].get("playbook_refs", [])
            if any(pid in playbook_ever for pid in linked):
                pattern_resolved.add(bid)

        # Minimal-diff paraphrase churn detection on Patterns and Hypotheses.
        for bid in pat_modified:
            p_old = prev["patterns"][bid]
            p_new = curr["patterns"][bid]
            if (
                p_new["prose_signature"] != p_old["prose_signature"]
                and p_new["ev"] == p_old["ev"]
                and p_new["status"] == p_old["status"]
                and p_new["playbook_refs"] == p_old["playbook_refs"]
                and p_new["review_by"] == p_old["review_by"]
            ):
                paraphrase_churn.append({"date": snap_date.isoformat(), "commit": short_sha, "id": bid})

        for hid in hyp_modified:
            h_old = prev["hypotheses"][hid]
            h_new = curr["hypotheses"][hid]
            if (
                h_new["prose_signature"] != h_old["prose_signature"]
                and h_new["ev"] == h_old["ev"]
                and h_new["drop_by"] == h_old["drop_by"]
            ):
                paraphrase_churn.append({"date": snap_date.isoformat(), "commit": short_sha, "id": hid})

        # Post-init edit counters for kill-criterion evaluation.
        if is_post_init:
            pb_delta = len(pb_added) + len(pb_modified) + len(pb_removed)
            playbook_edits += pb_delta

            # Exclude clean transitions to fading/retired from churn count.
            non_resolution_pat_mods = {
                bid
                for bid in pat_modified
                if not (
                    curr["patterns"][bid]["status"] in ("fading", "retired")
                    and prev["patterns"][bid]["status"] not in ("fading", "retired")
                )
            }
            pat_delta = len(pat_added) + len(non_resolution_pat_mods)
            if pat_delta > 0:
                pattern_edits += pat_delta
                pattern_edit_commits += 1
                for bid in pat_added | non_resolution_pat_mods:
                    pattern_edit_counts[bid] = pattern_edit_counts.get(bid, 0) + 1

        prev = curr

    # Also capture current active playbook/pattern info if no Git history exists.
    for pid, pdata in current_parsed["playbook"].items():
        playbook_ever.add(pid)
        if pdata["live_since"] and pid not in playbook_live_since_history:
            playbook_live_since_history[pid] = pdata["live_since"]
    for bid, bdata in current_parsed["patterns"].items():
        pattern_ever.add(bid)
        if bdata["status"] in ("fading", "retired"):
            pattern_resolved.add(bid)
    hyp_ever.update(current_parsed["hypotheses"].keys())

    # Active lingering patterns past review_by
    lingering_patterns = sorted(
        bid
        for bid, bdata in current_parsed["patterns"].items()
        if bdata["status"] in ("emerging", "active")
        and bdata["review_by"] is not None
        and dt.date.fromisoformat(bdata["review_by"]) < today
    )

    commit_count = len(snapshots)
    first_commit_date = snapshots[0]["date"] if snapshots else None
    last_commit_date = snapshots[-1]["date"] if snapshots else None
    span_days = (last_commit_date - first_commit_date).days if (first_commit_date and last_commit_date) else 0
    history_days_to_now = (today - first_commit_date).days if first_commit_date else 0
    effective_weeks = max(history_days_to_now / 7.0, 1.0) if first_commit_date else 0.0
    commits_per_week = round(commit_count / effective_weeks, 2) if effective_weeks > 0 else 0.0
    days_since_last_substantive = (
        (today - substantive_commit_dates[-1]).days if substantive_commit_dates else None
    )

    # Kill criterion (history-floored)
    observed_span = max(span_days, history_days_to_now)
    if not git_available or commit_count < KILL_MIN_COMMITS or observed_span < KILL_MIN_DAYS:
        kill_status = "TOO_EARLY"
        kill_reason = (
            f"Need >={KILL_MIN_COMMITS} commits and >={KILL_MIN_DAYS} days of history "
            f"(have {commit_count} commits over {observed_span} days)."
        )
    elif pattern_edits >= 3 and pattern_edit_commits >= 2 and playbook_edits == 0:
        kill_status = "KILL_CRITERION_WARNING"
        kill_reason = (
            f"Patterns churned ({pattern_edits} edits across {pattern_edit_commits} commits) "
            f"while Playbook stayed static (0 post-init edits)."
        )
    elif pattern_edits >= 3 * max(1, playbook_edits) and len(pattern_resolved) == 0 and pattern_edit_commits >= 2:
        kill_status = "KILL_CRITERION_WARNING"
        kill_reason = (
            f"High Pattern churn ({pattern_edits} edits vs {playbook_edits} Playbook edits) "
            f"with 0 resolved Patterns."
        )
    else:
        kill_status = "OK"
        kill_reason = "Playbook activity and Pattern lifecycle within healthy bounds."

    # Earliest split date candidate from history (earliest commit date; fallback to earliest historical live_since)
    all_live_since_dates = sorted(playbook_live_since_history.values())
    earliest_live_since = all_live_since_dates[0] if all_live_since_dates else None
    recommended_split_date = first_commit_date.isoformat() if first_commit_date else earliest_live_since

    active_playbook_summary = [
        {"id": pid, "live_since": pdata["live_since"]}
        for pid, pdata in sorted(current_parsed["playbook"].items(), key=lambda kv: _id_sort_key(kv[0]))
    ]

    churning_patterns = sorted((bid for bid, cnt in pattern_edit_counts.items() if cnt >= 2), key=_id_sort_key)

    return {
        "file_exists": file_exists,
        "git_available": git_available,
        "commits": commit_count,
        "substantive_commits": len(substantive_commit_dates),
        "first_commit_date": first_commit_date.isoformat() if first_commit_date else None,
        "last_commit_date": last_commit_date.isoformat() if last_commit_date else None,
        "history_days": observed_span,
        "commits_per_week": commits_per_week,
        "days_since_last_substantive_edit": days_since_last_substantive,
        "recommended_split_date": recommended_split_date,
        "earliest_live_since": earliest_live_since,
        "playbook": {
            "active_count": len(current_parsed["playbook"]),
            "active_entries": active_playbook_summary,
            "total_added": len(playbook_ever),
            "total_retired": len(playbook_retired),
            "post_init_edits": playbook_edits,
        },
        "patterns": {
            "active_count": len(current_parsed["patterns"]),
            "total_seen": len(pattern_ever),
            "resolved_count": len(pattern_resolved),
            "resolved_ids": sorted(pattern_resolved),
            "lingering_past_review_by": lingering_patterns,
            "post_init_edits": pattern_edits,
            "edit_commits": pattern_edit_commits,
            "churning_ids": churning_patterns,
        },
        "hypotheses": {
            "active_count": len(current_parsed["hypotheses"]),
            "total_seen": len(hyp_ever),
            "dropped_or_promoted_count": len(hyp_dropped),
        },
        "paraphrase_churn": {
            "count": len(paraphrase_churn),
            "events": paraphrase_churn,
        },
        "kill_criterion": {
            "status": kill_status,
            "reason": kill_reason,
            "counts": {
                "commits": commit_count,
                "history_days": observed_span,
                "playbook_edits": playbook_edits,
                "pattern_edits": pattern_edits,
                "patterns_resolved": len(pattern_resolved),
            },
        },
        "lint": {
            "ok": lint_result["ok"],
            "bytes": lint_result["bytes"],
            "error_count": len(lint_result["errors"]),
            "errors": lint_result["errors"],
            "expired_ids": expired_ids,
        },
    }


def _clean_text_for_matching(raw: str) -> str:
    raw = raw.replace("\u2019", "'")  # Phones and dictation type curly apostrophes.
    text = FENCED_CODE_RE.sub(" ", raw)
    text = BLOCKQUOTE_LINE_RE.sub(" ", text)
    return text


def _strip_ignored_idioms(text: str, ignore_res: list[re.Pattern[str]]) -> str:
    cleaned = text
    for pat in ignore_res:
        cleaned = pat.sub(" ", cleaned)
    return cleaned


def _summarize_bucket_window(
    user_turns: int,
    assistant_turns: int,
    corr_hits: int,
    frust_hits: int,
) -> dict[str, Any]:
    corr_rate = round((corr_hits / user_turns) * 100.0, 2) if user_turns > 0 else None
    frust_rate = round((frust_hits / user_turns) * 100.0, 2) if user_turns > 0 else None
    return {
        "user_turns": user_turns,
        "assistant_turns": assistant_turns,
        "correction_rework_hits": corr_hits,
        "correction_rework_per_100": corr_rate,
        "frustration_signal_hits": frust_hits,
        "frustration_signal_per_100": frust_rate,
    }


def _compare_windows(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    min_turns: int,
) -> dict[str, Any]:
    if baseline["user_turns"] < min_turns or candidate["user_turns"] < min_turns:
        return {
            "status": "INSUFFICIENT_DATA",
            "min_turns": min_turns,
            "baseline_user_turns": baseline["user_turns"],
            "candidate_user_turns": candidate["user_turns"],
            "correction_rework_delta_per_100": None,
            "frustration_signal_delta_per_100": None,
        }
    return {
        "status": "OK",
        "min_turns": min_turns,
        "baseline_user_turns": baseline["user_turns"],
        "candidate_user_turns": candidate["user_turns"],
        "correction_rework_delta_per_100": round(
            candidate["correction_rework_per_100"] - baseline["correction_rework_per_100"], 2
        ),
        "frustration_signal_delta_per_100": round(
            candidate["frustration_signal_per_100"] - baseline["frustration_signal_per_100"], 2
        ),
    }


def audit_stream_b(
    *,
    harness: str,
    source: str,
    repo_cwd: str | None,
    days: int,
    now_dt: dt.datetime,
    split_date: dt.date | None,
    ablation_window: tuple[dt.date, dt.date] | None,
    min_turns: int,
    corr_rules: dict[str, str],
    frust_rules: dict[str, str],
    ignore_idioms: list[str],
    show_matches: bool,
) -> dict[str, Any]:
    excluded: Counter[str] = Counter()
    turns, lookback_start, _ = et.load_window_turns(
        harness=harness,
        source=source,
        repo_cwd=repo_cwd,
        days=days,
        now=now_dt,
        max_chars=0,  # Full turn scan without truncation
        stats=excluded,
    )

    corr_compiled = {rid: re.compile(pat, re.IGNORECASE) for rid, pat in corr_rules.items()}
    frust_compiled = {rid: re.compile(pat, re.IGNORECASE) for rid, pat in frust_rules.items()}
    ignore_compiled = [re.compile(pat, re.IGNORECASE) for pat in ignore_idioms]

    # Counters: [user_turns, assistant_turns, corr_hits, frust_hits]
    totals = [0, 0, 0, 0]
    weekly: dict[str, list[int]] = {}
    weekly_has_ablation: set[str] = set()
    pre = [0, 0, 0, 0]
    post = [0, 0, 0, 0]
    ablation = [0, 0, 0, 0]
    skipped_automated = excluded["calibration_runs"]
    matches: list[dict[str, str]] = []

    for turn in turns:
        if turn.origin == "automated":
            skipped_automated += 1
            continue

        tdate = turn.timestamp.date()
        iso_year, iso_week, _ = tdate.isocalendar()
        wk_key = f"{iso_year}-W{iso_week:02d}"
        wk_bucket = weekly.setdefault(wk_key, [0, 0, 0, 0])

        in_ablation = ablation_window is not None and (ablation_window[0] <= tdate <= ablation_window[1])
        if in_ablation:
            weekly_has_ablation.add(wk_key)

        if turn.role == "assistant":
            totals[1] += 1
            wk_bucket[1] += 1
            if in_ablation:
                ablation[1] += 1
            elif split_date is not None:
                (pre if tdate < split_date else post)[1] += 1
            continue

        # User turn
        totals[0] += 1
        wk_bucket[0] += 1

        cleaned = _clean_text_for_matching(turn.text)
        corr_matched = [rid for rid, rx in corr_compiled.items() if rx.search(cleaned)]
        frust_text = _strip_ignored_idioms(cleaned, ignore_compiled)
        frust_matched = [rid for rid, rx in frust_compiled.items() if rx.search(frust_text)]

        c_hit = 1 if corr_matched else 0
        f_hit = 1 if frust_matched else 0

        totals[2] += c_hit
        totals[3] += f_hit
        wk_bucket[2] += c_hit
        wk_bucket[3] += f_hit

        if in_ablation:
            ablation[0] += 1
            ablation[2] += c_hit
            ablation[3] += f_hit
        elif split_date is not None:
            target_bucket = pre if tdate < split_date else post
            target_bucket[0] += 1
            target_bucket[2] += c_hit
            target_bucket[3] += f_hit

        if show_matches:
            for rid in corr_matched:
                matches.append({"date": tdate.isoformat(), "ref": turn.ref, "rule": f"correction_rework:{rid}"})
            for rid in frust_matched:
                matches.append({"date": tdate.isoformat(), "ref": turn.ref, "rule": f"frustration_signal:{rid}"})

    weekly_list = []
    for wk_key in sorted(weekly):
        summary = _summarize_bucket_window(*weekly[wk_key])
        summary["week"] = wk_key
        summary["includes_ablation"] = wk_key in weekly_has_ablation
        weekly_list.append(summary)

    overall_summary = _summarize_bucket_window(*totals)
    pre_summary = _summarize_bucket_window(*pre) if split_date is not None else None
    post_summary = _summarize_bucket_window(*post) if split_date is not None else None
    ablation_summary = _summarize_bucket_window(*ablation) if ablation_window is not None else None

    post_vs_pre = (
        _compare_windows(pre_summary, post_summary, min_turns)
        if (pre_summary is not None and post_summary is not None)
        else None
    )

    if ablation_summary is not None:
        cal_ref = post_summary if post_summary is not None else _summarize_bucket_window(
            totals[0] - ablation[0],
            totals[1] - ablation[1],
            totals[2] - ablation[2],
            totals[3] - ablation[3],
        )
        calibrated_vs_ablation = _compare_windows(ablation_summary, cal_ref, min_turns)
    else:
        calibrated_vs_ablation = None

    result: dict[str, Any] = {
        "harness": harness,
        "days": days,
        "lookback_start": lookback_start.date().isoformat(),
        "skipped_automated_turns": skipped_automated,
        "excluded": dict(sorted(excluded.items())),
        "split_date": split_date.isoformat() if split_date else None,
        "ablation_window": (
            f"{ablation_window[0].isoformat()}..{ablation_window[1].isoformat()}" if ablation_window else None
        ),
        "min_turns": min_turns,
        "overall": overall_summary,
        "weekly": weekly_list,
        "pre_calibration": pre_summary,
        "calibrated_post": post_summary,
        "ablation": ablation_summary,
        "post_vs_pre": post_vs_pre,
        "calibrated_vs_ablation": calibrated_vs_ablation,
    }
    if show_matches:
        result["matches"] = matches
    return result


def _id_sort_key(entry_id: str) -> tuple[str, int]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", entry_id)
    if m:
        return (m.group(1), int(m.group(2)))
    return (entry_id, 0)


def _fmt_rate(val: float | None) -> str:
    return f"{val:.1f}/100" if val is not None else "n/a"


def _fmt_delta(val: float | None) -> str:
    if val is None:
        return "n/a"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}/100"


def render_plain_text(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"User Calibration Evaluation ({report['evaluated_at']})")
    lines.append(f"Repo: {report['repo']}")

    sa = report["stream_a"]
    lines.append("")
    lines.append("Stream A — CALIBRATION.md History & Lint")
    if not sa["file_exists"]:
        lines.append("  Status: CALIBRATION.md not found in repo.")
    else:
        lint = sa["lint"]
        lint_tag = "PASS" if lint["ok"] else f"FAIL ({lint['error_count']} error(s))"
        exp_str = f", expired={','.join(lint['expired_ids'])}" if lint["expired_ids"] else ""
        lines.append(f"  Lint: {lint_tag} ({lint['bytes']}B{exp_str})")
        if sa["git_available"]:
            last_edit = (
                f"{sa['days_since_last_substantive_edit']}d ago"
                if sa["days_since_last_substantive_edit"] is not None
                else "n/a"
            )
            lines.append(
                f"  Git history: {sa['commits']} commit(s) over {sa['history_days']}d "
                f"({sa['commits_per_week']}/wk, last substantive edit {last_edit})"
            )
        else:
            lines.append("  Git history: unavailable (not a Git repo or no commits)")

        pb = sa["playbook"]
        pb_dates = ", ".join(
            f"{e['id']}({e['live_since'] or '?'})" for e in pb["active_entries"]
        ) or "none"
        lines.append(
            f"  Playbook: active={pb['active_count']}/10 [{pb_dates}] · "
            f"added={pb['total_added']}, retired={pb['total_retired']}, post-init edits={pb['post_init_edits']}"
        )

        pat = sa["patterns"]
        ling = ",".join(pat["lingering_past_review_by"]) or "none"
        churn = ",".join(pat["churning_ids"]) or "none"
        lines.append(
            f"  Patterns: active={pat['active_count']}/7 · resolved={pat['resolved_count']}, "
            f"post-init edits={pat['post_init_edits']} ({pat['edit_commits']} commits), "
            f"lingering={ling}, repeat-edited={churn}"
        )

        hyp = sa["hypotheses"]
        lines.append(
            f"  Hypotheses: active={hyp['active_count']}/5 · total seen={hyp['total_seen']}, "
            f"dropped/promoted={hyp['dropped_or_promoted_count']}"
        )

        pc = sa["paraphrase_churn"]
        if pc["count"] > 0:
            ev_list = ", ".join(f"{e['id']}@{e['commit']}" for e in pc["events"][:5])
            lines.append(f"  Minimal-diff paraphrase churn: {pc['count']} event(s) [{ev_list}]")
        else:
            lines.append("  Minimal-diff paraphrase churn: 0")

        kc = sa["kill_criterion"]
        lines.append(f"  Kill criterion: {kc['status']} — {kc['reason']}")

    sb = report.get("stream_b")
    if sb is not None:
        lines.append("")
        lines.append(f"Stream B — Transcript Friction Proxies ({sb['harness']}, last {sb['days']}d)")
        ov = sb["overall"]
        lines.append(
            f"  Overall: user_turns={ov['user_turns']}, assistant_turns={ov['assistant_turns']} | "
            f"correction_rework={ov['correction_rework_hits']} ({_fmt_rate(ov['correction_rework_per_100'])}) | "
            f"frustration_signal={ov['frustration_signal_hits']} ({_fmt_rate(ov['frustration_signal_per_100'])})"
        )
        lines.append(
            f"  Not counted as human: {sb['skipped_automated_turns']} automated prompt(s), "
            f"{sb['excluded'].get('injected_text', 0)} injected message(s)"
        )
        if sb["split_date"]:
            pre = sb["pre_calibration"]
            post = sb["calibrated_post"]
            lines.append(f"  Split date: {sb['split_date']}" + (f" (ablation excluded: {sb['ablation_window']})" if sb["ablation_window"] else ""))
            lines.append(
                f"    Pre-calibration:  user_turns={pre['user_turns']}, assistant_turns={pre['assistant_turns']} | "
                f"corr={_fmt_rate(pre['correction_rework_per_100'])} | frust={_fmt_rate(pre['frustration_signal_per_100'])}"
            )
            lines.append(
                f"    Calibrated post:  user_turns={post['user_turns']}, assistant_turns={post['assistant_turns']} | "
                f"corr={_fmt_rate(post['correction_rework_per_100'])} | frust={_fmt_rate(post['frustration_signal_per_100'])}"
            )
            pvp = sb["post_vs_pre"]
            if pvp["status"] == "INSUFFICIENT_DATA":
                lines.append(
                    f"    Post vs Pre delta: INSUFFICIENT_DATA "
                    f"(need >={pvp['min_turns']} user turns per window; pre={pvp['baseline_user_turns']}, post={pvp['candidate_user_turns']})"
                )
            else:
                lines.append(
                    f"    Post vs Pre delta: corr={_fmt_delta(pvp['correction_rework_delta_per_100'])} | "
                    f"frust={_fmt_delta(pvp['frustration_signal_delta_per_100'])}"
                )
        if sb["ablation"] is not None:
            ab = sb["ablation"]
            lines.append(
                f"    Ablation ({sb['ablation_window']}): user_turns={ab['user_turns']}, assistant_turns={ab['assistant_turns']} | "
                f"corr={_fmt_rate(ab['correction_rework_per_100'])} | frust={_fmt_rate(ab['frustration_signal_per_100'])}"
            )
            cva = sb["calibrated_vs_ablation"]
            if cva["status"] == "INSUFFICIENT_DATA":
                lines.append(
                    f"    Calibrated vs Ablation delta: INSUFFICIENT_DATA "
                    f"(need >={cva['min_turns']} user turns per window; ablation={cva['baseline_user_turns']}, calibrated={cva['candidate_user_turns']})"
                )
            else:
                lines.append(
                    f"    Calibrated vs Ablation delta: corr={_fmt_delta(cva['correction_rework_delta_per_100'])} | "
                    f"frust={_fmt_delta(cva['frustration_signal_delta_per_100'])}"
                )

        if sb["weekly"]:
            lines.append("  Weekly breakdown:")
            for wk in sb["weekly"]:
                ab_flag = " [ablation]" if wk["includes_ablation"] else ""
                lines.append(
                    f"    {wk['week']}: user={wk['user_turns']}, asst={wk['assistant_turns']} | "
                    f"corr={wk['correction_rework_hits']} ({_fmt_rate(wk['correction_rework_per_100'])}) | "
                    f"frust={wk['frustration_signal_hits']} ({_fmt_rate(wk['frustration_signal_per_100'])}){ab_flag}"
                )

        if "matches" in sb:
            lines.append(f"  Matched rules ({len(sb['matches'])} hit(s); message text omitted):")
            for m in sb["matches"]:
                lines.append(f"    {m['date']} | {m['ref']} | {m['rule']}")

    lines.append("")
    lines.append(report["caveat"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only evaluation harness for user-calibration (Git history + optional transcript friction proxies)."
    )
    parser.add_argument("--repo", help="Path to target agent repository containing CALIBRATION.md")
    parser.add_argument("--file", default="CALIBRATION.md", help="Relative calibration filename (default: CALIBRATION.md)")
    parser.add_argument(
        "--harness",
        choices=["antigravity", "codex", "claude-code", "generic"],
        help="Optional Stream B transcript harness",
    )
    parser.add_argument("--source", help="Optional Stream B transcript JSONL file or directory")
    parser.add_argument("--repo-cwd", help="Optional repo path filter for Codex/Claude Code transcripts")
    parser.add_argument("--days", type=int, default=60, help="Stream B lookback window in days (default: 60)")
    parser.add_argument("--split-date", help="Override pre/post split date (YYYY-MM-DD)")
    parser.add_argument("--ablation-window", help="Optional off-week window START..END (YYYY-MM-DD..YYYY-MM-DD)")
    parser.add_argument("--min-turns", type=int, default=20, help="Minimum user turns per window for deltas (default: 20)")
    parser.add_argument("--rules-file", help="Optional JSON file to extend or replace Stream B regex rules")
    parser.add_argument("--list-rules", action="store_true", help="Print active Stream B regex rules and exit")
    parser.add_argument(
        "--show-matches",
        action="store_true",
        help="Print privacy-safe rule matches (date | ref | bucket:rule; never raw text)",
    )
    parser.add_argument("--now", help="Optional YYYY-MM-DD or ISO-8601 clock override for deterministic runs")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if lint fails or kill-criterion warning fires")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    try:
        corr_rules, frust_rules, ignore_idioms = load_rules(args.rules_file)
    except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.list_rules:
        payload = {
            "correction_rework": corr_rules,
            "frustration_signal": frust_rules,
            "ignore_idioms": ignore_idioms,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print("Stream B Active Rules:")
            print("  [correction_rework]")
            for rid, pat in corr_rules.items():
                print(f"    {rid}: {pat}")
            print("  [frustration_signal]")
            for rid, pat in frust_rules.items():
                print(f"    {rid}: {pat}")
            print("  [ignore_idioms]")
            for pat in ignore_idioms:
                print(f"    {pat}")
        return 0

    if not args.repo:
        print("ERROR: --repo is required (unless using --list-rules).", file=sys.stderr)
        return 2

    repo_path = pathlib.Path(os.path.expanduser(args.repo))
    if not repo_path.is_dir():
        print(f"ERROR: repo directory not found: {repo_path}", file=sys.stderr)
        return 2

    if bool(args.harness) != bool(args.source):
        print("ERROR: --harness and --source must be provided together for Stream B.", file=sys.stderr)
        return 2

    try:
        now_dt = _parse_now(args.now)
        split_override = _parse_date_arg(args.split_date, "--split-date") if args.split_date else None
        ablation_win = _parse_ablation_window(args.ablation_window) if args.ablation_window else None
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    today = now_dt.date()
    stream_a = audit_stream_a(repo_path, rel_file=args.file, today=today)

    stream_b: dict[str, Any] | None = None
    if args.harness and args.source:
        eff_split = split_override
        if eff_split is None and stream_a["recommended_split_date"]:
            eff_split = dt.date.fromisoformat(stream_a["recommended_split_date"])

        eff_cwd = args.repo_cwd
        if eff_cwd is None and args.harness in ("codex", "claude-code") and pathlib.Path(os.path.expanduser(args.source)).is_dir():
            eff_cwd = str(repo_path)

        try:
            stream_b = audit_stream_b(
                harness=args.harness,
                source=args.source,
                repo_cwd=eff_cwd,
                days=args.days,
                now_dt=now_dt,
                split_date=eff_split,
                ablation_window=ablation_win,
                min_turns=args.min_turns,
                corr_rules=corr_rules,
                frust_rules=frust_rules,
                ignore_idioms=ignore_idioms,
                show_matches=args.show_matches,
            )
        except (FileNotFoundError, ValueError, OSError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    report: dict[str, Any] = {
        "evaluated_at": today.isoformat(),
        "repo": str(repo_path),
        "file": args.file,
        "stream_a": stream_a,
        "stream_b": stream_b,
        "caveat": EPISTEMIC_CAVEAT,
    }

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render_plain_text(report))

    if args.strict:
        if (not stream_a["lint"]["ok"]) or stream_a["kill_criterion"]["status"] == "KILL_CRITERION_WARNING":
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
