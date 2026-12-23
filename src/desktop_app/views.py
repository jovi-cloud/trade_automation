"""QORVEX Desktop UI views for all 10 navigation sections."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.desktop_app import theme
from src.desktop_app.components import (
    ActionButton,
    StatusPill,
    badge_colors,
    card_body,
    make_card,
    make_screen_header,
)
from src.desktop_app.models import (
    DATA_SOURCE_UNAVAILABLE,
    DashboardSnapshot,
    DeskCommand,
    DeskCommandResult,
    JournalTradeRecord,
    PaperWorkspaceSnapshot,
    PerformanceSnapshot,
    PositionsOrdersSnapshot,
    RiskConfigSnapshot,
    TradeJournalSnapshot,
)


def _set_pill(pill: StatusPill, source: str) -> None:
    label, _, _ = badge_colors(source)
    pill.set_status(label, source)


class DashboardView(ttk.Frame):
    """1. Dashboard — composed hierarchy: Hero Market+Engine -> 3-col Metrics -> Positions & Alerts."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, style="App.TFrame")
        make_screen_header(
            self,
            "Dashboard",
            "Institutional operational overview across NIFTY market data, candle pipeline, persistence, and supervisor.",
        ).grid(row=0, column=0, columnspan=6, sticky="ew")

        for col in range(6):
            self.columnconfigure(col, weight=1)

        # Hero Row (60/40 asymmetric split: cols 0-3 Market Hero, cols 4-5 Engine & Safety Gates)
        mkt_outer, self._mkt_pill = make_card(self, "NIFTY 50  •  MARKET & FEED OVERVIEW", DATA_SOURCE_UNAVAILABLE)
        mkt_outer.grid(row=1, column=0, columnspan=4, sticky="nsew", padx=(0, 8), pady=(0, 10))
        mkt = card_body(mkt_outer)
        self._lbl_spot = ttk.Label(mkt, text="--", style="CardHero.TLabel")
        self._lbl_spot.pack(anchor="w")
        self._lbl_tick_meta = ttk.Label(mkt, text="--", style="CardMono.TLabel", wraplength=540)
        self._lbl_tick_meta.pack(anchor="w", pady=(4, 0))
        self._lbl_conn = ttk.Label(mkt, text="--", style="CardMuted.TLabel", wraplength=540)
        self._lbl_conn.pack(anchor="w", pady=(4, 0))

        mode_outer, self._mode_pill = make_card(self, "ENGINE & SAFETY GATES", DATA_SOURCE_UNAVAILABLE)
        mode_outer.grid(row=1, column=4, columnspan=2, sticky="nsew", padx=(4, 0), pady=(0, 10))
        mode = card_body(mode_outer)
        self._lbl_mode = ttk.Label(mode, text="--", style="CardValue.TLabel")
        self._lbl_mode.pack(anchor="w")
        self._lbl_eng_status = ttk.Label(mode, text="--", style="CardBody.TLabel", wraplength=320)
        self._lbl_eng_status.pack(anchor="w", pady=(4, 0))
        self._lbl_gates = ttk.Label(mode, text="--", style="CardMono.TLabel", wraplength=320)
        self._lbl_gates.pack(anchor="w", pady=(4, 0))

        # Operational Metrics Strip (3 equal 2-col cards)
        cnd_outer, self._cnd_pill = make_card(self, "CANDLE PIPELINE", DATA_SOURCE_UNAVAILABLE)
        cnd_outer.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=(0, 8), pady=(0, 10))
        cnd = card_body(cnd_outer)
        self._lbl_1m = ttk.Label(cnd, text="--", style="CardMono.TLabel")
        self._lbl_1m.pack(anchor="w")
        self._lbl_5m = ttk.Label(cnd, text="--", style="CardMono.TLabel")
        self._lbl_5m.pack(anchor="w", pady=(3, 0))
        self._lbl_cnd_fresh = ttk.Label(cnd, text="--", style="CardMuted.TLabel", wraplength=280)
        self._lbl_cnd_fresh.pack(anchor="w", pady=(4, 0))

        prs_outer, self._prs_pill = make_card(self, "PERSISTENCE & DATABASE", DATA_SOURCE_UNAVAILABLE)
        prs_outer.grid(row=2, column=2, columnspan=2, sticky="nsew", padx=4, pady=(0, 10))
        prs = card_body(prs_outer)
        self._lbl_prs_state = ttk.Label(prs, text="--", style="CardBody.TLabel")
        self._lbl_prs_state.pack(anchor="w")
        self._lbl_prs_counts = ttk.Label(prs, text="--", style="CardMono.TLabel")
        self._lbl_prs_counts.pack(anchor="w", pady=(3, 0))
        self._lbl_rec_state = ttk.Label(prs, text="--", style="CardMuted.TLabel", wraplength=280)
        self._lbl_rec_state.pack(anchor="w", pady=(4, 0))

        sup_outer, self._sup_pill = make_card(self, "SUPERVISOR & RECOVERY", DATA_SOURCE_UNAVAILABLE)
        sup_outer.grid(row=2, column=4, columnspan=2, sticky="nsew", padx=(8, 0), pady=(0, 10))
        sup = card_body(sup_outer)
        self._lbl_sup_state = ttk.Label(sup, text="--", style="CardBody.TLabel")
        self._lbl_sup_state.pack(anchor="w")
        self._lbl_sup_attempts = ttk.Label(sup, text="--", style="CardMono.TLabel")
        self._lbl_sup_attempts.pack(anchor="w", pady=(3, 0))
        self._lbl_refreshed = ttk.Label(sup, text="--", style="CardMuted.TLabel", wraplength=280)
        self._lbl_refreshed.pack(anchor="w", pady=(4, 0))

        # Open Positions & P&L
        pos_outer, self._pos_pill = make_card(self, "OPEN POSITIONS & P&L", "MOCK")
        pos_outer.grid(row=3, column=0, columnspan=6, sticky="nsew", pady=(0, 8))
        pos_body = card_body(pos_outer)
        self._pos_tree = ttk.Treeview(
            pos_body,
            columns=("symbol", "side", "qty", "entry", "mark", "pnl", "source"),
            show="headings",
            height=2,
            style="Desk.Treeview",
        )
        for col, label, width, anchor in (
            ("symbol", "Instrument", 220, "w"),
            ("side", "Side", 80, "w"),
            ("qty", "Qty", 70, "e"),
            ("entry", "Entry", 100, "e"),
            ("mark", "Mark", 100, "e"),
            ("pnl", "Unrealised P&L", 120, "e"),
            ("source", "Provenance", 130, "w"),
        ):
            self._pos_tree.heading(col, text=label)
            self._pos_tree.column(col, width=width, anchor=anchor)
        self._pos_tree.pack(fill="both", expand=True)

        # Operational Alerts
        evt_outer, self._evt_pill = make_card(self, "OPERATIONAL ALERTS & EVENTS", DATA_SOURCE_UNAVAILABLE)
        evt_outer.grid(row=4, column=0, columnspan=6, sticky="nsew")
        self.rowconfigure(4, weight=1)
        evt_body = card_body(evt_outer)
        self._evt_tree = ttk.Treeview(
            evt_body,
            columns=("time", "severity", "source", "message", "data_source"),
            show="headings",
            height=4,
            style="Desk.Treeview",
        )
        for col, label, width in (
            ("time", "Timestamp", 185),
            ("severity", "Severity", 85),
            ("source", "Source", 130),
            ("message", "Message", 420),
            ("data_source", "Provenance", 120),
        ):
            self._evt_tree.heading(col, text=label)
            self._evt_tree.column(col, width=width, anchor="w")
        self._evt_tree.pack(fill="both", expand=True)

    def render(self, snap: DashboardSnapshot, *, refresh_age_seconds: float = 0.0) -> None:
        _set_pill(self._mkt_pill, snap.market_data_source)
        self._lbl_spot.configure(text=f"NIFTY 50   {snap.nifty_spot}")
        ticks_txt = str(snap.accepted_ticks) if snap.accepted_ticks is not None else "UNKNOWN"
        self._lbl_tick_meta.configure(
            text=f"Last Tick: {snap.last_tick_at}   •   Age: {snap.tick_age_display}   •   Accepted: {ticks_txt}"
        )
        reasons_txt = ", ".join(snap.health_reasons) if snap.health_reasons else "none"
        self._lbl_conn.configure(
            text=f"Feed: {snap.market_data_connection} ({snap.feed_overall_state})   •   Session: {snap.market_session_status}   •   Reasons: {reasons_txt}"
        )

        _set_pill(self._mode_pill, snap.trading_mode)
        self._lbl_mode.configure(text=f"MODE: {snap.trading_mode}")
        self._lbl_eng_status.configure(text=snap.trading_engine_status)
        self._lbl_gates.configure(
            text=f"REAL_EXEC={snap.real_execution_available} | MUTATION={snap.order_mutation_enabled}"
        )

        _set_pill(self._cnd_pill, snap.candle_source)
        self._lbl_1m.configure(text=f"1m: {snap.latest_1m_timestamp}")
        self._lbl_5m.configure(text=f"5m: {snap.latest_5m_timestamp}")
        self._lbl_cnd_fresh.configure(text=f"Status: {snap.candle_freshness_status}")

        _set_pill(self._prs_pill, snap.persistence_health_state)
        enabled_txt = "YES" if snap.persistence_enabled is True else ("NO" if snap.persistence_enabled is False else "UNKNOWN")
        self._lbl_prs_state.configure(text=f"Persistence: {enabled_txt} ({snap.persistence_health_state})")
        p_cnt = str(snap.persisted_candles) if snap.persisted_candles is not None else "UNKNOWN"
        u_cnt = str(snap.unpersisted_candles) if snap.unpersisted_candles is not None else "UNKNOWN"
        self._lbl_prs_counts.configure(text=f"Persisted: {p_cnt} | Unpersisted: {u_cnt}")
        err_txt = snap.last_persistence_error or "none"
        self._lbl_rec_state.configure(text=f"Reconcile: {snap.reconciliation_health_state} | Err: {err_txt}")

        _set_pill(self._sup_pill, snap.supervisor_state)
        self._lbl_sup_state.configure(
            text=f"Supervisor: {snap.supervisor_state} | Collector: {snap.collector_process_state}"
        )
        self._lbl_sup_attempts.configure(
            text=f"Restarts: {snap.recovery_attempt_count} | Failed: {snap.recovery_failed}"
        )
        self._lbl_refreshed.configure(
            text=f"Refreshed {snap.refreshed_at.strftime('%H:%M:%S')} (age={refresh_age_seconds:.1f}s) | {snap.last_recovery_event}"
        )

        _set_pill(self._pos_pill, snap.positions_source)
        for item in self._pos_tree.get_children():
            self._pos_tree.delete(item)
        for pos in snap.open_positions:
            self._pos_tree.insert(
                "", "end",
                values=(pos.symbol, pos.side, pos.quantity, pos.entry_price, pos.mark_price, pos.unrealized_pnl, pos.data_source),
            )

        _set_pill(self._evt_pill, snap.events_source)
        for item in self._evt_tree.get_children():
            self._evt_tree.delete(item)
        for evt in snap.recent_events:
            self._evt_tree.insert(
                "", "end",
                values=(evt.timestamp, evt.severity, evt.source, evt.message, evt.data_source),
            )


