"""Integrity and fingerprint verification for exported research datasets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from src.research.exceptions import ResearchImportError
from src.research.import_dataset import (
    load_candles_csv,
    load_candles_jsonl,
    load_exported_manifest,
)
from src.research.manifest import (
    FINGERPRINT_ALGORITHM,
    build_dataset_id,
    compute_dataset_fingerprint,
)


@dataclass(frozen=True)
class DatasetVerificationReport:
    """Structured integrity report for an exported research dataset package."""

    package_dir: str
    is_valid: bool
    dataset_id: str
    expected_fingerprint: str
    computed_fingerprint: str
    fingerprint_match: bool
    expected_record_count: int
    actual_record_count: int
    formats_checked: tuple[str, ...]
    errors: tuple[str, ...]


def verify_exported_dataset(
    package_dir: str | Path,
    *,
    formats: Iterable[str] | None = None,
) -> DatasetVerificationReport:
    """Independently recompute SHA-256 fingerprint and verify an exported dataset."""
    pkg = Path(package_dir)
    errors: list[str] = []

    try:
        manifest = load_exported_manifest(pkg)
    except ResearchImportError as error:
        return DatasetVerificationReport(
            package_dir=str(pkg),
            is_valid=False,
            dataset_id="",
            expected_fingerprint="",
            computed_fingerprint="",
            fingerprint_match=False,
            expected_record_count=0,
            actual_record_count=0,
            formats_checked=(),
            errors=(str(error),),
        )

    dataset_id = str(manifest.get("dataset_id", ""))
    symbol = str(manifest.get("symbol", ""))
    timeframe = str(manifest.get("timeframe", ""))
    expected_fp = str(manifest.get("sha256_fingerprint", ""))
    expected_count = manifest.get("record_count", -1)
    algo = str(manifest.get("fingerprint_algorithm", ""))

    if algo != FINGERPRINT_ALGORITHM:
        errors.append(f"Unsupported fingerprint_algorithm: {algo!r}")
    if not isinstance(expected_count, int) or isinstance(expected_count, bool) or expected_count < 0:
        errors.append(f"Invalid manifest record_count: {expected_count!r}")
        expected_count = 0

    try:
        req_start = datetime.fromisoformat(str(manifest["requested_start"]))
        req_end = datetime.fromisoformat(str(manifest["requested_end"]))
    except ValueError as error:
        errors.append(f"Invalid manifest requested_start/end: {error}")
        req_start = None
        req_end = None

    expected_id = build_dataset_id(symbol, timeframe, expected_fp) if expected_fp else ""
    if dataset_id != expected_id:
        errors.append(
            f"dataset_id mismatch: manifest has {dataset_id!r}, expected {expected_id!r}"
        )

    if formats is None:
        to_check = []
        if (pkg / "candles.csv").is_file():
            to_check.append("csv")
        if (pkg / "candles.jsonl").is_file():
            to_check.append("jsonl")
        if not to_check:
            errors.append(f"No data files (candles.csv or candles.jsonl) found in {pkg}")
    else:
        to_check = list(dict.fromkeys(str(f).strip().lower() for f in formats))
        if not to_check:
            errors.append("No formats specified for verification")

    checked: list[str] = []
    last_computed_fp = ""
    last_actual_count = 0
    all_fp_match = bool(to_check)

    for fmt in to_check:
        try:
            if fmt == "csv":
                bars = load_candles_csv(pkg / "candles.csv")
            elif fmt == "jsonl":
                bars = load_candles_jsonl(pkg / "candles.jsonl")
            else:
                errors.append(f"Unsupported format in verification: {fmt!r}")
                all_fp_match = False
                continue
        except ResearchImportError as error:
            errors.append(f"{fmt}: {error}")
            all_fp_match = False
            continue

        checked.append(fmt)
        last_actual_count = len(bars)
        if len(bars) != expected_count:
            errors.append(
                f"{fmt}: record_count mismatch (manifest={expected_count}, actual={len(bars)})"
            )

        if req_start is not None and req_end is not None:
            computed_fp = compute_dataset_fingerprint(
                symbol=symbol,
                timeframe=timeframe,
                start=req_start,
                end=req_end,
                bars=bars,
            )
            last_computed_fp = computed_fp
            if computed_fp != expected_fp:
                all_fp_match = False
                errors.append(
                    f"{fmt}: SHA-256 fingerprint mismatch (expected={expected_fp}, computed={computed_fp})"
                )
        else:
            all_fp_match = False

    is_valid = len(errors) == 0 and all_fp_match and len(checked) > 0
    return DatasetVerificationReport(
        package_dir=str(pkg),
        is_valid=is_valid,
        dataset_id=dataset_id,
        expected_fingerprint=expected_fp,
        computed_fingerprint=last_computed_fp,
        fingerprint_match=all_fp_match and len(checked) > 0,
        expected_record_count=expected_count,
        actual_record_count=last_actual_count,
        formats_checked=tuple(checked),
        errors=tuple(errors),
    )
