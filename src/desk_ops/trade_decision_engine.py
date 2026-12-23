"""Deterministic NIFTY Trade Decision Engine v1 (index-based, NFO-deferred).

Builds on live_nifty_intelligence and owner-approved DeskConfig risk settings.
Separates underlying market qualification from deterministic risk approval and
never fabricates options contracts, premiums, or execution permission.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Callable
from zoneinfo import ZoneInfo

from src.desk_ops.config import DeskConfig
from src.desk_ops.nifty_intelligence import (
    NiftyIntelligenceReport,
    evaluate_live_nifty_intelligence,
)
from src.desk_ops.owner_inputs import OwnerInputError, load_desk_config_json
from src.desk_ops.risk_profile import RiskProfileError, validate_profile_dict

IST = ZoneInfo("Asia/Kolkata")

DECISION_WAIT = "WAIT"
DECISION_QUALIFIED = "QUALIFIED"
DECISION_REJECTED = "REJECTED"
DECISION_DATA_UNAVAILABLE = "DATA_UNAVAILABLE"

# Bounded volatility guard: reject 5m bars with extreme >0.50% average bar range spike.
MAX_INDEX_VOLATILITY_PCT = Decimal("0.50")
MIN_CONFIRMATION_STRENGTH = Decimal("0.60")


@dataclass(frozen=True)
class RiskEvaluationResult:
    """Separate deterministic risk-engine assessment (read-only)."""

    status: str  # "APPROVED" | "REJECTED" | "UNAVAILABLE"
    profile_id: str
    passed_checks: tuple[str, ...]
    failed_checks: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class TradeDecisionRecord:
    """Auditable deterministic trade decision record."""

    decision_id: str
    evaluated_at: str
    candle_timestamp_1m: str
    candle_timestamp_5m: str
    market_bias: str
    regime: str
    setup_classification: str
    confirmation_status: str
    passed_conditions: tuple[str, ...]
    failed_conditions: tuple[str, ...]
    invalidation_conditions: tuple[str, ...]
    risk_status: str
    risk_summary: str
    final_decision: str
    explanation: str
    executable_options_ready: bool = False
    strategy_id: str = "nifty_index_decision_v1"
    strategy_version: str = "1.0.0"
    strategy_version_id: str | None = None
    config_fingerprint: str | None = None


def _dec_or_none(raw: str) -> Decimal | None:
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None


def evaluate_risk_constraints(
    *,
    desk_config: DeskConfig | None = None,
    desk_config_path: Path | None = None,
    trades_today: int = 0,
    open_positions: int = 0,
    daily_loss: Decimal = Decimal("0"),
    current_exposure: Decimal = Decimal("0"),
) -> RiskEvaluationResult:
    """Evaluate owner-approved risk constraints without modifying configuration."""
    cfg = desk_config
    owner_approved_flag = bool(getattr(cfg, "owner_approved", True)) if cfg is not None else False
    if cfg is None and desk_config_path is not None:
        if not desk_config_path.exists():
            return RiskEvaluationResult(
                status="REJECTED",
                profile_id="MISSING",
                passed_checks=(),
                failed_checks=(f"desk_config_missing:{desk_config_path}",),
                summary="Owner-approved desk_config.json not found.",
            )
        try:
            raw = json.loads(desk_config_path.read_text(encoding="utf-8"))
            owner_approved_flag = bool(raw.get("owner_approved", False))
            cfg, errs = validate_profile_dict(raw)
            if errs:
                return RiskEvaluationResult(
                    status="REJECTED",
                    profile_id=str(raw.get("risk_profile_id") or "INVALID"),
                    passed_checks=(),
                    failed_checks=tuple(errs),
                    summary=f"Risk profile validation failed: {'; '.join(errs)}",
                )
        except (OSError, json.JSONDecodeError, OwnerInputError, RiskProfileError) as exc:
            return RiskEvaluationResult(
                status="REJECTED",
                profile_id="ERROR",
                passed_checks=(),
                failed_checks=(f"{type(exc).__name__}: {exc}",),
                summary=f"Unable to load risk config: {exc}",
            )

    if cfg is None:
        return RiskEvaluationResult(
            status="REJECTED",
            profile_id="UNCONFIGURED",
            passed_checks=(),
            failed_checks=("desk_config_not_provided",),
            summary="No owner-approved risk configuration available.",
        )

    passed: list[str] = []
    failed: list[str] = []
    s = cfg.risk_settings

    if owner_approved_flag:
        passed.append("owner_approved=True")
    else:
        failed.append("owner_approved=False")

    if trades_today < s.max_trades_per_day:
        passed.append(f"trades_today({trades_today}) < max_trades_per_day({s.max_trades_per_day})")
    else:
        failed.append(f"max_trades_per_day_reached({trades_today}/{s.max_trades_per_day})")

    if open_positions < s.max_open_positions:
        passed.append(f"open_positions({open_positions}) < max_open_positions({s.max_open_positions})")
    else:
        failed.append(f"max_open_positions_reached({open_positions}/{s.max_open_positions})")

    if daily_loss < s.daily_loss_ceiling:
        passed.append(f"daily_loss({daily_loss}) < daily_loss_ceiling({s.daily_loss_ceiling})")
    else:
        failed.append(f"daily_loss_ceiling_reached({daily_loss}/{s.daily_loss_ceiling})")

    if current_exposure < s.max_exposure:
        passed.append(f"exposure({current_exposure}) < max_exposure({s.max_exposure})")
    else:
        failed.append(f"max_exposure_reached({current_exposure}/{s.max_exposure})")

    status = "APPROVED" if not failed else "REJECTED"
    summary = (
        f"Risk Budget Check: PASSED (per_trade={s.per_trade_risk}, daily_cap={s.daily_loss_ceiling}, "
        f"max_trades={s.max_trades_per_day}, max_exp={s.max_exposure})"
    )
    if failed:
        summary = f"Risk Budget Check: FAILED: {'; '.join(failed)}"

    return RiskEvaluationResult(
        status=status,
        profile_id=str(cfg.risk_profile_id or "OWNER_APPROVED"),
        passed_checks=tuple(passed),
        failed_checks=tuple(failed),
        summary=summary,
    )


def evaluate_trade_decision(
    intel: NiftyIntelligenceReport,
    *,
    risk: RiskEvaluationResult,
    now: datetime | None = None,
) -> TradeDecisionRecord:
    """Deterministically classify NIFTY index setup and combine with risk evaluation."""
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    passed: list[str] = []
    failed: list[str] = []
    invalidations: list[str] = []

    regime = f"TREND:{intel.trend}|MOM:{intel.momentum}|VOL:{intel.volatility_pct}%"

    # 1. Data availability & freshness gate
    if not intel.available or intel.quality == "UNAVAILABLE":
        failed.append("required_5m_index_data_unavailable")
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup="NONE",
            confirmation="UNAVAILABLE",
            passed=passed,
            failed=failed,
            invalidations=("await_valid_completed_candles",),
            risk=risk,
            final_decision=DECISION_DATA_UNAVAILABLE,
            explanation=f"DATA_UNAVAILABLE: {intel.rejection_reason or intel.error or 'Required NIFTY candles unavailable.'}",
        )

    if intel.quality != "OK":
        failed.append(f"underlying_quality={intel.quality}")
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup="INVALID_DATA",
            confirmation="FAILED",
            passed=passed,
            failed=failed,
            invalidations=("data_quality_invalid",),
            risk=risk,
            final_decision=DECISION_REJECTED,
            explanation=f"REJECTED: Underlying quality is {intel.quality} ({intel.rejection_reason}).",
        )
    passed.append("underlying_quality=OK")

    if intel.freshness_5m != "FRESH":
        failed.append(f"5m_candle_freshness={intel.freshness_5m}")
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup=f"STALE_{intel.bias}",
            confirmation="FAILED",
            passed=passed,
            failed=failed,
            invalidations=("stale_5m_candles",),
            risk=risk,
            final_decision=DECISION_REJECTED,
            explanation=f"REJECTED: 5m candle data is {intel.freshness_5m}; fresh completed candles required.",
        )
    passed.append("5m_candle_freshness=FRESH")

    # 2. Volatility bound check
    vol = _dec_or_none(intel.volatility_pct)
    if vol is None:
        failed.append("volatility_unavailable")
    elif vol <= MAX_INDEX_VOLATILITY_PCT:
        passed.append(f"volatility_pct({vol}) <= {MAX_INDEX_VOLATILITY_PCT}")
    else:
        failed.append(f"volatility_spike({vol}% > {MAX_INDEX_VOLATILITY_PCT}%)")

    # 3. Setup classification & directional confirmation
    strength = _dec_or_none(intel.strength) or Decimal("0")
    close_val = _dec_or_none(intel.last_close)
    supp_val = _dec_or_none(intel.support)
    res_val = _dec_or_none(intel.resistance)

    if intel.bias == "BULLISH":
        setup = "BULLISH_MOMENTUM_SETUP"
        invalidations.append(f"close < support({intel.support})")
        invalidations.append("trend or momentum flips BEARISH")
        if intel.trend == "BULLISH" and intel.momentum == "BULLISH":
            passed.append("trend_and_momentum_bullish_aligned")
        else:
            failed.append(f"partial_alignment(trend={intel.trend},momentum={intel.momentum})")
        if strength >= MIN_CONFIRMATION_STRENGTH:
            passed.append(f"strength({strength}) >= {MIN_CONFIRMATION_STRENGTH}")
        else:
            failed.append(f"strength_below_threshold({strength} < {MIN_CONFIRMATION_STRENGTH})")
        if close_val is not None and supp_val is not None and close_val < supp_val:
            failed.append(f"invalidated_below_support({close_val} < {supp_val})")
    elif intel.bias == "BEARISH":
        setup = "BEARISH_MOMENTUM_SETUP"
        invalidations.append(f"close > resistance({intel.resistance})")
        invalidations.append("trend or momentum flips BULLISH")
        if intel.trend == "BEARISH" and intel.momentum == "BEARISH":
            passed.append("trend_and_momentum_bearish_aligned")
        else:
            failed.append(f"partial_alignment(trend={intel.trend},momentum={intel.momentum})")
        if strength >= MIN_CONFIRMATION_STRENGTH:
            passed.append(f"strength({strength}) >= {MIN_CONFIRMATION_STRENGTH}")
        else:
            failed.append(f"strength_below_threshold({strength} < {MIN_CONFIRMATION_STRENGTH})")
        if close_val is not None and res_val is not None and close_val > res_val:
            failed.append(f"invalidated_above_resistance({close_val} > {res_val})")
    else:
        setup = "NEUTRAL_NO_TRADE"
        invalidations.append("await directional breakout above resistance or below support")
        failed.append(f"no_directional_bias(bias={intel.bias})")
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup=setup,
            confirmation="NO_DIRECTIONAL_SETUP",
            passed=passed,
            failed=failed,
            invalidations=invalidations,
            risk=risk,
            final_decision=DECISION_WAIT,
            explanation=(
                f"WAIT: Market bias is {intel.bias} (trend={intel.trend}, momentum={intel.momentum}); "
                f"no directional NIFTY setup qualifies. {risk.summary}."
            ),
        )

    # Check 1m freshness as secondary confirmation
    if intel.freshness_1m == "FRESH":
        passed.append("1m_candle_freshness=FRESH")
    else:
        failed.append(f"1m_candle_freshness={intel.freshness_1m}")

    # Hard invalidation or volatility spike -> REJECTED
    hard_fail = any(
        f.startswith(("volatility_spike", "invalidated_")) for f in failed
    )
    if hard_fail:
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup=setup,
            confirmation="INVALIDATED",
            passed=passed,
            failed=failed,
            invalidations=invalidations,
            risk=risk,
            final_decision=DECISION_REJECTED,
            explanation=f"REJECTED: {setup} failed hard condition(s): {', '.join(failed)}.",
        )

    # Soft confirmation missing -> WAIT
    if failed:
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup=setup,
            confirmation="PENDING_CONFIRMATION",
            passed=passed,
            failed=failed,
            invalidations=invalidations,
            risk=risk,
            final_decision=DECISION_WAIT,
            explanation=(
                f"WAIT: {setup} awaiting confirmation ({', '.join(failed)}). "
                f"Risk={risk.status}."
            ),
        )

    # Risk rejection never bypassed
    if risk.status != "APPROVED":
        failed.append(f"risk_rejected:{';'.join(risk.failed_checks)}")
        return _build_record(
            now_ist=now_ist,
            intel=intel,
            regime=regime,
            setup=setup,
            confirmation="CONFIRMED_MARKET_ONLY",
            passed=passed,
            failed=failed,
            invalidations=invalidations,
            risk=risk,
            final_decision=DECISION_REJECTED,
            explanation=(
                f"REJECTED BY RISK: {setup} qualified on index data, but {risk.summary}."
            ),
        )

    return _build_record(
        now_ist=now_ist,
        intel=intel,
        regime=regime,
        setup=setup,
        confirmation="CONFIRMED",
        passed=passed,
        failed=(),
        invalidations=invalidations,
        risk=risk,
        final_decision=DECISION_QUALIFIED,
        explanation=(
            f"QUALIFIED (Index Only): {setup} confirmed (bias={intel.bias}, strength={intel.strength}, "
            f"vol={intel.volatility_pct}%) and {risk.summary}. NFO unavailable — no options order permitted."
        ),
    )


def _build_record(
    *,
    now_ist: datetime,
    intel: NiftyIntelligenceReport,
    regime: str,
    setup: str,
    confirmation: str,
    passed: list[str],
    failed: list[str] | tuple[str, ...],
    invalidations: list[str] | tuple[str, ...],
    risk: RiskEvaluationResult,
    final_decision: str,
    explanation: str,
) -> TradeDecisionRecord:
    fp_src = json.dumps(
        {
            "c5": intel.last_5m_at,
            "c1": intel.last_1m_at,
            "bias": intel.bias,
            "setup": setup,
            "decision": final_decision,
            "risk": risk.status,
            "failed": list(failed),
        },
        sort_keys=True,
    )
    dec_id = "dec-" + hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:12]
    return TradeDecisionRecord(
        decision_id=dec_id,
        evaluated_at=now_ist.isoformat(),
        candle_timestamp_1m=intel.last_1m_at,
        candle_timestamp_5m=intel.last_5m_at,
        market_bias=intel.bias,
        regime=regime,
        setup_classification=setup,
        confirmation_status=confirmation,
        passed_conditions=tuple(passed),
        failed_conditions=tuple(failed),
        invalidation_conditions=tuple(invalidations),
        risk_status=risk.status,
        risk_summary=risk.summary,
        final_decision=final_decision,
        explanation=explanation,
        executable_options_ready=False,
    )


def _ensure_decisions_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nifty_trade_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            decision_id TEXT NOT NULL UNIQUE,
            evaluated_at TEXT NOT NULL,
            candle_timestamp_1m TEXT NOT NULL,
            candle_timestamp_5m TEXT NOT NULL,
            market_bias TEXT NOT NULL,
            regime TEXT NOT NULL,
            setup_classification TEXT NOT NULL,
            confirmation_status TEXT NOT NULL,
            passed_conditions_json TEXT NOT NULL,
            failed_conditions_json TEXT NOT NULL,
            invalidation_conditions_json TEXT NOT NULL,
            risk_status TEXT NOT NULL,
            risk_summary TEXT NOT NULL,
            final_decision TEXT NOT NULL,
            explanation TEXT NOT NULL
        )
        """
    )
    conn.commit()


