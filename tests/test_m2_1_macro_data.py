"""Deterministic unit and integration tests for QORVEX M2.1 macro data foundation."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.macro_data import (  # noqa: E402
    FREQ_DAILY,
    FREQ_MONTHLY,
    QUALITY_PROVISIONAL,
    QUALITY_REVISED,
    QUALITY_UNKNOWN_RELEASE,
    QUALITY_VALID,
    RELEASE_UNKNOWN,
    EiaCrudeOilAdapter,
    MacroDataStore,
    MacroIngestionService,
    MacroObservationInput,
    MacroResearchService,
    MacroSourceUnavailableError,
    MacroValidationError,
    MospiMacroAdapter,
    RbiPolicyRateAdapter,
    UsTreasuryYieldAdapter,
    register_default_m2_1_catalog,
)


TREASURY_CSV_FIXTURE = """Date,1 Mo,2 Mo,3 Mo,6 Mo,1 Yr,2 Yr,3 Yr,5 Yr,7 Yr,10 Yr,20 Yr,30 Yr
12/18/2026,4.35,4.34,4.32,4.28,4.18,4.24,4.26,4.31,4.38,4.45,4.72,4.64
12/17/2026,4.36,4.35,4.33,4.29,4.19,4.22,4.25,4.29,4.36,4.41,4.68,4.60
"""

EIA_JSON_FIXTURE = json.dumps(
    {
        "response": {
            "data": [
                {
                    "period": "2026-12-18",
                    "series": "RBRTE",
                    "value": "73.45",
                    "publication_timestamp": "2026-12-18T21:00:00+00:00",
                },
                {
                    "period": "2026-12-17",
                    "series": "RBRTE",
                    "value": "72.90",
                    "publication_timestamp": "2026-12-17T21:00:00+00:00",
                },
            ]
        }
    }
)

RBI_JSON_FIXTURE = json.dumps(
    {
        "records": [
            {
                "indicator_id": "RBI_REPO_RATE",
                "effective_date": "2026-12-06",
                "publication_timestamp": "2026-12-06T04:30:00+00:00",
                "value": "6.50",
                "unit": "PERCENT",
                "frequency": "EVENT",
            }
        ]
    }
)


class MacroDataFoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "macro_research.sqlite"
        self.store = MacroDataStore(self.db_path)
        register_default_m2_1_catalog(self.store)
        self.ingestion = MacroIngestionService(self.store)
        self.research = MacroResearchService(self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_source_parsing_all_four_adapters(self) -> None:
        ust = UsTreasuryYieldAdapter()
        ust_10y = ust.parse_payload(TREASURY_CSV_FIXTURE, indicator_id="UST_10Y_YIELD")
        self.assertEqual(len(ust_10y), 2)
        self.assertEqual(ust_10y[0].observation_period, "2026-12-18")
        self.assertEqual(ust_10y[0].value, Decimal("4.45"))
        self.assertEqual(ust_10y[0].unit, "PERCENT")

        eia = EiaCrudeOilAdapter()
        brent = eia.parse_payload(EIA_JSON_FIXTURE, indicator_id="EIA_BRENT_SPOT_USD")
        self.assertEqual(len(brent), 2)
        self.assertEqual(brent[0].value, Decimal("73.45"))
        self.assertEqual(brent[0].currency, "USD")

        rbi = RbiPolicyRateAdapter()
        repo = rbi.parse_payload(RBI_JSON_FIXTURE, indicator_id="RBI_REPO_RATE")
        self.assertEqual(len(repo), 1)
        self.assertEqual(repo[0].value, Decimal("6.50"))
        self.assertEqual(repo[0].publication_timestamp, "2026-12-06T04:30:00+00:00")

        mospi = MospiMacroAdapter()
        cpi_payload = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_CPI_YOY",
                        "observation_period": "2026-11",
                        "publication_timestamp": "2026-12-12T12:00:00+00:00",
                        "value": "5.48",
                        "release_status": "PROVISIONAL",
                    }
                ]
            }
        )
        cpi = mospi.parse_payload(cpi_payload, indicator_id="IN_CPI_YOY")
        self.assertEqual(len(cpi), 1)
        self.assertEqual(cpi[0].quality_status, QUALITY_PROVISIONAL)

    def test_02_validation_rejects_unit_and_frequency_mismatch(self) -> None:
        bad_unit = MacroObservationInput(
            indicator_id="UST_10Y_YIELD",
            observation_period="2026-12-18",
            publication_timestamp="2026-12-18T23:00:00+00:00",
            value=Decimal("4.45"),
            unit="BPS",
            frequency=FREQ_DAILY,
            source_url="https://home.treasury.gov/",
        )
        with self.assertRaises(MacroValidationError):
            self.ingestion.ingest_observations(
                source_id="US_TREASURY",
                indicator_id="UST_10Y_YIELD",
                observations=[bad_unit],
            )

        bad_freq = MacroObservationInput(
            indicator_id="UST_10Y_YIELD",
            observation_period="2026-12-18",
            publication_timestamp="2026-12-18T23:00:00+00:00",
            value=Decimal("4.45"),
            unit="PERCENT",
            frequency=FREQ_MONTHLY,
            source_url="https://home.treasury.gov/",
        )
        with self.assertRaises(MacroValidationError):
            self.ingestion.ingest_observations(
                source_id="US_TREASURY",
                indicator_id="UST_10Y_YIELD",
                observations=[bad_freq],
            )

    def test_03_duplicate_prevention_and_idempotent_ingestion(self) -> None:
        ust = UsTreasuryYieldAdapter()
        s1 = self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload=TREASURY_CSV_FIXTURE
        )
        self.assertEqual(s1.status, "SUCCEEDED")
        self.assertEqual(s1.inserted_count, 2)
        self.assertEqual(s1.duplicate_count, 0)

        s2 = self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload=TREASURY_CSV_FIXTURE
        )
        self.assertEqual(s2.status, "SUCCEEDED")
        self.assertEqual(s2.inserted_count, 0)
        self.assertEqual(s2.duplicate_count, 2)
        self.assertEqual(s2.revision_count, 0)
        self.assertEqual(len(self.store.list_observations("UST_10Y_YIELD")), 2)

    def test_04_revision_tracking_and_point_in_time_as_of_prevents_lookahead(self) -> None:
        mospi = MospiMacroAdapter()
        provisional_payload = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_CPI_YOY",
                        "observation_period": "2026-11",
                        "publication_timestamp": "2026-12-12T12:00:00+00:00",
                        "value": "5.48",
                        "release_status": "PROVISIONAL",
                    }
                ]
            }
        )
        revised_payload = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_CPI_YOY",
                        "observation_period": "2026-11",
                        "publication_timestamp": "2026-12-12T12:00:00+00:00",
                        "revision_timestamp": "2027-01-12T12:00:00+00:00",
                        "value": "5.52",
                        "release_status": "REVISED",
                    }
                ]
            }
        )
        s1 = self.ingestion.ingest_from_payload(
            adapter=mospi, indicator_id="IN_CPI_YOY", raw_payload=provisional_payload
        )
        self.assertEqual(s1.inserted_count, 1)

        s2 = self.ingestion.ingest_from_payload(
            adapter=mospi, indicator_id="IN_CPI_YOY", raw_payload=revised_payload
        )
        self.assertEqual(s2.revision_count, 1)

        all_revs = self.store.list_observations("IN_CPI_YOY", latest_only=False)
        self.assertEqual(len(all_revs), 2)
        self.assertEqual(all_revs[0].revision_id, 1)
        self.assertFalse(all_revs[0].is_latest_revision)
        self.assertEqual(all_revs[1].revision_id, 2)
        self.assertTrue(all_revs[1].is_latest_revision)
        self.assertEqual(all_revs[1].quality_status, QUALITY_REVISED)

        # Before initial publication -> empty (no look-ahead)
        before_pub = self.ingestion.query_as_of("IN_CPI_YOY", "2026-12-12T11:59:59+00:00")
        self.assertEqual(before_pub, [])

        # After initial publication, before revision -> sees provisional 5.48, not revised 5.52
        at_provisional = self.ingestion.query_as_of("IN_CPI_YOY", "2026-12-20T00:00:00+00:00")
        self.assertEqual(len(at_provisional), 1)
        self.assertEqual(at_provisional[0].value, Decimal("5.48"))
        self.assertEqual(at_provisional[0].revision_id, 1)

        # After revision timestamp -> sees revised 5.52
        at_revised = self.ingestion.query_as_of("IN_CPI_YOY", "2027-01-12T12:00:00+00:00")
        self.assertEqual(len(at_revised), 1)
        self.assertEqual(at_revised[0].value, Decimal("5.52"))
        self.assertEqual(at_revised[0].revision_id, 2)

        rev_history = self.research.get_revision_history("IN_CPI_YOY")
        self.assertEqual(len(rev_history), 1)
        self.assertEqual(rev_history[0]["old_value"], "5.48")
        self.assertEqual(rev_history[0]["new_value"], "5.52")

    def test_05_unknown_release_timestamp_excluded_from_causal_as_of(self) -> None:
        eia = EiaCrudeOilAdapter()
        payload_no_pub = json.dumps(
            {
                "response": {
                    "data": [
                        {
                            "period": "2026-12-18",
                            "series": "RBRTE",
                            "value": "73.45",
                        }
                    ]
                }
            }
        )
        s = self.ingestion.ingest_from_payload(
            adapter=eia, indicator_id="EIA_BRENT_SPOT_USD", raw_payload=payload_no_pub
        )
        self.assertEqual(s.inserted_count, 1)

        stored = self.store.list_observations("EIA_BRENT_SPOT_USD")
        self.assertEqual(stored[0].publication_timestamp, RELEASE_UNKNOWN)
        self.assertEqual(stored[0].quality_status, QUALITY_UNKNOWN_RELEASE)

        # Excluded by default in causal as_of query
        self.assertEqual(
            self.ingestion.query_as_of("EIA_BRENT_SPOT_USD", "2030-01-01T00:00:00+00:00"),
            [],
        )
        # Included only if explicitly requested
        explicit = self.ingestion.query_as_of(
            "EIA_BRENT_SPOT_USD",
            "2030-01-01T00:00:00+00:00",
            include_unknown_release=True,
        )
        self.assertEqual(len(explicit), 1)

    def test_06_missing_period_detection_and_failure_recovery(self) -> None:
        ust = UsTreasuryYieldAdapter()
        self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload=TREASURY_CSV_FIXTURE
        )
        missing = self.ingestion.detect_missing_periods(
            "UST_10Y_YIELD", ["2026-12-16", "2026-12-17", "2026-12-18"]
        )
        self.assertEqual(missing, ["2026-12-16"])
        # No fabricated observation inserted for 2026-12-16
        self.assertEqual(len(self.store.list_observations("UST_10Y_YIELD")), 2)

        # Corrupted payload fails closed and preserves prior observations
        failed = self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload="NOT_A_VALID_CSV"
        )
        self.assertEqual(failed.status, "FAILED")
        self.assertIsNotNone(failed.error_detail)
        self.assertEqual(len(self.store.list_observations("UST_10Y_YIELD")), 2)

        # EIA live fetch without API key fails closed
        with mock.patch.dict(os.environ, {}, clear=True):
            eia = EiaCrudeOilAdapter(api_key="")
            with self.assertRaises(MacroSourceUnavailableError):
                eia.fetch_live(indicator_id="EIA_BRENT_SPOT_USD")
            live_fail = self.ingestion.ingest_live(
                adapter=eia, indicator_id="EIA_BRENT_SPOT_USD"
            )
            self.assertEqual(live_fail.status, "FAILED")

    def test_07_research_service_catalog_and_quality_summary(self) -> None:
        ust = UsTreasuryYieldAdapter()
        self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload=TREASURY_CSV_FIXTURE
        )
        catalog = self.research.get_indicator_catalog()
        ids = {row["indicator_id"] for row in catalog}
        self.assertIn("RBI_REPO_RATE", ids)
        self.assertIn("IN_CPI_YOY", ids)
        self.assertIn("UST_10Y_YIELD", ids)
        self.assertIn("EIA_BRENT_SPOT_USD", ids)

        summary = self.research.get_freshness_and_quality_summary()
        ust_summary = next(r for r in summary if r["indicator_id"] == "UST_10Y_YIELD")
        self.assertEqual(ust_summary["latest_observation_period"], "2026-12-18")
        self.assertEqual(ust_summary["latest_value"], "4.45")
        self.assertEqual(ust_summary["latest_quality_status"], QUALITY_VALID)
        self.assertEqual(ust_summary["last_batch_status"], "SUCCEEDED")


if __name__ == "__main__":
    unittest.main()
