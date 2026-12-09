"""Deterministic CSV, JSONL, and manifest export for L6.1 ResearchDataset."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterable

from src.market_data.session import IST
from src.research.exceptions import ResearchExportError
from src.research.manifest import canonical_decimal_str
from src.research.models import ResearchDataset


CSV_COLUMNS = (
    "symbol",
    "exchange",
    "timeframe",
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "volume_status",
    "source",
    "is_complete",
)
SUPPORTED_EXPORT_FORMATS = ("csv", "jsonl")


@dataclass(frozen=True)
class DatasetExportResult:
    """Result of exporting a ResearchDataset to disk."""

    dataset_id: str
    export_dir: Path
    manifest_path: Path
    csv_path: Path | None
    jsonl_path: Path | None
    formats_exported: tuple[str, ...]
    record_count: int
    sha256_fingerprint: str


def _canonical_row_dict(bar) -> dict[str, object]:
    return {
        "symbol": bar.symbol,
        "exchange": bar.exchange,
        "timeframe": bar.timeframe,
        "timestamp": bar.timestamp.astimezone(IST).isoformat(),
        "open": canonical_decimal_str(bar.open),
        "high": canonical_decimal_str(bar.high),
        "low": canonical_decimal_str(bar.low),
        "close": canonical_decimal_str(bar.close),
        "volume": int(bar.volume),
        "volume_status": bar.volume_status,
        "source": bar.source,
        "is_complete": bool(bar.is_complete),
    }


def export_dataset(
    dataset: ResearchDataset,
    export_root: str | Path,
    *,
    formats: Iterable[str] = SUPPORTED_EXPORT_FORMATS,
    overwrite: bool = False,
) -> DatasetExportResult:
    """Export a ResearchDataset deterministically to <export_root>/<dataset_id>/."""
    if not isinstance(dataset, ResearchDataset):
        raise ResearchExportError("dataset must be a ResearchDataset")

    norm_formats = tuple(dict.fromkeys(str(f).strip().lower() for f in formats))
    if not norm_formats:
        raise ResearchExportError("At least one export format must be specified")
    for fmt in norm_formats:
        if fmt not in SUPPORTED_EXPORT_FORMATS:
            raise ResearchExportError(f"Unsupported export format: {fmt!r}")

    target_dir = Path(export_root) / dataset.dataset_id
    if target_dir.exists() and not overwrite:
        raise ResearchExportError(
            f"Export destination already exists: {target_dir}"
        )

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = target_dir / "manifest.json"
        manifest_payload = (
            json.dumps(
                dataset.manifest.to_dict(),
                indent=2,
                sort_keys=True,
                ensure_ascii=True,
            )
            + "\n"
        )
        manifest_path.write_text(manifest_payload, encoding="utf-8", newline="\n")

        csv_path: Path | None = None
        jsonl_path: Path | None = None

        if "csv" in norm_formats:
            csv_path = target_dir / "candles.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(CSV_COLUMNS)
                for bar in dataset.bars:
                    row = _canonical_row_dict(bar)
                    writer.writerow(
                        [
                            "true" if k == "is_complete" and row[k] else (
                                "false" if k == "is_complete" else row[k]
                            )
                            for k in CSV_COLUMNS
                        ]
                    )

        if "jsonl" in norm_formats:
            jsonl_path = target_dir / "candles.jsonl"
            with jsonl_path.open("w", encoding="utf-8", newline="\n") as handle:
                for bar in dataset.bars:
                    row = _canonical_row_dict(bar)
                    handle.write(
                        json.dumps(
                            row,
                            sort_keys=True,
                            separators=(",", ":"),
                            ensure_ascii=True,
                        )
                        + "\n"
                    )
    except OSError as error:
        raise ResearchExportError(
            f"Failed to export dataset {dataset.dataset_id} to {target_dir}: {error}"
        ) from error

    return DatasetExportResult(
        dataset_id=dataset.dataset_id,
        export_dir=target_dir,
        manifest_path=manifest_path,
        csv_path=csv_path,
        jsonl_path=jsonl_path,
        formats_exported=norm_formats,
        record_count=dataset.record_count,
        sha256_fingerprint=dataset.sha256_fingerprint,
    )
