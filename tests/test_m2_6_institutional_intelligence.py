"""Deterministic tests for QORVEX M2.6 Unified Institutional Intelligence.

Every market value in this module is a SYNTHETIC_TEST_FIXTURE created in temporary
directories. No real database, network source, broker or execution component is used.
"""

from __future__ import annotations

import ast
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_isolated_tests import build_child_env, is_withheld, postgres_dependent_tests  # noqa: E402
from src.breadth_intelligence import (  # noqa: E402
    PROV_SYNTHETIC_TEST_FIXTURE as BREADTH_SYN,
    SYNTHETIC_SOURCE_ID as BREADTH_SYN_SOURCE,
    BreadthAnalyticsConfig,
    BreadthResearchService,
    BreadthResearchStore,
    ConstituentMembership,
    PriceObservation,
)
from src.institutional_intelligence import (  # noqa: E402
    BreadthAdapter,
    DatasetQualityAdapter,
    EvidenceBuilder,
    EvidenceCatalogue,
    EvidenceValidationError,
    InstitutionalIntelligenceError,
    InstitutionalIntelligenceService,
    MacroAdapter,
    PriceRegimeAdapter,
    SectorAdapter,
    VolatilityAdapter,
    build_assessment,
)
from src.institutional_intelligence.conflict_analysis import agreement_matrix, detect_conflicts, overall_stance  # noqa: E402
from src.institutional_intelligence.confidence import assess_confidence  # noqa: E402
from src.institutional_intelligence.models import (  # noqa: E402
    AGREE,
    AGREEMENT_UNAVAILABLE,
    CLASS_DERIVED_MEASUREMENT,
    CLASS_GENUINE_OBSERVATION,
    CLASS_SYNTHETIC_FIXTURE,
    CONF_HIGH,
    CONF_LOW,
    CONF_MODERATE,
    CONF_SYNTHETIC,
    CONF_UNAVAILABLE,
    DEPT_BREADTH,
    DEPT_DATASET,
    DEPT_MACRO,
    DEPT_PRICE,
    DEPT_SECTOR,
    DEPT_VOLATILITY,
    FRESH,
    LAYER_DERIVED,
    LAYER_INTERPRETATION,
    LAYER_OBSERVATION,
    MODE_GENUINE,
    MODE_SYNTHETIC,
    PARTIAL_AGREEMENT,
    PROBABILITY_NOT_ESTIMATED,
    PROV_DERIVED,
    PROV_GENUINE_HISTORICAL,
    PROV_SYNTHETIC,
    SCENARIO_ACTIVE_WATCH,
    SCENARIO_INSUFFICIENT,
    SCENARIO_INVALIDATED,
    SCENARIO_NOT_MET,
    STALE,
    STANCE_MIXED,
    STANCE_NEGATIVE,
    STANCE_NEUTRAL,
    STANCE_NOT_DIRECTIONAL,
    STANCE_POSITIVE,
    STANCE_UNINTERPRETED,
    STATUS_AVAILABLE,
    STATUS_PARTIAL,
    STATUS_PERMISSION_BLOCKED,
    STATUS_STALE,
    STATUS_SYNTHETIC_EXCLUDED,
    STATUS_UNAVAILABLE,
    SYNTHETIC_DISCLAIMER,
    DepartmentAssessment,
    DepartmentResult,
    to_utc_iso,
)
from src.institutional_intelligence.scenario_engine import evaluate_scenarios  # noqa: E402
from src.macro_data import MacroDataStore, MacroIngestionService, MacroObservationInput, MacroResearchService  # noqa: E402
from src.market_data.calendar import NseMarketCalendar  # noqa: E402
from src.research_datasets import DatasetBuilder, ResearchDatasetService, ResearchDatasetStore  # noqa: E402
from src.research_datasets.adapters import InMemoryRecordsAdapter  # noqa: E402
from src.research_datasets.models import (  # noqa: E402
    CALENDAR_NSE_SESSIONS,
    PERM_AVAILABLE_AND_AUTHORISED,
    PROV_GENUINE_HISTORICAL as DS_GENUINE,
    PROV_SYNTHETIC_TEST_FIXTURE as DS_SYNTHETIC,
    SOURCE_TYPE_LOCAL_FILE,
    USE_HISTORICAL_REPLAY,
    USE_LOCAL_TEMPORARY_PROCESSING,
    USE_PERMANENT_STORAGE,
    USE_READ,
    USE_RESEARCH,
    DatasetSource,
    DatasetSpec,
    SourcePermission,
)
from src.research_datasets.permissions import SYNTHETIC_SOURCE_ID as DS_SYN_SOURCE, grants  # noqa: E402
from src.sector_intelligence import MODE_HISTORICAL_RESEARCH, QUALITY_VALID, SectorCandle, SectorIntelligenceStore, SectorResearchService  # noqa: E402
from src.volatility_research import (  # noqa: E402
    CLASS_SYNTHETIC_TEST_FIXTURE as VIX_SYN,
    QUALITY_VALID as VIX_VALID,
    VixObservation,
    VolatilityResearchService,
    VolatilityResearchStore,
)


IST = ZoneInfo("Asia/Kolkata")
CLOCK = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
CAL = NseMarketCalendar(verified_date_ranges=[("2026-01-01", "2026-12-31")])
DAYS = (date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16))
AS_OF = datetime(2026, 12, 16, 15, 30, tzinfo=IST)          # just after the last synthetic 5m bar completes
EARLY_AS_OF = datetime(2026, 12, 15, 15, 30, tzinfo=IST)    # one session earlier
SERIES = "SYN_NIFTY"
GENUINE_TEST_SOURCE = "TEST_ONLY_GENUINE_PATH"
EFFECTIVE = "2026-01-01T00:00:00+00:00"
STORE_USES = (USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_PERMANENT_STORAGE, USE_HISTORICAL_REPLAY)
BREADTH_INDEX = "SYN_NIFTY50"
BREADTH_CONFIG = BreadthAnalyticsConfig(min_valid_constituents=3, top_n=2, history_points=6, momentum_lag=3,
                                        participation_return_periods=1, ma_windows=(3,))
SECTORS = ("NIFTY_BANK", "NIFTY_IT", "NIFTY_AUTO", "NIFTY_FMCG", "NIFTY_PHARMA", "NIFTY_METAL",
           "NIFTY_REALTY", "NIFTY_ENERGY", "NIFTY_FIN_SERVICE")
_SECRET_NAMES = ("NIFTY_OPS" + "_DSN", "PAPER_RUNNER_TEST" + "_DSN", "PG" + "PASSWORD", "DATABASE" + "_URL")
_ENV_PATCH = None


