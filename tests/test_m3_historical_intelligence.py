"""M3 Historical Intelligence Lab tests.

All data here is SYNTHETIC_TEST_FIXTURE data written to temporary directories.
The original historical CSV is never opened, read, hashed or copied.
"""

from __future__ import annotations

import builtins
import csv
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.historical_intelligence import analytics as an
from src.historical_intelligence.experiments import (
    ENTRY_RULES,
    NET_UNAVAILABLE,
    SPLIT_IS_OOS,
    SPLIT_WALK_FORWARD,
    ExperimentSpec,
    reproducibility_hash,
    simulate,
    statistics,
)
from src.historical_intelligence.fixtures import FixtureDefects, FixtureSpec, generate_fixture
from src.historical_intelligence.ingestion import DatasetIngestionService
from src.historical_intelligence.journal import JournalConflictError, ResearchJournal
from src.historical_intelligence.models import (
    IST,
    PARTITION_GENUINE,
    PARTITION_SYNTHETIC,
    PERM_AUTHORISED,
    REQUIRED_INGESTION_USES,
    SYNTHETIC_LABEL,
    Candle,
    HistoricalLabError,
    LabStorageError,
    PermissionRecord,
    RawRecord,
)
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission
from src.historical_intelligence.quality import assess_quality
from src.historical_intelligence.query import chart_series, resample
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService
from src.historical_intelligence.store import HistoricalLabStore
from src.historical_intelligence.timeutil import load_calendar, parse_ist
from src.market_data.calendar import CalendarEntry, NseMarketCalendar

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "src" / "historical_intelligence"
TEST_SOURCE = "TEST_ONLY_AUTHORISED_SOURCE"


def _tmp_service(tmp: str) -> HistoricalIntelligenceService:
    return HistoricalIntelligenceService(Path(tmp) / "lab.sqlite")


def _candle(ts: datetime, o: float, h: float, lo: float, c: float) -> Candle:
    return Candle(ts, o, h, lo, c, 0.0)


