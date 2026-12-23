"""Focused tests for QORVEX M2.5 Reproducible Dataset Builder & Quality Certification.

All data here is deterministic synthetic fixture data in temporary SQLite files. Sources named
TEST_ONLY_* are registered only inside the temporary store to exercise the genuine-partition code
path; their values are fabricated and are never market evidence.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from zoneinfo import ZoneInfo

from src.market_data.calendar import NseMarketCalendar
from src.research_datasets import DatasetBuilder, ResearchDatasetService, ResearchDatasetStore
from src.research_datasets.adapters import (
    BreadthStoreAdapter,
    CsvOhlcAdapter,
    InMemoryRecordsAdapter,
    SectorStoreAdapter,
    VolatilityStoreAdapter,
)
from src.research_datasets.builder import (
    REBUILD_ADAPTER_MISMATCH,
    REBUILD_CONTENT_DIFFERS,
    REBUILD_REPRODUCED,
    REBUILD_SOURCE_CHANGED,
)
from src.research_datasets.manifest import canonical_json, canonical_value, content_hash
from src.research_datasets.models import (
    ALL_PURPOSES,
    BUILD_BUILT,
    BUILD_PERMISSION_BLOCKED,
    BUILD_PROVENANCE_REJECTED,
    BUILD_SOURCE_UNAVAILABLE,
    CALENDAR_MONTHLY,
    CALENDAR_NSE_SESSIONS,
    CERT_CERTIFIED,
    CERT_CERTIFIED_WITH_LIMITATIONS,
    CERT_INSUFFICIENT_DATA,
    CERT_PERMISSION_BLOCKED,
    CERT_REJECTED,
    CERT_SYNTHETIC_ONLY,
    CHECK_FAIL,
    CHECK_PASS,
    CHECK_WARN,
    FAMILY_BREADTH_PRICES,
    FAMILY_MACRO_VALUE,
    FAMILY_OHLC,
    PARTITION_GENUINE,
    PARTITION_SYNTHETIC,
    PERM_AVAILABLE_AND_AUTHORISED,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_BLOCKED,
    PERM_NOT_AVAILABLE,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    PROV_GENUINE_HISTORICAL,
    PROV_SYNTHETIC_TEST_FIXTURE,
    PURPOSE_BREADTH,
    PURPOSE_HISTORICAL_QUANT,
    PURPOSE_MACRO,
    PURPOSE_PRICE_STRUCTURE,
    PURPOSE_SECTOR_RELATIVE_STRENGTH,
    PURPOSE_TREND_REGIME,
    PURPOSE_VOLUME_VWAP,
    SOURCE_TYPE_LOCAL_FILE,
    USE_HISTORICAL_REPLAY,
    USE_LOCAL_TEMPORARY_PROCESSING,
    USE_PERMANENT_STORAGE,
    USE_READ,
    USE_REDISTRIBUTION,
    USE_RESEARCH,
    DatasetObservation,
    DatasetSource,
    DatasetSpec,
    DatasetStorageError,
    DatasetValidationError,
    SourceExtract,
    SourcePermission,
    to_utc_iso,
)
from src.research_datasets.permissions import HISTORICAL_CSV_SOURCE_ID, SYNTHETIC_SOURCE_ID, grants


CLOCK = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
IST = ZoneInfo("Asia/Kolkata")
CAL = NseMarketCalendar(verified_date_ranges=[("2026-01-01", "2026-12-31")])
DAYS = (date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16))
SERIES = "SYN_NIFTY"
GENUINE_TEST_SOURCE = "TEST_ONLY_GENUINE_PATH"
EFFECTIVE = "2026-01-01T00:00:00+00:00"
STORE_USES = (USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_PERMANENT_STORAGE, USE_HISTORICAL_REPLAY)


def bar_records(days=DAYS, *, series=SERIES, volume=lambda i: 1000 + i, skip=frozenset(), revision=None):
    """Deterministic 5m OHLCV bars on the NSE schedule. `skip` holds (day, bar_index) pairs."""
    out = []
    for day in days:
        for i, t in enumerate(CAL.expected_bar_times(day, "5m")):
            if (day, i) in skip:
                continue
            o = Decimal(100) + Decimal(i) / 10
            c = o + Decimal("0.05")
            rec = {
                "series_id": series,
                "timestamp": t.replace(tzinfo=None).isoformat(),
                "open": str(o),
                "high": str(c + Decimal("0.1")),
                "low": str(o - Decimal("0.1")),
                "close": str(c),
                "volume": None if volume is None else str(volume(i)),
            }
            if revision is not None:
                rec["revision"] = revision
            out.append(rec)
    return out


def make_spec(name="syn-nifty-5m", source=SYNTHETIC_SOURCE_ID, *, series=(SERIES,), start=None, end=None,
              as_of=CLOCK, timeframe="5m", calendar=CALENDAR_NSE_SESSIONS, tz="Asia/Kolkata"):
    start = start or datetime(2026, 12, 14, tzinfo=IST)
    end = end or datetime(2026, 12, 17, tzinfo=IST)
    return DatasetSpec(name, f"{name} test dataset", source, tuple(series), timeframe, to_utc_iso(start),
                       to_utc_iso(end), to_utc_iso(as_of), tz, calendar)


def synthetic_adapter(records, **kw):
    return InMemoryRecordsAdapter(SYNTHETIC_SOURCE_ID, records, provenance=PROV_SYNTHETIC_TEST_FIXTURE, **kw)


class StaticAdapter:
    """Returns a prepared extract and counts calls (proves the gate runs before extraction)."""

    def __init__(self, source_id, extract, family=FAMILY_OHLC):
        self.source_id = source_id
        self.family = family
        self._extract = extract
        self.calls = 0

    def descriptor(self):
        return {"adapter": "StaticAdapter"}

    def extract(self, **_kw):
        self.calls += 1
        return self._extract


def obs(series, ts_iso, available_at, provenance, source, close="100", revision="1"):
    vals = (("close", Decimal(close)), ("high", Decimal(close)), ("low", Decimal(close)), ("open", Decimal(close)),
            ("volume", Decimal("10")))
    return DatasetObservation(series, to_utc_iso(ts_iso), None if available_at is None else to_utc_iso(available_at),
                              vals, provenance, source, revision, "VALID")


class DatasetTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp = Path(self._tmp.name)
        self.db_path = self.tmp / "datasets_test.sqlite"
        self.store = ResearchDatasetStore(self.db_path, clock=lambda: CLOCK, lock_retry_delay_seconds=0.01)
        self.builder = DatasetBuilder(self.store, clock=lambda: CLOCK, calendar=CAL)
        self.service = ResearchDatasetService(self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def register(self, source_id=GENUINE_TEST_SOURCE, status=PERM_AVAILABLE_AND_AUTHORISED, uses=STORE_USES):
        self.store.register_source(
            DatasetSource(source_id, f"{source_id} (test only)", SOURCE_TYPE_LOCAL_FILE, "temporary test source"),
            SourcePermission(source_id, status, grants(*uses), EFFECTIVE, "unit-test evidence", EFFECTIVE),
        )

    def genuine_adapter(self, records, source_id=GENUINE_TEST_SOURCE, **kw):
        return InMemoryRecordsAdapter(source_id, records, provenance=PROV_GENUINE_HISTORICAL, **kw)

    def certs(self, build_id, **kw):
        return {a.purpose: a for a in self.builder.certify(build_id, **kw)}


class PermissionTests(DatasetTestCase):
    def test_default_sources_seeded_fail_closed(self) -> None:
        ids = {s.source_id for s in self.store.list_sources()}
        self.assertIn(HISTORICAL_CSV_SOURCE_ID, ids)
        self.assertIn(SYNTHETIC_SOURCE_ID, ids)
        csv_status = self.service.permission_status(HISTORICAL_CSV_SOURCE_ID)
        self.assertEqual(csv_status["permission_status"], PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertFalse(any(csv_status["uses"].values()))
        self.assertEqual(self.service.permission_status("M2_4_CONSTITUENT_PRICES")["permission_status"],
                         PERM_PAID_SUBSCRIPTION_REQUIRED)
        self.assertFalse(self.service.permission_status(SYNTHETIC_SOURCE_ID)["uses"][USE_REDISTRIBUTION])
        ResearchDatasetStore(self.db_path, clock=lambda: CLOCK)
        self.assertEqual(self.store.table_count("dataset_permissions"), len(ids))

    def test_csv_findings_recorded_unchanged(self) -> None:
        findings = self.service.source_provenance(HISTORICAL_CSV_SOURCE_ID)["known_findings"]
        for fact in ("204,167 rows", "100% zero volume", "Unsuitable for volume/VWAP", "Licensing UNKNOWN",
                     "8 intraday gap sessions", "22 short/partial sessions"):
            self.assertIn(fact, findings)

    def test_csv_source_blocked_before_extract(self) -> None:
        spy = StaticAdapter(HISTORICAL_CSV_SOURCE_ID, SourceExtract(HISTORICAL_CSV_SOURCE_ID, FAMILY_OHLC, True))
        for persist in (True, False):
            result = self.builder.build(make_spec("csv", HISTORICAL_CSV_SOURCE_ID), spy, persist=persist)
            self.assertEqual(result.status, BUILD_PERMISSION_BLOCKED)
            self.assertIn(USE_READ, result.permission.denied_uses)
        self.assertEqual(spy.calls, 0)
        self.assertEqual(self.store.table_count("dataset_builds"), 0)

    def test_non_authorised_states_block(self) -> None:
        self.register("TEST_ONLY_BLOCKED", PERM_BLOCKED, STORE_USES)
        self.register("TEST_ONLY_NOT_AVAILABLE", PERM_NOT_AVAILABLE, STORE_USES)
        self.register("TEST_ONLY_UNCONFIRMED", PERM_AVAILABLE_PERMISSION_UNCONFIRMED, STORE_USES)
        for source_id in ("TEST_ONLY_BLOCKED", "TEST_ONLY_NOT_AVAILABLE", "TEST_ONLY_UNCONFIRMED",
                          "M2_4_CONSTITUENT_PRICES", "M2_2_SECTOR_FEEDS", "KITE_NIFTY_POSTGRES_BARS", "UNREGISTERED"):
            spy = StaticAdapter(source_id, SourceExtract(source_id, FAMILY_OHLC, True))
            result = self.builder.build(make_spec("x", source_id), spy)
            self.assertEqual(result.status, BUILD_PERMISSION_BLOCKED, source_id)
            self.assertEqual(spy.calls, 0, source_id)

    def test_each_use_is_granted_separately(self) -> None:
        self.register(uses=(USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_HISTORICAL_REPLAY))
        spec = make_spec("per-use", GENUINE_TEST_SOURCE)
        blocked = self.builder.build(spec, self.genuine_adapter(bar_records()))
        self.assertEqual(blocked.status, BUILD_PERMISSION_BLOCKED)
        self.assertEqual(blocked.permission.denied_uses, (USE_PERMANENT_STORAGE,))
        preview = self.builder.build(spec, self.genuine_adapter(bar_records()), persist=False)
        self.assertEqual(preview.status, BUILD_BUILT)
        self.assertFalse(preview.persisted)
        self.assertEqual(self.store.table_count("dataset_builds"), 0)
        self.assertFalse(preview.manifest.permission_evidence["research_use_allowed"])

    def test_genuine_historical_requires_replay_grant(self) -> None:
        self.register(uses=(USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_PERMANENT_STORAGE, USE_RESEARCH))
        result = self.builder.build(make_spec("replay", GENUINE_TEST_SOURCE), self.genuine_adapter(bar_records()))
        self.assertEqual(result.status, BUILD_PERMISSION_BLOCKED)
        self.assertIn(USE_HISTORICAL_REPLAY, result.permission.denied_uses)

    def test_permission_history_is_append_only(self) -> None:
        self.register()
        self.store.record_permission(SourcePermission(
            GENUINE_TEST_SOURCE, PERM_AVAILABLE_AND_AUTHORISED, grants(*STORE_USES, USE_RESEARCH),
            "2026-12-01T00:00:00+00:00", "second review", "2026-12-01T00:00:00+00:00"))
        self.assertEqual(len(self.store.permission_history(GENUINE_TEST_SOURCE)), 2)
        self.assertTrue(self.service.permission_status(GENUINE_TEST_SOURCE)["uses"][USE_RESEARCH])
        with closing_conn(self.db_path) as conn, self.assertRaises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM dataset_permissions")


class closing_conn:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        self.conn.close()
        return False


class ProvenanceTests(DatasetTestCase):
    def test_synthetic_source_rejects_genuine_rows(self) -> None:
        adapter = InMemoryRecordsAdapter(SYNTHETIC_SOURCE_ID, bar_records(), provenance=PROV_GENUINE_HISTORICAL)
        self.assertEqual(self.builder.build(make_spec(), adapter).status, BUILD_PROVENANCE_REJECTED)

    def test_genuine_source_rejects_synthetic_rows(self) -> None:
        self.register()
        records = bar_records()
        records[5]["provenance"] = PROV_SYNTHETIC_TEST_FIXTURE
        result = self.builder.build(make_spec("mixed", GENUINE_TEST_SOURCE), self.genuine_adapter(records))
        self.assertEqual(result.status, BUILD_PROVENANCE_REJECTED)
        self.assertEqual(self.store.table_count("dataset_builds"), 0)

    def test_partitions_are_separate(self) -> None:
        self.register(uses=STORE_USES + (USE_RESEARCH,))
        syn = self.builder.build(make_spec("nifty"), synthetic_adapter(bar_records()))
        gen = self.builder.build(make_spec("nifty", GENUINE_TEST_SOURCE), self.genuine_adapter(bar_records()))
        self.assertEqual(syn.manifest.data_partition, PARTITION_SYNTHETIC)
        self.assertTrue(syn.manifest.dataset_id.startswith("synthetic-"))
        self.assertEqual(gen.manifest.data_partition, PARTITION_GENUINE)
        self.assertNotEqual(syn.manifest.dataset_id, gen.manifest.dataset_id)
        self.assertEqual([d["dataset_id"] for d in self.service.catalogue()], [gen.manifest.dataset_id])
        self.assertEqual(len(self.service.catalogue(include_synthetic=True)), 2)
        self.assertEqual(syn.manifest.provenance_classifications, (PROV_SYNTHETIC_TEST_FIXTURE,))
        self.assertEqual(gen.manifest.provenance_classifications, (PROV_GENUINE_HISTORICAL,))

    def test_unavailable_source_is_not_filled(self) -> None:
        self.register()
        empty = StaticAdapter(GENUINE_TEST_SOURCE, SourceExtract(GENUINE_TEST_SOURCE, FAMILY_OHLC, False,
                                                                 unavailable_reason="NO_OBSERVATIONS_IN_SOURCE"))
        result = self.builder.build(make_spec("empty", GENUINE_TEST_SOURCE), empty)
        self.assertEqual(result.status, BUILD_SOURCE_UNAVAILABLE)
        missing_csv = CsvOhlcAdapter(self.tmp / "absent.csv", source_id=GENUINE_TEST_SOURCE, series_id=SERIES,
                                     provenance=PROV_GENUINE_HISTORICAL)
        result = self.builder.build(make_spec("absent", GENUINE_TEST_SOURCE), missing_csv)
        self.assertEqual((result.status, result.reason), (BUILD_SOURCE_UNAVAILABLE, "FILE_NOT_FOUND"))
        self.assertEqual(self.store.table_count("dataset_builds"), 0)


class ManifestTests(DatasetTestCase):
    def test_manifest_creation(self) -> None:
        result = self.builder.build(make_spec(), synthetic_adapter(bar_records()))
        m = result.manifest
        self.assertEqual(result.status, BUILD_BUILT)
        self.assertTrue(result.persisted)
        self.assertEqual((m.row_count, m.expected_observation_count, m.missing_observation_count), (225, 225, 0))
        self.assertEqual(m.build_version, 1)
        self.assertEqual(m.builder_version, "m2.5.0")
        self.assertRegex(m.content_hash, r"^[0-9a-f]{64}$")
        self.assertRegex(m.config_hash, r"^[0-9a-f]{64}$")
        self.assertEqual(m.source_revision_ids, {SERIES: ("1",)})
        self.assertEqual(m.first_observation, to_utc_iso(datetime(2026, 12, 14, 9, 15, tzinfo=IST)))
        self.assertEqual(m.last_observation, to_utc_iso(datetime(2026, 12, 16, 15, 25, tzinfo=IST)))
        self.assertEqual(m.permission_evidence["permission_status"], PERM_AVAILABLE_AND_AUTHORISED)
        self.assertEqual(m.quality_status, CHECK_PASS)
        self.assertEqual(self.service.manifest(m.build_id), m)
        self.assertEqual(len(self.store.load_observations(m.build_id)), 225)
        self.assertEqual([s.operation for s in self.service.lineage(m.build_id)][:2], ["PERMISSION_GATE", "EXTRACT"])
        self.assertEqual(self.service.content_hash(m.build_id)["content_hash"], m.content_hash)

    def test_invalid_specs_rejected(self) -> None:
        adapter = synthetic_adapter(bar_records())
        with self.assertRaises(DatasetValidationError):
            self.builder.build(make_spec(as_of=CLOCK + timedelta(seconds=1)), adapter)
        with self.assertRaises(DatasetValidationError):
            self.builder.build(make_spec(start=datetime(2026, 12, 17, tzinfo=IST)), adapter)
        with self.assertRaises(DatasetValidationError):
            self.builder.build(make_spec(series=()), adapter)
        with self.assertRaises(DatasetValidationError):
            self.builder.build(make_spec(calendar="LUNAR"), adapter)


class QualityTests(DatasetTestCase):
    def build_quality(self, records, **spec_kw):
        result = self.builder.build(make_spec(**spec_kw), synthetic_adapter(records), persist=False)
        self.assertEqual(result.status, BUILD_BUILT)
        return result, result.quality

    def test_structural_validation(self) -> None:
        records = bar_records(days=DAYS[:1])
        records[1]["timestamp"] = "not-a-time"
        records[2]["close"] = "abc"
        records[3]["close"] = None
        records.append(dict(records[10]))
        conflicting = dict(records[20])
        conflicting["close"] = "999"
        records.append(conflicting)
        result, q = self.build_quality(records)
        self.assertEqual(q.check("STRUCT_INVALID_TIMESTAMPS").status, CHECK_FAIL)
        self.assertEqual(q.check("STRUCT_DATA_TYPES").status, CHECK_FAIL)
        self.assertEqual(q.check("STRUCT_REQUIRED_FIELDS").metrics["missing_required_values"], 1)
        dup = q.check("STRUCT_DUPLICATES")
        self.assertEqual((dup.status, dup.metrics["exact_duplicates_collapsed"], dup.metrics["conflicting_keys_excluded"]),
                         (CHECK_FAIL, 1, 1))
        self.assertEqual(q.check("STRUCT_UNIQUE_KEYS").status, CHECK_PASS)
        self.assertEqual(result.manifest.row_count, 75 - 2 - 1)
        self.assertEqual(q.overall_status, CHECK_FAIL)

    def test_temporal_validation(self) -> None:
        records = bar_records(days=DAYS[:1])
        records[4], records[5] = records[5], records[4]
        utc_ts = datetime.fromisoformat(records[6]["timestamp"]).replace(tzinfo=IST).astimezone(timezone.utc)
        records[6]["timestamp"] = utc_ts.isoformat()
        _, q = self.build_quality(records)
        self.assertEqual(q.check("TEMP_MONOTONIC_SOURCE_ORDER").metrics["out_of_order"], 1)
        self.assertEqual(q.check("TEMP_TIMEZONE_CONSISTENCY").status, CHECK_WARN)
        self.assertEqual(q.check("TEMP_MISSING_INTERVALS").metrics["missing_observations"], 150)
        self.assertEqual(q.check("TEMP_FUTURE_OBSERVATIONS").status, CHECK_PASS)

    def test_ohlc_validation(self) -> None:
        records = bar_records(days=DAYS[:1])
        records[0]["high"] = "50"
        records[1]["low"] = "-1"
        records[1]["open"] = "-1"
        _, q = self.build_quality(records, end=datetime(2026, 12, 15, tzinfo=IST))
        self.assertEqual(q.check("OHLC_RELATIONSHIPS").status, CHECK_FAIL)
        self.assertEqual(q.check("OHLC_RELATIONSHIPS").metrics["violations"], 1)
        self.assertEqual(q.check("OHLC_NON_NEGATIVE_PRICES").status, CHECK_FAIL)

    def test_volume_validation(self) -> None:
        one_day = dict(end=datetime(2026, 12, 15, tzinfo=IST))
        _, good = self.build_quality(bar_records(days=DAYS[:1]), **one_day)
        self.assertTrue(good.check("VOLUME_INTEGRITY").metrics["volume_usable"])
        self.assertEqual(good.check("VOLUME_INTEGRITY").status, CHECK_PASS)
        _, zero = self.build_quality(bar_records(days=DAYS[:1], volume=lambda i: 0), **one_day)
        vz = zero.check("VOLUME_INTEGRITY")
        self.assertEqual((vz.status, vz.metrics["all_zero"], vz.metrics["volume_usable"]), (CHECK_WARN, True, False))
        result, missing = self.build_quality(bar_records(days=DAYS[:1], volume=None), **one_day)
        self.assertEqual(missing.check("VOLUME_INTEGRITY").metrics["missing"], 75)
        self.assertIsNone(result.observations[0].get("volume"))
        _, neg = self.build_quality(bar_records(days=DAYS[:1], volume=lambda i: -5 if i == 3 else 100 + i), **one_day)
        self.assertEqual(neg.check("VOLUME_INTEGRITY").status, CHECK_FAIL)
        _, const = self.build_quality(bar_records(days=DAYS[:1], volume=lambda i: 500), **one_day)
        self.assertTrue(const.check("VOLUME_INTEGRITY").metrics["constant_nonzero"])

    def test_coverage_partial_sessions_and_missing_intervals(self) -> None:
        skip = {(DAYS[1], i) for i in range(65, 75)} | {(DAYS[2], i) for i in range(30, 35)}
        records = bar_records(skip=skip)
        records.append(dict(records[0], timestamp="2026-12-14T15:30:00"))
        records.extend(bar_records(days=(date(2026, 12, 18),)))
        result, q = self.build_quality(records, end=datetime(2026, 12, 19, tzinfo=IST))
        cov = q.check("COVERAGE_COMPLETENESS")
        self.assertEqual(cov.status, CHECK_WARN)
        self.assertEqual(cov.metrics["expected"], 375)
        self.assertEqual(cov.metrics["missing"], 75 + 10 + 5)
        self.assertEqual(cov.metrics["missing_sessions"], [f"{SERIES}:2026-12-17"])
        self.assertEqual(cov.metrics["short_sessions"], [f"{SERIES}:2026-12-15"])
        self.assertEqual(cov.metrics["gap_sessions"], [f"{SERIES}:2026-12-16"])
        self.assertEqual(cov.metrics["coverage_pct"], "76.0000")
        self.assertEqual(q.check("TEMP_MISSING_INTERVALS").metrics["missing_ranges"], 3)
        self.assertEqual(q.check("TEMP_UNEXPECTED_GAPS").metrics["gap_sessions"], [f"{SERIES}:2026-12-16"])
        self.assertEqual(q.check("TEMP_SESSION_ALIGNMENT").metrics["outside_expected_slots"], 1)
        self.assertEqual(result.manifest.missing_observation_count, 90)

    def test_unverified_calendar_dates_flagged(self) -> None:
        builder = DatasetBuilder(self.store, clock=lambda: CLOCK,
                                 calendar=NseMarketCalendar(verified_date_ranges=[("2026-01-01", "2026-12-14")]))
        result = builder.build(make_spec(), synthetic_adapter(bar_records()), persist=False)
        align = result.quality.check("TEMP_SESSION_ALIGNMENT")
        self.assertEqual(align.status, CHECK_WARN)
        self.assertEqual(align.metrics["unverified_calendar_dates"], ["2026-12-15", "2026-12-16"])

    def test_no_schedule_reports_none_not_zero(self) -> None:
        result = DatasetBuilder(self.store, clock=lambda: CLOCK, calendar=None).build(
            make_spec(), synthetic_adapter(bar_records()), persist=False)
        cov = result.quality.check("COVERAGE_COMPLETENESS")
        self.assertIsNone(cov.metrics["expected"])
        self.assertIsNone(result.manifest.missing_observation_count)


class AsOfTests(DatasetTestCase):
    def test_as_of_filtering_prevents_look_ahead(self) -> None:
        as_of = datetime(2026, 12, 15, 10, 0, tzinfo=IST)
        result = self.builder.build(make_spec(as_of=as_of), synthetic_adapter(bar_records()))
        self.assertEqual(result.manifest.last_observation, to_utc_iso(datetime(2026, 12, 15, 9, 55, tzinfo=IST)))
        self.assertTrue(all(o.available_at <= to_utc_iso(as_of) for o in result.observations))
        self.assertEqual(result.manifest.row_count, 75 + 9)
        avail = result.quality.check("TEMP_AS_OF_AVAILABILITY")
        self.assertEqual(avail.metrics["excluded_not_yet_available"], 1)
        self.assertEqual(result.quality.check("TEMP_FUTURE_OBSERVATIONS").metrics["excluded_after_as_of"], 65 + 75)
        earlier = self.service.observations(result.manifest.build_id, as_of=to_utc_iso(datetime(2026, 12, 14, 9, 30, tzinfo=IST)))
        self.assertEqual(len(earlier), 3)

    def test_unknown_availability_excluded(self) -> None:
        ts = datetime(2026, 12, 14, 9, 15, tzinfo=IST)
        extract = SourceExtract(SYNTHETIC_SOURCE_ID, FAMILY_OHLC, True, observations=(
            obs(SERIES, ts, ts + timedelta(minutes=5), PROV_SYNTHETIC_TEST_FIXTURE, SYNTHETIC_SOURCE_ID),
            obs(SERIES, ts + timedelta(minutes=5), None, PROV_SYNTHETIC_TEST_FIXTURE, SYNTHETIC_SOURCE_ID),
        ), transformations=("EXTRACT:static",))
        result = self.builder.build(make_spec(), StaticAdapter(SYNTHETIC_SOURCE_ID, extract), persist=False)
        self.assertEqual(result.manifest.row_count, 1)
        check = result.quality.check("TEMP_AS_OF_AVAILABILITY")
        self.assertEqual((check.status, check.metrics["excluded_unknown_availability"]), (CHECK_WARN, 1))


class ReproducibilityTests(DatasetTestCase):
    def test_deterministic_serialisation(self) -> None:
        self.assertEqual(canonical_json({"b": 1, "a": [2, 1]}), '{"a":[2,1],"b":1}')
        self.assertEqual(canonical_value(Decimal("1.50")), canonical_value(Decimal("1.5")))
        records = bar_records(days=DAYS[:1])
        shuffled = [dict(r) for r in reversed(records)]
        for rec in shuffled[:10]:
            rec["timestamp"] = datetime.fromisoformat(rec["timestamp"]).replace(tzinfo=IST).astimezone(timezone.utc).isoformat()
            rec["close"] = rec["close"] + "000"
        a = self.builder.build(make_spec(), synthetic_adapter(records), persist=False)
        later = DatasetBuilder(self.store, clock=lambda: CLOCK + timedelta(days=3), calendar=CAL)
        b = later.build(make_spec(), synthetic_adapter(shuffled), persist=False)
        self.assertEqual(a.manifest.content_hash, b.manifest.content_hash)
        self.assertEqual(a.manifest.config_hash, b.manifest.config_hash)
        self.assertNotEqual(a.manifest.build_timestamp, b.manifest.build_timestamp)
        self.assertEqual(content_hash(a.observations), content_hash(reversed(a.observations)))

    def test_stable_hashes_and_config_identity(self) -> None:
        first = self.builder.build(make_spec(), synthetic_adapter(bar_records()), persist=False).manifest
        again = self.builder.build(make_spec(), synthetic_adapter(bar_records()), persist=False).manifest
        self.assertEqual((first.content_hash, first.config_hash), (again.content_hash, again.config_hash))
        moved = self.builder.build(make_spec(as_of=CLOCK - timedelta(days=1)), synthetic_adapter(bar_records()),
                                   persist=False).manifest
        self.assertNotEqual(first.config_hash, moved.config_hash)
        self.assertNotEqual(first.dataset_id, moved.dataset_id)
        self.assertEqual(first.content_hash, moved.content_hash)

    def test_revision_tracking_and_immutable_versions(self) -> None:
        v1 = self.builder.build(make_spec(), synthetic_adapter(bar_records())).manifest
        v2 = self.builder.build(make_spec(), synthetic_adapter(bar_records())).manifest
        self.assertEqual((v2.build_version, v2.previous_build_id, v2.reproduces_build_id), (2, v1.build_id, v1.build_id))
        self.assertFalse(v2.source_changed_since_previous)
        revised = bar_records()
        revised[7].update(close="100.75", high="100.9", revision="2")
        v3 = self.builder.build(make_spec(), synthetic_adapter(revised)).manifest
        self.assertTrue(v3.source_changed_since_previous)
        self.assertIsNone(v3.reproduces_build_id)
        self.assertEqual(v3.source_revision_ids, {SERIES: ("1", "2")})
        history = self.service.build_history(v1.dataset_id)
        self.assertEqual([h["build_version"] for h in history], [1, 2, 3])
        self.assertEqual(self.store.load_manifest(v1.build_id).content_hash, v1.content_hash)
        diff = self.service.compare_builds(v1.build_id, v3.build_id)
        self.assertEqual(len(diff["changed_keys"]), 1)
        self.assertFalse(diff["same_source_revisions"])
        with closing_conn(self.db_path) as conn:
            for stmt in ("UPDATE dataset_builds SET row_count = 0", "DELETE FROM dataset_observations",
                         "UPDATE dataset_quality_checks SET status = 'PASS'", "DELETE FROM dataset_lineage",
                         "DELETE FROM dataset_manifests", "DELETE FROM dataset_revisions"):
                with self.assertRaises(sqlite3.DatabaseError, msg=stmt):
                    conn.execute(stmt)
        self.assertEqual(self.store.table_count("dataset_observations"), 3 * 225)

    def test_rebuild_reproducibility_and_changed_sources(self) -> None:
        built = self.builder.build(make_spec(), synthetic_adapter(bar_records())).manifest
        same = self.builder.verify_rebuild(built.build_id, synthetic_adapter(bar_records()))
        self.assertEqual((same.status, same.identical), (REBUILD_REPRODUCED, True))
        silently_edited = bar_records()
        silently_edited[3]["close"] = "100.33"
        differs = self.builder.verify_rebuild(built.build_id, synthetic_adapter(silently_edited))
        self.assertEqual(differs.status, REBUILD_CONTENT_DIFFERS)
        self.assertEqual(len(differs.changed_keys), 1)
        revised = bar_records(revision="2")[:-1]
        changed = self.builder.verify_rebuild(built.build_id, synthetic_adapter(revised))
        self.assertEqual(changed.status, REBUILD_SOURCE_CHANGED)
        self.assertEqual(len(changed.removed_keys), 1)
        mismatch = self.builder.verify_rebuild(built.build_id, synthetic_adapter(bar_records(), label="other"))
        self.assertEqual(mismatch.status, REBUILD_ADAPTER_MISMATCH)
        self.assertEqual(self.store.table_count("dataset_builds"), 1)

    def test_csv_adapter_file_revision_detects_changes(self) -> None:
        self.register()
        path = self.tmp / "fixture.csv"

        def write(close_override=None):
            lines = ["date,open,high,low,close,volume"]
            for i, rec in enumerate(bar_records(days=DAYS[:1], volume=lambda i: 0)):
                close = close_override if (close_override and i == 0) else rec["close"]
                lines.append(f"{rec['timestamp'].replace('T', ' ')}+05:30,{rec['open']},{rec['high']},{rec['low']},{close},0")
            path.write_text("\n".join(lines), encoding="utf-8")

        write()
        adapter = CsvOhlcAdapter(path, source_id=GENUINE_TEST_SOURCE, series_id=SERIES, provenance=PROV_GENUINE_HISTORICAL)
        spec = make_spec("csv-fixture", GENUINE_TEST_SOURCE, end=datetime(2026, 12, 15, tzinfo=IST))
        built = self.builder.build(spec, adapter).manifest
        self.assertEqual(built.row_count, 75)
        self.assertTrue(next(iter(built.source_revision_ids[SERIES])).startswith("file-sha256:"))
        self.assertEqual(self.builder.verify_rebuild(built.build_id, adapter).status, REBUILD_REPRODUCED)
        write(close_override="100.07")
        changed = self.builder.verify_rebuild(built.build_id, adapter)
        self.assertEqual(changed.status, REBUILD_SOURCE_CHANGED)
        self.assertFalse(changed.identical)


class CertificationTests(DatasetTestCase):
    def csv_like_records(self):
        """Mirrors the recorded CSV characteristics: zero volume, a short session, a gap session, an off-session bar."""
        skip = {(DAYS[1], i) for i in range(65, 75)} | {(DAYS[2], i) for i in range(30, 35)}
        records = bar_records(volume=lambda i: 0, skip=skip)
        records.append(dict(records[0], timestamp="2026-12-14T15:30:00"))
        return records

    def test_csv_like_findings_are_preserved(self) -> None:
        self.register()
        result = self.builder.build(make_spec("csv-like", GENUINE_TEST_SOURCE), self.genuine_adapter(self.csv_like_records()))
        bid = result.manifest.build_id
        certs = self.certs(bid)
        price = certs[PURPOSE_PRICE_STRUCTURE]
        self.assertEqual(price.technical_status, CERT_CERTIFIED_WITH_LIMITATIONS)
        self.assertEqual(price.status, CERT_PERMISSION_BLOCKED)
        self.assertIn(f"GAP_SESSION:{SERIES}:2026-12-16", price.recommended_exclusions)
        self.assertIn(f"PARTIAL_SESSION:{SERIES}:2026-12-15", price.recommended_exclusions)
        self.assertTrue(any(l.startswith("VOLUME_UNUSABLE") for l in price.limitations))
        volume = certs[PURPOSE_VOLUME_VWAP]
        self.assertEqual((volume.technical_status, volume.status), (CERT_REJECTED, CERT_PERMISSION_BLOCKED))
        self.assertTrue(any("all_zero=True" in r for r in volume.reasons))

        self.store.record_permission(SourcePermission(
            GENUINE_TEST_SOURCE, PERM_AVAILABLE_AND_AUTHORISED, grants(*STORE_USES, USE_RESEARCH),
            "2026-12-01T00:00:00+00:00", "research use confirmed (test)", "2026-12-01T00:00:00+00:00"))
        after = self.certs(bid)
        self.assertEqual(after[PURPOSE_PRICE_STRUCTURE].status, CERT_CERTIFIED_WITH_LIMITATIONS)
        self.assertEqual(after[PURPOSE_VOLUME_VWAP].status, CERT_REJECTED)
        self.assertEqual(after[PURPOSE_HISTORICAL_QUANT].status, CERT_INSUFFICIENT_DATA)
        self.assertEqual(after[PURPOSE_TREND_REGIME].status, CERT_INSUFFICIENT_DATA)
        for purpose in (PURPOSE_BREADTH, PURPOSE_MACRO, PURPOSE_SECTOR_RELATIVE_STRENGTH):
            self.assertEqual(after[purpose].status, CERT_REJECTED, purpose)
        self.assertEqual(len(self.service.certification_history(bid)), 2 * len(ALL_PURPOSES))

    def test_clean_synthetic_is_synthetic_only(self) -> None:
        bid = self.builder.build(make_spec(), synthetic_adapter(bar_records())).manifest.build_id
        certs = self.certs(bid, purposes=(PURPOSE_PRICE_STRUCTURE, PURPOSE_VOLUME_VWAP))
        for a in certs.values():
            self.assertEqual((a.status, a.technical_status), (CERT_SYNTHETIC_ONLY, CERT_CERTIFIED))

    def test_hard_failures_reject(self) -> None:
        records = bar_records()
        records[0]["high"] = "1"
        bid = self.builder.build(make_spec(), synthetic_adapter(records)).manifest.build_id
        price = self.certs(bid, purposes=(PURPOSE_PRICE_STRUCTURE,))[PURPOSE_PRICE_STRUCTURE]
        self.assertEqual(price.technical_status, CERT_REJECTED)
        self.assertIn("OHLC_RELATIONSHIPS", price.failed_checks)

    def test_macro_purpose(self) -> None:
        records = []
        for k in range(24):
            y, m = 2024 + k // 12, k % 12 + 1
            records.append({"series_id": "SYN_CPI", "timestamp": f"{y:04d}-{m:02d}-01T00:00:00+00:00",
                            "value": str(Decimal("150") + k), "available_at": f"{y:04d}-{m:02d}-15T00:00:00+00:00"})
        adapter = InMemoryRecordsAdapter(SYNTHETIC_SOURCE_ID, records, family=FAMILY_MACRO_VALUE,
                                         provenance=PROV_SYNTHETIC_TEST_FIXTURE, timezone="UTC", fields=("value",))
        spec = make_spec("syn-cpi", series=("SYN_CPI",), start=datetime(2024, 1, 1, tzinfo=timezone.utc),
                         end=datetime(2026, 1, 1, tzinfo=timezone.utc), timeframe="1mo", calendar=CALENDAR_MONTHLY,
                         tz="UTC")
        result = self.builder.build(spec, adapter)
        self.assertEqual(result.manifest.expected_observation_count, 24)
        certs = self.certs(result.manifest.build_id, purposes=(PURPOSE_MACRO, PURPOSE_PRICE_STRUCTURE))
        self.assertEqual(certs[PURPOSE_MACRO].technical_status, CERT_CERTIFIED)
        self.assertEqual(certs[PURPOSE_MACRO].status, CERT_SYNTHETIC_ONLY)
        self.assertEqual(certs[PURPOSE_PRICE_STRUCTURE].technical_status, CERT_REJECTED)

    def test_breadth_purpose_via_breadth_adapter(self) -> None:
        days = [date(2026, 12, 7) + timedelta(days=d) for d in range(5)]
        series = {}
        for n in range(5):
            sid = f"SYN_STOCK_{n}"
            series[sid] = tuple(
                SimpleNamespace(observation_timestamp=datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).isoformat(),
                                open=Decimal(100 + n + j), high=Decimal(102 + n + j), low=Decimal(99 + n + j),
                                close=Decimal(101 + n + j), volume=1000 + 10 * j + n,
                                provenance=PROV_SYNTHETIC_TEST_FIXTURE, revision_id=1, quality_status="VALID")
                for j, d in enumerate(days))
        fake = SimpleNamespace(price_history=lambda ids, **kw: SimpleNamespace(series={i: series[i] for i in ids}))
        adapter = BreadthStoreAdapter(fake, source_id=SYNTHETIC_SOURCE_ID, data_mode="SYNTHETIC_TEST_FIXTURE")
        self.assertEqual(adapter.family, FAMILY_BREADTH_PRICES)
        spec = make_spec("syn-breadth", series=tuple(series), start=datetime(2026, 12, 7, tzinfo=IST),
                         end=datetime(2026, 12, 12, tzinfo=IST), timeframe="1d")
        result = self.builder.build(spec, adapter)
        self.assertEqual(result.manifest.row_count, 25)
        breadth = self.certs(result.manifest.build_id, purposes=(PURPOSE_BREADTH,))[PURPOSE_BREADTH]
        self.assertEqual((breadth.technical_status, breadth.status), (CERT_CERTIFIED, CERT_SYNTHETIC_ONLY))

    def test_sector_and_volatility_adapters_respect_upstream_permission(self) -> None:
        self.register("TEST_ONLY_SECTOR_PATH")
        perm = SimpleNamespace(source_id="NSE_SECTOR_FEED", permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        candle = SimpleNamespace(timestamp="2026-12-14T03:45:00+00:00", observation_mode="HISTORICAL_RESEARCH",
                                 source_id="NSE_SECTOR_FEED", open=Decimal(1), high=Decimal(2), low=Decimal(1),
                                 close=Decimal(2), volume=None, quality_status="VALID")
        sector = SimpleNamespace(list_source_permissions=lambda: [perm], list_candles=lambda *a, **k: [candle])
        result = self.builder.build(make_spec("sector", "TEST_ONLY_SECTOR_PATH", series=("NIFTY_BANK",)),
                                    SectorStoreAdapter(sector, source_id="TEST_ONLY_SECTOR_PATH"))
        self.assertEqual(result.manifest.row_count, 0)
        self.assertEqual(result.quality.check("PROV_UPSTREAM_REJECTIONS").status, CHECK_WARN)
        rs = self.certs(result.manifest.build_id, purposes=(PURPOSE_SECTOR_RELATIVE_STRENGTH,))
        self.assertEqual(rs[PURPOSE_SECTOR_RELATIVE_STRENGTH].technical_status, CERT_INSUFFICIENT_DATA)

        vix_row = SimpleNamespace(observation_timestamp="2026-12-14T03:45:00+00:00",
                                  data_classification="SYNTHETIC_TEST_FIXTURE", source_id="X", vix_value=Decimal("13.2"),
                                  revision_id=1, quality_status="VALID")
        vol = SimpleNamespace(list_source_permissions=lambda: [], list_vix_observations=lambda **k: [vix_row])
        vres = self.builder.build(make_spec("vix", series=("INDIA_VIX",)),
                                  VolatilityStoreAdapter(vol, source_id=SYNTHETIC_SOURCE_ID, synthetic_fixture=True),
                                  persist=False)
        self.assertEqual((vres.status, vres.manifest.row_count), (BUILD_BUILT, 1))
        self.assertEqual(vres.manifest.data_partition, PARTITION_SYNTHETIC)


class StoreTests(DatasetTestCase):
    def test_wal_and_rollback(self) -> None:
        self.assertEqual(self.store.journal_mode(), "wal")
        r = self.builder.build(make_spec(), synthetic_adapter(bar_records()), persist=False)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save_build(r.manifest, r.observations + (r.observations[0],), r.quality, r.lineage)
        for table in ("dataset_manifests", "dataset_builds", "dataset_observations", "dataset_quality_checks",
                      "dataset_lineage", "dataset_revisions"):
            self.assertEqual(self.store.table_count(table), 0, table)
        self.store.save_build(r.manifest, r.observations, r.quality, r.lineage)
        with self.assertRaises(DatasetStorageError):
            self.store.save_build(r.manifest, r.observations, r.quality, r.lineage)
        self.assertEqual(self.store.table_count("dataset_builds"), 1)

    def test_lock_retries_are_bounded(self) -> None:
        blocker = sqlite3.connect(self.db_path, isolation_level=None, check_same_thread=False)
        try:
            blocker.execute("BEGIN IMMEDIATE")
            impatient = ResearchDatasetStore.__new__(ResearchDatasetStore)
            impatient.__dict__.update(self.store.__dict__)
            impatient._max_lock_retries = 3
            impatient._busy_timeout_seconds = 0.01
            started = time.monotonic()
            with self.assertRaises(DatasetStorageError):
                impatient.register_source(DatasetSource("TEST_ONLY_A", "a", SOURCE_TYPE_LOCAL_FILE, "a"),
                                          SourcePermission("TEST_ONLY_A", PERM_BLOCKED, {}, EFFECTIVE, "e", EFFECTIVE))
            self.assertLess(time.monotonic() - started, 5.0)

            patient = ResearchDatasetStore.__new__(ResearchDatasetStore)
            patient.__dict__.update(self.store.__dict__)
            patient._max_lock_retries = 100
            patient._busy_timeout_seconds = 0.01
            patient._lock_retry_delay_seconds = 0.02
            threading.Timer(0.2, lambda: blocker.execute("COMMIT")).start()
            patient.register_source(DatasetSource("TEST_ONLY_B", "b", SOURCE_TYPE_LOCAL_FILE, "b"),
                                    SourcePermission("TEST_ONLY_B", PERM_BLOCKED, {}, EFFECTIVE, "e", EFFECTIVE))
        finally:
            time.sleep(0.3)
            blocker.close()
        self.assertIsNotNone(self.store.get_source("TEST_ONLY_B"))
        self.assertIsNone(self.store.get_source("TEST_ONLY_A"))

    def test_service_is_read_only(self) -> None:
        bid = self.builder.build(make_spec(), synthetic_adapter(bar_records())).manifest.build_id
        counts = {t: self.store.table_count(t) for t in ("dataset_builds", "dataset_certifications",
                                                         "dataset_permissions", "dataset_observations")}
        self.service.catalogue(include_synthetic=True)
        self.service.suitability(bid)
        self.service.quality_report(bid)
        self.service.lineage(bid)
        self.service.permission_status(HISTORICAL_CSV_SOURCE_ID)
        self.assertEqual(counts, {t: self.store.table_count(t) for t in counts})
        self.assertIsNone(self.service.manifest("missing"))
        self.assertEqual(self.service.suitability("missing", (PURPOSE_PRICE_STRUCTURE,))[0].status, "UNKNOWN")

    def test_module_is_isolated_from_trading_and_network(self) -> None:
        pkg = Path(__file__).resolve().parents[1] / "src" / "research_datasets"
        forbidden = re.compile(r"trade_decision|execution|risk|broker|kite|psycopg|requests|urllib|http|socket|ui\b")
        for path in sorted(pkg.glob("*.py")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.lstrip().startswith(("import ", "from ")):
                    self.assertIsNone(forbidden.search(line.lower()), f"{path.name}: {line}")


if __name__ == "__main__":
    unittest.main()
