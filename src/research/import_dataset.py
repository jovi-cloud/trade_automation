"""Reload exported CSV, JSONL, and manifest.json dataset packages."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

from src.market_data.errors import MarketDataError
from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.research.exceptions import ResearchImportError
from src.research.export import CSV_COLUMNS


_REQUIRED_MANIFEST_KEYS = (
    "dataset_id",
    "symbol",
    "timeframe",
    "requested_start",
    "requested_end",
    "record_count",
    "fingerprint_algorithm",
    "sha256_fingerprint",
)


@dataclass(frozen=True)
class LoadedDatasetPackage:
    """Reloaded manifest metadata and reconstructed MarketBar tuple."""

    package_dir: Path
    manifest: dict[str, object]
    bars: tuple[MarketBar, ...]
    data_format: str


def _parse_bool_str(raw: str) -> bool:
    norm = raw.strip().lower()
    if norm == "true":
        return True
    if norm == "false":
        return False
    raise ResearchImportError(f"Invalid boolean value for is_complete: {raw!r}")


def _parse_timestamp(raw: str) -> datetime:
    try:
        dt = datetime.fromisoformat(raw.strip())
    except ValueError as error:
        raise ResearchImportError(f"Invalid timestamp: {raw!r}") from error
    if dt.tzinfo is None:
        raise ResearchImportError(f"Timestamp must be timezone-aware: {raw!r}")
    return dt.astimezone(IST)


def _parse_decimal(raw: object, field_name: str) -> Decimal:
    if isinstance(raw, bool) or isinstance(raw, float) or raw is None:
        raise ResearchImportError(f"Invalid decimal for {field_name}: {raw!r}")
    try:
        dec = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as error:
        raise ResearchImportError(f"Invalid decimal for {field_name}: {raw!r}") from error
    if not dec.is_finite():
        raise ResearchImportError(f"Non-finite decimal for {field_name}: {raw!r}")
    return dec


def _bar_from_mapping(row: dict[str, object], *, from_csv: bool) -> MarketBar:
    try:
        is_comp = (
            _parse_bool_str(str(row["is_complete"]))
            if from_csv
            else row["is_complete"]
        )
        if not isinstance(is_comp, bool):
            raise ResearchImportError(f"is_complete must be boolean, got {is_comp!r}")
        vol_raw = row["volume"]
        if from_csv:
            vol_int = int(str(vol_raw).strip())
        else:
            if isinstance(vol_raw, bool) or not isinstance(vol_raw, int):
                raise ResearchImportError(f"volume must be int, got {vol_raw!r}")
            vol_int = vol_raw
        return MarketBar(
            symbol=str(row["symbol"]),
            exchange=str(row["exchange"]),
            timeframe=str(row["timeframe"]),
            timestamp=_parse_timestamp(str(row["timestamp"])),
            open=_parse_decimal(row["open"], "open"),
            high=_parse_decimal(row["high"], "high"),
            low=_parse_decimal(row["low"], "low"),
            close=_parse_decimal(row["close"], "close"),
            volume=vol_int,
            source=str(row["source"]),
            is_complete=is_comp,
            volume_status=str(row["volume_status"]),
        )
    except (KeyError, ValueError, MarketDataError) as error:
        if isinstance(error, ResearchImportError):
            raise
        raise ResearchImportError(f"Malformed candle record: {error}") from error


def load_exported_manifest(package_dir: str | Path) -> dict[str, object]:
    """Load and validate manifest.json from an exported dataset directory."""
    manifest_path = Path(package_dir) / "manifest.json"
    if not manifest_path.is_file():
        raise ResearchImportError(f"Missing manifest.json in {package_dir}")
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ResearchImportError(f"Invalid manifest.json: {error}") from error
    if not isinstance(payload, dict):
        raise ResearchImportError("manifest.json must contain a JSON object")
    missing = [k for k in _REQUIRED_MANIFEST_KEYS if k not in payload]
    if missing:
        raise ResearchImportError(f"manifest.json missing keys: {', '.join(missing)}")
    return payload


def load_candles_csv(csv_path: str | Path) -> tuple[MarketBar, ...]:
    """Load and reconstruct MarketBar records from candles.csv."""
    path = Path(csv_path)
    if not path.is_file():
        raise ResearchImportError(f"Missing CSV file: {path}")
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
            if header != list(CSV_COLUMNS):
                raise ResearchImportError(
                    f"Unexpected CSV header {header!r}; expected {list(CSV_COLUMNS)!r}"
                )
            bars = []
            for line_num, values in enumerate(reader, start=2):
                if len(values) != len(CSV_COLUMNS):
                    raise ResearchImportError(
                        f"CSV line {line_num} has {len(values)} columns, expected {len(CSV_COLUMNS)}"
                    )
                row = dict(zip(CSV_COLUMNS, values))
                bars.append(_bar_from_mapping(row, from_csv=True))
            return tuple(bars)
    except OSError as error:
        raise ResearchImportError(f"Failed reading CSV {path}: {error}") from error


def load_candles_jsonl(jsonl_path: str | Path) -> tuple[MarketBar, ...]:
    """Load and reconstruct MarketBar records from candles.jsonl."""
    path = Path(jsonl_path)
    if not path.is_file():
        raise ResearchImportError(f"Missing JSONL file: {path}")
    try:
        bars = []
        with path.open("r", encoding="utf-8") as handle:
            for line_num, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    raise ResearchImportError(f"Empty blank line in JSONL at line {line_num}")
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ResearchImportError(
                        f"Malformed JSONL at line {line_num}: {error}"
                    ) from error
                if not isinstance(row, dict):
                    raise ResearchImportError(f"JSONL line {line_num} must be an object")
                if set(row.keys()) != set(CSV_COLUMNS):
                    raise ResearchImportError(
                        f"JSONL line {line_num} has unexpected keys: {sorted(row.keys())}"
                    )
                bars.append(_bar_from_mapping(row, from_csv=False))
        return tuple(bars)
    except OSError as error:
        raise ResearchImportError(f"Failed reading JSONL {path}: {error}") from error


def load_exported_dataset(
    package_dir: str | Path,
    *,
    data_format: str | None = None,
) -> LoadedDatasetPackage:
    """Load manifest.json and candle records from an exported dataset directory."""
    pkg = Path(package_dir)
    manifest = load_exported_manifest(pkg)

    if data_format is not None:
        fmt = data_format.strip().lower()
        if fmt == "csv":
            bars = load_candles_csv(pkg / "candles.csv")
        elif fmt == "jsonl":
            bars = load_candles_jsonl(pkg / "candles.jsonl")
        else:
            raise ResearchImportError(f"Unsupported data_format: {data_format!r}")
        return LoadedDatasetPackage(
            package_dir=pkg,
            manifest=manifest,
            bars=bars,
            data_format=fmt,
        )

    csv_file = pkg / "candles.csv"
    jsonl_file = pkg / "candles.jsonl"
    if csv_file.is_file():
        return LoadedDatasetPackage(
            package_dir=pkg,
            manifest=manifest,
            bars=load_candles_csv(csv_file),
            data_format="csv",
        )
    if jsonl_file.is_file():
        return LoadedDatasetPackage(
            package_dir=pkg,
            manifest=manifest,
            bars=load_candles_jsonl(jsonl_file),
            data_format="jsonl",
        )
    raise ResearchImportError(f"No candles.csv or candles.jsonl found in {pkg}")