class TradingWorkspaceView(ttk.Frame):
    """2. Trading Workspace — PAPER session supervision, candidate evaluation, and risk decisions."""

    def __init__(
        self,
        parent: tk.Misc,
        on_command: Callable[[DeskCommand], DeskCommandResult],
        on_refresh: Callable[[], None],
    ) -> None:
        super().__init__(parent, style="App.TFrame")
        self._on_command = on_command
        self._on_refresh = on_refresh
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=1)

        make_screen_header(
            self,
            "Trading Workspace",
            "Authoritative NIFTY PAPER evaluation, deterministic risk decisions, and session controls.",
        ).grid(row=0, column=0, columnspan=3, sticky="ew")

        mkt_outer, self._mkt_pill = make_card(self, "A. MARKET CONTEXT", DATA_SOURCE_UNAVAILABLE)
        mkt_outer.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 10))
        mkt = card_body(mkt_outer)
        self._lbl_spot = ttk.Label(mkt, text="--", style="CardValue.TLabel")
        self._lbl_spot.pack(anchor="w")
        self._lbl_mkt_ts = ttk.Label(mkt, text="--", style="CardMono.TLabel", wraplength=290)
        self._lbl_mkt_ts.pack(anchor="w", pady=(3, 0))
        self._lbl_opt_gate = ttk.Label(mkt, text="--", style="CardMuted.TLabel", wraplength=290)
        self._lbl_opt_gate.pack(anchor="w", pady=(4, 0))

        str_outer, self._str_pill = make_card(self, "B. STRATEGY & EVALUATION", DATA_SOURCE_UNAVAILABLE)
        str_outer.grid(row=1, column=1, sticky="nsew", padx=4, pady=(0, 10))
        st = card_body(str_outer)
        self._lbl_phase = ttk.Label(st, text="--", style="CardBody.TLabel")
        self._lbl_phase.pack(anchor="w")
        self._lbl_cand = ttk.Label(st, text="--", style="CardMono.TLabel", wraplength=290)
        self._lbl_cand.pack(anchor="w", pady=(3, 0))
        self._lbl_rationale = ttk.Label(st, text="--", style="CardMuted.TLabel", wraplength=290)
        self._lbl_rationale.pack(anchor="w", pady=(4, 0))

        rsk_outer, _ = make_card(self, "C. DETERMINISTIC RISK", "READ_ONLY_LOCAL")
        rsk_outer.grid(row=1, column=2, sticky="nsew", padx=(8, 0), pady=(0, 10))
        rsk = card_body(rsk_outer)
        self._lbl_rsk_dec = ttk.Label(rsk, text="--", style="CardBody.TLabel")
        self._lbl_rsk_dec.pack(anchor="w")
        self._lbl_rsk_lim = ttk.Label(rsk, text="--", style="CardMono.TLabel", wraplength=290)
        self._lbl_rsk_lim.pack(anchor="w", pady=(3, 0))
        self._lbl_rsk_prof = ttk.Label(rsk, text="--", style="CardMuted.TLabel", wraplength=290)
        self._lbl_rsk_prof.pack(anchor="w", pady=(4, 0))

        ctrl_outer, self._sess_pill = make_card(self, "D. PAPER SESSION CONTROLS", DATA_SOURCE_UNAVAILABLE)
        ctrl_outer.grid(row=2, column=0, columnspan=3, sticky="nsew", pady=(0, 10))
        ctrl = card_body(ctrl_outer)

        btn_row = ttk.Frame(ctrl, style="Card.TFrame")
        btn_row.pack(fill="x", pady=(0, 8))
        for label, action, variant in (
            ("Confirm Risk", "paper_confirm_risk", "secondary"),
            ("Start PAPER", "paper_start", "primary"),
            ("Pause", "paper_pause", "secondary"),
            ("Resume", "paper_resume", "secondary"),
            ("Stop PAPER", "paper_stop", "destructive"),
        ):
            ActionButton(
                btn_row, label, lambda a=action: self._run_action(a), variant=variant
            ).pack(side="left", padx=(0, 8))
        ActionButton(btn_row, "Refresh", self._on_refresh, variant="ghost").pack(side="left", padx=(4, 12))
        self._cmd_feedback = ttk.Label(btn_row, text="", style="CardMuted.TLabel")
        self._cmd_feedback.pack(side="left")

        self._lbl_sess_state = ttk.Label(ctrl, text="--", style="CardBody.TLabel", wraplength=920)
        self._lbl_sess_state.pack(anchor="w")
        self._lbl_pos_pnl = ttk.Label(ctrl, text="--", style="CardMono.TLabel", wraplength=920)
        self._lbl_pos_pnl.pack(anchor="w", pady=(3, 0))

        cand_outer, self._cand_pill = make_card(self, "E. EVALUATED CANDIDATES", DATA_SOURCE_UNAVAILABLE)
        cand_outer.grid(row=3, column=0, columnspan=3, sticky="nsew")
        self.rowconfigure(3, weight=1)
        cand_body = card_body(cand_outer)
        self._cand_tree = ttk.Treeview(
            cand_body,
            columns=("trace_id", "status", "reason", "symbol", "bias", "sizing"),
            show="headings",
            height=7,
            style="Desk.Treeview",
        )
        for col, label, width in (
            ("trace_id", "Trace ID", 130),
            ("status", "Decision", 100),
            ("reason", "Reason Code", 180),
            ("symbol", "Contract", 180),
            ("bias", "Sentiment", 90),
            ("sizing", "Sizing / Risk", 220),
        ):
            self._cand_tree.heading(col, text=label)
            self._cand_tree.column(col, width=width, anchor="w")
        self._cand_tree.pack(fill="both", expand=True)

    def _run_action(self, action: str) -> None:
        res = self._on_command(DeskCommand(action=action))
        self._cmd_feedback.configure(text=f"[{res.status}] {res.message}")
        self._on_refresh()

    def render(self, snap: PaperWorkspaceSnapshot) -> None:
        _set_pill(self._mkt_pill, snap.data_source)
        self._lbl_spot.configure(text=f"NIFTY 50  {snap.nifty_spot}")
        self._lbl_mkt_ts.configure(text=f"Timestamp: {snap.market_timestamp} | Underlying: {snap.underlying_state}")
        self._lbl_opt_gate.configure(
            text=f"Options Gate: allowed={snap.options_market_allowed} ({snap.options_market_reason}) | Feed: {snap.feed_overall_state}"
        )

        _set_pill(self._str_pill, snap.data_source)
        self._lbl_phase.configure(text=f"Phase: {snap.lifecycle_phase} | Eval: {snap.evaluation_status}")
        self._lbl_cand.configure(text=f"Bias: {snap.sentiment_bias} | Contract: {snap.candidate_symbol}")
        self._lbl_rationale.configure(text=f"Signal @ {snap.signal_timestamp} | Rationale: {snap.entry_rationale}")

        self._lbl_rsk_dec.configure(text=f"Decision: {snap.risk_decision} ({snap.risk_reason})")
        self._lbl_rsk_lim.configure(
            text=f"PerTrade=₹{snap.per_trade_risk} | DailyLoss=₹{snap.daily_loss_ceiling} | MaxExp=₹{snap.max_exposure}"
        )
        self._lbl_rsk_prof.configure(text=f"Confirmed: {snap.risk_confirmed} | Profile: {snap.risk_profile_id}")

        _set_pill(self._sess_pill, snap.session_state)
        self._lbl_sess_state.configure(
            text=(
                f"Session: {snap.session_state} | Controller: {snap.controller_state} | "
                f"Runtime: {snap.runtime_state} | Admits: {snap.admits_allowed} | "
                f"Mode: {snap.execution_mode} (REAL_EXEC={snap.real_execution_available})"
            )
        )
        if snap.open_position is not None:
            pos = snap.open_position
            pos_txt = (
                f"Open: {pos.symbol} qty={pos.quantity} entry={pos.entry_price} "
                f"mark={pos.mark_price} stop={snap.stop_premium} target={snap.target_premium} uPnL={pos.unrealized_pnl}"
            )
        else:
            pos_txt = "Open Position: NONE"
        trades_txt = str(snap.trades_today) if snap.trades_today is not None else "UNKNOWN"
        self._lbl_pos_pnl.configure(
            text=f"{pos_txt} | Trades: {trades_txt} | Realised: {snap.realised_pnl} | Unrealised: {snap.unrealised_pnl}"
        )

        _set_pill(self._cand_pill, snap.data_source)
        for item in self._cand_tree.get_children():
            self._cand_tree.delete(item)
        for c in snap.candidates:
            self._cand_tree.insert(
                "", "end",
                values=(c.trace_id, c.status, c.reason_code, c.selected_symbol, c.bias, c.sizing_reason),
            )


