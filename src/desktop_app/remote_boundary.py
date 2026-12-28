"""Remote DeskEngineBoundary over local HTTP IPC for QORVEX Group 4.

Connects the desktop UI to an independently running ``PaperEngineService``
without owning the engine's process lifecycle. Read-only journal, analytics,
and collector telemetry continue to use the local read-only adapters; all
engine state queries and lifecycle commands go through the local HTTP service
with explicit timeouts and ``request_id`` deduplication.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.request
import uuid
from zoneinfo import ZoneInfo

from src.execution.gates import REAL_EXECUTION_AVAILABLE, execution_mode, order_mutation_enabled
from src.desk_ops.paper_engine_service import read_running_engine_endpoint
from src.desktop_app.boundary import (
    LocalDeskEngineBoundary,
    feed_contract_fields,
    qualification_view_from_payload,
)
from src.monitoring.feed_admission import assessment_from_mapping
from src.settlement.display import annotate_bar_states

IST = ZoneInfo("Asia/Kolkata")
from src.desktop_app.models import (
    AnalysisHistoryItem,
    CompletedBarItem,
    CompletedBarsSnapshot,
    DATA_SOURCE_LIVE,
    DATA_SOURCE_UNAVAILABLE,
    DashboardSnapshot,
    DeskCommand,
    DeskCommandResult,
    NiftyIntelligenceSnapshot,
    OpenPositionSummary,
    PaperCandidateItem,
    PaperWorkspaceSnapshot,
    PerformanceSnapshot,
    PositionsOrdersSnapshot,
    RiskConfigSnapshot,
    SystemEventItem,
    TradeDecisionSnapshot,
    TradeDecisionView,
    TradeJournalSnapshot,
)

_FORBIDDEN_ORDER_ACTIONS = frozenset(
    {
        "place_order",
        "submit_order",
        "submit_broker_order",
        "modify_order",
        "cancel_order",
        "enable_real_execution",
        "order_mutation",
    }
)


_UNSET: Any = object()


def _canonical_ohlc(raw: Any) -> tuple[float, float, float, float] | None:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        return tuple(float(p) for p in raw)  # type: ignore[return-value]
    except (TypeError, ValueError):
        return None


class RemoteDeskEngineBoundary:
    """``DeskEngineBoundary`` client for an independent ``PaperEngineService``."""

    def __init__(
        self,
        base_url: str,
        *,
        local_boundary: LocalDeskEngineBoundary,
        timeout_seconds: float = 8.0,
        now_fn: Callable[[], datetime] | None = None,
        expected_pid: int | None = None,
        discovery_root: Path | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._local = local_boundary
        self._timeout_seconds = max(0.2, float(timeout_seconds))
        self._now_fn = now_fn or (lambda: datetime.now(tz=IST))
        self._expected_pid = expected_pid
        self._discovery_root = Path(discovery_root) if discovery_root is not None else None
        self._listeners: list[Callable[[DashboardSnapshot], None]] = []
        self._last_health: dict[str, Any] | None = None
        self._last_error: str | None = None
        self._connected: bool = False

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def engine_pid(self) -> int | None:
        if isinstance(self._last_health, dict):
            pid = self._last_health.get("pid")
            if isinstance(pid, int):
                return pid
        return None

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout_override: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        url = f"{self._base_url}{path}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        timeout = timeout_override if timeout_override is not None else self._timeout_seconds
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw) if raw.strip() else {}
                return int(getattr(resp, "status", 200)), data if isinstance(data, dict) else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                parsed = {"message": raw or str(exc)}
            return int(exc.code), parsed if isinstance(parsed, dict) else {"message": str(exc)}

    def _probe_health(self, url: str, expected_pid: int | None) -> tuple[bool, dict[str, Any] | None, str | None]:
        prev_base = self._base_url
        try:
            self._base_url = url.rstrip("/")
            status, data = self._request_json(
                "GET",
                "/api/health",
                # Live read-only account observation can exceed the old 2s probe.
                timeout_override=min(self._timeout_seconds, 8.0),
            )
            if status != 200 or data.get("status") != "OK":
                return False, None, f"HTTP {status}: {data.get('message') or 'unhealthy'}"
            if data.get("service") != "qorvex_paper_engine":
                return False, None, f"unexpected_service:{data.get('service')}"
            if expected_pid is not None and data.get("pid") != expected_pid:
                return False, None, f"stale_endpoint_pid_mismatch:expected={expected_pid},actual={data.get('pid')}"
            return True, data, None
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            return False, None, f"{type(exc).__name__}: {exc}"
        finally:
            self._base_url = prev_base

    def check_health(self) -> dict[str, Any] | None:
        ok, data, err = self._probe_health(self._base_url, self._expected_pid)
        if not ok and self._discovery_root is not None:
            ep = read_running_engine_endpoint(self._discovery_root)
            if isinstance(ep, dict) and ep.get("url"):
                cand_url = str(ep["url"]).strip().rstrip("/")
                cand_pid = ep.get("pid") if isinstance(ep.get("pid"), int) else None
                if cand_url and (cand_url != self._base_url or cand_pid != self._expected_pid):
                    ok2, data2, err2 = self._probe_health(cand_url, cand_pid)
                    if ok2 and data2 is not None:
                        self._base_url = cand_url
                        self._expected_pid = cand_pid
                        ok, data, err = ok2, data2, err2
        if ok and data is not None:
            self._connected = True
            self._last_health = data
            self._last_error = None
            return data
        self._connected = False
        self._last_error = err
        return None

    def _fetch_engine_snapshot(self) -> dict[str, Any] | None:
        health = self.check_health()
        if health is None:
            return None
        try:
            status, data = self._request_json("GET", "/api/snapshot")
            if status == 200 and isinstance(data, dict):
                return data
            self._connected = False
            self._last_error = f"HTTP {status} from /api/snapshot"
            return None
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            self._connected = False
            self._last_error = f"{type(exc).__name__}: {exc}"
            return None

    def read_dashboard(self, *, snap: Any = _UNSET) -> DashboardSnapshot:
        base = self._local.read_dashboard()
        if snap is _UNSET:
            snap = self._fetch_engine_snapshot()
        if snap is None:
            return replace(
                base,
                trading_engine_status="DISCONNECTED (engine unreachable)",
                engine_lifecycle_independent=True,
                engine_status_source=DATA_SOURCE_UNAVAILABLE,
                execution_readiness=None,
                account_observation=None,
                unified_health=None,
            )

        app_state = str(
            snap.get("app_state")
            or (self._last_health or {}).get("app_state")
            or "UNKNOWN"
        )
        pid = self.engine_pid
        engine_status = (
            f"{app_state} (REMOTE PID {pid})" if pid is not None else f"{app_state} (REMOTE)"
        )

        open_positions: list[OpenPositionSummary] = []
        p_open = snap.get("open_position")
        if isinstance(p_open, dict):
            open_positions.append(
                OpenPositionSummary(
                    symbol=str(p_open.get("symbol") or "UNKNOWN"),
                    side=str(p_open.get("option_type") or "LONG"),
                    quantity=int(p_open.get("quantity") or 0),
                    entry_price=str(p_open.get("entry_premium") or "-"),
                    mark_price=str(p_open.get("current_premium") or "-"),
                    unrealized_pnl=str(p_open.get("unrealised_pnl") or "0.00"),
                    data_source=DATA_SOURCE_LIVE,
                )
            )

        pnl = snap.get("pnl") or {}
        trades_today = pnl.get("trades_today") if isinstance(pnl, dict) else None
        realised = pnl.get("realised") if isinstance(pnl, dict) else None
        todays_pnl = str(realised) if realised is not None else base.todays_pnl

        feed_fields: dict[str, str] = {}
        if snap.get("feed_health") is not None:
            # The engine's own feed assessment is authoritative for admission when it reports one.
            feed_fields = feed_contract_fields(assessment_from_mapping(snap.get("feed_health")),
                                               source=DATA_SOURCE_LIVE)

        return replace(
            base,
            trading_engine_status=engine_status,
            engine_lifecycle_independent=True,
            engine_status_source=DATA_SOURCE_LIVE,
            open_positions=tuple(open_positions),
            positions_source=DATA_SOURCE_LIVE,
            todays_trade_count=trades_today,
            todays_pnl=todays_pnl,
            pnl_source=DATA_SOURCE_LIVE,
            execution_readiness=(
                dict(self._last_health.get("execution_readiness"))
                if isinstance(self._last_health, dict) and isinstance(self._last_health.get("execution_readiness"), dict)
                else None
            ),
            account_observation=(
                dict(self._last_health.get("account_observation"))
                if isinstance(self._last_health, dict) and isinstance(self._last_health.get("account_observation"), dict)
                else None
            ),
            unified_health=(
                dict(self._last_health.get("unified_health"))
                if isinstance(self._last_health, dict) and isinstance(self._last_health.get("unified_health"), dict)
                else None
            ),
            m9_execution=(
                dict(self._last_health.get("m9_execution"))
                if isinstance(self._last_health, dict) and isinstance(self._last_health.get("m9_execution"), dict)
                else None
            ),
            m10_readiness=(
                dict(self._last_health.get("m10_readiness"))
                if isinstance(self._last_health, dict) and isinstance(self._last_health.get("m10_readiness"), dict)
                else None
            ),
            m11_execution=(
                dict(self._last_health.get("m11_execution"))
                if isinstance(self._last_health, dict) and isinstance(self._last_health.get("m11_execution"), dict)
                else None
            ),
            **feed_fields,
        )

    def read_paper_workspace(
        self,
        *,
        dash: DashboardSnapshot | None = None,
        risk_cfg: RiskConfigSnapshot | None = None,
        snap: Any = _UNSET,
    ) -> PaperWorkspaceSnapshot:
        now = self._now_fn()
        if dash is None:
            if snap is _UNSET:
                snap = self._fetch_engine_snapshot()
            dash = self.read_dashboard(snap=snap)
        if risk_cfg is None:
            risk_cfg = self.read_risk_config()
        per_trade = str(risk_cfg.settings.get("per_trade_risk", "UNKNOWN"))
        daily_loss = str(risk_cfg.settings.get("daily_loss_ceiling", "UNKNOWN"))
        max_exp = str(risk_cfg.settings.get("max_exposure", "UNKNOWN"))

        if snap is _UNSET:
            snap = self._fetch_engine_snapshot()
        if snap is None:
            return PaperWorkspaceSnapshot(
                refreshed_at=now,
                paper_available=False,
                data_source=DATA_SOURCE_UNAVAILABLE,
                nifty_spot=dash.nifty_spot,
                market_timestamp=dash.last_tick_at,
                underlying_state=dash.market_data_connection,
                options_market_allowed=None,
                options_market_reason=f"DISCONNECTED ({self._last_error or 'engine unreachable'})",
                feed_overall_state=dash.feed_overall_state,
                lifecycle_phase="DISCONNECTED",
                evaluation_status="NOT AVAILABLE",
                sentiment_bias="NOT AVAILABLE",
                candidate_symbol="NOT AVAILABLE",
                entry_rationale="Independent PAPER engine service is unreachable.",
                signal_timestamp="NOT AVAILABLE",
                candidates=(),
                risk_decision="NOT AVAILABLE",
                risk_reason=self._last_error or "Engine unreachable",
                risk_confirmed=False,
                risk_profile_id="UNKNOWN",
                per_trade_risk=per_trade,
                daily_loss_ceiling=daily_loss,
                max_exposure=max_exp,
                session_state="DISCONNECTED",
                controller_state="NOT AVAILABLE",
                runtime_state="NOT AVAILABLE",
                admits_allowed=False,
                execution_mode=execution_mode(),
                real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
                order_mutation_enabled=bool(order_mutation_enabled()),
                open_position=None,
                stop_premium="-",
                target_premium="-",
                trades_today=None,
                realised_pnl="NOT AVAILABLE",
                unrealised_pnl="NOT AVAILABLE",
                recent_activity=(),
                error=self._last_error or "Engine service unreachable",
            )

        underlying = snap.get("underlying") or {}
        options_mkt = snap.get("options_market") or {}
        life = snap.get("lifecycle") or {}
        sig = snap.get("trade_signal") or {}
        pnl = snap.get("pnl") or {}
        risk_conf = snap.get("risk_confirmation") or {}
        raw_cands = snap.get("candidates") or []

        candidates = tuple(
            PaperCandidateItem(
                trace_id=str(c.get("trace_id") or "-"),
                status=str(c.get("status") or "UNKNOWN"),
                reason_code=str(c.get("reason_code") or "-"),
                selected_symbol=str(c.get("selected_symbol") or "-"),
                bias=str(c.get("bias") or "-"),
                sizing_reason=str(c.get("sizing_reason") or "-"),
                reason_detail=str(c.get("reason_detail") or "-"),
            )
            for c in raw_cands
            if isinstance(c, dict)
        )

        p_open = snap.get("open_position")
        open_pos: OpenPositionSummary | None = None
        stop_prem = "-"
        target_prem = "-"
        if isinstance(p_open, dict):
            open_pos = OpenPositionSummary(
                symbol=str(p_open.get("symbol") or "UNKNOWN"),
                side=str(p_open.get("option_type") or "LONG"),
                quantity=int(p_open.get("quantity") or 0),
                entry_price=str(p_open.get("entry_premium") or "-"),
                mark_price=str(p_open.get("current_premium") or "-"),
                unrealized_pnl=str(p_open.get("unrealised_pnl") or "0.00"),
                data_source=DATA_SOURCE_LIVE,
            )
            stop_prem = str(p_open.get("stop_premium") or "-")
            target_prem = str(p_open.get("target_premium") or "-")

        activity_lines = tuple(
            str(a.get("message") or a) if isinstance(a, dict) else str(a)
            for a in (snap.get("activity") or [])[:12]
        )

        return PaperWorkspaceSnapshot(
            refreshed_at=now,
            paper_available=True,
            data_source=DATA_SOURCE_LIVE,
            nifty_spot=str(underlying.get("last_close") or dash.nifty_spot),
            market_timestamp=str(underlying.get("last_bar_at") or dash.last_tick_at),
            underlying_state=str(underlying.get("state") or dash.market_data_connection),
            options_market_allowed=options_mkt.get("allowed"),
            options_market_reason=str(options_mkt.get("reason_code") or "OK"),
            feed_overall_state=dash.feed_overall_state,
            lifecycle_phase=str(life.get("phase") or "FLAT"),
            evaluation_status=str(sig.get("status") or life.get("last_trace_status") or "NONE"),
            sentiment_bias=str(sig.get("bias") or "NONE"),
            candidate_symbol=str(sig.get("selected_symbol") or life.get("open_symbol") or "NONE"),
            entry_rationale=str(sig.get("reason_detail") or life.get("last_trace_reason") or "NONE"),
            signal_timestamp=str(sig.get("evaluated_at") or snap.get("last_evaluation_at") or "NONE"),
            candidates=candidates,
            risk_decision=str(sig.get("status") or life.get("last_trace_status") or "NONE"),
            risk_reason=str(sig.get("reason_code") or life.get("last_trace_reason") or "NONE"),
            risk_confirmed=bool(risk_conf.get("confirmed", False)),
            risk_profile_id=str(snap.get("active_risk_profile_id") or "UNCONFIRMED"),
            per_trade_risk=per_trade,
            daily_loss_ceiling=daily_loss,
            max_exposure=max_exp,
            session_state=str(snap.get("app_state") or "UNKNOWN"),
            controller_state=str(snap.get("controller_state") or "NONE"),
            runtime_state=str(snap.get("runtime_state") or "NONE"),
            admits_allowed=bool(snap.get("admits_allowed", False)),
            execution_mode=str(snap.get("execution_mode") or execution_mode()),
            real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
            order_mutation_enabled=bool(order_mutation_enabled()),
            open_position=open_pos,
            stop_premium=stop_prem,
            target_premium=target_prem,
            trades_today=pnl.get("trades_today"),
            realised_pnl=str(pnl.get("realised")) if pnl.get("realised") is not None else "0.00",
            unrealised_pnl=str(pnl.get("unrealised")) if pnl.get("unrealised") is not None else "0.00",
            recent_activity=activity_lines,
            error=snap.get("reason"),
        )

    def read_positions_orders(self) -> PositionsOrdersSnapshot:
        base = self._local.read_positions_orders()
        snap = self._fetch_engine_snapshot()
        if snap is None:
            err = f"remote_engine: {self._last_error or 'DISCONNECTED'}"
            combined_err = f"{base.error}; {err}" if base.error else err
            return replace(base, error=combined_err)

        p_open = snap.get("open_position")
        if not isinstance(p_open, dict):
            return base

        pos = OpenPositionSummary(
            symbol=str(p_open.get("symbol") or "UNKNOWN"),
            side=str(p_open.get("option_type") or "LONG"),
            quantity=int(p_open.get("quantity") or 0),
            entry_price=str(p_open.get("entry_premium") or "-"),
            mark_price=str(p_open.get("current_premium") or "-"),
            unrealized_pnl=str(p_open.get("unrealised_pnl") or "0.00"),
            data_source="PAPER_SIMULATED",
        )
        return replace(
            base,
            data_source=DATA_SOURCE_LIVE,
            open_positions=(pos,),
            stop_premium=str(p_open.get("stop_premium") or "NOT AVAILABLE"),
            target_premium=str(p_open.get("target_premium") or "NOT AVAILABLE"),
            entry_time=str(p_open.get("entry_time") or "NOT AVAILABLE"),
        )

    def read_trade_journal(self) -> TradeJournalSnapshot:
        return self._local.read_trade_journal()

    def read_performance(self) -> PerformanceSnapshot:
        return self._local.read_performance()

    def read_risk_config(self) -> RiskConfigSnapshot:
        return self._local.read_risk_config()

    def read_completed_bars(
        self, timeframe: str = "1m", *, limit: int = 240, before: str | None = None
    ) -> CompletedBarsSnapshot:
        tf = str(timeframe or "1m").strip()
        try:
            q = f"/api/bars?timeframe={tf}&limit={int(limit)}"
            if before:
                q += f"&before={urllib.parse.quote(str(before), safe='')}"
            status, data = self._request_json("GET", q)
            if status == 404:
                return self._local.read_completed_bars(tf, limit=limit, before=before)
            if status == 200 and isinstance(data, dict) and "bars" in data:
                items = tuple(
                    CompletedBarItem(
                        timestamp=str(b.get("timestamp") or ""),
                        open=float(b.get("open", 0.0)),
                        high=float(b.get("high", 0.0)),
                        low=float(b.get("low", 0.0)),
                        close=float(b.get("close", 0.0)),
                        volume=int(b.get("volume") or 0),
                        source=str(b.get("source") or "UNKNOWN"),
                        timeframe=str(b.get("timeframe") or tf),
                        settlement_state=b.get("settlement_state") if isinstance(b.get("settlement_state"), str) else None,
                        settlement_age_s=b.get("settlement_age_s") if isinstance(b.get("settlement_age_s"), (int, float)) else None,
                        canonical_version=b.get("canonical_version") if isinstance(b.get("canonical_version"), int) else None,
                        canonical_ohlc=_canonical_ohlc(b.get("canonical_ohlc")),
                    )
                    for b in (data.get("bars") or [])
                    if isinstance(b, dict)
                )
                if not any(i.settlement_state for i in items):
                    items = annotate_bar_states(items, now=self._now_fn())
                return CompletedBarsSnapshot(
                    symbol=str(data.get("symbol") or "NIFTY"),
                    timeframe=str(data.get("timeframe") or tf),
                    bars=items,
                    source=str(data.get("source") or DATA_SOURCE_UNAVAILABLE),
                    bar_source=str(data.get("bar_source") or "UNAVAILABLE"),
                    last_bar_at=str(data.get("last_bar_at") or "NOT AVAILABLE"),
                    age_seconds=data.get("age_seconds"),
                    freshness=str(data.get("freshness") or "UNAVAILABLE"),
                    error=data.get("error"),
                )
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            self._connected = False
            self._last_error = f"{type(exc).__name__}: {exc}"
        return CompletedBarsSnapshot(
            symbol="NIFTY",
            timeframe=tf,
            bars=(),
            source=DATA_SOURCE_UNAVAILABLE,
            bar_source="UNAVAILABLE",
            last_bar_at="NOT AVAILABLE",
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=self._last_error or "Engine service unreachable for completed bars",
        )

    def read_nifty_intelligence(self, *, history_limit: int = 25) -> NiftyIntelligenceSnapshot:
        try:
            status, data = self._request_json(
                "GET", f"/api/intelligence?history_limit={int(history_limit)}"
            )
            if status == 404:
                return self._local.read_nifty_intelligence(history_limit=history_limit)
            if status == 200 and isinstance(data, dict) and "bias" in data:
                hist = tuple(
                    AnalysisHistoryItem(
                        recorded_at=str(h.get("recorded_at") or ""),
                        candle_timestamp=str(h.get("candle_timestamp") or ""),
                        timeframe=str(h.get("timeframe") or ""),
                        source=str(h.get("source") or ""),
                        freshness=str(h.get("freshness") or ""),
                        last_close=str(h.get("last_close") or ""),
                        bias=str(h.get("bias") or ""),
                        trend=str(h.get("trend") or ""),
                        momentum=str(h.get("momentum") or ""),
                        volatility_pct=str(h.get("volatility_pct") or ""),
                        strategy_assessment=str(h.get("strategy_assessment") or ""),
                        candidate_status=str(h.get("candidate_status") or ""),
                        rejection_reason=str(h.get("rejection_reason") or ""),
                        warnings=str(h.get("warnings") or ""),
                    )
                    for h in (data.get("history") or [])
                    if isinstance(h, dict)
                )
                return NiftyIntelligenceSnapshot(
                    assessed_at=self._now_fn(),
                    available=bool(data.get("available", False)),
                    source=str(data.get("source") or DATA_SOURCE_UNAVAILABLE),
                    freshness_1m=str(data.get("freshness_1m") or "UNAVAILABLE"),
                    freshness_5m=str(data.get("freshness_5m") or "UNAVAILABLE"),
                    last_1m_at=str(data.get("last_1m_at") or "NOT AVAILABLE"),
                    last_5m_at=str(data.get("last_5m_at") or "NOT AVAILABLE"),
                    last_close=str(data.get("last_close") or "NOT AVAILABLE"),
                    bias=str(data.get("bias") or "NONE"),
                    strength=str(data.get("strength") or "0.00"),
                    trend=str(data.get("trend") or "UNAVAILABLE"),
                    momentum=str(data.get("momentum") or "UNAVAILABLE"),
                    momentum_pct=str(data.get("momentum_pct") or "NOT AVAILABLE"),
                    volatility_pct=str(data.get("volatility_pct") or "NOT AVAILABLE"),
                    support=str(data.get("support") or "NOT AVAILABLE"),
                    resistance=str(data.get("resistance") or "NOT AVAILABLE"),
                    vwap=str(data.get("vwap") or "UNAVAILABLE"),
                    sentiment=str(data.get("sentiment") or "UNAVAILABLE"),
                    strategy_assessment=str(data.get("strategy_assessment") or "UNAVAILABLE"),
                    candidate_status=str(data.get("candidate_status") or "REJECTED"),
                    rejection_reason=str(data.get("rejection_reason") or "UNAVAILABLE"),
                    warnings=tuple(str(w) for w in (data.get("warnings") or [])),
                    quality=str(data.get("quality") or "UNAVAILABLE"),
                    history=hist,
                    error=data.get("error"),
                    regime=str(data.get("regime") or "UNAVAILABLE"),
                    regime_display=str(data.get("regime_display") or "UNCLEAR"),
                    session_state=str(data.get("session_state") or "UNKNOWN"),
                    news_sentiment=str(data.get("news_sentiment") or "UNAVAILABLE"),
                    market_derived_sentiment=str(data.get("market_derived_sentiment") or "UNAVAILABLE"),
                    sentiment_source=str(data.get("sentiment_source") or "UNAVAILABLE"),
                    non_executable=True,
                    data_quality_status=str(data.get("data_quality_status") or "UNVERIFIED"),
                    no_trade_reason=str(data.get("no_trade_reason") or data.get("rejection_reason") or ""),
                    historical_context=str(data.get("historical_context") or "UNAVAILABLE"),
                )
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            self._connected = False
            self._last_error = f"{type(exc).__name__}: {exc}"
        return NiftyIntelligenceSnapshot(
            assessed_at=self._now_fn(),
            available=False,
            source=DATA_SOURCE_UNAVAILABLE,
            freshness_1m="UNAVAILABLE",
            freshness_5m="UNAVAILABLE",
            last_1m_at="NOT AVAILABLE",
            last_5m_at="NOT AVAILABLE",
            last_close="NOT AVAILABLE",
            bias="NONE",
            strength="0.00",
            trend="UNAVAILABLE",
            momentum="UNAVAILABLE",
            momentum_pct="NOT AVAILABLE",
            volatility_pct="NOT AVAILABLE",
            support="NOT AVAILABLE",
            resistance="NOT AVAILABLE",
            vwap="UNAVAILABLE",
            sentiment="UNAVAILABLE",
            strategy_assessment="DISCONNECTED (engine unreachable)",
            candidate_status="REJECTED",
            rejection_reason=self._last_error or "Engine service unreachable",
            warnings=("engine_disconnected",),
            quality="UNAVAILABLE",
            history=(),
            error=self._last_error,
        )

    def read_trade_decision(self) -> TradeDecisionSnapshot:
        def _from_dict(d: dict[str, Any]) -> TradeDecisionView:
            return TradeDecisionView(
                decision_id=str(d.get("decision_id") or ""),
                evaluated_at=str(d.get("evaluated_at") or ""),
                candle_timestamp_1m=str(d.get("candle_timestamp_1m") or "NOT AVAILABLE"),
                candle_timestamp_5m=str(d.get("candle_timestamp_5m") or "NOT AVAILABLE"),
                market_bias=str(d.get("market_bias") or "NONE"),
                regime=str(d.get("regime") or ""),
                setup_classification=str(d.get("setup_classification") or "NONE"),
                confirmation_status=str(d.get("confirmation_status") or "UNAVAILABLE"),
                passed_conditions=tuple(str(x) for x in (d.get("passed_conditions") or [])),
                failed_conditions=tuple(str(x) for x in (d.get("failed_conditions") or [])),
                invalidation_conditions=tuple(str(x) for x in (d.get("invalidation_conditions") or [])),
                risk_status=str(d.get("risk_status") or "UNAVAILABLE"),
                risk_summary=str(d.get("risk_summary") or ""),
                final_decision=str(d.get("final_decision") or "DATA_UNAVAILABLE"),
                explanation=str(d.get("explanation") or ""),
                executable_options_ready=bool(d.get("executable_options_ready", False)),
            )

        try:
            status, data = self._request_json("GET", "/api/decision")
            if status == 404:
                return self._local.read_trade_decision()
            if status == 200 and isinstance(data, dict) and isinstance(data.get("current"), dict):
                return TradeDecisionSnapshot(
                    current=_from_dict(data["current"]),
                    history=tuple(
                        _from_dict(h) for h in (data.get("history") or []) if isinstance(h, dict)
                    ),
                    error=None,
                    qualification=qualification_view_from_payload(data.get("qualification")),
                )
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            self._connected = False
            self._last_error = f"{type(exc).__name__}: {exc}"

        return TradeDecisionSnapshot(
            current=TradeDecisionView(
                decision_id="disconnected",
                evaluated_at=self._now_fn().isoformat(),
                candle_timestamp_1m="NOT AVAILABLE",
                candle_timestamp_5m="NOT AVAILABLE",
                market_bias="NONE",
                regime="UNAVAILABLE",
                setup_classification="NONE",
                confirmation_status="UNAVAILABLE",
                passed_conditions=(),
                failed_conditions=("engine_disconnected",),
                invalidation_conditions=(),
                risk_status="UNAVAILABLE",
                risk_summary="Engine unreachable",
                final_decision="DATA_UNAVAILABLE",
                explanation=f"Engine service unreachable: {self._last_error}",
                executable_options_ready=False,
            ),
            history=(),
            error=self._last_error,
        )

    def list_events(self, *, limit: int = 20) -> tuple[SystemEventItem, ...]:
        events = list(self._local.list_events(limit=limit))
        if not self._connected and self._last_error:
            events.insert(
                0,
                SystemEventItem(
                    timestamp=self._now_fn().isoformat(),
                    severity="WARN",
                    source="ENGINE_IPC",
                    message=f"Engine service unreachable at {self._base_url}: {self._last_error}",
                    event_type="ENGINE_DISCONNECTED",
                    data_source=DATA_SOURCE_UNAVAILABLE,
                ),
            )
        return tuple(events[:limit])

    def send_command(self, command: DeskCommand) -> DeskCommandResult:
        action = str(command.action or "").strip()
        if action in _FORBIDDEN_ORDER_ACTIONS or order_mutation_enabled():
            return DeskCommandResult(
                accepted=False,
                status="BLOCKED_BY_SAFETY_GATE",
                message=(
                    f"Action '{action}' is blocked. "
                    "REAL_EXECUTION_AVAILABLE=False and order_mutation_enabled()=False."
                ),
            )

        if action == "refresh":
            snap = self.read_dashboard()
            for listener in list(self._listeners):
                try:
                    listener(snap)
                except Exception:  # noqa: BLE001
                    pass
            return DeskCommandResult(
                accepted=True,
                status="COMPLETED" if self._connected else "DISCONNECTED",
                message=(
                    "Dashboard telemetry refreshed from remote engine."
                    if self._connected
                    else f"Local telemetry refreshed; engine unreachable ({self._last_error})."
                ),
                data={"connected": self._connected, "engine_pid": self.engine_pid},
            )

        payload = dict(command.payload or {})
        request_id = str(payload.pop("request_id", None) or uuid.uuid4())
        try:
            status, body = self._request_json(
                "POST",
                "/api/command",
                {"action": action, "payload": payload, "request_id": request_id},
            )
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            self._connected = False
            self._last_error = f"{type(exc).__name__}: {exc}"
            return DeskCommandResult(
                accepted=False,
                status="DISCONNECTED",
                message=f"Engine service unreachable at {self._base_url}: {self._last_error}",
                data={"request_id": request_id},
            )

        accepted = bool(body.get("accepted", status == 200))
        result = DeskCommandResult(
            accepted=accepted,
            status=str(body.get("status") or ("COMPLETED" if accepted else "REJECTED")),
            message=str(body.get("message") or ""),
            data={**(body.get("data") or {}), "request_id": request_id, "deduplicated": bool(body.get("deduplicated", False))},
        )
        if accepted:
            snap = self.read_dashboard()
            for listener in list(self._listeners):
                try:
                    listener(snap)
                except Exception:  # noqa: BLE001
                    pass
        return result

    def subscribe(self, callback: Callable[[DashboardSnapshot], None]) -> Callable[[], None]:
        self._listeners.append(callback)

        def _unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)

        return _unsubscribe

    def notify_ui_closing(self) -> None:
        # UI closing must never stop the independent PAPER engine service.
        self._listeners.clear()
