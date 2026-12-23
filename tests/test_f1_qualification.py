"""F1-C/D/E: chart settlement display, provisional analysis vs qualification. Synthetic data only."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desktop_app.boundary import LocalDeskEngineBoundary, qualification_view_from_payload
from src.desktop_app.models import CompletedBarItem, QualificationView, TradeDecisionSnapshot
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.qorvex_ui.screens import _provisional_plan_entry, _qualification_entry
from src.qorvex_ui.widgets import FinancialCandlestickChart, candle_style, settlement_summary
from src.settlement import KIND_HISTORICAL, CandleKey, CandleObservation, Ohlc, assess_candle
from src.settlement.display import annotate_bar_states
from src.settlement.qualification import (
    OUTCOME_NO_OPPORTUNITY,
    OUTCOME_POTENTIAL,
    OUTCOME_QUALIFIED,
    OUTCOME_WAIT,
    SIZING_NOT_APPLICABLE,
    TARGET_UNAVAILABLE,
    HistoricalEvidence,
    PaperQualificationError,
    UnavailableSettlementProvider,
    assert_paper_eligible,
    provisional_plan,
    qualify_decision,
)

from tests import isolation

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 22, 11, 0, 30, tzinfo=IST)
ANCHOR_1M = datetime(2026, 12, 22, 10, 55, tzinfo=IST)
ANCHOR_5M = datetime(2026, 12, 22, 10, 50, tzinfo=IST)
PRICES = Ohlc("25600", "25610", "25590", "25605")


def setUpModule() -> None:
    isolation.install()


def _qt_app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv)


def _decision(final: str = "QUALIFIED", setup: str = "BULLISH_MOMENTUM_SETUP", risk: str = "APPROVED"):
    return SimpleNamespace(
        final_decision=final,
        setup_classification=setup,
        risk_status=risk,
        failed_conditions=("confirmation_strength_below_minimum",) if final == "WAIT" else (),
        candle_timestamp_1m=ANCHOR_1M.isoformat(),
        candle_timestamp_5m=ANCHOR_5M.isoformat(),
    )


def _intel(last_close="25605", support="25580", resistance="25640"):
    return SimpleNamespace(last_close=last_close, support=support, resistance=resistance)


class _Provider:
    """Builds genuine lifecycle assessments: settled when two matching historical observations exist."""

    def __init__(self, settled: bool, unsettled_count: int = 0) -> None:
        self.settled = settled
        self.unsettled_count = unsettled_count

    def assess_inputs(self, timeframe, anchor, count):
        step = timedelta(minutes=1 if timeframe == "1m" else 5)
        out = []
        for i in range(count):
            key = CandleKey("NIFTY", timeframe, anchor - step * (count - 1 - i))
            obs = []
            if self.settled and i >= self.unsettled_count:
                t = key.close_time + timedelta(seconds=130)
                obs = [CandleObservation(key, PRICES, t + timedelta(seconds=70 * n), "kite_historical", KIND_HISTORICAL)
                       for n in range(2)]
            out.append(assess_candle(key, obs, now=NOW + timedelta(hours=1)))
        return out


class QualificationOutcomeTests(unittest.TestCase):
    def test_settled_inputs_and_gates_qualify(self) -> None:
        r = qualify_decision(_decision(), provider=_Provider(settled=True), plan=provisional_plan(_decision(), _intel()))
        self.assertEqual(r.outcome, OUTCOME_QUALIFIED, r.reasons)
        self.assertTrue(r.paper_eligible)
        self.assertFalse(r.executable)
        self.assertFalse(r.to_payload()["executable"])
        assert_paper_eligible(r)

    def test_unsettled_inputs_never_qualify(self) -> None:
        for provider in (UnavailableSettlementProvider(), _Provider(settled=False), _Provider(True, unsettled_count=1)):
            r = qualify_decision(_decision(), provider=provider)
            self.assertEqual(r.outcome, OUTCOME_WAIT, provider)
            self.assertTrue(any("inputs not settled" in x for x in r.reasons))
            with self.assertRaises(PaperQualificationError):
                assert_paper_eligible(r)

    def test_unavailable_provider_explains_migration_pending(self) -> None:
        r = qualify_decision(_decision(), provider=UnavailableSettlementProvider())
        self.assertTrue(any("migration 012 pending" in x for x in r.reasons))

    def test_engine_wait_with_setup_is_potential(self) -> None:
        r = qualify_decision(_decision("WAIT"), provider=_Provider(settled=True))
        self.assertEqual(r.outcome, OUTCOME_POTENTIAL)
        self.assertIn("confirmation_strength_below_minimum", r.reasons)
        with self.assertRaises(PaperQualificationError):
            assert_paper_eligible(r)

    def test_risk_not_approved_waits(self) -> None:
        r = qualify_decision(_decision(risk="UNAPPROVED"), provider=_Provider(settled=True))
        self.assertEqual(r.outcome, OUTCOME_WAIT)
        self.assertTrue(any("risk not approved" in x for x in r.reasons))

    def test_required_historical_evidence_must_be_validated(self) -> None:
        for ev in (HistoricalEvidence(True, None, "not run"), HistoricalEvidence(True, False, "failed")):
            self.assertEqual(qualify_decision(_decision(), provider=_Provider(True), evidence=ev).outcome, OUTCOME_WAIT)
        ok = HistoricalEvidence(True, True, "validated")
        self.assertEqual(qualify_decision(_decision(), provider=_Provider(True), evidence=ok).outcome, OUTCOME_QUALIFIED)

    def test_no_opportunity_states(self) -> None:
        for final, setup in (("REJECTED", "BULLISH_MOMENTUM_SETUP"), ("DATA_UNAVAILABLE", "NONE"),
                             ("WAIT", "NEUTRAL_NO_TRADE"), ("QUALIFIED", "NEUTRAL_NO_TRADE")):
            r = qualify_decision(_decision(final, setup), provider=_Provider(True))
            self.assertEqual(r.outcome, OUTCOME_NO_OPPORTUNITY, (final, setup))
            self.assertIsNone(r.plan)

    def test_missing_input_timestamp_is_not_settled(self) -> None:
        d = _decision()
        d.candle_timestamp_5m = "NOT AVAILABLE"
        self.assertEqual(qualify_decision(d, provider=_Provider(True)).outcome, OUTCOME_WAIT)

    def test_paper_guard_rejects_foreign_objects(self) -> None:
        with self.assertRaises(PaperQualificationError):
            assert_paper_eligible(SimpleNamespace(outcome=OUTCOME_QUALIFIED, inputs=()))


class ProvisionalPlanTests(unittest.TestCase):
    def test_bullish_and_bearish_plans_are_labelled_provisional(self) -> None:
        long = provisional_plan(_decision(), _intel())
        self.assertEqual((long.label, long.direction, long.entry, long.stop, long.risk_points),
                         ("PROVISIONAL", "LONG", "25605", "25580", "25"))
        short = provisional_plan(_decision(setup="BEARISH_MOMENTUM_SETUP"), _intel())
        self.assertEqual((short.direction, short.stop, short.risk_points), ("SHORT", "25640", "35"))
        for plan in (long, short):
            self.assertEqual(plan.target, TARGET_UNAVAILABLE)
            self.assertEqual(plan.sizing, SIZING_NOT_APPLICABLE)

    def test_no_plan_without_valid_levels(self) -> None:
        self.assertIsNone(provisional_plan(_decision(), _intel(support="UNAVAILABLE")))
        self.assertIsNone(provisional_plan(_decision(), _intel(support="25700")))
        self.assertIsNone(provisional_plan(_decision(setup="NEUTRAL_NO_TRADE"), _intel()))
        self.assertIsNone(provisional_plan(_decision(), None))


def _bar(ts: datetime, tf: str = "1m", **kw) -> CompletedBarItem:
    return CompletedBarItem(timestamp=ts.isoformat(), open=25600.0, high=25610.0, low=25590.0, close=25605.0,
                            volume=0, source="kite_live", timeframe=tf, **kw)


class ChartSettlementDisplayTests(unittest.TestCase):
    def test_annotation_is_immediate_and_preserves_every_bar(self) -> None:
        bars = [_bar(NOW.replace(second=0) - timedelta(minutes=m)) for m in (5, 2, 1)]
        out = annotate_bar_states(bars, now=NOW)
        self.assertEqual([b.timestamp for b in out], [b.timestamp for b in bars])
        self.assertEqual([b.settlement_state for b in out], ["SETTLEMENT_PENDING", "PROVISIONAL", "PROVISIONAL"])
        self.assertEqual(out[-1].settlement_age_s, 30.0)

    def test_annotation_uses_verified_lookup_and_passes_malformed_bars(self) -> None:
        good = _bar(NOW.replace(second=0) - timedelta(minutes=10))
        bad = CompletedBarItem("not-a-time", 1, 1, 1, 1, 0, "x", "1m")
        settled = _Provider(True).assess_inputs("1m", datetime.fromisoformat(good.timestamp), 1)[0]
        out = annotate_bar_states([bad, good], now=NOW + timedelta(hours=1), lookup=lambda k: settled)
        self.assertIsNone(out[0].settlement_state)
        self.assertEqual(out[1].settlement_state, "SETTLED")

    def test_candle_styles(self) -> None:
        self.assertEqual(candle_style("PROVISIONAL"), (None, True))
        self.assertEqual(candle_style("SUPERSEDED"), ("gold", False))
        self.assertEqual(candle_style("CORRECTED"), ("amber", False))
        self.assertEqual(candle_style("SETTLEMENT_UNSTABLE"), ("amber", False))
        for s in ("SETTLED", "SETTLEMENT_PENDING", None):
            self.assertEqual(candle_style(s), (None, False))

    def test_chart_shows_live_candle_immediately_with_status(self) -> None:
        _qt_app()
        chart = FinancialCandlestickChart("no data")
        bars = annotate_bar_states([_bar(NOW.replace(second=0) - timedelta(minutes=m)) for m in (3, 1)], now=NOW)
        chart.set_bars(bars, force_fit=True)
        self.assertEqual(len(chart._bars), 2)
        self.assertEqual(chart._bars[-1].settlement_state, "PROVISIONAL")
        self.assertIn("PROVISIONAL (age 30s)", chart._settlement_lbl.text())
        later = annotate_bar_states(bars, now=NOW + timedelta(seconds=5))
        chart.set_bars(later)
        self.assertIn("age 35s", chart._settlement_lbl.text())
        settled = annotate_bar_states(bars, now=NOW + timedelta(minutes=5))
        chart.set_bars(settled)
        self.assertEqual(chart._bars[-1].settlement_state, "SETTLEMENT_PENDING")

    def test_unannotated_bars_still_render(self) -> None:
        _qt_app()
        chart = FinancialCandlestickChart("no data")
        chart.set_bars([_bar(NOW.replace(second=0))], force_fit=True)
        self.assertEqual(len(chart._bars), 1)
        self.assertEqual(settlement_summary(chart._bars), "Settlement: NOT ANNOTATED")


class BoundaryMappingTests(unittest.TestCase):
    def test_payload_round_trip(self) -> None:
        r = qualify_decision(_decision(), provider=UnavailableSettlementProvider(),
                             plan=provisional_plan(_decision(), _intel()))
        view = qualification_view_from_payload(r.to_payload())
        self.assertEqual(view.outcome, OUTCOME_WAIT)
        self.assertFalse(view.executable)
        self.assertEqual(dict(view.plan)["label"], "PROVISIONAL")
        self.assertEqual(dict(view.plan)["target"], TARGET_UNAVAILABLE)
        for bad in (None, {}, {"outcome": 3}, "x"):
            self.assertIsNone(qualification_view_from_payload(bad))
        forged = qualification_view_from_payload({"outcome": "QUALIFIED", "executable": True})
        self.assertFalse(forged.executable)

    def test_local_fallback_reports_qualification_without_real_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            isolation.assert_outside_protected(self, root)
            snap = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: NOW).read_trade_decision()
            self.assertIsNotNone(snap.qualification)
            self.assertNotEqual(snap.qualification.outcome, OUTCOME_QUALIFIED)

    def test_remote_maps_engine_payload_and_tolerates_old_engines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            isolation.assert_outside_protected(self, root)
            local = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: NOW)
            remote = RemoteDeskEngineBoundary("http://127.0.0.1:9", local_boundary=local, timeout_seconds=0.2,
                                              now_fn=lambda: NOW)
            current = {"decision_id": "d1", "final_decision": "QUALIFIED", "setup_classification": "BULLISH_MOMENTUM_SETUP"}
            payload = qualify_decision(_decision(), provider=UnavailableSettlementProvider()).to_payload()
            remote._request_json = lambda method, path, *a, **k: (200, {"current": current, "history": [], "qualification": payload})
            self.assertEqual(remote.read_trade_decision().qualification.outcome, OUTCOME_WAIT)
            remote._request_json = lambda method, path, *a, **k: (200, {"current": current, "history": []})
            self.assertIsNone(remote.read_trade_decision().qualification)
            bars = {"bars": [{"timestamp": NOW.replace(second=0).isoformat(), "open": 1, "high": 1, "low": 1,
                              "close": 1, "timeframe": "1m"}]}
            remote._request_json = lambda method, path, *a, **k: (200, bars)
            self.assertEqual(remote.read_completed_bars("1m").bars[0].settlement_state, "PROVISIONAL")


class EngineDecisionPayloadTests(unittest.TestCase):
    def test_decision_endpoint_adds_qualification_from_single_intelligence_evaluation(self) -> None:
        import json
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from unittest.mock import patch

        from src.desk_ops import live_paper_app_server as srv_mod

        intel_calls = []

        def fake_cycle(**kwargs):
            intel = _intel()
            intel_calls.append(1)
            kwargs["intel_sink"](intel)
            d = _decision()
            for f in ("decision_id", "evaluated_at", "market_bias", "regime", "confirmation_status",
                      "risk_summary", "explanation"):
                setattr(d, f, "x")
            d.passed_conditions, d.invalidation_conditions, d.executable_options_ready = (), (), False
            return d, ()

        app = SimpleNamespace(paths=SimpleNamespace(journal=None, desk_config=None), snapshot=lambda: {})
        server = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.make_handler(app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with patch.object(srv_mod, "run_trade_decision_cycle", side_effect=fake_cycle), \
                 patch.object(srv_mod, "evaluate_live_nifty_intelligence", side_effect=AssertionError("extra eval")):
                url = f"http://127.0.0.1:{server.server_address[1]}/api/decision"
                data = json.loads(urllib.request.urlopen(url, timeout=5).read())
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(len(intel_calls), 1)
        q = data["qualification"]
        self.assertEqual(q["outcome"], OUTCOME_WAIT)
        self.assertFalse(q["executable"])
        self.assertEqual((q["plan"]["label"], q["plan"]["entry"], q["plan"]["stop"]), ("PROVISIONAL", "25605", "25580"))


class ScreenRowTests(unittest.TestCase):
    def _snap(self, q: QualificationView | None) -> TradeDecisionSnapshot:
        return TradeDecisionSnapshot(current=SimpleNamespace(), qualification=q)

    def test_rows(self) -> None:
        self.assertEqual(_qualification_entry(None)[2], "UNAVAILABLE")
        self.assertEqual(_provisional_plan_entry(self._snap(None))[1], "NONE")
        q = QualificationView("WAIT", "QUALIFIED", reasons=("inputs not settled: 1m",),
                              plan=(("label", "PROVISIONAL"), ("direction", "LONG"), ("entry", "1"),
                                    ("stop", "0.5"), ("target", TARGET_UNAVAILABLE)))
        key, text, kind = _qualification_entry(self._snap(q))
        self.assertEqual((key, kind), ("Qualification", "WARN"))
        self.assertIn("not an order", text)
        self.assertIn("PROVISIONAL LONG", _provisional_plan_entry(self._snap(q))[1])


class SafetyTests(unittest.TestCase):
    def test_gates_unchanged(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
