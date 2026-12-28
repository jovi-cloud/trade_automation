"""M16.6: owner risk settings UI path, confirmation, immutable admit snapshots.

Pure/offline focused tests. No Kite, no production DB, no secrets.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.live_paper_app import LivePaperAppError, LivePaperAppPaths, LivePaperApplication
from src.market_data.data_policy import KITE_PAPER_PROHIBITED
from src.desk_ops.owner_inputs import (
    OwnerInputError,
    load_active_risk_profile,
    load_desk_config_json,
    save_desk_config_json,
)
from src.desk_ops.risk_profile import (
    RISK_SETTING_FIELDS,
    build_admission_risk_snapshot,
    empty_risk_editor_schema,
    fingerprint_profile,
)
from src.operational_risk import option_sizing as sz
from src.options_paper.service import ManualStop, OptionsPaperService
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)


def _owner_profile(**overrides) -> dict:
    base = {
        "environment": "PAPER_LIVE_DATA",
        "stop_freshness_seconds": 300,
        "max_underlying_age_seconds": 120,
        "max_quote_age_seconds": 10,
        "max_collector_evidence_age_seconds": 120,
        "risk_settings": {
            "per_trade_risk": "1000",
            "daily_loss_ceiling": "3000",
            "max_trades_per_day": 3,
            "max_open_positions": 1,
            "max_exposure": "100000",
            "max_spread_pct": "2",
            "min_volume": 100,
            "max_quote_age_seconds": 10,
            "max_metadata_age_days": 7,
        },
        "risk_bounds": {
            "per_trade_risk": ["100", "5000"],
            "daily_loss_ceiling": ["500", "10000"],
            "max_trades_per_day": [1, 10],
            "max_open_positions": [1, 3],
            "max_exposure": ["10000", "500000"],
            "max_spread_pct": ["0.5", "5"],
            "min_volume": [1, 1000],
            "max_quote_age_seconds": [1, 30],
            "max_metadata_age_days": [1, 30],
        },
        "cost_per_lot": {"transaction_costs": "10", "slippage": "5"},
    }
    base.update(overrides)
    return base


class RiskProfilePersistenceTests(unittest.TestCase):
    def test_save_and_reload_valid_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "desk_config.json"
            saved = save_desk_config_json(path, _owner_profile())
            self.assertTrue(saved["active"])
            self.assertTrue(saved["owner_approved"])
            self.assertIsNotNone(saved["risk_profile_id"])
            loaded = load_active_risk_profile(path)
            self.assertEqual(loaded["risk_profile_id"], saved["risk_profile_id"])
            self.assertEqual(loaded["fingerprint"], saved["fingerprint"])
            config = load_desk_config_json(path)
            self.assertEqual(config.risk_settings.per_trade_risk, Decimal("1000"))
            self.assertEqual(config.risk_profile_id, saved["risk_profile_id"])

    def test_incomplete_settings_are_refused_without_silent_defaults(self):
        schema = empty_risk_editor_schema()
        for name in RISK_SETTING_FIELDS:
            self.assertIsNone(schema["risk_settings"][name])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "desk_config.json"
            incomplete = _owner_profile()
            del incomplete["risk_settings"]["per_trade_risk"]
            with self.assertRaises(OwnerInputError):
                save_desk_config_json(path, incomplete)
            self.assertFalse(path.exists())

    def test_out_of_bounds_settings_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "desk_config.json"
            bad = _owner_profile()
            bad["risk_settings"]["per_trade_risk"] = "99999"
            with self.assertRaises(OwnerInputError) as ctx:
                save_desk_config_json(path, bad)
            msg = str(ctx.exception).upper()
            self.assertTrue("OUT_OF_RANGE" in msg or "SAVE_REFUSED" in msg)


class ConfirmationAndStartTests(unittest.TestCase):
    def test_start_requires_explicit_confirmation_even_when_owner_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desk = root / "desk_config.json"
            save_desk_config_json(desk, _owner_profile())
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=root / "paper.sqlite", desk_config=desk),
                confirm_live_market_data_paper=True,
                factories=None,
            )
            # JSON is approved, but confirmation step not done.
            with self.assertRaises(LivePaperAppError) as ctx:
                app.start()
            self.assertEqual(str(ctx.exception), KITE_PAPER_PROHIBITED)

    def test_confirmation_cannot_be_reused_after_profile_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desk = root / "desk_config.json"
            save_desk_config_json(desk, _owner_profile())
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=root / "paper.sqlite", desk_config=desk),
                confirm_live_market_data_paper=True,
            )
            confirmed = app.confirm_risk_profile()
            self.assertTrue(confirmed["confirmation"]["confirmed"])
            # Change profile after confirmation.
            changed = _owner_profile()
            changed["risk_settings"]["per_trade_risk"] = "1200"
            app.save_risk_profile(changed)
            self.assertIsNone(app._confirmed_risk_fingerprint)
            with self.assertRaises(LivePaperAppError) as ctx:
                app.start()
            self.assertEqual(str(ctx.exception), KITE_PAPER_PROHIBITED)


class ImmutableSnapshotTests(unittest.TestCase):
    def _contract_quote(self):
        from src.operational_risk.option_sizing import ContractMetadata, OptionQuote

        contract = ContractMetadata(
            symbol="NIFTY26MAR24000CE",
            underlying="NIFTY",
            expiry=NOW.date() + timedelta(days=10),
            strike=Decimal("24000"),
            option_type="CE",
            lot_size=25,
            multiplier=Decimal("1"),
            tick_size=Decimal("0.05"),
            as_of=NOW,
        )
        quote = OptionQuote(
            symbol=contract.symbol,
            bid=Decimal("100"),
            ask=Decimal("102"),
            volume=500,
            quote_time=NOW,
        )
        return contract, quote

    def test_admitted_trade_persists_immutable_snapshot(self):
        contract, quote = self._contract_quote()
        settings = sz.RiskSettings(
            per_trade_risk=Decimal("1000"),
            daily_loss_ceiling=Decimal("3000"),
            max_trades_per_day=3,
            max_open_positions=1,
            max_exposure=Decimal("100000"),
            max_spread_pct=Decimal("2"),
            min_volume=100,
            max_quote_age_seconds=10,
            max_metadata_age_days=7,
        )
        bounds = sz.RiskSettingBounds(
            per_trade_risk=(Decimal("100"), Decimal("5000")),
            daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
            max_trades_per_day=(1, 10),
            max_open_positions=(1, 3),
            max_exposure=(Decimal("10000"), Decimal("500000")),
            max_spread_pct=(Decimal("0.5"), Decimal("5")),
            min_volume=(1, 1000),
            max_quote_age_seconds=(1, 30),
            max_metadata_age_days=(1, 30),
        )
        costs = TradeCosts(Decimal("10"), Decimal("5"))
        decision = sz.size_option_trade(
            candidate_id="c1",
            contract=contract,
            quote=quote,
            entry_premium=Decimal("101"),
            stop_premium=Decimal("80"),
            settings=settings,
            bounds=bounds,
            cost_per_lot=costs,
            now=NOW,
            trades_today=0,
            open_positions=0,
            daily_realized_loss=Decimal("0"),
            open_exposure=Decimal("0"),
        )
        self.assertTrue(decision.approved)
        snap = build_admission_risk_snapshot(
            settings=settings,
            bounds=bounds,
            cost_per_lot=costs,
            decision=decision,
            risk_profile_id="risk-test",
            risk_profile_approved_at=NOW.isoformat(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            repo = SqliteOptionsPaperRepository(Path(tmp) / "j.sqlite")
            ledger = OptionsPaperService(repo)
            stop = ManualStop(Decimal("80"), "OWNER", NOW, contract.symbol)
            ok, code, trade_id = ledger.admit(
                "trace-1",
                decision,
                entry_time=NOW,
                stop=stop,
                target=None,
                cost_per_lot=costs,
                option_type="CE",
                max_stop_age_seconds=300,
                risk_snapshot=snap,
            )
            self.assertTrue(ok)
            trade = repo.get_trade(trade_id)
            self.assertIn("risk_snapshot", trade)
            self.assertEqual(trade["risk_snapshot"]["risk_profile_id"], "risk-test")
            self.assertEqual(trade["risk_snapshot"]["risk_settings"]["per_trade_risk"], "1000")
            # Mutating the original snap object must not affect persisted payload.
            snap["risk_settings"]["per_trade_risk"] = "1"
            trade2 = repo.get_trade(trade_id)
            self.assertEqual(trade2["risk_snapshot"]["risk_settings"]["per_trade_risk"], "1000")
            # Mark/close must preserve snapshot.
            ledger.mark(Decimal("90"), NOW + timedelta(minutes=1))
            trade3 = repo.get_trade(trade_id)
            self.assertEqual(trade3["risk_snapshot"]["risk_profile_id"], "risk-test")
            repo.close()

    def test_rejected_candidate_does_not_create_trade_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = SqliteOptionsPaperRepository(Path(tmp) / "j.sqlite")
            ledger = OptionsPaperService(repo)
            decision = sz.SizingDecision(
                False, sz.RISK_RANGE_NOT_APPROVED, "blocked", "c", symbol="X"
            )
            ok, code, trade_id = ledger.admit(
                "trace-x",
                decision,
                entry_time=NOW,
                stop=ManualStop(Decimal("1"), "OWNER", NOW, "X"),
                target=None,
                cost_per_lot=TradeCosts(Decimal("1"), Decimal("1")),
                option_type="CE",
                max_stop_age_seconds=300,
                risk_snapshot={"should_not": "persist"},
            )
            self.assertFalse(ok)
            self.assertIsNone(trade_id)
            self.assertEqual(repo.list_trades(), [])
            repo.close()

    def test_existing_journal_without_snapshot_remains_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = SqliteOptionsPaperRepository(Path(tmp) / "j.sqlite")
            # Legacy-shaped trade payload without risk_snapshot.
            repo.put_trade(
                "PAPER-00001",
                {
                    "trade_id": "PAPER-00001",
                    "trace_id": "legacy",
                    "symbol": "NIFTYLEGACY",
                    "option_type": "CE",
                    "status": "CLOSED",
                    "entry_time": NOW.isoformat(),
                    "entry_premium": "100",
                    "stop_premium": "80",
                    "stop_source": "OWNER",
                    "stop_set_at": NOW.isoformat(),
                    "target_premium": None,
                    "target_source": None,
                    "lots": 1,
                    "quantity": 25,
                    "multiplier": "1",
                    "cost_tx": "10",
                    "cost_slip": "5",
                    "net_pnl": "10",
                    "exit_reason": "EOD_CUTOFF",
                    "exit_time": NOW.isoformat(),
                },
            )
            trades = repo.list_trades()
            self.assertEqual(len(trades), 1)
            self.assertNotIn("risk_snapshot", trades[0])
            repo.close()


class FutureAdmissionsUseNewSettingsTests(unittest.TestCase):
    def test_fingerprint_changes_when_settings_change(self):
        a = _owner_profile()
        b = _owner_profile()
        b["risk_settings"]["per_trade_risk"] = "1500"
        # Without identity fields, content hash differs.
        from src.desk_ops.risk_profile import assign_profile_identity

        fa = fingerprint_profile(assign_profile_identity(a, approved_at=NOW))
        fb = fingerprint_profile(assign_profile_identity(b, approved_at=NOW))
        self.assertNotEqual(fa, fb)


class AppRiskApiTests(unittest.TestCase):
    def test_get_and_save_through_application(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desk = root / "desk_config.json"
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=root / "paper.sqlite", desk_config=desk),
                confirm_live_market_data_paper=True,
            )
            empty = app.get_risk_profile()
            self.assertFalse(empty["active"])
            saved = app.save_risk_profile(_owner_profile())
            self.assertTrue(saved["active"])
            loaded = app.get_risk_profile()
            self.assertEqual(loaded["risk_profile_id"], saved["risk_profile_id"])
            confirmed = app.confirm_risk_profile()
            self.assertTrue(confirmed["confirmation"]["confirmed"])

    @unittest.skip("M3 data compliance: a Kite-data PAPER session can no longer reach RUNNING; "
                   "start refusal covered by tests/test_m3_kite_data_compliance.py")
    def test_save_refused_while_running_requires_pause(self):
        # Use factories path so start can proceed without production deps / confirmation.
        from tests.test_m16_3_live_paper_app import _ready_app

        app = _ready_app()
        app.start()
        self.assertEqual(app.app_state, "RUNNING")
        app.paths.desk_config = Path(tempfile.mkdtemp()) / "desk_config.json"
        with self.assertRaises(LivePaperAppError) as ctx:
            app.save_risk_profile(_owner_profile())
        self.assertIn("pause_required_before_risk_change", str(ctx.exception))
        app.stop()


class DeterministicAuthorityTests(unittest.TestCase):
    def test_unapproved_bounds_still_fail_closed(self):
        ok, code, _ = sz.validate_settings(
            sz.RiskSettings(
                per_trade_risk=Decimal("1000"),
                daily_loss_ceiling=Decimal("3000"),
                max_trades_per_day=3,
                max_open_positions=1,
                max_exposure=Decimal("100000"),
                max_spread_pct=Decimal("2"),
                min_volume=100,
                max_quote_age_seconds=10,
                max_metadata_age_days=7,
            ),
            sz.RiskSettingBounds(
                per_trade_risk=None,
                daily_loss_ceiling=(Decimal("1"), Decimal("2")),
                max_trades_per_day=(1, 2),
                max_open_positions=(1, 2),
                max_exposure=(Decimal("1"), Decimal("2")),
                max_spread_pct=(Decimal("1"), Decimal("2")),
                min_volume=(1, 2),
                max_quote_age_seconds=(1, 2),
                max_metadata_age_days=(1, 2),
            ),
        )
        self.assertFalse(ok)
        self.assertEqual(code, sz.RISK_RANGE_NOT_APPROVED)

    def test_real_execution_remains_disabled_in_snapshot(self):
        from tests.test_m16_3_live_paper_app import _ready_app

        app = _ready_app()
        snap = app.snapshot()
        self.assertEqual(snap["execution_mode"], "PAPER")
        self.assertEqual(snap["broker_execution"], "disabled")
        self.assertEqual(snap["orders_placed"], 0)


if __name__ == "__main__":
    unittest.main()
