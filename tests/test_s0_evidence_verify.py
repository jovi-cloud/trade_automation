"""Tests for scripts/s0_evidence_verify.py (G1 evidence verifier).

Most tests use in-memory records. The end-to-end test runs the probe's own capture code against a scripted feed and
writes to a temporary folder, which is deleted afterwards. The earlier-folder test reads a local run folder if present.
No network, no database, no credentials, no writes to .kite/s0.
"""
import json
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import s0_evidence_verify as v  # noqa: E402
from src.integrations.kite import s0_probe as probe  # noqa: E402
from src.market_data.session import IST  # noqa: E402

BASE = datetime(2026, 12, 14, 15, 10, 0, tzinfo=IST)
EARLIER_RUN = ROOT / ".kite" / "s0" / "run_20261214T150851+0530_market"


def rec(token, recv_s, exch_lag_s=1.0):
    recv = BASE + timedelta(seconds=recv_s)
    return {"instrument_token": token, "received_at": recv.isoformat(),
            "exchange_timestamp_ist": (recv - timedelta(seconds=exch_lag_s)).isoformat()}


def at(s):
    return BASE + timedelta(seconds=s)


class SilenceFixtureTests(unittest.TestCase):
    def analyse(self, records, tokens, end_s):
        return v.analyse_freshness(records, tokens, at(end_s))

    def test_regular_cadence_has_no_silence_intervals(self):
        out = self.analyse([rec(1, s) for s in range(0, 51, 5)], [1], 60)
        b = out["B_packet_silence"]
        self.assertEqual(b["total_packet_silence_intervals"], 0)
        self.assertEqual(b["per_contract"][1]["max_inter_packet_gap_s"], 5.0)
        self.assertEqual(b["contracts_with_silence_over_limit"], 0)

    def test_single_gap_over_limit_gives_one_interval_with_bounds(self):
        out = self.analyse([rec(1, 0), rec(1, 20), rec(1, 25)], [1], 30)
        b = out["B_packet_silence"]
        self.assertEqual(b["total_packet_silence_intervals"], 1)
        self.assertEqual(b["inter_packet_silence_intervals"], 1)
        self.assertEqual(b["first_affected"], at(15).isoformat())
        self.assertEqual(b["last_affected"], at(20).isoformat())
        self.assertEqual(b["total_packet_silence_seconds"], 5.0)
        self.assertEqual(b["contracts_with_silence_over_limit"], 1)

    def test_gap_exactly_at_limit_is_not_silence(self):
        out = self.analyse([rec(1, 0), rec(1, 15)], [1], 16)
        self.assertEqual(out["B_packet_silence"]["total_packet_silence_intervals"], 0)

    def test_equal_batch_timestamps_are_expected_and_give_zero_gaps(self):
        out = self.analyse([rec(1, 0), rec(1, 0), rec(1, 0), rec(1, 5)], [1], 6)
        b = out["B_packet_silence"]
        self.assertEqual(b["per_contract"][1]["max_inter_packet_gap_s"], 5.0)
        self.assertEqual(b["total_packet_silence_intervals"], 0)

    def test_trailing_interval_runs_to_assessment_time_and_is_labelled(self):
        out = self.analyse([rec(1, 0), rec(1, 2)], [1], 30)
        b = out["B_packet_silence"]
        self.assertEqual(b["inter_packet_silence_intervals"], 0)
        self.assertEqual(b["trailing_silence_intervals"], 1)
        self.assertEqual(b["contracts_with_trailing_silence_over_limit"], 1)
        self.assertEqual(b["first_affected"], at(17).isoformat())
        self.assertEqual(b["last_affected"], at(30).isoformat())
        self.assertEqual(b["total_packet_silence_seconds"], 13.0)

    def test_contract_with_no_packets_is_listed(self):
        out = self.analyse([rec(1, 0)], [1, 2], 5)
        b = out["B_packet_silence"]
        self.assertEqual(b["contracts_without_packets"], [2])
        self.assertEqual(b["per_contract"][2], {"packets": 0})
        self.assertEqual(out["A_end_of_run"]["per_contract"][2], {"status": "NO_PACKETS"})

    def test_multiple_gaps_accumulate_and_bound_the_affected_window(self):
        out = self.analyse([rec(1, 0), rec(1, 20), rec(1, 50)], [1], 55)
        b = out["B_packet_silence"]
        self.assertEqual(b["inter_packet_silence_intervals"], 2)
        self.assertEqual(b["total_packet_silence_seconds"], 20.0)  # 5 + 15
        self.assertEqual(b["first_affected"], at(15).isoformat())
        self.assertEqual(b["last_affected"], at(50).isoformat())
        self.assertEqual(b["contracts_with_silence_over_limit"], 1)

    def test_gaps_are_counted_per_contract_not_across_contracts(self):
        recs = [rec(1, 0), rec(2, 1), rec(1, 10), rec(2, 11), rec(1, 20), rec(2, 21)]
        out = self.analyse(recs, [1, 2], 22)
        self.assertEqual(out["B_packet_silence"]["total_packet_silence_intervals"], 0)

    def test_end_of_run_staleness_uses_exchange_and_receipt_age(self):
        out = self.analyse([rec(1, 40, exch_lag_s=1), rec(2, 40, exch_lag_s=20)], [1, 2], 45)
        a = out["A_end_of_run"]
        self.assertFalse(a["per_contract"][1]["stale_at_end"])
        self.assertTrue(a["per_contract"][2]["stale_at_end"])  # exchange age 25 s at run end
        self.assertEqual(a["contracts_stale_at_end"], [2])

    def test_end_of_run_ignores_earlier_packets_of_same_token(self):
        out = self.analyse([rec(1, 0, exch_lag_s=1), rec(1, 40, exch_lag_s=1)], [1], 45)
        self.assertFalse(out["A_end_of_run"]["per_contract"][1]["stale_at_end"])

    def test_non_monotonic_receipt_pair_is_counted_not_added_as_negative_gap(self):
        out = self.analyse([rec(1, 10), rec(1, 5)], [1], 12)
        b = out["B_packet_silence"]
        self.assertEqual(b["non_monotonic_receipt_pairs"], 1)
        self.assertIsNone(b["per_contract"][1]["max_inter_packet_gap_s"])
        self.assertEqual(b["total_packet_silence_intervals"], 0)

    def test_missing_receipt_time_is_unavailable_not_guessed(self):
        legacy = {"instrument_token": 1, "exchange_timestamp_ist": at(0).isoformat()}
        out = self.analyse([legacy], [1], 10)
        self.assertEqual(out["status"], "UNAVAILABLE")
        self.assertIn("Fails closed", out["reason"])

    def test_naive_receipt_time_is_unavailable(self):
        naive = {"instrument_token": 1, "received_at": "2026-12-14T15:10:05",
                 "exchange_timestamp_ist": at(0).isoformat()}
        self.assertEqual(self.analyse([naive], [1], 10)["status"], "UNAVAILABLE")

    def test_view_c_is_never_claimed_from_silence_evidence(self):
        out = self.analyse([rec(1, 0), rec(1, 40)], [1], 45)
        self.assertEqual(out["C_continuous_stale_transitions"]["status"], "NOT EVIDENCED")
        self.assertIn("packet-silence", out["B_packet_silence"]["limitation"])
        self.assertIn("does not confirm a stale quote", out["B_packet_silence"]["limitation"])

    def test_views_are_reported_separately(self):
        out = self.analyse([rec(1, 0), rec(1, 40)], [1], 45)
        self.assertEqual(set(out) - {"status", "reference"},
                         {"A_end_of_run", "B_packet_silence", "C_continuous_stale_transitions"})

    def test_no_stale_interval_terminology_in_section_b(self):
        out = self.analyse([rec(1, 0), rec(1, 40)], [1], 45)
        b = out["B_packet_silence"]
        text = json.dumps(b).lower()
        self.assertNotIn("stale_interval", text)
        self.assertNotIn("total_stale", text)
        self.assertNotIn("stale interval", text)

    def test_empty_token_list_fails_closed(self):
        self.assertEqual(self.analyse([rec(1, 0)], [], 5)["status"], "UNAVAILABLE")

    def test_packet_outside_subscribed_list_fails_closed(self):
        out = self.analyse([rec(1, 0), rec(9, 1)], [1], 5)
        self.assertEqual(out["status"], "UNAVAILABLE")
        self.assertIn("outside the subscribed option list", out["reason"])

    def test_index_packets_are_not_counted_as_unlisted(self):
        self.assertEqual(self.analyse([rec(256265, 0), rec(1, 1)], [1], 5)["status"], "OK")


