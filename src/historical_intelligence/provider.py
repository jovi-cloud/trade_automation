"""Historical evidence provider: precomputed, read-only evidence lookup for a live setup.

Contract:
* Default result is UNAVAILABLE. Only evidence whose CURRENT status is VALIDATED, whose pattern,
  regime and time-of-day definitions match the live definitions, whose dataset is GENUINE, and whose
  age is within its validation config's limit is returned as evidence (status VALIDATED).
* Exploratory evidence is never used. When only exploratory evidence exists, the status stays
  UNAVAILABLE and the display label is EXPLORATORY.
* No probability, forecast or score is produced. Payloads carry counts and distributions only.
* Lookups are served from an in-memory index loaded from the evidence database opened read-only
  (`mode=ro`); no research runs in the live path. Index refreshes are rate-limited and never block a
  lookup that already has an index.
* `lookup` never raises. Any failure is an explicit ERROR result.
* The provider returns context only. It makes no decision and cannot change the strategy engine's
  decision; the qualification layer decides how (and whether) evidence is used.
"""

from __future__ import annotations

import logging
import threading
import time as _time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .definitions import ALL, RegimeDefinition, RegimeSnapshot, TimeOfDayDefinition
from .evidence import STATUS_EXPLORATORY, STATUS_STALE, STATUS_VALIDATED, EvidenceRecord
from .evidence_store import load_evidence_rows
from .patterns import REGISTRY, PatternDefinition

LOG = logging.getLogger("qorvex.historical_evidence")

LOOKUP_VALIDATED = "VALIDATED"
LOOKUP_UNAVAILABLE = "UNAVAILABLE"
LOOKUP_STALE = "STALE"
LOOKUP_INCOMPATIBLE = "INCOMPATIBLE"
LOOKUP_ERROR = "ERROR"

LABEL_VALIDATED = "VALIDATED"
LABEL_EXPLORATORY = "EXPLORATORY"
LABEL_UNAVAILABLE = "UNAVAILABLE"

MATCH_ORDER = ("REGIME_AND_TIME", "REGIME", "TIME_OF_DAY", "UNCONDITIONAL")


@dataclass(frozen=True)
class SetupDescriptor:
    instrument: str
    timeframe: str
    pattern_id: str
    direction: str
    regime: RegimeSnapshot | None
    tod_segment: str
    as_of: datetime | None = None
    strategy_id: str | None = None
    characteristics: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class EvidenceView:
    """The parts of an evidence record shown alongside a live setup (no probabilities)."""

    evidence_id: str
    version: int
    pattern_id: str
    pattern_version: str
    direction: str
    regime_key: str
    tod_segment: str
    horizon_bars: int
    sample_count: int
    dataset_id: str
    dataset_partition: str
    provenance: Mapping[str, Any]
    occurrence_first: str | None
    occurrence_last: str | None
    mfe_pct: Mapping[str, Any]
    mae_pct: Mapping[str, Any]
    forward_return_pct: Mapping[str, Any]
    net_forward_return_pct: Any
    success_count: int
    failure_count: int
    neither_count: int
    failure_conditions: tuple[str, ...]
    validation_status: str
    confidence_classification: str
    cost_assumptions: Mapping[str, Any]
    created_at: str
    age_days: float
    limitations: tuple[str, ...]

    @classmethod
    def from_record(cls, rec: EvidenceRecord, status: str, age_days: float) -> "EvidenceView":
        s = rec.outcome_summary
        return cls(rec.evidence_id, rec.version, rec.pattern_id, rec.pattern_version, rec.direction, rec.regime_key,
                   rec.tod_segment, rec.horizon_bars, rec.sample_count, rec.dataset_id, rec.dataset_partition,
                   dict(rec.provenance), rec.occurrence_first, rec.occurrence_last, s.get("mfe_pct", {}),
                   s.get("mae_pct", {}), s.get("forward_return_pct", {}), s.get("net_forward_return_pct"),
                   int(s.get("success_count", 0)), int(s.get("failure_count", 0)), int(s.get("neither_count", 0)),
                   tuple(rec.failure_conditions), status, rec.confidence_classification, dict(rec.cost_assumptions),
                   rec.created_at, round(age_days, 2), tuple(rec.limitations))