def setUpModule() -> None:
    """Withhold database/secret variables for this module only (process-local, restored afterwards)."""
    global _ENV_PATCH
    _ENV_PATCH = mock.patch.dict(os.environ, {}, clear=False)
    _ENV_PATCH.start()
    for name in list(os.environ):
        if is_withheld(name):
            del os.environ[name]


def tearDownModule() -> None:
    if _ENV_PATCH is not None:
        _ENV_PATCH.stop()


# ---------------------------------------------------------------------- synthetic fixtures


def bar_records(days=DAYS, *, slope=Decimal("0.1")):
    """SYNTHETIC_TEST_FIXTURE 5m OHLCV bars: continuous rising zigzag (higher highs and higher lows)."""
    out = []
    steps = (slope * 4, slope * 4, slope * 4, slope * 4, -slope * 3, -slope * 3)
    c = Decimal(100)
    k = 0
    for day in days:
        for i, t in enumerate(CAL.expected_bar_times(day, "5m")):
            o = c
            c = o + steps[k % len(steps)]
            k += 1
            out.append({"series_id": SERIES, "timestamp": t.replace(tzinfo=None).isoformat(), "open": str(o),
                        "high": str(max(o, c) + Decimal("0.1")), "low": str(min(o, c) - Decimal("0.1")),
                        "close": str(c), "volume": str(1000 + i)})
    return out


def dataset_spec(name, source):
    return DatasetSpec(name, f"{name} test dataset", source, (SERIES,), "5m",
                       to_utc_iso(datetime(2026, 12, 14, tzinfo=IST)), to_utc_iso(datetime(2026, 12, 17, tzinfo=IST)),
                       to_utc_iso(CLOCK), "Asia/Kolkata", CALENDAR_NSE_SESSIONS)


def sector_series(sector_id, closes, start):
    return [SectorCandle(sector_id=sector_id, timeframe="1d", timestamp=(start + timedelta(days=i)).isoformat(),
                         open=Decimal(str(c)), high=Decimal(str(c)) + 5, low=Decimal(str(c)) - 5, close=Decimal(str(c)),
                         volume=None, source_id="SYNTHETIC_FIXTURE", observation_mode=MODE_HISTORICAL_RESEARCH,
                         quality_status=QUALITY_VALID) for i, c in enumerate(closes)]


def breadth_ts(day: int) -> str:
    return (AS_OF.astimezone(timezone.utc) - timedelta(days=6 - day)).isoformat()


class Fixtures:
    """Temporary upstream stores populated only with SYNTHETIC_TEST_FIXTURE data."""

    def __init__(self, tmp: Path, *, breadth_returns=None, sector_up=True, vix_values=None) -> None:
        self.ds_store = ResearchDatasetStore(tmp / "datasets.sqlite", clock=lambda: CLOCK, lock_retry_delay_seconds=0.01)
        self.builder = DatasetBuilder(self.ds_store, clock=lambda: CLOCK, calendar=CAL)
        self.datasets = ResearchDatasetService(self.ds_store)
        adapter = InMemoryRecordsAdapter(DS_SYN_SOURCE, bar_records(), provenance=DS_SYNTHETIC)
        self.build_id = self.builder.build(dataset_spec("syn-nifty-5m", DS_SYN_SOURCE), adapter).manifest.build_id

        self.macro_store = MacroDataStore(tmp / "macro.sqlite")
        self.macro_store.register_source(source_id="SYN_MACRO", organisation="Synthetic", name="Synthetic macro fixture",
                                         access_method="FIXTURE", endpoint_url="fixture://none",
                                         licensing_status="SYNTHETIC_TEST_FIXTURE")
        self.macro_store.register_indicator(indicator_id="SYN_PMI", source_id="SYN_MACRO", name="Synthetic PMI",
                                            country="IN", unit="INDEX", frequency="MONTHLY")
        MacroIngestionService(self.macro_store).ingest_observations(
            source_id="SYN_MACRO", indicator_id="SYN_PMI",
            observations=[macro_obs("SYN_PMI", "2026-10", "2026-11-03T05:00:00+00:00", "55.0"),
                          macro_obs("SYN_PMI", "2026-11", "2026-12-02T05:00:00+00:00", "56.5"),
                          macro_obs("SYN_PMI", "2026-12", "2026-12-18T05:00:00+00:00", "40.0")])  # after AS_OF
        self.macro = MacroResearchService(self.macro_store)

        self.sector_store = SectorIntelligenceStore(tmp / "sector.sqlite")
        start = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)
        n = 26
        candles = sector_series("NIFTY_50", [24000 + 10 * i for i in range(n)], start)
        for k, sid in enumerate(SECTORS):
            step = (5 + k) if sector_up else -(5 + k)
            candles += sector_series(sid, [10000 + step * i for i in range(n)], start)
        self.sector_store.ingest_candles(candles)
        self.sector = SectorResearchService(self.sector_store)

        self.vol_store = VolatilityResearchStore(tmp / "vol.sqlite")
        values = vix_values or [12.0 + 0.1 * i for i in range(20)]
        vstart = datetime(2026, 11, 26, 10, 0, tzinfo=timezone.utc)
        self.vol_store.ingest_vix_observations([
            VixObservation(source_id="SYNTHETIC_FIXTURE", instrument="INDIA VIX",
                           observation_timestamp=(vstart + timedelta(days=i)).isoformat(),
                           retrieval_timestamp=CLOCK.isoformat(), timeframe="1d", vix_value=Decimal(f"{v:.2f}"),
                           data_classification=VIX_SYN, quality_status=VIX_VALID, provenance="deterministic_test")
            for i, v in enumerate(values)])
        self.vol = VolatilityResearchService(self.vol_store)

        self.breadth_store = BreadthResearchStore(tmp / "breadth.sqlite", clock=lambda: CLOCK, lock_retry_delay_seconds=0.01)
        self.breadth_store.register_index(BREADTH_INDEX, "Synthetic NIFTY 50 fixture index")
        returns = breadth_returns or {c: [1, 1, 1, 1, 1, 1] for c in "ABCDE"}
        self.breadth_store.ingest_memberships([
            ConstituentMembership(index_id=BREADTH_INDEX, membership_id=f"{c}-1", constituent_id=c, instrument_symbol=c,
                                  instrument_name=f"Synthetic {c}", effective_from=breadth_ts(0), effective_to=None,
                                  source_id=BREADTH_SYN_SOURCE, provenance=BREADTH_SYN, retrieved_at=breadth_ts(0),
                                  published_at=breadth_ts(0), quality_status="VALID") for c in returns])
        prices = []
        for c, rets in returns.items():
            close = Decimal(100)
            for d in range(len(rets) + 1):
                if d:
                    close = (close * (1 + Decimal(str(rets[d - 1])) / 100)).quantize(Decimal("0.000001"))
                prices.append(PriceObservation(instrument_id=c, instrument_kind="CONSTITUENT", timeframe="1d",
                                               observation_timestamp=breadth_ts(d), close=close,
                                               source_id=BREADTH_SYN_SOURCE, provenance=BREADTH_SYN,
                                               retrieved_at=breadth_ts(d), published_at=breadth_ts(d),
                                               quality_status="VALID"))
        self.breadth_store.ingest_prices(prices)
        self.breadth = BreadthResearchService(self.breadth_store, BREADTH_CONFIG)

    def adapters(self, mode):
        return [
            PriceRegimeAdapter(self.datasets, self.build_id, mode=mode),
            MacroAdapter(self.macro, mode=mode, interpretation_map={"SYN_PMI": 1}),
            SectorAdapter(self.sector, mode=mode, horizons=(1, 5, 20)),
            VolatilityAdapter(self.vol, dataset_service=self.datasets, build_id=self.build_id, mode=mode),
            BreadthAdapter(self.breadth, mode=mode, index_id=BREADTH_INDEX),
            DatasetQualityAdapter(self.datasets, (self.build_id,), mode=mode),
        ]


