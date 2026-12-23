"""Deterministic tests for QORVEX M2.4 Breadth Intelligence (synthetic fixtures only)."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.breadth_intelligence import (  # noqa: E402
    EXCL_INSUFFICIENT_HISTORY,
    EXCL_NO_OBSERVATION,
    EXCL_QUALITY,
    EXCL_STALE,
    INSTRUMENT_CONSTITUENT,
    INSTRUMENT_INDEX,
    LEADERSHIP_BROAD,
    LEADERSHIP_CONCENTRATED,
    MODE_GENUINE_ONLY,
    MODE_SYNTHETIC_ONLY,
    PERM_AVAILABLE_AND_AUTHORISED,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_BLOCKED,
    PERM_NOT_AVAILABLE,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    PROV_GENUINE_HISTORICAL,
    PROV_GENUINE_LIVE,
    PROV_SYNTHETIC_TEST_FIXTURE,
    QUALITY_SUSPECT,
    QUALITY_VALID,
    REGIME_BROAD_NEGATIVE,
    REGIME_BROAD_POSITIVE,
    REGIME_INSUFFICIENT_DATA,
    REGIME_MIXED,
    REGIME_NARROW_NEGATIVE,
    REGIME_NARROW_POSITIVE,
    REGIME_UNKNOWN,
    RESEARCH_DISCLAIMER,
    SOURCE_TYPE_LICENSED_VENDOR,
    STATUS_AVAILABLE,
    STATUS_PARTIAL,
    STATUS_UNAVAILABLE,
    SYNTHETIC_DISCLAIMER,
    SYNTHETIC_SOURCE_ID,
    TREND_DETERIORATING,
    TREND_EXPANDING,
    USE_HISTORICAL_RESEARCH,
    USE_INGEST,
    WEIGHTS_UNAVAILABLE_INCOMPLETE,
    WEIGHTS_UNAVAILABLE_NOT_AUTHORISED,
    BreadthAnalyticsConfig,
    BreadthPermissionError,
    BreadthResearchService,
    BreadthResearchStore,
    BreadthSource,
    BreadthStorageError,
    BreadthValidationError,
    ConstituentMembership,
    ConstituentWeight,
    PriceObservation,
    SourcePermission,
    advance_decline,
    classify_regime,
    compute_returns,
    concentration_report,
    leadership_report,
    moving_average_participation,
)


INDEX = "SYN_NIFTY50"
BASE = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
CLOCK = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
SYN = PROV_SYNTHETIC_TEST_FIXTURE

SMALL_CONFIG = BreadthAnalyticsConfig(
    min_valid_constituents=3,
    top_n=2,
    history_points=6,
    momentum_lag=3,
    participation_return_periods=1,
)


def ts(day: float) -> str:
    return (BASE + timedelta(days=day)).isoformat()


def member(
    cid: str,
    from_day: float,
    to_day: float | None = None,
    *,
    membership_id: str | None = None,
    published_day: float | None = None,
    source_id: str = SYNTHETIC_SOURCE_ID,
    provenance: str = SYN,
    quality: str = QUALITY_VALID,
) -> ConstituentMembership:
    pub = ts(from_day if published_day is None else published_day)
    return ConstituentMembership(
        index_id=INDEX,
        membership_id=membership_id or f"{cid}-1",
        constituent_id=cid,
        instrument_symbol=cid,
        instrument_name=f"Synthetic {cid}",
        effective_from=ts(from_day),
        effective_to=None if to_day is None else ts(to_day),
        source_id=source_id,
        provenance=provenance,
        retrieved_at=pub,
        published_at=pub,
        quality_status=quality,
    )


def price(
    iid: str,
    day: float,
    close: Decimal | str | float,
    *,
    kind: str = INSTRUMENT_CONSTITUENT,
    published_day: float | None = None,
    quality: str = QUALITY_VALID,
    source_id: str = SYNTHETIC_SOURCE_ID,
    provenance: str = SYN,
) -> PriceObservation:
    pub = ts(day if published_day is None else published_day)
    return PriceObservation(
        instrument_id=iid,
        instrument_kind=kind,
        timeframe="1d",
        observation_timestamp=ts(day),
        close=Decimal(str(close)),
        source_id=source_id,
        provenance=provenance,
        retrieved_at=pub,
        published_at=pub,
        quality_status=quality,
    )


def path_series(cid: str, daily_returns_pct: list[float], *, start: Decimal = Decimal("100")) -> list[PriceObservation]:
    """Day 0 close = start; day d close compounds daily_returns_pct[d-1]."""
    closes = [start]
    for r in daily_returns_pct:
        closes.append((closes[-1] * (Decimal(1) + Decimal(str(r)) / Decimal(100))).quantize(Decimal("0.000001")))
    return [price(cid, d, c) for d, c in enumerate(closes)]


class _StoreCase(unittest.TestCase):
    config = SMALL_CONFIG

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self._tmp.name) / "breadth_test.sqlite"
        self.store = BreadthResearchStore(self.db_path, clock=lambda: CLOCK, lock_retry_delay_seconds=0.01)
        self.store.register_index(INDEX, "Synthetic NIFTY 50 fixture index")
        self.service = BreadthResearchService(self.store, self.config)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def ingest_paths(self, paths: dict[str, list[float]], *, from_day: float = 0) -> None:
        self.store.ingest_memberships([member(cid, from_day) for cid in paths])
        obs: list[PriceObservation] = []
        for cid, rets in paths.items():
            obs.extend(path_series(cid, rets))
        self.store.ingest_prices(obs)


# ---------------------------------------------------------------------- source permission gates


class SourcePermissionTests(_StoreCase):
    def test_default_catalogue_has_no_authorised_genuine_source(self) -> None:
        statuses = {e.source.source_id: e.permission.permission_status for e in self.service.source_catalogue()}
        self.assertEqual(statuses["NSE_INDICES_LICENSED_CONSTITUENTS"], PERM_PAID_SUBSCRIPTION_REQUIRED)
        self.assertEqual(statuses["NSE_PUBLIC_WEBSITE_CONSTITUENTS"], PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertEqual(statuses["NSE_WEBSITE_AUTOMATED_SCRAPING"], PERM_BLOCKED)
        self.assertEqual(statuses["KITE_CONSTITUENT_HISTORICAL_CANDLES"], PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertEqual(statuses["LOCAL_HISTORICAL_CONSTITUENT_ARCHIVE"], PERM_NOT_AVAILABLE)
        authorised = [s for s, st in statuses.items() if st == PERM_AVAILABLE_AND_AUTHORISED]
        self.assertEqual(authorised, [SYNTHETIC_SOURCE_ID])
        for source_id in statuses:
            if source_id != SYNTHETIC_SOURCE_ID:
                self.assertFalse(self.service.permission_status(source_id).allowed, source_id)

    def test_unconfirmed_paid_blocked_and_unavailable_sources_cannot_ingest(self) -> None:
        for source_id in (
            "KITE_CONSTITUENT_HISTORICAL_CANDLES",
            "NSE_PUBLIC_WEBSITE_CONSTITUENTS",
            "NSE_INDICES_LICENSED_CONSTITUENTS",
            "NSE_WEBSITE_AUTOMATED_SCRAPING",
            "LOCAL_HISTORICAL_CONSTITUENT_ARCHIVE",
            "UNREGISTERED_SOURCE",
        ):
            with self.assertRaises(BreadthPermissionError, msg=source_id):
                self.store.ingest_memberships(
                    [member("RELIANCE", 0, source_id=source_id, provenance=PROV_GENUINE_HISTORICAL)]
                )
        self.assertEqual(self.store.table_count("breadth_constituents"), 0)
        self.assertEqual(self.store.table_count("breadth_ingestion_batches"), 0)

    def test_synthetic_and_genuine_provenance_cannot_cross_sources(self) -> None:
        with self.assertRaises(BreadthPermissionError):
            self.store.ingest_memberships([member("A", 0, provenance=PROV_GENUINE_HISTORICAL)])
        self._register_licensed(storage=True, replay=True)
        with self.assertRaises(BreadthPermissionError):
            self.store.ingest_memberships([member("A", 0, source_id="LICENSED_TEST", provenance=SYN)])

    def _register_licensed(self, *, storage: bool, replay: bool, status: str = PERM_AVAILABLE_AND_AUTHORISED) -> None:
        self.store.register_source(
            BreadthSource("LICENSED_TEST", "Hypothetical licensed feed", SOURCE_TYPE_LICENSED_VENDOR, "test only"),
            SourcePermission(
                source_id="LICENSED_TEST",
                permission_status=status,
                permitted_use="RESEARCH",
                storage_permission=storage,
                historical_replay_permission=replay,
                effective_date="2026-12-01T00:00:00+00:00",
                evidence_reference="test",
                last_reviewed_at="2026-12-01T00:00:00+00:00",
            ),
        )

    def test_authorised_source_still_needs_storage_and_replay_rights(self) -> None:
        self._register_licensed(storage=True, replay=False)
        with self.assertRaises(BreadthPermissionError):
            self.store.ingest_prices(
                [price("A", 0, 100, source_id="LICENSED_TEST", provenance=PROV_GENUINE_HISTORICAL)]
            )
        result = self.store.ingest_prices([price("A", 0, 100, source_id="LICENSED_TEST", provenance=PROV_GENUINE_LIVE)])
        self.assertEqual(result.inserted, 1)
        decision = self.store.check_permission("LICENSED_TEST", use=USE_HISTORICAL_RESEARCH, provenance=PROV_GENUINE_HISTORICAL)
        self.assertFalse(decision.allowed)

    def test_revoked_permission_excludes_existing_genuine_rows(self) -> None:
        self._register_licensed(storage=True, replay=True)
        self.store.ingest_memberships(
            [member("A", 0, source_id="LICENSED_TEST", provenance=PROV_GENUINE_HISTORICAL)]
        )
        self.assertEqual(len(self.service.membership_as_of(INDEX, ts(1)).members), 1)
        self.store.record_permission(
            SourcePermission(
                "LICENSED_TEST", PERM_AVAILABLE_PERMISSION_UNCONFIRMED, "NONE", False, False,
                "2026-12-10T00:00:00+00:00", "licence lapsed", "2026-12-10T00:00:00+00:00",
            )
        )
        snap = self.service.membership_as_of(INDEX, ts(1))
        self.assertEqual(snap.members, ())
        self.assertEqual(snap.status, STATUS_UNAVAILABLE)
        quality = self.service.data_quality_report(INDEX, ts(1)).report
        self.assertEqual(quality.unauthorised_source_rows_excluded, 1)

    def test_future_dated_permission_is_not_yet_effective(self) -> None:
        self.store.record_permission(
            SourcePermission(
                "KITE_CONSTITUENT_HISTORICAL_CANDLES", PERM_AVAILABLE_AND_AUTHORISED, "RESEARCH", True, True,
                "2027-06-01T00:00:00+00:00", "hypothetical future approval", "2026-12-20T00:00:00+00:00",
            )
        )
        perm = self.store.current_permission("KITE_CONSTITUENT_HISTORICAL_CANDLES")
        self.assertEqual(perm.permission_status, PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertFalse(
            self.store.check_permission(
                "KITE_CONSTITUENT_HISTORICAL_CANDLES", use=USE_INGEST, provenance=PROV_GENUINE_HISTORICAL
            ).allowed
        )
        self.assertEqual(len(self.store.permission_history("KITE_CONSTITUENT_HISTORICAL_CANDLES")), 2)

    def test_invalid_permission_status_rejected(self) -> None:
        with self.assertRaises(BreadthValidationError):
            self.store.record_permission(
                SourcePermission(SYNTHETIC_SOURCE_ID, "MAYBE", "x", True, True, ts(0), "x", ts(0))
            )


# ---------------------------------------------------------------------- membership


class MembershipTests(_StoreCase):
    def test_constituent_added_later_absent_from_earlier_queries(self) -> None:
        self.store.ingest_memberships([member("A", 0), member("LATE", 10)])
        self.assertEqual(self.service.membership_as_of(INDEX, ts(5), data_mode=MODE_SYNTHETIC_ONLY).constituent_ids, ("A",))
        self.assertEqual(
            self.service.membership_as_of(INDEX, ts(10), data_mode=MODE_SYNTHETIC_ONLY).constituent_ids, ("A", "LATE")
        )

    def test_removed_constituent_disappears_at_effective_end(self) -> None:
        self.store.ingest_memberships([member("A", 0), member("GONE", 0, 10)])
        before = self.service.membership_as_of(INDEX, ts(9.999), data_mode=MODE_SYNTHETIC_ONLY)
        at_end = self.service.membership_as_of(INDEX, ts(10), data_mode=MODE_SYNTHETIC_ONLY)
        self.assertIn("GONE", before.constituent_ids)
        self.assertNotIn("GONE", at_end.constituent_ids)

    def test_later_revision_does_not_leak_into_earlier_as_of(self) -> None:
        self.store.ingest_memberships([member("A", 0)])
        result = self.store.ingest_memberships([member("A", 0, 10, published_day=20)])
        self.assertEqual(result.revisions, 1)
        pit = self.service.membership_as_of(INDEX, ts(15), data_mode=MODE_SYNTHETIC_ONLY)
        self.assertEqual(pit.constituent_ids, ("A",))
        self.assertEqual(pit.members[0].revision_id, 1)
        self.assertEqual(self.service.membership_as_of(INDEX, ts(25), data_mode=MODE_SYNTHETIC_ONLY).constituent_ids, ())
        corrected = self.service.membership_as_of(INDEX, ts(15), data_mode=MODE_SYNTHETIC_ONLY, known_as_of=ts(25))
        self.assertEqual(corrected.constituent_ids, ())

    def test_revision_requires_later_publication(self) -> None:
        self.store.ingest_memberships([member("A", 0, published_day=5)])
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_memberships([member("A", 0, 10, published_day=5)])

    def test_overlapping_tenures_rejected_and_batch_rolled_back(self) -> None:
        self.store.ingest_memberships([member("A", 0, 10)])
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_memberships([member("B", 0), member("A", 5, membership_id="A-2")])
        self.assertEqual(self.service.membership_as_of(INDEX, ts(6), data_mode=MODE_SYNTHETIC_ONLY).constituent_ids, ("A",))
        adjacent = self.store.ingest_memberships([member("A", 10, membership_id="A-2")])
        self.assertEqual(adjacent.inserted, 1)
        self.assertEqual(self.service.membership_as_of(INDEX, ts(12), data_mode=MODE_SYNTHETIC_ONLY).constituent_ids, ("A",))

    def test_invalid_memberships_rejected(self) -> None:
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_memberships([member("A", 10, 5)])
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_memberships([ConstituentMembership(
                "UNKNOWN_INDEX", "X-1", "X", "X", ts(0), SYNTHETIC_SOURCE_ID, SYN, ts(0), ts(0))])
        self.store.ingest_memberships([member("A", 0)])
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_memberships([member("B", 0, membership_id="A-1", published_day=3)])

    def test_duplicate_membership_is_not_reinserted(self) -> None:
        self.store.ingest_memberships([member("A", 0)])
        result = self.store.ingest_memberships([member("A", 0)])
        self.assertEqual((result.inserted, result.duplicates, result.revisions), (0, 1, 0))
        self.assertEqual(self.store.table_count("breadth_constituents"), 1)
        self.assertEqual(self.store.count_quality_events(event_type="DUPLICATE_MEMBERSHIP"), 1)


# ---------------------------------------------------------------------- sqlite integrity


class StoreIntegrityTests(_StoreCase):
    def test_wal_mode_and_foreign_keys(self) -> None:
        self.assertEqual(self.store.journal_mode(), "wal")
        conn = self.store.connect()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO breadth_constituents (index_id, membership_id, constituent_id, instrument_symbol, "
                    "effective_from, source_id, provenance, data_partition, revision_id, published_at, retrieved_at, "
                    "quality_status, batch_id) VALUES ('NOPE', 'm', 'c', 'c', 'x', 'NOPE', 'p', 'GENUINE', 1, 'x', "
                    "'x', 'VALID', 'NOPE')"
                )
        finally:
            conn.close()

    def test_failed_batch_rolls_back_and_is_recorded(self) -> None:
        self.store.ingest_memberships([member("A", 0)])
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_prices([price("A", 0, 100), price("A", 1, 101), price("A", 2, 0)])
        self.assertEqual(self.store.table_count("breadth_price_observations"), 0)
        failed = [b for b in self.store.list_batches() if b["status"] == "FAILED_ROLLED_BACK"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(self.store.count_quality_events(event_type="BATCH_FAILED"), 1)

    def test_lock_retries_are_bounded(self) -> None:
        blocker = sqlite3.connect(self.db_path, isolation_level=None, check_same_thread=False)
        try:
            blocker.execute("BEGIN IMMEDIATE")
            impatient = BreadthResearchStore.__new__(BreadthResearchStore)
            impatient.__dict__.update(self.store.__dict__)
            impatient._max_lock_retries = 3
            impatient._busy_timeout_seconds = 0.01
            started = time.monotonic()
            with self.assertRaises(BreadthStorageError):
                impatient.register_index("OTHER", "other")
            self.assertLess(time.monotonic() - started, 5.0)

            patient = BreadthResearchStore.__new__(BreadthResearchStore)
            patient.__dict__.update(self.store.__dict__)
            patient._max_lock_retries = 100
            patient._busy_timeout_seconds = 0.01
            patient._lock_retry_delay_seconds = 0.02
            threading.Timer(0.2, lambda: blocker.execute("COMMIT")).start()
            patient.register_index("OTHER", "other")
        finally:
            time.sleep(0.3)
            blocker.close()
        self.assertEqual(self.store.table_count("breadth_indices"), 2)

    def test_price_duplicates_revisions_and_visibility(self) -> None:
        self.store.ingest_memberships([member("A", 0)])
        self.store.ingest_prices([price("A", 5, 100)])
        dup = self.store.ingest_prices([price("A", 5, 100)])
        self.assertEqual(dup.duplicates, 1)
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_prices([price("A", 5, 101)])
        rev = self.store.ingest_prices([price("A", 5, 101, published_day=30)])
        self.assertEqual(rev.revisions, 1)
        pit = self.store.price_history(["A"], timeframe="1d", as_of=ts(10), data_mode=MODE_SYNTHETIC_ONLY)
        self.assertEqual(pit.series["A"][0].close, Decimal("100"))
        later = self.store.price_history(["A"], timeframe="1d", as_of=ts(10), data_mode=MODE_SYNTHETIC_ONLY, known_as_of=ts(30))
        self.assertEqual(later.series["A"][0].close, Decimal("101"))

    def test_future_timestamp_and_bad_ohlc_rejected(self) -> None:
        future = PriceObservation("A", INSTRUMENT_CONSTITUENT, "1d", ts(5), Decimal("100"), SYNTHETIC_SOURCE_ID, SYN,
                                  retrieved_at=ts(4), published_at=ts(4))
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_prices([future])
        bad = PriceObservation("A", INSTRUMENT_CONSTITUENT, "1d", ts(5), Decimal("100"), SYNTHETIC_SOURCE_ID, SYN,
                               retrieved_at=ts(5), published_at=ts(5), open=Decimal("100"), high=Decimal("99"),
                               low=Decimal("98"))
        with self.assertRaises(BreadthValidationError):
            self.store.ingest_prices([bad])


# ---------------------------------------------------------------------- analytics


class AdvanceDeclineTests(unittest.TestCase):
    def test_counts_ratio_and_explicit_coverage(self) -> None:
        series = {
            "A": path_series("A", [2]),
            "B": path_series("B", [1]),
            "C": path_series("C", [0.5]),
            "D": path_series("D", [-1]),
            "E": path_series("E", [0]),
            "F": [],
        }
        ad = advance_decline(list(series), series, ts(1), SMALL_CONFIG)
        self.assertEqual((ad.advancing, ad.declining, ad.unchanged, ad.net_advances), (3, 1, 1, 2))
        self.assertEqual(ad.advance_decline_ratio, Decimal(3))
        self.assertEqual(ad.advance_pct, Decimal(60))
        self.assertEqual(ad.decline_pct, Decimal(20))
        self.assertEqual(ad.status, STATUS_PARTIAL)
        self.assertEqual(ad.coverage.member_count, 6)
        self.assertEqual(ad.coverage.valid_count, 5)
        self.assertEqual(ad.coverage.excluded, (("F", EXCL_NO_OBSERVATION),))

    def test_missing_and_stale_prices_never_become_zero_returns(self) -> None:
        series = {
            "A": path_series("A", [1]),
            "GAP": [price("GAP", 1, 100)],
            "STALE": [price("STALE", -10, 100), price("STALE", -9, 100)],
            "BAD": [price("BAD", 0, 100), price("BAD", 1, 100, quality=QUALITY_SUSPECT)],
        }
        returns, coverage = compute_returns(list(series), series, ts(1), SMALL_CONFIG, periods=1)
        reasons = dict(coverage.excluded)
        self.assertEqual(reasons, {"GAP": EXCL_INSUFFICIENT_HISTORY, "STALE": EXCL_STALE, "BAD": EXCL_QUALITY})
        for r in returns:
            if r.constituent_id != "A":
                self.assertIsNone(r.return_pct)
        ad = advance_decline(list(series), series, ts(1), SMALL_CONFIG)
        self.assertEqual(ad.unchanged, 0)

    def test_no_valid_data_is_unavailable_not_zero(self) -> None:
        ad = advance_decline(["A", "B"], {}, ts(1), SMALL_CONFIG)
        self.assertEqual(ad.status, STATUS_UNAVAILABLE)
        self.assertIsNone(ad.advancing)
        self.assertIsNone(ad.advance_pct)
        self.assertIsNone(ad.advance_decline_ratio)

    def test_ratio_undefined_without_decliners(self) -> None:
        series = {"A": path_series("A", [1]), "B": path_series("B", [2])}
        ad = advance_decline(list(series), series, ts(1), SMALL_CONFIG)
        self.assertIsNone(ad.advance_decline_ratio)
        self.assertEqual(ad.note, "ADVANCE_DECLINE_RATIO_UNDEFINED_NO_DECLINERS")


class MovingAverageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = BreadthAnalyticsConfig(ma_windows=(20, 50, 200), stale_after_seconds=10 * 86400)
        self.up = [price("UP", d, 100 + d) for d in range(25)]
        self.down = [price("DOWN", d, 200 - d) for d in range(25)]

    def test_participation_and_insufficient_history(self) -> None:
        report = moving_average_participation(["UP", "DOWN"], {"UP": self.up, "DOWN": self.down}, ts(24), self.config)
        w20, w50, w200 = report.windows
        self.assertEqual((w20.above_count, w20.at_or_below_count, w20.pct_above), (1, 1, Decimal(50)))
        for w in (w50, w200):
            self.assertEqual(w.status, STATUS_UNAVAILABLE)
            self.assertIsNone(w.pct_above)
            self.assertEqual(dict(w.excluded), {"UP": EXCL_INSUFFICIENT_HISTORY, "DOWN": EXCL_INSUFFICIENT_HISTORY})

    def test_future_prices_do_not_affect_moving_averages(self) -> None:
        crash = [price("UP", d, 1) for d in range(25, 60)]
        base = moving_average_participation(["UP"], {"UP": self.up}, ts(24), self.config)
        with_future = moving_average_participation(["UP"], {"UP": self.up + crash}, ts(24), self.config)
        self.assertEqual(base, with_future)
        self.assertEqual(with_future.windows[0].above_count, 1)


class ConcentrationAndLeadershipTests(unittest.TestCase):
    def setUp(self) -> None:
        self.series = {
            "A": path_series("A", [10]),
            "B": path_series("B", [1]),
            "C": path_series("C", [1]),
            "D": path_series("D", [-1]),
            "E": path_series("E", [-1]),
        }
        self.returns, self.coverage = compute_returns(list(self.series), self.series, ts(1), SMALL_CONFIG, periods=1)

    def test_equal_weight_concentration_without_weights(self) -> None:
        report = concentration_report(self.returns, self.coverage, ts(1), SMALL_CONFIG, weights=None, index_return_pct=None)
        self.assertEqual((report.positive_driver_count, report.negative_driver_count), (3, 2))
        self.assertAlmostEqual(float(report.top_n_positive_return_share_pct), 11 / 12 * 100, places=6)
        self.assertEqual(report.weighted_contribution.status, WEIGHTS_UNAVAILABLE_NOT_AUTHORISED)
        self.assertIsNone(report.weighted_contribution.top_n_share_pct)
        self.assertIsNone(report.index_direction_agreement)

    def test_weighted_contribution_requires_complete_weights(self) -> None:
        def w(cid: str, pct: str) -> ConstituentWeight:
            return ConstituentWeight(INDEX, cid, Decimal(pct), ts(0), SYNTHETIC_SOURCE_ID, SYN, ts(0))

        partial = {c: w(c, "10") for c in ("A", "B", "C", "D")}
        report = concentration_report(self.returns, self.coverage, ts(1), SMALL_CONFIG, weights=partial, index_return_pct=None)
        self.assertEqual(report.weighted_contribution.status, WEIGHTS_UNAVAILABLE_INCOMPLETE)
        full = dict(partial, E=w("E", "10"))
        report = concentration_report(self.returns, self.coverage, ts(1), SMALL_CONFIG, weights=full, index_return_pct=Decimal("-0.5"))
        self.assertEqual(report.weighted_contribution.status, STATUS_AVAILABLE)
        self.assertEqual(report.weighted_contribution.contributions[0][0], "A")
        self.assertEqual(report.index_direction_agreement, "DIVERGENT")

    def test_leadership_persistence_and_rotation(self) -> None:
        paths = {"A": [5, 5, 5], "B": [4, 4, 1], "C": [1, 1, 4], "D": [-1, -1, -1]}
        series = {cid: path_series(cid, rets) for cid, rets in paths.items()}
        history = []
        for d in range(4):
            rets, cov = compute_returns(list(series), series, ts(d), SMALL_CONFIG, periods=1)
            history.append((ts(d), rets, cov))
        report = leadership_report(history, SMALL_CONFIG)
        self.assertEqual([cid for cid, _ in report.leaders], ["A", "C"])
        self.assertEqual([cid for cid, _ in report.laggards], ["D", "B"])
        self.assertEqual(dict(report.leader_persistence), {"A": 3, "C": 1})
        self.assertEqual(report.rotation_rate, Decimal("0.5"))
        self.assertEqual(report.leadership_breadth, LEADERSHIP_CONCENTRATED)

    def test_broad_leadership(self) -> None:
        series = {c: path_series(c, [1]) for c in "ABCDEF"}
        rets, cov = compute_returns(list(series), series, ts(1), SMALL_CONFIG, periods=1)
        report = leadership_report([(ts(1), rets, cov)], SMALL_CONFIG)
        self.assertEqual(report.leadership_breadth, LEADERSHIP_BROAD)
        self.assertIsNone(report.rotation_rate)


class RegimeTests(unittest.TestCase):
    def _ad(self, rets: list[float], extra_missing: int = 0):
        series = {f"S{i}": path_series(f"S{i}", [r]) for i, r in enumerate(rets)}
        ids = list(series) + [f"M{i}" for i in range(extra_missing)]
        return advance_decline(ids, series, ts(1), SMALL_CONFIG)

    def regime(self, rets: list[float], direction: str | None, extra_missing: int = 0) -> str:
        d = None if direction is None else Decimal(direction)
        return classify_regime(self._ad(rets, extra_missing), SMALL_CONFIG, direction_return_pct=d, direction_basis="TEST").regime

    def test_regimes(self) -> None:
        self.assertEqual(self.regime([1, 1, 1, 1, -1], "0.5"), REGIME_BROAD_POSITIVE)
        self.assertEqual(self.regime([-1, -1, -1, -1, 1], "-0.5"), REGIME_BROAD_NEGATIVE)
        self.assertEqual(self.regime([5, 4, -1, -1, -1], "0.8"), REGIME_NARROW_POSITIVE)
        self.assertEqual(self.regime([-5, -4, 1, 1, 1], "-0.8"), REGIME_NARROW_NEGATIVE)
        self.assertEqual(self.regime([1, 1, 1, -1, -1], "0.2"), REGIME_MIXED)
        self.assertEqual(self.regime([1, 1, 1, -1, -1], None), REGIME_MIXED)
        self.assertEqual(self.regime([1, 1, 1], "0.2", extra_missing=2), REGIME_INSUFFICIENT_DATA)
        self.assertEqual(self.regime([1, 1], "0.2"), REGIME_INSUFFICIENT_DATA)
        self.assertEqual(self.regime([], None, extra_missing=3), REGIME_UNKNOWN)
        self.assertEqual(self.regime([], None), REGIME_UNKNOWN)

    def test_regime_report_is_research_only(self) -> None:
        report = classify_regime(self._ad([1, 1, 1, 1, 1]), SMALL_CONFIG, direction_return_pct=None, direction_basis=None)
        self.assertEqual(report.disclaimer, RESEARCH_DISCLAIMER)

    def test_config_validation(self) -> None:
        with self.assertRaises(BreadthValidationError):
            BreadthAnalyticsConfig(ma_windows=(1,))
        with self.assertRaises(BreadthValidationError):
            BreadthAnalyticsConfig(return_periods=0)


# ---------------------------------------------------------------------- service, separation, survivorship


class ServiceTests(_StoreCase):
    def test_participation_expansion_and_persistence(self) -> None:
        down, up = -1, 1
        self.ingest_paths({c: [down, down, up, up, up, up] if c == "A" else [down, down, down, up, up, up] for c in "ABCDE"})
        report = self.service.participation_report(INDEX, ts(6), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(report.positive_pct, Decimal(100))
        self.assertEqual(report.breadth_momentum, Decimal(160))
        self.assertEqual(report.trend, TREND_EXPANDING)
        self.assertEqual(report.positive_persistence, 3)
        self.assertEqual(report.negative_persistence, 0)
        self.assertEqual(len(report.history), 6)

    def test_participation_deterioration(self) -> None:
        self.ingest_paths({c: [1, 1, 1, -1, -1, -1] for c in "ABCDE"})
        report = self.service.participation_report(INDEX, ts(6), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(report.trend, TREND_DETERIORATING)
        self.assertEqual(report.negative_persistence, 3)

    def test_index_direction_drives_narrow_regime(self) -> None:
        self.ingest_paths({"A": [8], "B": [6], "C": [-1], "D": [-1], "E": [-1]})
        self.store.ingest_prices([price(INDEX, 0, 1000, kind=INSTRUMENT_INDEX), price(INDEX, 1, 1010, kind=INSTRUMENT_INDEX)])
        result = self.service.breadth_regime(INDEX, ts(1), data_mode=MODE_SYNTHETIC_ONLY)
        self.assertEqual(result.report.regime, REGIME_NARROW_POSITIVE)
        self.assertEqual(result.report.direction_basis, "INDEX_RETURN")
        conc = self.service.concentration_report(INDEX, ts(1), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(conc.index_direction_agreement, "AGREE")
        self.assertEqual(conc.weighted_contribution.status, WEIGHTS_UNAVAILABLE_NOT_AUTHORISED)

    def test_leadership_via_service(self) -> None:
        self.ingest_paths({"A": [5, 5, 5], "B": [4, 4, 1], "C": [1, 1, 4], "D": [-1, -1, -1]})
        report = self.service.leadership_report(INDEX, ts(3), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(dict(report.leader_persistence), {"A": 3, "C": 1})

    def test_synthetic_fixtures_never_enter_genuine_queries(self) -> None:
        self.ingest_paths({c: [1] for c in "ABCDE"})
        genuine = self.service.advance_decline_report(INDEX, ts(1))
        self.assertEqual(genuine.data_mode, MODE_GENUINE_ONLY)
        self.assertEqual(genuine.membership_status, STATUS_UNAVAILABLE)
        self.assertEqual(genuine.membership_reason, "NO_AUTHORISED_GENUINE_POINT_IN_TIME_MEMBERSHIP")
        self.assertEqual(genuine.report.status, STATUS_UNAVAILABLE)
        self.assertNotIn(SYNTHETIC_DISCLAIMER, genuine.disclaimers)
        self.assertEqual(self.service.breadth_regime(INDEX, ts(1)).report.regime, REGIME_UNKNOWN)
        self.assertEqual(self.store.price_history(list("ABCDE"), timeframe="1d", as_of=ts(1), data_mode=MODE_GENUINE_ONLY).series["A"], ())
        synthetic = self.service.advance_decline_report(INDEX, ts(1), data_mode=MODE_SYNTHETIC_ONLY)
        self.assertEqual(synthetic.report.advancing, 5)
        self.assertIn(SYNTHETIC_DISCLAIMER, synthetic.disclaimers)
        with self.assertRaises(BreadthValidationError):
            self.service.membership_as_of(INDEX, ts(1), data_mode="MIXED")

    def test_no_survivorship_bias_in_point_in_time_breadth(self) -> None:
        self.store.ingest_memberships(
            [member("A", 0), member("B", 0), member("C", 0), member("FAILED", 0, 5), member("NEWCO", 5)]
        )
        obs = []
        for d in range(8):
            for cid in ("A", "B", "C"):
                obs.append(price(cid, d, 100 + d))
            if d < 5:
                obs.append(price("FAILED", d, 100 - 10 * d))
            if d >= 4:
                obs.append(price("NEWCO", d, 100 + 5 * d))
        self.store.ingest_prices(obs)
        early = self.service.advance_decline_report(INDEX, ts(3), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(early.coverage.member_count, 4)
        self.assertEqual((early.advancing, early.declining), (3, 1))
        late = self.service.advance_decline_report(INDEX, ts(7), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(late.coverage.member_count, 4)
        self.assertEqual((late.advancing, late.declining), (4, 0))
        history = self.service.participation_report(INDEX, ts(7), data_mode=MODE_SYNTHETIC_ONLY).report.history
        self.assertTrue(any(p.decline_pct and p.decline_pct > 0 for p in history))

    def test_future_prices_excluded_from_service_calculations(self) -> None:
        self.ingest_paths({c: [1, 1, -50, -50] for c in "ABCDE"})
        ad = self.service.advance_decline_report(INDEX, ts(2), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(ad.advancing, 5)
        quality = self.service.data_quality_report(INDEX, ts(2), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(quality.future_observations_excluded, 10)

    def test_data_quality_report(self) -> None:
        self.store.ingest_memberships([member("A", 0), member("STALE", 0), member("NONE", 0), member("SUS", 0, quality=QUALITY_SUSPECT)])
        self.store.ingest_prices([price("A", 9, 100), price("A", 10, 101), price("STALE", 1, 100), price("SUS", 10, 50, quality=QUALITY_SUSPECT)])
        self.store.ingest_prices([price("A", 10, 101)])
        q = self.service.data_quality_report(INDEX, ts(10), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(q.member_count, 4)
        self.assertEqual(q.with_valid_latest, 1)
        self.assertEqual(q.stale, ("STALE",))
        self.assertEqual(q.missing, ("NONE",))
        self.assertEqual(q.non_valid_quality, ("SUS",))
        self.assertEqual(q.duplicate_events, 1)
        self.assertEqual(q.suspect_memberships, ("SUS",))
        cov = self.service.constituent_coverage(INDEX, ts(10), data_mode=MODE_SYNTHETIC_ONLY).report
        self.assertEqual(cov.valid_count, 1)
        self.assertEqual(cov.coverage_pct, Decimal(25))

    def test_moving_average_via_service_uses_point_in_time_data(self) -> None:
        self.store.ingest_memberships([member("A", 0)])
        self.store.ingest_prices([price("A", d, 100 + d) for d in range(30)])
        result = self.service.moving_average_participation(INDEX, ts(20), data_mode=MODE_SYNTHETIC_ONLY).report
        w20 = result.windows[0]
        self.assertEqual(w20.valid_count, 1)
        self.assertEqual(result.windows[1].status, STATUS_UNAVAILABLE)

    def test_service_is_read_only(self) -> None:
        self.ingest_paths({c: [1, -1, 1] for c in "ABCDE"})
        tables = ("breadth_sources", "breadth_permissions", "breadth_constituents", "breadth_price_observations",
                  "breadth_quality_events", "breadth_ingestion_batches", "breadth_constituent_weights")
        before = {t: self.store.table_count(t) for t in tables}
        for mode in (MODE_GENUINE_ONLY, MODE_SYNTHETIC_ONLY):
            self.service.source_catalogue()
            self.service.membership_as_of(INDEX, ts(3), data_mode=mode)
            self.service.constituent_coverage(INDEX, ts(3), data_mode=mode)
            self.service.advance_decline_report(INDEX, ts(3), data_mode=mode)
            self.service.moving_average_participation(INDEX, ts(3), data_mode=mode)
            self.service.participation_report(INDEX, ts(3), data_mode=mode)
            self.service.concentration_report(INDEX, ts(3), data_mode=mode)
            self.service.leadership_report(INDEX, ts(3), data_mode=mode)
            self.service.breadth_regime(INDEX, ts(3), data_mode=mode)
            self.service.data_quality_report(INDEX, ts(3), data_mode=mode)
        self.assertEqual(before, {t: self.store.table_count(t) for t in tables})
        for name in dir(self.service):
            self.assertFalse(name.startswith(("ingest", "register", "record")), name)


class IsolationTests(unittest.TestCase):
    def test_module_does_not_import_trading_components(self) -> None:
        forbidden = ("src.execution", "src.desk_ops", "src.risk", "src.integrations", "src.desktop_app",
                     "src.qorvex_ui", "src.paper_trading", "psycopg", "kiteconnect", "requests", "urllib")
        for path in (ROOT / "src" / "breadth_intelligence").glob("*.py"):
            text = path.read_text(encoding="utf-8")
            for name in forbidden:
                self.assertNotIn(f"import {name}", text, f"{path.name} imports {name}")
                self.assertNotIn(f"from {name}", text, f"{path.name} imports {name}")

    def test_decision_engine_not_wired_to_breadth(self) -> None:
        text = (ROOT / "src" / "desk_ops" / "trade_decision_engine.py").read_text(encoding="utf-8")
        self.assertNotIn("breadth_intelligence", text)

    def test_execution_gates_remain_disabled(self) -> None:
        from src.execution import gates

        self.assertFalse(gates.REAL_EXECUTION_AVAILABLE)
        self.assertFalse(gates.order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
