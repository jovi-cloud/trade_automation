"""Independent dataset integrity and quality audit (M3.2).

Re-reads the source CSV read-only (the file is never modified, copied or moved), cross-checks the
lab quality assessment and classifies every issue by severity:

  CRITICAL       analysis would be unreliable; research stages must stop.
  HIGH           records are corrupt or ambiguous; they are excluded.
  MEDIUM         records or sessions do not fit the NSE session model; excluded, or a coverage
                 limitation that affects interpretation.
  LOW            flagged and retained (unusual but plausible values), or a minor limitation.
  INFORMATIONAL  facts about the dataset needed to interpret results.

Nothing is repaired, interpolated or filled. Exclusions come from the lab quality assessment
(quality.py), which is the single exclusion authority; this audit explains and enumerates them.
"""

from __future__ import annotations

import csv
import hashlib
import io
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from .models import ENGINE_VERSION
from .timeutil import parse_ist

AUDIT_VERSION = "dataset_audit.v1"
PARSER_VERSION = "ingestion.csv.m3.v1 (utf-8-sig, csv.reader, values preserved as strings)"
QUALITY_CHECK_VERSION = f"quality.{ENGINE_VERSION}"
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL")

EXTREME_RANGE_PCT = 5.0          # a single 5-minute bar spanning > 5 % of price
INTRADAY_JUMP_PCT = 1.0          # close-to-close move between consecutive bars of one session
OVERNIGHT_GAP_PCT = 3.0          # session open versus the previous session's last close
MIN_COVERAGE_YEARS = 9.5         # "approximately ten years"
_LIST_CAP = 50


def _issue(code: str, severity: str, count: int, action: str, detail: str, examples: Any = None) -> dict[str, Any]:
    out = {"code": code, "severity": severity, "count": count, "action": action, "detail": detail}
    if examples:
        out["examples"] = examples
    return out


