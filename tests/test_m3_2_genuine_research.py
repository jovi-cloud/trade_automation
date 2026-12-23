"""M3.2 tests: genuine dataset registration, audit, approved cost model, non-overlapping outcomes,
reproducible publication, lineage, stale handling and synthetic/genuine separation.

Deterministic fixtures cover edge cases; one read-only integration test uses the owner-approved
genuine CSV (skipped when the file is absent). Every write goes to a temporary directory.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from src.historical_intelligence.connector import (
    ALREADY_REGISTERED,
    REGISTERED,
    DatasetConnector,
    SourceRegistration,
)
from src.historical_intelligence.cost_model import (
    COST_MODEL_VERSION,
    ApprovedCostModel,
    order_value_from_desk_config,
)
from src.historical_intelligence.dataset_audit import audit_dataset
from src.historical_intelligence.evidence import STATUS_STALE, STATUS_VALIDATED
from src.historical_intelligence.evidence_pipeline import (
    PIPELINE_VERSION,
    EvidencePipeline,
    ResearchRunConfig,
    record_material,
)
from src.historical_intelligence.evidence_store import EvidenceStore
from src.historical_intelligence.fixtures import FixtureSpec, generate_fixture
from src.historical_intelligence.ingestion import file_sha256
from src.historical_intelligence.models import (
    IST,
    PARTITION_GENUINE,
    PARTITION_SYNTHETIC,
    PERM_AUTHORISED,
    REQUIRED_INGESTION_USES,
    SYNTHETIC_INSTRUMENT,
    Candle,
    HistoricalLabError,
    PermissionRecord,
)
from src.historical_intelligence.outcomes import (
    EXCLUDE_NO_ENTRY,
    EXCLUDE_OVERLAP,
    OUTCOME_METHOD_VERSION,
    OutcomeConfig,
    measure_all,
)
from src.historical_intelligence.patterns import LONG, PATTERNS, SHORT, FeatureCache, SetupEvent
from src.historical_intelligence.provider import HistoricalEvidenceProvider, SetupDescriptor
from src.historical_intelligence.service import HistoricalIntelligenceService
from src.historical_intelligence.timeutil import parse_ist
from src.historical_intelligence.validation import (
    METRIC_NET_FORWARD,
    VALIDATION_METHOD_VERSION,
    ValidationConfig,
    split_blocks,
)
from tests import isolation

REPO = Path(__file__).resolve().parents[1]
GENUINE_CSV = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
GENUINE_SHA256 = "48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362"
TEST_SOURCE = "TEST_M3_2_GENUINE_SOURCE"


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def _model(value: float = 10_000.0) -> ApprovedCostModel:
    return ApprovedCostModel(order_value_inr=value, order_value_basis="unit test")


def _lab(tmp: Path, authorise: str | None = TEST_SOURCE) -> HistoricalIntelligenceService:
    lab = HistoricalIntelligenceService(tmp / "lab.sqlite")
    if authorise:
        lab.store.record_permission(PermissionRecord(authorise, PERM_AUTHORISED, REQUIRED_INGESTION_USES,
                                                     "unit-test approval", lab.store.now_iso()))
    return lab


def _write_rows(path: Path, rows: list[list[str]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "open", "high", "low", "close", "volume"])
        w.writerows(rows)
    return path


def _fixture_csv(path: Path, sessions: int = 6, seed: int = 7) -> Path:
    recs = generate_fixture(FixtureSpec(seed=seed, plan=((sessions, 0.1, 1.0),)))
    return _write_rows(path, [[r.raw_timestamp, r.open_raw, r.high_raw, r.low_raw, r.close_raw, "0"] for r in recs])


def _reg(path: Path, name: str = "TEST-GENUINE") -> SourceRegistration:
    return SourceRegistration(path=str(path), source_id=TEST_SOURCE, name=name, instrument="NIFTY 50",
                              provenance_reference="unit-test provenance", licence_reference="unit-test licence")


def _bars(day: date, closes: list[float]) -> list[Candle]:
    t0 = datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST)
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        out.append(Candle(t0 + timedelta(minutes=5 * i), prev, max(prev, c) + 0.5, min(prev, c) - 0.5, c, None))
        prev = c
    return out


# ---------------------------------------------------------------------- cost model


class CostModelTests(unittest.TestCase):
    def test_minimum_order_cost_binds_below_two_lakh(self) -> None:
        m = _model()
        self.assertEqual(m.order_cost(10_000), 20.0)
        self.assertEqual(m.order_cost(199_999), 20.0)
        self.assertAlmostEqual(m.order_cost(500_000), 50.0)
        self.assertAlmostEqual(m.slippage(10_000), 10.0)

    def test_long_trade_gross_costs_and_net_exact(self) -> None:
        t = _model().trade(20_000.0, 20_100.0, LONG)
        self.assertAlmostEqual(t.quantity, 0.5)
        self.assertAlmostEqual(t.exit_value, 10_050.0)
        self.assertAlmostEqual(t.gross_pnl, 50.0)
        self.assertAlmostEqual(t.total_transaction_cost, 40.0)          # max(20, 1.0) + max(20, 1.005)
        self.assertAlmostEqual(t.entry_slippage, 10.0)
        self.assertAlmostEqual(t.exit_slippage, 10.05)
        self.assertAlmostEqual(t.total_slippage, 20.05)
        self.assertAlmostEqual(t.net_pnl, 50.0 - 40.0 - 20.05)
        self.assertAlmostEqual(t.gross_return_pct, 0.5)
        self.assertAlmostEqual(t.net_return_pct, (50.0 - 60.05) / 10_000 * 100)

    def test_short_trade_and_large_order_percentage_cost(self) -> None:
        t = _model(1_000_000).trade(20_000.0, 19_800.0, SHORT)
        self.assertAlmostEqual(t.gross_pnl, 10_000.0)
        self.assertAlmostEqual(t.entry_transaction_cost, 100.0)
        self.assertAlmostEqual(t.exit_transaction_cost, 99.0)
        self.assertAlmostEqual(t.total_slippage, 1_000.0 + 990.0)
        self.assertAlmostEqual(t.net_pnl, 10_000.0 - 199.0 - 1_990.0)

    def test_round_trip_description_and_versioning(self) -> None:
        d = _model().describe()
        self.assertEqual(d["version"], COST_MODEL_VERSION)
        self.assertEqual((d["slippage_pct_per_side"], d["transaction_pct_per_order"],
                          d["transaction_min_inr_per_order"]), (0.1, 0.01, 20.0))
        self.assertAlmostEqual(d["round_trip_cost_pct_at_flat_exit"], 0.6)
        self.assertAlmostEqual(_model(200_000).describe()["round_trip_cost_pct_at_flat_exit"], 0.22)
        self.assertNotEqual(_model().fingerprint(), _model(20_000).fingerprint())

    def test_invalid_parameters_rejected(self) -> None:
        for bad in (dict(order_value_inr=0, order_value_basis="x"), dict(order_value_inr=10, order_value_basis=" ")):
            with self.assertRaises(HistoricalLabError):
                ApprovedCostModel(**bad).validate()
        with self.assertRaises(HistoricalLabError):
            _model().trade(0, 1, LONG)
        with self.assertRaises(HistoricalLabError):
            OutcomeConfig(cost_model=_model(), cost_bps=1.0).validate()

    def test_order_value_read_from_risk_config_without_modifying_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "desk_config.json"
            p.write_text(json.dumps({"risk_settings": {"max_exposure": 10000}, "risk_profile_id": "risk-x"}),
                         encoding="utf-8")
            before = p.read_bytes()
            value, basis = order_value_from_desk_config(p)
            self.assertEqual(value, 10_000.0)
            self.assertIn("risk-x", basis)
            self.assertEqual(p.read_bytes(), before)

    def test_outcome_net_uses_per_trade_model(self) -> None:
        c = _bars(date(2026, 3, 2), [100, 101, 102, 102.5, 103.4, 101.0, 104.0, 104.5, 105.0])
        ev = SetupEvent("p", "1", 2, c[2].timestamp, LONG)
        cfg = OutcomeConfig(horizons=(4,), atr_period=2, cost_model=_model())
        outs, _ = measure_all(c, [ev], cfg)
        o = outs[4][0]
        expected = _model().net_return_pct(o.entry_price, c[6].close, LONG)
        self.assertAlmostEqual(o.net_forward_return_pct, round(expected, 6))
        self.assertLess(o.net_forward_return_pct, o.forward_return_pct)
        ca = cfg.cost_assumptions()
        self.assertTrue(ca["known"])
        self.assertEqual(ca["model"], "APPROVED_PER_ORDER")
        self.assertEqual(ca["version"], COST_MODEL_VERSION)


# ---------------------------------------------------------------------- outcomes methodology


class OutcomeMethodTests(unittest.TestCase):
    def setUp(self) -> None:
        self.c = _bars(date(2026, 3, 2), [100 + 0.3 * i for i in range(40)]) + \
            _bars(date(2026, 3, 3), [112 + 0.3 * i for i in range(40)])

    def test_overlapping_windows_are_excluded_and_counted(self) -> None:
        evs = [SetupEvent("p", "1", i, self.c[i].timestamp, LONG) for i in (15, 17, 22)]
        outs, excl = measure_all(self.c, evs, OutcomeConfig(horizons=(6,)))
        self.assertEqual([o.setup_index for o in outs[6]], [15, 22])
        self.assertEqual(excl[6][EXCLUDE_OVERLAP], 1)
        windows = [(o.entry_ts, o.exit_ts) for o in outs[6]]
        self.assertTrue(all(a[1] < b[0] for a, b in zip(windows, windows[1:])))

    def test_overlap_rule_is_per_direction_and_can_be_disabled(self) -> None:
        evs = [SetupEvent("p", "1", 15, self.c[15].timestamp, LONG),
               SetupEvent("p", "1", 16, self.c[16].timestamp, SHORT),
               SetupEvent("p", "1", 17, self.c[17].timestamp, LONG)]
        outs, _ = measure_all(self.c, evs, OutcomeConfig(horizons=(6,)))
        self.assertEqual(sorted((o.setup_index, o.direction) for o in outs[6]), [(15, LONG), (16, SHORT)])
        outs2, excl2 = measure_all(self.c, evs, OutcomeConfig(horizons=(6,), non_overlapping=False))
        self.assertEqual(len(outs2[6]), 3)
        self.assertEqual(excl2[6][EXCLUDE_OVERLAP], 0)

    def test_no_trade_crosses_the_session_boundary(self) -> None:
        evs = [SetupEvent("p", "1", 39, self.c[39].timestamp, LONG), SetupEvent("p", "1", 36, self.c[36].timestamp, LONG)]
        outs, excl = measure_all(self.c, evs, OutcomeConfig(horizons=(6,)))
        self.assertEqual(outs[6], [])
        self.assertEqual(excl[6][EXCLUDE_NO_ENTRY], 1)
        self.assertEqual(excl[6]["TRUNCATED_WINDOW"], 1)

    def test_detection_is_causal_prefix_invariant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lab = _lab(Path(tmp), authorise=None)
            candles = list(lab.candles(lab.ensure_engineering_fixture().dataset_id))
        cut = 75 * 12 + 30
        full = FeatureCache(candles, instrument="X")
        part = FeatureCache(candles[:cut], instrument="X")
        for p in PATTERNS:
            a = [(e.index, e.direction) for e in p.detect(full) if e.index < cut]
            b = [(e.index, e.direction) for e in p.detect(part)]
            self.assertEqual(a, b, p.pattern_id)

    def test_split_blocks_isolate_in_and_out_of_sample(self) -> None:
        c = []
        sessions = []
        for k in range(10):
            day = date(2026, 3, 2) + timedelta(days=k)
            c += _bars(day, [100 + i * 0.2 for i in range(30)])
            sessions.append(day.isoformat())
        evs = [SetupEvent("p", "1", s * 30 + 16, c[s * 30 + 16].timestamp, LONG) for s in range(10)]
        outs, _ = measure_all(c, evs, OutcomeConfig(horizons=(6,), cost_model=_model()))
        is_b, oos_b = split_blocks(outs[6], sessions=sessions, config=ValidationConfig(), metric=METRIC_NET_FORWARD)
        self.assertLess(is_b["last_session"], oos_b["first_session"])
        self.assertEqual(is_b["sample_count"] + oos_b["sample_count"], 10)
        self.assertEqual((is_b["sample_count"], oos_b["sample_count"]), (7, 3))


# ---------------------------------------------------------------------- registration, fingerprint, audit


class RegistrationAndAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        isolation.assert_outside_protected(self, self.root)
        self.lab = _lab(self.root)
        self.store = EvidenceStore(self.root / "ev.sqlite")
        self.conn = DatasetConnector(self.lab, self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_genuine_registration_fingerprint_and_duplicate_prevention(self) -> None:
        path = _fixture_csv(self.root / "src.csv")
        first = self.conn.register(_reg(path))
        self.assertEqual(first.status, REGISTERED, first.reasons)
        self.assertEqual(first.dataset.partition, PARTITION_GENUINE)
        self.assertEqual(first.dataset.file_sha256, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(first.dataset.file_sha256, file_sha256(path))
        again = self.conn.register(_reg(path))
        self.assertEqual(again.status, ALREADY_REGISTERED)
        self.assertTrue(again.registered)
        self.assertEqual(again.dataset.dataset_id, first.dataset.dataset_id)
        self.assertEqual(again.manifest_hash, first.manifest_hash)
        self.assertEqual(len(self.lab.store.datasets()), 1)

    def test_changed_file_becomes_a_new_dataset_version(self) -> None:
        path = _fixture_csv(self.root / "src.csv")
        v1 = self.conn.register(_reg(path)).dataset
        _fixture_csv(path, seed=11)
        v2 = self.conn.register(_reg(path))
        self.assertEqual(v2.status, REGISTERED)
        self.assertEqual((v1.version, v2.dataset.version), (1, 2))
        self.assertNotEqual(v1.content_hash, v2.dataset.content_hash)

    def test_content_hash_is_reproducible_across_stores(self) -> None:
        path = _fixture_csv(self.root / "src.csv")
        a = self.conn.register(_reg(path)).dataset
        other = self.root / "other"
        other.mkdir()
        b = DatasetConnector(_lab(other), EvidenceStore(other / "ev.sqlite")).register(_reg(path)).dataset
        self.assertEqual((a.file_sha256, a.content_hash), (b.file_sha256, b.content_hash))

    def test_unauthorised_genuine_source_is_not_opened(self) -> None:
        other = self.root / "x"
        other.mkdir()
        lab = _lab(other, authorise=None)
        path = _fixture_csv(self.root / "src.csv")
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            r = DatasetConnector(lab).register(_reg(path))
        self.assertFalse(r.registered)
        self.assertFalse(r.file_opened)

    def test_naive_timestamps_are_asia_kolkata_bar_open_times(self) -> None:
        ts = parse_ist("2015-01-09 09:15:00")
        self.assertEqual(ts.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual((ts.hour, ts.minute), (9, 15))
        self.assertEqual(parse_ist("2015-01-09 09:15:00+00:00").hour, 14)

    def test_audit_detects_and_classifies_defects(self) -> None:
        recs = generate_fixture(FixtureSpec(plan=((25, 0.1, 1.0),)))
        rows = [[r.raw_timestamp, r.open_raw, r.high_raw, r.low_raw, r.close_raw, "0"] for r in recs]
        rows[5][2] = str(float(rows[5][1]) - 50)                  # high below open: impossible OHLC
        rows[9][1:5] = ["0", "0", "0", "0"]                       # zero price
        dup = list(rows[20])
        dup[4] = str(float(dup[4]) + 1)                           # conflicting duplicate timestamp
        rows.insert(21, dup)
        gap_session = rows[100][0][:10]
        del rows[100:103]                                          # missing intervals inside session 2
        rows.append(["2026-03-07 10:00:00", "1000", "1001", "999", "1000", "0"])   # Saturday record
        path = _write_rows(self.root / "defects.csv", rows)
        info = self.lab.ingest_csv(path, name="TEST-DEFECTS", source_id=TEST_SOURCE).dataset
        qa = self.lab.assess(info.dataset_id)
        audit = audit_dataset(path, info=info, qa=qa, calendar=self.lab.calendar, generated_at="t")
        codes = {i["code"]: i for i in audit["issues"]}
        self.assertEqual(codes["INVALID_OHLC_RELATIONSHIP"]["severity"], "HIGH")
        self.assertEqual(codes["ZERO_OR_NEGATIVE_PRICE"]["severity"], "HIGH")
        self.assertEqual(codes["DUPLICATE_TIMESTAMP_CONFLICTING"]["severity"], "HIGH")
        gaps = {g["session"]: g["missing_bars"] for g in codes["MISSING_5M_INTERVALS"]["examples"]}
        self.assertEqual(gaps.get(gap_session), 3)
        self.assertIn("WEEKEND_RECORDS", codes)
        self.assertEqual(codes["VOLUME_UNUSABLE"]["severity"], "LOW")
        self.assertTrue(audit["integrity"]["sha256_matches_ingestion"])
        self.assertEqual(audit["row_counts"]["source_rows"], len(rows))
        self.assertEqual(audit["verdict"], "BLOCKED")             # < 9.5 years of coverage
        self.assertEqual(codes["COVERAGE_SHORT"]["severity"], "CRITICAL")
        reasons = {e["reason"] for e in audit["excluded_records"]}
        self.assertTrue({"INVALID_OHLC_RELATIONSHIP", "DUPLICATE_TIMESTAMP_CONFLICTING"} <= reasons)


# ---------------------------------------------------------------------- pipeline publication


class PublicationTests(unittest.TestCase):
    PIDS = ("trend_continuation", "opening_segment_continuation")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        isolation.assert_outside_protected(self, self.root)
        self.lab = _lab(self.root)
        self.store = EvidenceStore(self.root / "ev.sqlite")
        path = _fixture_csv(self.root / "src.csv", sessions=30)
        self.info = DatasetConnector(self.lab, self.store).register(_reg(path)).dataset
        self.pipe = EvidencePipeline(self.lab, self.store)
        self.cfg = ResearchRunConfig(instrument="NIFTY 50", pattern_ids=self.PIDS,
                                     outcome=OutcomeConfig(cost_model=_model()))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_genuine_records_carry_full_lineage(self) -> None:
        report = self.pipe.run(self.info.dataset_id, self.cfg)
        self.assertTrue(report.published)
        recs = [r for r, _ in self.store.records()]
        self.assertTrue(recs)
        r = recs[0]
        self.assertEqual(r.dataset_partition, PARTITION_GENUINE)
        self.assertFalse(r.is_synthetic)
        self.assertEqual(r.provenance["dataset_fingerprint"],
                         {"file_sha256": self.info.file_sha256, "content_hash": self.info.content_hash})
        self.assertEqual(r.provenance["quality_report_hash"], r.quality_report_hash)
        md = r.metadata
        self.assertEqual((md["pipeline_version"], md["outcome_method_version"], md["validation_method_version"],
                          md["cost_model_version"]),
                         (PIPELINE_VERSION, OUTCOME_METHOD_VERSION, VALIDATION_METHOD_VERSION, COST_MODEL_VERSION))
        self.assertEqual(md["config_fingerprint"], self.cfg.fingerprint())
        self.assertTrue(md["non_overlapping_samples"])
        self.assertEqual(r.cost_assumptions["order_value_inr"], 10_000.0)
        self.assertEqual(r.cost_assumptions["slippage_pct_per_side"], 0.1)
        st = r.statistical_summary
        self.assertIn("first_session", st["in_sample"])
        self.assertIn("gross_out_of_sample", st)
        self.assertTrue(any("UNDERLYING_INDEX_RESEARCH" in x for x in r.limitations))
        self.assertTrue(r.created_at)
        run = self.store.runs()[-1]
        self.assertEqual(run["summary"]["results_hash"], report.results_hash)

    def test_rerun_is_reproducible_and_not_republished(self) -> None:
        first = self.pipe.run(self.info.dataset_id, self.cfg)
        dry = self.pipe.run(self.info.dataset_id, self.cfg, publish=False)
        self.assertEqual(dry.results_hash, first.results_hash)
        counts = self.store.table_counts()
        again = self.pipe.run(self.info.dataset_id, self.cfg)
        self.assertFalse(again.published)
        self.assertEqual(again.duplicate_of, first.run_id)
        self.assertEqual(self.store.table_counts(), counts)

    def test_methodology_change_versions_records_and_marks_previous_stale(self) -> None:
        first = self.pipe.run(self.info.dataset_id, self.cfg)
        changed = replace(self.cfg, outcome=OutcomeConfig(cost_model=_model(20_000)))
        second = self.pipe.run(self.info.dataset_id, changed)
        self.assertTrue(second.published)
        self.assertNotEqual(first.results_hash, second.results_hash)
        latest = {}
        for rec, status in self.store.records():
            if rec.research_run_id == first.run_id:
                self.assertEqual(status, STATUS_STALE, rec.evidence_id)
            else:
                latest[rec.key()] = rec
        self.assertTrue(all(r.version == 2 and r.lineage_parent for r in latest.values()))

    def test_keys_not_reproduced_by_a_new_run_become_stale(self) -> None:
        first = self.pipe.run(self.info.dataset_id, self.cfg)
        narrower = replace(self.cfg, outcome=OutcomeConfig(horizons=(6,), cost_model=_model()))
        self.pipe.run(self.info.dataset_id, narrower)
        old_h12 = [(r, s) for r, s in self.store.records() if r.research_run_id == first.run_id and r.horizon_bars == 12]
        self.assertTrue(old_h12)
        self.assertTrue(all(s == STATUS_STALE for _, s in old_h12))

    def test_failed_publication_leaves_nothing_behind(self) -> None:
        before = self.store.table_counts()
        calls = {"n": 0}
        original = __import__("src.historical_intelligence.evidence", fromlist=["EvidenceRecord"]).EvidenceRecord.validate

        def flaky(rec):
            calls["n"] += 1
            if calls["n"] == 3:
                raise HistoricalLabError("injected failure")
            return original(rec)

        with mock.patch("src.historical_intelligence.evidence.EvidenceRecord.validate", flaky):
            with self.assertRaises(HistoricalLabError):
                self.pipe.run(self.info.dataset_id, self.cfg)
        self.assertEqual(self.store.table_counts(), before)

    def test_record_material_excludes_only_identity_fields(self) -> None:
        self.pipe.run(self.info.dataset_id, self.cfg)
        rec = self.store.records()[0][0]
        mat = record_material(rec)
        for k in ("evidence_id", "version", "lineage_parent", "research_run_id", "created_at"):
            self.assertNotIn(k, mat)
        self.assertIn("outcome_summary", mat)
        self.assertIn("cost_assumptions", mat)


class SeparationAndProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        isolation.assert_outside_protected(self, self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_synthetic_evidence_is_never_published_as_genuine(self) -> None:
        lab = _lab(self.root, authorise=None)
        store = EvidenceStore(self.root / "ev.sqlite")
        info = lab.ensure_engineering_fixture()
        cfg = ResearchRunConfig(instrument="NIFTY 50", pattern_ids=("trend_continuation",),
                                outcome=OutcomeConfig(cost_model=_model()))
        EvidencePipeline(lab, store).run(info.dataset_id, cfg)
        recs = [r for r, _ in store.records()]
        self.assertTrue(recs)
        self.assertTrue(all(r.is_synthetic and r.instrument == SYNTHETIC_INSTRUMENT for r in recs))
        self.assertTrue(all(r.dataset_partition == PARTITION_SYNTHETIC for r in recs))

    def test_provider_reads_genuine_evidence_and_only_validated_counts(self) -> None:
        lab = _lab(self.root)
        store = EvidenceStore(self.root / "ev.sqlite")
        info = DatasetConnector(lab, store).register(_reg(_fixture_csv(self.root / "g.csv", sessions=30))).dataset
        from src.historical_intelligence.patterns import ENGINE_SETUP_PATTERN_ID
        cfg = ResearchRunConfig(instrument="NIFTY 50", pattern_ids=(ENGINE_SETUP_PATTERN_ID,),
                                outcome=OutcomeConfig(cost_model=_model()))
        EvidencePipeline(lab, store).run(info.dataset_id, cfg)
        statuses = {s for _, s in store.records()}
        self.assertNotIn(STATUS_VALIDATED, statuses)
        prov = HistoricalEvidenceProvider(store.db_path, refresh_interval_s=0)
        look = prov.lookup(SetupDescriptor("NIFTY 50", "5m", ENGINE_SETUP_PATTERN_ID, "LONG", None, "MORNING"))
        self.assertFalse(look.validated)
        self.assertIn(look.label, ("UNAVAILABLE", "EXPLORATORY"))
        self.assertNotIn("evidence store not present", " ".join(look.warnings))
        self.assertFalse(any(k in json.dumps(look.to_payload()) for k in ("probability", "win_rate")))


@unittest.skipUnless(GENUINE_CSV.is_file(), "owner-approved genuine dataset not present")
class GenuineDatasetIntegrationTests(unittest.TestCase):
    """Read-only use of the owner-approved CSV; all derived state lives in a temporary directory."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        cls.lab = _lab(root, authorise="NIFTY_HISTORICAL_CSV_5M")
        cls.before = GENUINE_CSV.stat().st_mtime_ns, GENUINE_CSV.stat().st_size
        cls.reg = DatasetConnector(cls.lab, EvidenceStore(root / "ev.sqlite")).register(SourceRegistration(
            path=str(GENUINE_CSV), source_id="NIFTY_HISTORICAL_CSV_5M", name="NIFTY50_5M_TEST", instrument="NIFTY 50",
            provenance_reference="owner-approved (test)", licence_reference="owner-approved (test)"))
        cls.qa = cls.lab.assess(cls.reg.dataset.dataset_id)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_identity_structure_and_coverage(self) -> None:
        self.assertEqual(self.reg.status, REGISTERED, self.reg.reasons)
        info = self.reg.dataset
        self.assertEqual(info.file_sha256, GENUINE_SHA256)
        self.assertEqual(info.partition, PARTITION_GENUINE)
        self.assertEqual(info.row_count, 204_167)
        self.assertEqual(self.qa.report.first_timestamp, "2015-01-09T09:15:00+05:30")
        self.assertEqual(self.qa.report.last_timestamp, "2026-01-22T14:25:00+05:30")
        self.assertEqual(len(self.qa.clean_candles), 203_175)
        self.assertEqual(self.qa.report.clean_session_count, 2_709)

    def test_audit_verdict_and_source_untouched(self) -> None:
        audit = audit_dataset(GENUINE_CSV, info=self.reg.dataset, qa=self.qa, calendar=self.lab.calendar,
                              generated_at="t")
        self.assertEqual(audit["verdict"], "ANALYSIS_RELIABLE_WITH_EXCLUSIONS")
        self.assertEqual(audit["severity_counts"]["CRITICAL"], 0)
        self.assertEqual(audit["integrity"]["duplicate_timestamps"], 0)
        self.assertTrue(audit["coverage"]["approximately_ten_years"])
        self.assertEqual((GENUINE_CSV.stat().st_mtime_ns, GENUINE_CSV.stat().st_size), self.before)

    def test_genuine_outcomes_after_costs_on_a_slice(self) -> None:
        candles = list(self.qa.clean_candles[:75 * 40])
        f = FeatureCache(candles, instrument="NIFTY 50")
        pat = next(p for p in PATTERNS if p.pattern_id == "trend_continuation")
        outs, excl = measure_all(candles, pat.detect(f), OutcomeConfig(horizons=(6,), cost_model=_model()))
        self.assertTrue(outs[6])
        for o in outs[6]:
            self.assertLess(o.net_forward_return_pct, o.forward_return_pct)
            self.assertEqual(o.session, o.exit_ts[:10])
        ends = [(o.entry_ts, o.exit_ts) for o in outs[6] if o.direction == LONG]
        self.assertTrue(all(a[1] < b[0] for a, b in zip(ends, ends[1:])))


if __name__ == "__main__":
    unittest.main()
