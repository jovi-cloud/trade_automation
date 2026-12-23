"""Historical Evidence Engine: model, patterns, outcomes, definitions, validation, provider, live
integration, connector and UI. Deterministic SYNTHETIC data only; temp databases only.

Nothing here reads the restricted historical CSV, a production database or the evidence store under
data/. Synthetic results verify engineering behaviour only and are not market evidence.
"""

from __future__ import annotations

import builtins
import csv
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.historical_intelligence import definitions as defs
from src.historical_intelligence.connector import (
    INSTRUMENT_MISMATCH,
    PERMISSION_BLOCKED,
    PROVENANCE_MISSING,
    REGISTERED,
    RESTRICTED_SOURCE_BLOCKED,
    TIMEZONE_INVALID,
    DatasetConnector,
    SourceRegistration,
    manifest_hash,
)
from src.historical_intelligence.evidence import (
    STATUS_EXPLORATORY,
    STATUS_REJECTED,
    STATUS_STALE,
    STATUS_UNVALIDATED,
    STATUS_VALIDATED,
    STATUS_VALIDATING,
    EvidenceRecord,
    transition_allowed,
)
from src.historical_intelligence.evidence_pipeline import EvidencePipeline, ResearchRunConfig, build_cells, detect
from src.historical_intelligence.evidence_service import HistoricalEvidenceService
from src.historical_intelligence.evidence_store import EvidenceStore, load_evidence_rows
from src.historical_intelligence.fixtures import FixtureDefects, FixtureSpec, generate_fixture
from src.historical_intelligence.models import (
    IST,
    PERM_AUTHORISED,
    REQUIRED_INGESTION_USES,
    SYNTHETIC_INSTRUMENT,
    Candle,
    HistoricalLabError,
    LabStorageError,
    PermissionRecord,
)
from src.historical_intelligence.outcomes import (
    EXCLUDE_NO_ENTRY,
    EXCLUDE_TRUNCATED,
    NET_UNAVAILABLE,
    RESULT_FAILURE,
    RESULT_NEITHER,
    RESULT_SUCCESS,
    Outcome,
    OutcomeConfig,
    distribution,
    measure_outcome,
    percentile,
    summarise,
)
from src.historical_intelligence.patterns import (
    ENGINE_SETUP_PATTERN_ID,
    LONG,
    PATTERNS,
    REGISTRY,
    SHORT,
    FeatureCache,
    SetupEvent,
)
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID
from src.historical_intelligence.provider import (
    LABEL_EXPLORATORY,
    LABEL_VALIDATED,
    LOOKUP_ERROR,
    LOOKUP_INCOMPATIBLE,
    LOOKUP_STALE,
    LOOKUP_UNAVAILABLE,
    LOOKUP_VALIDATED,
    HistoricalEvidenceProvider,
    SetupDescriptor,
)
from src.historical_intelligence.service import HistoricalIntelligenceService
from src.historical_intelligence.validation import (
    Hypothesis,
    ValidationConfig,
    sign_test_p,
    validate_cell,
    walk_forward_blocks,
)
from src.options_engine.underlying import UnderlyingConfig, assess_underlying
from src.settlement.qualification import (
    OUTCOME_NO_OPPORTUNITY,
    OUTCOME_POTENTIAL,
    OUTCOME_QUALIFIED,
    OUTCOME_WAIT,
    PaperQualificationError,
    assert_paper_eligible,
    qualify_decision,
)

from tests import isolation

REPO = Path(__file__).resolve().parents[1]
TEST_SOURCE = "TEST_ONLY_AUTHORISED_SOURCE"
NOW_UTC = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
QNOW = datetime(2026, 12, 22, 11, 0, 30, tzinfo=IST)
ANCHOR_5M = datetime(2026, 12, 22, 10, 50, tzinfo=IST)
FORBIDDEN_RESULT_KEYS = ("probability", "win_rate", "confidence_score", "forecast", "expected_value")


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


# ---------------------------------------------------------------------- helpers


def _bar(ts: datetime, o: float, h: float, lo: float, c: float) -> Candle:
    return Candle(ts, o, h, lo, c, 0.0)


def _session_bars(day: date, closes: list[float], *, spread: float = 0.5) -> list[Candle]:
    out = []
    t0 = datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST)
    prev = closes[0]
    for i, c in enumerate(closes):
        o = prev
        out.append(_bar(t0 + timedelta(minutes=5 * i), o, max(o, c) + spread, min(o, c) - spread, c))
        prev = c
    return out


def _outcome(session: str, value: float | None, *, gross: float | None = None, idx: int = 0,
             exit_session: str | None = None) -> Outcome:
    g = value if gross is None else gross
    return Outcome("p", 1, idx, f"{session}T10:00:00+05:30", session, 6, idx + 1, f"{session}T10:05:00+05:30", 100.0,
                   f"{exit_session or session}T10:30:00+05:30", 6, 1.0, max(0.0, g), max(0.0, -g), g, value,
                   None, None, RESULT_SUCCESS if g > 0 else RESULT_FAILURE)