def macro_obs(iid, period, published, value, *, revision=None, quality="VALID"):
    return MacroObservationInput(indicator_id=iid, observation_period=period, publication_timestamp=published,
                                 value=Decimal(value), unit="INDEX", frequency="MONTHLY", source_url="fixture://none",
                                 revision_timestamp=revision, quality_status=quality)


def dept(name, *, status=STATUS_AVAILABLE, stance=STANCE_POSITIVE, condition="X", freshness=FRESH, metrics=None,
         ids=("E1",)):
    return DepartmentAssessment(department=name, status=status, stance=stance, condition=condition,
                                summary=f"{name} {stance}", freshness=freshness, permission_status="TEST",
                                data_mode=MODE_GENUINE, evidence_ids=ids, key_metrics=metrics or {})


class _TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()


# ---------------------------------------------------------------------- evidence model


class EvidenceModelTests(unittest.TestCase):
    def builder(self):
        return EvidenceBuilder(DEPT_PRICE, as_of=to_utc_iso(AS_OF), retrieved_at=to_utc_iso(CLOCK), permission_status="TEST")

    def test_layers_and_classes_are_distinct_and_traceable(self) -> None:
        eb = self.builder()
        o = eb.add(layer=LAYER_OBSERVATION, metric="close", value=Decimal("1"), observation="close 1", source_id="S",
                   provenance=PROV_GENUINE_HISTORICAL, observation_timestamp=to_utc_iso(AS_OF - timedelta(minutes=5)),
                   available_at=to_utc_iso(AS_OF), methodology="fixture")
        d = eb.add(layer=LAYER_DERIVED, metric="ret", value=Decimal("0.5"), observation="ret", source_id="S",
                   provenance=PROV_DERIVED, supports=(o,), methodology="calc")
        i = eb.add(layer=LAYER_INTERPRETATION, metric="stance", value="POSITIVE", observation="reads positive",
                   source_id="S", provenance=PROV_DERIVED, supports=(d,), methodology="rule", stance=STANCE_POSITIVE)
        cat = EvidenceCatalogue(eb.items)
        self.assertEqual([e.evidence_id for e in cat.trace(i)], [i, d, o])
        self.assertEqual(cat.get(o).evidence_class, CLASS_GENUINE_OBSERVATION)
        self.assertEqual(cat.get(d).evidence_class, CLASS_DERIVED_MEASUREMENT)
        self.assertEqual(self.builder().add(layer=LAYER_OBSERVATION, metric="close", value=Decimal("1"),
                                            observation="close 1", source_id="S", provenance=PROV_GENUINE_HISTORICAL,
                                            observation_timestamp=to_utc_iso(AS_OF - timedelta(minutes=5)),
                                            available_at=to_utc_iso(AS_OF), methodology="fixture"), o)

    def test_look_ahead_and_unsupported_conclusions_are_rejected(self) -> None:
        eb = self.builder()
        with self.assertRaisesRegex(EvidenceValidationError, "LOOK_AHEAD"):
            eb.add(layer=LAYER_OBSERVATION, metric="close", value=1, observation="future", source_id="S",
                   provenance=PROV_GENUINE_HISTORICAL, observation_timestamp=to_utc_iso(AS_OF + timedelta(minutes=5)),
                   methodology="fixture")
        with self.assertRaisesRegex(EvidenceValidationError, "LOOK_AHEAD"):
            eb.add(layer=LAYER_OBSERVATION, metric="close", value=1, observation="published later", source_id="S",
                   provenance=PROV_GENUINE_HISTORICAL, observation_timestamp=to_utc_iso(AS_OF),
                   available_at=to_utc_iso(AS_OF + timedelta(hours=1)), methodology="fixture")
        with self.assertRaises(EvidenceValidationError):
            eb.add(layer=LAYER_INTERPRETATION, metric="stance", value="POSITIVE", observation="unsupported",
                   source_id="S", provenance=PROV_DERIVED, methodology="rule")
        with self.assertRaises(EvidenceValidationError):
            eb.add(layer=LAYER_OBSERVATION, metric="close", value=1, observation="derived promoted", source_id="S",
                   provenance=PROV_DERIVED, observation_timestamp=to_utc_iso(AS_OF), methodology="fixture")

    def test_genuine_labelled_items_cannot_rest_on_synthetic_evidence(self) -> None:
        eb = self.builder()
        s = eb.add(layer=LAYER_OBSERVATION, metric="close", value=1, observation="fixture", source_id="S",
                   provenance=PROV_SYNTHETIC, observation_timestamp=to_utc_iso(AS_OF), methodology="fixture")
        eb.add(layer=LAYER_DERIVED, metric="ret", value=1, observation="ret", source_id="S", provenance=PROV_DERIVED,
               supports=(s,), methodology="calc")
        with self.assertRaisesRegex(EvidenceValidationError, "synthetic"):
            EvidenceCatalogue(eb.items)
        self.assertEqual(EvidenceCatalogue(eb.items[:1]).get(s).evidence_class, CLASS_SYNTHETIC_FIXTURE)

    def test_missing_reference_rejected(self) -> None:
        eb = self.builder()
        eb.add(layer=LAYER_DERIVED, metric="ret", value=1, observation="ret", source_id="S", provenance=PROV_DERIVED,
               supports=("PRC:missing:000000000000",), methodology="calc")
        with self.assertRaisesRegex(EvidenceValidationError, "missing"):
            EvidenceCatalogue(eb.items)


# ---------------------------------------------------------------------- synthetic integration


