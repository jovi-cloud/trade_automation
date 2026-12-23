"""Dataset connector: registration, provenance, permission, schema and quality checks, and manifests.

Order of checks (nothing is opened before step 3):
1. Provenance and licence references must be present.
2. Restricted-source guard: a file named like the restricted historical CSV, or any registration
   naming its source id, is evaluated against that source's permission record. The guard compares
   names only; it never stats, opens, hashes or copies the file.
3. Permission gate (authoritative, shared with ingestion): the latest permission record must be
   AVAILABLE_AND_AUTHORISED and grant every required use.
4. Declared timeframe and timezone must be supported (Asia/Kolkata only).
5. Pre-scan: header columns, timezone offsets (+05:30 only), optional instrument column, bar spacing.
6. Duplicate guard: a file whose SHA-256 matches an already ingested dataset of the same source is
   not ingested again (ALREADY_REGISTERED returns the existing version); a changed file becomes a new
   dataset version.
   Ingestion (source values preserved as received) and quality assessment (duplicates, missing
   candles, OHLC consistency, calendar slots).
7. Reproducible manifest: a hash over the dataset identity, file hash, content hash, quality report
   hash and declared metadata (excluding the registration time).
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .ingestion import _resolve_columns, file_sha256
from .models import ENGINE_VERSION, SUPPORTED_TIMEFRAMES, TIMEFRAME_MINUTES, DatasetInfo
from .permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission
from .timeutil import parse_ist

RESTRICTED_FILE_NAMES = ("NIFTY 50_5minute.csv",)
SUPPORTED_TIMEZONES = ("Asia/Kolkata",)
MANIFEST_VERSION = "manifest.v1"

REGISTERED = "REGISTERED"
ALREADY_REGISTERED = "ALREADY_REGISTERED"
PROVENANCE_MISSING = "PROVENANCE_MISSING"
RESTRICTED_SOURCE_BLOCKED = "RESTRICTED_SOURCE_BLOCKED"
PERMISSION_BLOCKED = "PERMISSION_BLOCKED"
TIMEZONE_INVALID = "TIMEZONE_INVALID"
SCHEMA_INVALID = "SCHEMA_INVALID"
INSTRUMENT_MISMATCH = "INSTRUMENT_MISMATCH"
SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
INGESTION_FAILED = "INGESTION_FAILED"

_QUALITY_GROUPS = {
    "duplicates": ("DUPLICATE_TIMESTAMP_IDENTICAL", "DUPLICATE_TIMESTAMP_CONFLICTING"),
    "missing_candles": ("MISSING_INTERVALS", "SHORT_SESSION", "PARTIAL_SESSION"),
    "invalid_ohlc": ("INVALID_OHLC_RELATIONSHIP", "MISSING_OHLC_VALUE"),
    "invalid_timestamps": ("INVALID_TIMESTAMP", "UNEXPECTED_TIMESTAMP", "UNEXPECTED_TRADING_DATE",
                           "NON_MONOTONIC_TIMESTAMP"),
}


@dataclass(frozen=True)
class SourceRegistration:
    path: str
    source_id: str
    name: str
    instrument: str
    timeframe: str = "5m"
    declared_timezone: str = "Asia/Kolkata"
    provenance_reference: str = ""
    licence_reference: str = ""
    synthetic_provenance: bool = False


@dataclass(frozen=True)
class ConnectorReport:
    status: str
    reasons: tuple[str, ...]
    dataset: DatasetInfo | None = None
    quality: dict[str, Any] = field(default_factory=dict)
    manifest: dict[str, Any] = field(default_factory=dict)
    manifest_hash: str | None = None
    file_opened: bool = False

    @property
    def registered(self) -> bool:
        return self.status in (REGISTERED, ALREADY_REGISTERED)


def _is_restricted(reg: SourceRegistration) -> bool:
    return reg.source_id == HISTORICAL_CSV_SOURCE_ID or Path(reg.path).name in RESTRICTED_FILE_NAMES


def _offset_ok(raw: str) -> bool:
    text = raw.strip()
    if "+" in text[10:] or text.endswith("Z") or text[10:].count("-") > 0:
        return text.endswith("+05:30") or text.endswith("+0530")
    return True


def manifest_hash(manifest: dict[str, Any]) -> str:
    material = {k: v for k, v in manifest.items() if k != "registered_at"}
    return hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class DatasetConnector:
    def __init__(self, lab_service: Any, evidence_store: Any = None) -> None:
        self.lab = lab_service
        self.evidence_store = evidence_store

    def register(self, reg: SourceRegistration) -> ConnectorReport:
        if not reg.provenance_reference.strip() or not reg.licence_reference.strip():
            return ConnectorReport(PROVENANCE_MISSING, ("provenance and licence references are required before a "
                                                        "source can be opened",))
        if _is_restricted(reg):
            decision = evaluate_permission(self.lab.store.latest_permission(HISTORICAL_CSV_SOURCE_ID),
                                           HISTORICAL_CSV_SOURCE_ID)
            if not decision.allowed:
                return ConnectorReport(RESTRICTED_SOURCE_BLOCKED, (
                    f"restricted source {HISTORICAL_CSV_SOURCE_ID} is not authorised; the file was not opened",
                    *decision.reasons))
            if reg.source_id != HISTORICAL_CSV_SOURCE_ID:
                return ConnectorReport(RESTRICTED_SOURCE_BLOCKED, (
                    "a restricted file must be registered under its own source id",))
        decision = evaluate_permission(self.lab.store.latest_permission(reg.source_id), reg.source_id)
        if not decision.allowed:
            return ConnectorReport(PERMISSION_BLOCKED, decision.reasons)
        if reg.timeframe not in SUPPORTED_TIMEFRAMES or reg.timeframe not in TIMEFRAME_MINUTES:
            return ConnectorReport(SCHEMA_INVALID, (f"unsupported intraday timeframe {reg.timeframe!r}",))
        if reg.declared_timezone not in SUPPORTED_TIMEZONES:
            return ConnectorReport(TIMEZONE_INVALID, (f"declared timezone {reg.declared_timezone!r} is not supported; "
                                                      f"expected one of {SUPPORTED_TIMEZONES}",))
        path = Path(reg.path)
        if not path.is_file():
            return ConnectorReport(SOURCE_UNAVAILABLE, (f"file not found: {path.name}",))
        problem = self._prescan(path, reg)
        if problem is not None:
            status, reason = problem
            return ConnectorReport(status, (reason,), file_opened=True)

        digest = file_sha256(path)
        existing = next((d for d in reversed(self.lab.store.datasets())
                         if d.source_id == reg.source_id and d.name == reg.name and d.file_sha256 == digest), None)
        if existing is not None:
            prior = None
            if self.evidence_store is not None:
                prior = next((m for m in reversed(self.evidence_store.manifests())
                              if m["dataset_id"] == existing.dataset_id), None)
            qa = self.lab.assess(existing.dataset_id)
            return ConnectorReport(
                ALREADY_REGISTERED, (f"identical file (sha256 {digest[:12]}...) already ingested as "
                                     f"{existing.dataset_id}; no duplicate version created",),
                existing, {"report_hash": qa.report.report_hash}, prior["manifest"] if prior else {},
                prior["manifest_hash"] if prior else None, True)

        result = self.lab.ingest_csv(path, name=reg.name, source_id=reg.source_id)
        if result.dataset is None:
            return ConnectorReport(INGESTION_FAILED, tuple(result.reasons) or (result.status,), file_opened=True)
        info = result.dataset
        qa = self.lab.assess(info.dataset_id)
        counts = dict(qa.report.finding_counts)
        quality = {group: sum(counts.get(code, 0) for code in codes) for group, codes in _QUALITY_GROUPS.items()}
        quality.update({"finding_counts": counts, "record_count": qa.report.record_count,
                        "valid_record_count": qa.report.valid_record_count,
                        "session_count": qa.report.session_count,
                        "clean_session_count": qa.report.clean_session_count,
                        "excluded_sessions": len(qa.report.excluded_sessions),
                        "purposes": dict(qa.report.purposes), "report_hash": qa.report.report_hash})
        manifest = {
            "manifest_version": MANIFEST_VERSION, "engine_version": ENGINE_VERSION,
            "dataset_id": info.dataset_id, "name": info.name, "version": info.version, "source_id": info.source_id,
            "partition": info.partition, "instrument": reg.instrument, "timeframe": reg.timeframe,
            "timezone": reg.declared_timezone, "file_name": info.file_name, "file_sha256": info.file_sha256,
            "file_size": info.file_size, "content_hash": info.content_hash, "row_count": info.row_count,
            "first_timestamp": info.first_timestamp, "last_timestamp": info.last_timestamp,
            "permission_snapshot": dict(info.permission_snapshot), "provenance_reference": reg.provenance_reference,
            "licence_reference": reg.licence_reference, "synthetic_provenance": reg.synthetic_provenance,
            "quality_report_hash": qa.report.report_hash, "quality_summary": {k: v for k, v in quality.items()
                                                                              if k != "report_hash"},
            "registered_at": self.lab.store.now_iso(),
        }
        digest = manifest_hash(manifest)
        if self.evidence_store is not None:
            self.evidence_store.save_manifest(info.dataset_id, digest, manifest)
        return ConnectorReport(REGISTERED, (), info, quality, manifest, digest, True)

    @staticmethod
    def _prescan(path: Path, reg: SourceRegistration) -> tuple[str, str] | None:
        step = TIMEFRAME_MINUTES[reg.timeframe] * 60
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header is None:
                return SCHEMA_INVALID, "CSV has no header"
            try:
                cols = _resolve_columns(header)
            except Exception as exc:  # noqa: BLE001
                return SCHEMA_INVALID, str(exc)
            norm = [h.strip().lower() for h in header]
            inst_col = next((norm.index(a) for a in ("symbol", "instrument", "tradingsymbol") if a in norm), None)
            spacing: Counter = Counter()
            prev = None
            for row in reader:
                raw = row[cols["timestamp"]] if cols["timestamp"] < len(row) else ""
                if raw and not _offset_ok(raw):
                    return TIMEZONE_INVALID, f"timestamp {raw!r} is not in Asia/Kolkata (+05:30)"
                if inst_col is not None and inst_col < len(row) and row[inst_col].strip() \
                        and row[inst_col].strip().upper() != reg.instrument.upper():
                    return INSTRUMENT_MISMATCH, (f"instrument column value {row[inst_col].strip()!r} does not match "
                                                 f"{reg.instrument!r}")
                ts = parse_ist(raw)
                if ts is not None and prev is not None and ts.date() == prev.date():
                    spacing[int((ts - prev).total_seconds())] += 1
                prev = ts if ts is not None else prev
        if spacing:
            modal = spacing.most_common(1)[0][0]
            if modal != step:
                return SCHEMA_INVALID, f"modal bar spacing {modal}s does not match declared timeframe {reg.timeframe}"
        return None


__all__ = ["ALREADY_REGISTERED", "ConnectorReport", "DatasetConnector", "RESTRICTED_FILE_NAMES", "SourceRegistration", "manifest_hash"]