def _sessions(n: int) -> list[str]:
    start = date(2026, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def _consistent_outcomes(n_sessions: int = 50, per_session: int = 2, value: float = 0.2,
                         oos_value: float | None = None, oos_from: int | None = None) -> tuple[list[Outcome], list[str]]:
    sess = _sessions(n_sessions)
    outs = []
    for i, s in enumerate(sess):
        v = oos_value if (oos_from is not None and i >= oos_from and oos_value is not None) else value
        for k in range(per_session):
            # a small deterministic variation; sign of v preserved
            outs.append(_outcome(s, round(v + (0.01 if k else -0.01) * (1 if v > 0 else -1), 6), idx=i * 10 + k))
    return outs, sess


def _record(store_or_none=None, **over) -> EvidenceRecord:
    pattern = REGISTRY[ENGINE_SETUP_PATTERN_ID]
    regime = defs.RegimeDefinition()
    summary = summarise([_outcome("2026-01-02", 0.3), _outcome("2026-01-03", -0.1)], costs_known=True)
    base = dict(
        evidence_id="EV-test-0001", version=1, lineage_parent=None, pattern_id=pattern.pattern_id,
        pattern_version=pattern.version, pattern_fingerprint=pattern.fingerprint(), dataset_id="SYN-X:v0001",
        dataset_partition="SYNTHETIC_TEST_FIXTURE", dataset_content_hash="c" * 64, quality_report_hash="q" * 64,
        provenance={"source_id": "QORVEX_M3_SYNTHETIC_FIXTURES", "label": "SYNTHETIC TEST FIXTURE"},
        instrument="NIFTY 50", timeframe="5m", direction="LONG", regime_key=defs.ALL, tod_segment=defs.ALL,
        regime_definition_version=regime.version, regime_definition_fingerprint=regime.fingerprint(),
        tod_definition_version=defs.TOD_DEFINITION_VERSION, horizon_bars=6, observation_window="w",
        forward_window="f", sample_count=summary["sample_count"], occurrence_first=summary["first_occurrence"],
        occurrence_last=summary["last_occurrence"], outcome_summary=summary, failure_conditions=("x",),
        statistical_summary={}, validation_status=STATUS_VALIDATED, validation={"status": STATUS_VALIDATED},
        cost_assumptions={"cost_bps_per_side": 1.0, "slippage_bps_per_side": 1.0, "known": True},
        confidence_classification="SAMPLE_MEETS_PROVISIONAL_MINIMUM", research_run_id="R-test",
        created_at=NOW_UTC.isoformat(), engine_version="m3.0.0", metadata={"max_evidence_age_days": 90})
    base.update(over)
    return EvidenceRecord(**base)


def _publish(store: EvidenceStore, records: list[tuple[EvidenceRecord, str]], run_id: str = "R-test") -> list:
    drafts = []
    for rec, status in records:
        events = ((STATUS_EXPLORATORY, "insufficient"),) if status == STATUS_EXPLORATORY else (
            ((STATUS_VALIDATING, "run"), (status, "verdict")) if status != STATUS_UNVALIDATED else ())
        drafts.append((rec, events))
    return store.publish_run(run_id, dataset_id="SYN-X:v0001", dataset_partition="SYNTHETIC_TEST_FIXTURE",
                             config={}, summary={}, engine_version="m3.0.0", drafts=drafts)


def _regime_snapshot(**kw) -> defs.RegimeSnapshot:
    args = dict(quality="OK", trend="BULLISH", momentum="BULLISH", bias="BULLISH", strength="1.00",
                volatility_pct="0.08", last_close="100", support="99", resistance="101")
    args.update(kw)
    return defs.classify_regime(**args)


def _setup(**kw) -> SetupDescriptor:
    args = dict(instrument="NIFTY 50", timeframe="5m", pattern_id=ENGINE_SETUP_PATTERN_ID, direction="LONG",
                regime=_regime_snapshot(), tod_segment="MORNING")
    args.update(kw)
    return SetupDescriptor(**args)


def _provider(db: Path, **kw) -> HistoricalEvidenceProvider:
    kw.setdefault("clock", lambda: NOW_UTC + timedelta(days=1))
    kw.setdefault("refresh_interval_s", 0.0)
    return HistoricalEvidenceProvider(db, **kw)


def _tmp_lab(tmp: str) -> HistoricalIntelligenceService:
    return HistoricalIntelligenceService(Path(tmp) / "lab.sqlite")


class _SettledInputs:
    """Every requested input candle is SETTLED (F1 satisfied)."""

    detail = ""

    def assess_inputs(self, timeframe, anchor, count):
        return [SimpleNamespace(state="SETTLED") for _ in range(count)]


class _UnsettledInputs(_SettledInputs):
    def assess_inputs(self, timeframe, anchor, count):
        return [SimpleNamespace(state="PROVISIONAL") for _ in range(count)]


def _decision(final="QUALIFIED", setup="BULLISH_MOMENTUM_SETUP", risk="APPROVED"):
    return SimpleNamespace(final_decision=final, setup_classification=setup, risk_status=risk,
                           failed_conditions=("pending",) if final == "WAIT" else (),
                           candle_timestamp_1m=(ANCHOR_5M + timedelta(minutes=4)).isoformat(),
                           candle_timestamp_5m=ANCHOR_5M.isoformat(), regime="TREND:BULLISH", strategy_id="s")


def _intel(**kw):
    base = dict(quality="OK", trend="BULLISH", momentum="BULLISH", bias="BULLISH", strength="1.00",
                volatility_pct="0.08", last_close="25605", support="25580", resistance="25640", freshness_5m="FRESH")
    base.update(kw)
    return SimpleNamespace(**base)


def _keys(obj) -> set[str]:
    out = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(str(k).lower())
            out |= _keys(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out |= _keys(v)
    return out


# ---------------------------------------------------------------------- A: evidence model and store


class EvidenceModelTests(unittest.TestCase):
    def test_record_creation_validation_and_roundtrip(self) -> None:
        rec = _record()
        rec.validate()
        self.assertEqual(EvidenceRecord.from_json(rec.to_json()), rec)
        self.assertEqual(len(rec.payload_hash()), 64)
        for bad in (dict(provenance={}), dict(sample_count=99), dict(direction="UP"), dict(horizon_bars=0),
                    dict(cost_assumptions={"known": False}), dict(version=2, lineage_parent=None),
                    dict(pattern_id=""), dict(validation_status="MAYBE")):
            with self.assertRaises(HistoricalLabError, msg=str(bad)):
                _record(**bad).validate()

    def test_append_only_versioning_lineage_and_supersession(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            isolation.assert_outside_protected(self, tmp)
            store = EvidenceStore(Path(tmp) / "ev.sqlite")
            (v1,) = _publish(store, [(_record(evidence_id="EV-a"), STATUS_VALIDATED)])
            (v2,) = _publish(store, [(_record(evidence_id="EV-b"), STATUS_REJECTED)], run_id="R-2")
            self.assertEqual((v1.version, v1.lineage_parent), (1, None))
            self.assertEqual((v2.version, v2.lineage_parent), (2, "EV-a"))
            self.assertEqual(store.status("EV-a"), STATUS_STALE)
            self.assertEqual([h[1] for h in store.status_history("EV-a")],
                             [STATUS_UNVALIDATED, STATUS_VALIDATING, STATUS_VALIDATED, STATUS_STALE])
            conn = sqlite3.connect(store.db_path)
            try:
                for sql in ("UPDATE evidence_records SET version=9", "DELETE FROM evidence_records",
                            "UPDATE evidence_status_events SET to_status='VALIDATED'", "DELETE FROM research_runs"):
                    with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                        conn.execute(sql)
            finally:
                conn.close()
            self.assertEqual(store.table_counts()["evidence_records"], 2)

    def test_status_transitions_are_enforced(self) -> None:
        self.assertTrue(transition_allowed(None, STATUS_UNVALIDATED))
        self.assertFalse(transition_allowed(STATUS_UNVALIDATED, STATUS_VALIDATED))
        self.assertFalse(transition_allowed(STATUS_STALE, STATUS_VALIDATED))
        self.assertFalse(transition_allowed(STATUS_EXPLORATORY, STATUS_VALIDATED))
        self.assertTrue(transition_allowed(STATUS_VALIDATED, STATUS_STALE))
        with tempfile.TemporaryDirectory() as tmp:
            store = EvidenceStore(Path(tmp) / "ev.sqlite")
            _publish(store, [(_record(evidence_id="EV-u", validation_status=STATUS_UNVALIDATED), STATUS_UNVALIDATED)])
            with self.assertRaises(LabStorageError):
                store.append_status("EV-u", STATUS_VALIDATED, "skip validation")
            with self.assertRaises(LabStorageError):
                store.append_status("EV-u", STATUS_VALIDATING, " ")
            store.append_status("EV-u", STATUS_VALIDATING, "run started")
            with self.assertRaises(LabStorageError):
                store.append_status("EV-missing", STATUS_STALE, "x")
            self.assertEqual(store.status("EV-u"), STATUS_VALIDATING)

    def test_missing_store_is_read_as_unavailable_and_not_created(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "absent.sqlite"
            with self.assertRaises(FileNotFoundError):
                load_evidence_rows(db)
            lab = _tmp_lab(tmp)
            svc = HistoricalEvidenceService(lab, db)
            self.assertEqual((svc.rows(), svc.runs(), svc.detail("EV-x")), ([], (), None))
            self.assertFalse(db.exists())


# ---------------------------------------------------------------------- B/C: patterns and outcomes


class _FixtureMixin:
    _candles: list[Candle] | None = None

    @classmethod
    def fixture_candles(cls) -> list[Candle]:
        if _FixtureMixin._candles is None:
            with tempfile.TemporaryDirectory() as tmp:
                lab = _tmp_lab(tmp)
                info = lab.ensure_engineering_fixture()
                _FixtureMixin._candles = list(lab.assess(info.dataset_id).clean_candles)
        return _FixtureMixin._candles


class PatternTests(_FixtureMixin, unittest.TestCase):
    def test_every_family_registered_with_stable_fingerprints(self) -> None:
        families = {p.family for p in PATTERNS}
        for fam in ("TREND_CONTINUATION", "TREND_REVERSAL", "BREAKOUT", "BREAKDOWN", "RANGE_EXPANSION",
                    "RANGE_CONTRACTION", "VOLATILITY", "MOMENTUM", "PULLBACK_RECOVERY", "TIME_OF_DAY",
                    "STRATEGY_SETUP"):
            self.assertIn(fam, families)
        self.assertEqual(len(REGISTRY), len(PATTERNS))
        for p in PATTERNS:
            self.assertEqual(p.fingerprint(), replace(p).fingerprint())
            self.assertTrue(p.invalidation)

    def test_detection_is_reproducible_and_causal(self) -> None:
        c = self.fixture_candles()
        full = detect(c, PATTERNS, FeatureCache(c, instrument=SYNTHETIC_INSTRUMENT))
        again = detect(c, PATTERNS, FeatureCache(c, instrument=SYNTHETIC_INSTRUMENT))
        self.assertEqual(full, again)
        for cut in (700, 1500):
            part = detect(c[: cut + 1], PATTERNS, FeatureCache(c[: cut + 1], instrument=SYNTHETIC_INSTRUMENT))
            for pid, events in full.items():
                upto = [e for e in events if e.index <= cut]
                self.assertEqual(part[pid], upto, f"{pid}: events up to bar {cut} changed when later bars were removed")
        self.assertTrue(all(full[p.pattern_id] for p in PATTERNS), "every detector fires on the fixture")

    def test_future_candles_do_not_change_past_events(self) -> None:
        c = list(self.fixture_candles())
        cut = 1200
        tampered = c[: cut + 1] + [_bar(b.timestamp, b.open * 1.5, b.high * 1.5, b.low * 1.5, b.close * 1.5)
                                   for b in c[cut + 1:]]
        a = detect(c, PATTERNS, FeatureCache(c, instrument=SYNTHETIC_INSTRUMENT))
        b = detect(tampered, PATTERNS, FeatureCache(tampered, instrument=SYNTHETIC_INSTRUMENT))
        for pid in a:
            self.assertEqual([e for e in a[pid] if e.index <= cut], [e for e in b[pid] if e.index <= cut], pid)


class OutcomeTests(unittest.TestCase):
    def setUp(self) -> None:
        day = date(2026, 3, 2)
        # bar t=2 is the setup; entry at open of bar 3 (= close of bar 2 = 102)
        self.c = _session_bars(day, [100, 101, 102, 102.5, 103.4, 101.0, 104.0, 104.5, 105.0], spread=0.0)
        self.atr = [None, None, 2.0] + [2.0] * 10

    def _m(self, direction=LONG, horizon=4, **cfg):
        ev = SetupEvent("p", "1", 2, self.c[2].timestamp, direction)
        return measure_outcome(self.c, ev, horizon, OutcomeConfig(**cfg), self.atr)

    def test_mfe_mae_forward_and_time_to_outcome_by_hand(self) -> None:
        o = self._m(horizon=4)                      # window bars 3..6: highs 102.5,103.4,103.4,104.0 lows 102,102.5,101,101
        self.assertEqual(o.entry_price, 102.0)
        self.assertAlmostEqual(o.mfe_pct, (104.0 - 102.0) / 102.0 * 100, places=5)
        self.assertAlmostEqual(o.mae_pct, (102.0 - 101.0) / 102.0 * 100, places=5)
        self.assertAlmostEqual(o.forward_return_pct, (104.0 / 102.0 - 1) * 100, places=5)
        self.assertEqual((o.bars_to_favourable, o.bars_to_adverse), (4, None))   # fav level 104, adverse 100
        self.assertEqual(o.result, RESULT_SUCCESS)
        self.assertIsNone(o.net_forward_return_pct)
        self.assertEqual(o.bars_observed, 4)

    def test_short_direction_mirrors_and_adverse_first_is_failure(self) -> None:
        o = self._m(direction=SHORT, horizon=4)      # adverse level 104 reached at bar 6 (k=4), fav 100 never
        self.assertEqual(o.result, RESULT_FAILURE)
        self.assertEqual(o.bars_to_adverse, 4)
        self.assertAlmostEqual(o.mfe_pct, (102.0 - 101.0) / 102.0 * 100, places=5)
        self.assertAlmostEqual(o.forward_return_pct, -(104.0 / 102.0 - 1) * 100, places=5)

    def test_same_bar_touching_both_levels_counts_as_failure(self) -> None:
        neither = self._m(horizon=2, favourable_atr=10.0, adverse_atr=10.0)
        self.assertEqual((neither.result, neither.bars_to_favourable, neither.bars_to_adverse),
                         (RESULT_NEITHER, None, None))
        c = list(self.c)
        c[3] = _bar(c[3].timestamp, 102.0, 103.0, 101.0, 102.0)
        ev = SetupEvent("p", "1", 2, c[2].timestamp, LONG)
        both = measure_outcome(c, ev, 1, OutcomeConfig(), [None, None, 0.5] + [0.5] * 10)
        self.assertEqual((both.bars_to_favourable, both.bars_to_adverse, both.result), (1, 1, RESULT_FAILURE))

    def test_session_boundary_truncation_and_missing_entry(self) -> None:
        self.assertEqual(self._m(horizon=10), EXCLUDE_TRUNCATED)
        kept = self._m(horizon=10, exclude_truncated=False)
        self.assertEqual(kept.bars_observed, 6)
        next_day = _session_bars(date(2026, 3, 3), [110, 111])
        c = self.c + next_day
        ev = SetupEvent("p", "1", len(self.c) - 1, self.c[-1].timestamp, LONG)
        self.assertEqual(measure_outcome(c, ev, 2, OutcomeConfig(), [2.0] * len(c)), EXCLUDE_NO_ENTRY)

    def test_costs_and_slippage_reduce_net_only_when_both_known(self) -> None:
        o = self._m(cost_bps=3.0, slippage_bps=2.0)
        self.assertAlmostEqual(o.net_forward_return_pct, o.forward_return_pct - 2 * (3.0 + 2.0) / 100, places=6)
        self.assertIsNone(self._m(cost_bps=3.0).net_forward_return_pct)
        self.assertEqual(summarise([self._m()], costs_known=False)["net_forward_return_pct"], NET_UNAVAILABLE)

    def test_distributions_percentiles_and_counts_without_probabilities(self) -> None:
        self.assertEqual(percentile([1, 2, 3, 4], 0.25), 1.75)
        self.assertEqual(percentile([5], 0.9), 5.0)
        d = distribution([4, 1, 3, 2, None])
        self.assertEqual((d["n"], d["median"], d["min"], d["max"], d["p75"]), (4, 2.5, 1, 4, 3.25))
        s = summarise([self._m(), self._m(direction=SHORT)], costs_known=False)
        self.assertEqual((s["sample_count"], s["success_count"], s["failure_count"]), (2, 1, 1))
        self.assertFalse(_keys(s) & set(FORBIDDEN_RESULT_KEYS))


class SplitTests(_FixtureMixin, unittest.TestCase):
    def test_regime_and_time_of_day_cells_partition_the_unconditional_cell(self) -> None:
        c = self.fixture_candles()
        cfg = ResearchRunConfig(pattern_ids=("trend_continuation", ENGINE_SETUP_PATTERN_ID))
        patterns = [REGISTRY[p] for p in cfg.pattern_ids]
        feats = FeatureCache(c, instrument=SYNTHETIC_INSTRUMENT)
        cells, _ = build_cells(c, detect(c, patterns, feats), feats, cfg)
        alls = {k: v for k, v in cells.items() if k.regime_key == defs.ALL and k.tod_segment == defs.ALL}
        self.assertTrue(alls)
        for k, outs in alls.items():
            tod = sum(len(v) for kk, v in cells.items() if kk.regime_key == defs.ALL and kk.tod_segment != defs.ALL
                      and (kk.pattern_id, kk.direction, kk.horizon) == (k.pattern_id, k.direction, k.horizon))
            reg = sum(len(v) for kk, v in cells.items() if kk.regime_key != defs.ALL and kk.tod_segment == defs.ALL
                      and (kk.pattern_id, kk.direction, kk.horizon) == (k.pattern_id, k.direction, k.horizon))
            self.assertEqual((tod, reg), (len(outs), len(outs)))
        segs = {k.tod_segment for k in cells}
        self.assertTrue({"OPENING", "MORNING", "MIDDAY", "CLOSING"} & segs)


# ---------------------------------------------------------------------- D: definitions


class DefinitionTests(_FixtureMixin, unittest.TestCase):
    def test_time_of_day_segments(self) -> None:
        def at(h, m):
            return datetime(2026, 3, 2, h, m, tzinfo=IST)
        cases = {(9, 15): "OPENING", (9, 40): "OPENING", (9, 45): "MORNING", (11, 25): "MORNING",
                 (11, 30): "MIDDAY", (14, 25): "MIDDAY", (14, 30): "CLOSING", (15, 25): "CLOSING",
                 (15, 30): defs.SEGMENT_OUTSIDE, (9, 0): defs.SEGMENT_OUTSIDE}
        for (h, m), want in cases.items():
            self.assertEqual(defs.segment_for(at(h, m)), want, (h, m))
        self.assertEqual(defs.segment_for(datetime(2026, 3, 2, 10, 0)), defs.SEGMENT_UNKNOWN)
        self.assertEqual(defs.segment_for(None), defs.SEGMENT_UNKNOWN)
        self.assertEqual(defs.segment_for(datetime(2026, 3, 2, 4, 30, tzinfo=timezone.utc)), "MORNING")

    def test_regime_classification_and_missing_stale_insufficient_data(self) -> None:
        snap = _regime_snapshot()
        self.assertTrue(snap.usable)
        self.assertEqual(snap.key, "trend=BULLISH|momentum=BULLISH|volatility=NORMAL")
        self.assertEqual((snap.range_position, snap.range_width, snap.trend_strength),
                         ("MIDDLE", "WIDE", "ALL_FACTORS_AGREE"))
        self.assertEqual(_regime_snapshot(volatility_pct="0.01").volatility, "LOW")
        self.assertEqual(_regime_snapshot(volatility_pct="0.5").volatility, "HIGH")
        for kw, status in ((dict(quality="INSUFFICIENT"), defs.REGIME_INSUFFICIENT),
                           (dict(quality="UNAVAILABLE"), defs.REGIME_INSUFFICIENT),
                           (dict(quality="INVALID"), defs.REGIME_INVALID),
                           (dict(freshness="STALE"), defs.REGIME_STALE),
                           (dict(volatility_pct="NOT AVAILABLE"), defs.REGIME_INSUFFICIENT)):
            s = _regime_snapshot(**kw)
            self.assertFalse(s.usable)
            self.assertEqual((s.status, s.key), (status, status))
        self.assertEqual(defs.RegimeDefinition().describe()["parameter_status"], defs.PROVISIONAL)
        self.assertNotEqual(defs.RegimeDefinition().fingerprint(),
                            defs.RegimeDefinition(volatility_high_above_pct=0.2).fingerprint())

    def test_research_and_live_classify_identically(self) -> None:
        from src.desk_ops.historical_evidence import descriptor_from_engine

        c = self.fixture_candles()
        research = defs.regime_series(c[:400], instrument="NIFTY 50")
        cfg = UnderlyingConfig()
        for t in (120, 250, 399):
            live_bars = defs._to_market_bars(c[max(0, t - 59): t + 1], "NIFTY 50", "5m")
            ctx = assess_underlying(live_bars, cfg)          # the live path reads 60 bars
            live_intel = _intel(quality=ctx.quality, trend=ctx.factors.get("trend"), momentum=ctx.factors.get("momentum"),
                                bias=ctx.bias, strength=str(ctx.strength), volatility_pct=str(ctx.volatility_pct),
                                last_close=str(ctx.last_close), support=str(ctx.support),
                                resistance=str(ctx.resistance))
            setup = descriptor_from_engine(_decision(), live_intel)
            self.assertEqual(setup.regime.key, research[t].key, t)
            self.assertEqual(setup.regime.to_dict(), research[t].to_dict())


# ---------------------------------------------------------------------- E: validation


class ValidationTests(unittest.TestCase):
    def test_consistent_hypothesis_validates(self) -> None:
        outs, sess = _consistent_outcomes()
        r = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=ValidationConfig(),
                          hypotheses_in_run=1, costs_known=True)
        self.assertEqual(r.status, STATUS_VALIDATED, r.reasons)
        self.assertEqual((r.in_sample["sample_count"], r.out_of_sample["sample_count"]), (70, 30))
        self.assertEqual(r.purged, 0)
        self.assertTrue(all(c.passed for c in r.checks))

    def test_out_of_sample_reversal_is_rejected(self) -> None:
        outs, sess = _consistent_outcomes(oos_value=-0.2, oos_from=35)
        r = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=ValidationConfig(),
                          hypotheses_in_run=1, costs_known=True)
        self.assertEqual(r.status, STATUS_REJECTED)
        self.assertIn("out_of_sample_direction", " ".join(r.reasons))

    def test_overfitting_retention_check_rejects_weak_oos(self) -> None:
        outs, sess = _consistent_outcomes(value=1.0, oos_value=0.1, oos_from=35)
        r = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=ValidationConfig(),
                          hypotheses_in_run=1, costs_known=True)
        self.assertEqual(r.status, STATUS_REJECTED)
        self.assertIn("oos_retention", " ".join(r.reasons))

    def test_multiple_testing_correction_tightens_the_threshold(self) -> None:
        outs, sess = _consistent_outcomes(n_sessions=30, per_session=2)
        cfg = ValidationConfig(min_samples_in_sample=10, min_samples_out_of_sample=10)
        ok = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=cfg, hypotheses_in_run=1,
                           costs_known=True)
        many = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=cfg, hypotheses_in_run=10 ** 6,
                             costs_known=True)
        self.assertEqual(ok.status, STATUS_VALIDATED, ok.reasons)
        self.assertEqual(many.status, STATUS_REJECTED)
        self.assertIn("oos_sign_test_bonferroni", " ".join(many.reasons))
        self.assertAlmostEqual(sign_test_p(3, 0), 0.125)
        self.assertIsNone(sign_test_p(0, 0))

    def test_insufficient_samples_and_missing_costs_are_exploratory(self) -> None:
        outs, sess = _consistent_outcomes(n_sessions=10, per_session=1)
        r = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=ValidationConfig(),
                          hypotheses_in_run=1, costs_known=True)
        self.assertEqual(r.status, STATUS_EXPLORATORY)
        self.assertIn("PROVISIONAL minimum", " ".join(r.reasons))
        outs, sess = _consistent_outcomes()
        r = validate_cell(outs, sessions=sess, hypothesis=Hypothesis("h"), config=ValidationConfig(),
                          hypotheses_in_run=1, costs_known=False)
        self.assertEqual(r.status, STATUS_EXPLORATORY)
        self.assertIn("cost", " ".join(r.reasons))
        self.assertEqual(ValidationConfig().parameter_status, "PROVISIONAL")

    def test_walk_forward_blocks_and_leakage_purge(self) -> None:
        sess = _sessions(25)
        blocks = walk_forward_blocks(sess, 4)
        self.assertEqual(len(blocks), 4)
        for train, test in blocks:
            self.assertTrue(test and max(train) < min(test))
            self.assertFalse(set(train) & set(test))
        outs, s = _consistent_outcomes()
        k = int(len(s) * 0.7)
        leaking = _outcome(s[k - 1], 0.2, exit_session=s[k])        # IS setup observing an OOS candle
        r = validate_cell(outs + [leaking], sessions=s, hypothesis=Hypothesis("h"), config=ValidationConfig(),
                          hypotheses_in_run=1, costs_known=True)
        self.assertEqual(r.purged, 1)
        self.assertEqual(r.in_sample["sample_count"], 70)

    def test_config_and_hypothesis_validation(self) -> None:
        for bad in (dict(is_fraction=0.95), dict(walk_forward_folds=1), dict(alpha=0), dict(min_samples_per_fold=0)):
            with self.assertRaises(HistoricalLabError):
                ValidationConfig(**bad).validate()
        with self.assertRaises(HistoricalLabError):
            Hypothesis(" ").validate()