class SyntheticIntegrationTests(_TmpCase):
    def setUp(self) -> None:
        super().setUp()
        self.fx = Fixtures(self.tmp)
        self.service = InstitutionalIntelligenceService(self.fx.adapters(MODE_SYNTHETIC), mode=MODE_SYNTHETIC,
                                                        clock=lambda: CLOCK)

    def test_all_departments_integrate_from_synthetic_fixtures(self) -> None:
        a = self.service.assess(AS_OF)
        self.assertEqual(set(a.departments), {DEPT_PRICE, DEPT_MACRO, DEPT_SECTOR, DEPT_VOLATILITY, DEPT_BREADTH, DEPT_DATASET})
        for name, d in a.departments.items():
            self.assertTrue(d.usable, f"{name}: {d.status} {d.unavailable_reason} {d.limitations}")
        self.assertEqual(a.departments[DEPT_PRICE].stance, STANCE_POSITIVE)
        self.assertEqual(a.departments[DEPT_BREADTH].condition, "BROAD_POSITIVE_PARTICIPATION")
        self.assertEqual(a.departments[DEPT_SECTOR].stance, STANCE_POSITIVE)
        self.assertEqual(a.departments[DEPT_MACRO].stance, STANCE_POSITIVE)
        self.assertEqual(a.departments[DEPT_VOLATILITY].stance, STANCE_NOT_DIRECTIONAL)
        self.assertEqual(a.overall_stance, "ALIGNED_POSITIVE")
        self.assertIn(SYNTHETIC_DISCLAIMER, a.disclaimers)

    def test_every_item_is_synthetic_and_traceable(self) -> None:
        a = self.service.assess(AS_OF)
        self.assertTrue(a.evidence)
        self.assertTrue(all(e.is_synthetic and e.evidence_class == CLASS_SYNTHETIC_FIXTURE for e in a.evidence))
        self.assertEqual(a.quality.genuine_observations + a.quality.derived_measurements, 0)
        self.assertEqual(a.quality.synthetic_items_used, len(a.evidence))
        by_id = a.evidence_by_id()
        for d in a.departments.values():
            for eid in d.evidence_ids:
                self.assertIn(eid, by_id)
        interp = next(e for e in a.evidence if e.metric == "price_directional_condition")
        chain = self.service.trace_evidence(AS_OF, interp.evidence_id)
        self.assertTrue(any(e.layer == LAYER_OBSERVATION for e in chain))

    def test_synthetic_confidence_is_not_applicable(self) -> None:
        c = self.service.confidence_report(AS_OF)
        self.assertEqual((c.data_confidence, c.analytical_confidence), (CONF_SYNTHETIC, CONF_SYNTHETIC))
        self.assertTrue(all(v == CONF_SYNTHETIC for v in c.scenario_confidence.values()))

    def test_no_probabilities_or_targets(self) -> None:
        for s in self.service.scenarios(AS_OF):
            self.assertIsNone(s.probability)
            self.assertIsNone(s.price_target)
            self.assertEqual(s.probability_status, PROBABILITY_NOT_ESTIMATED)
            self.assertTrue(s.invalidation_conditions)
            self.assertTrue(all(c.met is None for c in s.confirmation_conditions))
        s1 = next(s for s in self.service.scenarios(AS_OF) if s.scenario_id == "CONTINUED_POSITIVE_PARTICIPATION")
        self.assertEqual(s1.status, SCENARIO_ACTIVE_WATCH)

    def test_macro_respects_publication_timestamps(self) -> None:
        d = self.service.department_assessment(AS_OF, DEPT_MACRO)
        self.assertEqual(d.key_metrics["indicators"]["SYN_PMI"]["period"], "2026-11")
        early = self.service.department_assessment(datetime(2026, 11, 10, tzinfo=timezone.utc), DEPT_MACRO)
        self.assertEqual(early.key_metrics["indicators"]["SYN_PMI"]["period"], "2026-10")

    def test_historical_as_of_uses_only_prior_evidence(self) -> None:
        late = self.service.assess(AS_OF)
        early = self.service.historical_assessment(EARLY_AS_OF)
        self.assertEqual(early.as_of, to_utc_iso(EARLY_AS_OF))
        for e in early.evidence:
            if e.observation_timestamp:
                self.assertLessEqual(e.observation_timestamp, early.as_of)
            if e.available_at:
                self.assertLessEqual(e.available_at, early.as_of)
            self.assertEqual(e.as_of, early.as_of)
        self.assertNotEqual(early.departments[DEPT_PRICE].key_metrics["data_as_of"],
                            late.departments[DEPT_PRICE].key_metrics["data_as_of"])

    def test_as_of_must_be_explicit_aware_and_not_future(self) -> None:
        with self.assertRaises(InstitutionalIntelligenceError):
            self.service.assess(CLOCK + timedelta(seconds=1))
        with self.assertRaises(InstitutionalIntelligenceError):
            self.service.assess(datetime(2026, 12, 16, 10, 0))
        with self.assertRaises(InstitutionalIntelligenceError):
            self.service.assess(None)

    def test_stale_price_department_is_reported_not_used(self) -> None:
        d = self.service.department_assessment(AS_OF + timedelta(hours=2), DEPT_PRICE)
        self.assertEqual(d.status, STATUS_STALE)
        self.assertNotIn(d.stance, (STANCE_POSITIVE, STANCE_NEGATIVE))

    def test_data_availability_report(self) -> None:
        report = self.service.data_availability_report(AS_OF)
        self.assertEqual(report["mode"], MODE_SYNTHETIC)
        self.assertTrue(all(v["evidence_count"] > 0 for v in report["departments"].values()))

    def test_read_only_upstream_stores(self) -> None:
        before = {p.name: p.stat().st_mtime_ns for p in self.tmp.glob("*.sqlite")}
        self.service.assess(AS_OF)
        self.service.assess(EARLY_AS_OF)
        after = {p.name: p.stat().st_mtime_ns for p in self.tmp.glob("*.sqlite")}
        self.assertEqual(before, after)


class SyntheticConflictIntegrationTests(_TmpCase):
    def test_price_positive_breadth_negative_and_sectors_down(self) -> None:
        fx = Fixtures(self.tmp, breadth_returns={c: [1, 1, 1, -1, -1, -1] for c in "ABCDE"}, sector_up=False)
        svc = InstitutionalIntelligenceService(fx.adapters(MODE_SYNTHETIC), mode=MODE_SYNTHETIC, clock=lambda: CLOCK)
        a = svc.assess(AS_OF)
        ids = {c.conflict_id for c in a.conflicts}
        self.assertIn("PRICE_POSITIVE_BREADTH_DETERIORATING", ids)
        self.assertIn("PRICE_VS_SECTOR_DIRECTION", ids)
        self.assertEqual(a.overall_stance, "MIXED")
        conflict = next(c for c in a.conflicts if c.conflict_id == "PRICE_POSITIVE_BREADTH_DETERIORATING")
        self.assertEqual(set(conflict.departments), {DEPT_PRICE, DEPT_BREADTH})
        self.assertTrue(conflict.resolving_evidence)
        self.assertEqual(set(conflict.observations), {DEPT_PRICE, DEPT_BREADTH})
        s4 = next(s for s in a.scenarios if s.scenario_id == "BREADTH_DETERIORATION")
        self.assertEqual(s4.status, SCENARIO_ACTIVE_WATCH)


