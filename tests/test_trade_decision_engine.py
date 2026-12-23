"""Tests for NIFTY Trade Decision Engine v1, risk gating, persistence, IPC, and UI."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.desk_ops.nifty_intelligence import NiftyIntelligenceReport
from src.desk_ops.owner_inputs import load_desk_config_json
from src.desk_ops.trade_decision_engine import (
    DECISION_DATA_UNAVAILABLE,
    DECISION_QUALIFIED,
    DECISION_REJECTED,
    DECISION_WAIT,
    evaluate_risk_constraints,
    evaluate_trade_decision,
    list_trade_decisions,
    record_trade_decision,
)
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.qorvex_ui.main_window import QorvexMainWindow
from src.qorvex_ui.screens import (
    DashboardScreen,
    MarketIntelligenceScreen,
    StrategiesScreen,
    TradingWorkspaceScreen,
    _risk_budget_label,
)

IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[1]


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _intel(
    *,
    bias: str = "BULLISH",
    strength: str = "1.00",
    trend: str = "BULLISH",
    momentum: str = "BULLISH",
    vol: str = "0.025",
    freshness_1m: str = "FRESH",
    freshness_5m: str = "FRESH",
    quality: str = "OK",
    available: bool = True,
    last_close: str = "25780.0",
    support: str = "25700.0",
    resistance: str = "25810.0",
) -> NiftyIntelligenceReport:
    now_ist = datetime(2026, 12, 18, 15, 10, 0, tzinfo=IST)
    return NiftyIntelligenceReport(
        assessed_at=now_ist,
        available=available,
        source="POSTGRES_NIFTY_OPS (kite_websocket)",
        freshness_1m=freshness_1m,
        freshness_5m=freshness_5m,
        last_1m_at=(now_ist - timedelta(minutes=1)).isoformat(),
        last_5m_at=(now_ist - timedelta(minutes=5)).isoformat(),
        last_close=last_close,
        bias=bias,
        strength=strength,
        trend=trend,
        momentum=momentum,
        momentum_pct="0.0700",
        volatility_pct=vol,
        support=support,
        resistance=resistance,
        vwap="UNAVAILABLE",
        sentiment="UNAVAILABLE",
        strategy_assessment=f"INDEX_SETUP_{bias}",
        candidate_status="NO_SUITABLE_CANDIDATE",
        rejection_reason="NFO unavailable",
        warnings=("nfo_options_unavailable",),
        quality=quality,
    )


class TradeDecisionEngineTests(unittest.TestCase):
    def test_01_safety_gates_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_bullish_bearish_neutral_stale_and_unavailable_outcomes(self) -> None:
        cfg = load_desk_config_json(REPO_ROOT / "config" / "operator" / "desk_config.json")
        risk_ok = evaluate_risk_constraints(desk_config=cfg)
        self.assertEqual(risk_ok.status, "APPROVED")

        # Bullish QUALIFIED (index only, options still False)
        dec_bull = evaluate_trade_decision(_intel(bias="BULLISH", trend="BULLISH", momentum="BULLISH"), risk=risk_ok)
        self.assertEqual(dec_bull.final_decision, DECISION_QUALIFIED)
        self.assertEqual(dec_bull.setup_classification, "BULLISH_MOMENTUM_SETUP")
        self.assertEqual(dec_bull.confirmation_status, "CONFIRMED")
        self.assertFalse(dec_bull.executable_options_ready)

        # Bearish QUALIFIED
        dec_bear = evaluate_trade_decision(_intel(bias="BEARISH", trend="BEARISH", momentum="BEARISH"), risk=risk_ok)
        self.assertEqual(dec_bear.final_decision, DECISION_QUALIFIED)
        self.assertEqual(dec_bear.setup_classification, "BEARISH_MOMENTUM_SETUP")

        # Neutral -> WAIT
        dec_neut = evaluate_trade_decision(_intel(bias="NEUTRAL", strength="0.00", trend="NEUTRAL", momentum="NEUTRAL"), risk=risk_ok)
        self.assertEqual(dec_neut.final_decision, DECISION_WAIT)
        self.assertEqual(dec_neut.setup_classification, "NEUTRAL_NO_TRADE")

        # Bullish with stale 1m -> WAIT pending confirmation
        dec_wait = evaluate_trade_decision(_intel(bias="BULLISH", freshness_1m="STALE"), risk=risk_ok)
        self.assertEqual(dec_wait.final_decision, DECISION_WAIT)
        self.assertEqual(dec_wait.confirmation_status, "PENDING_CONFIRMATION")

        # Stale 5m -> REJECTED
        dec_stale = evaluate_trade_decision(_intel(bias="BULLISH", freshness_5m="STALE"), risk=risk_ok)
        self.assertEqual(dec_stale.final_decision, DECISION_REJECTED)

        # Unavailable -> DATA_UNAVAILABLE
        dec_unavail = evaluate_trade_decision(_intel(available=False, quality="UNAVAILABLE"), risk=risk_ok)
        self.assertEqual(dec_unavail.final_decision, DECISION_DATA_UNAVAILABLE)

    def test_03_risk_rejection_never_bypassed(self) -> None:
        cfg = load_desk_config_json(REPO_ROOT / "config" / "operator" / "desk_config.json")
        risk_rej = evaluate_risk_constraints(
            desk_config=cfg,
            trades_today=cfg.risk_settings.max_trades_per_day,
        )
        self.assertEqual(risk_rej.status, "REJECTED")
        dec = evaluate_trade_decision(_intel(bias="BULLISH", trend="BULLISH", momentum="BULLISH"), risk=risk_rej)
        self.assertEqual(dec.risk_status, "REJECTED")
        self.assertEqual(dec.final_decision, DECISION_REJECTED)
        self.assertIn("REJECTED BY RISK", dec.explanation)

    def test_04_persistence_across_restart_and_deduplication(self) -> None:
        cfg = load_desk_config_json(REPO_ROOT / "config" / "operator" / "desk_config.json")
        risk_ok = evaluate_risk_constraints(desk_config=cfg)
        dec = evaluate_trade_decision(_intel(bias="BULLISH"), risk=risk_ok)
        with tempfile.TemporaryDirectory() as td:
            journal = Path(td) / "paper_session.sqlite"
            self.assertTrue(record_trade_decision(journal, dec))
            # Duplicate write on same inputs must be ignored
            self.assertFalse(record_trade_decision(journal, dec))
            rows = list_trade_decisions(journal)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].decision_id, dec.decision_id)
            self.assertEqual(rows[0].final_decision, DECISION_QUALIFIED)

    def test_05_ipc_and_ui_screens_render_decision(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
                remote = RemoteDeskEngineBoundary(url, local_boundary=local_ro)
                dec_snap = remote.read_trade_decision()
                self.assertIn(
                    dec_snap.current.final_decision,
                    (DECISION_WAIT, DECISION_QUALIFIED, DECISION_REJECTED, DECISION_DATA_UNAVAILABLE),
                )

                dash_snap = local_ro.read_dashboard()
                paper_snap = local_ro.read_paper_workspace()
                intel_snap = remote.read_nifty_intelligence()

                tw = TradingWorkspaceScreen(root, lambda c: None, lambda: None, read_bars_fn=local_ro.read_completed_bars)  # type: ignore[arg-type]
                tw.render(paper_snap, decision=dec_snap)
                self.assertIn(dec_snap.current.explanation, tw.lbl_rationale.text())

                mi = MarketIntelligenceScreen()
                mi.render(dash_snap, intel=intel_snap, decision=dec_snap)
                self.assertIn(dec_snap.current.explanation, mi.lbl_explanation.text())
            finally:
                server.stop()

    def test_06_ui_refresh_does_not_create_decisions(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
                remote = RemoteDeskEngineBoundary(url, local_boundary=local_ro)
                self.assertEqual(len(list_trade_decisions(journal)), 0)
                remote.read_trade_decision()
                local_ro.read_trade_decision()
                self.assertEqual(len(list_trade_decisions(journal)), 0)
                win = QorvexMainWindow(
                    boundary=remote,
                    journal_path=journal,
                    preferences_path=root / "prefs.json",
                    project_root=root,
                )
                try:
                    win.refresh()
                    self.assertEqual(len(list_trade_decisions(journal)), 0)
                finally:
                    win.close()
            finally:
                server.stop()

    def test_07_unified_decision_state_across_screens_and_historical_distinction(self) -> None:
        _ensure_qapp()
        cfg = load_desk_config_json(REPO_ROOT / "config" / "operator" / "desk_config.json")
        risk_ok = evaluate_risk_constraints(desk_config=cfg)
        hist_qualified = evaluate_trade_decision(
            _intel(bias="BULLISH", trend="BULLISH", momentum="BULLISH", freshness_5m="FRESH"),
            risk=risk_ok,
        )
        cur_rejected = evaluate_trade_decision(
            _intel(bias="BULLISH", trend="BULLISH", momentum="BULLISH", freshness_5m="STALE"),
            risk=risk_ok,
        )
        self.assertEqual(hist_qualified.final_decision, DECISION_QUALIFIED)
        self.assertEqual(cur_rejected.final_decision, DECISION_REJECTED)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            record_trade_decision(journal, hist_qualified)

            local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
            dash_snap = local_ro.read_dashboard()
            paper_snap = local_ro.read_paper_workspace()
            perf_snap = local_ro.read_performance()
            intel_snap = local_ro.read_nifty_intelligence()
            dec_snap = local_ro.read_trade_decision()

            from src.desktop_app.models import TradeDecisionSnapshot, TradeDecisionView

            def _view(r):
                return TradeDecisionView(
                    decision_id=r.decision_id,
                    evaluated_at=r.evaluated_at,
                    candle_timestamp_1m=r.candle_timestamp_1m,
                    candle_timestamp_5m=r.candle_timestamp_5m,
                    market_bias=r.market_bias,
                    regime=r.regime,
                    setup_classification=r.setup_classification,
                    confirmation_status=r.confirmation_status,
                    passed_conditions=r.passed_conditions,
                    failed_conditions=r.failed_conditions,
                    invalidation_conditions=r.invalidation_conditions,
                    risk_status=r.risk_status,
                    risk_summary=r.risk_summary,
                    final_decision=r.final_decision,
                    explanation=r.explanation,
                    executable_options_ready=r.executable_options_ready,
                )

            unified_dec = TradeDecisionSnapshot(
                current=_view(cur_rejected),
                history=(_view(hist_qualified),),
                error=None,
            )

            dash = DashboardScreen(root, read_bars_fn=local_ro.read_completed_bars)
            dash.render(dash_snap, paper_snap, perf_snap, journal, intel=intel_snap, decision=unified_dec)
            self.assertIn("Risk Budget Check: PASSED", dash.lbl_dd_meta.text())
            self.assertIn("REJECTED", dash.mi_matrix._cells["Current Decision"].text())
            self.assertEqual(dash.mi_matrix._cells["Current Setup"].text(), cur_rejected.setup_classification)

            tw = TradingWorkspaceScreen(root, lambda c: None, lambda: None, read_bars_fn=local_ro.read_completed_bars)  # type: ignore[arg-type]
            tw.render(paper_snap, decision=unified_dec)
            self.assertIn(cur_rejected.explanation, tw.lbl_rationale.text())
            self.assertNotIn("NONE (NONE)", tw.rsk_matrix._cells["Policy Risk Eval"].text())
            self.assertIn("Risk Budget Check: PASSED", tw.rsk_matrix._cells["Policy Risk Eval"].text())
            self.assertIn("PENDING", tw.rsk_matrix._cells["Session Confirm"].text())
            self.assertIn("Risk Summary:", tw.lbl_rsk_summary.text())
            self.assertTrue(tw.lbl_rsk_summary.wordWrap())
            self.assertIn("REJECTED", tw.ctx_matrix._cells["Current Decision"].text())
            self.assertIn("HIST QUALIFIED", tw.ctx_matrix._cells["Hist. Qualified"].text())

            st = StrategiesScreen()
            st.render(paper_snap, decision=unified_dec)
            self.assertIn(cur_rejected.explanation, st.lbl_active.text())

            mi = MarketIntelligenceScreen()
            mi.render(dash_snap, intel=intel_snap, decision=unified_dec)
            self.assertIn(cur_rejected.explanation, mi.lbl_explanation.text())
            self.assertIn("HIST QUALIFIED", mi.strat_matrix._cells["Last Hist. Qualified"].text())

    def test_08_explicit_evaluation_cycle_persists_while_get_polling_does_not(self) -> None:
        import json
        import urllib.request

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                # Repeated GET polling must not create decision rows
                for _ in range(3):
                    with urllib.request.urlopen(f"{url}/api/decision", timeout=3.0) as resp:
                        self.assertEqual(resp.status, 200)
                        body = json.loads(resp.read().decode("utf-8"))
                        self.assertIn("current", body)
                self.assertEqual(len(list_trade_decisions(journal)), 0)

                # Explicit evaluation cycle (POST /api/decision/evaluate) persists and deduplicates
                for _ in range(2):
                    req = urllib.request.Request(f"{url}/api/decision/evaluate", data=b"{}", method="POST")
                    with urllib.request.urlopen(req, timeout=3.0) as resp:
                        self.assertEqual(resp.status, 200)
                        body = json.loads(resp.read().decode("utf-8"))
                        self.assertGreaterEqual(len(body.get("history", [])), 1)
                self.assertEqual(len(list_trade_decisions(journal)), 1)
            finally:
                server.stop()

    def test_09_qorvex_main_window_unified_decision_across_all_four_screens(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
                remote = RemoteDeskEngineBoundary(url, local_boundary=local_ro)
                dec = remote.read_trade_decision().current
                win = QorvexMainWindow(
                    boundary=remote,
                    journal_path=journal,
                    preferences_path=root / "prefs.json",
                    project_root=root,
                )
                try:
                    win.refresh()
                    self.assertEqual(len(list_trade_decisions(journal)), 0)
                    # Trading Workspace
                    self.assertEqual(
                        win.trade_screen.ctx_matrix._cells["Current Setup"].text(),
                        dec.setup_classification,
                    )
                    self.assertIn(
                        dec.final_decision,
                        win.trade_screen.ctx_matrix._cells["Current Decision"].text(),
                    )
                    self.assertIn(
                        _risk_budget_label(dec.risk_status),
                        win.trade_screen.rsk_matrix._cells["Policy Risk Eval"].text(),
                    )
                    self.assertNotIn("NONE (NONE)", win.trade_screen.rsk_matrix._cells["Policy Risk Eval"].text())
                    self.assertIn("PENDING", win.trade_screen.rsk_matrix._cells["Session Confirm"].text())
                    self.assertIn(dec.risk_summary, win.trade_screen.lbl_rsk_summary.text())
                    self.assertIn(dec.explanation, win.trade_screen.lbl_rationale.text())
                    # Strategies
                    self.assertIn(
                        dec.setup_classification,
                        win.strat_screen.pipe_matrix._cells["Evaluation Status"].text(),
                    )
                    self.assertIn(
                        dec.final_decision,
                        win.strat_screen.pipe_matrix._cells["Evaluation Status"].text(),
                    )
                    self.assertEqual(
                        win.strat_screen.pipe_matrix._cells["Sentiment Bias"].text(),
                        dec.market_bias,
                    )
                    self.assertIn(dec.explanation, win.strat_screen.lbl_active.text())
                    # Market Intelligence
                    self.assertEqual(
                        win.mkt_intel_screen.strat_matrix._cells["Current Setup"].text(),
                        dec.setup_classification,
                    )
                    self.assertIn(
                        dec.final_decision,
                        win.mkt_intel_screen.strat_matrix._cells["Current Decision"].text(),
                    )
                    self.assertIn(dec.explanation, win.mkt_intel_screen.lbl_explanation.text())
                finally:
                    win.close()
            finally:
                server.stop()


if __name__ == "__main__":
    unittest.main()
