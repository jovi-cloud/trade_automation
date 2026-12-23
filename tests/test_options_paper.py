"""Offline tests for the options paper service and in-memory repository.

SYNTHETIC_TEST only. Settings, stops, targets, costs and contracts are test fixtures,
not owner-approved limits or real charges. No database, Kite or live feed is used.
"""

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from src.operational_risk import option_sizing as sz
from src.options_paper import service as svc
from src.options_paper.repository import DuplicateKeyError, InMemoryOptionsPaperRepository
from src.risk.config import TradeCosts
from tests.test_options_engine import NOW, _contract, _quote

COSTS = TradeCosts(Decimal("10"), Decimal("5"))  # SYNTHETIC_TEST
SETTINGS = sz.RiskSettings(
    per_trade_risk=Decimal("1000"), daily_loss_ceiling=Decimal("3000"), max_trades_per_day=3,
    max_open_positions=1, max_exposure=Decimal("100000"), max_spread_pct=Decimal("2"),
    min_volume=100, max_quote_age_seconds=10, max_metadata_age_days=7,
)
BOUNDS = sz.RiskSettingBounds(
    per_trade_risk=(Decimal("100"), Decimal("5000")), daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
    max_trades_per_day=(1, 10), max_open_positions=(1, 3), max_exposure=(Decimal("10000"), Decimal("500000")),
    max_spread_pct=(Decimal("0.5"), Decimal("5")), min_volume=(1, 1000),
    max_quote_age_seconds=(1, 30), max_metadata_age_days=(1, 30),
)
CE = _contract(22100, "CE")
ENTRY_BID, ENTRY_ASK = "50.00", "50.10"  # mid 50.05
STOP_PRICE = Decimal("45")
MAX_AGE = 300


def _decision(contract=CE):
    q = _quote(contract, ENTRY_BID, ENTRY_ASK)
    return sz.size_option_trade(
        candidate_id="T1", contract=contract, quote=q, entry_premium=Decimal("50.05"),
        stop_premium=STOP_PRICE, settings=SETTINGS, bounds=BOUNDS, cost_per_lot=COSTS, now=NOW,
        trades_today=0, open_positions=0, daily_realized_loss=Decimal("0"), open_exposure=Decimal("0"),
    )


def _stop(price=STOP_PRICE, set_at=NOW, source="SYNTHETIC_TEST", symbol=CE.symbol):
    return svc.ManualStop(price, source, set_at, symbol)


def _admit(led, *, stop=None, target=None, trace="T1"):
    d = _decision()
    return led.admit(trace, d, entry_time=NOW, stop=stop or _stop(), target=target,
                     cost_per_lot=COSTS, option_type="CE", max_stop_age_seconds=MAX_AGE)


class StopValidationTests(unittest.TestCase):
    def _v(self, stop, entry=Decimal("50.05"), max_age=MAX_AGE, now=NOW):
        return svc.validate_stop(stop, contract_symbol=CE.symbol, entry_premium=entry, now=now,
                                 max_age_seconds=max_age)

    def test_valid_stop(self):
        self.assertEqual(self._v(_stop())[0], True)

    def test_missing_price(self):
        self.assertEqual(self._v(_stop(price=None))[1], svc.STOP_MISSING)

    def test_missing_source(self):
        self.assertEqual(self._v(_stop(source=""))[1], svc.STOP_SOURCE_MISSING)

    def test_missing_timestamp(self):
        self.assertEqual(self._v(_stop(set_at=None))[1], svc.STOP_TIMESTAMP_MISSING)

    def test_contract_missing(self):
        s = svc.ManualStop(STOP_PRICE, "SYNTHETIC_TEST", NOW, None)
        self.assertEqual(self._v(s)[1], svc.STOP_CONTRACT_MISSING)

    def test_contract_mismatch(self):
        self.assertEqual(self._v(_stop(symbol="OTHER"))[1], svc.STOP_CONTRACT_MISMATCH)

    def test_freshness_bound_not_configured_fails_closed(self):
        self.assertEqual(self._v(_stop(), max_age=None)[1], svc.STOP_FRESHNESS_UNCONFIGURED)

    def test_stale_stop(self):
        self.assertEqual(self._v(_stop(set_at=NOW - timedelta(seconds=MAX_AGE + 1)))[1], svc.STOP_STALE)

    def test_future_stop(self):
        self.assertEqual(self._v(_stop(set_at=NOW + timedelta(seconds=1)))[1], svc.STOP_INVALID)

    def test_nonpositive_or_above_entry(self):
        self.assertEqual(self._v(_stop(price=Decimal("0")))[1], svc.STOP_INVALID)
        self.assertEqual(self._v(_stop(price=Decimal("50.05")))[1], svc.STOP_INVALID)

    def test_naive_timestamp_rejected(self):
        naive = datetime(2030, 1, 4, 10, 0)
        self.assertEqual(self._v(_stop(set_at=naive))[1], svc.STOP_TIMESTAMP_MISSING)