def audit_dataset(path: Path | str, *, info: Any, qa: Any, calendar: Any, generated_at: str) -> dict[str, Any]:
    p = Path(path)
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    issues: list[dict[str, Any]] = []
    try:
        text = raw.decode("utf-8-sig")
        encoding = "utf-8" + ("-sig (BOM present)" if raw.startswith(b"\xef\xbb\xbf") else " (no BOM)")
    except UnicodeDecodeError as exc:
        return {"verdict": "BLOCKED", "issues": [_issue("ENCODING_INVALID", "CRITICAL", 1, "STOP", str(exc))],
                "file_sha256": sha}
    line_endings = "CRLF" if b"\r\n" in raw else "LF"
    rows = list(csv.reader(io.StringIO(text, newline="")))
    header, body = rows[0], rows[1:]
    width = len(header)

    malformed, empty_field, non_numeric, unparseable = [], [], [], []
    nonpositive, bad_ohlc, impossible = [], [], []
    stamps: list[tuple[int, Any]] = []
    naive = aware = 0
    vol_zero = vol_pos = vol_missing = 0
    line_counter: Counter = Counter()
    for i, r in enumerate(body, start=1):
        line_counter[tuple(r)] += 1
        if len(r) != width:
            malformed.append({"row": i, "fields": len(r)})
            continue
        if any(not x.strip() for x in r[:5]):
            empty_field.append(i)
        ts = parse_ist(r[0])
        if ts is None:
            unparseable.append({"row": i, "value": r[0]})
        else:
            stamps.append((i, ts))
            if "+" in r[0][10:] or r[0].endswith("Z"):
                aware += 1
            else:
                naive += 1
        try:
            o, h, lo, c = (float(x) for x in r[1:5])
        except ValueError:
            non_numeric.append(i)
            continue
        if min(o, h, lo, c) <= 0:
            nonpositive.append(i)
        elif h < max(o, c) or lo > min(o, c) or h < lo:
            bad_ohlc.append({"row": i, "ohlc": [o, h, lo, c]})
        elif (h - lo) / c * 100 > EXTREME_RANGE_PCT:
            impossible.append({"row": i, "timestamp": r[0], "range_pct": round((h - lo) / c * 100, 3)})
        vol = r[5].strip() if width > 5 else ""
        try:
            v = float(vol) if vol else None
        except ValueError:
            v = None
        if v is None:
            vol_missing += 1
        elif v == 0:
            vol_zero += 1
        else:
            vol_pos += 1

    out_of_order = sum(1 for a, b in zip(stamps, stamps[1:]) if b[1] < a[1])
    ts_counts = Counter(ts for _, ts in stamps)
    dup_ts = {ts: n for ts, n in ts_counts.items() if n > 1}
    dup_records = sum(n - 1 for n in line_counter.values() if n > 1)
    dates = sorted({ts.date() for _, ts in stamps})
    first_d, last_d = dates[0], dates[-1]
    span_years = (last_d - first_d).days / 365.25
    rows_by_date = Counter(ts.date() for _, ts in stamps)

    treatment = {"WEEKEND": "excluded: non-trading date (UNEXPECTED_TRADING_DATE)",
                 "REGULAR": "retained: calendar-verified regular make-up session",
                 "SPECIAL": "excluded: special session", "MUHURAT": "excluded: muhurat session"}
    weekend = [{"date": d.isoformat(), "weekday": d.strftime("%A"), "rows": rows_by_date[d],
                "treatment": treatment.get(calendar.get_session(d).session_type, "excluded")}
               for d in dates if d.weekday() >= 5]
    on_holiday = []
    for d in dates:
        s = calendar.get_session(d)
        if s.session_type == "HOLIDAY":
            on_holiday.append({"date": d.isoformat(), "rows": rows_by_date[d], "note": s.notes})
    have = set(dates)
    missing_verified_holiday, missing_verified_unexplained, missing_unverified = [], [], Counter()
    d = first_d
    while d <= last_d:
        if d.weekday() < 5 and d not in have:
            s = calendar.get_session(d)
            if s.is_verified:
                (missing_verified_holiday if not s.is_trading_day else missing_verified_unexplained).append(d.isoformat())
            else:
                missing_unverified[d.year] += 1
        d += timedelta(days=1)

    # Session structure on the validated candles (bar-open timestamps).
    by_session: dict[date, list] = defaultdict(list)
    for cnd in qa.valid_candles:
        by_session[cnd.session_date].append(cnd)
    first_times = Counter(min(v, key=lambda x: x.timestamp).timestamp.strftime("%H:%M") for v in by_session.values())
    last_times = Counter(max(v, key=lambda x: x.timestamp).timestamp.strftime("%H:%M") for v in by_session.values())
    internal_gaps = []
    for sd, bars in sorted(by_session.items()):
        sess = calendar.get_session(sd)
        expected = list(sess.expected_bar_times("5m")) if sess.is_trading_day else []
        got = {b.timestamp for b in bars}
        if not got or not expected:
            continue
        lo_t, hi_t = min(got), max(got)
        miss = [t.strftime("%H:%M") for t in expected if lo_t < t < hi_t and t not in got]
        if miss:
            internal_gaps.append({"session": sd.isoformat(), "missing_bars": len(miss), "first_missing": miss[0]})

    clean = list(qa.clean_candles)
    jumps, gaps = [], []
    for a, b in zip(clean, clean[1:]):
        move = (b.close / a.close - 1) * 100
        if a.session_date == b.session_date:
            if abs(move) > INTRADAY_JUMP_PCT:
                jumps.append({"timestamp": b.timestamp.isoformat(), "close_to_close_pct": round(move, 3)})
        else:
            gap = (b.open / a.close - 1) * 100
            if abs(gap) > OVERNIGHT_GAP_PCT:
                gaps.append({"session": b.session_date.isoformat(), "gap_pct": round(gap, 3)})
    ranges = [(c.high - c.low) / c.close * 100 for c in clean]

    rep = qa.report
    fc = dict(rep.finding_counts)
    excluded_rows = [{"row": r, "raw_timestamp": body[r - 1][0] if 0 < r <= len(body) else None, "reason": code}
                     for r, code in sorted(rep.excluded_rows.items())]
    excluded_session_rows = sum(1 for cnd in qa.valid_candles if cnd.session_date.isoformat() in rep.excluded_sessions)

    # ---- severity classification
    if malformed or unparseable or non_numeric:
        issues.append(_issue("MALFORMED_OR_UNPARSEABLE", "HIGH", len(malformed) + len(unparseable) + len(non_numeric),
                             "EXCLUDED", "rows with wrong field count, unparseable timestamp or non-numeric OHLC",
                             (malformed + unparseable)[:_LIST_CAP]))
    if empty_field:
        issues.append(_issue("MISSING_FIELDS", "HIGH", len(empty_field), "EXCLUDED", "empty timestamp/OHLC field",
                             empty_field[:_LIST_CAP]))
    conflicting = fc.get("DUPLICATE_TIMESTAMP_CONFLICTING", 0)
    if conflicting:
        issues.append(_issue("DUPLICATE_TIMESTAMP_CONFLICTING", "HIGH", conflicting, "EXCLUDED",
                             "same timestamp with different values; none can be chosen"))
    if dup_ts and not conflicting:
        issues.append(_issue("DUPLICATE_TIMESTAMP_IDENTICAL", "LOW", sum(n - 1 for n in dup_ts.values()),
                             "EXCLUDED (extra copies)", "identical duplicate rows"))
    if nonpositive:
        issues.append(_issue("ZERO_OR_NEGATIVE_PRICE", "HIGH", len(nonpositive), "EXCLUDED", "price <= 0",
                             nonpositive[:_LIST_CAP]))
    if bad_ohlc:
        issues.append(_issue("INVALID_OHLC_RELATIONSHIP", "HIGH", len(bad_ohlc), "EXCLUDED",
                             "impossible candle: high/low inconsistent with open/close", bad_ohlc[:_LIST_CAP]))
    if impossible:
        issues.append(_issue("EXTREME_CANDLE_RANGE", "MEDIUM", len(impossible), "RETAINED_FLAGGED",
                             f"single bar range > {EXTREME_RANGE_PCT}% of price; OHLC relationships are valid, so "
                             "these are extreme but possible bars (review against market events)",
                             impossible[:_LIST_CAP]))
    if out_of_order:
        issues.append(_issue("OUT_OF_ORDER_TIMESTAMPS", "MEDIUM", out_of_order, "SORTED (source order not used)",
                             "timestamps earlier than the preceding row"))
    if weekend:
        retained = [w for w in weekend if w["treatment"].startswith("retained")]
        issues.append(_issue("WEEKEND_RECORDS", "MEDIUM", sum(w["rows"] for w in weekend),
                             "EXCLUDED unless calendar-verified" + (f" ({len(retained)} date(s) retained)" if retained else ""),
                             f"{len(weekend)} weekend date(s) with records (budget-day Saturdays, muhurat sessions, "
                             "make-up sessions); per-date treatment in examples", weekend[:_LIST_CAP]))
    if on_holiday:
        issues.append(_issue("HOLIDAY_RECORDS", "MEDIUM", sum(h["rows"] for h in on_holiday),
                             "EXCLUDED (verified NSE holiday)", "records on a verified NSE holiday",
                             on_holiday[:_LIST_CAP]))
    unexpected_ts = fc.get("UNEXPECTED_TIMESTAMP", 0)
    if unexpected_ts:
        ex = [e for e in excluded_rows if e["reason"] == "UNEXPECTED_TIMESTAMP"]
        issues.append(_issue("UNEXPECTED_SESSION_TIMESTAMPS", "MEDIUM", unexpected_ts, "EXCLUDED",
                             "bar-open time outside the expected 09:15-15:25 5-minute grid for that date",
                             sorted({e["raw_timestamp"][:10] for e in ex})[:_LIST_CAP]))
    if internal_gaps:
        issues.append(_issue("MISSING_5M_INTERVALS", "MEDIUM", sum(g["missing_bars"] for g in internal_gaps),
                             "SESSION_EXCLUDED", f"{len(internal_gaps)} session(s) with missing bars inside the session; "
                             "never filled", internal_gaps[:_LIST_CAP]))
    for code in ("PARTIAL_SESSION", "SHORT_SESSION", "SPECIAL_SESSION"):
        if fc.get(code):
            sessions = sorted(k for k, v in rep.excluded_sessions.items() if v == code)
            issues.append(_issue(code, "MEDIUM" if code != "SPECIAL_SESSION" else "LOW", fc[code], "SESSION_EXCLUDED",
                                 {"PARTIAL_SESSION": "session starts after 09:15", "SHORT_SESSION": "session ends early",
                                  "SPECIAL_SESSION": "calendar special/muhurat session"}[code], sessions[:_LIST_CAP]))
    if missing_unverified:
        issues.append(_issue("CALENDAR_UNVERIFIED_PERIOD", "MEDIUM", sum(missing_unverified.values()),
                             "LIMITATION",
                             "weekdays without data before the verified calendar range (2024-01-01); most are "
                             "presumably NSE holidays but cannot be verified, and pre-2024 special sessions are not "
                             "identified by the calendar", dict(sorted(missing_unverified.items()))))
    if missing_verified_unexplained:
        issues.append(_issue("MISSING_TRADING_DAYS", "MEDIUM", len(missing_verified_unexplained), "LIMITATION",
                             "verified trading days with no records", missing_verified_unexplained[:_LIST_CAP]))
    if fc.get("OUTLIER_CANDLE"):
        issues.append(_issue("UNUSUAL_CANDLES", "LOW", fc["OUTLIER_CANDLE"], "RETAINED_FLAGGED",
                             "range or close-to-close move far above the dataset median (quality.py thresholds); "
                             "plausible market events, not removed"))
    if jumps:
        issues.append(_issue("INTRADAY_PRICE_JUMPS", "LOW", len(jumps), "RETAINED_FLAGGED",
                             f"consecutive-bar close move > {INTRADAY_JUMP_PCT}%",
                             sorted(jumps, key=lambda j: -abs(j["close_to_close_pct"]))[:20]))
    if gaps:
        issues.append(_issue("OVERNIGHT_GAPS", "LOW", len(gaps), "RETAINED_FLAGGED",
                             f"session open vs previous close > {OVERNIGHT_GAP_PCT}% (outcome windows never cross "
                             "sessions)", sorted(gaps, key=lambda g: -abs(g["gap_pct"]))[:20]))
    if fc.get("DATASET_BOUNDARY_INCOMPLETE"):
        issues.append(_issue("DATASET_BOUNDARY_INCOMPLETE", "LOW", fc["DATASET_BOUNDARY_INCOMPLETE"],
                             "SESSION_EXCLUDED", "first or last session of the file is incomplete"))
    if vol_pos == 0:
        issues.append(_issue("VOLUME_UNUSABLE", "LOW", vol_zero + vol_missing, "LIMITATION",
                             f"volume zero in {vol_zero} rows and missing in {vol_missing}; index data carries no "
                             "traded volume. No pattern uses volume; volume/VWAP research is unavailable"))
    if not (bad_ohlc or nonpositive or malformed or unparseable or non_numeric or empty_field or dup_ts):
        issues.append(_issue("RECORD_INTEGRITY", "INFORMATIONAL", len(body), "INFORMATIONAL",
                             "no malformed rows, missing fields, unparseable timestamps, duplicate timestamps, "
                             "zero/negative prices or impossible OHLC relationships"))
    issues.append(_issue("TIMEZONE_ASSUMPTION", "INFORMATIONAL", naive, "INTERPRETED",
                         f"{naive} naive and {aware} offset-aware timestamps; naive values are interpreted as "
                         "Asia/Kolkata bar-open times. India observes no daylight saving time, so no DST "
                         "adjustment applies"))
    issues.append(_issue("COVERAGE", "INFORMATIONAL", len(dates), "INFORMATIONAL",
                         f"{first_d} to {last_d}: {span_years:.2f} years, {len(dates)} dates with records"))
    if span_years < MIN_COVERAGE_YEARS:
        issues.append(_issue("COVERAGE_SHORT", "CRITICAL", 1, "STOP",
                             f"coverage {span_years:.2f} years < {MIN_COVERAGE_YEARS}"))

    counts = Counter(i["severity"] for i in issues)
    clean_sessions = rep.clean_session_count
    critical = counts.get("CRITICAL", 0) > 0 or clean_sessions < 250
    return {
        "audit_version": AUDIT_VERSION, "parser_version": PARSER_VERSION, "quality_check_version": QUALITY_CHECK_VERSION,
        "generated_at": generated_at,
        "dataset": {"dataset_id": info.dataset_id, "name": info.name, "version": info.version,
                    "source_id": info.source_id, "partition": info.partition, "source_path": str(p),
                    "file_name": p.name, "file_size_bytes": len(raw), "file_sha256": sha,
                    "ingested_file_sha256": info.file_sha256, "content_hash": info.content_hash,
                    "ingested_at": info.ingested_at, "encoding": encoding, "line_endings": line_endings,
                    "header": header, "timestamp_format": "YYYY-MM-DD HH:MM:SS (naive, bar open)",
                    "candle_interval": "5 minutes"},
        "coverage": {"first_timestamp": rep.first_timestamp, "last_timestamp": rep.last_timestamp,
                     "first_date": first_d.isoformat(), "last_date": last_d.isoformat(),
                     "span_years": round(span_years, 3), "dates_with_records": len(dates),
                     "approximately_ten_years": span_years >= MIN_COVERAGE_YEARS,
                     "session_first_bar_times": dict(first_times.most_common(10)),
                     "session_last_bar_times": dict(last_times.most_common(10))},
        "row_counts": {"source_rows": len(body), "valid_records": rep.valid_record_count,
                       "excluded_records": len(rep.excluded_rows),
                       "rows_in_excluded_sessions": excluded_session_rows,
                       "clean_candles_for_research": len(clean), "sessions": rep.session_count,
                       "clean_sessions": clean_sessions, "excluded_sessions": len(rep.excluded_sessions)},
        "integrity": {"sha256_matches_ingestion": sha == info.file_sha256, "duplicate_timestamps": len(dup_ts),
                      "duplicate_records": dup_records, "out_of_order": out_of_order,
                      "verified_holidays_missing_as_expected": len(missing_verified_holiday)},
        "price_statistics": {"median_bar_range_pct": round(median(ranges), 5) if ranges else None,
                             "max_bar_range_pct": round(max(ranges), 4) if ranges else None},
        "issues": issues,
        "severity_counts": {s: counts.get(s, 0) for s in SEVERITIES},
        "excluded_records": excluded_rows,
        "excluded_sessions": dict(sorted(rep.excluded_sessions.items())),
        "quality_report_hash": rep.report_hash,
        "lab_finding_counts": fc,
        "limitations": list(rep.limitations) + [
            "NSE calendar verified only from 2024-01-01; earlier holidays and special sessions are inferred from "
            "the default weekday schedule.",
            "Index candles only: no option prices, spreads, open interest or traded volume.",
        ],
        "verdict": "BLOCKED" if critical else "ANALYSIS_RELIABLE_WITH_EXCLUSIONS",
    }


__all__ = ["AUDIT_VERSION", "PARSER_VERSION", "QUALITY_CHECK_VERSION", "SEVERITIES", "audit_dataset"]