# ---------------------------------------------------------------------- genuine mode with only synthetic data


class GenuineModeExclusionTests(_TmpCase):
    def test_synthetic_sources_never_become_genuine_evidence(self) -> None:
        fx = Fixtures(self.tmp)
        svc = InstitutionalIntelligenceService(fx.adapters(MODE_GENUINE), mode=MODE_GENUINE, clock=lambda: CLOCK)
        a = svc.assess(AS_OF)
        self.assertFalse(any(e.is_synthetic for e in a.evidence))
        d = a.departments
        self.assertEqual(d[DEPT_PRICE].status, STATUS_SYNTHETIC_EXCLUDED)
        self.assertEqual(d[DEPT_MACRO].status, STATUS_SYNTHETIC_EXCLUDED)
        self.assertEqual(d[DEPT_SECTOR].status, STATUS_PERMISSION_BLOCKED)
        self.assertEqual(d[DEPT_BREADTH].status, STATUS_PERMISSION_BLOCKED)
        self.assertIn(d[DEPT_VOLATILITY].status, (STATUS_PERMISSION_BLOCKED, STATUS_SYNTHETIC_EXCLUDED))
        self.assertEqual(d[DEPT_DATASET].status, STATUS_SYNTHETIC_EXCLUDED)
        self.assertEqual(a.overall_stance, "INSUFFICIENT_EVIDENCE")
        self.assertEqual(a.confidence.data_confidence, CONF_UNAVAILABLE)
        self.assertEqual(a.confidence.analytical_confidence, CONF_UNAVAILABLE)
        self.assertTrue(all(s.status == SCENARIO_INSUFFICIENT for s in a.scenarios))
        self.assertEqual(a.quality.completeness, "NONE")
        self.assertTrue(a.quality.permission_blocked_departments)

    def test_adapter_mode_mismatch_refused(self) -> None:
        fx = Fixtures(self.tmp)
        with self.assertRaises(InstitutionalIntelligenceError):
            InstitutionalIntelligenceService(fx.adapters(MODE_SYNTHETIC), mode=MODE_GENUINE, clock=lambda: CLOCK)

    def test_assessment_drops_synthetic_items_in_genuine_mode(self) -> None:
        eb = EvidenceBuilder(DEPT_PRICE, as_of=to_utc_iso(AS_OF), retrieved_at=to_utc_iso(CLOCK), permission_status="T")
        eid = eb.add(layer=LAYER_OBSERVATION, metric="close", value=1, observation="fixture", source_id="S",
                     provenance=PROV_SYNTHETIC, observation_timestamp=to_utc_iso(AS_OF), methodology="fixture")
        result = DepartmentResult(dept(DEPT_PRICE, ids=(eid,)), eb.items)
        a, _ = build_assessment(as_of=to_utc_iso(AS_OF), mode=MODE_GENUINE, generated_at=to_utc_iso(CLOCK), results=[result])
        self.assertEqual(a.departments[DEPT_PRICE].status, STATUS_SYNTHETIC_EXCLUDED)
        self.assertEqual(a.quality.synthetic_items_excluded, 1)
        self.assertEqual(a.evidence, ())


# ---------------------------------------------------------------------- genuine paths (test-only authorised sources)


class GenuineMacroTests(_TmpCase):
    def setUp(self) -> None:
        super().setUp()
        store = MacroDataStore(self.tmp / "macro.sqlite")
        store.register_source(source_id="TEST_OFFICIAL", organisation="Test", name="Test-only official source",
                              access_method="FIXTURE", endpoint_url="fixture://none",
                              licensing_status="OFFICIAL_PUBLIC_ATTRIBUTED")
        store.register_indicator(indicator_id="T_PMI", source_id="TEST_OFFICIAL", name="Test PMI", country="IN",
                                 unit="INDEX", frequency="MONTHLY")
        MacroIngestionService(store).ingest_observations(source_id="TEST_OFFICIAL", indicator_id="T_PMI", observations=[
            macro_obs("T_PMI", "2026-10", "2026-11-03T05:00:00+00:00", "55.0"),
            macro_obs("T_PMI", "2026-11", "2026-12-02T05:00:00+00:00", "54.0"),
            macro_obs("T_PMI", "2026-11", "2026-12-02T05:00:00+00:00", "58.0", revision="2026-12-19T05:00:00+00:00",
                      quality="REVISED"),
        ])
        self.svc = MacroResearchService(store)

    def assess(self, as_of, interp=None):
        return MacroAdapter(self.svc, mode=MODE_GENUINE, interpretation_map=interp).assess(as_of, CLOCK)

    def test_revision_after_as_of_is_not_used(self) -> None:
        r = self.assess(AS_OF, {"T_PMI": 1})
        self.assertEqual(r.assessment.key_metrics["indicators"]["T_PMI"]["value"], "54.0")
        self.assertEqual(r.assessment.stance, STANCE_NEGATIVE)
        obs = [e for e in r.evidence if e.layer == LAYER_OBSERVATION]
        self.assertTrue(all(e.evidence_class == CLASS_GENUINE_OBSERVATION for e in obs))
        later = self.assess(datetime(2026, 12, 19, 6, 0, tzinfo=timezone.utc), {"T_PMI": 1})
        self.assertEqual(later.assessment.key_metrics["indicators"]["T_PMI"]["value"], "58.0")
        self.assertEqual(later.assessment.stance, STANCE_POSITIVE)

    def test_without_interpretation_map_stance_is_uninterpreted(self) -> None:
        r = self.assess(AS_OF)
        self.assertEqual(r.assessment.stance, STANCE_UNINTERPRETED)
        self.assertFalse(any(e.layer == LAYER_INTERPRETATION for e in r.evidence))

    def test_nothing_published_yet_is_unavailable(self) -> None:
        r = self.assess(datetime(2026, 11, 1, tzinfo=timezone.utc))
        self.assertEqual(r.assessment.status, STATUS_UNAVAILABLE)
        self.assertEqual(r.evidence, ())


