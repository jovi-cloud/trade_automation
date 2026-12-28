"""Load non-secret owner inputs for live-data PAPER (M16.3 / M16.4.1).

Loads DeskConfig, ManualStop, TargetInput, and completed underlying bars from
JSON files. Never reads `.env`, Kite session files, tokens, or API keys.

Refuses synthetic candles, known template placeholders, unsupported bar sources,
and future bar/stop timestamps. Syntactic completeness alone is never enough for
operational readiness.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from src.desk_ops.config import DeskConfig
from src.desk_ops.live_paper_runtime import ENV_PAPER_LIVE_DATA, validate_paper_live_config
from src.desk_ops.risk_profile import (
    RiskProfileError,
    assign_profile_identity,
    desk_config_to_profile_dict,
    fingerprint_profile,
    validate_profile_dict,
)
from src.integrations.kite.candle_builder import KITE_WEBSOCKET_SOURCE
from src.integrations.kite.historical import KITE_HISTORICAL_SOURCE
from src.market_data.models import VOLUME_AVAILABLE, MarketBar
from src.operational_risk import option_sizing as sz
from src.options_paper.service import ManualStop, TargetInput
from src.risk.config import TradeCosts

FORBIDDEN_BAR_SOURCES = frozenset({"synthetic", "SYNTHETIC", "synthetic_test", "SYNTHETIC_TEST"})

# Genuine underlying sources already produced by project components.
SUPPORTED_LIVE_BAR_SOURCES = frozenset({KITE_HISTORICAL_SOURCE, KITE_WEBSOCKET_SOURCE})

# Minimum bars for offline operational readiness (matches DeskRuntime.evaluate default count).
MIN_OPERATIONAL_COMPLETED_BARS = 12

_PLACEHOLDER_FRAGMENTS = (
    "REPLACE_WITH_",
    "TEMPLATE ONLY",
    "TEMPLATE_ONLY",
    "PLACEHOLDER",
    "NOT_OPERATIONAL",
)


class OwnerInputError(ValueError):
    """Fail-closed owner input load error with an explicit reason."""


def _dec(value: Any, name: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise OwnerInputError(f"{name}_invalid") from error


def _int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        try:
            value = int(value)
        except (TypeError, ValueError) as error:
            raise OwnerInputError(f"{name}_invalid") from error
    return value


def _parse_dt(value: Any, name: str) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise OwnerInputError(f"{name}_timezone_required")
        return value
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError) as error:
        raise OwnerInputError(f"{name}_invalid_timestamp") from error
    if parsed.tzinfo is None:
        raise OwnerInputError(f"{name}_timezone_required")
    return parsed


def _load_json(path: Path) -> Any:
    if not path.is_file():
        raise OwnerInputError(f"file_missing:{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise OwnerInputError(f"json_invalid:{path.name}") from error


def _bounds_pair(raw: Any, name: str, *, kind: str) -> tuple[Any, Any]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise OwnerInputError(f"{name}_bounds_invalid")
    if kind == "decimal":
        return _dec(raw[0], f"{name}_min"), _dec(raw[1], f"{name}_max")
    return _int(raw[0], f"{name}_min"), _int(raw[1], f"{name}_max")


def _looks_like_placeholder(text: str) -> bool:
    upper = text.upper()
    return any(fragment in upper for fragment in _PLACEHOLDER_FRAGMENTS)


def reject_placeholder_string(value: Any, name: str) -> str:
    """Return stripped string or raise if value is a known template placeholder."""
    text = str(value or "").strip()
    if not text:
        raise OwnerInputError(f"{name}_missing")
    if _looks_like_placeholder(text):
        raise OwnerInputError(f"{name}_placeholder_forbidden:{text}")
    return text


def assert_not_template_documentation(payload: dict[str, Any], *, kind: str) -> None:
    """Refuse files still carrying the TEMPLATE ONLY documentation marker."""
    doc = payload.get("_documentation")
    if doc is None:
        return
    if _looks_like_placeholder(str(doc)):
        raise OwnerInputError(
            f"{kind}_still_marked_template_only: remove TEMPLATE ONLY documentation "
            "after replacing every placeholder with owner-supplied operational values"
        )


def _require_aware_now(now: datetime | None) -> datetime:
    if now is None:
        now = datetime.now().astimezone()
    if now.tzinfo is None:
        raise OwnerInputError("validation_clock_timezone_required")
    return now


def load_desk_config_payload(path: str | Path) -> dict[str, Any]:
    """Load raw desk_config JSON object for editing. Does not activate incomplete configs."""
    payload = _load_json(Path(path))
    if not isinstance(payload, dict):
        raise OwnerInputError("desk_config_must_be_object")
    return payload


def load_desk_config_json(path: str | Path) -> DeskConfig:
    """Load complete PAPER_LIVE_DATA DeskConfig from a non-secret JSON file.

    Structural completeness is not enough: the file must not still be marked as a
    template, and ``owner_approved`` must be explicitly true after the owner has
    replaced illustrative template limits with approved operational values.
    """
    payload = load_desk_config_payload(path)
    assert_not_template_documentation(payload, kind="desk_config")
    if payload.get("owner_approved") is not True:
        raise OwnerInputError(
            "desk_config_owner_approved_required: set owner_approved=true only after "
            "the owner replaces template limits with approved PAPER_LIVE_DATA values"
        )
    config, errors = validate_profile_dict(payload)
    if errors:
        raise OwnerInputError("desk_config_invalid:" + ";".join(errors))
    try:
        validate_paper_live_config(config)
    except Exception as error:  # noqa: BLE001
        raise OwnerInputError(str(error)) from error
    from dataclasses import replace

    return replace(
        config,
        risk_profile_id=None if payload.get("risk_profile_id") is None else str(payload.get("risk_profile_id")),
        risk_profile_approved_at=(
            None
            if payload.get("risk_profile_approved_at") is None
            else str(payload.get("risk_profile_approved_at"))
        ),
        owner_approved=True,
    )


def load_active_risk_profile(path: str | Path) -> dict[str, Any]:
    """Return the active serializable risk profile (requires approved complete config)."""
    config = load_desk_config_json(path)
    payload = load_desk_config_payload(path)
    profile = desk_config_to_profile_dict(config)
    profile["owner_approved"] = True
    profile["risk_profile_id"] = payload.get("risk_profile_id")
    profile["risk_profile_approved_at"] = payload.get("risk_profile_approved_at")
    profile["fingerprint"] = fingerprint_profile(profile)
    profile["complete"] = True
    profile["active"] = True
    profile["validation_errors"] = []
    return profile


def save_desk_config_json(
    path: str | Path,
    profile: dict[str, Any],
    *,
    activate: bool = True,
    approved_at: datetime | None = None,
) -> dict[str, Any]:
    """Atomically persist a complete validated risk profile. No monetary defaults.

    When ``activate`` is true, ``owner_approved`` is set true only after validation
    succeeds. Incomplete profiles are refused and not written.
    """
    if not isinstance(profile, dict):
        raise OwnerInputError("desk_config_must_be_object")
    # Strip documentation markers that would block reload.
    cleaned = {k: v for k, v in profile.items() if k != "_documentation"}
    cleaned["environment"] = str(cleaned.get("environment") or ENV_PAPER_LIVE_DATA).strip().upper()
    config, errors = validate_profile_dict(cleaned)
    if errors:
        raise OwnerInputError("desk_config_save_refused:" + ";".join(errors))
    try:
        validate_paper_live_config(config)
    except Exception as error:  # noqa: BLE001
        raise OwnerInputError(str(error)) from error
    if not activate:
        raise OwnerInputError("desk_config_save_requires_activate: incomplete activation refused")

    identified = assign_profile_identity(
        {
            **desk_config_to_profile_dict(config),
            "environment": ENV_PAPER_LIVE_DATA,
        },
        approved_at=approved_at,
    )
    payload = {
        "owner_approved": True,
        "environment": ENV_PAPER_LIVE_DATA,
        "stop_freshness_seconds": config.stop_freshness_seconds,
        "max_underlying_age_seconds": config.max_underlying_age_seconds,
        "max_quote_age_seconds": config.max_quote_age_seconds,
        "max_collector_evidence_age_seconds": config.max_collector_evidence_age_seconds,
        "risk_settings": identified["risk_settings"],
        "risk_bounds": identified["risk_bounds"],
        "cost_per_lot": identified["cost_per_lot"],
        "risk_profile_id": identified["risk_profile_id"],
        "risk_profile_approved_at": identified["risk_profile_approved_at"],
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix="desk_config_", suffix=".json", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.remove(tmp_name)
            except OSError:
                pass
    payload["fingerprint"] = fingerprint_profile(
        {
            **payload,
            "owner_approved": True,
        }
    )
    payload["complete"] = True
    payload["active"] = True
    payload["validation_errors"] = []
    return payload


def load_manual_stop_json(path: str | Path, *, now: datetime | None = None) -> ManualStop:
    """Load contract-matched ManualStop from non-secret JSON.

    Rejects template placeholders and future ``set_at`` timestamps. Entry-vs-stop
    premium comparison remains admit-time only (entry is unknown offline).
    """
    payload = _load_json(Path(path))
    if not isinstance(payload, dict):
        raise OwnerInputError("manual_stop_must_be_object")
    assert_not_template_documentation(payload, kind="manual_stop")
    clock = _require_aware_now(now)
    try:
        source = reject_placeholder_string(payload.get("source"), "stop_source")
        contract = reject_placeholder_string(payload.get("contract_symbol"), "contract_symbol")
        set_at = _parse_dt(payload.get("set_at"), "set_at")
        if set_at > clock:
            raise OwnerInputError(
                f"set_at_in_future:{set_at.isoformat()}:stop_timestamp_must_not_be_in_the_future"
            )
        stop = ManualStop(
            _dec(payload.get("stop_premium"), "stop_premium"),
            source,
            set_at,
            contract,
        )
    except OwnerInputError:
        raise
    except Exception as error:  # noqa: BLE001
        raise OwnerInputError(f"manual_stop_invalid:{type(error).__name__}") from error
    if stop.stop_premium is None or stop.source is None or stop.set_at is None or stop.contract_symbol is None:
        raise OwnerInputError(
            "manual_stop_incomplete: stop_premium, source, set_at, and contract_symbol are required"
        )
    if not stop.stop_premium.is_finite() or stop.stop_premium <= 0:
        raise OwnerInputError("stop_premium_invalid: must be a positive finite premium")
    return stop


def load_target_json(path: str | Path | None) -> TargetInput | None:
    if path is None:
        return None
    payload = _load_json(Path(path))
    if not isinstance(payload, dict):
        raise OwnerInputError("target_must_be_object")
    source_raw = payload.get("source")
    source = None
    if source_raw is not None and str(source_raw).strip():
        source = reject_placeholder_string(source_raw, "target_source")
    return TargetInput(
        _dec(payload.get("target_premium"), "target_premium"),
        source,
    )


def load_completed_bars_json(
    path: str | Path,
    *,
    now: datetime | None = None,
    min_bars: int | None = MIN_OPERATIONAL_COMPLETED_BARS,
) -> list[MarketBar]:
    """Load completed underlying bars for live PAPER.

    Refuses synthetic sources, template placeholders, unsupported sources, future
    open timestamps, incomplete bars, and (by default) fewer than the operational
    minimum bar count. A single placeholder bar never counts as a genuine feed.
    """
    payload = _load_json(Path(path))
    if not isinstance(payload, dict) or "bars" not in payload:
        raise OwnerInputError("completed_bars_must_be_object_with_bars")
    assert_not_template_documentation(payload, kind="completed_bars")
    clock = _require_aware_now(now)
    rows = payload["bars"]
    if not isinstance(rows, list) or not rows:
        raise OwnerInputError("completed_bars_empty")
    bars: list[MarketBar] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise OwnerInputError(f"completed_bar_invalid_row:{index}")
        source = str(row.get("source") or "").strip()
        if not source:
            raise OwnerInputError(f"completed_bar_source_missing:{index}")
        if _looks_like_placeholder(source) or source in FORBIDDEN_BAR_SOURCES or source.lower() == "synthetic":
            raise OwnerInputError(
                f"completed_bar_source_forbidden:{index}:{source}: "
                "live PAPER refuses synthetic, placeholder, or unsupported candle sources"
            )
        if source not in SUPPORTED_LIVE_BAR_SOURCES:
            raise OwnerInputError(
                f"completed_bar_source_unsupported:{index}:{source}: "
                f"supported={sorted(SUPPORTED_LIVE_BAR_SOURCES)}"
            )
        complete = bool(row.get("is_complete", True))
        if not complete:
            raise OwnerInputError(f"completed_bar_incomplete:{index}")
        try:
            symbol = reject_placeholder_string(row.get("symbol"), f"bar[{index}].symbol")
            exchange = reject_placeholder_string(row.get("exchange"), f"bar[{index}].exchange")
            timeframe = reject_placeholder_string(row.get("timeframe"), f"bar[{index}].timeframe")
            timestamp = _parse_dt(row.get("timestamp"), f"bar[{index}].timestamp")
            if timestamp > clock:
                raise OwnerInputError(
                    f"completed_bar_timestamp_in_future:{index}:{timestamp.isoformat()}"
                )
            bar = MarketBar(
                symbol=symbol,
                exchange=exchange,
                timeframe=timeframe,
                timestamp=timestamp,
                open=_dec(row.get("open"), f"bar[{index}].open"),
                high=_dec(row.get("high"), f"bar[{index}].high"),
                low=_dec(row.get("low"), f"bar[{index}].low"),
                close=_dec(row.get("close"), f"bar[{index}].close"),
                volume=_int(row.get("volume"), f"bar[{index}].volume"),
                source=source,
                is_complete=True,
                volume_status=str(row.get("volume_status") or VOLUME_AVAILABLE),
            )
        except OwnerInputError:
            raise
        except Exception as error:  # noqa: BLE001
            raise OwnerInputError(
                f"completed_bar_invalid:{index}:{type(error).__name__}"
            ) from error
        bars.append(bar)
    if min_bars is not None and len(bars) < min_bars:
        raise OwnerInputError(
            f"completed_bars_insufficient_for_operations: loaded={len(bars)} "
            f"minimum={min_bars}: a single template or thin bar set is not operational market data"
        )
    return bars


def missing_owner_paths(
    *,
    desk_config: Path | None,
    completed_bars: Path | None,
    manual_stop: Path | None,
    collector_status_log: Path | None,
    require_stop: bool = True,
) -> list[str]:
    """Named missing prerequisites for operator display (no secret paths)."""
    missing: list[str] = []
    if desk_config is None or not Path(desk_config).is_file():
        missing.append("desk_config_json")
    if completed_bars is None or not Path(completed_bars).is_file():
        import os

        if not os.environ.get("NIFTY_OPS_DSN", "").strip():
            missing.append("completed_bars_json")
    if require_stop and (manual_stop is None or not Path(manual_stop).is_file()):
        missing.append("manual_stop_json")
    if collector_status_log is None or not Path(collector_status_log).is_file():
        missing.append("collector_status_log")
    return missing