class PipelineTests(unittest.TestCase):
    def test_end_to_end_on_synthetic_fixture_is_labelled_and_reproducible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lab = _tmp_lab(tmp)
            info = lab.ensure_engineering_fixture()
            store = EvidenceStore(Path(tmp) / "ev.sqlite")
            pipe = EvidencePipeline(lab, store)
            cfg = ResearchRunConfig(pattern_ids=("trend_continuation", ENGINE_SETUP_PATTERN_ID))
            dry1 = pipe.run(info.dataset_id, cfg, publish=False)
            dry2 = pipe.run(info.dataset_id, cfg, publish=False)
            self.assertEqual((dry1.events_by_pattern, dry1.cells_evaluated, dry1.status_counts),
                             (dry2.events_by_pattern, dry2.cells_evaluated, dry2.status_counts))
            self.assertEqual(store.table_counts()["evidence_records"], 0)
            run = pipe.run(info.dataset_id, cfg)
            self.assertTrue(run.published)
            self.assertEqual(set(run.status_counts), {STATUS_EXPLORATORY})      # costs unknown -> never validated
            rows = store.records()
            self.assertEqual(len(rows), run.cells_evaluated)
            for rec, status in rows:
                self.assertEqual(rec.dataset_partition, "SYNTHETIC_TEST_FIXTURE")
                self.assertEqual(rec.instrument, SYNTHETIC_INSTRUMENT)
                self.assertEqual(status, STATUS_EXPLORATORY)
                self.assertIn("SYNTHETIC", " ".join(rec.limitations))
                self.assertFalse(_keys(rec.to_dict()) & set(FORBIDDEN_RESULT_KEYS))
            costed = replace(cfg, outcome=OutcomeConfig(cost_bps=1.0, slippage_bps=1.0))
            run2 = pipe.run(info.dataset_id, costed)
            latest = {r.key(): (r, s) for r, s in store.records() if r.research_run_id == run2.run_id}
            self.assertTrue(all(r.version == 2 and r.lineage_parent for r, _ in latest.values()))
            self.assertTrue(all(store.status(r.lineage_parent) == STATUS_STALE for r, _ in latest.values()))
            self.assertEqual(len(store.runs()), 2)

    def test_revoked_genuine_permission_blocks_a_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lab = _tmp_lab(tmp)
            lab.store.record_permission(PermissionRecord(TEST_SOURCE, PERM_AUTHORISED, REQUIRED_INGESTION_USES,
                                                         "unit-test evidence", lab.store.now_iso()))
            path = _write_csv(Path(tmp), generate_fixture(FixtureSpec(plan=((3, 0.1, 1.0),))))
            info = lab.ingest_csv(path, name="TEST-GEN", source_id=TEST_SOURCE).dataset
            lab.store.record_permission(PermissionRecord(TEST_SOURCE, "BLOCKED", (), "revoked", lab.store.now_iso()))
            with self.assertRaises(HistoricalLabError):
                EvidencePipeline(lab, EvidenceStore(Path(tmp) / "ev.sqlite")).run(info.dataset_id)