class PermissionGateTests(unittest.TestCase):
    def test_csv_source_blocked_by_default_with_reasons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = _tmp_service(tmp)
            status = svc.dataset_status()
            self.assertFalse(status.genuine_available)
            self.assertEqual(status.csv_source_id, HISTORICAL_CSV_SOURCE_ID)
            self.assertNotEqual(status.csv_permission_status, PERM_AUTHORISED)
            self.assertEqual(set(status.csv_missing_uses), set(REQUIRED_INGESTION_USES))
            self.assertIn("BLOCKED", status.blocker)
            self.assertIn("has not been read", status.blocker)

    def test_blocked_ingestion_never_opens_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = _tmp_service(tmp)
            fake = Path(tmp) / "nifty_like.csv"
            fake.write_text("date,open,high,low,close,volume\n", encoding="utf-8")
            guard = mock.Mock(side_effect=AssertionError("file must not be opened"))
            with mock.patch.object(builtins, "open", guard), mock.patch.object(io, "open", guard), \
                    mock.patch.object(Path, "open", guard), mock.patch.object(Path, "read_bytes", guard):
                res = svc.ingest_csv(fake, name="NIFTY-5M")
            self.assertEqual(res.status, "PERMISSION_BLOCKED")
            self.assertIsNone(res.dataset)
            guard.assert_not_called()
            self.assertEqual(svc.store.datasets(), ())
            self.assertEqual(svc.store.table_counts()["raw_records"], 0)

    def test_unregistered_and_partial_grants_fail_closed(self) -> None:
        self.assertFalse(evaluate_permission(None, "X").allowed)
        rec = PermissionRecord("X", PERM_AUTHORISED, ("READ",), "doc", "2026-01-01")
        d = evaluate_permission(rec, "X")
        self.assertFalse(d.allowed)
        self.assertTrue(d.missing_uses)

    def test_authorised_ingestion_records_full_provenance_and_versions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = _tmp_service(tmp)
            svc.store.record_permission(PermissionRecord(TEST_SOURCE, PERM_AUTHORISED, REQUIRED_INGESTION_USES,
                                                         "unit-test evidence", svc.store.now_iso()))
            path = Path(tmp) / "authorised.csv"
            rows = generate_fixture(FixtureSpec(plan=((2, 0.1, 1.0),)))
            with path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "open", "high", "low", "close", "volume"])
                for r in rows:
                    w.writerow([r.raw_timestamp, r.open_raw, r.high_raw, r.low_raw, r.close_raw, r.volume_raw])
            first = svc.ingest_csv(path, name="TEST-AUTH", source_id=TEST_SOURCE)
            self.assertEqual(first.status, "INGESTED")
            info = first.dataset
            self.assertEqual((info.version, info.partition, info.source_id), (1, PARTITION_GENUINE, TEST_SOURCE))
            self.assertEqual(len(info.file_sha256), 64)
            self.assertEqual(info.file_size, path.stat().st_size)
            self.assertEqual(info.permission_snapshot["status"], PERM_AUTHORISED)
            self.assertTrue(info.ingested_at)
            self.assertEqual(info.row_count, len(rows))
            second = svc.ingest_csv(path, name="TEST-AUTH", source_id=TEST_SOURCE)
            self.assertEqual(second.dataset.version, 2)
            self.assertEqual(second.dataset.content_hash, info.content_hash)
            self.assertEqual(len(svc.store.datasets()), 2)

    def test_m25_register_is_the_permission_source(self) -> None:
        from src.research_datasets.permissions import DEFAULT_SOURCES

        m25 = {s.source_id: p for s, p in DEFAULT_SOURCES}[HISTORICAL_CSV_SOURCE_ID]
        with tempfile.TemporaryDirectory() as tmp:
            latest = HistoricalLabStore(Path(tmp) / "x.sqlite").latest_permission(HISTORICAL_CSV_SOURCE_ID)
        self.assertEqual(latest.status, m25.permission_status)
        self.assertEqual(latest.granted_uses, tuple(sorted(u for u, ok in m25.grants.items() if ok)))


