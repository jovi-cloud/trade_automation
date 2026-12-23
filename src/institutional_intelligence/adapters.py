"""Read-only department adapters for QORVEX M2.6.

Each adapter consumes an existing research service through its public read API and
returns a `DepartmentResult` for one explicit as-of instant. Adapters never write,
never fetch external data, and never fill missing evidence. Genuine and synthetic
evidence are never combined: an adapter runs in exactly one mode.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Mapping, Protocol, Sequence
from zoneinfo import ZoneInfo

from src.market_data.models import VOLUME_AVAILABLE, VOLUME_UNAVAILABLE, MarketBar
from src.market_regime.classifier import classify_market_regime
from src.market_regime.models import (
    REGIME_SIDEWAYS_RANGE,
    REGIME_TRANSITIONAL_UNCERTAIN,
    REGIME_TRENDING_BEARISH,
    REGIME_TRENDING_BULLISH,
    REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
    REGIME_VOLATILITY_CONTRACTION,
    REGIME_VOLATILITY_EXPANSION,
)
from src.volatility_research.models import OhlcBar

from .evidence import UPSTREAM_METHOD_PREFIX, EvidenceBuilder
from .models import (
    DEPT_BREADTH,
    DEPT_DATASET,
    DEPT_MACRO,
    DEPT_PRICE,
    DEPT_SECTOR,
    DEPT_VOLATILITY,
    FRESH,
    FRESHNESS_UNKNOWN,
    LAYER_DERIVED,
    LAYER_INTERPRETATION,
    LAYER_OBSERVATION,
    MODE_GENUINE,
    MODE_SYNTHETIC,
    PROV_DERIVED,
    PROV_GENUINE_HISTORICAL,
    PROV_GENUINE_LIVE,
    PROV_SYNTHETIC,
    STALE,
    STANCE_MIXED,
    STANCE_NEGATIVE,
    STANCE_NEUTRAL,
    STANCE_NOT_DIRECTIONAL,
    STANCE_POSITIVE,
    STANCE_UNINTERPRETED,
    STANCE_UNKNOWN,
    STATUS_AVAILABLE,
    STATUS_PARTIAL,
    STATUS_PERMISSION_BLOCKED,
    STATUS_STALE,
    STATUS_SYNTHETIC_EXCLUDED,
    STATUS_UNAVAILABLE,
    DepartmentAssessment,
    DepartmentResult,
    InstitutionalIntelligenceError,
    parse_utc,
    to_utc_iso,
)


IST = ZoneInfo("Asia/Kolkata")
PERM_AUTHORISED = "AVAILABLE_AND_AUTHORISED"
TIMEFRAME_DELTAS = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
}
BARS_PER_DAY = {"1m": 375, "5m": 75, "15m": 25, "1h": 7, "1d": 1}

# M2.1 licensing labels treated as authorised official public data (M2.5 register: M2_1_OFFICIAL_MACRO).
MACRO_AUTHORISED_LICENSING = frozenset(
    {"OFFICIAL_PUBLIC_ATTRIBUTED", "OFFICIAL_PUBLIC_NO_KEY", "OFFICIAL_PUBLIC_API_KEY_REQUIRED"}
)
MACRO_SYNTHETIC_LICENSING = "SYNTHETIC_TEST_FIXTURE"
MACRO_STALE_AFTER_DAYS = {"DAILY": 5, "WEEKLY": 14, "MONTHLY": 70, "QUARTERLY": 200}

CERT_USABLE = frozenset({"CERTIFIED", "CERTIFIED_WITH_LIMITATIONS"})
CERT_SPANS_AFTER_AS_OF = ("CERTIFICATION_COMPUTED_OVER_FULL_BUILD_RANGE_INCLUDING_DATA_AFTER_AS_OF: "
                          "only observations available by as_of are used as evidence")


class DepartmentAdapter(Protocol):
    department: str
    mode: str

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult: ...


def _check_mode(mode: str) -> str:
    if mode not in (MODE_GENUINE, MODE_SYNTHETIC):
        raise InstitutionalIntelligenceError(f"Unknown mode: {mode!r}")
    return mode


def _decimal_str(value: Any, places: str = "0.0001") -> str | None:
    if value is None:
        return None
    return str(Decimal(str(value)).quantize(Decimal(places)))


def _unavailable(
    department: str, status: str, reason: str, mode: str, permission: str, limitations: Sequence[str] = (),
    evidence: Sequence[Any] = (),
) -> DepartmentResult:
    return DepartmentResult(
        DepartmentAssessment(
            department=department,
            status=status,
            stance=STANCE_UNKNOWN,
            condition="UNAVAILABLE",
            summary=f"{department} evidence unavailable: {reason}",
            freshness=FRESHNESS_UNKNOWN,
            permission_status=permission,
            data_mode=mode,
            evidence_ids=tuple(e.evidence_id for e in evidence),
            key_metrics={},
            limitations=tuple(limitations),
            unavailable_reason=reason,
        ),
        tuple(evidence),
    )


# ---------------------------------------------------------------------- price datasets (M2.5)


class _PriceLoad:
    def __init__(self, status: str, reason: str | None, permission: str, manifest: Any = None,
                 observations: tuple = (), limitations: tuple[str, ...] = ()) -> None:
        self.status = status
        self.reason = reason
        self.permission = permission
        self.manifest = manifest
        self.observations = observations
        self.limitations = limitations


def load_price_dataset(dataset_service: Any, build_id: str | None, as_of_iso: str, mode: str,
                       *, timeframes: Sequence[str]) -> _PriceLoad:
    """Load a certified M2.5 OHLC build as of `as_of` (observed and available by then)."""
    if dataset_service is None or build_id is None:
        return _PriceLoad(STATUS_UNAVAILABLE, "NO_NIFTY_PRICE_DATASET_CONFIGURED", "UNKNOWN")
    manifest = dataset_service.manifest(build_id)
    if manifest is None:
        return _PriceLoad(STATUS_UNAVAILABLE, "DATASET_BUILD_NOT_FOUND", "UNKNOWN")
    permission = str(manifest.permission_evidence.get("permission_status", "UNKNOWN"))
    if mode == MODE_GENUINE and manifest.data_partition != "GENUINE":
        return _PriceLoad(STATUS_SYNTHETIC_EXCLUDED, "SYNTHETIC_DATASET_EXCLUDED_FROM_GENUINE_ASSESSMENT", permission)
    if mode == MODE_SYNTHETIC and manifest.data_partition != "SYNTHETIC":
        return _PriceLoad(STATUS_UNAVAILABLE, "GENUINE_DATASET_NOT_USED_IN_SYNTHETIC_MODE", permission)
    if manifest.family != "OHLC" or manifest.timeframe not in timeframes:
        return _PriceLoad(STATUS_UNAVAILABLE, f"UNSUPPORTED_DATASET:{manifest.family}/{manifest.timeframe}", permission)
    suit = dataset_service.suitability(build_id, ("PRICE_STRUCTURE",))[0]
    if mode == MODE_GENUINE and suit.status == "PERMISSION_BLOCKED":
        return _PriceLoad(STATUS_PERMISSION_BLOCKED, f"DATASET_RESEARCH_USE_NOT_AUTHORISED:{suit.permission_status}",
                          suit.permission_status)
    effective = suit.status if mode == MODE_GENUINE else suit.technical_status
    if effective not in CERT_USABLE:
        return _PriceLoad(STATUS_UNAVAILABLE, f"DATASET_NOT_CERTIFIED_FOR_PRICE_STRUCTURE:{effective}", permission)
    limitations = tuple(suit.limitations) + tuple(f"RECOMMENDED_EXCLUSION:{x}" for x in suit.recommended_exclusions)
    if parse_utc(manifest.build_timestamp) > parse_utc(as_of_iso) or (
            manifest.last_observation and parse_utc(manifest.last_observation) > parse_utc(as_of_iso)):
        limitations += (CERT_SPANS_AFTER_AS_OF,)
    observations = tuple(
        o for o in dataset_service.observations(build_id, as_of=as_of_iso)
        if o.get("open") is not None and o.get("close") is not None
    )
    if not observations:
        return _PriceLoad(STATUS_UNAVAILABLE, "NO_PRICE_OBSERVATIONS_AVAILABLE_AT_AS_OF", permission, manifest)
    status = STATUS_PARTIAL if effective == "CERTIFIED_WITH_LIMITATIONS" else STATUS_AVAILABLE
    return _PriceLoad(status, None, permission, manifest, observations, limitations)


def _obs_provenance(obs: Any) -> str:
    return PROV_SYNTHETIC if obs.provenance == "SYNTHETIC_TEST_FIXTURE" else obs.provenance


class PriceRegimeAdapter:
    """NIFTY price structure and regime from a certified M2.5 5m dataset plus the A2.1 classifier."""

    department = DEPT_PRICE

    def __init__(self, dataset_service: Any, build_id: str | None, *, mode: str = MODE_GENUINE,
                 series_id: str | None = None, max_age_seconds: float = 420.0, lookback_bars: int = 12) -> None:
        self.mode = _check_mode(mode)
        self._datasets = dataset_service
        self._build_id = build_id
        self._series_id = series_id
        self._max_age = max_age_seconds
        self._lookback = lookback_bars

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult:
        as_of_iso = to_utc_iso(as_of)
        load = load_price_dataset(self._datasets, self._build_id, as_of_iso, self.mode, timeframes=("5m",))
        if load.status not in (STATUS_AVAILABLE, STATUS_PARTIAL):
            return _unavailable(self.department, load.status, load.reason or "", self.mode, load.permission)
        series_id = self._series_id or load.manifest.series_ids[0]
        rows = [o for o in load.observations if o.series_id == series_id]
        if not rows:
            return _unavailable(self.department, STATUS_UNAVAILABLE, f"NO_OBSERVATIONS_FOR_{series_id}", self.mode,
                                load.permission)
        bars = [
            MarketBar(
                symbol="NIFTY", exchange="NSE", timeframe="5m",
                timestamp=parse_utc(o.observation_timestamp).astimezone(IST),
                open=o.get("open"), high=o.get("high"), low=o.get("low"), close=o.get("close"),
                volume=int(o.get("volume") or 0),
                source="synthetic" if self.mode == MODE_SYNTHETIC else "research_dataset",
                is_complete=True,
                volume_status=VOLUME_AVAILABLE if o.get("volume") else VOLUME_UNAVAILABLE,
            )
            for o in rows
        ]
        ctx = classify_market_regime(bars, now=parse_utc(as_of).astimezone(IST))
        latest = rows[-1]
        completed_at = latest.available_at or to_utc_iso(parse_utc(latest.observation_timestamp) + TIMEFRAME_DELTAS["5m"])
        age = (parse_utc(as_of) - parse_utc(completed_at)).total_seconds()
        freshness = FRESH if age <= self._max_age else STALE
        prov = _obs_provenance(latest)
        derived_prov = PROV_SYNTHETIC if prov == PROV_SYNTHETIC else PROV_DERIVED
        source = latest.source_id
        eb = EvidenceBuilder(self.department, as_of=as_of_iso, retrieved_at=to_utc_iso(retrieved_at),
                             permission_status=load.permission)

        def observe(o: Any, metric: str) -> str:
            return eb.add(
                layer=LAYER_OBSERVATION, metric=metric, value=o.get("close"),
                observation=f"{series_id} 5m close {o.get('close')} at {o.observation_timestamp}",
                source_id=o.source_id, provenance=_obs_provenance(o), observation_timestamp=o.observation_timestamp,
                available_at=o.available_at, quality_status=o.source_quality_flag, freshness=freshness,
                methodology=f"M2.5 dataset build {self._build_id}", source_revision=o.source_revision,
            )

        e_latest = observe(latest, "nifty_latest_close")
        metrics: dict[str, Any] = {"latest_close": str(latest.get("close")), "bars_used": len(rows),
                                   "data_as_of": completed_at, "dataset_build_id": self._build_id}
        derived_ids = []
        if len(rows) > self._lookback:
            start = rows[-(self._lookback + 1)]
            e_start = observe(start, "nifty_lookback_start_close")
            ret = (latest.get("close") - start.get("close")) / start.get("close") * 100
            metrics["lookback_return_pct"] = _decimal_str(ret)
            derived_ids.append(eb.add(
                layer=LAYER_DERIVED, metric="nifty_lookback_return_pct", value=metrics["lookback_return_pct"],
                observation=f"Return over the last {self._lookback} completed 5m bars: {metrics['lookback_return_pct']}%",
                source_id=source, provenance=derived_prov, observation_timestamp=latest.observation_timestamp,
                available_at=completed_at, freshness=freshness, supports=(e_start, e_latest),
                methodology="(close_t / close_t-n - 1) * 100 on completed bars",
            ))
        session_day = parse_utc(latest.observation_timestamp).astimezone(IST).date()
        session_rows = [o for o in rows if parse_utc(o.observation_timestamp).astimezone(IST).date() == session_day]
        if len(session_rows) > 1:
            first = session_rows[0]
            e_open = eb.add(
                layer=LAYER_OBSERVATION, metric="nifty_session_first_open", value=first.get("open"),
                observation=f"{series_id} first 5m open {first.get('open')} on {session_day}",
                source_id=first.source_id, provenance=_obs_provenance(first),
                observation_timestamp=first.observation_timestamp, available_at=first.available_at,
                quality_status=first.source_quality_flag, freshness=freshness,
                methodology=f"M2.5 dataset build {self._build_id}", source_revision=first.source_revision,
            )
            sret = (latest.get("close") - first.get("open")) / first.get("open") * 100
            metrics["session_return_pct"] = _decimal_str(sret)
            derived_ids.append(eb.add(
                layer=LAYER_DERIVED, metric="nifty_session_return_pct", value=metrics["session_return_pct"],
                observation=f"Session return {metrics['session_return_pct']}% from first open to latest close",
                source_id=source, provenance=derived_prov, observation_timestamp=latest.observation_timestamp,
                available_at=completed_at, freshness=freshness, supports=(e_open, e_latest),
                methodology="(latest close / session first open - 1) * 100",
            ))
        metrics.update({
            "regime": ctx.regime, "confirmed_regime": ctx.confirmed_regime, "direction_5m": ctx.direction_5m,
            "direction_15m": ctx.direction_15m, "timeframe_agreement": ctx.timeframe_agreement,
            "swing_structure": ctx.swing_structure, "directional_efficiency": _decimal_str(ctx.directional_efficiency),
            "atr_ratio": _decimal_str(ctx.atr_ratio), "volatility_state": ctx.volatility_state,
            "regime_data_quality": ctx.data_quality_status, "historical_bias": ctx.historical_bias,
        })
        e_regime = eb.add(
            layer=LAYER_DERIVED, metric="nifty_market_regime", value=ctx.regime,
            observation=(f"Regime {ctx.regime}; 5m {ctx.direction_5m}, 15m {ctx.direction_15m}, "
                         f"swings {ctx.swing_structure}, volatility {ctx.volatility_state}"),
            source_id=source, provenance=derived_prov, observation_timestamp=latest.observation_timestamp,
            available_at=completed_at, quality_status=ctx.data_quality_status, freshness=freshness,
            supports=(e_latest,), methodology=f"MarketRegimeClassifier {ctx.configuration_version} (A2.1)",
            limitations=() if ctx.regime != REGIME_UNKNOWN_STALE_OR_UNAVAILABLE else (ctx.explanation,),
        )
        stance = {
            REGIME_TRENDING_BULLISH: STANCE_POSITIVE,
            REGIME_TRENDING_BEARISH: STANCE_NEGATIVE,
            REGIME_SIDEWAYS_RANGE: STANCE_NEUTRAL,
            REGIME_VOLATILITY_CONTRACTION: STANCE_NEUTRAL,
            REGIME_VOLATILITY_EXPANSION: STANCE_MIXED,
            REGIME_TRANSITIONAL_UNCERTAIN: STANCE_MIXED,
        }.get(ctx.regime, STANCE_UNKNOWN)
        limitations = list(load.limitations)
        if ctx.regime == REGIME_UNKNOWN_STALE_OR_UNAVAILABLE:
            status = STATUS_STALE if ctx.data_quality_status.startswith("STALE") else STATUS_UNAVAILABLE
            limitations.append(f"REGIME_UNAVAILABLE:{ctx.data_quality_status}; historical_bias "
                               f"{ctx.historical_bias} is not a current condition")
        else:
            status = load.status
            eb.add(
                layer=LAYER_INTERPRETATION, metric="price_directional_condition", value=stance, stance=stance,
                observation=f"Price structure reads {stance} (regime {ctx.regime})",
                interpretation=ctx.explanation, source_id=source, provenance=derived_prov,
                observation_timestamp=latest.observation_timestamp, available_at=completed_at, freshness=freshness,
                supports=(e_regime, *derived_ids), methodology="Regime-to-stance mapping (M2.6 methodology section 4)",
            )
        if freshness == STALE and status in (STATUS_AVAILABLE, STATUS_PARTIAL):
            status = STATUS_STALE
        return DepartmentResult(
            DepartmentAssessment(
                department=self.department, status=status,
                stance=stance if status in (STATUS_AVAILABLE, STATUS_PARTIAL) else STANCE_UNKNOWN,
                condition=ctx.regime,
                summary=f"NIFTY regime {ctx.regime} as of {completed_at} ({len(rows)} completed 5m bars)",
                freshness=freshness, permission_status=load.permission, data_mode=self.mode,
                evidence_ids=tuple(e.evidence_id for e in eb.items), key_metrics=metrics,
                limitations=tuple(limitations),
                unavailable_reason=None if status in (STATUS_AVAILABLE, STATUS_PARTIAL) else ctx.data_quality_status,
            ),
            eb.items,
        )


# ---------------------------------------------------------------------- macro (M2.1)


def _period_timestamp(period: str, known_at: str) -> str:
    """Start of an observation period (YYYY-MM-DD or YYYY-MM) in UTC, capped at when it became known."""
    p = period.strip()
    try:
        start = datetime.fromisoformat((p + "-01") if len(p) == 7 else p[:10]).replace(tzinfo=parse_utc(known_at).tzinfo)
    except ValueError:
        return known_at
    return to_utc_iso(min(start, parse_utc(known_at)))


class MacroAdapter:
    """Point-in-time macro evidence via `MacroResearchService.get_indicator_history(as_of=...)`.

    Directional interpretation is applied only through an explicit, documented
    `interpretation_map` (indicator_id -> +1 when a rise is supportive, -1 when a fall is).
    Without it the department reports evidence but stance UNINTERPRETED.
    """

    department = DEPT_MACRO

    def __init__(self, macro_service: Any, *, mode: str = MODE_GENUINE, indicator_ids: Sequence[str] | None = None,
                 interpretation_map: Mapping[str, int] | None = None) -> None:
        self.mode = _check_mode(mode)
        self._svc = macro_service
        self._ids = tuple(indicator_ids) if indicator_ids is not None else None
        self._interp = dict(interpretation_map or {})

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult:
        as_of_iso = to_utc_iso(as_of)
        catalog = {row["indicator_id"]: row for row in self._svc.get_indicator_catalog()}
        ids = [i for i in (self._ids or sorted(catalog)) if i in catalog]
        if not ids:
            return _unavailable(self.department, STATUS_UNAVAILABLE, "NO_MACRO_INDICATORS_REGISTERED", self.mode, "UNKNOWN")
        usable, blocked, synthetic_skipped, genuine_skipped = [], [], [], []
        for iid in ids:
            lic = catalog[iid]["licensing_status"]
            if self.mode == MODE_GENUINE:
                if lic == MACRO_SYNTHETIC_LICENSING:
                    synthetic_skipped.append(iid)
                elif lic in MACRO_AUTHORISED_LICENSING:
                    usable.append(iid)
                else:
                    blocked.append(iid)
            elif lic == MACRO_SYNTHETIC_LICENSING:
                usable.append(iid)
            else:
                genuine_skipped.append(iid)
        limitations = [f"PERMISSION_BLOCKED_INDICATOR:{i}" for i in blocked]
        limitations += [f"SYNTHETIC_INDICATOR_EXCLUDED:{i}" for i in synthetic_skipped]
        limitations += [f"GENUINE_INDICATOR_NOT_USED_IN_SYNTHETIC_MODE:{i}" for i in genuine_skipped]
        permission = "OFFICIAL_PUBLIC_ATTRIBUTED" if usable and self.mode == MODE_GENUINE else (
            MACRO_SYNTHETIC_LICENSING if usable else "NOT_AUTHORISED")
        if not usable:
            status = STATUS_SYNTHETIC_EXCLUDED if synthetic_skipped and not blocked else (
                STATUS_PERMISSION_BLOCKED if blocked else STATUS_UNAVAILABLE)
            return _unavailable(self.department, status, "NO_USABLE_MACRO_INDICATORS", self.mode, permission, limitations)

        eb = EvidenceBuilder(self.department, as_of=as_of_iso, retrieved_at=to_utc_iso(retrieved_at),
                             permission_status=permission)
        prov = PROV_SYNTHETIC if self.mode == MODE_SYNTHETIC else PROV_GENUINE_HISTORICAL
        derived_prov = PROV_SYNTHETIC if self.mode == MODE_SYNTHETIC else PROV_DERIVED
        stances: dict[str, str] = {}
        latest_by: dict[str, Any] = {}
        fresh_flags: list[str] = []
        for iid in usable:
            history = self._svc.get_indicator_history(iid, as_of=as_of)
            with_unknown = self._svc.get_indicator_history(iid, as_of=as_of, include_unknown_release=True)
            unknown_excluded = len(with_unknown) - len(history)
            if unknown_excluded:
                limitations.append(f"{iid}: {unknown_excluded} UNKNOWN_RELEASE observation(s) excluded")
            if not history:
                limitations.append(f"{iid}: NO_PUBLISHED_OBSERVATION_AT_AS_OF")
                continue
            latest = history[-1]
            effective = latest.revision_timestamp or latest.publication_timestamp
            freq = catalog[iid]["frequency"]
            stale_days = MACRO_STALE_AFTER_DAYS.get(freq)
            if stale_days is None:
                fresh = FRESHNESS_UNKNOWN
            else:
                fresh = FRESH if (parse_utc(as_of) - parse_utc(latest.publication_timestamp)) <= timedelta(days=stale_days) else STALE
            fresh_flags.append(fresh)
            item_lims = []
            if parse_utc(latest.retrieval_timestamp) > parse_utc(as_of):
                item_lims.append("RETRIEVED_AFTER_AS_OF: point-in-time validity rests on the publication timestamp")
            e_obs = eb.add(
                layer=LAYER_OBSERVATION, metric=f"macro_{iid}", value=latest.value,
                observation=(f"{iid} {latest.observation_period} = {latest.value} {latest.unit} "
                             f"(published {latest.publication_timestamp}, revision {latest.revision_id})"),
                source_id=latest.source_id, provenance=prov,
                observation_timestamp=_period_timestamp(latest.observation_period, effective),
                available_at=effective, quality_status=latest.quality_status, freshness=fresh,
                methodology="MacroResearchService.get_indicator_history(as_of) — publication/revision gated",
                source_revision=str(latest.revision_id), limitations=item_lims,
            )
            latest_by[iid] = {"period": latest.observation_period, "value": str(latest.value),
                              "published": latest.publication_timestamp, "revision_id": latest.revision_id,
                              "revision_timestamp": latest.revision_timestamp, "freshness": fresh}
            if len(history) >= 2:
                prev = history[-2]
                change = latest.value - prev.value
                prev_eff = prev.revision_timestamp or prev.publication_timestamp
                e_prev = eb.add(
                    layer=LAYER_OBSERVATION, metric=f"macro_{iid}_previous", value=prev.value,
                    observation=f"{iid} {prev.observation_period} = {prev.value} {prev.unit}",
                    source_id=prev.source_id, provenance=prov,
                    observation_timestamp=_period_timestamp(prev.observation_period, prev_eff), available_at=prev_eff,
                    quality_status=prev.quality_status, freshness=fresh,
                    methodology="MacroResearchService.get_indicator_history(as_of)", source_revision=str(prev.revision_id),
                )
                e_chg = eb.add(
                    layer=LAYER_DERIVED, metric=f"macro_{iid}_change", value=change,
                    observation=f"{iid} changed by {change} from {prev.observation_period} to {latest.observation_period}",
                    source_id=latest.source_id, provenance=derived_prov, observation_timestamp=effective,
                    available_at=effective, freshness=fresh, supports=(e_prev, e_obs),
                    methodology="latest published value minus previous published value",
                )
                latest_by[iid]["change"] = str(change)
                sign = self._interp.get(iid)
                if sign in (1, -1) and change != 0:
                    stance = STANCE_POSITIVE if (change > 0) == (sign > 0) else STANCE_NEGATIVE
                    stances[iid] = stance
                    eb.add(
                        layer=LAYER_INTERPRETATION, metric=f"macro_{iid}_interpretation", value=stance, stance=stance,
                        observation=f"{iid} change read as {stance} under the supplied interpretation map (sign {sign:+d})",
                        interpretation="Owner-supplied directional mapping; not an M2.1 output",
                        source_id=latest.source_id, provenance=derived_prov, observation_timestamp=effective,
                        available_at=effective, freshness=fresh, supports=(e_chg,),
                        methodology="interpretation_map sign x change sign",
                    )
        if not latest_by:
            return _unavailable(self.department, STATUS_UNAVAILABLE, "NO_PUBLISHED_MACRO_OBSERVATIONS_AT_AS_OF",
                                self.mode, permission, limitations, eb.items)
        if stances:
            values = set(stances.values())
            stance = values.pop() if len(values) == 1 else STANCE_MIXED
        else:
            stance = STANCE_UNINTERPRETED
            limitations.append("NO_DIRECTIONAL_INTERPRETATION: no validated macro-to-equity mapping supplied")
        freshness = STALE if STALE in fresh_flags else (FRESH if fresh_flags and all(f == FRESH for f in fresh_flags)
                                                         else FRESHNESS_UNKNOWN)
        partial = bool(blocked) or len(latest_by) < len(usable)
        status = STATUS_PARTIAL if partial else STATUS_AVAILABLE
        if freshness == STALE and all(v["freshness"] == STALE for v in latest_by.values()):
            status = STATUS_STALE
        return DepartmentResult(
            DepartmentAssessment(
                department=self.department, status=status, stance=stance, condition=stance,
                summary=f"{len(latest_by)} macro indicator(s) published by as_of; stance {stance}",
                freshness=freshness, permission_status=permission, data_mode=self.mode,
                evidence_ids=tuple(e.evidence_id for e in eb.items),
                key_metrics={"indicators": latest_by, "interpreted": dict(stances)},
                limitations=tuple(limitations),
            ),
            eb.items,
        )


# ---------------------------------------------------------------------- sector (M2.2)


class SectorAdapter:
    """Sector relative strength via `SectorResearchService.get_relative_strength_overview`.

    The query cut-off is `as_of - timeframe`, so only candles complete by `as_of` are used.
    """

    department = DEPT_SECTOR

    def __init__(self, sector_service: Any, *, mode: str = MODE_GENUINE, benchmark_id: str = "NIFTY_50",
                 timeframe: str = "1d", horizons: Sequence[int] = (1, 5, 20), stale_after_hours: float = 96.0) -> None:
        self.mode = _check_mode(mode)
        self._svc = sector_service
        self._benchmark = benchmark_id
        self._timeframe = timeframe
        self._horizons = tuple(horizons)
        self._stale_after = stale_after_hours

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult:
        as_of_iso = to_utc_iso(as_of)
        perms = {p.source_id: p.permission_status for p in self._svc.get_source_permissions()}
        authorised = {s for s, st in perms.items() if st == PERM_AUTHORISED}
        if self.mode == MODE_GENUINE and not authorised:
            return _unavailable(self.department, STATUS_PERMISSION_BLOCKED, "NO_AUTHORISED_GENUINE_SECTOR_SOURCE",
                                self.mode, "NOT_AUTHORISED",
                                [f"{s}:{st}" for s, st in sorted(perms.items())])
        cutoff = parse_utc(as_of) - TIMEFRAME_DELTAS.get(self._timeframe, timedelta(0))
        overview = self._svc.get_relative_strength_overview(
            benchmark_id=self._benchmark, timeframe=self._timeframe, as_of=cutoff, horizons=self._horizons,
            stale_after_hours=self._stale_after,
        )
        rows = [r for r in overview["sectors"] if r.latest_timestamp is not None]
        breadth = overview["breadth"]
        limitations = ["Benchmark candle sources are not exposed by the M2.2 overview and cannot be verified per row",
                       "Per-row permission check uses each sector's latest candle source"]
        if self.mode == MODE_GENUINE:
            bad = sorted({f"{r.sector_id}:{r.source_id}:{r.observation_mode}" for r in rows
                          if r.source_id not in authorised or r.observation_mode not in ("HISTORICAL_RESEARCH", "GENUINE_LIVE")})
            if bad:
                return _unavailable(self.department, STATUS_PERMISSION_BLOCKED, "UNAUTHORISED_OR_NON_GENUINE_SECTOR_ROWS",
                                    self.mode, "PARTIALLY_AUTHORISED", bad)
        if breadth.evaluated_sectors == 0:
            return _unavailable(self.department, STATUS_UNAVAILABLE, f"SECTOR_{breadth.participation_regime}", self.mode,
                                "AUTHORISED" if self.mode == MODE_GENUINE else "SYNTHETIC_TEST_FIXTURE", limitations)
        ordered_h = tuple(sorted(set(h for h in self._horizons if h > 0)))
        primary = ordered_h[1] if len(ordered_h) > 1 else ordered_h[0]
        prov = PROV_SYNTHETIC if self.mode == MODE_SYNTHETIC else PROV_DERIVED
        permission = "SYNTHETIC_TEST_FIXTURE" if self.mode == MODE_SYNTHETIC else PERM_AUTHORISED
        eb = EvidenceBuilder(self.department, as_of=as_of_iso, retrieved_at=to_utc_iso(retrieved_at),
                             permission_status=permission)
        ranked = [r for r in rows if r.rank is not None]
        stale_rows = [r for r in rows if r.is_stale]
        freshness = STALE if ranked and all(r.is_stale for r in ranked) else FRESH
        row_ids = []
        for r in ranked:
            rel = r.relative_to_nifty_pct.get(primary)
            row_ids.append(eb.add(
                layer=LAYER_DERIVED, metric=f"sector_rs_{r.sector_id}", value=rel,
                observation=(f"{r.sector_id} rank {r.rank}: {primary}-bar return {r.horizon_returns_pct.get(primary)}%, "
                             f"relative to {self._benchmark} {rel}%, momentum delta {r.momentum_delta_pct}, trend {r.trend}"),
                source_id=r.source_id or "UNKNOWN", provenance=prov, observation_timestamp=r.latest_timestamp,
                available_at=to_utc_iso(parse_utc(r.latest_timestamp) + TIMEFRAME_DELTAS.get(self._timeframe, timedelta(0))),
                quality_status=r.quality_status, freshness=STALE if r.is_stale else FRESH,
                methodology=f"{UPSTREAM_METHOD_PREFIX}SectorResearchService.get_relative_strength_overview (M2.2)",
            ))
        positive = sum(1 for r in ranked if (r.horizon_returns_pct.get(primary) or 0) > 0)
        negative = sum(1 for r in ranked if (r.horizon_returns_pct.get(primary) or 0) < 0)
        n = len(ranked)
        positive_share = Decimal(positive) / Decimal(n) if n else None
        if positive_share is None:
            stance = STANCE_UNKNOWN
        elif positive_share >= Decimal("0.65"):
            stance = STANCE_POSITIVE
        elif Decimal(negative) / Decimal(n) >= Decimal("0.65"):
            stance = STANCE_NEGATIVE
        else:
            stance = STANCE_MIXED
        accelerating = sum(1 for r in ranked if (r.momentum_delta_pct or 0) > 0)
        decelerating = sum(1 for r in ranked if (r.momentum_delta_pct or 0) < 0)
        leaders = [r.sector_id for r in ranked[:2]]
        laggards = [r.sector_id for r in ranked[-2:]] if n > 2 else []
        e_part = eb.add(
            layer=LAYER_DERIVED, metric="sector_participation", value=breadth.participation_regime,
            observation=(f"{breadth.outperforming_benchmark}/{breadth.evaluated_sectors} sectors outperform "
                         f"{self._benchmark}; {positive}/{n} have positive {primary}-bar returns; "
                         f"regime {breadth.participation_regime}"),
            source_id="M2_2_SECTOR_FEEDS", provenance=prov, observation_timestamp=max(r.latest_timestamp for r in ranked),
            freshness=freshness, supports=tuple(row_ids),
            methodology="M2.2 participation regime plus count of sectors with positive primary-horizon return",
        )
        eb.add(
            layer=LAYER_INTERPRETATION, metric="sector_condition", value=stance, stance=stance,
            observation=(f"Sector participation reads {stance}; leaders {leaders}, laggards {laggards}; "
                         f"{accelerating} accelerating, {decelerating} decelerating"),
            interpretation="Absolute participation >= 65% positive is POSITIVE, >= 65% negative is NEGATIVE, else MIXED",
            source_id="M2_2_SECTOR_FEEDS", provenance=prov, observation_timestamp=max(r.latest_timestamp for r in ranked),
            freshness=freshness, supports=(e_part,), methodology="M2.6 sector stance rule (methodology section 4)",
        )
        if stale_rows:
            limitations.append(f"{len(stale_rows)} sector(s) stale: {[r.sector_id for r in stale_rows]}")
        if breadth.unavailable_sectors:
            limitations.append(f"{breadth.unavailable_sectors} sector(s) unavailable or excluded from ranking")
        status = STATUS_PARTIAL if breadth.unavailable_sectors else STATUS_AVAILABLE
        if freshness == STALE:
            status = STATUS_STALE
        return DepartmentResult(
            DepartmentAssessment(
                department=self.department, status=status, stance=stance, condition=breadth.participation_regime,
                summary=f"Sector participation {breadth.participation_regime}; {positive}/{n} sectors positive",
                freshness=freshness, permission_status=permission, data_mode=self.mode,
                evidence_ids=tuple(e.evidence_id for e in eb.items),
                key_metrics={
                    "participation_regime": breadth.participation_regime, "evaluated": breadth.evaluated_sectors,
                    "outperforming": breadth.outperforming_benchmark, "underperforming": breadth.underperforming_benchmark,
                    "underperforming_share": _decimal_str(Decimal(breadth.underperforming_benchmark) / Decimal(n)) if n else None,
                    "positive_share": _decimal_str(positive_share), "leaders": leaders, "laggards": laggards,
                    "accelerating": accelerating, "decelerating": decelerating, "primary_horizon": primary,
                },
                limitations=tuple(limitations),
            ),
            eb.items,
        )


# ---------------------------------------------------------------------- volatility (M2.3)


class VolatilityAdapter:
    """India VIX via `VolatilityResearchService` and realised volatility from a certified M2.5 dataset.

    VIX is never reconstructed from spot prices. VIX observations are queried with cut-off
    `as_of - timeframe` so only complete observations are used.
    """

    department = DEPT_VOLATILITY

    def __init__(self, vol_service: Any, *, dataset_service: Any = None, build_id: str | None = None,
                 mode: str = MODE_GENUINE, instrument: str = "INDIA VIX", vix_timeframe: str = "1d",
                 realised_window: int = 14, vix_stale_after_days: float = 4.0) -> None:
        self.mode = _check_mode(mode)
        self._svc = vol_service
        self._datasets = dataset_service
        self._build_id = build_id
        self._instrument = instrument
        self._vix_tf = vix_timeframe
        self._window = realised_window
        self._vix_stale = timedelta(days=vix_stale_after_days)

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult:
        as_of_iso = to_utc_iso(as_of)
        limitations: list[str] = []
        perms = {p.source_id: p.permission_status for p in self._svc.get_source_permissions()}
        authorised = {s for s, st in perms.items() if st == PERM_AUTHORISED}
        load = load_price_dataset(self._datasets, self._build_id, as_of_iso, self.mode, timeframes=("5m", "1d"))
        permission = load.permission if load.status in (STATUS_AVAILABLE, STATUS_PARTIAL) else (
            PERM_AUTHORISED if authorised else "NOT_AUTHORISED")
        eb = EvidenceBuilder(self.department, as_of=as_of_iso, retrieved_at=to_utc_iso(retrieved_at),
                             permission_status=permission)
        metrics: dict[str, Any] = {}
        freshness_parts: list[str] = []

        realised_status = load.status
        realised_last = None
        bars: list[OhlcBar] = []
        if load.status in (STATUS_AVAILABLE, STATUS_PARTIAL):
            series = load.manifest.series_ids[0]
            rows = [o for o in load.observations if o.series_id == series]
            bars = [OhlcBar(o.observation_timestamp, o.get("open"), o.get("high"), o.get("low"), o.get("close")) for o in rows]
            points = self._svc.get_realised_volatility_report(
                bars, window=self._window, bars_per_day=BARS_PER_DAY.get(load.manifest.timeframe, 1))
            usable = [p for p in points if p.annualised_realised_vol_pct is not None]
            if usable:
                realised_last = usable[-1]
                last_obs = rows[-1]
                prov = _obs_provenance(last_obs)
                derived_prov = PROV_SYNTHETIC if prov == PROV_SYNTHETIC else PROV_DERIVED
                fresh = FRESH if load.manifest.timeframe == "1d" or (
                    parse_utc(as_of) - parse_utc(last_obs.available_at)).total_seconds() <= 3600 else STALE
                freshness_parts.append(fresh)
                e_close = eb.add(
                    layer=LAYER_OBSERVATION, metric="nifty_close_for_realised_vol", value=last_obs.get("close"),
                    observation=f"NIFTY close {last_obs.get('close')} at {last_obs.observation_timestamp}",
                    source_id=last_obs.source_id, provenance=prov, observation_timestamp=last_obs.observation_timestamp,
                    available_at=last_obs.available_at, quality_status=last_obs.source_quality_flag, freshness=fresh,
                    methodology=f"M2.5 dataset build {self._build_id}", source_revision=last_obs.source_revision,
                )
                metrics.update({
                    "realised_vol_annualised_pct": realised_last.annualised_realised_vol_pct,
                    "atr": realised_last.atr, "atr_pct": realised_last.atr_pct,
                    "realised_vol_state": realised_last.vol_state,
                    "annualisation": realised_last.annualisation_assumption,
                })
                eb.add(
                    layer=LAYER_DERIVED, metric="nifty_realised_volatility", value=realised_last.annualised_realised_vol_pct,
                    observation=(f"Annualised realised vol {realised_last.annualised_realised_vol_pct}%, ATR "
                                 f"{realised_last.atr} ({realised_last.atr_pct}%), state {realised_last.vol_state}"),
                    source_id=last_obs.source_id, provenance=derived_prov,
                    observation_timestamp=last_obs.observation_timestamp, available_at=last_obs.available_at,
                    freshness=fresh, supports=(e_close,),
                    methodology=(f"VolatilityResearchService.get_realised_volatility_report window {self._window}, "
                                 f"{realised_last.annualisation_assumption} (M2.3)"),
                    limitations=("Intraday log returns include overnight gaps between sessions",)
                    if load.manifest.timeframe != "1d" else (),
                )
                limitations.extend(load.limitations)
            else:
                realised_status = STATUS_UNAVAILABLE
                limitations.append(f"REALISED_VOL_INSUFFICIENT_HISTORY: fewer than {self._window + 1} bars")
        else:
            limitations.append(f"REALISED_VOL_UNAVAILABLE:{load.reason}")

        vix_status = STATUS_UNAVAILABLE
        vix_last = None
        if self.mode == MODE_GENUINE and not authorised:
            vix_status = STATUS_PERMISSION_BLOCKED
            limitations.append("INDIA_VIX_SOURCE_NOT_AUTHORISED: " + ", ".join(f"{s}:{st}" for s, st in sorted(perms.items())))
        else:
            cutoff = parse_utc(as_of) - TIMEFRAME_DELTAS.get(self._vix_tf, timedelta(0))
            points = self._svc.get_vix_analytics(instrument=self._instrument, timeframe=self._vix_tf, as_of=cutoff,
                                                 allow_synthetic=self.mode == MODE_SYNTHETIC)
            classes = {p.data_classification for p in points}
            if self.mode == MODE_SYNTHETIC and classes - {"SYNTHETIC_TEST_FIXTURE"}:
                limitations.append("VIX_REFUSED_MIXED_CLASSIFICATION_IN_SYNTHETIC_MODE")
                points = []
            if self.mode == MODE_GENUINE and "SYNTHETIC_TEST_FIXTURE" in classes:
                limitations.append("VIX_REFUSED_SYNTHETIC_ROWS_IN_GENUINE_MODE")
                points = []
            if self.mode == MODE_GENUINE and points:
                limitations.append("VIX analytics points do not expose source_id; per-row permission cannot be verified")
            if points:
                vix_last = points[-1]
                ts = vix_last.timestamp
                available = to_utc_iso(parse_utc(ts) + TIMEFRAME_DELTAS.get(self._vix_tf, timedelta(0)))
                fresh = FRESH if parse_utc(as_of) - parse_utc(available) <= self._vix_stale else STALE
                freshness_parts.append(fresh)
                vix_status = STATUS_AVAILABLE if fresh == FRESH else STATUS_STALE
                prov = PROV_SYNTHETIC if vix_last.data_classification == "SYNTHETIC_TEST_FIXTURE" else (
                    PROV_GENUINE_LIVE if vix_last.data_classification == "GENUINE_LIVE" else PROV_GENUINE_HISTORICAL)
                e_vix = eb.add(
                    layer=LAYER_OBSERVATION, metric="india_vix_level", value=vix_last.vix_level,
                    observation=f"{self._instrument} {vix_last.vix_level} at {ts}",
                    source_id="M2_3_INDIA_VIX", provenance=prov, observation_timestamp=ts, available_at=available,
                    freshness=fresh, methodology="VolatilityResearchService.get_vix_analytics (M2.3)",
                )
                eb.add(
                    layer=LAYER_DERIVED, metric="india_vix_regime", value=vix_last.regime,
                    observation=f"VIX regime {vix_last.regime}; change {vix_last.pct_change}%; shock {vix_last.is_shock}",
                    source_id="M2_3_INDIA_VIX", provenance=PROV_SYNTHETIC if prov == PROV_SYNTHETIC else PROV_DERIVED,
                    observation_timestamp=ts, available_at=available, freshness=fresh, supports=(e_vix,),
                    methodology="classify_vix_regime thresholds 13/20/28 and 15% shock (M2.3)",
                )
                metrics.update({"vix_level": vix_last.vix_level, "vix_regime": vix_last.regime,
                                "vix_pct_change": vix_last.pct_change, "vix_is_shock": vix_last.is_shock})
            else:
                limitations.append("NO_INDIA_VIX_OBSERVATIONS_AT_AS_OF")

        if realised_last is not None and vix_last is not None:
            if load.manifest.timeframe == self._vix_tf:
                spread = round(vix_last.vix_level - realised_last.annualised_realised_vol_pct, 4)
                metrics["implied_minus_realised_pct"] = spread
            else:
                limitations.append(f"VIX_VS_REALISED_NOT_COMPUTED: VIX {self._vix_tf} vs bars {load.manifest.timeframe}")

        realised_ok = realised_last is not None
        vix_ok = vix_status == STATUS_AVAILABLE
        if realised_ok and vix_ok:
            status = STATUS_AVAILABLE if realised_status == STATUS_AVAILABLE else STATUS_PARTIAL
        elif realised_ok or vix_ok:
            status = STATUS_PARTIAL
        else:
            components = {realised_status, vix_status}
            status = (STATUS_PERMISSION_BLOCKED if STATUS_PERMISSION_BLOCKED in components else
                      STATUS_SYNTHETIC_EXCLUDED if STATUS_SYNTHETIC_EXCLUDED in components else
                      STATUS_STALE if STATUS_STALE in components else STATUS_UNAVAILABLE)
            return _unavailable(self.department, status, "NO_USABLE_VOLATILITY_EVIDENCE", self.mode, permission,
                                limitations, eb.items)
        condition = realised_last.vol_state if realised_ok else ("VIX_" + vix_last.regime)
        freshness = STALE if STALE in freshness_parts else FRESH
        if freshness == STALE:
            status = STATUS_STALE if status == STATUS_AVAILABLE and all(f == STALE for f in freshness_parts) else status
        return DepartmentResult(
            DepartmentAssessment(
                department=self.department, status=status, stance=STANCE_NOT_DIRECTIONAL, condition=condition,
                summary=f"Volatility condition {condition}; VIX {'available' if vix_ok else vix_status}",
                freshness=freshness, permission_status=permission, data_mode=self.mode,
                evidence_ids=tuple(e.evidence_id for e in eb.items), key_metrics=metrics,
                limitations=tuple(limitations),
            ),
            eb.items,
        )


# ---------------------------------------------------------------------- breadth (M2.4)


_BREADTH_STANCE = {
    "BROAD_POSITIVE_PARTICIPATION": STANCE_POSITIVE,
    "NARROW_POSITIVE_PARTICIPATION": STANCE_POSITIVE,
    "BROAD_NEGATIVE_PARTICIPATION": STANCE_NEGATIVE,
    "NARROW_NEGATIVE_PARTICIPATION": STANCE_NEGATIVE,
    "MIXED_PARTICIPATION": STANCE_MIXED,
}


class BreadthAdapter:
    """NIFTY 50 breadth via `BreadthResearchService` with point-in-time membership."""

    department = DEPT_BREADTH

    def __init__(self, breadth_service: Any, *, mode: str = MODE_GENUINE, index_id: str = "NIFTY_50",
                 timeframe: str = "1d") -> None:
        self.mode = _check_mode(mode)
        self._svc = breadth_service
        self._index = index_id
        self._timeframe = timeframe

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult:
        as_of_iso = to_utc_iso(as_of)
        data_mode = "SYNTHETIC_ONLY" if self.mode == MODE_SYNTHETIC else "GENUINE_ONLY"
        kw = dict(data_mode=data_mode, timeframe=self._timeframe)
        regime = self._svc.breadth_regime(self._index, as_of, **kw)
        if regime.membership_status != "AVAILABLE":
            if self.mode == MODE_GENUINE:
                authorised = [e.source.source_id for e in self._svc.source_catalogue()
                              if e.permission is not None and e.permission.permission_status == PERM_AUTHORISED
                              and e.source.source_type != "SYNTHETIC_TEST_FIXTURE"]
                status = STATUS_UNAVAILABLE if authorised else STATUS_PERMISSION_BLOCKED
            else:
                status = STATUS_UNAVAILABLE
            return _unavailable(self.department, status, regime.membership_reason or "MEMBERSHIP_UNAVAILABLE",
                                self.mode, "NOT_AUTHORISED" if status == STATUS_PERMISSION_BLOCKED else "UNKNOWN")
        ad = self._svc.advance_decline_report(self._index, as_of, **kw).report
        ma = self._svc.moving_average_participation(self._index, as_of, **kw).report
        part = self._svc.participation_report(self._index, as_of, **kw).report
        conc = self._svc.concentration_report(self._index, as_of, **kw).report
        lead = self._svc.leadership_report(self._index, as_of, **kw).report
        dq = self._svc.data_quality_report(self._index, as_of, **kw).report
        r = regime.report
        prov = PROV_SYNTHETIC if self.mode == MODE_SYNTHETIC else PROV_DERIVED
        permission = "SYNTHETIC_TEST_FIXTURE" if self.mode == MODE_SYNTHETIC else PERM_AUTHORISED
        source = f"M2_4_BREADTH:{self._index}"
        stale_share = Decimal(len(dq.stale)) / Decimal(dq.member_count) if dq.member_count else Decimal(1)
        freshness = STALE if stale_share > Decimal("0.5") else FRESH
        eb = EvidenceBuilder(self.department, as_of=as_of_iso, retrieved_at=to_utc_iso(retrieved_at),
                             permission_status=permission)
        method = f"{UPSTREAM_METHOD_PREFIX}BreadthResearchService (M2.4, {data_mode}, point-in-time membership)"
        e_ad = eb.add(
            layer=LAYER_DERIVED, metric="breadth_advance_decline", value=ad.net_advances,
            observation=(f"Advances {ad.advancing}, declines {ad.declining}, unchanged {ad.unchanged}, "
                         f"net {ad.net_advances}; coverage {ad.coverage.valid_count}/{ad.coverage.member_count}"),
            source_id=source, provenance=prov, observation_timestamp=as_of_iso, freshness=freshness,
            quality_status=ad.status, methodology=method,
        )
        ma_text = "; ".join(f"{w.window}-bar MA: {w.pct_above}% above" for w in ma.windows)
        e_ma = eb.add(
            layer=LAYER_DERIVED, metric="breadth_ma_participation", value=ma_text or None,
            observation=ma_text or "No moving-average participation available", source_id=source, provenance=prov,
            observation_timestamp=as_of_iso, freshness=freshness, methodology=method,
        )
        e_part = eb.add(
            layer=LAYER_DERIVED, metric="breadth_momentum", value=part.breadth_momentum,
            observation=f"Positive {part.positive_pct}%, momentum {part.breadth_momentum}, trend {part.trend}",
            source_id=source, provenance=prov, observation_timestamp=as_of_iso, freshness=freshness,
            quality_status=part.status, methodology=method,
        )
        e_conc = eb.add(
            layer=LAYER_DERIVED, metric="breadth_concentration", value=conc.top_n_positive_return_share_pct,
            observation=(f"Top-{conc.top_n} share of positive returns {conc.top_n_positive_return_share_pct}%; "
                         f"leadership {lead.leadership_breadth}; leaders {[c for c, _ in lead.leaders]}"),
            source_id=source, provenance=prov, observation_timestamp=as_of_iso, freshness=freshness,
            quality_status=conc.status, methodology=method,
        )
        e_regime = eb.add(
            layer=LAYER_DERIVED, metric="breadth_regime", value=r.regime,
            observation=f"Breadth regime {r.regime}; advance {r.advance_pct}%, coverage {r.coverage_pct}%",
            source_id=source, provenance=prov, observation_timestamp=as_of_iso, freshness=freshness,
            supports=(e_ad,), methodology="classify_regime (M2.4)", limitations=tuple(r.reasons),
        )
        stance = _BREADTH_STANCE.get(r.regime, STANCE_UNKNOWN)
        limitations = [f"{len(dq.stale)} stale, {len(dq.missing)} missing, {len(dq.non_valid_quality)} non-valid constituents"]
        if self.mode == MODE_GENUINE:
            limitations.append("Weighted contribution is an approximation, not official index contribution")
        if stance == STANCE_UNKNOWN:
            return _unavailable(self.department, STATUS_UNAVAILABLE, f"BREADTH_{r.regime}", self.mode, permission,
                                limitations, eb.items)
        eb.add(
            layer=LAYER_INTERPRETATION, metric="breadth_condition", value=stance, stance=stance,
            observation=f"Breadth participation reads {stance} ({r.regime}); momentum trend {part.trend}",
            interpretation="M2.4 regime mapped to stance; NARROW regimes keep direction but flag concentration",
            source_id=source, provenance=prov, observation_timestamp=as_of_iso, freshness=freshness,
            supports=(e_regime, e_part, e_conc, e_ma), methodology="M2.6 breadth stance rule (methodology section 4)",
        )
        coverage_pct = r.coverage_pct
        status = STATUS_AVAILABLE if ad.status == "AVAILABLE" else STATUS_PARTIAL
        if freshness == STALE:
            status = STATUS_STALE
        return DepartmentResult(
            DepartmentAssessment(
                department=self.department, status=status, stance=stance, condition=r.regime,
                summary=f"Breadth {r.regime}; net advances {ad.net_advances}; trend {part.trend}",
                freshness=freshness, permission_status=permission, data_mode=self.mode,
                evidence_ids=tuple(e.evidence_id for e in eb.items),
                key_metrics={
                    "regime": r.regime, "advancing": ad.advancing, "declining": ad.declining,
                    "net_advances": ad.net_advances, "advance_pct": _decimal_str(ad.advance_pct),
                    "breadth_trend": part.trend, "breadth_momentum": _decimal_str(part.breadth_momentum),
                    "leadership_breadth": lead.leadership_breadth,
                    "top_n_positive_share_pct": _decimal_str(conc.top_n_positive_return_share_pct),
                    "coverage_pct": _decimal_str(coverage_pct), "member_count": dq.member_count,
                    "ma_participation": {w.window: _decimal_str(w.pct_above) for w in ma.windows},
                },
                limitations=tuple(limitations),
            ),
            eb.items,
        )


# ---------------------------------------------------------------------- dataset quality (M2.5)


class DatasetQualityAdapter:
    """Certification, provenance and reproducibility of M2.5 builds used by other departments."""

    department = DEPT_DATASET
    purposes = ("PRICE_STRUCTURE", "TREND_AND_REGIME", "REALISED_VOLATILITY", "VOLUME_AND_VWAP")

    def __init__(self, dataset_service: Any, build_ids: Sequence[str] = (), *, mode: str = MODE_GENUINE) -> None:
        self.mode = _check_mode(mode)
        self._svc = dataset_service
        self._build_ids = tuple(build_ids)

    def assess(self, as_of: datetime, retrieved_at: datetime) -> DepartmentResult:
        as_of_iso = to_utc_iso(as_of)
        if self._svc is None or not self._build_ids:
            return _unavailable(self.department, STATUS_UNAVAILABLE, "NO_DATASET_BUILDS_CONFIGURED", self.mode, "UNKNOWN")
        eb = EvidenceBuilder(self.department, as_of=as_of_iso, retrieved_at=to_utc_iso(retrieved_at),
                             permission_status="PER_BUILD")
        summary: dict[str, Any] = {}
        limitations: list[str] = []
        usable = blocked = excluded = 0
        for bid in self._build_ids:
            m = self._svc.manifest(bid)
            if m is None:
                limitations.append(f"{bid}: BUILD_NOT_FOUND")
                continue
            synthetic = m.data_partition == "SYNTHETIC"
            if (self.mode == MODE_GENUINE) == synthetic:
                excluded += 1
                limitations.append(f"{bid}: {m.data_partition} build not used in {self.mode} mode")
                continue
            if parse_utc(m.build_timestamp) > parse_utc(as_of_iso) or (
                    m.last_observation and parse_utc(m.last_observation) > parse_utc(as_of_iso)):
                limitations.append(f"{bid}: {CERT_SPANS_AFTER_AS_OF}")
            suits = {s.purpose: s for s in self._svc.suitability(bid, self.purposes)}
            statuses = {p: (s.status if self.mode == MODE_GENUINE else s.technical_status) for p, s in suits.items()}
            if any(s.status == "PERMISSION_BLOCKED" for s in suits.values()) and self.mode == MODE_GENUINE:
                blocked += 1
            if any(v in CERT_USABLE for v in statuses.values()):
                usable += 1
            summary[bid] = {"partition": m.data_partition, "content_hash": m.content_hash,
                            "reproduces_build_id": m.reproduces_build_id, "quality_status": m.quality_status,
                            "permission_status": m.permission_evidence.get("permission_status"),
                            "certification": statuses}
            eb.add(
                layer=LAYER_DERIVED, metric=f"dataset_certification_{m.dataset_id}", value=m.content_hash,
                observation=(f"Build {bid} ({m.data_partition}, {m.row_count} rows, quality {m.quality_status}): "
                             + ", ".join(f"{p}={v}" for p, v in sorted(statuses.items()))),
                source_id=m.source_ids[0], provenance=PROV_SYNTHETIC if synthetic else PROV_DERIVED,
                observation_timestamp=(m.last_observation if m.last_observation
                                       and parse_utc(m.last_observation) <= parse_utc(as_of_iso) else None),
                quality_status=m.quality_status, freshness=FRESHNESS_UNKNOWN, source_revision=m.source_revision_fingerprint,
                methodology=f"{UPSTREAM_METHOD_PREFIX}ResearchDatasetService.manifest/suitability (M2.5)",
                limitations=tuple(x for s in suits.values() for x in s.reasons),
            )
        if usable:
            status = STATUS_AVAILABLE if usable == len(summary) else STATUS_PARTIAL
        elif blocked:
            status = STATUS_PERMISSION_BLOCKED
        elif excluded and not summary:
            status = STATUS_SYNTHETIC_EXCLUDED
        else:
            status = STATUS_UNAVAILABLE
        if status not in (STATUS_AVAILABLE, STATUS_PARTIAL):
            return _unavailable(self.department, status, "NO_CERTIFIED_DATASET_FOR_THIS_MODE", self.mode, "PER_BUILD",
                                limitations, eb.items)
        return DepartmentResult(
            DepartmentAssessment(
                department=self.department, status=status, stance=STANCE_NOT_DIRECTIONAL,
                condition="CERTIFIED_DATASET_AVAILABLE", summary=f"{usable}/{len(summary)} build(s) certified for at least one purpose",
                freshness=FRESHNESS_UNKNOWN, permission_status="PER_BUILD", data_mode=self.mode,
                evidence_ids=tuple(e.evidence_id for e in eb.items), key_metrics={"builds": summary},
                limitations=tuple(limitations),
            ),
            eb.items,
        )