def record_trade_decision(journal_path: Path | None, rec: TradeDecisionRecord) -> bool:
    """Persist decision auditable record; deduplicated by deterministic decision_id."""
    if journal_path is None:
        return False
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(journal_path))) as conn:
        _ensure_decisions_schema(conn)
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO nifty_trade_decisions (
                decision_id, evaluated_at, candle_timestamp_1m, candle_timestamp_5m,
                market_bias, regime, setup_classification, confirmation_status,
                passed_conditions_json, failed_conditions_json, invalidation_conditions_json,
                risk_status, risk_summary, final_decision, explanation
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.decision_id,
                rec.evaluated_at,
                rec.candle_timestamp_1m,
                rec.candle_timestamp_5m,
                rec.market_bias,
                rec.regime,
                rec.setup_classification,
                rec.confirmation_status,
                json.dumps(list(rec.passed_conditions)),
                json.dumps(list(rec.failed_conditions)),
                json.dumps(list(rec.invalidation_conditions)),
                rec.risk_status,
                rec.risk_summary,
                rec.final_decision,
                rec.explanation,
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def list_trade_decisions(
    journal_path: Path | None, *, limit: int = 25
) -> tuple[TradeDecisionRecord, ...]:
    """Read persisted trade decisions in reverse chronological order."""
    if journal_path is None or not journal_path.exists():
        return ()
    with closing(sqlite3.connect(str(journal_path))) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "nifty_trade_decisions" not in tables:
            return ()
        rows = conn.execute(
            """
            SELECT decision_id, evaluated_at, candle_timestamp_1m, candle_timestamp_5m,
                   market_bias, regime, setup_classification, confirmation_status,
                   passed_conditions_json, failed_conditions_json, invalidation_conditions_json,
                   risk_status, risk_summary, final_decision, explanation
            FROM nifty_trade_decisions
            ORDER BY id DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
    out: list[TradeDecisionRecord] = []
    for r in rows:
        out.append(
            TradeDecisionRecord(
                decision_id=str(r[0]),
                evaluated_at=str(r[1]),
                candle_timestamp_1m=str(r[2]),
                candle_timestamp_5m=str(r[3]),
                market_bias=str(r[4]),
                regime=str(r[5]),
                setup_classification=str(r[6]),
                confirmation_status=str(r[7]),
                passed_conditions=tuple(json.loads(r[8])),
                failed_conditions=tuple(json.loads(r[9])),
                invalidation_conditions=tuple(json.loads(r[10])),
                risk_status=str(r[11]),
                risk_summary=str(r[12]),
                final_decision=str(r[13]),
                explanation=str(r[14]),
                executable_options_ready=False,
            )
        )
    return tuple(out)


def run_trade_decision_cycle(
    *,
    journal_path: Path | None,
    desk_config_path: Path | None,
    now: datetime | None = None,
    intel: NiftyIntelligenceReport | None = None,
    record: bool = True,
    audit_store: Any | None = None,
    governance_registry: Any | None = None,
    require_approved_for_live: bool = False,
    intel_sink: Callable[[NiftyIntelligenceReport], None] | None = None,
) -> tuple[TradeDecisionRecord, tuple[TradeDecisionRecord, ...]]:
    """Run intelligence + risk evaluation + decision classification + persistence."""
    from dataclasses import replace as _dc_replace
    from src.compliance.audit_trail import AuditTrailStore, default_audit_db_path
    from src.compliance.governance import GovernanceError, compute_config_fingerprint

    now_ist = (now or datetime.now(IST)).astimezone(IST)
    strategy_id = "nifty_index_decision_v1"
    strategy_version = "1.0.0"
    strategy_version_id: str | None = None
    cfg_fp = compute_config_fingerprint(
        {
            "strategy_id": strategy_id,
            "max_volatility_pct": str(MAX_INDEX_VOLATILITY_PCT),
            "min_confirmation_strength": str(MIN_CONFIRMATION_STRENGTH),
        }
    )

    if governance_registry is not None:
        versions = governance_registry.list_versions(strategy_id=strategy_id)
        deployed = [v for v in versions if v.deployment_status == "DEPLOYED"]
        if require_approved_for_live:
            if not deployed:
                raise GovernanceError(f"no_approved_deployed_version_for:{strategy_id}")
            active = governance_registry.assert_live_eligible(deployed[-1].version_id)
            strategy_version = active.strategy_version
            strategy_version_id = active.version_id
            cfg_fp = active.config_fingerprint
        elif deployed:
            active = deployed[-1]
            strategy_version = active.strategy_version
            strategy_version_id = active.version_id
            cfg_fp = active.config_fingerprint

    rep = intel or evaluate_live_nifty_intelligence(
        journal_path=journal_path,
        now=now_ist,
        record_history=record,
    )
    if intel_sink is not None:
        intel_sink(rep)
    risk = evaluate_risk_constraints(desk_config_path=desk_config_path)
    dec = _dc_replace(
        evaluate_trade_decision(rep, risk=risk, now=now_ist),
        strategy_id=strategy_id,
        strategy_version=strategy_version,
        strategy_version_id=strategy_version_id,
        config_fingerprint=cfg_fp,
    )
    if record:
        inserted = record_trade_decision(journal_path, dec)
        if inserted:
            store = audit_store
            if store is None and journal_path is not None:
                store = AuditTrailStore(default_audit_db_path(journal_path))
            if store is not None:
                store.append_event(
                    event_type="DECISION_GENERATED",
                    source="trade_decision_engine",
                    actor="SYSTEM",
                    correlation_id=dec.decision_id,
                    occurred_at=now_ist,
                    payload={
                        "decision_id": dec.decision_id,
                        "strategy_id": dec.strategy_id,
                        "strategy_version": dec.strategy_version,
                        "strategy_version_id": dec.strategy_version_id,
                        "config_fingerprint": dec.config_fingerprint,
                        "candle_timestamp_1m": dec.candle_timestamp_1m,
                        "candle_timestamp_5m": dec.candle_timestamp_5m,
                        "setup_classification": dec.setup_classification,
                    },
                )
                store.append_event(
                    event_type="RISK_DECISION",
                    source="trade_decision_engine",
                    actor="SYSTEM",
                    correlation_id=dec.decision_id,
                    occurred_at=now_ist,
                    payload={
                        "risk_status": dec.risk_status,
                        "risk_summary": dec.risk_summary,
                        "profile_id": risk.profile_id,
                    },
                )
                store.append_event(
                    event_type="DECISION_ACCEPTED_OR_REJECTED",
                    source="trade_decision_engine",
                    actor="SYSTEM",
                    correlation_id=dec.decision_id,
                    occurred_at=now_ist,
                    payload={
                        "final_decision": dec.final_decision,
                        "explanation": dec.explanation,
                    },
                )
    history = list_trade_decisions(journal_path, limit=25)
    return dec, history