# ---------------------------------------------------------------------- F/J: provider


class ProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "ev.sqlite"
        isolation.assert_outside_protected(self, self.db)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_validated_evidence_is_returned_with_provenance_and_no_probabilities(self) -> None:
        _publish(EvidenceStore(self.db), [(_record(), STATUS_VALIDATED)])
        r = _provider(self.db, allow_synthetic=True).lookup(_setup())
        self.assertEqual((r.status, r.label, r.match_level), (LOOKUP_VALIDATED, LABEL_VALIDATED, "UNCONDITIONAL"))
        self.assertTrue(r.validated)
        p = r.primary
        self.assertEqual((p.evidence_id, p.sample_count, p.validation_status), ("EV-test-0001", 2, STATUS_VALIDATED))
        self.assertEqual(p.provenance["source_id"], "QORVEX_M3_SYNTHETIC_FIXTURES")
        self.assertIn("median", p.mfe_pct)
        self.assertTrue(any("SYNTHETIC" in w for w in r.warnings))
        payload = r.to_payload()
        json.dumps(payload)
        self.assertFalse(_keys(payload) & set(FORBIDDEN_RESULT_KEYS))
        self.assertIn("[SYNTHETIC]", r.summary())

    def test_synthetic_evidence_is_never_live_evidence_by_default(self) -> None:
        _publish(EvidenceStore(self.db), [(_record(), STATUS_VALIDATED)])
        r = _provider(self.db).lookup(_setup())
        self.assertEqual(r.status, LOOKUP_INCOMPATIBLE)
        self.assertFalse(r.validated)

    def test_unvalidated_exploratory_and_rejected_are_unavailable(self) -> None:
        store = EvidenceStore(self.db)
        _publish(store, [(_record(evidence_id="EV-e", validation_status=STATUS_EXPLORATORY), STATUS_EXPLORATORY),
                         (_record(evidence_id="EV-r", direction="SHORT", validation_status=STATUS_REJECTED),
                          STATUS_REJECTED)])
        prov = _provider(self.db, allow_synthetic=True)
        e = prov.lookup(_setup())
        self.assertEqual((e.status, e.label), (LOOKUP_UNAVAILABLE, LABEL_EXPLORATORY))
        self.assertFalse(e.validated)
        self.assertEqual(prov.lookup(_setup(direction="SHORT")).status, LOOKUP_UNAVAILABLE)
        self.assertEqual(prov.lookup(None).status, LOOKUP_UNAVAILABLE)

    def test_missing_store_is_unavailable_and_never_created(self) -> None:
        r = _provider(self.db).lookup(_setup())
        self.assertEqual(r.status, LOOKUP_UNAVAILABLE)
        self.assertIn("not present", r.reasons[0])
        self.assertFalse(self.db.exists())

    def test_stale_by_status_and_by_age(self) -> None:
        store = EvidenceStore(self.db)
        _publish(store, [(_record(), STATUS_VALIDATED)])
        store.append_status("EV-test-0001", STATUS_STALE, "dataset superseded")
        self.assertEqual(_provider(self.db, allow_synthetic=True).lookup(_setup()).status, LOOKUP_STALE)
        db2 = Path(self._tmp.name) / "ev2.sqlite"
        _publish(EvidenceStore(db2), [(_record(), STATUS_VALIDATED)])
        old = _provider(db2, allow_synthetic=True, clock=lambda: NOW_UTC + timedelta(days=91)).lookup(_setup())
        self.assertEqual(old.status, LOOKUP_STALE)
        self.assertIn("age", " ".join(old.reasons))

    def test_incompatible_definitions_are_rejected(self) -> None:
        _publish(EvidenceStore(self.db), [
            (_record(evidence_id="EV-1", regime_definition_fingerprint="0" * 16), STATUS_VALIDATED),
            (_record(evidence_id="EV-2", direction="SHORT", pattern_version="0"), STATUS_VALIDATED)])
        prov = _provider(self.db, allow_synthetic=True)
        r1 = prov.lookup(_setup())
        self.assertEqual(r1.status, LOOKUP_INCOMPATIBLE)
        self.assertIn("regime definition", " ".join(r1.reasons))
        self.assertIn("pattern definition", " ".join(prov.lookup(_setup(direction="SHORT")).reasons))
        self.assertEqual(_provider(self.db, allow_synthetic=True).lookup(_setup(instrument="BANKNIFTY")).status,
                         LOOKUP_UNAVAILABLE)

    def test_most_specific_context_wins_and_unusable_live_regime_falls_back(self) -> None:
        snap = _regime_snapshot()
        _publish(EvidenceStore(self.db), [
            (_record(evidence_id="EV-all"), STATUS_VALIDATED),
            (_record(evidence_id="EV-reg", regime_key=snap.key), STATUS_VALIDATED),
            (_record(evidence_id="EV-both", regime_key=snap.key, tod_segment="MORNING"), STATUS_VALIDATED)])
        prov = _provider(self.db, allow_synthetic=True)
        self.assertEqual(prov.lookup(_setup()).primary.evidence_id, "EV-both")
        self.assertEqual(prov.lookup(_setup(tod_segment="CLOSING")).primary.evidence_id, "EV-reg")
        stale_live = prov.lookup(_setup(regime=_regime_snapshot(freshness="STALE")))
        self.assertEqual((stale_live.primary.evidence_id, stale_live.match_level), ("EV-all", "UNCONDITIONAL"))
        self.assertTrue(any("STALE_DATA" in w for w in stale_live.warnings))

    def test_provider_failure_is_explicit_and_never_raises(self) -> None:
        def boom(_):
            raise sqlite3.OperationalError("disk I/O error")
        r = _provider(self.db, loader=boom).lookup(_setup())
        self.assertEqual(r.status, LOOKUP_ERROR)
        self.assertFalse(r.validated)
        _publish(EvidenceStore(self.db), [(_record(), STATUS_VALIDATED)])
        prov = _provider(self.db, allow_synthetic=True)
        self.assertTrue(prov.lookup(_setup()).validated)
        prov._loader = boom
        cached = prov.lookup(_setup())
        self.assertTrue(cached.validated)
        self.assertTrue(any("cached index" in w for w in cached.warnings))
        with mock.patch.object(prov, "_lookup", side_effect=RuntimeError("bug")):
            self.assertEqual(prov.lookup(_setup()).status, LOOKUP_ERROR)

    def test_read_only_access_latency_caching_and_contention(self) -> None:
        store = EvidenceStore(self.db)
        _publish(store, [(_record(), STATUS_VALIDATED)])
        before = (store.table_counts(), self.db.stat().st_size)
        prov = _provider(self.db, allow_synthetic=True, refresh_interval_s=3600)
        loads = Counter()
        real = prov._loader
        prov._loader = lambda p: loads.update(["load"]) or real(p)
        errors: list[str] = []

        def writer():
            try:
                for i in range(15):
                    _publish(store, [(_record(evidence_id=f"EV-w{i}", direction="SHORT", horizon_bars=6 + i),
                                      STATUS_EXPLORATORY)], run_id=f"R-w{i}")
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

        def reader():
            try:
                for _ in range(30):
                    load_evidence_rows(self.db, read_only=True)
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

        threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
        for th in threads:
            th.start()
        t0 = time.perf_counter()
        results = [prov.lookup(_setup()) for _ in range(2000)]
        elapsed = time.perf_counter() - t0
        for th in threads:
            th.join()
        self.assertEqual(errors, [])
        self.assertTrue(all(r.validated for r in results))
        self.assertEqual(loads["load"], 1)                      # precomputed index, no per-lookup database read
        self.assertLess(elapsed / 2000, 0.005)
        self.assertEqual(before[0]["evidence_records"], 1)
        with mock.patch("sqlite3.connect", wraps=sqlite3.connect) as conn:
            prov.refresh(force=True)
            uri = str(conn.call_args[0][0])
        self.assertTrue(uri.startswith("file:") and uri.endswith("?mode=ro"), uri)