class StrategiesView(ttk.Frame):
    """3. Strategies — active NIFTY strategy state and honest unimplemented catalog notice."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, style="App.TFrame")
        make_screen_header(
            self,
            "Strategies",
            "Active NIFTY options strategy evaluation state. Strategy logic resides strictly in the Python engine.",
        ).pack(fill="x")

        outer, self._pill = make_card(self, "ACTIVE STRATEGY ENGINE", DATA_SOURCE_UNAVAILABLE)
        outer.pack(fill="x", pady=(0, 10))
        body = card_body(outer)
        self._lbl_active = ttk.Label(body, text="--", style="CardBody.TLabel")
        self._lbl_active.pack(anchor="w")
        self._lbl_detail = ttk.Label(body, text="--", style="CardMono.TLabel", wraplength=820)
        self._lbl_detail.pack(anchor="w", pady=(4, 0))

        unavail_outer, _ = make_card(self, "STRATEGY CATALOG & PARAMETER TUNING", DATA_SOURCE_UNAVAILABLE)
        unavail_outer.pack(fill="both", expand=True)
        ubody = card_body(unavail_outer)
        ttk.Label(
            ubody,
            text="Multi-strategy switching and parameter tuning are NOT IMPLEMENTED in this release.",
            style="CardBody.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            ubody,
            text="The trading desk currently runs the deterministic NIFTY index/options evaluation pipeline in PAPER mode.",
            style="CardMuted.TLabel",
            wraplength=820,
        ).pack(anchor="w", pady=(4, 0))

    def render(self, snap: PaperWorkspaceSnapshot) -> None:
        _set_pill(self._pill, snap.data_source)
        self._lbl_active.configure(
            text=f"NIFTY Options Pipeline | Phase: {snap.lifecycle_phase} | Evaluation: {snap.evaluation_status}"
        )
        self._lbl_detail.configure(
            text=f"Sentiment: {snap.sentiment_bias} | Candidate: {snap.candidate_symbol} | Rationale: {snap.entry_rationale}"
        )


class PositionsOrdersView(ttk.Frame):
    """4. Positions & Orders — read-only PAPER positions and order lifecycle records."""

    def __init__(self, parent: tk.Misc, on_refresh: Callable[[], None]) -> None:
        super().__init__(parent, style="App.TFrame")
        self._on_refresh = on_refresh
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        make_screen_header(
            self,
            "Positions & Orders",
            "Read-only view of PAPER positions and order lifecycle records. Broker order mutation is disabled.",
        ).grid(row=0, column=0, sticky="ew")

        pos_outer, self._pos_pill = make_card(self, "OPEN PAPER POSITIONS", DATA_SOURCE_UNAVAILABLE)
        pos_outer.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        pos_body = card_body(pos_outer)
        self._pos_meta = ttk.Label(pos_body, text="--", style="CardMono.TLabel")
        self._pos_meta.pack(anchor="w", pady=(0, 6))
        self._pos_tree = ttk.Treeview(
            pos_body,
            columns=("symbol", "side", "qty", "entry", "mark", "pnl", "source"),
            show="headings",
            height=4,
            style="Desk.Treeview",
        )
        for col, label, width, anchor in (
            ("symbol", "Instrument", 200, "w"), ("side", "Side", 70, "w"), ("qty", "Qty", 70, "e"),
            ("entry", "Entry", 100, "e"), ("mark", "Mark", 100, "e"), ("pnl", "Unrealised P&L", 120, "e"),
            ("source", "Provenance", 140, "w"),
        ):
            self._pos_tree.heading(col, text=label)
            self._pos_tree.column(col, width=width, anchor=anchor)
        self._pos_tree.pack(fill="both", expand=True)

        ord_outer, self._ord_pill = make_card(self, "ORDER RECORDS (READ-ONLY)", DATA_SOURCE_UNAVAILABLE)
        ord_outer.grid(row=2, column=0, sticky="nsew")
        ord_body = card_body(ord_outer)
        self._ord_tree = ttk.Treeview(
            ord_body,
            columns=("order_id", "instrument", "side", "qty", "type", "status", "req", "fill", "filled", "rem", "reason", "source"),
            show="headings",
            height=9,
            style="Desk.Treeview",
        )
        for col, label, width, anchor in (
            ("order_id", "Order ID", 130, "w"), ("instrument", "Instrument", 145, "w"), ("side", "Side", 50, "w"),
            ("qty", "Qty", 45, "e"), ("type", "Type", 105, "w"), ("status", "Status", 105, "w"),
            ("req", "Req", 70, "e"), ("fill", "Fill", 70, "e"), ("filled", "Filled", 50, "e"),
            ("rem", "Rem", 45, "e"), ("reason", "Reason", 105, "w"), ("source", "Provenance", 120, "w"),
        ):
            self._ord_tree.heading(col, text=label)
            self._ord_tree.column(col, width=width, anchor=anchor)
        self._ord_tree.pack(fill="both", expand=True, pady=(0, 8))
        ActionButton(ord_body, "Refresh", self._on_refresh, variant="secondary").pack(anchor="w")

    def render(self, snap: PositionsOrdersSnapshot) -> None:
        _set_pill(self._pos_pill, snap.data_source)
        _set_pill(self._ord_pill, snap.data_source)
        err = f" | Error: {snap.error}" if snap.error else ""
        self._pos_meta.configure(
            text=f"Stop: {snap.stop_premium} | Target: {snap.target_premium} | Entry: {snap.entry_time} | Refreshed: {snap.refreshed_at.strftime('%H:%M:%S')}{err}"
        )
        for item in self._pos_tree.get_children():
            self._pos_tree.delete(item)
        for p in snap.positions:
            self._pos_tree.insert(
                "", "end",
                values=(p.symbol, p.side, p.quantity, p.entry_price, p.mark_price, p.unrealized_pnl, p.data_source),
            )
        for item in self._ord_tree.get_children():
            self._ord_tree.delete(item)
        for o in snap.orders:
            self._ord_tree.insert(
                "", "end",
                values=(
                    o.order_id, o.instrument, o.side, o.quantity, o.order_type,
                    o.status, o.requested_price, o.average_fill_price,
                    o.filled_qty, o.remaining_qty, o.rejection_reason, o.data_source,
                ),
            )


class TradeJournalView(ttk.Frame):
    """5. Trade Journal — searchable persisted PAPER trades and event inspector."""

    def __init__(self, parent: tk.Misc, on_refresh: Callable[[], None]) -> None:
        super().__init__(parent, style="App.TFrame")
        self._on_refresh = on_refresh
        self._all_trades: tuple[JournalTradeRecord, ...] = ()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        make_screen_header(
            self,
            "Trade Journal",
            "Filterable historical PAPER trades with candidate rationale, charges, slippage, and lifecycle events.",
        ).grid(row=0, column=0, sticky="ew")

        outer, self._pill = make_card(self, "PERSISTED PAPER TRADES", DATA_SOURCE_UNAVAILABLE)
        outer.grid(row=1, column=0, sticky="nsew")
        card = card_body(outer)

        bar = ttk.Frame(card, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Filter:", style="CardBody.TLabel").pack(side="left")
        self._filter_var = tk.StringVar()
        entry = tk.Entry(
            bar, textvariable=self._filter_var, bg=theme.BG_INPUT,
            fg=theme.TEXT_SILVER, insertbackground=theme.GOLD, relief="flat", width=30,
            highlightthickness=1, highlightbackground=theme.BORDER,
        )
        entry.pack(side="left", padx=8, ipady=3)
        entry.bind("<KeyRelease>", lambda _e: self._apply_filter())
        ActionButton(bar, "Refresh", self._on_refresh, variant="secondary").pack(side="right")

        self._meta_lbl = ttk.Label(card, text="--", style="CardMono.TLabel")
        self._meta_lbl.pack(anchor="w", pady=(0, 6))

        self._tree = ttk.Treeview(
            card,
            columns=("trade_id", "instrument", "dir", "qty", "entry", "exit", "gross", "charges", "net", "outcome"),
            show="headings",
            height=8,
            style="Desk.Treeview",
        )
        for col, label, width, anchor in (
            ("trade_id", "Trade ID", 105, "w"), ("instrument", "Instrument", 155, "w"), ("dir", "Dir", 45, "w"),
            ("qty", "Qty", 50, "e"), ("entry", "Entry", 75, "e"), ("exit", "Exit", 75, "e"),
            ("gross", "Gross", 75, "e"), ("charges", "Charges", 75, "e"), ("net", "Net P&L", 80, "e"),
            ("outcome", "Outcome", 85, "w"),
        ):
            self._tree.heading(col, text=label)
            self._tree.column(col, width=width, anchor=anchor)
        self._tree.pack(fill="both", expand=True, pady=(0, 8))
        self._tree.bind("<<TreeviewSelect>>", lambda _e: self._show_selected())

        self._detail_lbl = ttk.Label(
            card,
            text="Select a trade above to inspect rationale, trace ID, and lifecycle events.",
            style="CardMuted.TLabel",
            wraplength=920,
        )
        self._detail_lbl.pack(anchor="w")

    def render(self, snap: TradeJournalSnapshot) -> None:
        _set_pill(self._pill, snap.data_source)
        self._all_trades = snap.trades
        err = f" | Error: {snap.error}" if snap.error else ""
        self._meta_lbl.configure(text=f"Journal: {snap.journal_path} | Trades: {len(snap.trades)}{err}")
        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self._filter_var.get().strip().lower()
        for item in self._tree.get_children():
            self._tree.delete(item)
        for t in self._all_trades:
            hay = f"{t.trade_id} {t.instrument} {t.outcome} {t.trace_id}".lower()
            if q and q not in hay:
                continue
            self._tree.insert(
                "", "end", iid=t.trade_id,
                values=(t.trade_id, t.instrument, t.direction, t.quantity, t.entry_price, t.exit_price, t.gross_pnl, t.charges, t.net_pnl, t.outcome),
            )

    def _show_selected(self) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        match = next((t for t in self._all_trades if t.trade_id == sel[0]), None)
        if match is None:
            return
        ev_txt = " | ".join(match.events) if match.events else "No persisted events"
        self._detail_lbl.configure(
            text=(
                f"Trade {match.trade_id} (Trace: {match.trace_id} | Risk: {match.risk_decision} | "
                f"Exit: {match.exit_reason} | Slippage: {match.slippage})\n"
                f"Rationale: {match.setup_rationale}\nEvents: {ev_txt}"
            )
        )


class PerformanceView(ttk.Frame):
    """6. Performance — authoritative PAPER analytics from src.desk_ops.analytics."""

    def __init__(self, parent: tk.Misc, on_refresh: Callable[[], None]) -> None:
        super().__init__(parent, style="App.TFrame")
        self._on_refresh = on_refresh
        make_screen_header(
            self,
            "Performance",
            "PAPER-only realised performance computed directly from persisted closed trades.",
        ).pack(fill="x")

        outer, self._pill = make_card(self, "PAPER PERFORMANCE SUMMARY", DATA_SOURCE_UNAVAILABLE)
        outer.pack(fill="both", expand=True)
        card = card_body(outer)

        self._meta_lbl = ttk.Label(card, text="--", style="CardMono.TLabel")
        self._meta_lbl.pack(anchor="w", pady=(0, 8))

        self._tree = ttk.Treeview(
            card,
            columns=("metric", "value"),
            show="headings",
            height=13,
            style="Desk.Treeview",
        )
        self._tree.heading("metric", text="Performance Metric (PAPER-Only)")
        self._tree.heading("value", text="Value")
        self._tree.column("metric", width=280, anchor="w", stretch=True)
        self._tree.column("value", width=180, anchor="w", stretch=True)
        self._tree.pack(fill="both", expand=True, pady=(0, 10))

        ActionButton(card, "Refresh Analytics", self._on_refresh, variant="secondary").pack(anchor="w")

    def render(self, snap: PerformanceSnapshot) -> None:
        _set_pill(self._pill, snap.data_source)
        err = f" | Error: {snap.error}" if snap.error else ""
        self._meta_lbl.configure(
            text=f"Mode: {snap.mode} | Period: {snap.period_label} | Open excluded: {snap.open_trades_excluded}{err}"
        )
        rows = (
            ("Closed Trades", str(snap.closed_trades)),
            ("Winning / Losing / Breakeven", f"{snap.winning_trades} / {snap.losing_trades} / {snap.breakeven_trades}"),
            ("Win Rate", snap.win_rate),
            ("Total Gross P&L", snap.total_gross_pnl),
            ("Total Charges", snap.total_charges),
            ("Total Net P&L", snap.total_net_pnl),
            ("Average Winning Trade", snap.average_win),
            ("Average Losing Trade", snap.average_loss),
            ("Largest Win", snap.largest_winner),
            ("Largest Loss", snap.largest_loser),
            ("Max Drawdown", snap.max_drawdown),
            ("Profit Factor", snap.profit_factor),
        )
        for item in self._tree.get_children():
            self._tree.delete(item)
        for k, v in rows:
            self._tree.insert("", "end", values=(k, v))


class RiskConfigurationView(ttk.Frame):
    """7. Risk & Configuration — owner-approved limits and engine validation."""

    def __init__(self, parent: tk.Misc, on_command: Callable[[DeskCommand], DeskCommandResult]) -> None:
        super().__init__(parent, style="App.TFrame")
        self._on_command = on_command
        self._current_settings: dict = {}
        self._raw_payload: dict = {}

        make_screen_header(
            self,
            "Risk & Configuration",
            "Owner-approved deterministic risk limits from desk_config.json. Edits require explicit approval.",
        ).pack(fill="x")

        outer, _ = make_card(self, "OWNER-APPROVED RISK POLICY", "READ_ONLY_LOCAL")
        outer.pack(fill="both", expand=True)
        card = card_body(outer)

        self._meta_label = ttk.Label(card, text="Loading...", style="CardMono.TLabel")
        self._meta_label.pack(anchor="w", pady=(0, 8))

        self._tree = ttk.Treeview(
            card, columns=("setting", "value"), show="headings", height=10, style="Desk.Treeview"
        )
        self._tree.heading("setting", text="Risk Policy Parameter")
        self._tree.heading("value", text="Approved Value")
        self._tree.column("setting", width=260, anchor="w", stretch=True)
        self._tree.column("value", width=180, anchor="w", stretch=True)
        self._tree.pack(fill="both", expand=True, pady=(0, 10))

        btn_row = ttk.Frame(card, style="Card.TFrame")
        btn_row.pack(fill="x")
        ActionButton(
            btn_row, "Validate Active Policy via Engine", self._validate_active, variant="primary"
        ).pack(side="left")
        self._status_lbl = ttk.Label(btn_row, text="", style="CardMuted.TLabel")
        self._status_lbl.pack(side="left", padx=12)

    def render(self, cfg: RiskConfigSnapshot) -> None:
        self._current_settings = dict(cfg.settings)
        self._raw_payload = dict(cfg.raw_payload)
        if cfg.loaded:
            self._meta_label.configure(
                text=f"Environment: {cfg.environment} | owner_approved={cfg.owner_approved} | File: {cfg.config_path}"
            )
        else:
            self._meta_label.configure(text=f"Risk config unavailable ({cfg.error}): {cfg.config_path}")
        for item in self._tree.get_children():
            self._tree.delete(item)
        for key, value in cfg.settings.items():
            self._tree.insert("", "end", values=(key, str(value)))

    def _validate_active(self) -> None:
        result = self._on_command(DeskCommand(action="validate_risk_draft", payload=self._raw_payload))
        self._status_lbl.configure(text=f"[{result.status}] {result.message}")


class MarketIntelligenceView(ttk.Frame):
    """8. Market Intelligence — verified NIFTY session/candle telemetry + honest unimplemented feed notice."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, style="App.TFrame")
        make_screen_header(
            self,
            "Market Intelligence",
            "Verified NIFTY spot, candle completion, and NSE session telemetry.",
        ).pack(fill="x")

        outer, self._pill = make_card(self, "NIFTY SESSION & CANDLE TELEMETRY", DATA_SOURCE_UNAVAILABLE)
        outer.pack(fill="x", pady=(0, 10))
        body = card_body(outer)
        self._lbl_spot = ttk.Label(body, text="--", style="CardHero.TLabel")
        self._lbl_spot.pack(anchor="w")
        self._lbl_bars = ttk.Label(body, text="--", style="CardMono.TLabel", wraplength=820)
        self._lbl_bars.pack(anchor="w", pady=(6, 0))

        unavail, _ = make_card(self, "OPTIONS CHAIN IV / PCR / SENTIMENT ANALYTICS", DATA_SOURCE_UNAVAILABLE)
        unavail.pack(fill="both", expand=True)
        ubody = card_body(unavail)
        ttk.Label(
            ubody,
            text="Live options-chain IV surface and macro sentiment panels are NOT IMPLEMENTED yet.",
            style="CardBody.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            ubody,
            text="No simulated market intelligence is fabricated here.",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(4, 0))

    def render(self, snap: DashboardSnapshot) -> None:
        _set_pill(self._pill, snap.market_data_source)
        self._lbl_spot.configure(text=f"NIFTY 50  {snap.nifty_spot}   ({snap.market_session_status})")
        self._lbl_bars.configure(
            text=(
                f"Latest 1m: {snap.latest_1m_timestamp}   •   Latest 5m: {snap.latest_5m_timestamp}   •   "
                f"Freshness: {snap.candle_freshness_status}"
            )
        )