@dataclass(frozen=True)
class EvidenceLookup:
    status: str
    label: str
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    match_level: str | None = None
    evidence: tuple[EvidenceView, ...] = ()
    pattern_id: str | None = None
    direction: str | None = None
    regime_key: str | None = None
    tod_segment: str | None = None
    index_loaded_at: str | None = None
    looked_up_at: str | None = None
    latency_ms: float | None = None
    source: str = "historical_evidence_store (read-only)"
    limitations: tuple[str, ...] = field(default=(
        "Historical evidence describes past outcomes of a fixed definition; it is not a forecast.",
        "Evidence never creates, upgrades or overrides a strategy decision.",
    ))

    @property
    def validated(self) -> bool:
        return self.status == LOOKUP_VALIDATED and bool(self.evidence)

    @property
    def primary(self) -> EvidenceView | None:
        return self.evidence[0] if self.evidence else None

    def summary(self) -> str:
        p = self.primary
        if p is None:
            return f"{self.label}: {self.reasons[0] if self.reasons else 'no evidence'}"
        mfe, mae = p.mfe_pct.get("median"), p.mae_pct.get("median")
        tag = " [SYNTHETIC]" if p.dataset_partition != "GENUINE" else ""
        return (f"{self.label}{tag}: {p.pattern_id} {p.direction} n={p.sample_count} h={p.horizon_bars} bars; "
                f"median MFE {mfe}% / MAE {mae}%; {p.evidence_id} v{p.version} ({self.match_level})")

    def to_payload(self) -> dict[str, Any]:
        return {
            "status": self.status, "label": self.label, "summary": self.summary(), "reasons": list(self.reasons),
            "warnings": list(self.warnings), "match_level": self.match_level, "pattern_id": self.pattern_id,
            "direction": self.direction, "regime_key": self.regime_key, "tod_segment": self.tod_segment,
            "index_loaded_at": self.index_loaded_at, "looked_up_at": self.looked_up_at,
            "latency_ms": self.latency_ms, "source": self.source, "limitations": list(self.limitations),
            "evidence": [{**asdict(e), "provenance": dict(e.provenance)} for e in self.evidence],
        }


def unavailable(reason: str, **kw: Any) -> EvidenceLookup:
    return EvidenceLookup(LOOKUP_UNAVAILABLE, LABEL_UNAVAILABLE, (reason,), **kw)