# ---------------------------------------------------------------------- G: live integration


class LiveIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db = self.root / "ev.sqlite"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _gate(self, payload) -> Path:
        p = self.root / "gate.json"
        p.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
        return p

    def _validated_provider(self, **kw) -> HistoricalEvidenceProvider:
        _publish(EvidenceStore(self.db), [(_record(), STATUS_VALIDATED)])
        return _provider(self.db, allow_synthetic=True, **kw)

    def test_gate_defaults_to_disabled_and_requires_owner_approval(self) -> None:
        from src.desk_ops import historical_evidence as he

        self.assertEqual(he.read_gate(self.root / "absent.json").mode, he.GATE_DISABLED)
        self.assertEqual(he.read_gate(self._gate("{not json")).mode, he.GATE_DISABLED)
        self.assertEqual(he.read_gate(self._gate({"mode": "SHADOW"})).mode, he.GATE_DISABLED)
        self.assertEqual(he.read_gate(self._gate({"mode": "TURBO", "owner_approved": True})).mode, he.GATE_DISABLED)
        self.assertEqual(he.read_gate(self._gate({"mode": "shadow", "owner_approved": True})).mode, he.GATE_SHADOW)
        self.assertEqual(he.read_gate(self._gate({"mode": "ENFORCE", "owner_approved": True})).mode, he.GATE_ENFORCE)
        self.assertFalse(he.GATE_PATH.exists(), "the production gate file must not be created by this milestone")
        self.assertEqual(he.read_gate().mode, he.GATE_DISABLED)

    def test_disabled_gate_never_consults_the_provider(self) -> None:
        from src.desk_ops import historical_evidence as he

        prov = mock.Mock()
        ev = he.historical_evidence_for(_decision(), _intel(), gate=he.EvidenceGate(he.GATE_DISABLED, "d", "x"),
                                        provider=prov)
        prov.lookup.assert_not_called()
        self.assertEqual((ev.required, ev.validated), (False, None))
        self.assertEqual((ev.context["gate"], ev.context["status"], ev.context["label"]),
                         ("DISABLED", "NOT_CONSULTED", "UNAVAILABLE"))
        r = qualify_decision(_decision(), provider=_SettledInputs(), evidence=ev, now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_QUALIFIED)
        self.assertEqual(r.to_payload()["historical_context"]["gate"], "DISABLED")

    def test_shadow_gate_displays_but_never_changes_the_outcome(self) -> None:
        from src.desk_ops import historical_evidence as he

        gate = he.EvidenceGate(he.GATE_SHADOW, "s", "x")
        missing = he.historical_evidence_for(_decision(), _intel(), gate=gate, provider=_provider(self.db))
        self.assertFalse(missing.required)
        self.assertEqual(missing.context["status"], LOOKUP_UNAVAILABLE)
        self.assertEqual(qualify_decision(_decision(), provider=_SettledInputs(), evidence=missing, now=QNOW).outcome,
                         OUTCOME_QUALIFIED)
        found = he.historical_evidence_for(_decision(), _intel(), gate=gate, provider=self._validated_provider())
        self.assertEqual((found.required, found.validated, found.context["label"]), (False, True, LABEL_VALIDATED))
        self.assertFalse(found.context["influences_qualification"])

    def test_enforce_gate_requires_validated_evidence_and_cannot_upgrade(self) -> None:
        from src.desk_ops import historical_evidence as he

        gate = he.EvidenceGate(he.GATE_ENFORCE, "e", "x")
        none = he.historical_evidence_for(_decision(), _intel(), gate=gate, provider=_provider(self.db))
        r = qualify_decision(_decision(), provider=_SettledInputs(), evidence=none, now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_WAIT)
        self.assertIn("historical evidence not validated", " ".join(r.reasons))
        prov = self._validated_provider()
        ok = he.historical_evidence_for(_decision(), _intel(), gate=gate, provider=prov)
        self.assertEqual(qualify_decision(_decision(), provider=_SettledInputs(), evidence=ok, now=QNOW).outcome,
                         OUTCOME_QUALIFIED)
        for final, setup, want in (("WAIT", "BULLISH_MOMENTUM_SETUP", OUTCOME_POTENTIAL),
                                   ("REJECTED", "BULLISH_MOMENTUM_SETUP", OUTCOME_NO_OPPORTUNITY),
                                   ("WAIT", "NEUTRAL_NO_TRADE", OUTCOME_NO_OPPORTUNITY)):
            d = _decision(final, setup)
            snapshot = dict(vars(d))
            ev = he.historical_evidence_for(d, _intel(), gate=gate, provider=prov)
            self.assertEqual(qualify_decision(d, provider=_SettledInputs(), evidence=ev, now=QNOW).outcome, want)
            self.assertEqual(vars(d), snapshot, "the engine decision is never modified")
        unapproved = _decision(risk="REJECTED")
        self.assertEqual(qualify_decision(unapproved, provider=_SettledInputs(), evidence=ok, now=QNOW).outcome,
                         OUTCOME_WAIT)

    def test_f1_settlement_still_enforced_with_validated_evidence(self) -> None:
        from src.desk_ops import historical_evidence as he

        ok = he.historical_evidence_for(_decision(), _intel(), gate=he.EvidenceGate(he.GATE_ENFORCE, "e", "x"),
                                        provider=self._validated_provider())
        self.assertTrue(ok.validated)
        r = qualify_decision(_decision(), provider=_UnsettledInputs(), evidence=ok, now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_WAIT)
        self.assertIn("inputs not settled", " ".join(r.reasons))
        with self.assertRaises(PaperQualificationError):
            assert_paper_eligible(r)
        stale = qualify_decision(_decision(), provider=_SettledInputs(), evidence=ok, now=QNOW + timedelta(minutes=20))
        self.assertEqual(stale.outcome, OUTCOME_WAIT)

    def test_enforce_fails_closed_on_integration_error(self) -> None:
        from src.desk_ops import historical_evidence as he

        broken = mock.Mock()
        broken.lookup.side_effect = RuntimeError("x")
        ev = he.historical_evidence_for(_decision(), _intel(), gate=he.EvidenceGate(he.GATE_ENFORCE, "e", "x"),
                                        provider=broken)
        self.assertEqual((ev.required, ev.validated, ev.context["status"]), (True, False, LOOKUP_ERROR))
        self.assertEqual(qualify_decision(_decision(), provider=_SettledInputs(), evidence=ev, now=QNOW).outcome,
                         OUTCOME_WAIT)

    def test_live_descriptor_uses_shared_definitions(self) -> None:
        from src.desk_ops.historical_evidence import descriptor_from_engine

        s = descriptor_from_engine(_decision(), _intel())
        self.assertEqual((s.pattern_id, s.direction, s.tod_segment, s.instrument), (ENGINE_SETUP_PATTERN_ID, "LONG",
                                                                                   "MORNING", "NIFTY 50"))
        self.assertEqual(s.regime.key, _regime_snapshot().key)
        self.assertEqual(descriptor_from_engine(_decision(setup="BEARISH_MOMENTUM_SETUP"), _intel()).direction, "SHORT")
        self.assertIsNone(descriptor_from_engine(_decision(setup="NEUTRAL_NO_TRADE"), _intel()))
        self.assertEqual(descriptor_from_engine(_decision(), _intel(freshness_5m="STALE")).regime.status,
                         defs.REGIME_STALE)
        self.assertEqual(descriptor_from_engine(_decision(), None).regime.status, defs.REGIME_INSUFFICIENT)

    def test_engine_qualification_path_reports_disabled_gate_and_survives_failure(self) -> None:
        from src.desk_ops import historical_evidence as he
        from src.desk_ops import settled_qualification as sq
        from src.desktop_app.boundary import qualification_view_from_payload

        with mock.patch.object(he, "GATE_PATH", self.root / "absent.json"):
            r = sq.qualify_engine_decision(_decision(), _intel(), now=QNOW, desk_config_path=None,
                                           provider=_SettledInputs())
        ctx = r.to_payload()["historical_context"]
        self.assertEqual((ctx["gate"], ctx["status"], ctx["influences_qualification"]),
                         ("DISABLED", "NOT_CONSULTED", False))
        self.assertFalse(r.evidence.required)
        with mock.patch.object(he, "historical_evidence_for", side_effect=RuntimeError("boom")):
            r2 = sq.qualify_engine_decision(_decision(), _intel(), now=QNOW, desk_config_path=None,
                                            provider=_SettledInputs())
        self.assertEqual(r2.to_payload()["historical_context"]["status"], "ERROR")
        self.assertFalse(r2.evidence.required)
        prov = self._validated_provider()
        shadow = he.historical_evidence_for(_decision(), _intel(), gate=he.EvidenceGate(he.GATE_SHADOW, "s", "x"),
                                            provider=prov)
        payload = qualify_decision(_decision(), provider=_SettledInputs(), evidence=shadow, now=QNOW).to_payload()
        local = qualification_view_from_payload(payload)
        remote = qualification_view_from_payload(json.loads(json.dumps(payload)))
        self.assertEqual(local, remote)
        self.assertEqual((local.historical_gate, local.historical_label), ("SHADOW", LABEL_VALIDATED))
        self.assertIn("EV-test-0001", local.historical_provenance)
        self.assertIn("SYNTHETIC", local.historical_summary)
        self.assertFalse(local.executable)
        legacy = qualification_view_from_payload({"outcome": "WAIT"})
        self.assertEqual((legacy.historical_gate, legacy.historical_label), ("NOT_REPORTED", "UNAVAILABLE"))

    def test_no_execution_bypass_and_m2_boundary_untouched(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        sources = [REPO / "src" / "desk_ops" / "historical_evidence.py"] + sorted(
            (REPO / "src" / "historical_intelligence").glob("*.py"))
        for path in sources:
            text = path.read_text(encoding="utf-8")
            for token in ("place_order", "modify_order", "cancel_order", "kiteconnect", "src.execution",
                          "feed_admission", "feed_health_gate", "DeskRuntime", "paper_start", "start_session"):
                self.assertNotIn(token, text, f"{path.name} references {token}")
        for path in (REPO / "src" / "monitoring" / "feed_admission.py", REPO / "src" / "desk_ops" / "feed_health_gate.py",
                     REPO / "src" / "desk_ops" / "runtime.py"):
            self.assertNotIn("historical_evidence", path.read_text(encoding="utf-8"), path.name)


# ---------------------------------------------------------------------- I: connector


def _write_csv(folder: Path, rows, *, name="synthetic_source.csv", tz_suffix="", symbol: str | None = None) -> Path:
    path = folder / name
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "open", "high", "low", "close", "volume"] + (["symbol"] if symbol else []))
        for r in rows:
            w.writerow([r.raw_timestamp + tz_suffix, r.open_raw, r.high_raw, r.low_raw, r.close_raw, r.volume_raw]
                       + ([symbol] if symbol else []))
    return path


