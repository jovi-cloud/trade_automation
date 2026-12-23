"""Focused audit tests for QORVEX M2.1.1: reliability, temporal integrity, and adapters."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.macro_data import (  # noqa: E402
    FREQ_DAILY,
    FREQ_MONTHLY,
    FREQ_QUARTERLY,
    QUALITY_PROVISIONAL,
    QUALITY_REVISED,
    QUALITY_UNKNOWN_RELEASE,
    QUALITY_VALID,
    RELEASE_UNKNOWN,
    EiaCrudeOilAdapter,
    MacroDataError,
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


class MacroReliabilityAndTemporalAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "macro_audit.sqlite"
        self.store = MacroDataStore(self.db_path)
        register_default_m2_1_catalog(self.store)
        self.ingestion = MacroIngestionService(self.store)
        self.research = MacroResearchService(self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_sqlite_wal_mode_and_atomic_rollback_on_partial_failure(self) -> None:
        with closing(self.store.connect()) as conn:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        self.assertEqual(str(mode).lower(), "wal")

        valid_obs = MacroObservationInput(
            indicator_id="UST_10Y_YIELD",
            observation_period="2026-12-17",
            publication_timestamp="2026-12-17T23:00:00+00:00",
            value=Decimal("4.41"),
            unit="PERCENT",
            frequency=FREQ_DAILY,
            source_url="https://home.treasury.gov/",
        )
        invalid_obs = MacroObservationInput(
            indicator_id="UST_10Y_YIELD",
            observation_period="2026-12-18",
            publication_timestamp="2026-12-18T23:00:00+00:00",
            value=Decimal("4.45"),
            unit="INVALID_UNIT",
            frequency=FREQ_DAILY,
            source_url="https://home.treasury.gov/",
        )
        with self.assertRaises(MacroValidationError):
            self.ingestion.ingest_observations(
                source_id="US_TREASURY",
                indicator_id="UST_10Y_YIELD",
                observations=[valid_obs, invalid_obs],
            )

        # Neither observation nor batch row should be persisted on rollback
        self.assertEqual(self.store.list_observations("UST_10Y_YIELD"), [])
        with closing(self.store.connect()) as conn:
            batches = conn.execute("SELECT COUNT(*) FROM macro_ingestion_batches").fetchone()[0]
        self.assertEqual(batches, 0)

    def test_02_wal_lock_retry_exhaustion_fails_explicitly(self) -> None:
        locked_path = Path(self._tmp.name) / "locked.sqlite"
        with mock.patch("src.macro_data.store.sqlite3.connect") as mock_connect:
            conn = mock.MagicMock()
            conn.execute.side_effect = sqlite3.OperationalError("database is locked")
            mock_connect.return_value = conn
            with self.assertRaises(MacroDataError) as ctx:
                MacroDataStore(locked_path, wal_max_retries=2, wal_retry_delay_seconds=0.0)
        self.assertIn("macro_wal_init_failed", str(ctx.exception))

    def test_03_multi_revision_temporal_integrity_and_future_retrieval(self) -> None:
        mospi = MospiMacroAdapter()
        rev1 = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_GDP_YOY",
                        "observation_period": "2026-Q2",
                        "publication_timestamp": "2026-08-31T12:00:00+00:00",
                        "value": "6.70",
                        "frequency": FREQ_QUARTERLY,
                        "release_status": "PROVISIONAL",
                    }
                ]
            }
        )
        rev2 = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_GDP_YOY",
                        "observation_period": "2026-Q2",
                        "publication_timestamp": "2026-08-31T12:00:00+00:00",
                        "revision_timestamp": "2026-10-15T12:00:00+00:00",
                        "value": "6.85",
                        "frequency": FREQ_QUARTERLY,
                        "release_status": "REVISED",
                    }
                ]
            }
        )
        rev3 = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_GDP_YOY",
                        "observation_period": "2026-Q2",
                        "publication_timestamp": "2026-08-31T12:00:00+00:00",
                        "revision_timestamp": "2026-12-01T12:00:00+00:00",
                        "value": "6.92",
                        "frequency": FREQ_QUARTERLY,
                        "release_status": "REVISED",
                    }
                ]
            }
        )
        self.ingestion.ingest_from_payload(adapter=mospi, indicator_id="IN_GDP_YOY", raw_payload=rev1)
        self.ingestion.ingest_from_payload(adapter=mospi, indicator_id="IN_GDP_YOY", raw_payload=rev2)
        self.ingestion.ingest_from_payload(adapter=mospi, indicator_id="IN_GDP_YOY", raw_payload=rev3)

        # Before initial release -> empty
        self.assertEqual(self.ingestion.query_as_of("IN_GDP_YOY", "2026-08-31T11:59:59+00:00"), [])
        # After rev1, before rev2 -> 6.70 (even though retrieval_timestamp is 2026-12-20)
        q1 = self.ingestion.query_as_of("IN_GDP_YOY", "2026-09-15T00:00:00+00:00")
        self.assertEqual(len(q1), 1)
        self.assertEqual(q1[0].value, Decimal("6.70"))
        self.assertEqual(q1[0].quality_status, QUALITY_PROVISIONAL)
        # After rev2, before rev3 -> 6.85
        q2 = self.ingestion.query_as_of("IN_GDP_YOY", "2026-11-01T00:00:00+00:00")
        self.assertEqual(q2[0].value, Decimal("6.85"))
        self.assertEqual(q2[0].quality_status, QUALITY_REVISED)
        # After rev3 -> 6.92
        q3 = self.ingestion.query_as_of("IN_GDP_YOY", "2026-12-10T00:00:00+00:00")
        self.assertEqual(q3[0].value, Decimal("6.92"))
        self.assertEqual(q3[0].revision_id, 3)

    def test_04_multi_frequency_queries_and_never_infer_pub_from_period(self) -> None:
        # Missing publication_timestamp must stay RELEASE_UNKNOWN and never be inferred from period
        rbi = RbiPolicyRateAdapter()
        payload = json.dumps(
            {
                "records": [
                    {
                        "indicator_id": "RBI_REPO_RATE",
                        "effective_date": "2026-10-09",
                        "value": "6.50",
                    }
                ]
            }
        )
        self.ingestion.ingest_from_payload(adapter=rbi, indicator_id="RBI_REPO_RATE", raw_payload=payload)
        stored = self.store.list_observations("RBI_REPO_RATE")
        self.assertEqual(stored[0].publication_timestamp, RELEASE_UNKNOWN)
        self.assertEqual(stored[0].quality_status, QUALITY_UNKNOWN_RELEASE)
        self.assertEqual(self.ingestion.query_as_of("RBI_REPO_RATE", "2026-12-20T00:00:00+00:00"), [])

        # Multi-frequency: CPI monthly + IIP monthly
        mospi = MospiMacroAdapter()
        cpi_iip = json.dumps(
            {
                "releases": [
                    {
                        "indicator_id": "IN_CPI_YOY",
                        "observation_period": "2026-11",
                        "publication_timestamp": "2026-12-12T12:00:00+00:00",
                        "value": "5.48",
                        "frequency": FREQ_MONTHLY,
                    },
                    {
                        "indicator_id": "IN_IIP_YOY",
                        "observation_period": "2026-10",
                        "publication_timestamp": "2026-12-12T12:00:00+00:00",
                        "value": "3.50",
                        "frequency": FREQ_MONTHLY,
                    },
                ]
            }
        )
        self.ingestion.ingest_from_payload(adapter=mospi, indicator_id="IN_CPI_YOY", raw_payload=cpi_iip)
        self.ingestion.ingest_from_payload(adapter=mospi, indicator_id="IN_IIP_YOY", raw_payload=cpi_iip)
        self.assertEqual(len(self.ingestion.query_as_of("IN_CPI_YOY", "2026-12-15T00:00:00+00:00")), 1)
        self.assertEqual(len(self.ingestion.query_as_of("IN_IIP_YOY", "2026-12-15T00:00:00+00:00")), 1)

    def test_05_adapter_edge_cases_and_network_timeout_recovery(self) -> None:
        ust = UsTreasuryYieldAdapter()
        # Blank cell for 10 Yr is skipped cleanly without error or fabrication
        csv_with_blank = "Date,3 Mo,10 Yr\n12/18/2026,4.32,\n12/17/2026,4.33,4.41\n"
        parsed = ust.parse_payload(csv_with_blank, indicator_id="UST_10Y_YIELD")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].observation_period, "2026-12-17")

        # Seed valid data first
        self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload=csv_with_blank
        )
        self.assertEqual(len(self.store.list_observations("UST_10Y_YIELD")), 1)

        # Simulate network timeout during live fetch -> batch FAILED, prior data intact
        with mock.patch("src.macro_data.adapters.urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            fail_summary = self.ingestion.ingest_live(adapter=ust, indicator_id="UST_10Y_YIELD")
        self.assertEqual(fail_summary.status, "FAILED")
        self.assertIn("unreachable", fail_summary.error_detail or "")
        self.assertEqual(len(self.store.list_observations("UST_10Y_YIELD")), 1)

        # Subsequent recovery batch succeeds
        csv_recover = "Date,3 Mo,10 Yr\n12/18/2026,4.32,4.45\n12/17/2026,4.33,4.41\n"
        ok_summary = self.ingestion.ingest_from_payload(
            adapter=ust, indicator_id="UST_10Y_YIELD", raw_payload=csv_recover
        )
        self.assertEqual(ok_summary.status, "SUCCEEDED")
        self.assertEqual(ok_summary.inserted_count, 1)
        self.assertEqual(ok_summary.duplicate_count, 1)

        # RBI and MoSPI live fetch fail closed
        with self.assertRaises(MacroSourceUnavailableError):
            RbiPolicyRateAdapter().fetch_live()
        with self.assertRaises(MacroSourceUnavailableError):
            MospiMacroAdapter().fetch_live()

        # Research summary distinguishes NO_DATA/NEVER_RUN vs SUCCEEDED
        summary = self.research.get_freshness_and_quality_summary(
            now=datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc)
        )
        by_id = {row["indicator_id"]: row for row in summary}
        self.assertEqual(by_id["UST_10Y_YIELD"]["last_batch_status"], "SUCCEEDED")
        self.assertEqual(by_id["UST_10Y_YIELD"]["latest_quality_status"], QUALITY_VALID)
        self.assertEqual(by_id["EIA_WTI_SPOT_USD"]["last_batch_status"], "NEVER_RUN")
        self.assertEqual(by_id["EIA_WTI_SPOT_USD"]["latest_quality_status"], "NO_DATA")


if __name__ == "__main__":
    unittest.main()
