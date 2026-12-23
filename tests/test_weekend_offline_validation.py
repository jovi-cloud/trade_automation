"""Weekend Offline Operational Validation Suite (OFFLINE_REPLAY_AND_FIXTURE_ONLY).

Validates engine API health, UI/engine reconnection, continuous replay-based
decision-cycle persistence & deduplication, market open/close/weekend transitions,
and stale/unavailable-data handling using isolated fixtures only.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
import urllib.request
from zoneinfo import ZoneInfo

from src.desk_ops.decision_validation_harness import replay_historical_decisions
from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence
from src.desk_ops.ops_bars_reader import LiveBarsResult
from src.desk_ops.trade_decision_engine import (
    DECISION_DATA_UNAVAILABLE,
    DECISION_REJECTED,
    evaluate_risk_constraints,
    evaluate_trade_decision,
    list_trade_decisions,
    record_trade_decision,
)
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.market_data.models import MarketBar
from tests.test_historical_decision_validation import _multi_regime_series

IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[1]
DESK_CONFIG = REPO_ROOT / "config" / "operator" / "desk_config.json"


class WeekendOfflineValidationTests(unittest.TestCase):
    def test_01_safety_gates_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_engine_api_health_and_ui_reconnection_offline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qorvex_wknd_api_", ignore_cleanup_errors=True) as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            app1 = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            srv1 = LivePaperAppServer(app1, host="127.0.0.1", port=0)
            url1 = srv1.start()
            local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
            remote = RemoteDeskEngineBoundary(url1, local_boundary=local_ro)

            with urllib.request.urlopen(f"{url1}/api/health", timeout=3.0) as resp:
                self.assertEqual(resp.status, 200)
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "OK")
                self.assertFalse(health["real_execution_available"])
                self.assertFalse(health["order_mutation_enabled"])

            dash_ok = remote.read_dashboard()
            self.assertIn("REMOTE", dash_ok.trading_engine_status)

            # Simulate engine interruption -> UI sees DISCONNECTED
            srv1.stop()
            dash_down = remote.read_dashboard()
            self.assertIn("DISCONNECTED", dash_down.trading_engine_status)
            dec_down = remote.read_trade_decision()
            self.assertEqual(dec_down.current.final_decision, DECISION_DATA_UNAVAILABLE)

            # Restart engine on same SQLite journal -> reconnects cleanly
            app2 = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            srv2 = LivePaperAppServer(app2, host="127.0.0.1", port=0)
            url2 = srv2.start()
            try:
                remote2 = RemoteDeskEngineBoundary(url2, local_boundary=local_ro)
                dash_reconn = remote2.read_dashboard()
                self.assertIn("REMOTE", dash_reconn.trading_engine_status)
                self.assertEqual(len(list_trade_decisions(journal)), 0)
            finally:
                srv2.stop()

    def test_03_continuous_replay_decision_persistence_and_deduplication(self) -> None:
        b1, b5 = _multi_regime_series()
        summary = replay_historical_decisions(b1, b5, desk_config_path=DESK_CONFIG)
        with tempfile.TemporaryDirectory(prefix="qorvex_wknd_replay_", ignore_cleanup_errors=True) as td:
            journal = Path(td) / "replay.sqlite"
            # Reconstruct TradeDecisionRecord for each replay step and persist twice
            # to verify unique persistence and duplicate prevention per 5m bar.
            from src.desk_ops.trade_decision_engine import TradeDecisionRecord

            inserted = 0
            for st in summary.steps[:15]:
                rec = TradeDecisionRecord(
                    decision_id=st.decision_id,
                    evaluated_at=st.evaluated_at,
                    candle_timestamp_1m=st.candle_timestamp_1m,
                    candle_timestamp_5m=st.candle_timestamp_5m,
                    market_bias=st.bias,
                    regime=f"TREND:{st.trend}|MOM:{st.momentum}|VOL:{st.volatility_pct}%",
                    setup_classification=st.setup_classification,
                    confirmation_status=st.confirmation_status,
                    passed_conditions=(),
                    failed_conditions=st.failed_conditions,
                    invalidation_conditions=(),
                    risk_status=st.risk_status,
                    risk_summary="replay",
                    final_decision=st.final_decision,
                    explanation=st.explanation,
                    executable_options_ready=False,
                )
                if record_trade_decision(journal, rec):
                    inserted += 1
                # Repeat same step -> must be deduplicated
                self.assertFalse(record_trade_decision(journal, rec))
            self.assertEqual(inserted, 15)
            self.assertEqual(len(list_trade_decisions(journal, limit=50)), 15)

    def test_04_market_open_close_weekend_and_stale_transitions(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qorvex_wknd_cal_", ignore_cleanup_errors=True) as td:
            root = Path(td)
            (root / "config").mkdir(parents=True, exist_ok=True)
            import shutil

            shutil.copy2(REPO_ROOT / "config" / "nse_calendar.json", root / "config" / "nse_calendar.json")
            journal = root / "cal.sqlite"
            checks = [
                (datetime(2026, 12, 18, 9, 14, 0, tzinfo=IST), "CLOSED"),
                (datetime(2026, 12, 18, 9, 15, 0, tzinfo=IST), "OPEN"),
                (datetime(2026, 12, 18, 15, 29, 0, tzinfo=IST), "OPEN"),
                (datetime(2026, 12, 18, 15, 30, 0, tzinfo=IST), "CLOSED"),
                (datetime(2026, 12, 19, 11, 0, 0, tzinfo=IST), "CLOSED"),  # Saturday weekend
            ]
            for ts, expected_substr in checks:
                status_file = root / "logs" / "nifty_collector_status.jsonl"
                status_file.parent.mkdir(parents=True, exist_ok=True)
                status_file.write_text(
                    json.dumps(
                        {
                            "event": "status",
                            "status": {
                                "connected": True,
                                "last_tick_at": (ts - timedelta(seconds=2)).isoformat(),
                                "accepted_ticks": 10,
                            },
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                b = LocalDeskEngineBoundary(project_root=root, journal_path=journal, now_fn=lambda t=ts: t)
                snap = b.read_dashboard()
                self.assertIn(expected_substr, snap.market_session_status, msg=f"Failed at {ts.isoformat()}")

            # Weekend stale & unavailable data must never produce QUALIFIED
            weekend_now = datetime(2026, 12, 19, 11, 0, 0, tzinfo=IST)
            b1, b5 = _multi_regime_series()
            r1 = LiveBarsResult("NIFTY", "1m", tuple(b1[-15:]), "REPLAY_FIXTURE", "fixture", b1[-1].timestamp, 70000.0, "STALE")
            r5 = LiveBarsResult("NIFTY", "5m", tuple(b5[-15:]), "REPLAY_FIXTURE", "fixture", b5[-1].timestamp, 70000.0, "STALE")
            r5_unavail = LiveBarsResult("NIFTY", "5m", (), "REPLAY_FIXTURE", "UNAVAILABLE", None, None, "UNAVAILABLE", "Weekend closed")
            risk_ok = evaluate_risk_constraints(desk_config_path=DESK_CONFIG)
            self.assertEqual(
                evaluate_trade_decision(
                    evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5, now=weekend_now, record_history=False),
                    risk=risk_ok,
                    now=weekend_now,
                ).final_decision,
                DECISION_REJECTED,
            )
            self.assertEqual(
                evaluate_trade_decision(
                    evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5_unavail, now=weekend_now, record_history=False),
                    risk=risk_ok,
                    now=weekend_now,
                ).final_decision,
                DECISION_DATA_UNAVAILABLE,
            )


if __name__ == "__main__":
    unittest.main()