class ConnectorTests(unittest.TestCase):
    PROV = "SYNTHETIC: generated by historical_intelligence.fixtures (seed 7); engineering test only"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        isolation.assert_outside_protected(self, self.root)
        self.lab = _tmp_lab(self._tmp.name)
        self.store = EvidenceStore(self.root / "ev.sqlite")
        self.conn = DatasetConnector(self.lab, self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _authorise(self, source=TEST_SOURCE) -> None:
        self.lab.store.record_permission(PermissionRecord(source, PERM_AUTHORISED, REQUIRED_INGESTION_USES,
                                                          "unit-test evidence", self.lab.store.now_iso()))

    def _reg(self, path: Path, **kw) -> SourceRegistration:
        args = dict(path=str(path), source_id=TEST_SOURCE, name="TEST-CONN", instrument="SYN-INDEX-FIXTURE",
                    provenance_reference=self.PROV, licence_reference="synthetic; no licence required",
                    synthetic_provenance=True)
        args.update(kw)
        return SourceRegistration(**args)

    def _rows(self, defects=FixtureDefects()):
        return generate_fixture(FixtureSpec(plan=((6, 0.1, 1.0),), defects=defects))

    def test_synthetic_ingest_registers_with_reproducible_manifest(self) -> None:
        self._authorise()
        path = _write_csv(self.root, self._rows())
        r = self.conn.register(self._reg(path))
        self.assertEqual(r.status, REGISTERED, r.reasons)
        self.assertEqual(r.quality["duplicates"] + r.quality["invalid_ohlc"] + r.quality["missing_candles"], 0)
        self.assertEqual(r.manifest_hash, manifest_hash(r.manifest))
        self.assertEqual(manifest_hash({**r.manifest, "registered_at": "later"}), r.manifest_hash)
        self.assertEqual(r.manifest["file_sha256"], r.dataset.file_sha256)
        self.assertTrue(r.manifest["synthetic_provenance"])
        self.assertEqual(len(self.store.manifests()), 1)

    def test_quality_findings_for_invalid_ohlc_duplicates_and_missing_candles(self) -> None:
        self._authorise()
        path = _write_csv(self.root, self._rows(FixtureDefects(invalid_ohlc=True, duplicate_identical=True,
                                                               intraday_gap=True)))
        r = self.conn.register(self._reg(path))
        self.assertEqual(r.status, REGISTERED, r.reasons)
        self.assertGreaterEqual(r.quality["invalid_ohlc"], 1)
        self.assertGreaterEqual(r.quality["duplicates"], 1)
        self.assertGreaterEqual(r.quality["missing_candles"], 1)
        self.assertGreaterEqual(r.quality["excluded_sessions"], 1)

    def test_invalid_timezone_is_rejected(self) -> None:
        self._authorise()
        path = _write_csv(self.root, self._rows(), tz_suffix="+00:00")
        self.assertEqual(self.conn.register(self._reg(path)).status, TIMEZONE_INVALID)
        ok = _write_csv(self.root, self._rows(), name="ok.csv")
        self.assertEqual(self.conn.register(self._reg(ok, declared_timezone="UTC")).status, TIMEZONE_INVALID)
        self.assertEqual(self.lab.store.datasets(), ())

    def test_instrument_mismatch_is_rejected(self) -> None:
        self._authorise()
        path = _write_csv(self.root, self._rows(), symbol="OTHER")
        self.assertEqual(self.conn.register(self._reg(path)).status, INSTRUMENT_MISMATCH)

    def _assert_never_opened(self, reg: SourceRegistration, expected: str) -> None:
        guard = mock.Mock(side_effect=AssertionError("file must not be touched"))
        with mock.patch.object(builtins, "open", guard), mock.patch.object(io, "open", guard), \
                mock.patch.object(Path, "open", guard), mock.patch.object(Path, "is_file", guard), \
                mock.patch.object(Path, "stat", guard), mock.patch.object(Path, "read_bytes", guard):
            r = self.conn.register(reg)
        self.assertEqual(r.status, expected, r.reasons)
        self.assertFalse(r.file_opened)
        guard.assert_not_called()

    def test_missing_provenance_and_denied_permission_never_open_the_file(self) -> None:
        path = self.root / "x.csv"
        self._assert_never_opened(self._reg(path, provenance_reference=""), PROVENANCE_MISSING)
        self._assert_never_opened(self._reg(path, licence_reference=" "), PROVENANCE_MISSING)
        self._assert_never_opened(self._reg(path, source_id="UNREGISTERED_SOURCE"), PERMISSION_BLOCKED)

    def test_restricted_dataset_is_inaccessible(self) -> None:
        self._authorise()
        lookalike = self.root / "NIFTY 50_5minute.csv"          # temp path; the real dataset is never referenced
        self._assert_never_opened(self._reg(lookalike), RESTRICTED_SOURCE_BLOCKED)
        self._assert_never_opened(self._reg(self.root / "other.csv", source_id=HISTORICAL_CSV_SOURCE_ID),
                                  RESTRICTED_SOURCE_BLOCKED)
        self.assertEqual(self.lab.store.datasets(), ())


# ---------------------------------------------------------------------- H: UI


def _qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication(sys.argv)


class UiTests(unittest.TestCase):
    def test_historical_evidence_entry_labels(self) -> None:
        from src.desktop_app.models import QualificationView
        from src.qorvex_ui.screens import _historical_evidence_entry

        self.assertEqual(_historical_evidence_entry(None)[2], "UNAVAILABLE")

        def snap(**kw):
            return SimpleNamespace(qualification=QualificationView(outcome="WAIT", engine_decision="WAIT", **kw))

        label, text, kind = _historical_evidence_entry(snap())
        self.assertEqual((label, kind), ("Historical Evidence", "UNAVAILABLE"))
        self.assertIn("UNAVAILABLE", text)
        _, text, kind = _historical_evidence_entry(snap(historical_gate="SHADOW", historical_status="VALIDATED",
                                                        historical_label="VALIDATED", historical_summary="VALIDATED: n=40",
                                                        historical_provenance="EV-1 v1 | dataset D [GENUINE]"))
        self.assertEqual(kind, "OK")
        self.assertIn("EV-1", text)
        self.assertEqual(_historical_evidence_entry(snap(historical_label="EXPLORATORY"))[2], "AMBER")
        self.assertEqual(_historical_evidence_entry(snap(historical_status="STALE"))[2], "WARN")
        self.assertEqual(_historical_evidence_entry(snap(historical_status="ERROR"))[2], "ERROR")

    def test_lab_evidence_tab_runs_pipeline_and_labels_synthetic(self) -> None:
        _qt_app()
        from src.historical_intelligence.lab_screen import HistoricalIntelligenceLabScreen

        with tempfile.TemporaryDirectory() as tmp:
            isolation.assert_outside_protected(self, tmp)
            s = HistoricalIntelligenceLabScreen(Path(tmp) / "lab.sqlite")
            s.resize(1500, 900)
            s.show()
            s.wait_idle()
            s.tabs.setCurrentIndex(s._evidence_tab_index)
            s.wait_idle()
            self.assertIsNone(s.last_error)
            self.assertIn("No evidence published", s.ev_banner.text())
            self.assertGreaterEqual(s.ev_pattern_table.rowCount(), len(PATTERNS))
            self.assertFalse((Path(tmp) / "historical_evidence.sqlite").exists())
            s.run_evidence_pipeline()
            self.assertIn("Select or load a dataset", s.ev_banner.text())
            s.load_engineering_fixture()
            s.wait_idle()
            s.run_evidence_pipeline()
            s.wait_idle(120000)
            self.assertIsNone(s.last_error)
            self.assertIn("SYNTHETIC", s.ev_banner.text())
            self.assertGreater(s.ev_table.rowCount(), 0)
            statuses = {s.ev_table.item(i, 8).text() for i in range(s.ev_table.rowCount())}
            self.assertEqual(statuses, {STATUS_EXPLORATORY})
            self.assertEqual({s.ev_table.item(i, 15).text() for i in range(s.ev_table.rowCount())}, {"SYNTHETIC"})
            self.assertEqual(s.ev_run_table.rowCount(), 1)
            s.ev_table.selectRow(0)
            self.assertIn("Status history", s.ev_detail.toPlainText())
            self.assertTrue(s.ev_run_btn.isEnabled())
            s.close()


if __name__ == "__main__":
    unittest.main()