class GenuinePriceTests(_TmpCase):
    def setUp(self) -> None:
        super().setUp()
        self.store = ResearchDatasetStore(self.tmp / "ds.sqlite", clock=lambda: CLOCK, lock_retry_delay_seconds=0.01)
        self.store.register_source(
            DatasetSource(GENUINE_TEST_SOURCE, "test only", SOURCE_TYPE_LOCAL_FILE, "temporary test source"),
            SourcePermission(GENUINE_TEST_SOURCE, PERM_AVAILABLE_AND_AUTHORISED, grants(*STORE_USES), EFFECTIVE,
                             "unit-test evidence", EFFECTIVE))
        builder = DatasetBuilder(self.store, clock=lambda: CLOCK, calendar=CAL)
        adapter = InMemoryRecordsAdapter(GENUINE_TEST_SOURCE, bar_records(), provenance=DS_GENUINE)
        self.build_id = builder.build(dataset_spec("test-genuine", GENUINE_TEST_SOURCE), adapter).manifest.build_id
        self.datasets = ResearchDatasetService(self.store)

    def test_research_use_not_granted_blocks_price(self) -> None:
        r = PriceRegimeAdapter(self.datasets, self.build_id, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_PERMISSION_BLOCKED)
        self.assertEqual(r.evidence, ())

    def test_authorised_genuine_price_evidence(self) -> None:
        self.store.record_permission(SourcePermission(
            GENUINE_TEST_SOURCE, PERM_AVAILABLE_AND_AUTHORISED, grants(*STORE_USES, USE_RESEARCH),
            "2026-12-01T00:00:00+00:00", "research use confirmed (test)", "2026-12-01T00:00:00+00:00"))
        r = PriceRegimeAdapter(self.datasets, self.build_id, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertIn(r.assessment.status, (STATUS_AVAILABLE, STATUS_PARTIAL))
        latest = next(e for e in r.evidence if e.metric == "nifty_latest_close")
        self.assertEqual(latest.evidence_class, CLASS_GENUINE_OBSERVATION)
        self.assertEqual(latest.source_id, GENUINE_TEST_SOURCE)
        self.assertTrue(all(not e.is_synthetic for e in r.evidence))
        synthetic = PriceRegimeAdapter(self.datasets, self.build_id, mode=MODE_SYNTHETIC).assess(AS_OF, CLOCK)
        self.assertEqual(synthetic.assessment.status, STATUS_UNAVAILABLE)


class FakeSectorPermissionTests(unittest.TestCase):
    def overview_row(self, source):
        return SimpleNamespace(sector_id="NIFTY_BANK", latest_timestamp="2026-12-15T00:00:00+00:00", rank=1,
                               source_id=source, observation_mode="HISTORICAL_RESEARCH", is_stale=False,
                               relative_to_nifty_pct={5: 1.0}, horizon_returns_pct={5: 2.0}, momentum_delta_pct=0.1,
                               trend="BULLISH", quality_status="VALID")

    def service(self, perms, rows):
        breadth = SimpleNamespace(participation_regime="BROAD_STRENGTH", evaluated_sectors=len(rows),
                                  outperforming_benchmark=len(rows), underperforming_benchmark=0, unavailable_sectors=0)
        calls = []
        return SimpleNamespace(
            get_source_permissions=lambda: [SimpleNamespace(source_id=s, permission_status=p) for s, p in perms.items()],
            get_relative_strength_overview=lambda **kw: calls.append(kw) or {"sectors": rows, "breadth": breadth},
            calls=calls)

    def test_genuine_without_authorised_source_is_blocked_without_query(self) -> None:
        svc = self.service({"KITE_NSE_INDICES": "AVAILABLE_PERMISSION_UNCONFIRMED"}, [self.overview_row("KITE_NSE_INDICES")])
        r = SectorAdapter(svc, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_PERMISSION_BLOCKED)
        self.assertEqual(svc.calls, [])

    def test_genuine_rows_from_unauthorised_source_blocked(self) -> None:
        svc = self.service({"AUTH": "AVAILABLE_AND_AUTHORISED", "OTHER": "PAID"}, [self.overview_row("OTHER")])
        r = SectorAdapter(svc, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_PERMISSION_BLOCKED)

    def test_genuine_authorised_rows_are_derived_and_cutoff_excludes_incomplete_bar(self) -> None:
        svc = self.service({"AUTH": "AVAILABLE_AND_AUTHORISED"}, [self.overview_row("AUTH")])
        r = SectorAdapter(svc, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_AVAILABLE)
        self.assertTrue(all(e.provenance == PROV_DERIVED for e in r.evidence))
        self.assertEqual(svc.calls[0]["as_of"], AS_OF.astimezone(timezone.utc) - timedelta(days=1))


class FakeVixAndBreadthTests(unittest.TestCase):
    def test_genuine_vix_blocked_without_authorised_source_and_never_reconstructed(self) -> None:
        calls = []
        svc = SimpleNamespace(
            get_source_permissions=lambda: [SimpleNamespace(source_id="KITE_INDIA_VIX", permission_status="UNCONFIRMED")],
            get_vix_analytics=lambda **kw: calls.append(kw) or [],
            get_realised_volatility_report=lambda *a, **k: [])
        r = VolatilityAdapter(svc, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_PERMISSION_BLOCKED)
        self.assertEqual(calls, [])
        self.assertFalse(any(e.metric == "india_vix_level" for e in r.evidence))

    def test_genuine_vix_refuses_synthetic_rows(self) -> None:
        point = SimpleNamespace(timestamp="2026-12-15T10:00:00+00:00", vix_level=14.0, regime="NORMAL_VOLATILITY",
                                pct_change=1.0, is_shock=False, data_classification="SYNTHETIC_TEST_FIXTURE")
        svc = SimpleNamespace(
            get_source_permissions=lambda: [SimpleNamespace(source_id="AUTH_VIX", permission_status="AVAILABLE_AND_AUTHORISED")],
            get_vix_analytics=lambda **kw: [point], get_realised_volatility_report=lambda *a, **k: [])
        r = VolatilityAdapter(svc, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertNotEqual(r.assessment.status, STATUS_AVAILABLE)
        self.assertIn("VIX_REFUSED_SYNTHETIC_ROWS_IN_GENUINE_MODE", r.assessment.limitations)

    def test_genuine_breadth_without_point_in_time_membership(self) -> None:
        unavailable = SimpleNamespace(membership_status="UNAVAILABLE",
                                      membership_reason="NO_AUTHORISED_GENUINE_POINT_IN_TIME_MEMBERSHIP", report=None)
        svc = SimpleNamespace(breadth_regime=lambda *a, **k: unavailable, source_catalogue=lambda: [])
        r = BreadthAdapter(svc, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_PERMISSION_BLOCKED)
        self.assertEqual(r.assessment.unavailable_reason, "NO_AUTHORISED_GENUINE_POINT_IN_TIME_MEMBERSHIP")

    def test_missing_configuration_is_unavailable_not_invented(self) -> None:
        r = PriceRegimeAdapter(None, None, mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual((r.assessment.status, r.evidence), (STATUS_UNAVAILABLE, ()))
        r = DatasetQualityAdapter(None, (), mode=MODE_GENUINE).assess(AS_OF, CLOCK)
        self.assertEqual(r.assessment.status, STATUS_UNAVAILABLE)


class AdapterFailureTests(unittest.TestCase):
    def test_failing_adapter_is_reported_unavailable(self) -> None:
        class Broken:
            department = DEPT_SECTOR
            mode = MODE_GENUINE

            def assess(self, as_of, retrieved_at):
                raise RuntimeError("upstream store missing")

        svc = InstitutionalIntelligenceService([Broken()], mode=MODE_GENUINE, clock=lambda: CLOCK)
        d = svc.department_assessment(AS_OF, DEPT_SECTOR)
        self.assertEqual(d.status, STATUS_UNAVAILABLE)
        self.assertEqual(d.unavailable_reason, "ADAPTER_ERROR:RuntimeError")

    def test_inconsistent_as_of_rejected(self) -> None:
        eb = EvidenceBuilder(DEPT_PRICE, as_of=to_utc_iso(EARLY_AS_OF), retrieved_at=to_utc_iso(CLOCK), permission_status="T")
        eid = eb.add(layer=LAYER_OBSERVATION, metric="close", value=1, observation="x", source_id="S",
                     provenance=PROV_GENUINE_HISTORICAL, observation_timestamp=to_utc_iso(EARLY_AS_OF), methodology="f")
        with self.assertRaises(InstitutionalIntelligenceError):
            build_assessment(as_of=to_utc_iso(AS_OF), mode=MODE_GENUINE, generated_at=to_utc_iso(CLOCK),
                             results=[DepartmentResult(dept(DEPT_PRICE, ids=(eid,)), eb.items)])


# ---------------------------------------------------------------------- agreement, conflicts, scenarios, confidence


class AgreementAndConflictTests(unittest.TestCase):
    def test_pairwise_relationships(self) -> None:
        depts = {DEPT_PRICE: dept(DEPT_PRICE), DEPT_BREADTH: dept(DEPT_BREADTH),
                 DEPT_SECTOR: dept(DEPT_SECTOR, stance=STANCE_MIXED),
                 DEPT_MACRO: dept(DEPT_MACRO, status=STATUS_PERMISSION_BLOCKED)}
        rel = {(p.department_a, p.department_b): p.relationship for p in agreement_matrix(depts)}
        self.assertEqual(rel[(DEPT_PRICE, DEPT_BREADTH)], AGREE)
        self.assertEqual(rel[(DEPT_PRICE, DEPT_SECTOR)], PARTIAL_AGREEMENT)
        self.assertEqual(rel[(DEPT_PRICE, DEPT_MACRO)], AGREEMENT_UNAVAILABLE)
        self.assertEqual(overall_stance(depts), "MIXED")

    def test_meaningfulness_depends_on_quality_and_freshness(self) -> None:
        price = dept(DEPT_PRICE)
        fresh_breadth = dept(DEPT_BREADTH, stance=STANCE_NEGATIVE)
        partial_breadth = dept(DEPT_BREADTH, stance=STANCE_NEGATIVE, status=STATUS_PARTIAL)
        c1 = detect_conflicts({DEPT_PRICE: price, DEPT_BREADTH: fresh_breadth})[0]
        c2 = detect_conflicts({DEPT_PRICE: price, DEPT_BREADTH: partial_breadth})[0]
        self.assertTrue(c1.meaningful)
        self.assertFalse(c2.meaningful)
        self.assertIn("PARTIAL", c2.significance)

    def test_index_positive_most_sectors_underperform_and_volatility_vs_regime(self) -> None:
        depts = {DEPT_PRICE: dept(DEPT_PRICE, condition="SIDEWAYS_RANGE", stance=STANCE_POSITIVE),
                 DEPT_SECTOR: dept(DEPT_SECTOR, stance=STANCE_MIXED, metrics={"underperforming_share": "0.7778"}),
                 DEPT_VOLATILITY: dept(DEPT_VOLATILITY, stance=STANCE_NOT_DIRECTIONAL, condition="EXPANDING")}
        ids = {c.conflict_id for c in detect_conflicts(depts)}
        self.assertIn("INDEX_POSITIVE_MOST_SECTORS_UNDERPERFORM", ids)
        self.assertIn("VOLATILITY_EXPANDING_PRICE_REGIME_STABLE", ids)

    def test_unavailable_departments_produce_no_conflicts(self) -> None:
        depts = {DEPT_PRICE: dept(DEPT_PRICE), DEPT_BREADTH: dept(DEPT_BREADTH, stance=STANCE_NEGATIVE,
                                                                  status=STATUS_PERMISSION_BLOCKED)}
        self.assertEqual(detect_conflicts(depts), ())
        self.assertEqual(overall_stance(depts), "INSUFFICIENT_EVIDENCE")


class ScenarioTests(unittest.TestCase):
    def scen(self, depts, sid):
        return next(s for s in evaluate_scenarios(depts) if s.scenario_id == sid)

    def test_status_rules(self) -> None:
        good = {DEPT_PRICE: dept(DEPT_PRICE), DEPT_BREADTH: dept(DEPT_BREADTH, condition="BROAD_POSITIVE_PARTICIPATION",
                                                                metrics={"breadth_trend": "BREADTH_STABLE", "net_advances": 30}),
                DEPT_SECTOR: dept(DEPT_SECTOR)}
        self.assertEqual(self.scen(good, "CONTINUED_POSITIVE_PARTICIPATION").status, SCENARIO_ACTIVE_WATCH)
        invalidated = dict(good, **{DEPT_BREADTH: dept(DEPT_BREADTH, condition="BROAD_POSITIVE_PARTICIPATION",
                                                       metrics={"breadth_trend": "BREADTH_DETERIORATION", "net_advances": 30})})
        self.assertEqual(self.scen(invalidated, "CONTINUED_POSITIVE_PARTICIPATION").status, SCENARIO_INVALIDATED)
        not_met = dict(good, **{DEPT_PRICE: dept(DEPT_PRICE, stance=STANCE_NEUTRAL)})
        self.assertEqual(self.scen(not_met, "CONTINUED_POSITIVE_PARTICIPATION").status, SCENARIO_NOT_MET)
        missing = {DEPT_PRICE: dept(DEPT_PRICE)}
        self.assertEqual(self.scen(missing, "CONTINUED_POSITIVE_PARTICIPATION").status, SCENARIO_INSUFFICIENT)

    def test_scenarios_reference_evidence_and_never_forecast(self) -> None:
        depts = {DEPT_VOLATILITY: dept(DEPT_VOLATILITY, stance=STANCE_NOT_DIRECTIONAL, condition="EXPANDING",
                                       metrics={"realised_vol_state": "EXPANDING"}, ids=("V1",))}
        s3 = self.scen(depts, "VOLATILITY_EXPANSION")
        self.assertEqual(s3.status, SCENARIO_ACTIVE_WATCH)
        self.assertEqual(s3.supporting_evidence, ("V1",))
        self.assertIsNone(s3.probability)
        self.assertIsNone(s3.price_target)
        self.assertIn("not a forecast", s3.time_horizon)


class ConfidenceTests(unittest.TestCase):
    def confidence(self, depts):
        agreement = agreement_matrix(depts)
        conflicts = detect_conflicts(depts)
        return assess_confidence(mode=MODE_GENUINE, departments=depts, agreement=agreement, conflicts=conflicts,
                                 scenarios=evaluate_scenarios(depts))

    def full(self, **overrides):
        base = {DEPT_PRICE: dept(DEPT_PRICE), DEPT_BREADTH: dept(DEPT_BREADTH), DEPT_SECTOR: dept(DEPT_SECTOR),
                DEPT_VOLATILITY: dept(DEPT_VOLATILITY, stance=STANCE_NOT_DIRECTIONAL),
                DEPT_MACRO: dept(DEPT_MACRO, stance=STANCE_UNINTERPRETED)}
        base.update(overrides)
        return base

    def test_full_agreement_is_high(self) -> None:
        c = self.confidence(self.full())
        self.assertEqual((c.data_confidence, c.analytical_confidence), (CONF_HIGH, CONF_HIGH))
        self.assertTrue(all(v in (CONF_MODERATE, CONF_LOW) for v in c.scenario_confidence.values() if v != CONF_UNAVAILABLE))
        self.assertTrue(c.explanation)

    def test_missing_and_blocked_evidence_lowers_confidence(self) -> None:
        c = self.confidence(self.full(**{DEPT_SECTOR: dept(DEPT_SECTOR, status=STATUS_PERMISSION_BLOCKED),
                                        DEPT_MACRO: dept(DEPT_MACRO, status=STATUS_UNAVAILABLE)}))
        self.assertEqual(c.data_confidence, CONF_MODERATE)
        self.assertTrue(any(f.name.startswith("PERMISSION_BLOCKED") for f in c.factors))

    def test_missing_price_caps_and_stale_downgrades(self) -> None:
        c = self.confidence(self.full(**{DEPT_PRICE: dept(DEPT_PRICE, status=STATUS_UNAVAILABLE)}))
        self.assertEqual(c.data_confidence, CONF_LOW)
        c2 = self.confidence(self.full(**{DEPT_MACRO: dept(DEPT_MACRO, status=STATUS_STALE, freshness=STALE)}))
        self.assertEqual(c2.data_confidence, CONF_MODERATE)

    def test_meaningful_conflict_reduces_analytical_confidence(self) -> None:
        c = self.confidence(self.full(**{DEPT_BREADTH: dept(DEPT_BREADTH, stance=STANCE_NEGATIVE)}))
        self.assertEqual(c.data_confidence, CONF_HIGH)
        self.assertEqual(c.analytical_confidence, CONF_LOW)

    def test_synthetic_excluded_never_adds_confidence(self) -> None:
        a = self.confidence(self.full(**{DEPT_SECTOR: dept(DEPT_SECTOR, status=STATUS_SYNTHETIC_EXCLUDED)}))
        b = self.confidence(self.full(**{DEPT_SECTOR: dept(DEPT_SECTOR, status=STATUS_UNAVAILABLE)}))
        self.assertEqual(a.data_confidence, b.data_confidence)

    def test_no_numeric_confidence(self) -> None:
        c = self.confidence(self.full())
        for v in (c.data_confidence, c.analytical_confidence, *c.scenario_confidence.values()):
            self.assertIsInstance(v, str)
            self.assertFalse(any(ch.isdigit() for ch in v))


# ---------------------------------------------------------------------- isolation


class IsolationTests(unittest.TestCase):
    FORBIDDEN = ("src.execution", "src.desk_ops", "src.risk", "src.integrations", "src.desktop_app", "src.qorvex_ui",
                 "src.paper_trading", "src.trade_decision", "src.decision", "psycopg", "kiteconnect", "requests",
                 "urllib", "socket", "http")

    def test_module_has_no_execution_risk_broker_db_or_network_imports(self) -> None:
        for path in (ROOT / "src" / "institutional_intelligence").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    for bad in self.FORBIDDEN:
                        self.assertFalse(name == bad or name.startswith(bad + "."), f"{path.name} imports {name}")

    def test_service_exposes_no_write_or_execution_methods(self) -> None:
        for name in dir(InstitutionalIntelligenceService):
            self.assertFalse(name.startswith(("ingest", "register", "record", "place", "submit", "order", "execute")), name)

    def test_test_process_has_no_database_or_secret_variables(self) -> None:
        for name in os.environ:
            self.assertFalse(is_withheld(name), name)

    def test_child_env_withholds_names_without_leaking_values(self) -> None:
        dummy = {n: "dummy-value-not-a-secret" for n in _SECRET_NAMES}
        dummy.update({"KITE_ACCESS_" + "TOKEN": "x", "EIA_API" + "_KEY": "y", "PATH": "/bin", "HOME": "/h"})
        original = dict(dummy)
        child, withheld = build_child_env(dummy)
        self.assertEqual(dummy, original)
        self.assertEqual(set(child) - {"PYTHONDONTWRITEBYTECODE", "QORVEX_ISOLATED_TEST_RUN", "QT_QPA_PLATFORM"}, {"PATH", "HOME"})
        self.assertEqual(child.get("QT_QPA_PLATFORM"), "offscreen")
        self.assertEqual(set(withheld), set(dummy) - {"PATH", "HOME"})
        self.assertNotIn("dummy-value-not-a-secret", " ".join(withheld))

    def test_postgres_dependent_tests_are_identified_statically(self) -> None:
        deps = postgres_dependent_tests()
        self.assertNotIn("test_m2_6_institutional_intelligence", deps)
        self.assertIn("test_nifty_intelligence_pipeline", deps)

    def test_postgres_connect_is_never_called(self) -> None:
        try:
            import psycopg  # noqa: F401
        except ImportError:
            self.skipTest("psycopg not installed")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                mock.patch("psycopg" + ".connect", side_effect=AssertionError("PostgreSQL must not be used")) as connect:
            fx = Fixtures(Path(tmp))
            InstitutionalIntelligenceService(fx.adapters(MODE_SYNTHETIC), mode=MODE_SYNTHETIC, clock=lambda: CLOCK).assess(AS_OF)
            connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
