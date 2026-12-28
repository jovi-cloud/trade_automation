"""QORVEX completion programme: reproducible PAPER acceptance test (synthetic, labelled fixtures only).

Two legs over one synthetic trading day:

* Desk PAPER pipeline: labelled synthetic NIFTY bars and a labelled synthetic option-chain fixture
  (SYNTHETIC_TEST; no market data, no option signals derived from real prices) -> analysis ->
  candidate evaluation -> deterministic risk sizing -> PAPER admission -> marks and exit ->
  accounting -> daily report -> restart recovery -> determinism.
* Execution stack: pinned and attested synthetic risk profile -> pre-trade approval (audited) ->
  OMS order lifecycle against the deterministic mock broker -> reconciliation -> emergency stop ->
  audit chain -> end-of-day reconciliation -> restart recovery -> verified backup.

Nothing here contacts a broker, reads operator state, or changes a safety gate.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth import gates as auth_gates  # noqa: E402
from src.execution import gates as exec_gates  # noqa: E402
from src.execution.oms import reconciliation as R  # noqa: E402
from src.execution.oms import states as S  # noqa: E402
from src.execution.oms.reconciliation_store import OUTCOME_CLEAN  # noqa: E402
from src.execution.oms.service import OUTCOME_ACCEPTED, OUTCOME_REFUSED  # noqa: E402
from src.operations.db_backup import create_backup_set, verify_backup_set  # noqa: E402
from src.options_engine import pipeline as pl  # noqa: E402
from src.options_paper.service import OptionsPaperService  # noqa: E402
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository  # noqa: E402
from tests.oms_fixtures import SYM, SYM2, Stack, entry, exit_order  # noqa: E402
from tests.test_options_engine import BEAR, FLAT, NOW  # noqa: E402
from tests.test_options_pipeline import TEST_SETTINGS, _run  # noqa: E402


def _paper(directory: Path) -> tuple[SqliteOptionsPaperRepository, OptionsPaperService]:
    repo = SqliteOptionsPaperRepository(directory / "paper.sqlite")
    return repo, OptionsPaperService(repo)


class DeskPaperPipelineAcceptance(unittest.TestCase):
    def _day(self, directory: Path) -> dict:
        repo, paper = _paper(directory)
        try:
            for closes in (FLAT, BEAR):
                t = _run(paper, closes=closes)
                self.assertNotEqual(t.status, pl.STATUS_ADMITTED, "analysis must not admit without a bullish set-up")
            self.assertIsNone(paper.open)

            trace = _run(paper)
            self.assertEqual(trace.status, pl.STATUS_ADMITTED, trace.reason_detail)
            self.assertLessEqual(trace.worst_case_loss, TEST_SETTINGS.per_trade_risk)
            self.assertEqual(_run(paper).status, pl.STATUS_DUPLICATE)
            pos = paper.open
            self.assertEqual(pos.trace_id, trace.trace_id)

            self.assertIsNone(paper.mark(Decimal("48"), NOW + timedelta(minutes=5)))
            self.assertIsNone(paper.mark(Decimal("47"), NOW + timedelta(minutes=4)), "out-of-order mark ignored")
            exit_ = paper.mark(Decimal("44"), NOW + timedelta(minutes=10))
            self.assertIsNotNone(exit_)
            costs = ((pos.cost_per_lot.transaction_costs + pos.cost_per_lot.slippage) * pos.lots).quantize(Decimal("0.01"))
            gross = ((Decimal("44") - pos.entry_premium) * pos.quantity * pos.multiplier).quantize(Decimal("0.01"))
            self.assertEqual(exit_.net_pnl, gross - costs)
            self.assertEqual(paper.daily_loss(NOW.date().isoformat()), max(Decimal("0"), -(gross - costs)))

            report = paper.daily_report(NOW.date().isoformat())
            self.assertTrue(report["journal_consistent"], report["journal_problems"])
            self.assertEqual((report["trades_opened"], report["trades_closed"]), (1, 1))
            self.assertEqual(report["realised_net_pnl"], exit_.net_pnl)
            self.assertIsNone(report["open_trade_id"])
        finally:
            repo.close()

        repo2, recovered = _paper(directory)
        try:
            self.assertEqual(recovered.daily_report(NOW.date().isoformat()), report)
            self.assertEqual(_run(recovered).status, pl.STATUS_DUPLICATE, "restart must not re-admit a seen trace")
        finally:
            repo2.close()
        return {"trace_id": trace.trace_id, "net_pnl": exit_.net_pnl, "report": report}

    def test_pipeline_day_is_correct_recoverable_and_deterministic(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as a, tempfile.TemporaryDirectory(
            ignore_cleanup_errors=True
        ) as b:
            first, second = self._day(Path(a)), self._day(Path(b))
        self.assertEqual(first, second)


class ExecutionStackAcceptance(unittest.TestCase):
    def test_execution_day_lifecycle_reconciliation_stop_audit_recovery(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            s = Stack(Path(tmp))
            s.runner.startup()
            self.assertEqual(s.recon.status().outcome, OUTCOME_CLEAN)

            res = s.submit(entry("acc-e1", qty=150))
            self.assertEqual(res.outcome, OUTCOME_ACCEPTED, res)
            s.fill("acc-e1", 75, "100.00")
            s.fill("acc-e1", 75, "100.10")
            s.clock.advance(1)
            self.assertEqual(s.recon.run(R.TRIGGER_PERIODIC).outcome, OUTCOME_CLEAN)
            self.assertEqual(s.store.get("acc-e1").state, S.FILLED)
            self.assertEqual(s.store.position("NFO", SYM).net_qty, 150)

            s.estop.activate_stop(actor="owner", reason="acceptance drill", correlation_id="acc-stop")
            self.assertEqual(s.submit(entry("acc-e2", symbol=SYM2)).outcome, OUTCOME_REFUSED)
            self.assertEqual(s.submit(exit_order("acc-x1", qty=150)).outcome, OUTCOME_ACCEPTED)
            s.fill("acc-x1", 150, "101.00")

            s2 = s.rebuild()
            s2.runner.startup()
            self.assertTrue(s2.estop.read_state().stopped, "stop survives restart")
            self.assertEqual(s2.store.get("acc-x1").state, S.FILLED)
            self.assertEqual(s2.store.position("NFO", SYM).net_qty, 0)
            s2.estop.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="drill complete",
                                        correlation_id="acc-recover")

            s2.clock.t = s2.clock.t.replace(hour=10, minute=5)
            s2.runner.tick()
            eod = s2.recon_store.latest()
            self.assertEqual((eod.trigger, eod.outcome), (R.TRIGGER_END_OF_DAY, OUTCOME_CLEAN))

            trades = s2.store.trades()
            realised = sum(
                (t.price * t.quantity * (1 if t.transaction_type == "SELL" else -1) for t in trades), Decimal("0")
            )
            self.assertEqual(realised, Decimal("142.50"))
            gate_decisions = [
                e.payload for e in s2.audit.list_events(event_type="COMPLIANCE_DECISION")
                if e.payload.get("control") == "PRE_TRADE_SAFETY"
            ]
            self.assertTrue(all(d["risk_profile_fingerprint"] == s2.profile.fingerprint for d in gate_decisions))
            self.assertEqual(
                [(d["intent"], d["allowed"]) for d in gate_decisions],
                [("ENTRY", True), ("ENTRY", False), ("EXIT", True)],
            )
            s2.assert_consistent(self)
            self.assertEqual(s2.estop.verify_integrity(), [])

            backup = Path(tmp) / "eod_backup"
            create_backup_set(
                {n: Path(tmp) / f"{n}.sqlite" for n in ("audit", "estop", "oms", "rate", "reconciliation", "decisions")},
                backup, plain_files={"estop_anchor": Path(tmp) / "estop.sqlite.anchor.json"}, clock=s2.clock,
            )
            self.assertEqual(verify_backup_set(backup), [])
            self.assertEqual(
                [c for c in s2.broker.calls if c[0] in ("submit", "modify", "cancel")],
                [c for c in s.broker.calls if c[0] in ("submit", "modify", "cancel")],
            )
            self.assertEqual(sum(1 for c in s2.broker.calls if c[0] == "submit"), 2)


class SafetyFlagsAcceptance(unittest.TestCase):
    def test_real_execution_and_live_auth_remain_disabled(self):
        self.assertIs(exec_gates.REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(exec_gates.order_mutation_enabled(), False)
        self.assertIs(auth_gates.LIVE_BROKER_AUTH_ENABLED, False)


if __name__ == "__main__":
    unittest.main()