class TargetTests(unittest.TestCase):
    def test_valid_target_triggers_exit(self):
        led = svc.OptionsPaperService()
        _admit(led, target=svc.TargetInput(Decimal("60"), "SYNTHETIC_TEST"))
        ex = led.mark(Decimal("60"), NOW + timedelta(minutes=1))
        self.assertEqual(ex.exit_reason, "TARGET_PREMIUM")

    def test_no_target_means_no_target_exit(self):
        led = svc.OptionsPaperService()
        _admit(led, target=None)
        self.assertIsNone(led.mark(Decimal("200"), NOW + timedelta(minutes=1)))
        self.assertIsNotNone(led.open)

    def test_invalid_target_is_ignored_and_journaled(self):
        led = svc.OptionsPaperService()
        _admit(led, target=svc.TargetInput(Decimal("40"), "SYNTHETIC_TEST"))  # below entry
        self.assertIsNone(led.open.target_premium)
        self.assertIn(svc.TARGET_INVALID_IGNORED, [e["event"] for e in led.journal.events])
        self.assertIsNone(led.mark(Decimal("48"), NOW + timedelta(minutes=1)))  # above stop, no target exit

    def test_target_without_source_is_ignored(self):
        led = svc.OptionsPaperService()
        _admit(led, target=svc.TargetInput(Decimal("60"), None))
        self.assertIsNone(led.open.target_premium)


class MarkTests(unittest.TestCase):
    def test_invalid_prices_change_no_state(self):
        led = svc.OptionsPaperService()
        _admit(led)
        before = led.to_state()
        for bad in (Decimal("0"), Decimal("-1"), Decimal("NaN"), 50.0, None, "abc"):
            self.assertIsNone(led.mark(bad, NOW + timedelta(minutes=1)))
        self.assertEqual(led.open.trade_id, "PAPER-00001")
        self.assertEqual(
            [e for e in led.repo.list_events() if e["event"] == svc.MARK_INVALID].__len__(), 6)
        self.assertEqual(led.repo.snapshot()["trades"], before["trades"])

    def test_mark_before_entry_is_refused(self):
        led = svc.OptionsPaperService()
        _admit(led)
        self.assertIsNone(led.mark(Decimal("48"), NOW - timedelta(minutes=1)))
        self.assertIn(svc.MARK_BEFORE_ENTRY, [e["event"] for e in led.journal.events])

    def test_duplicate_mark_same_timestamp_is_ignored(self):
        led = svc.OptionsPaperService()
        _admit(led)
        at = NOW + timedelta(minutes=1)
        self.assertIsNone(led.mark(Decimal("48"), at))
        self.assertIsNone(led.mark(Decimal("48"), at))
        self.assertIn(svc.MARK_DUPLICATE, [e["event"] for e in led.journal.events])

    def test_out_of_order_mark_is_refused(self):
        led = svc.OptionsPaperService()
        _admit(led)
        self.assertIsNone(led.mark(Decimal("48"), NOW + timedelta(minutes=2)))
        self.assertIsNone(led.mark(Decimal("47"), NOW + timedelta(minutes=1)))
        self.assertIn(svc.MARK_OUT_OF_ORDER, [e["event"] for e in led.journal.events])

    def test_no_second_exit_after_close(self):
        led = svc.OptionsPaperService()
        _admit(led)
        self.assertIsNotNone(led.mark(Decimal("44"), NOW + timedelta(minutes=1)))
        self.assertIsNone(led.mark(Decimal("40"), NOW + timedelta(minutes=2)))
        self.assertEqual([e["event"] for e in led.journal.events].count("EXIT"), 1)


