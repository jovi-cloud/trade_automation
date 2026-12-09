"""Tests for Stage L6.2 Deterministic Dataset Export and Verification."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from src.market_data import (
    CalendarEntry,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    VOLUME_UNAVAILABLE,
)
from src.research import (
    ResearchDatasetBuilder,
    ResearchExportError,
    ResearchImportError,
    export_dataset,
    load_candles_csv,
    load_candles_jsonl,
    load_exported_dataset,
    load_exported_manifest,
    verify_exported_dataset,
)


IST = ZoneInfo("Asia/Kolkata")


class _StubRepo:
    name = "stub_repo"

    def __init__(self, bars: tuple[MarketBar, ...] = ()) -> None:
        self._bars = bars

    def get_historical_bars(self, symbol, timeframe, start, end):
        return tuple(
            b
            for b in self._bars
            if b.symbol == symbol
            and b.timeframe == timeframe
            and start <= b.timestamp < end
        )


def _make_bar(
    ts: datetime,
    *,
    close_price: Decimal = Decimal("24010.123456"),
    volume: int = 0,
    volume_status: str = VOLUME_UNAVAILABLE,
) -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe="5m",
        timestamp=ts,
        open=Decimal("24000.00"),
        high=Decimal("24020.00"),
        low=Decimal("23990.00"),
        close=close_price,
        volume=volume,
        source="kite_historical",
        is_complete=True,
        volume_status=volume_status,
    )


def _calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 4)),),
        default_source="test_calendar",
    )


class TestResearchDatasetExportAndVerification(unittest.TestCase):
    """Covers all 18 required test scenarios for Stage L6.2."""

    def setUp(self) -> None:
        self.start = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        self.end = datetime(2030, 1, 4, 9, 30, tzinfo=IST)
        self.bars = tuple(
            _make_bar(self.start + timedelta(minutes=5 * i))
            for i in range(3)
        )
        self.builder = ResearchDatasetBuilder(
            _StubRepo(self.bars),
            _calendar(),
            clock=lambda: datetime(2030, 1, 4, 16, 0, tzinfo=IST),
        )
        self.dataset = self.builder.build(
            symbol="NIFTY", timeframe="5m", start=self.start, end=self.end
        )

    def test_01_csv_export_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir, formats=("csv",))
            loaded = load_exported_dataset(res.export_dir, data_format="csv")
            self.assertEqual(loaded.data_format, "csv")
            self.assertEqual(loaded.bars, self.dataset.bars)

    def test_02_jsonl_export_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir, formats=("jsonl",))
            loaded = load_exported_dataset(res.export_dir, data_format="jsonl")
            self.assertEqual(loaded.data_format, "jsonl")
            self.assertEqual(loaded.bars, self.dataset.bars)

    def test_03_manifest_export_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            manifest = load_exported_manifest(res.export_dir)
            self.assertEqual(manifest["dataset_id"], self.dataset.dataset_id)
            self.assertEqual(manifest["sha256_fingerprint"], self.dataset.sha256_fingerprint)
            self.assertEqual(manifest["record_count"], 3)

    def test_04_independent_csv_and_jsonl_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root_csv = Path(tmpdir) / "csv_only"
            root_jsonl = Path(tmpdir) / "jsonl_only"
            r_csv = export_dataset(self.dataset, root_csv, formats=("csv",))
            r_jsonl = export_dataset(self.dataset, root_jsonl, formats=("jsonl",))

            self.assertIsNotNone(r_csv.csv_path)
            self.assertIsNone(r_csv.jsonl_path)
            self.assertFalse((r_csv.export_dir / "candles.jsonl").exists())

            self.assertIsNone(r_jsonl.csv_path)
            self.assertIsNotNone(r_jsonl.jsonl_path)
            self.assertFalse((r_jsonl.export_dir / "candles.csv").exists())

            self.assertTrue(verify_exported_dataset(r_csv.export_dir).is_valid)
            self.assertTrue(verify_exported_dataset(r_jsonl.export_dir).is_valid)

    def test_05_byte_for_byte_deterministic_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            d1 = Path(tmpdir) / "run1"
            d2 = Path(tmpdir) / "run2"
            # Even with a different generation timestamp, data files MUST be byte-identical
            ds2 = ResearchDatasetBuilder(
                _StubRepo(self.bars),
                _calendar(),
                clock=lambda: datetime(2030, 1, 5, 11, 0, tzinfo=IST),
            ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

            r1 = export_dataset(self.dataset, d1)
            r2 = export_dataset(ds2, d2)

            self.assertEqual(r1.csv_path.read_bytes(), r2.csv_path.read_bytes())
            self.assertEqual(r1.jsonl_path.read_bytes(), r2.jsonl_path.read_bytes())
            self.assertEqual(r1.sha256_fingerprint, r2.sha256_fingerprint)

    def test_06_fingerprint_preservation_verified_on_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            report = verify_exported_dataset(res.export_dir)
            self.assertTrue(report.is_valid)
            self.assertTrue(report.fingerprint_match)
            self.assertEqual(report.computed_fingerprint, self.dataset.sha256_fingerprint)
            self.assertEqual(report.formats_checked, ("csv", "jsonl"))

    def test_07_modified_candle_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            csv_text = res.csv_path.read_text(encoding="utf-8")
            res.csv_path.write_text(
                csv_text.replace("24010.123456", "24099.123456", 1),
                encoding="utf-8",
            )
            report = verify_exported_dataset(res.export_dir, formats=("csv",))
            self.assertFalse(report.is_valid)
            self.assertFalse(report.fingerprint_match)

    def test_08_missing_candle_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            lines = res.jsonl_path.read_text(encoding="utf-8").splitlines()
            res.jsonl_path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
            report = verify_exported_dataset(res.export_dir, formats=("jsonl",))
            self.assertFalse(report.is_valid)
            self.assertEqual(report.actual_record_count, 2)

    def test_09_and_10_added_and_duplicate_candle_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            lines = res.jsonl_path.read_text(encoding="utf-8").splitlines()
            # Duplicate the first candle line (adds 1 record + introduces duplicate)
            res.jsonl_path.write_text("\n".join(lines + [lines[0]]) + "\n", encoding="utf-8")
            report = verify_exported_dataset(res.export_dir, formats=("jsonl",))
            self.assertFalse(report.is_valid)
            self.assertEqual(report.actual_record_count, 4)

    def test_11_malformed_files_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            res.csv_path.write_text("bad,header\n1,2\n", encoding="utf-8")
            report = verify_exported_dataset(res.export_dir, formats=("csv",))
            self.assertFalse(report.is_valid)
            self.assertTrue(any("Unexpected CSV header" in e for e in report.errors))

            res.jsonl_path.write_text("{not json\n", encoding="utf-8")
            report_j = verify_exported_dataset(res.export_dir, formats=("jsonl",))
            self.assertFalse(report_j.is_valid)

    def test_12_missing_manifest_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            res.manifest_path.unlink()
            report = verify_exported_dataset(res.export_dir)
            self.assertFalse(report.is_valid)
            with self.assertRaises(ResearchImportError):
                load_exported_manifest(res.export_dir)

    def test_13_manifest_tampering_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            manifest = json.loads(res.manifest_path.read_text(encoding="utf-8"))
            manifest["sha256_fingerprint"] = "0" * 64
            res.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            report = verify_exported_dataset(res.export_dir)
            self.assertFalse(report.is_valid)
            self.assertFalse(report.fingerprint_match)

    def test_14_existing_destination_not_silently_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            export_dataset(self.dataset, tmpdir)
            with self.assertRaises(ResearchExportError):
                export_dataset(self.dataset, tmpdir, overwrite=False)
            # Explicit overwrite=True succeeds
            res2 = export_dataset(self.dataset, tmpdir, overwrite=True)
            self.assertTrue(verify_exported_dataset(res2.export_dir).is_valid)

    def test_15_and_16_unavailable_volume_and_decimal_precision_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(self.dataset, tmpdir)
            bars_csv = load_candles_csv(res.csv_path)
            bars_jsonl = load_candles_jsonl(res.jsonl_path)
            for bars in (bars_csv, bars_jsonl):
                self.assertEqual(bars[0].close, Decimal("24010.123456"))
                self.assertEqual(bars[0].volume, 0)
                self.assertEqual(bars[0].volume_status, VOLUME_UNAVAILABLE)

    def test_17_empty_dataset_export_and_verification(self) -> None:
        empty_ds = ResearchDatasetBuilder(
            _StubRepo(()),
            _calendar(),
            clock=lambda: datetime(2030, 1, 4, 16, 0, tzinfo=IST),
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_dataset(empty_ds, tmpdir)
            report = verify_exported_dataset(res.export_dir)
            self.assertTrue(report.is_valid)
            self.assertEqual(report.actual_record_count, 0)

    def test_18_filesystem_error_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a regular file where export_root should be, triggering OSError -> ResearchExportError
            bad_root = Path(tmpdir) / "not_a_dir"
            bad_root.write_text("file", encoding="utf-8")
            with self.assertRaises(ResearchExportError):
                export_dataset(self.dataset, bad_root)


if __name__ == "__main__":
    unittest.main()
