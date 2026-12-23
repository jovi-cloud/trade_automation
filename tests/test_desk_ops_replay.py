"""Paper replay scenarios for the NIFTY options desk. No database, Kite, or broker."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal

from src.desk_ops.cli import main
from src.desk_ops.replay import (
    POLL_EXHAUSTED,
    POLL_WAITING,
    PollResult,
    ReplayClock,
    StoredObservationSource,
    entry_stop,
    entry_target,
    open_runtime,
    open_to_completion_scenario,
    repeated_entry_scenario,
    run_replay,
    run_timed_session,
    stop_scenario,
    target_scenario,
    wide_spread_scenario,
)
from src.desk_ops.runtime import STOPPED
from src.market_data.session import IST
from datetime import datetime

START = datetime(2030, 1, 4, 10, 0, tzinfo=IST)


def _replay(observations, **kwargs):
    with open_runtime(observations, **kwargs) as runtime:
        report = run_replay(
            runtime,
            observations,
            stop=entry_stop(observations),
            target=entry_target(),
        )
        trades = runtime.ledger.repo.list_trades()
        events = runtime.ledger.repo.list_events()
    return report, trades, events


class ReplayScenarioTests(unittest.TestCase):
    def test_target_exit_uses_the_existing_mark_rule(self):
        observations = target_scenario(START)
        report, trades, _events = _replay(observations)
        self.assertEqual([step.at for step in report.steps], [item.at for item in observations])
        self.assertIsNone(report.steps[1].exit_reason)
        self.assertEqual(report.steps[1].position, "OPEN")
        self.assertEqual(report.steps[2].exit_reason, "TARGET_PREMIUM")
        self.assertEqual(report.steps[2].net_pnl, Decimal("1267.50"))
        self.assertEqual(report.steps[2].position, "FLAT")
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["status"], "CLOSED")
        self.assertEqual(trades[0]["exit_reason"], "TARGET_PREMIUM")

    def test_stop_loss_exit_uses_the_existing_mark_rule(self):
        report, trades, _events = _replay(stop_scenario(START))
        self.assertIsNone(report.steps[1].exit_reason)
        self.assertEqual(report.steps[1].position, "OPEN")
        self.assertEqual(report.steps[2].exit_reason, "STOP_PREMIUM")
        self.assertEqual(report.steps[2].net_pnl, Decimal("-982.50"))
        self.assertEqual(trades[0]["exit_reason"], "STOP_PREMIUM")
        self.assertEqual(trades[0]["net_pnl"], "-982.50")

    def test_wide_spread_blocks_admission(self):
        report, trades, _events = _replay(wide_spread_scenario(START))
        self.assertEqual(report.steps[0].trace_status, "REJECTED")
        self.assertEqual(report.steps[0].trace_reason, "NO_SUITABLE_CANDIDATE")
        self.assertEqual(report.steps[0].admission_count, 0)
        self.assertEqual(report.steps[0].position, "FLAT")
        self.assertEqual(report.steps[0].exit_reason, None)
        self.assertEqual(trades, [])

    def test_repeated_entry_does_not_open_a_second_position(self):
        report, trades, _events = _replay(repeated_entry_scenario(START))
        self.assertEqual(report.steps[0].trace_status, "ADMITTED")
        self.assertEqual(report.steps[1].trace_reason, "MAX_OPEN_POSITIONS_REACHED")
        self.assertEqual(report.steps[2].trace_reason, "MAX_OPEN_POSITIONS_REACHED")
        self.assertEqual(report.steps[-1].admission_count, 1)
        self.assertEqual(len(trades), 1)
        self.assertTrue(all(step.exit_reason is None for step in report.steps))

    def test_session_completion_does_not_fabricate_an_exit(self):
        report, trades, events = _replay(open_to_completion_scenario(START))
        self.assertEqual(report.steps[-1].position, "OPEN")
        self.assertTrue(all(step.exit_reason is None for step in report.steps))
        self.assertTrue(all(step.net_pnl is None for step in report.steps))
        self.assertEqual(trades[0]["status"], "OPEN")
        self.assertIsNone(trades[0]["exit_reason"])
        self.assertIsNone(trades[0]["net_pnl"])
        self.assertNotIn("EXIT", [event["event"] for event in events])

    def test_observations_must_be_chronological(self):
        observations = list(target_scenario(START))
        observations[1] = observations[2]
        observations[2] = target_scenario(START)[1]
        with self.assertRaises(ValueError):
            _replay(tuple(observations))

    def test_replay_command_labels_synthetic_paper_execution(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--replay", "--synthetic-test"])
        text = buffer.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn("command=replay", text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)
        self.assertIn("autonomous_execution=disabled", text)
        self.assertIn("execution_mode=PAPER", text)
        self.assertIn("orders_placed=0", text)
        self.assertIn("observation_source=stored-fixture", text)
        self.assertIn("fixture=synthetic_two_trade.json", text)
        self.assertIn("replay_timing=accelerated", text)
        self.assertIn("session_start=2030-01-04T10:00:00+05:30", text)
        self.assertIn("session_end=2030-01-04T10:01:40+05:30", text)
        self.assertIn("exit=TARGET_PREMIUM", text)
        self.assertIn("net_pnl=1267.50", text)
        self.assertIn("net_pnl=276.00", text)
        self.assertIn("replay_closed=2", text)
        self.assertIn("replay_open=0", text)
        self.assertIn("replay_trade_count=2", text)
        self.assertIn("shutdown=complete", text)
        self.assertNotIn("src.database.connection", sys.modules)
        self.assertNotIn("src.integrations.kite", sys.modules)


class StoredSourceTests(unittest.TestCase):
    def test_fixture_is_chronological(self):
        observations = StoredObservationSource().load()
        times = [item.at for item in observations]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(set(times)), len(times))

    def test_two_trades_complete_in_one_replay(self):
        observations = StoredObservationSource().load()
        report, trades, _events = _replay(observations)
        admitted = [step for step in report.steps if step.trace_status == "ADMITTED"]
        exits = [step for step in report.steps if step.exit_reason is not None]
        self.assertEqual(len(admitted), 2)
        self.assertEqual(len(exits), 2)
        self.assertLess(exits[0].index, admitted[1].index)
        self.assertEqual(exits[0].exit_reason, "TARGET_PREMIUM")
        self.assertEqual(exits[0].net_pnl, Decimal("1267.50"))
        self.assertEqual(admitted[1].trace_reason, "APPROVED")
        self.assertEqual(exits[1].exit_reason, "TARGET_PREMIUM")
        self.assertEqual(exits[1].net_pnl, Decimal("276.00"))
        self.assertEqual(len(trades), 2)
        self.assertEqual([trade["status"] for trade in trades], ["CLOSED", "CLOSED"])
        self.assertEqual(report.steps[-1].admission_count, 2)
        self.assertTrue(all(step.admission_count <= 2 for step in report.steps))
        self.assertIn(
            "MAX_OPEN_POSITIONS_REACHED",
            [step.trace_reason for step in report.steps],
        )

    def test_invalid_fixture_is_rejected(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps({"label": "LIVE", "observations": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                StoredObservationSource(path).load()
            path.write_text(
                json.dumps({
                    "label": "SYNTHETIC_TEST",
                    "observations": [
                        {"at": "2030-01-04T10:00:20+05:30", "spot": "22180", "underlying_close": "22180",
                         "bid": "50.00", "ask": "50.10", "premium": "50.05"},
                        {"at": "2030-01-04T10:00:00+05:30", "spot": "22190", "underlying_close": "22190",
                         "bid": "51.95", "ask": "52.05", "premium": "52"},
                    ],
                }),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                StoredObservationSource(path).load()
            path.write_text(
                json.dumps({
                    "label": "SYNTHETIC_TEST",
                    "observations": [
                        {"at": "2030-01-04T10:00:00+05:30", "spot": "22180", "underlying_close": "22180",
                         "bid": "50.00", "ask": "40.00", "premium": "45"},
                    ],
                }),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                StoredObservationSource(path).load()

    def test_stored_open_position_is_not_closed_at_the_end(self):
        import json
        import tempfile
        from pathlib import Path

        rows = [
            {"at": "2030-01-04T10:00:00+05:30", "spot": "22180", "underlying_close": "22180",
             "bid": "50.00", "ask": "50.10", "premium": "50.05"},
            {"at": "2030-01-04T10:00:20+05:30", "spot": "22190", "underlying_close": "22190",
             "bid": "51.95", "ask": "52.05", "premium": "52"},
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "open.json"
            path.write_text(json.dumps({"label": "SYNTHETIC_TEST", "observations": rows}), encoding="utf-8")
            observations = StoredObservationSource(path).load()
        report, trades, events = _replay(observations)
        self.assertEqual(report.steps[-1].position, "OPEN")
        self.assertIsNone(trades[0]["exit_reason"])
        self.assertIsNone(trades[0]["net_pnl"])
        self.assertNotIn("EXIT", [event["event"] for event in events])


class TimedSessionTests(unittest.TestCase):
    def _session(self, observations, *, session_end, step_seconds=20, source=None, sleeper=None):
        clock = ReplayClock(observations[0].at, timedelta(seconds=step_seconds))
        with open_runtime(observations) as runtime:
            timed = run_timed_session(
                runtime,
                source if source is not None else StoredObservationSource(),
                clock=clock,
                session_end=session_end,
                stop=entry_stop(observations),
                target=entry_target(),
                sleeper=sleeper,
            )
            trades = runtime.ledger.repo.list_trades()
        return timed, trades, runtime

    def test_timed_observations_stay_in_order_and_wait_between_prints(self):
        observations = StoredObservationSource().load()
        delays = []
        timed, trades, runtime = self._session(
            observations,
            session_end=observations[-1].at,
            sleeper=delays.append,
        )
        times = [step.at for step in timed.report.steps]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(times), 6)
        self.assertGreater(timed.waits, 0)
        self.assertEqual(delays, [timedelta(seconds=20)] * timed.waits)
        self.assertEqual(len(trades), 2)
        self.assertEqual(runtime.state, STOPPED)

    def test_wait_then_resume_when_the_next_observation_is_released(self):
        observations = target_scenario(START)
        released = {"ready": False, "sent": False}

        class Gated:
            def poll(self, as_of):
                if not released["ready"]:
                    released["ready"] = True
                    return PollResult(POLL_WAITING)
                if not released["sent"]:
                    released["sent"] = True
                    return PollResult("available", observations[0])
                return PollResult(POLL_EXHAUSTED)

            def __iter__(self):
                yield observations[0]

        delays = []
        timed, trades, _runtime = self._session(
            observations,
            session_end=START + timedelta(minutes=1),
            step_seconds=1,
            source=Gated(),
            sleeper=delays.append,
        )
        self.assertEqual(delays, [timedelta(seconds=1)])
        self.assertEqual(len(timed.report.steps), 1)
        self.assertEqual(timed.report.steps[0].trace_status, "ADMITTED")
        self.assertEqual(len(trades), 1)

    def test_session_end_drops_later_observations(self):
        observations = StoredObservationSource().load()
        end = observations[0].at + timedelta(seconds=40)
        timed, trades, _runtime = self._session(observations, session_end=end)
        self.assertTrue(all(step.at <= end for step in timed.report.steps))
        self.assertEqual(len(timed.report.steps), 3)
        self.assertEqual(timed.report.steps[-1].exit_reason, "TARGET_PREMIUM")
        self.assertEqual(len(trades), 1)
        self.assertNotIn(observations[3].at, [step.at for step in timed.report.steps])

    def test_open_position_at_session_end_has_no_fabricated_pnl(self):
        observations = StoredObservationSource().load()
        end = observations[0].at + timedelta(seconds=20)
        timed, trades, _runtime = self._session(observations, session_end=end)
        self.assertEqual(timed.report.steps[-1].position, "OPEN")
        self.assertIsNone(trades[0]["exit_reason"])
        self.assertIsNone(trades[0]["net_pnl"])
        self.assertTrue(all(step.exit_reason is None for step in timed.report.steps))

    def test_source_error_still_shuts_the_runtime_down(self):
        observations = target_scenario(START)

        class Broken:
            def poll(self, as_of):
                raise RuntimeError("synthetic source failure")

            def __iter__(self):
                yield observations[0]

        clock = ReplayClock(observations[0].at, timedelta(seconds=1))
        with open_runtime(observations) as runtime:
            with self.assertRaises(RuntimeError):
                run_timed_session(
                    runtime,
                    Broken(),
                    clock=clock,
                    session_end=observations[-1].at,
                    stop=entry_stop(observations),
                    target=entry_target(),
                )
        self.assertEqual(runtime.state, STOPPED)


class ReplayClockTests(unittest.TestCase):
    def test_steps_follow_observation_time(self):
        observations = open_to_completion_scenario(START)
        report, _trades, _events = _replay(observations)
        gaps = [
            report.steps[index + 1].at - report.steps[index].at
            for index in range(len(report.steps) - 1)
        ]
        self.assertEqual(gaps, [timedelta(seconds=20), timedelta(seconds=20)])


if __name__ == "__main__":
    unittest.main()