class SystemMonitoringView(ttk.Frame):
    """9. System & Monitoring — supervisor, collector, DB health, and alert log."""

    def __init__(self, parent: tk.Misc, on_command: Callable[[DeskCommand], DeskCommandResult]) -> None:
        super().__init__(parent, style="App.TFrame")
        self._on_command = on_command
        make_screen_header(
            self,
            "System & Monitoring",
            "Operational health across collector process, recovery supervisor, database persistence, and alerts.",
        ).pack(fill="x")

        outer, self._pill = make_card(self, "SYSTEM & COLLECTOR MONITORING", DATA_SOURCE_UNAVAILABLE)
        outer.pack(fill="both", expand=True)
        card = card_body(outer)

        self._summary_lbl = ttk.Label(
            card, text="Engine lifecycle is independent of this UI window.",
            style="CardMono.TLabel", wraplength=900,
        )
        self._summary_lbl.pack(anchor="w", pady=(0, 8))

        self._tree = ttk.Treeview(
            card, columns=("time", "severity", "source", "message", "provenance"),
            show="headings", height=13, style="Desk.Treeview",
        )
        for col, label, width in (
            ("time", "Timestamp", 185), ("severity", "Severity", 85), ("source", "Source", 130),
            ("message", "Message", 440), ("provenance", "Provenance", 120),
        ):
            self._tree.heading(col, text=label)
            self._tree.column(col, width=width, anchor="w")
        self._tree.pack(fill="both", expand=True, pady=(0, 10))

        ActionButton(
            card,
            "Refresh Operational Snapshot",
            lambda: self._on_command(DeskCommand(action="refresh")),
            variant="secondary",
        ).pack(anchor="w")

    def render(self, snap: DashboardSnapshot) -> None:
        _set_pill(self._pill, snap.supervisor_state)
        self._summary_lbl.configure(
            text=(
                f"Supervisor: {snap.supervisor_state} | Collector: {snap.collector_process_state} | "
                f"Feed: {snap.feed_overall_state} | DB/Persist: {snap.persistence_health_state} | "
                f"Reconcile: {snap.reconciliation_health_state}"
            )
        )
        for item in self._tree.get_children():
            self._tree.delete(item)
        for evt in snap.recent_events:
            self._tree.insert(
                "", "end",
                values=(evt.timestamp, evt.severity, evt.source, evt.message, evt.data_source),
            )