def _parse_ts(text: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class HistoricalEvidenceProvider:
    def __init__(self, db_path: Path | str, *, regime: RegimeDefinition = RegimeDefinition(),
                 tod: TimeOfDayDefinition = TimeOfDayDefinition(),
                 patterns: Mapping[str, PatternDefinition] | None = None, allow_synthetic: bool = False,
                 refresh_interval_s: float = 60.0, default_max_age_days: int = 90,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 loader: Callable[[Path], tuple[tuple[EvidenceRecord, str], ...]] | None = None) -> None:
        self.db_path = Path(db_path)
        self.regime = regime
        self.tod = tod
        self.patterns = dict(patterns) if patterns is not None else dict(REGISTRY)
        self.allow_synthetic = allow_synthetic
        self.refresh_interval_s = refresh_interval_s
        self.default_max_age_days = default_max_age_days
        self._clock = clock
        self._loader = loader or (lambda p: load_evidence_rows(p, read_only=True))
        self._index: dict[tuple[str, str, str, str], list[tuple[EvidenceRecord, str]]] | None = None
        self._index_loaded_at: datetime | None = None
        self._last_attempt = 0.0
        self._last_error: str | None = None
        self._lock = threading.Lock()
        self._last_logged: dict[tuple[str, str], str] = {}

    # ------------------------------------------------------------------ index

    def refresh(self, *, force: bool = False) -> None:
        now_mono = _time.monotonic()
        if not force and self._index is not None and now_mono - self._last_attempt < self.refresh_interval_s:
            return
        if not self._lock.acquire(blocking=self._index is None):
            return
        try:
            self._last_attempt = now_mono
            try:
                rows = self._loader(self.db_path)
            except FileNotFoundError:
                self._index, self._last_error = {}, "evidence store not present (no evidence published)"
                self._index_loaded_at = self._clock()
                return
            except Exception as exc:  # noqa: BLE001 - reported as an explicit ERROR lookup
                self._last_error = f"evidence index load failed ({type(exc).__name__}: {exc})"
                LOG.warning("historical evidence index load failed: %s", type(exc).__name__)
                return
            latest: dict[tuple, tuple[EvidenceRecord, str]] = {}
            for rec, status in rows:
                k = rec.key()
                if k not in latest or rec.version > latest[k][0].version:
                    latest[k] = (rec, status)
            index: dict[tuple[str, str, str, str], list[tuple[EvidenceRecord, str]]] = {}
            for rec, status in latest.values():
                index.setdefault((rec.instrument, rec.timeframe, rec.pattern_id, rec.direction), []).append(
                    (rec, status))
            self._index, self._index_loaded_at, self._last_error = index, self._clock(), None
        finally:
            self._lock.release()

    # ------------------------------------------------------------------ lookup

    def lookup(self, setup: SetupDescriptor | None) -> EvidenceLookup:
        started = _time.perf_counter()
        try:
            result = self._lookup(setup)
        except Exception as exc:  # noqa: BLE001 - never raises into the live path
            result = EvidenceLookup(LOOKUP_ERROR, LABEL_UNAVAILABLE, (f"provider failure ({type(exc).__name__})",))
        result = EvidenceLookup(**{**result.__dict__, "latency_ms": round((_time.perf_counter() - started) * 1000, 3),
                                   "looked_up_at": self._clock().isoformat(),
                                   "index_loaded_at": (self._index_loaded_at.isoformat()
                                                       if self._index_loaded_at else None)})
        self._log(setup, result)
        return result

    def _log(self, setup: SetupDescriptor | None, result: EvidenceLookup) -> None:
        key = (getattr(setup, "pattern_id", "-") or "-", getattr(setup, "direction", "-") or "-")
        ident = f"{result.status}:{result.primary.evidence_id if result.primary else '-'}"
        if self._last_logged.get(key) != ident:
            self._last_logged[key] = ident
            LOG.info("historical evidence %s pattern=%s direction=%s evidence=%s match=%s", result.status, key[0],
                     key[1], result.primary.evidence_id if result.primary else "NONE", result.match_level)

    def _lookup(self, setup: SetupDescriptor | None) -> EvidenceLookup:
        if setup is None:
            return unavailable("no directional setup to look up")
        base = {"pattern_id": setup.pattern_id, "direction": setup.direction,
                "regime_key": setup.regime.key if setup.regime else None, "tod_segment": setup.tod_segment}
        self.refresh()
        if self._index is None:
            return EvidenceLookup(LOOKUP_ERROR, LABEL_UNAVAILABLE, (self._last_error or "evidence index unavailable",),
                                  **base)
        warnings: list[str] = []
        if self._last_error and self._index:
            warnings.append(f"serving cached index: {self._last_error}")
        pattern = self.patterns.get(setup.pattern_id)
        if pattern is None:
            return unavailable(f"pattern {setup.pattern_id} is not registered", **base)
        candidates = self._index.get((setup.instrument, setup.timeframe, setup.pattern_id, setup.direction), [])
        if not candidates:
            reason = self._last_error if (self._last_error and not self._index) else (
                f"no evidence for {setup.instrument} {setup.timeframe} {setup.pattern_id} {setup.direction}")
            return unavailable(reason, warnings=tuple(warnings), **base)

        regime_usable = setup.regime is not None and setup.regime.usable
        if not regime_usable:
            warnings.append(f"live regime {setup.regime.status if setup.regime else 'MISSING'}: "
                            "only unconditional evidence considered")
        levels = []
        for level in MATCH_ORDER:
            if level in ("REGIME_AND_TIME", "REGIME") and not regime_usable:
                continue
            rk = setup.regime.key if level in ("REGIME_AND_TIME", "REGIME") else ALL
            seg = setup.tod_segment if level in ("REGIME_AND_TIME", "TIME_OF_DAY") else ALL
            levels.append((level, rk, seg))

        now = self._clock()
        stale_hits: list[str] = []
        incompatible: list[str] = []
        exploratory: list[str] = []
        for level, rk, seg in levels:
            validated: list[EvidenceView] = []
            for rec, status in candidates:
                if rec.regime_key != rk or rec.tod_segment != seg:
                    continue
                problem = self._incompatibility(rec, pattern)
                created = _parse_ts(rec.created_at)
                age = (now - created).total_seconds() / 86400 if created else float("inf")
                if status == STATUS_EXPLORATORY:
                    exploratory.append(rec.evidence_id)
                    continue
                if status not in (STATUS_VALIDATED, STATUS_STALE):
                    continue
                if problem:
                    incompatible.append(f"{rec.evidence_id}: {problem}")
                    continue
                max_age = int(rec.metadata.get("max_evidence_age_days") or self.default_max_age_days)
                if status == STATUS_STALE or age > max_age:
                    stale_hits.append(f"{rec.evidence_id}: " + ("marked STALE" if status == STATUS_STALE
                                                               else f"age {age:.1f}d > {max_age}d"))
                    continue
                validated.append(EvidenceView.from_record(rec, status, age))
            if validated:
                validated.sort(key=lambda v: v.horizon_bars)
                if level != MATCH_ORDER[0]:
                    warnings.append(f"evidence matched at {level} level, not the full live context")
                if any(v.dataset_partition != "GENUINE" for v in validated):
                    warnings.append("SYNTHETIC evidence (test mode only): not market evidence")
                return EvidenceLookup(LOOKUP_VALIDATED, LABEL_VALIDATED, ("validated evidence found",),
                                      tuple(warnings), level, tuple(validated), **base)
        if stale_hits:
            return EvidenceLookup(LOOKUP_STALE, LABEL_UNAVAILABLE, tuple(["validated evidence is stale"] + stale_hits),
                                  tuple(warnings), **base)
        if incompatible:
            return EvidenceLookup(LOOKUP_INCOMPATIBLE, LABEL_UNAVAILABLE,
                                  tuple(["evidence incompatible with the live definitions"] + incompatible),
                                  tuple(warnings), **base)
        if exploratory:
            return EvidenceLookup(LOOKUP_UNAVAILABLE, LABEL_EXPLORATORY,
                                  (f"only EXPLORATORY evidence ({len(exploratory)} record(s)); not used",),
                                  tuple(warnings), **base)
        return unavailable("no validated evidence for this setup and context", warnings=tuple(warnings), **base)

    def _incompatibility(self, rec: EvidenceRecord, pattern: PatternDefinition) -> str | None:
        if rec.pattern_version != pattern.version or rec.pattern_fingerprint != pattern.fingerprint():
            return "pattern definition changed since publication"
        if rec.regime_definition_fingerprint != self.regime.fingerprint():
            return "regime definition differs from the live definition"
        if rec.tod_definition_version != self.tod.version:
            return "time-of-day definition differs from the live definition"
        if rec.is_synthetic and not self.allow_synthetic:
            return "SYNTHETIC_TEST_FIXTURE evidence is never used as live evidence"
        if not rec.cost_assumptions.get("known"):
            return "no cost and slippage assumptions"
        return None


__all__ = ["EvidenceLookup", "EvidenceView", "HistoricalEvidenceProvider", "LABEL_EXPLORATORY", "LABEL_UNAVAILABLE",
           "LABEL_VALIDATED", "LOOKUP_ERROR", "LOOKUP_INCOMPATIBLE", "LOOKUP_STALE", "LOOKUP_UNAVAILABLE",
           "LOOKUP_VALIDATED", "MATCH_ORDER", "SetupDescriptor", "unavailable"]
