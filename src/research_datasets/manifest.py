"""Canonical serialization, SHA-256 hashing and dataset identity for QORVEX M2.5."""

from __future__ import annotations

from decimal import Decimal
import hashlib
import json
import re
from typing import Any, Iterable, Mapping

from src.research.manifest import canonical_decimal_str

from .models import (
    BUILDER_VERSION,
    HASH_SCHEMA_VERSION,
    PARTITION_SYNTHETIC,
    DatasetObservation,
    DatasetSpec,
    to_utc_iso,
)


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_hex(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def canonical_value(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal_str(value)


def canonical_row(obs: DatasetObservation) -> list[Any]:
    return [
        obs.series_id,
        obs.observation_timestamp,
        obs.available_at,
        obs.provenance,
        obs.source_id,
        obs.source_revision,
        obs.source_quality_flag,
        [[k, canonical_value(v)] for k, v in obs.values],
    ]


def sort_observations(observations: Iterable[DatasetObservation]) -> tuple[DatasetObservation, ...]:
    return tuple(sorted(observations, key=lambda o: o.key))


def content_hash(observations: Iterable[DatasetObservation]) -> str:
    """SHA-256 over the canonical, ordered dataset rows. Independent of build time."""
    rows = [canonical_row(o) for o in sort_observations(observations)]
    return sha256_hex({"schema": HASH_SCHEMA_VERSION, "rows": rows})


def source_revision_fingerprint(observations: Iterable[DatasetObservation]) -> str:
    """SHA-256 over (series, timestamp, source revision) — changes whenever an upstream revision changes."""
    rows = [[o.series_id, o.observation_timestamp, o.source_revision] for o in sort_observations(observations)]
    return sha256_hex({"schema": HASH_SCHEMA_VERSION, "revisions": rows})


def source_revision_ids(observations: Iterable[DatasetObservation]) -> dict[str, tuple[str, ...]]:
    out: dict[str, set[str]] = {}
    for o in observations:
        out.setdefault(o.series_id, set()).add(o.source_revision)
    return {k: tuple(sorted(v)) for k, v in sorted(out.items())}


def build_config(spec: DatasetSpec, *, family: str, adapter_descriptor: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "builder_version": BUILDER_VERSION,
        "dataset_name": spec.dataset_name,
        "source_id": spec.source_id,
        "family": family,
        "adapter": dict(adapter_descriptor),
        "series_ids": sorted(spec.series_ids),
        "timeframe": spec.timeframe,
        "start": to_utc_iso(spec.start),
        "end": to_utc_iso(spec.end),
        "as_of": to_utc_iso(spec.as_of),
        "timezone": spec.timezone,
        "calendar_policy": spec.calendar_policy,
        "stale_after_seconds": spec.stale_after_seconds,
    }


def config_hash(config: Mapping[str, Any]) -> str:
    return sha256_hex(dict(config))


def dataset_id_for(dataset_name: str, cfg_hash: str, partition: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", dataset_name.strip().lower()).strip("-") or "dataset"
    prefix = "synthetic-" if partition == PARTITION_SYNTHETIC else ""
    return f"{prefix}{slug}-{cfg_hash[:12]}"


def observation_to_json(obs: DatasetObservation) -> str:
    return canonical_json(canonical_row(obs))


def observation_from_json(raw: str) -> DatasetObservation:
    series_id, ts, available_at, provenance, source_id, revision, flag, values = json.loads(raw)
    return DatasetObservation(
        series_id=series_id,
        observation_timestamp=ts,
        available_at=available_at,
        values=tuple((k, None if v is None else Decimal(v)) for k, v in values),
        provenance=provenance,
        source_id=source_id,
        source_revision=revision,
        source_quality_flag=flag,
    )
