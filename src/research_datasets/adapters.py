"""Read-only source adapters for QORVEX M2.5.

Each adapter reads one source family through that foundation's existing public read
API and converts rows into canonical `DatasetObservation`s. Adapters never write to
the upstream store, never call the network and never fabricate missing values.
The builder checks M2.5 permissions *before* calling `extract`.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol, Sequence
from zoneinfo import ZoneInfo

from .models import (
    FAMILY_BREADTH_PRICES,
    FAMILY_MACRO_VALUE,
    FAMILY_OHLC,
    FAMILY_SECTOR_OHLC,
    FAMILY_VOLATILITY_VALUE,
    PERM_AVAILABLE_AND_AUTHORISED,
    PROV_DERIVED,
    PROV_GENUINE_HISTORICAL,
    PROV_GENUINE_LIVE,
    PROV_SYNTHETIC_TEST_FIXTURE,
    DatasetObservation,
    RejectedRecord,
    SourceExtract,
    to_utc_iso,
)


TIMEFRAME_DELTAS: Mapping[str, timedelta] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
}

OHLCV_FIELDS = ("open", "high", "low", "close", "volume")


class SourceAdapter(Protocol):
    source_id: str
    family: str

    def descriptor(self) -> dict[str, Any]: ...

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract: ...


def _to_decimal(raw: Any) -> Decimal | None:
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return None
    d = Decimal(str(raw).strip())
    if not d.is_finite():
        raise InvalidOperation(f"non-finite value {raw!r}")
    return d


def _localise(raw: Any, tz: ZoneInfo) -> datetime:
    dt = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
    return dt.replace(tzinfo=tz) if dt.tzinfo is None else dt


def _bar_available_at(ts: datetime, timeframe: str) -> datetime:
    """A bar stamped at its open is only knowable once it closes."""
    return ts + TIMEFRAME_DELTAS.get(timeframe, timedelta(0))


def _offset_label(dt: datetime) -> str:
    off = dt.utcoffset() or timedelta(0)
    sign = "+" if off >= timedelta(0) else "-"
    minutes = abs(int(off.total_seconds())) // 60
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def _sorted_values(values: Mapping[str, Decimal | None]) -> tuple[tuple[str, Decimal | None], ...]:
    return tuple(sorted(values.items()))


class _ExtractCollector:
    def __init__(self, source_id: str, family: str) -> None:
        self.source_id = source_id
        self.family = family
        self.observations: list[DatasetObservation] = []
        self.rejected: list[RejectedRecord] = []
        self.offsets: set[str] = set()
        self.out_of_order = 0
        self._last_ts: dict[str, datetime] = {}

    def add(
        self,
        *,
        series_id: str,
        ts: datetime,
        available_at: datetime | None,
        values: Mapping[str, Decimal | None],
        provenance: str,
        revision: str,
        flag: str,
    ) -> None:
        self.offsets.add(_offset_label(ts))
        prev = self._last_ts.get(series_id)
        if prev is not None and ts < prev:
            self.out_of_order += 1
        self._last_ts[series_id] = ts
        self.observations.append(
            DatasetObservation(
                series_id=series_id,
                observation_timestamp=to_utc_iso(ts),
                available_at=None if available_at is None else to_utc_iso(available_at),
                values=_sorted_values(values),
                provenance=provenance,
                source_id=self.source_id,
                source_revision=revision,
                source_quality_flag=flag,
            )
        )

    def reject(self, reference: str, reason: str) -> None:
        self.rejected.append(RejectedRecord(reference, reason))

    def result(self, *transformations: str) -> SourceExtract:
        return SourceExtract(
            source_id=self.source_id,
            family=self.family,
            available=True,
            observations=tuple(self.observations),
            rejected=tuple(self.rejected),
            utc_offsets_seen=tuple(sorted(self.offsets)),
            out_of_order_count=self.out_of_order,
            transformations=transformations,
        )


def _unavailable(source_id: str, family: str, reason: str) -> SourceExtract:
    return SourceExtract(source_id=source_id, family=family, available=False, unavailable_reason=reason)


class InMemoryRecordsAdapter:
    """Records supplied by the caller (fixtures or pre-loaded rows).

    Each record: `series_id`, `timestamp` (naive values are interpreted in `timezone`),
    the family's fields, optional `available_at`, `revision`, `quality`.
    Missing fields stay None; nothing is filled.
    """

    def __init__(
        self,
        source_id: str,
        records: Iterable[Mapping[str, Any]],
        *,
        family: str = FAMILY_OHLC,
        provenance: str,
        timezone: str = "Asia/Kolkata",
        fields: Sequence[str] = OHLCV_FIELDS,
        default_revision: str = "1",
        label: str = "in_memory_records",
    ) -> None:
        self.source_id = source_id
        self.family = family
        self._records = tuple(dict(r) for r in records)
        self._provenance = provenance
        self._tz_name = timezone
        self._tz = ZoneInfo(timezone)
        self._fields = tuple(fields)
        self._default_revision = default_revision
        self._label = label

    def descriptor(self) -> dict[str, Any]:
        return {
            "adapter": type(self).__name__,
            "label": self._label,
            "family": self.family,
            "provenance": self._provenance,
            "timezone": self._tz_name,
            "fields": list(self._fields),
        }

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract:
        out = _ExtractCollector(self.source_id, self.family)
        wanted = set(series_ids)
        for i, rec in enumerate(self._records):
            series_id = str(rec.get("series_id", ""))
            if series_id not in wanted:
                continue
            try:
                ts = _localise(rec["timestamp"], self._tz)
            except (KeyError, ValueError, TypeError):
                out.reject(f"record:{i}", "INVALID_TIMESTAMP")
                continue
            try:
                values = {f: _to_decimal(rec.get(f)) for f in self._fields if f in rec}
                avail_raw = rec.get("available_at")
                available_at = _localise(avail_raw, self._tz) if avail_raw is not None else _bar_available_at(ts, timeframe)
            except (InvalidOperation, ValueError, TypeError):
                out.reject(f"record:{i}", "INVALID_VALUE")
                continue
            out.add(
                series_id=series_id,
                ts=ts,
                available_at=available_at,
                values=values,
                provenance=str(rec.get("provenance", self._provenance)),
                revision=str(rec.get("revision", self._default_revision)),
                flag=str(rec.get("quality", "VALID")),
            )
        return out.result(f"EXTRACT:{self._label}")


class CsvOhlcAdapter:
    """Local OHLCV CSV with columns date,open,high,low,close,volume (naive timestamps in `timezone`).

    The file is only opened inside `extract`, which the builder calls after the permission gate.
    The source revision is the SHA-256 of the file bytes, so any edit produces a new revision.
    """

    def __init__(
        self,
        path: Path | str,
        *,
        source_id: str,
        series_id: str,
        provenance: str,
        timezone: str = "Asia/Kolkata",
    ) -> None:
        self.source_id = source_id
        self.family = FAMILY_OHLC
        self._path = Path(path)
        self._series_id = series_id
        self._provenance = provenance
        self._tz_name = timezone

    def descriptor(self) -> dict[str, Any]:
        return {
            "adapter": type(self).__name__,
            "path": self._path.as_posix(),
            "series_id": self._series_id,
            "provenance": self._provenance,
            "timezone": self._tz_name,
        }

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract:
        if self._series_id not in series_ids:
            return _unavailable(self.source_id, self.family, f"series {self._series_id!r} not requested")
        if not self._path.is_file():
            return _unavailable(self.source_id, self.family, "FILE_NOT_FOUND")
        raw = self._path.read_bytes()
        revision = "file-sha256:" + hashlib.sha256(raw).hexdigest()
        rows = csv.DictReader(raw.decode("utf-8-sig").splitlines())
        records = []
        for row in rows:
            rec: dict[str, Any] = {"series_id": self._series_id, "timestamp": row.get("date", "")}
            for f in OHLCV_FIELDS:
                if f in row:
                    rec[f] = row[f]
            records.append(rec)
        inner = InMemoryRecordsAdapter(
            self.source_id,
            records,
            family=FAMILY_OHLC,
            provenance=self._provenance,
            timezone=self._tz_name,
            default_revision=revision,
            label=f"csv:{self._path.name}",
        )
        return inner.extract(series_ids=series_ids, timeframe=timeframe, start=start, end=end, as_of=as_of)


def _period_to_datetime(period: str) -> datetime:
    p = period.strip()
    if len(p) == 10:
        d = date.fromisoformat(p)
    elif len(p) == 7:
        d = date.fromisoformat(p + "-01")
    else:
        raise ValueError(f"unsupported observation_period {period!r}")
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


class MacroStoreAdapter:
    """M2.1 macro observations via `MacroIngestionService.query_as_of` (point-in-time revisions).

    Releases with unknown publication timestamps are excluded by that query, so they can
    never enter an as-of dataset. `available_at` is the effective revision/publication time.
    """

    def __init__(self, macro_store: Any, *, source_id: str, provenance: str = PROV_GENUINE_HISTORICAL) -> None:
        self.source_id = source_id
        self.family = FAMILY_MACRO_VALUE
        self._store = macro_store
        self._provenance = provenance

    def descriptor(self) -> dict[str, Any]:
        return {"adapter": type(self).__name__, "upstream": "MacroDataStore.query_as_of", "provenance": self._provenance}

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract:
        from src.macro_data.ingestion import MacroIngestionService

        query = MacroIngestionService(self._store)
        out = _ExtractCollector(self.source_id, self.family)
        for indicator_id in sorted(series_ids):
            if self._store.get_indicator(indicator_id) is None:
                return _unavailable(self.source_id, self.family, f"UNKNOWN_INDICATOR:{indicator_id}")
            for obs in query.query_as_of(indicator_id, as_of):
                try:
                    ts = _period_to_datetime(obs.observation_period)
                except ValueError:
                    out.reject(f"{indicator_id}:{obs.observation_period}", "INVALID_TIMESTAMP")
                    continue
                effective = obs.revision_timestamp or obs.publication_timestamp
                out.add(
                    series_id=indicator_id,
                    ts=ts,
                    available_at=datetime.fromisoformat(effective.replace("Z", "+00:00")),
                    values={"value": obs.value},
                    provenance=self._provenance,
                    revision=str(obs.revision_id),
                    flag=obs.quality_status,
                )
        if not out.observations and not out.rejected:
            return _unavailable(self.source_id, self.family, "NO_OBSERVATIONS_IN_SOURCE")
        return out.result("EXTRACT:macro_query_as_of")


_SECTOR_MODE_PROVENANCE = {
    "HISTORICAL_RESEARCH": PROV_GENUINE_HISTORICAL,
    "GENUINE_LIVE": PROV_GENUINE_LIVE,
    "DERIVED_ANALYTICS": PROV_DERIVED,
}


class SectorStoreAdapter:
    """M2.2 sector candles via `SectorIntelligenceStore.list_candles(as_of=...)`.

    Genuine candles are refused unless their upstream source permission is AVAILABLE_AND_AUTHORISED.
    The sector store has no revision tracking, so every row is marked `UNREVISIONED`.
    """

    def __init__(self, sector_store: Any, *, source_id: str, synthetic_fixture: bool = False) -> None:
        self.source_id = source_id
        self.family = FAMILY_SECTOR_OHLC
        self._store = sector_store
        self._synthetic = synthetic_fixture

    def descriptor(self) -> dict[str, Any]:
        return {"adapter": type(self).__name__, "upstream": "SectorIntelligenceStore.list_candles",
                "synthetic_fixture": self._synthetic}

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract:
        upstream = {p.source_id: p.permission_status for p in self._store.list_source_permissions()}
        out = _ExtractCollector(self.source_id, self.family)
        for sector_id in sorted(series_ids):
            for c in self._store.list_candles(sector_id, timeframe=timeframe, as_of=as_of):
                ref = f"{sector_id}:{c.timestamp}"
                if self._synthetic:
                    provenance = PROV_SYNTHETIC_TEST_FIXTURE
                else:
                    provenance = _SECTOR_MODE_PROVENANCE.get(c.observation_mode, "")
                    if not provenance:
                        out.reject(ref, f"UNKNOWN_OBSERVATION_MODE:{c.observation_mode}")
                        continue
                    if upstream.get(c.source_id) != PERM_AVAILABLE_AND_AUTHORISED:
                        out.reject(ref, f"UPSTREAM_PERMISSION:{upstream.get(c.source_id, 'UNREGISTERED')}")
                        continue
                ts = datetime.fromisoformat(c.timestamp.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    out.reject(ref, "INVALID_TIMESTAMP")
                    continue
                out.add(
                    series_id=sector_id,
                    ts=ts,
                    available_at=_bar_available_at(ts, timeframe),
                    values={"open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume},
                    provenance=provenance,
                    revision="UNREVISIONED",
                    flag=c.quality_status,
                )
        if not out.observations and not out.rejected:
            return _unavailable(self.source_id, self.family, "NO_OBSERVATIONS_IN_SOURCE")
        return out.result("EXTRACT:sector_list_candles")


_VOL_CLASS_PROVENANCE = {
    "GENUINE_HISTORICAL": PROV_GENUINE_HISTORICAL,
    "GENUINE_LIVE": PROV_GENUINE_LIVE,
    "DERIVED_REALISED_VOLATILITY": PROV_DERIVED,
    "SYNTHETIC_TEST_FIXTURE": PROV_SYNTHETIC_TEST_FIXTURE,
}


class VolatilityStoreAdapter:
    """M2.3 India VIX via `VolatilityResearchStore.list_vix_observations(as_of=...)`.

    In genuine mode synthetic rows are excluded upstream and genuine rows require an
    AVAILABLE_AND_AUTHORISED upstream source; synthetic mode reads only synthetic rows.
    """

    def __init__(self, vol_store: Any, *, source_id: str, synthetic_fixture: bool = False) -> None:
        self.source_id = source_id
        self.family = FAMILY_VOLATILITY_VALUE
        self._store = vol_store
        self._synthetic = synthetic_fixture

    def descriptor(self) -> dict[str, Any]:
        return {"adapter": type(self).__name__, "upstream": "VolatilityResearchStore.list_vix_observations",
                "synthetic_fixture": self._synthetic}

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract:
        upstream = {p.source_id: p.permission_status for p in self._store.list_source_permissions()}
        out = _ExtractCollector(self.source_id, self.family)
        for instrument in sorted(series_ids):
            rows = self._store.list_vix_observations(
                instrument=instrument,
                timeframe=timeframe,
                as_of=as_of,
                allow_synthetic=self._synthetic,
                data_classification="SYNTHETIC_TEST_FIXTURE" if self._synthetic else None,
            )
            for o in rows:
                ref = f"{instrument}:{o.observation_timestamp}"
                provenance = _VOL_CLASS_PROVENANCE.get(o.data_classification)
                if provenance is None:
                    out.reject(ref, f"UNKNOWN_CLASSIFICATION:{o.data_classification}")
                    continue
                if not self._synthetic and upstream.get(o.source_id) != PERM_AVAILABLE_AND_AUTHORISED:
                    out.reject(ref, f"UPSTREAM_PERMISSION:{upstream.get(o.source_id, 'UNREGISTERED')}")
                    continue
                ts = datetime.fromisoformat(o.observation_timestamp.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    out.reject(ref, "INVALID_TIMESTAMP")
                    continue
                out.add(
                    series_id=instrument,
                    ts=ts,
                    available_at=_bar_available_at(ts, timeframe),
                    values={"value": o.vix_value},
                    provenance=provenance,
                    revision=str(o.revision_id),
                    flag=o.quality_status,
                )
        if not out.observations and not out.rejected:
            return _unavailable(self.source_id, self.family, "NO_OBSERVATIONS_IN_SOURCE")
        return out.result("EXTRACT:volatility_list_vix_observations")


class BreadthStoreAdapter:
    """M2.4 constituent prices via `BreadthResearchStore.price_history` (already permission-filtered)."""

    def __init__(self, breadth_store: Any, *, source_id: str, data_mode: str) -> None:
        self.source_id = source_id
        self.family = FAMILY_BREADTH_PRICES
        self._store = breadth_store
        self._mode = data_mode

    def descriptor(self) -> dict[str, Any]:
        return {"adapter": type(self).__name__, "upstream": "BreadthResearchStore.price_history",
                "data_mode": self._mode}

    def extract(
        self, *, series_ids: Sequence[str], timeframe: str, start: datetime, end: datetime, as_of: datetime
    ) -> SourceExtract:
        result = self._store.price_history(series_ids, timeframe=timeframe, as_of=as_of, data_mode=self._mode)
        out = _ExtractCollector(self.source_id, self.family)
        for instrument_id in sorted(result.series):
            for p in result.series[instrument_id]:
                ts = datetime.fromisoformat(p.observation_timestamp)
                out.add(
                    series_id=instrument_id,
                    ts=ts,
                    available_at=_bar_available_at(ts, timeframe),
                    values={"open": p.open, "high": p.high, "low": p.low, "close": p.close,
                            "volume": None if p.volume is None else Decimal(p.volume)},
                    provenance=p.provenance,
                    revision=str(p.revision_id),
                    flag=p.quality_status,
                )
        if not out.observations:
            return _unavailable(self.source_id, self.family, "NO_AUTHORISED_OBSERVATIONS_IN_SOURCE")
        return out.result("EXTRACT:breadth_price_history")