class EndToEndProbeFixtureTests(unittest.TestCase):
    """The probe's real capture code, fed by a scripted ticker, into a temporary folder that is deleted afterwards."""

    def test_probe_output_reproduces_scripted_silence_exactly(self):
        import tests.test_s0_probe as T  # fixtures only
        from datetime import timedelta as td
        rows = T.full_chain()
        sel = T.selection_for(rows)
        index = T.raw_quote(256265, 0, 0, depth=False, oi=None, last_price=float(T.ANCHOR))
        early = (T.NOW - td(seconds=2)).replace(tzinfo=None)
        late = (T.NOW + td(seconds=24)).replace(tzinfo=None)
        batch1 = [T.raw_quote(c.instrument_token, 10.0, 10.5, ts=early) for c in sel.selected]
        batch2 = [T.raw_quote(c.instrument_token, 10.0, 10.5, ts=late) for c in sel.selected]
        times = [T.NOW, T.NOW + td(seconds=1), T.NOW + td(seconds=25), T.NOW + td(seconds=30)]

        def clock():
            return times.pop(0) if len(times) > 1 else times[0]

        stop = threading.Event()
        stop.set()
        root = Path(tempfile.mkdtemp(prefix="s0_g1_fixture_"))
        try:
            result = probe.run_market(
                rows=rows, now=T.NOW, index_token=256265, access_token=T.ACCESS_TOKEN, api_key="KEY", minutes=0.01,
                ticker_factory=lambda k, t: T.FakeTicker(batches=[[index], batch1, batch2]),
                clock=clock, stop_event=stop, root=root, secrets=(T.API_SECRET, T.ACCESS_TOKEN),
                host_offset_seconds=19800, index_wait_seconds=0.2)
            lines, analysis = v.run_checks(str(result["run_dir"]))
            self.assertTrue(all(line.startswith(("PASS", "INFO")) for line in lines), lines)
            b = analysis["B_packet_silence"]
            self.assertEqual(b["contracts_with_silence_over_limit"], 42)
            self.assertEqual(b["inter_packet_silence_intervals"], 42)
            self.assertEqual(b["trailing_silence_intervals"], 0)
            self.assertEqual(b["total_packet_silence_seconds"], 378.0)
            self.assertEqual(b["first_affected"], (T.NOW + td(seconds=16)).isoformat())
            self.assertEqual(b["last_affected"], (T.NOW + td(seconds=25)).isoformat())
            self.assertEqual(analysis["A_end_of_run"]["contracts_stale_at_end"], [])
        finally:
            shutil.rmtree(root, ignore_errors=True)
        self.assertFalse(root.exists())


class EarlierEvidenceTests(unittest.TestCase):
    @unittest.skipUnless(EARLIER_RUN.exists(), "local 10-minute run folder not present")
    def test_earlier_run_is_unavailable_and_read_only(self):
        records = [json.loads(x) for x in (EARLIER_RUN / "s0_packets.jsonl").read_text(encoding="utf-8").splitlines()
                   if x.strip()]
        tokens = sorted({r["instrument_token"] for r in records if r["instrument_token"] != 256265})
        out = v.analyse_freshness(records, tokens, at(0))
        self.assertEqual(out["status"], "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
