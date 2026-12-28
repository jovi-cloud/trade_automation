"""Engine-side live NIFTY data-quality assessment (M8).

Reuses CandleQualityValidator. Approved freshness/spread thresholds are read
from the owner risk profile; this module does not replace those values.
Kite live data is never persisted here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

from src.desk_ops.candle_processing import compare_5m_to_aggregated, inspect_candle_series
from src.market_data.quality_validation import CandleQualityValidator

QUALITY_OK = "OK"
QUALITY_DEGRADED = "DEGRADED"
QUALITY_UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class LiveMarketQualityReport:
    status: str
    provenance_ok: bool
    issues: tuple[str, ...]
    max_quote_age_seconds: int | None
    max_underlying_age_seconds: int | None
    max_collector_evidence_age_seconds: int | None
    max_spread_pct: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "provenance_ok": self.provenance_ok,
            "issues": list(self.issues),
            "max_quote_age_seconds": self.max_quote_age_seconds,
            "max_underlying_age_seconds": self.max_underlying_age_seconds,
            "max_collector_evidence_age_seconds": self.max_collector_evidence_age_seconds,
            "max_spread_pct": self.max_spread_pct,
        }


def load_approved_quality_thresholds(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (Path(__file__).resolve().parents[2] / "config" / "operator" / "desk_config.json")
    import json

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {
            "max_quote_age_seconds": None,
            "max_underlying_age_seconds": None,
            "max_collector_evidence_age_seconds": None,
            "max_spread_pct": None,
        }
    spread = (data.get("risk_settings") or {}).get("max_spread_pct")
    return {
        "max_quote_age_seconds": data.get("max_quote_age_seconds"),
        "max_underlying_age_seconds": data.get("max_underlying_age_seconds"),
        "max_collector_evidence_age_seconds": data.get("max_collector_evidence_age_seconds"),
        "max_spread_pct": None if spread is None else str(spread),
    }


def assess_live_market_quality(
    *,
    bars_1m: Sequence[Any],
    bars_5m: Sequence[Any],
    source: str,
    bar_source: str,
    now: datetime,
    freshness_1m: str,
    freshness_5m: str,
    config_path: Path | None = None,
) -> LiveMarketQualityReport:
    thresholds = load_approved_quality_thresholds(config_path)
    issues: list[str] = []
    provenance_ok = source == "TRANSIENT_KITE_MEMORY" and bar_source in {
        "kite_historical",
        "kite_websocket",
        "UNKNOWN",
        "",
    }
    if source and source not in {"TRANSIENT_KITE_MEMORY", "POSTGRES_NIFTY_OPS"}:
        provenance_ok = False
        issues.append(f"invalid_provenance:{source}")
    if "MOCK" in str(bar_source).upper() or "SYNTHETIC" in str(source).upper():
        provenance_ok = False
        issues.append("mock_or_synthetic_labelled_as_live")
    if not bars_5m:
        return LiveMarketQualityReport(
            status=QUALITY_UNAVAILABLE,
            provenance_ok=provenance_ok,
            issues=tuple(issues + ["5m_bars_unavailable"]),
            **thresholds,
        )
    for series, tf in ((bars_1m, "1m"), (bars_5m, "5m")):
        for issue in inspect_candle_series(series, timeframe=tf):
            issues.append(issue.code)
        try:
            batch = CandleQualityValidator().validate_batch(series, as_of=now)
            if not batch.is_valid:
                issues.append(f"{tf}_quality_invalid")
            if batch.duplicate_timestamps:
                issues.append("duplicate_candle")
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{tf}_quality_error:{type(exc).__name__}")
    for issue in compare_5m_to_aggregated(bars_5m, bars_1m):
        issues.append(issue.code)
    if freshness_5m != "FRESH":
        issues.append(f"stale_underlying:{freshness_5m}")
    if freshness_1m != "FRESH":
        issues.append(f"stale_quote_or_1m:{freshness_1m}")
    status = QUALITY_OK if not issues else QUALITY_DEGRADED
    # Deduplicate while preserving order.
    unique = tuple(dict.fromkeys(issues))
    if unique:
        status = QUALITY_DEGRADED
    return LiveMarketQualityReport(
        status=status,
        provenance_ok=provenance_ok,
        issues=unique,
        **thresholds,
    )


def quote_spread_ok(bid: Decimal | None, ask: Decimal | None, max_spread_pct: str | None) -> tuple[bool, str]:
    if bid is None or ask is None or max_spread_pct is None:
        return False, "spread_unavailable"
    if bid <= 0 or ask <= 0 or ask < bid:
        return False, "spread_invalid"
    mid = (bid + ask) / Decimal("2")
    if mid <= 0:
        return False, "spread_invalid"
    spread_pct = ((ask - bid) / mid) * Decimal("100")
    limit = Decimal(str(max_spread_pct))
    if spread_pct > limit:
        return False, "spread_exceeds_profile"
    return True, "ok"
