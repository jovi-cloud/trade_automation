"""Owner risk profile serialization, fingerprinting, and immutable admit snapshots (M16.6).

No monetary defaults. Missing fields fail closed. Never logs secrets or DSNs.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from src.desk_ops.config import DeskConfig
from src.operational_risk import option_sizing as sz
from src.operational_risk.option_sizing import RiskSettingBounds, RiskSettings, SizingDecision
from src.risk.config import TradeCosts

RISK_SETTING_FIELDS = tuple(RiskSettings.__dataclass_fields__)
DECIMAL_SETTING_FIELDS = frozenset(
    {
        "per_trade_risk",
        "daily_loss_ceiling",
        "max_exposure",
        "max_spread_pct",
    }
)
INT_SETTING_FIELDS = frozenset(
    {
        "max_trades_per_day",
        "max_open_positions",
        "min_volume",
        "max_quote_age_seconds",
        "max_metadata_age_days",
    }
)


class RiskProfileError(ValueError):
    """Fail-closed risk profile parse/validate/save error."""


def _dec(value: Any, name: str) -> Decimal:
    try:
        out = Decimal(str(value))
    except Exception as error:  # noqa: BLE001
        raise RiskProfileError(f"{name}_invalid") from error
    if not out.is_finite():
        raise RiskProfileError(f"{name}_invalid")
    return out


def _int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        try:
            value = int(value)
        except (TypeError, ValueError) as error:
            raise RiskProfileError(f"{name}_invalid") from error
    return value


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def serialize_risk_settings(settings: RiskSettings) -> dict[str, Any]:
    return {name: _json_safe(getattr(settings, name)) for name in RISK_SETTING_FIELDS}


def serialize_risk_bounds(bounds: RiskSettingBounds) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in RISK_SETTING_FIELDS:
        pair = getattr(bounds, name)
        if pair is None:
            raise RiskProfileError(f"risk_bounds_{name}_missing")
        out[name] = [_json_safe(pair[0]), _json_safe(pair[1])]
    return out


def serialize_trade_costs(costs: TradeCosts) -> dict[str, Any]:
    return {
        "transaction_costs": str(costs.transaction_costs),
        "slippage": str(costs.slippage),
    }


def parse_risk_settings(raw: Any) -> RiskSettings:
    if not isinstance(raw, dict):
        raise RiskProfileError("risk_settings_must_be_object")
    missing = [name for name in RISK_SETTING_FIELDS if name not in raw or raw.get(name) is None]
    if missing:
        raise RiskProfileError("risk_settings_incomplete:" + ",".join(missing))
    kwargs: dict[str, Any] = {}
    for name in RISK_SETTING_FIELDS:
        if name in DECIMAL_SETTING_FIELDS:
            kwargs[name] = _dec(raw[name], name)
        else:
            kwargs[name] = _int(raw[name], name)
    return RiskSettings(**kwargs)


def parse_risk_bounds(raw: Any) -> RiskSettingBounds:
    if not isinstance(raw, dict):
        raise RiskProfileError("risk_bounds_must_be_object")
    kwargs: dict[str, Any] = {}
    for name in RISK_SETTING_FIELDS:
        pair = raw.get(name)
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise RiskProfileError(f"risk_bounds_{name}_invalid")
        if name in DECIMAL_SETTING_FIELDS:
            kwargs[name] = (_dec(pair[0], f"{name}_min"), _dec(pair[1], f"{name}_max"))
        else:
            kwargs[name] = (_int(pair[0], f"{name}_min"), _int(pair[1], f"{name}_max"))
    return RiskSettingBounds(**kwargs)


def parse_trade_costs(raw: Any) -> TradeCosts:
    if not isinstance(raw, dict):
        raise RiskProfileError("cost_per_lot_must_be_object")
    if raw.get("transaction_costs") is None or raw.get("slippage") is None:
        raise RiskProfileError("cost_per_lot_incomplete")
    return TradeCosts(
        _dec(raw.get("transaction_costs"), "transaction_costs"),
        _dec(raw.get("slippage"), "slippage"),
    )


def empty_risk_editor_schema() -> dict[str, Any]:
    """Field names only — no monetary values. Used when no valid profile is loaded."""
    return {
        "risk_settings": {name: None for name in RISK_SETTING_FIELDS},
        "risk_bounds": {name: [None, None] for name in RISK_SETTING_FIELDS},
        "cost_per_lot": {"transaction_costs": None, "slippage": None},
        "stop_freshness_seconds": None,
        "max_underlying_age_seconds": None,
        "max_quote_age_seconds": None,
        "max_collector_evidence_age_seconds": None,
        "environment": "PAPER_LIVE_DATA",
        "owner_approved": False,
        "risk_profile_id": None,
        "risk_profile_approved_at": None,
        "complete": False,
        "active": False,
        "validation_errors": ["no_active_risk_profile"],
    }


def desk_config_to_profile_dict(config: DeskConfig) -> dict[str, Any]:
    if (
        config.risk_settings is None
        or config.risk_bounds is None
        or config.cost_per_lot is None
    ):
        raise RiskProfileError("desk_config_incomplete_for_profile")
    return {
        "risk_settings": serialize_risk_settings(config.risk_settings),
        "risk_bounds": serialize_risk_bounds(config.risk_bounds),
        "cost_per_lot": serialize_trade_costs(config.cost_per_lot),
        "stop_freshness_seconds": config.stop_freshness_seconds,
        "max_underlying_age_seconds": config.max_underlying_age_seconds,
        "max_quote_age_seconds": config.max_quote_age_seconds,
        "max_collector_evidence_age_seconds": config.max_collector_evidence_age_seconds,
        "environment": config.environment,
    }


def fingerprint_profile(profile: dict[str, Any]) -> str:
    """Stable hash of the governing risk profile. Never includes secrets."""
    material = {
        "risk_settings": profile.get("risk_settings"),
        "risk_bounds": profile.get("risk_bounds"),
        "cost_per_lot": profile.get("cost_per_lot"),
        "stop_freshness_seconds": profile.get("stop_freshness_seconds"),
        "max_underlying_age_seconds": profile.get("max_underlying_age_seconds"),
        "max_quote_age_seconds": profile.get("max_quote_age_seconds"),
        "max_collector_evidence_age_seconds": profile.get("max_collector_evidence_age_seconds"),
        "environment": profile.get("environment"),
        "risk_profile_id": profile.get("risk_profile_id"),
        "risk_profile_approved_at": profile.get("risk_profile_approved_at"),
    }
    blob = json.dumps(material, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def assign_profile_identity(profile: dict[str, Any], *, approved_at: datetime | None = None) -> dict[str, Any]:
    """Return a copy with profile id + approved_at. Does not invent monetary values."""
    out = dict(profile)
    when = approved_at or datetime.now(timezone.utc)
    if when.tzinfo is None:
        raise RiskProfileError("approved_at_timezone_required")
    out["risk_profile_approved_at"] = when.isoformat()
    # Temporary id seed from content without id/timestamp, then finalize.
    seed = {k: v for k, v in out.items() if k not in ("risk_profile_id", "risk_profile_approved_at")}
    digest = hashlib.sha256(
        json.dumps(seed, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()[:16]
    out["risk_profile_id"] = f"risk-{digest}"
    return out


def validate_profile_dict(profile: dict[str, Any]) -> tuple[DeskConfig, list[str]]:
    """Parse and validate. Returns (config, errors). errors empty means usable for activation."""
    errors: list[str] = []
    try:
        settings = parse_risk_settings(profile.get("risk_settings"))
        bounds = parse_risk_bounds(profile.get("risk_bounds"))
        costs = parse_trade_costs(profile.get("cost_per_lot"))
    except RiskProfileError as error:
        return DeskConfig(environment=str(profile.get("environment") or "UNSPECIFIED")), [str(error)]

    ok, code, detail = sz.validate_settings(settings, bounds)
    if not ok:
        errors.append(f"{code}:{detail}")

    def _pos_int(name: str) -> int | None:
        raw = profile.get(name)
        if raw is None:
            errors.append(f"{name}_missing")
            return None
        try:
            value = _int(raw, name)
        except RiskProfileError as error:
            errors.append(str(error))
            return None
        if value <= 0:
            errors.append(f"{name}_invalid")
            return None
        return value

    stop_fresh = _pos_int("stop_freshness_seconds")
    max_und = _pos_int("max_underlying_age_seconds")
    max_quote = _pos_int("max_quote_age_seconds")
    max_coll = _pos_int("max_collector_evidence_age_seconds")
    env = str(profile.get("environment") or "").strip().upper()
    if env != "PAPER_LIVE_DATA":
        errors.append("environment_must_be_PAPER_LIVE_DATA")

    config = DeskConfig(
        stop_freshness_seconds=stop_fresh,
        risk_settings=settings,
        risk_bounds=bounds,
        cost_per_lot=costs,
        max_underlying_age_seconds=max_und,
        max_quote_age_seconds=max_quote,
        max_collector_evidence_age_seconds=max_coll,
        environment=env or "UNSPECIFIED",
    )
    if not config.is_complete():
        errors.append("desk_config_incomplete:" + ",".join(config.missing_owner_parameters()))
    return config, errors


def build_admission_risk_snapshot(
    *,
    settings: RiskSettings,
    bounds: RiskSettingBounds,
    cost_per_lot: TradeCosts,
    decision: SizingDecision,
    risk_profile_id: str | None,
    risk_profile_approved_at: str | None,
) -> dict[str, Any]:
    """Immutable snapshot frozen at admission. Rejects incomplete inputs."""
    if not decision.approved:
        raise RiskProfileError("snapshot_requires_approved_sizing_decision")
    return {
        "risk_settings": serialize_risk_settings(settings),
        "risk_bounds": serialize_risk_bounds(bounds),
        "cost_per_lot": serialize_trade_costs(cost_per_lot),
        "risk_profile_id": risk_profile_id,
        "risk_profile_approved_at": risk_profile_approved_at,
        "worst_case_total_loss": None
        if decision.worst_case_total_loss is None
        else str(decision.worst_case_total_loss),
        "per_lot_worst_loss": None
        if decision.per_lot_worst_loss is None
        else str(decision.per_lot_worst_loss),
        "exposure": None if decision.exposure is None else str(decision.exposure),
        "lots": decision.lots,
        "quantity": decision.quantity,
        "sizing_reason_code": decision.reason_code,
    }
