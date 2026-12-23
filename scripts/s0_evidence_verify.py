"""Read-only verifier for one L12.2 S0 market run folder (G1 evidence).

Reads files only. No network, no database, no writes. Prints a report to the console and nothing else.

Three freshness views are kept in separate report sections and are never merged:

  A. End-of-run freshness: each contract's latest packet, measured at the run-end assessment time against the
     15-second exchange-age and receipt-age rule that the probe's S0-9 uses.
  B. Packet-silence analysis: receipt-time gaps between consecutive packets for each contract. A gap over 15 seconds
     is a PACKET-SILENCE interval. It shows missing packet activity. It does NOT confirm a stale quote state, because a
     quote that did not change may send no packet.
  C. Continuously monitored stale-state transitions: NOT EVIDENCED. The probe records none. B is never presented as
     evidence of C.

Usage (from the repo root):  ./.venv/Scripts/python.exe -B scripts/s0_evidence_verify.py .kite/s0/run_<STAMP>_market
"""
import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.integrations.kite import s0_probe as p  # noqa: E402
from src.market_data.session import IST  # noqa: E402

INDEX_TOKEN = 256265
IST_OFFSET = timedelta(hours=5, minutes=30)
MAX_AGE = float(p.MAX_QUOTE_AGE_SECONDS)
EXPECTED_FILES = {"nfo_master_rejections.csv", "nifty_option_contracts.csv", "s0_book_rejections.jsonl",
                  "s0_index_ticks.jsonl", "s0_packets.jsonl", "s0_quote_assessment.json",
                  "s0_subscribe.json", "s0_summary.json"}
SILENCE_LIMITATION = (
    "A packet-silence interval is a period with no packet for that contract. It shows missing packet activity. It "
    "does not confirm a stale quote, because a quote that did not change may send no packet. Receipt times are "
    "callback-batch arrival times. The interval before the first packet is not measured, because the run start is not "
    "saved. A trailing interval is measured only up to the assessment time."
)
C_REASON = ("The probe records no continuously monitored stale-state transitions. Section B shows packet silence "
            "only. It does not establish that any quote was stale at any moment.")


