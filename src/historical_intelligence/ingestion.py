"""Controlled dataset ingestion for M3.

The permission gate runs before a genuine source file is opened. Source values
are preserved as received (strings); nothing is repaired, interpolated or filled.
Every dataset records source, provenance, permission snapshot, file hash,
content hash, ingestion timestamp and version.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .models import (
    IST,
    PARTITION_GENUINE,
    PARTITION_SYNTHETIC,
    PERM_SYNTHETIC,
    SYNTHETIC_LABEL,
    SYNTHETIC_SOURCE_ID,
    DatasetInfo,
    HistoricalLabError,
    PermissionDecision,
    RawRecord,
)
from .permissions import evaluate_permission
from .store import HistoricalLabStore
from .timeutil import parse_ist


_COLUMN_ALIASES = {
    "timestamp": ("date", "datetime", "timestamp", "time", "date_time"),
    "open": ("open", "o"),
    "high": ("high", "h"),
    "low": ("low", "l"),
    "close": ("close", "c"),
    "volume": ("volume", "vol", "v"),
}


@dataclass(frozen=True)
class IngestionResult:
    status: str
    decision: PermissionDecision | None
    dataset: DatasetInfo | None
    reasons: tuple[str, ...]


def content_hash(records: Sequence[RawRecord]) -> str:
    h = hashlib.sha256()
    for r in records:
        h.update(json.dumps(asdict(r), sort_keys=True, separators=(",", ":")).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_columns(header: Sequence[str]) -> dict[str, int]:
    norm = [h.strip().lower() for h in header]
    out: dict[str, int] = {}
    for key, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in norm:
                out[key] = norm.index(alias)
                break
    missing = [k for k in ("timestamp", "open", "high", "low", "close") if k not in out]
    if missing:
        raise HistoricalLabError(f"CSV header missing required columns: {missing}")
    return out


def _bounds(records: Sequence[RawRecord]) -> tuple[str | None, str | None]:
    stamps = sorted(ts for ts in (parse_ist(r.raw_timestamp) for r in records) if ts is not None)
    if not stamps:
        return None, None
    return stamps[0].isoformat(), stamps[-1].isoformat()


class DatasetIngestionService:
    def __init__(self, store: HistoricalLabStore) -> None:
        self._store = store

    def ingest_csv(self, path: Path | str, *, source_id: str, name: str, timeframe: str = "5m") -> IngestionResult:
        """Ingest a genuine CSV only if its source is authorised. The file is not opened otherwise."""
        decision = evaluate_permission(self._store.latest_permission(source_id), source_id)
        if not decision.allowed:
            return IngestionResult("PERMISSION_BLOCKED", decision, None, decision.reasons)
        target = Path(path)
        if not target.is_file():
            return IngestionResult("SOURCE_UNAVAILABLE", decision, None, (f"File not found: {target.name}",))
        digest = file_sha256(target)
        records: list[RawRecord] = []
        with target.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header is None:
                return IngestionResult("EMPTY_SOURCE", decision, None, ("CSV has no header",))
            cols = _resolve_columns(header)
            for row_no, row in enumerate(reader, start=1):
                def cell(key: str) -> str:
                    idx = cols.get(key)
                    return row[idx].strip() if idx is not None and idx < len(row) else ""
                records.append(RawRecord(row_no, cell("timestamp"), cell("open"), cell("high"), cell("low"),
                                         cell("close"), cell("volume") if "volume" in cols else None))
        record = self._store.latest_permission(source_id)
        return self._save(
            name=name, source_id=source_id, partition=PARTITION_GENUINE, permission_status=decision.status,
            permission_snapshot={"status": record.status, "granted_uses": list(record.granted_uses),
                                 "evidence": record.evidence, "recorded_at": record.recorded_at},
            records=records, timeframe=timeframe, file_name=target.name, file_hash=digest,
            file_size=target.stat().st_size, label=f"GENUINE: {source_id}", generator={}, decision=decision,
        )

    def ingest_synthetic(self, records: Sequence[RawRecord], *, name: str, generator: Mapping[str, Any],
                         timeframe: str = "5m") -> IngestionResult:
        """Store a SYNTHETIC_TEST_FIXTURE dataset (engineering verification only)."""
        if not name.startswith("SYN"):
            raise HistoricalLabError("synthetic dataset names must start with 'SYN' so they are never mistaken for market data")
        return self._save(
            name=name, source_id=SYNTHETIC_SOURCE_ID, partition=PARTITION_SYNTHETIC, permission_status=PERM_SYNTHETIC,
            permission_snapshot={"status": PERM_SYNTHETIC, "note": "Generated fixture; not market data"},
            records=records, timeframe=timeframe, file_name=None, file_hash=None, file_size=None,
            label=SYNTHETIC_LABEL, generator=dict(generator), decision=None,
        )

    def _save(self, *, name, source_id, partition, permission_status, permission_snapshot, records, timeframe,
              file_name, file_hash, file_size, label, generator, decision) -> IngestionResult:
        if not records:
            return IngestionResult("EMPTY_SOURCE", decision, None, ("No records",))
        version = self._store.next_version(name)
        first, last = _bounds(records)
        info = DatasetInfo(
            dataset_id=f"{name}:v{version:04d}", name=name, version=version, source_id=source_id, partition=partition,
            permission_status=permission_status, permission_snapshot=permission_snapshot, file_name=file_name,
            file_sha256=file_hash, file_size=file_size, content_hash=content_hash(records),
            ingested_at=self._store.now_iso(), timeframe=timeframe, timezone=str(IST), row_count=len(records),
            first_timestamp=first, last_timestamp=last, label=label, generator=generator,
        )
        self._store.save_dataset(info, records)
        return IngestionResult("INGESTED", decision, info, ())