class PnlAndLimitTests(unittest.TestCase):
    def test_unrealised_pnl_includes_charges(self):
        led = svc.OptionsPaperService()
        _admit(led)
        qty = led.open.quantity
        lots = qty // 10
        expected = ((Decimal("52") - Decimal("50.05")) * qty - Decimal("15") * lots).quantize(Decimal("0.01"))
        self.assertEqual(led.unrealised_pnl(Decimal("52")), expected)

    def test_unrealised_is_none_without_position_or_valid_price(self):
        led = svc.OptionsPaperService()
        self.assertIsNone(led.unrealised_pnl(Decimal("52")))
        _admit(led)
        self.assertIsNone(led.unrealised_pnl(Decimal("-1")))

    def test_losing_exit_counts_toward_daily_loss(self):
        led = svc.OptionsPaperService()
        _admit(led)
        ex = led.mark(Decimal("44"), NOW + timedelta(minutes=1))
        day = NOW.date().isoformat()
        self.assertLess(ex.net_pnl, 0)
        self.assertEqual(led.daily_loss(day), -ex.net_pnl)
        self.assertEqual(led.trades_today(day), 1)

    def test_report_leaves_unrealised_unknown(self):
        led = svc.OptionsPaperService()
        _admit(led)
        report = led.daily_report(NOW.date().isoformat())
        self.assertIsNone(report["unrealised_net_pnl"])
        self.assertIsNone(report["realised_net_pnl"])
        self.assertTrue(report["journal_consistent"], report["journal_problems"])


class RepositoryTests(unittest.TestCase):
    def test_identical_event_replay_is_not_duplicated(self):
        repo = InMemoryOptionsPaperRepository()
        self.assertTrue(repo.append_event("k1", {"event": "ENTRY"}))
        self.assertFalse(repo.append_event("k1", {"event": "ENTRY"}))
        self.assertEqual(len(repo.list_events()), 1)

    def test_conflicting_event_replay_is_refused(self):
        repo = InMemoryOptionsPaperRepository()
        repo.append_event("k1", {"event": "ENTRY"})
        with self.assertRaises(DuplicateKeyError):
            repo.append_event("k1", {"event": "EXIT"})

    def test_restart_continues_sequences_without_collision(self):
        led = svc.OptionsPaperService()
        _admit(led)
        restored = svc.OptionsPaperService.from_state(led.to_state())
        self.assertEqual(restored.repo.next_trade_number(), led.repo.next_trade_number())
        restored.mark(Decimal("44"), NOW + timedelta(minutes=1))
        seqs = [e["seq"] for e in restored.repo.list_events()]
        self.assertEqual(seqs, sorted(set(seqs)))

    def test_snapshot_is_isolated_from_later_changes(self):
        led = svc.OptionsPaperService()
        _admit(led)
        state = led.to_state()
        led.mark(Decimal("44"), NOW + timedelta(minutes=1))
        self.assertEqual(state["trades"]["PAPER-00001"]["status"], "OPEN")

    def test_journal_inconsistency_is_detected(self):
        led = svc.OptionsPaperService()
        led.repo.put_trade("PAPER-00009", {
            "trade_id": "PAPER-00009", "trace_id": "T9", "status": "CLOSED", "entry_time": NOW.isoformat(),
            "exit_time": NOW.isoformat(), "net_pnl": "-10.00", "exit_reason": "STOP_PREMIUM",
        })
        report = led.daily_report(NOW.date().isoformat())
        self.assertFalse(report["journal_consistent"])
        self.assertTrue(any("missing ENTRY" in p for p in report["journal_problems"]))

    def test_candidate_to_trade_traceability(self):
        led = svc.OptionsPaperService()
        led.record_candidate("T1", {"status": "CANDIDATE"})
        _admit(led, trace="T1")
        self.assertEqual(led.repo.get_trade(led.open.trade_id)["trace_id"], "T1")
        self.assertEqual(led.repo.get_candidate("T1")["status"], "ADMITTED")
        self.assertEqual(led.repo.get_candidate("T1")["paper_trade_id"], led.open.trade_id)


class AdmissionGuardTests(unittest.TestCase):
    def test_unapproved_sizing_never_creates_position(self):
        led = svc.OptionsPaperService()
        blocked = sz.SizingDecision(False, sz.RISK_RANGE_NOT_APPROVED, "x", "T1")
        ok, reason, trade = led.admit("T1", blocked, entry_time=NOW, stop=_stop(), target=None,
                                      cost_per_lot=COSTS, option_type="CE", max_stop_age_seconds=MAX_AGE)
        self.assertFalse(ok)
        self.assertIsNone(trade)
        self.assertIsNone(led.open)

    def test_invalid_stop_never_creates_position(self):
        led = svc.OptionsPaperService()
        ok, reason, _ = _admit(led, stop=_stop(price=Decimal("60")))
        self.assertFalse(ok)
        self.assertEqual(reason, sz.STOP_INVALID)
        self.assertIsNone(led.open)


if __name__ == "__main__":
    unittest.main()