def _aware(value):
    """Timezone-aware ISO timestamp, or None. Naive or missing values are rejected, never guessed."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _token(record):
    try:
        return int(record.get("instrument_token"))
    except (TypeError, ValueError):
        return None


def analyse_freshness(records, option_tokens, assessment_time, max_age=MAX_AGE):
    """Sections A and B from saved packet records. Pure: no I/O. UNAVAILABLE when evidence cannot support the analysis."""
    wanted = sorted({int(t) for t in option_tokens})
    if not wanted:
        return {"status": "UNAVAILABLE",
                "reason": "no option token list in the run; nothing can be analysed (fails closed)"}
    unlisted = [n for n, r in enumerate(records, 1) if _token(r) not in (None, INDEX_TOKEN) and _token(r) not in wanted]
    if unlisted:
        return {"status": "UNAVAILABLE",
                "reason": (f"{len(unlisted)} packet(s) for tokens outside the subscribed option list; "
                           f"first at line {unlisted[0]}. Fails closed.")}
    arrivals = {t: [] for t in wanted}   # (file line, receipt time) in file order = arrival order
    latest = {}
    missing_receipt = []
    for line_no, rec in enumerate(records, start=1):
        token = _token(rec)
        if token not in arrivals:
            continue
        received = _aware(rec.get("received_at"))
        if received is None:
            missing_receipt.append(line_no)
            continue
        arrivals[token].append((line_no, received))
        latest[token] = rec
    if missing_receipt:
        return {"status": "UNAVAILABLE",
                "reason": (f"{len(missing_receipt)} option record(s) lack a timezone-aware received_at; "
                           f"first at line {missing_receipt[0]}. Fails closed, nothing is guessed.")}

    # A. End-of-run freshness, using the probe's S0-9 rule
    per_end = {}
    for token in wanted:
        if not arrivals[token]:
            per_end[token] = {"status": "NO_PACKETS"}
            continue
        exchange = _aware(latest[token].get("exchange_timestamp_ist"))
        receipt = arrivals[token][-1][1]
        exch_age = (assessment_time - exchange).total_seconds() if exchange else None
        recv_age = (assessment_time - receipt).total_seconds()
        stale = exch_age is None or exch_age > max_age or recv_age > max_age
        per_end[token] = {"latest_exchange_age_s": None if exch_age is None else round(exch_age, 3),
                          "latest_receipt_age_s": round(recv_age, 3), "stale_at_end": stale}
    stale_at_end = [t for t, v in per_end.items() if v.get("stale_at_end")]

    # B. Packet-silence intervals from receipt-time gaps
    per_gap = {}
    intervals = []
    non_monotonic = 0
    for token in wanted:
        seq = arrivals[token]
        if not seq:
            per_gap[token] = {"packets": 0}
            continue
        gaps = []
        for (_, r1), (_, r2) in zip(seq, seq[1:]):
            gap = (r2 - r1).total_seconds()
            if gap < 0:
                non_monotonic += 1  # receipt times must not move backwards in file order
                continue
            gaps.append(gap)
            if gap > max_age:
                intervals.append({"token": token, "kind": "inter_packet_silence",
                                  "start": (r1 + timedelta(seconds=max_age)).isoformat(),
                                  "end": r2.isoformat(), "duration_s": round(gap - max_age, 3)})
        trailing = (assessment_time - seq[-1][1]).total_seconds()
        if trailing > max_age:
            intervals.append({"token": token, "kind": "trailing_silence",
                              "start": (seq[-1][1] + timedelta(seconds=max_age)).isoformat(),
                              "end": assessment_time.isoformat(), "duration_s": round(trailing - max_age, 3)})
        per_gap[token] = {"packets": len(seq),
                          "max_inter_packet_gap_s": round(max(gaps), 3) if gaps else None,
                          "silence_gaps_over_limit": sum(1 for g in gaps if g > max_age),
                          "trailing_gap_s": round(trailing, 3)}
    inter = [i for i in intervals if i["kind"] == "inter_packet_silence"]
    trailing_iv = [i for i in intervals if i["kind"] == "trailing_silence"]
    starts = [datetime.fromisoformat(i["start"]) for i in intervals]
    ends = [datetime.fromisoformat(i["end"]) for i in intervals]
    return {
        "status": "OK",
        "reference": {"assessment_time": assessment_time.isoformat(), "max_age_s": max_age,
                      "receipt_resolution": "callback-batch arrival time; equal timestamps within a batch are expected"},
        "A_end_of_run": {"per_contract": per_end, "contracts_stale_at_end": stale_at_end},
        "B_packet_silence": {
            "per_contract": per_gap,
            "contracts_with_silence_over_limit": len({i["token"] for i in inter}),
            "contracts_with_trailing_silence_over_limit": len({i["token"] for i in trailing_iv}),
            "total_packet_silence_intervals": len(intervals),
            "inter_packet_silence_intervals": len(inter),
            "trailing_silence_intervals": len(trailing_iv),
            "total_packet_silence_seconds": round(sum(i["duration_s"] for i in intervals), 3),
            "first_affected": min(starts).isoformat() if starts else None,
            "last_affected": max(ends).isoformat() if ends else None,
            "contracts_without_packets": [t for t in wanted if not arrivals[t]],
            "non_monotonic_receipt_pairs": non_monotonic,
            "limitation": SILENCE_LIMITATION,
            "intervals": intervals,
        },
        "C_continuous_stale_transitions": {"status": "NOT EVIDENCED", "reason": C_REASON},
    }


def run_checks(run):
    """Read a run folder and return (check lines, analysis). Read-only."""
    def J(name):
        with open(os.path.join(run, name), encoding="utf-8") as h:
            return json.load(h)

    def L(name):
        with open(os.path.join(run, name), encoding="utf-8") as h:
            return [json.loads(x) for x in h if x.strip()]

    pk = L("s0_packets.jsonl")
    ticks = L("s0_index_ticks.jsonl")
    sub = J("s0_subscribe.json")
    sm = J("s0_summary.json")
    qa = J("s0_quote_assessment.json") if os.path.exists(os.path.join(run, "s0_quote_assessment.json")) else None
    opt = [r for r in pk if _token(r) != INDEX_TOKEN]
    res = []

    def ck(name, ok, detail=""):
        res.append(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}".rstrip())

    ck("every packet has tz-aware received_at (+05:30)",
       all(_aware(r.get("received_at")) and _aware(r["received_at"]).utcoffset() == IST_OFFSET for r in pk),
       f"{sum(1 for r in pk if r.get('received_at'))}/{len(pk)} carry received_at")
    ck("every packet has exchange_timestamp_ist", all(r.get("exchange_timestamp_ist") for r in pk))
    ck("exchange_timestamp_ist equals raw exchange time, IST-tagged",
       all(bool(r.get("exchange_timestamp_ist")) and datetime.fromisoformat(r["exchange_timestamp"]).replace(tzinfo=IST)
           == datetime.fromisoformat(r["exchange_timestamp_ist"]) for r in pk))
    ck("summary counts match files",
       sm["counts"]["packets_total"] == len(pk) and sm["counts"]["option_packets"] == len(opt)
       and sm["counts"]["index_ticks"] == len(ticks), f"packets {len(pk)}, options {len(opt)}, ticks {len(ticks)}")
    ck("shutdown clean", sub["stopped_cleanly"] and sub["closed_event_seen"]
       and bool(sub["close_events"]) and sub["close_events"][0]["code"] == 1000)
    ck("evidence files exactly as expected", set(os.listdir(run)) == EXPECTED_FILES)

    calls = {c["label"]: c for c in sub["subscribe_calls"]}
    ck("index token list == [256265]", calls["index"].get("token_list") == [INDEX_TOKEN])
    opt_tokens = sorted(calls["options"].get("token_list", []))
    observed = sorted({_token(r) for r in opt})
    ck("option token list has 42 and equals observed option packets",
       len(opt_tokens) == 42 and calls["options"].get("tokens") == 42 and opt_tokens == observed)

    first = next((t for t in ticks if t["verdict"] == "VALID"), None)
    if first is None:
        ck("first VALID index tick present", False)
    else:
        atm = round(first["last_price"] / 50) * 50
        window = {atm + 50 * i for i in range(-10, 11)}
        with open(os.path.join(run, "nifty_option_contracts.csv"), encoding="utf-8") as h:
            cands = [r for r in csv.DictReader(h)
                     if float(r["strike"]) in window and int(r["instrument_token"]) in set(opt_tokens)]
        ck("option tokens == CE+PE of ATM+-10 window, single expiry",
           {int(r["instrument_token"]) for r in cands} == set(opt_tokens) and len({r["expiry"] for r in cands}) == 1,
           f"ATM {atm} from first VALID tick {first['last_price']}")

    if qa is None:
        ck("quote assessment file present", False, "absent: run predates G1 fields")
        analysis = analyse_freshness(pk, opt_tokens, datetime.now(IST))  # reports UNAVAILABLE for legacy records
    else:
        A = datetime.fromisoformat(qa["assessment_time"])
        dec = p.reproduce_quote_decisions(pk, opt_tokens, A, p.MAX_QUOTE_AGE_SECONDS)
        ck("probe verdicts reproduced from files", bool(qa["probe_verdicts_reproduced"]) and not qa["mismatched_tokens"])
        ck("reproduced verdicts == saved decisions",
           all(dec[int(t)]["verdict"] == d["verdict"] for t, d in qa["decisions"].items()))
        latest_line = {}
        for n, r in enumerate(pk, 1):
            latest_line[_token(r)] = n
        ck("latest packet per token is the one used",
           all(qa["decisions"][str(t)]["packet_line"] == latest_line[t] for t in opt_tokens))
        hand_ok = True
        for t in opt_tokens:
            r = [x for x in opt if _token(x) == t][-1]
            ea = (A - datetime.fromisoformat(r["exchange_timestamp_ist"])).total_seconds()
            ra = (A - datetime.fromisoformat(r["received_at"])).total_seconds()
            d = qa["decisions"][str(t)]
            hand_ok &= abs(d["exchange_age_seconds"] - ea) < 0.001 and abs(d["receipt_age_seconds"] - ra) < 0.001
        ck("quote ages recomputed by hand match saved ages (<1 ms)", hand_ok)
        last_receipt = max(_aware(r["received_at"]) for r in pk if _aware(r.get("received_at")))
        ck("assessment time is at or after the last receipt", A >= last_receipt)
        res.append("INFO  decision counts: " + str(dict(Counter(str(d["verdict"]) for d in qa["decisions"].values()))))
        analysis = analyse_freshness(pk, opt_tokens, A)
    return res, analysis


def summary_lines(analysis):
    if analysis["status"] != "OK":
        return [f"UNAVAILABLE  freshness analysis: {analysis['reason']}"]
    a = analysis["A_end_of_run"]
    b = analysis["B_packet_silence"]
    return [
        "SECTION A  end-of-run freshness",
        f"  contracts stale at {analysis['reference']['assessment_time']}: {len(a['contracts_stale_at_end'])} "
        f"{a['contracts_stale_at_end'] or ''}".rstrip(),
        "SECTION B  packet-silence analysis (missing packet activity; not confirmed stale quotes)",
        f"  contracts with a silence over {analysis['reference']['max_age_s']:g} s: {b['contracts_with_silence_over_limit']}",
        f"  packet-silence intervals: {b['total_packet_silence_intervals']} "
        f"({b['inter_packet_silence_intervals']} inter-packet, {b['trailing_silence_intervals']} trailing), "
        f"total {b['total_packet_silence_seconds']} s",
        f"  first affected: {b['first_affected']}; last affected: {b['last_affected']}",
        f"  contracts with no received packets: {b['contracts_without_packets'] or 'none'}",
        f"  non-monotonic receipt pairs: {b['non_monotonic_receipt_pairs']}",
        "SECTION C  continuously monitored stale-state transitions",
        f"  {analysis['C_continuous_stale_transitions']['status']}",
    ]


def main(argv):
    if len(argv) != 2:
        print("usage: s0_evidence_verify.py <run folder>")
        return 2
    lines, analysis = run_checks(argv[1])
    print("\n".join(lines))
    print("\n".join(summary_lines(analysis)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