class SettingsView(ttk.Frame):
    """10. Settings — QORVEX branding, honest font detection, and local UI preferences."""

    def __init__(
        self,
        parent: tk.Misc,
        refresh_ms: int,
        ui_font: str,
        mono_font: str,
        *,
        has_inter: bool = False,
        has_ibm_plex_mono: bool = False,
    ) -> None:
        super().__init__(parent, style="App.TFrame")
        make_screen_header(
            self,
            "Settings",
            "QORVEX desktop terminal preferences, typography status, and environment configuration.",
        ).pack(fill="x")

        outer, _ = make_card(self, "QORVEX DESKTOP SETTINGS", "READ_ONLY_LOCAL")
        outer.pack(fill="both", expand=True)
        card = card_body(outer)
        font_note = (
            "Inter & IBM Plex Mono are installed and active."
            if (has_inter and has_ibm_plex_mono)
            else "Inter / IBM Plex Mono not installed on Windows; using Segoe UI & Consolas fallbacks."
        )
        for text in (
            "Product: QORVEX — Autonomous Trading System",
            "Tagline: Autonomy built on quantitative intelligence.",
            f"UI Refresh Interval: {refresh_ms} ms",
            f"Active Typography: UI={ui_font} | Monospace={mono_font}",
            f"Font Detection: {font_note}",
            "Preferences (window geometry and active section) persist to config/operator/ui_preferences.json.",
            "Brand Assets: assets/qorvex/ (SVG lockups, PNG icons, Windows .ico)",
        ):
            ttk.Label(card, text=text, style="CardBody.TLabel").pack(anchor="w", pady=4)