class StoreTests(unittest.TestCase):
    def test_tables_are_append_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = _tmp_service(tmp)
            info = svc.ensure_engineering_fixture()
            svc.journal.create(title="t")
            svc.run_experiment(info.dataset_id, ExperimentSpec("t", "h", "BREAKOUT"))
            svc.assess(info.dataset_id)
            con = sqlite3.connect(svc.store.db_path)
            try:
                for sql in ("UPDATE raw_records SET close_raw='1' WHERE row_no=1",
                            "DELETE FROM raw_records WHERE row_no=1",
                            "UPDATE datasets SET name='x'", "DELETE FROM permissions",
                            "DELETE FROM journal_revisions", "UPDATE journal_revisions SET payload_json='{}'",
                            "UPDATE experiments SET title='x'", "DELETE FROM experiments",
                            "DELETE FROM quality_reports", "UPDATE permissions SET status='AUTHORISED'"):
                    with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                        con.execute(sql)
                self.assertEqual(con.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            finally:
                con.close()
            with self.assertRaises(Exception):
                svc.store.save_dataset(info, svc.store.raw_records(info.dataset_id))

    def test_synthetic_naming_and_label_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = _tmp_service(tmp)
            with self.assertRaises(HistoricalLabError):
                svc.ingestion.ingest_synthetic(generate_fixture(), name="NIFTY", generator={})
            info = svc.ensure_engineering_fixture()
            self.assertEqual(info.partition, PARTITION_SYNTHETIC)
            self.assertEqual(info.label, SYNTHETIC_LABEL)
            self.assertTrue(info.is_synthetic)
            self.assertIsNone(info.file_sha256)
            self.assertEqual(svc.ensure_engineering_fixture().dataset_id, info.dataset_id)

    def test_permission_record_requires_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = HistoricalLabStore(Path(tmp) / "x.sqlite")
            with self.assertRaises(LabStorageError):
                store.record_permission(PermissionRecord("S", PERM_AUTHORISED, (), "  ", store.now_iso()))

    def test_default_db_is_isolated_from_live_databases(self) -> None:
        self.assertEqual(DEFAULT_DB_PATH.parent.name, "historical_intelligence")
        self.assertNotIn(DEFAULT_DB_PATH.name, {"paper_session.sqlite", "compliance_audit.sqlite"})


class TimeAndCalendarTests(unittest.TestCase):
    def test_parse_ist(self) -> None:
        self.assertEqual(parse_ist("2026-03-02 09:15:00"), datetime(2026, 3, 2, 9, 15, tzinfo=IST))
        self.assertEqual(parse_ist("2026-03-02T03:45:00+00:00"), datetime(2026, 3, 2, 9, 15, tzinfo=IST))
        self.assertEqual(parse_ist("02-03-2026 09:20"), datetime(2026, 3, 2, 9, 20, tzinfo=IST))
        self.assertIsNone(parse_ist("not a time"))
        self.assertIsNone(parse_ist(""))


class QualityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.svc = _tmp_service(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assess(self, records, name="SYN-Q", calendar=None):
        info = self.svc.ingestion.ingest_synthetic(records, name=name, generator={"t": name}).dataset
        return info, assess_quality(info, self.svc.store.raw_records(info.dataset_id), calendar or self.svc.calendar)

    def test_clean_fixture(self) -> None:
        _, qa = self._assess(generate_fixture())
        r = qa.report
        self.assertEqual(dict(r.finding_counts), {"VOLUME_ALL_ZERO": 1})
        self.assertEqual(r.record_count, r.valid_record_count)
        self.assertEqual(r.session_count, r.clean_session_count)
        self.assertTrue(r.purposes["VOLUME_AND_VWAP"].startswith("REJECTED"))
        self.assertTrue(all(c.volume == 0.0 for c in qa.clean_candles))

    def test_every_defect_detected_excluded_and_never_repaired(self) -> None:
        defects = FixtureDefects(**{k: True for k in FixtureDefects.__dataclass_fields__})
        raw = generate_fixture(FixtureSpec(defects=defects))
        info, qa = self._assess(raw, name="SYN-DEFECTS")
        r = qa.report
        for code in ("DUPLICATE_TIMESTAMP_IDENTICAL", "DUPLICATE_TIMESTAMP_CONFLICTING", "INVALID_OHLC_RELATIONSHIP",
                     "MISSING_OHLC_VALUE", "NON_MONOTONIC_TIMESTAMP", "OUTLIER_CANDLE", "MISSING_INTERVALS",
                     "SHORT_SESSION", "UNEXPECTED_TIMESTAMP", "UNEXPECTED_TRADING_DATE", "VOLUME_ALL_ZERO"):
            self.assertIn(code, r.finding_counts, code)
        self.assertNotIn("PARTIAL_SESSION", r.finding_counts)
        self.assertEqual(set(r.excluded_rows.values()) - {
            "DUPLICATE_TIMESTAMP_IDENTICAL", "DUPLICATE_TIMESTAMP_CONFLICTING", "INVALID_OHLC_RELATIONSHIP",
            "MISSING_OHLC_VALUE", "UNEXPECTED_TIMESTAMP", "UNEXPECTED_TRADING_DATE"}, set())
        self.assertIn("SHORT_SESSION", r.excluded_sessions.values())
        excluded = set(r.excluded_sessions)
        self.assertFalse(any(c.session_date.isoformat() in excluded for c in qa.clean_candles))
        self.assertLess(r.valid_record_count, r.record_count)          # nothing filled
        stored = self.svc.store.raw_records(info.dataset_id)
        self.assertEqual(list(stored), list(raw))                       # source preserved exactly
        ts = [c.timestamp for c in qa.valid_candles]
        self.assertEqual(ts, sorted(set(ts)))

    def test_partial_session_and_boundary(self) -> None:
        raw = generate_fixture()
        trimmed = [r for r in raw[5:]]                                   # first session starts late
        _, qa = self._assess([replace(r, row_no=i + 1) for i, r in enumerate(trimmed)], name="SYN-PARTIAL")
        self.assertIn("PARTIAL_SESSION", qa.report.finding_counts)
        self.assertIn("DATASET_BOUNDARY_INCOMPLETE", qa.report.finding_counts)

    def test_special_session_uses_calendar_not_75_bars(self) -> None:
        day = date(2026, 11, 8)                                          # a Sunday, made a special session
        cal = NseMarketCalendar(entries=[CalendarEntry(day, "SPECIAL", time(18, 0), time(19, 15), "unit test")],
                                verified_date_ranges=[("2026-01-01", "2026-12-31")])
        bars = cal.expected_bar_times(day, "5m")
        self.assertEqual(len(bars), 15)
        rows = [RawRecord(i + 1, t.strftime("%Y-%m-%d %H:%M:%S"), "1000", "1001", "999", "1000.5", "0")
                for i, t in enumerate(bars)]
        _, qa = self._assess(rows, name="SYN-SPECIAL", calendar=cal)
        self.assertIn("SPECIAL_SESSION", qa.report.finding_counts)
        self.assertNotIn("SHORT_SESSION", qa.report.finding_counts)
        _, qa2 = self._assess(rows[:-3], name="SYN-SPECIAL-SHORT", calendar=cal)
        short = [f for f in qa2.report.findings if f.code == "SHORT_SESSION"]
        self.assertEqual(len(short), 1)
        self.assertIn("3 expected bar(s)", short[0].detail)

    def test_report_hash_deterministic_and_persisted_once(self) -> None:
        info = self.svc.ensure_engineering_fixture()
        h1 = self.svc.assess(info.dataset_id).report.report_hash
        other = HistoricalIntelligenceService(store=self.svc.store)
        self.assertEqual(other.assess(info.dataset_id).report.report_hash, h1)
        self.assertEqual(len(self.svc.store.quality_reports(info.dataset_id)), 1)


class QueryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cal = load_calendar()
        info = None
        raw = generate_fixture()
        self.candles = [Candle(parse_ist(r.raw_timestamp), float(r.open_raw), float(r.high_raw), float(r.low_raw),
                               float(r.close_raw), 0.0) for r in raw]
        del info

    def test_resample_within_sessions(self) -> None:
        sessions = len({c.session_date for c in self.candles})
        m15 = resample(self.candles, "15m")
        self.assertEqual(len(m15), sessions * 25)
        self.assertTrue(all(b.complete for b in m15))
        h1 = resample(self.candles, "1h", lambda d: self.cal.get_session(d).close_at)
        self.assertEqual(len(h1), sessions * 7)
        self.assertTrue(all(b.complete for b in h1))
        self.assertTrue(all(b.volume is None for b in h1))
        d1 = resample(self.candles, "1d")
        self.assertEqual(len(d1), sessions)
        first = [c for c in self.candles if c.session_date == d1[0].session_date]
        self.assertEqual((d1[0].open, d1[0].close), (first[0].open, first[-1].close))
        self.assertEqual(d1[0].high, max(c.high for c in first))

    def test_chart_markers_and_truncation(self) -> None:
        gapped = self.candles[:30] + self.candles[33:]
        cs = chart_series(gapped, dataset_id="d", partition=PARTITION_SYNTHETIC, label="L", timeframe="5m",
                          excluded_record_count=3)
        self.assertEqual(len(cs.session_start_indices), len({c.session_date for c in gapped}))
        self.assertEqual(cs.gap_markers[0][0], 30)
        self.assertIn("3 missing", cs.gap_markers[0][1])
        h = chart_series(gapped, dataset_id="d", partition=PARTITION_SYNTHETIC, label="L", timeframe="1h",
                         excluded_record_count=3, session_close=lambda d: self.cal.get_session(d).close_at)
        self.assertTrue(any("Incomplete" in t for _, t in h.gap_markers))
        t = chart_series(self.candles, dataset_id="d", partition=PARTITION_SYNTHETIC, label="L", timeframe="5m",
                         excluded_record_count=0, max_candles=100)
        self.assertTrue(t.truncated)
        self.assertEqual(len(t.candles), 100)
        self.assertEqual(t.candles[-1], self.candles[-1])


class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        raw = generate_fixture()
        cls.c = [Candle(parse_ist(r.raw_timestamp), float(r.open_raw), float(r.high_raw), float(r.low_raw),
                        float(r.close_raw), 0.0) for r in raw]

    def test_no_look_ahead_in_causal_series(self) -> None:
        full = self.c
        for k in (150, 600, 1333):
            prefix = full[:k]
            for name, fn in (("atr", an.atr), ("atr_pct", an.atr_pct), ("realised_vol", an.realised_vol),
                             ("vol_state", an.vol_state), ("vol_regime", an.vol_regime),
                             ("structure", an.structure_series), ("rolling_return", an.rolling_return),
                             ("acceleration", an.momentum_acceleration), ("persistence", an.trend_persistence),
                             ("exhaustion", an.momentum_exhaustion), ("efficiency", an.efficiency_ratio)):
                self.assertEqual(fn(prefix), fn(full)[:k], f"{name} at k={k}")

    def test_swings_confirmed_only_after_right_bars(self) -> None:
        swings = an.confirmed_swings(self.c, left=2, right=3)
        self.assertTrue(swings)
        for s in swings:
            self.assertEqual(s.confirmed_index, s.index + 3)
        t = swings[5].confirmed_index - 1
        self.assertNotIn(swings[5], an.swings_known_at(swings, t))
        self.assertIn(swings[5], an.swings_known_at(swings, t + 1))
        lv = an.support_resistance(self.c, 800)
        self.assertTrue(all(level.last_touch_index + 2 <= 800 for level in lv))

    def test_breakout_resolution_waits_for_window(self) -> None:
        events = an.breakouts(self.c, fail_window=6)
        self.assertTrue(events)
        for e in events:
            if e.status == "PENDING":
                self.assertGreaterEqual(e.index + 6, len(self.c))
            else:
                self.assertLessEqual(e.resolved_index, e.index + 6)

    def test_metric_specs_documented_and_no_volume_metrics(self) -> None:
        for s in an.METRIC_SPECS.values():
            self.assertTrue(all((s.formula, s.parameters, s.lookback, s.requirements)))
            self.assertNotIn("vwap", s.name.lower())
            self.assertNotIn("volume", s.name.lower())
        summary = an.analysis_summary(self.c)
        self.assertIn(summary["structure"], ("UPTREND", "DOWNTREND", "RANGE_OR_MIXED", "INSUFFICIENT"))
        self.assertTrue(set(summary["by_vol_regime"]) <= {"LOW", "NORMAL", "HIGH"})
        tod = an.time_of_day_profile(self.c)
        self.assertEqual(len(tod), 75)


class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        raw = generate_fixture()
        cls.c = [Candle(parse_ist(r.raw_timestamp), float(r.open_raw), float(r.high_raw), float(r.low_raw),
                        float(r.close_raw), 0.0) for r in raw]

    def test_entry_next_open_and_no_session_crossing(self) -> None:
        idx = {c.timestamp.isoformat(): i for i, c in enumerate(self.c)}
        for rule in ENTRY_RULES:
            trades, obs = simulate(self.c, ExperimentSpec("t", "h", rule))
            self.assertGreaterEqual(obs, len(trades))
            for tr in trades:
                si, ei, xi = idx[tr.signal_ts], idx[tr.entry_ts], idx[tr.exit_ts]
                self.assertEqual(ei, si + 1)
                self.assertEqual(tr.entry, round(self.c[ei].open, 4))
                self.assertEqual(self.c[ei].session_date, self.c[xi].session_date)
                self.assertGreaterEqual(xi, ei)
            for a, b in zip(trades, trades[1:]):
                self.assertGreater(idx[b.entry_ts], idx[a.exit_ts])

    def test_stop_assumed_first_when_both_hit(self) -> None:
        day = datetime(2026, 3, 2, 9, 15, tzinfo=IST)
        bars = [_candle(day + timedelta(minutes=5 * i), 100, 100.5, 99.5, 100) for i in range(30)]
        bars.append(_candle(day + timedelta(minutes=150), 100, 100.2, 99.8, 100))
        bars.append(_candle(day + timedelta(minutes=155), 100, 110, 90, 100))     # touches both
        spec = ExperimentSpec("t", "h", "TIME_OF_DAY", rule_params={"entry_time": "11:45", "direction": "LONG"},
                              stop_atr=1.0, target_atr=1.0, max_hold_bars=5)
        trades, _ = simulate(bars, spec)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].exit_reason, "STOP_AND_TARGET_SAME_BAR_STOP_ASSUMED")
        self.assertLess(trades[0].gross_pct, 0)

    def test_gross_and_net_distinct_and_unknown_costs(self) -> None:
        base = ExperimentSpec("t", "h", "TREND_CONTINUATION")
        trades, _ = simulate(self.c, base)
        self.assertTrue(all(t.net_pct is None for t in trades))
        costed, _ = simulate(self.c, replace(base, cost_bps=2.0, slippage_bps=1.0))
        for g, n in zip(trades, costed):
            self.assertAlmostEqual(n.net_pct, g.gross_pct - 0.06, places=6)
        only_cost, _ = simulate(self.c, replace(base, cost_bps=2.0))
        self.assertTrue(all(t.net_pct is None for t in only_cost))

    def test_statistics_on_known_returns(self) -> None:
        s = statistics([1.0, -0.5, 2.0, -1.0, 0.5])
        self.assertEqual(s["sample_size"], 5)
        self.assertEqual(s["win_rate"], 0.6)
        self.assertAlmostEqual(s["average_return_pct"], 0.4)
        self.assertEqual(s["median_return_pct"], 0.5)
        self.assertEqual(s["profit_factor"], round(3.5 / 1.5, 4))
        self.assertEqual(s["max_drawdown_pct_points"], 1.0)
        self.assertIn("INSUFFICIENT_SAMPLE", s["sample_warning"])
        self.assertTrue(s["significance"].startswith("NOT_TESTED"))
        big = statistics([0.1, -0.05] * 20)
        self.assertTrue(big["significance"].startswith("NOT_CLAIMED"))
        self.assertEqual(statistics([])["sample_warning"], "NO_TRADES")

    def test_service_experiment_splits_versions_and_reproducibility(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = _tmp_service(tmp)
            info = svc.ensure_engineering_fixture()
            spec = ExperimentSpec("Trend", "h", "TREND_CONTINUATION", split=SPLIT_IS_OOS)
            exp_id, v1, res = svc.run_experiment(info.dataset_id, spec)
            self.assertEqual(v1, 1)
            self.assertEqual(res.overall["net"], NET_UNAVAILABLE)
            self.assertEqual(res.dataset_partition, PARTITION_SYNTHETIC)
            ins, oos = res.splits
            self.assertLess(ins["last_session"], oos["first_session"])
            self.assertEqual(ins["gross"]["sample_size"] + oos["gross"]["sample_size"],
                             res.overall["gross"]["sample_size"])
            self.assertTrue(any("SYNTHETIC" in x for x in res.limitations))
            self.assertTrue(set(res.by_regime) <= {"LOW", "NORMAL", "HIGH", "UNCLASSIFIED"})
            _, v2, res2 = svc.run_experiment(info.dataset_id, spec, experiment_id=exp_id)
            self.assertEqual(v2, 2)
            self.assertEqual(res2.result_hash, res.result_hash)
            self.assertEqual([v["version"] for v in svc.experiment_versions(exp_id)], [1, 2])
            check = svc.verify_reproducibility(exp_id, 1)
            self.assertTrue(check["reproducibility_hash_match"] and check["result_hash_match"])
            wf = ExperimentSpec("WF", "h", "BREAKOUT", split=SPLIT_WALK_FORWARD, walk_forward_folds=3)
            _, _, wres = svc.run_experiment(info.dataset_id, wf)
            self.assertEqual(len(wres.splits), 6)
            tests = [s for s in wres.splits if s["name"].endswith("TEST")]
            for a, b in zip(tests, tests[1:]):
                self.assertLess(a["last_session"], b["first_session"])
            self.assertNotEqual(reproducibility_hash(spec, info.content_hash, "x"),
                                reproducibility_hash(replace(spec, stop_atr=2.0), info.content_hash, "x"))
            rows = svc.comparison_rows()
            self.assertEqual(len(rows), 2)

    def test_spec_validation(self) -> None:
        for bad in (ExperimentSpec("", "h", "BREAKOUT"), ExperimentSpec("t", "h", "NOPE"),
                    ExperimentSpec("t", "h", "BREAKOUT", stop_atr=-1), ExperimentSpec("t", "h", "BREAKOUT", cost_bps=-1),
                    ExperimentSpec("t", "h", "BREAKOUT", split="X"), ExperimentSpec("t", "h", "BREAKOUT", is_fraction=0.99)):
            with self.assertRaises(HistoricalLabError):
                bad.validate()


class JournalTests(unittest.TestCase):
    def test_revisions_append_and_conflicts_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = ResearchJournal(HistoricalLabStore(Path(tmp) / "j.sqlite"))
            e1 = j.create(title="Q1", hypothesis="h", research_question="q", dataset_id="SYN:v0001",
                          dataset_version=1, parameters={"a": 1}, results="r", interpretation="i1",
                          limitations="l", next_step="n")
            self.assertEqual(e1.revision, 1)
            e2 = j.revise(e1.entry_id, based_on_revision=1, interpretation="i2")
            self.assertEqual(e2.revision, 2)
            self.assertEqual(e2.created_at, e1.created_at)
            self.assertGreaterEqual(e2.updated_at, e1.updated_at)
            self.assertEqual(e2.parameters, {"a": 1})
            with self.assertRaises(JournalConflictError):
                j.revise(e1.entry_id, based_on_revision=1, interpretation="stale")
            hist = j.history(e1.entry_id)
            self.assertEqual([h.interpretation for h in hist], ["i1", "i2"])
            with self.assertRaises(HistoricalLabError):
                j.create(title="x", bogus=1)
            with self.assertRaises(HistoricalLabError):
                j.create(title=" ")


class IsolationTests(unittest.TestCase):
    def test_no_execution_broker_or_live_database_access(self) -> None:
        forbidden = ("src.execution", "src.integrations", "src.paper", "src.options_paper", "src.desk_ops",
                     "psycopg", "kiteconnect", "paper_session", "compliance_audit", "nifty_ops", "requests",
                     "urllib", "socket")
        for path in PKG.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            for token in forbidden:
                self.assertNotIn(token, text, f"{path.name} references {token}")
        for path in PKG.glob("*.py"):
            if path.name != "lab_screen.py":
                self.assertNotIn("PySide6", path.read_text(encoding="utf-8"), path.name)

    def test_execution_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_original_csv_untouched_by_suite(self) -> None:
        import src.historical_intelligence.ingestion as ing

        opened: list[str] = []
        real = ing.file_sha256
        with mock.patch.object(ing, "file_sha256", side_effect=lambda p: opened.append(str(p)) or real(p)):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _tmp_service(tmp)
                svc.ingest_csv(REPO / "data" / "does_not_matter.csv", name="X")
        self.assertEqual(opened, [])


def _qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication(sys.argv)


class LabScreenTests(unittest.TestCase):
    def test_lab_screen_flow_with_blocker_fixture_experiment_and_journal(self) -> None:
        _qt_app()
        from src.historical_intelligence.lab_screen import HistoricalIntelligenceLabScreen

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "lab.sqlite"
            s = HistoricalIntelligenceLabScreen(db)
            self.assertFalse(db.exists())                                   # lazy: nothing until shown
            s.resize(1500, 900)
            s.show()
            s.wait_idle()
            self.assertIsNone(s.last_error)
            self.assertIn("BLOCKED", s.banner.text())
            self.assertEqual(s.dataset_combo.count(), 0)
            self.assertEqual(s.chart._bars, [])
            s.load_engineering_fixture()
            s.wait_idle()
            self.assertIsNone(s.last_error)
            self.assertIn("SYNTHETIC", s.partition_badge.text())
            self.assertIn("SYNTHETIC", s.dataset_combo.currentText())
            self.assertEqual(len(s.chart._bars), 2550)
            self.assertEqual(s.chart.marker_counts[0], 33)
            self.assertIn("[SYNTHETIC]", s.chart._readout.text())
            self.assertEqual(s.findings_table.rowCount(), 1)
            s.tf_combo.setCurrentText("1h")
            s.wait_idle()
            self.assertEqual(len(s.chart._bars), 34 * 7)
            s.all_dates.setChecked(False)
            s.date_from.setDate(s.date_from.minimumDate().addDays(7))
            s.apply_btn.click()
            s.wait_idle()
            self.assertLess(len(s.chart._bars), 34 * 7)
            s.all_dates.setChecked(True)
            s.wait_idle()
            s.run_experiment()
            s.wait_idle()
            self.assertIsNone(s.last_error)
            self.assertEqual(s.compare_table.rowCount(), 1)
            self.assertIn("NET_UNAVAILABLE", s.split_table.item(0, 5).text())
            s.verify_selected()
            s.wait_idle()
            self.assertIn("REPRODUCED", s.result_note.text())
            s.journal_from_result()
            self.assertEqual(s.journal_table.rowCount(), 1)
            s.j_interpretation.setPlainText("second thoughts")
            s.journal_revise()
            self.assertEqual(s.j_history.rowCount(), 2)
            self.assertIn("revision 2", s.j_status.text())
            s.close()

    def test_main_window_exposes_lab_without_changing_nav_sections(self) -> None:
        _qt_app()
        from zoneinfo import ZoneInfo

        from src.desktop_app.boundary import LocalDeskEngineBoundary
        from src.desktop_app.models import NAV_SECTIONS
        from src.historical_intelligence.lab_screen import HISTORICAL_LAB_SECTION
        from src.qorvex_ui.main_window import QorvexMainWindow

        self.assertEqual(len(NAV_SECTIONS), 10)
        self.assertNotIn(HISTORICAL_LAB_SECTION, NAV_SECTIONS)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            boundary = LocalDeskEngineBoundary(project_root=root,
                                               now_fn=lambda: datetime(2099, 3, 2, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
            win = QorvexMainWindow(boundary=boundary, preferences_path=root / "prefs.json", project_root=root,
                                   journal_path=root / "j.sqlite")
            try:
                lab_db = root / "data" / "historical_intelligence" / "historical_lab.sqlite"
                for section in NAV_SECTIONS:
                    win.select_section(section)
                self.assertFalse(lab_db.exists())
                win.select_section(HISTORICAL_LAB_SECTION)
                self.assertEqual(win.active_section, HISTORICAL_LAB_SECTION)
                win.hist_lab_screen.activate()
                win.hist_lab_screen.wait_idle()
                self.assertIsNone(win.hist_lab_screen.last_error)
                self.assertIn("BLOCKED", win.hist_lab_screen.banner.text())
                self.assertTrue(lab_db.exists())
                win.select_section("Dashboard")
                self.assertEqual(win.active_section, "Dashboard")
                self.assertEqual(win.pill_real.text(), "REAL EXEC: DISABLED")
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
