"""R1.7 focused tests: readiness, evidence, validation harness, checklist.

No live Kite, no collector start, no order mutation, no PostgreSQL, no secrets.
"""

from __future__ import annotations

import inspect
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from src.desk_ops.feeds import FEED_CONNECTED, FEED_DISCONNECTED, FeedStatus
from src.desk_ops.owner_inputs import save_desk_config_json
from src.execution.broker_models import BrokerReadSnapshot
from src.execution.collector_liveness import CollectorLivenessProbe
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.live_validation_checklist import (
    REQUIRES_EXPLICIT_APPROVAL,
    format_live_validation_checklist,
    live_validation_checklist,
)
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.read_only_readiness import (
    assess_collector_status_log_path,
    assess_nifty_ops_dsn_offline,
    assess_read_only_readiness,
)
from src.execution.read_only_validation_harness import (
    ReadOnlyValidationHarness,
    ValidationHarnessError,
    build_mock_validation_harness,
)
from src.execution.read_only_validation_main import main as validation_main
from src.monitoring.nifty_ops_connection import NIFTY_OPS_DSN_ENV
from src.execution.real_readonly_desk_host import (
    RealReadOnlyDeskHost,
    RealReadOnlyDeskHostPaths,
)
from src.execution.real_readonly_feed_bindings import bind_underlying_from_completed_bars
from src.execution.session_evidence import SessionEvidenceRecorder
from src.execution.validation_sources import (
    RESULT_BLOCKED,
    RESULT_NOT_TESTED,
    RESULT_PASS,
    SOURCE_LIVE_BROKER_READ,
    SOURCE_MOCK,
    SOURCE_SYNTHETIC,
)
from src.market_data.models import VOLUME_AVAILABLE, MarketBar
from src.monitoring.paper_collector_supervision import (
    REASON_OWNER_IDENTITY_MISMATCH,
    REASON_SUPERVISED,
    SupervisionVerdict,
)

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)


def _owner_profile(**overrides):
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


def _bar(opened: datetime) -> MarketBar:
    return MarketBar(
        symbol="NIFTY 50",
        exchange="NSE",
        timeframe="5m",
        timestamp=opened,
        open=Decimal("22000"),
        high=Decimal("22010"),
        low=Decimal("21990"),
        close=Decimal("22005"),
        volume=1000,
        source="synthetic",
        is_complete=True,
        volume_status=VOLUME_AVAILABLE,
    )


class _Feed:
    def __init__(self, state=FEED_CONNECTED, *, allowed=True):
        self.state = state
        self.allowed = allowed

    def status(self, now):
        return FeedStatus("t", self.state, now, "")

    def assess(self, now):
        return SimpleNamespace(allowed=self.allowed)


class _Verdict:
    def __init__(self, verdict):
        self.verdict = verdict

    def __call__(self, lock_path, inspector=None):
        return self.verdict


def _fresh_collector(source, now: datetime) -> None:
    path = Path(source._path)  # noqa: SLF001
    t0 = now - timedelta(seconds=5)
    t1 = now - timedelta(seconds=1)
    source.observe(t0, max_age_seconds=120)
    line = (
        '{"event":"status","status":{"persistence_enabled":true,"persistence_healthy":true,'
        '"unpersisted_candles":0,"capacity_exhausted":false,"overflow_events":0,'
        '"backpressure_active":false,"dropped_ticks":0,"backpressure_dropped_ticks":0}}\n'
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    source.observe(t1, max_age_seconds=120)


class ReadinessAndEvidenceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.desk = self.root / "desk_config.json"
        save_desk_config_json(self.desk, _owner_profile())

    def tearDown(self):
        self._tmp.cleanup()

    def test_01_readiness_classifications(self):
        report = assess_read_only_readiness(
            data_source=SOURCE_MOCK,
            now=NOW,
            desk_config_path=self.desk,
            risk_session_confirmed=False,
            test_feed_health=False,
            test_collector=False,
            test_broker_read=False,
            test_kite_auth=False,
        )
        self.assertEqual(report.data_source, SOURCE_MOCK)
        by_name = {c.name: c for c in report.checks}
        self.assertEqual(by_name["order_mutation_gate"].result, RESULT_PASS)
        self.assertEqual(by_name["owner_risk_profile"].result, RESULT_PASS)
        self.assertEqual(by_name["risk_session_confirmation"].result, RESULT_BLOCKED)
        self.assertEqual(by_name["underlying_feed"].result, RESULT_NOT_TESTED)
        self.assertEqual(report.overall, RESULT_BLOCKED)
        # Untested must not be PASS
        self.assertNotEqual(by_name["underlying_feed"].result, RESULT_PASS)

    def test_02_source_classification_required(self):
        with self.assertRaises(ValueError):
            assess_read_only_readiness(data_source="LIVE_FAKE", now=NOW)
        with self.assertRaises(ValidationHarnessError):
            ReadOnlyValidationHarness(
                data_source=SOURCE_LIVE_BROKER_READ,
                evidence=SessionEvidenceRecorder(
                    self.root / "e.jsonl", data_source=SOURCE_LIVE_BROKER_READ
                ),
                allow_live_validation=False,
            )

    def test_03_session_evidence_recording_and_integrity(self):
        rec = SessionEvidenceRecorder(self.root / "session.jsonl", data_source=SOURCE_MOCK)
        rec.start_session(note="begin")
        rec.record_health(collector_state="HEALTHY")
        rec.record_blocking(reason="test_block")
        rec.record_recovery(reason="test_recovery")
        rec.stop_session(note="end")
        ok, detail = rec.verify_integrity()
        self.assertTrue(ok, detail)
        events = rec.read_events()
        self.assertEqual(events[0]["event_type"], "session_start")
        self.assertEqual(events[0]["data_source"], SOURCE_MOCK)
        self.assertTrue(all(e["data_source"] == SOURCE_MOCK for e in events))

    def test_04_secret_redaction_in_evidence(self):
        rec = SessionEvidenceRecorder(self.root / "sec.jsonl", data_source=SOURCE_MOCK)
        rec.start_session()
        rec.record(
            "health_observation",
            access_token="leak",
            api_secret="leak",
            safe="ok",
        )
        blob = (self.root / "sec.jsonl").read_text(encoding="utf-8").lower()
        self.assertNotIn("access_token", blob)
        self.assertNotIn("api_secret", blob)
        self.assertIn("safe", blob)
        rec.stop_session()

    def test_05_mixed_sources_fail_integrity(self):
        path = self.root / "mix.jsonl"
        rec = SessionEvidenceRecorder(path, data_source=SOURCE_MOCK)
        rec.start_session()
        # Manually poison file with another source.
        with path.open("a", encoding="utf-8") as handle:
            handle.write(
                '{"at":"x","session_id":"%s","event_type":"x",'
                '"data_source":"SYNTHETIC","payload":{}}\n' % rec.session_id
            )
        ok, detail = rec.verify_integrity()
        self.assertFalse(ok)
        self.assertIn("mixed_data_sources", detail)

    def test_06_checklist_approval_gated(self):
        data = live_validation_checklist()
        self.assertTrue(REQUIRES_EXPLICIT_APPROVAL)
        self.assertTrue(data["requires_explicit_approval"])
        self.assertFalse(data["automatic_connection"])
        self.assertFalse(data["order_mutation"])
        text = format_live_validation_checklist()
        self.assertIn("Exact approval needed", text)
        self.assertNotIn("access_token=", text.lower())

    def test_07_cli_checklist_and_readiness(self):
        self.assertEqual(validation_main(["checklist"]), 0)
        self.assertEqual(
            validation_main(
                ["readiness", "--data-source", "MOCK", "--desk-config", str(self.desk)]
            ),
            0,
        )
        self.assertEqual(
            validation_main(["readiness", "--data-source", "LIVE_BROKER_READ"]),
            2,
        )

    def test_08_offline_nifty_ops_dsn_and_collector_path(self):
        missing = assess_nifty_ops_dsn_offline({})
        self.assertEqual(missing.result, RESULT_BLOCKED)
        self.assertIn("missing", missing.detail)

        good = (
            "dbname=nifty_market_ops host=127.0.0.1 port=5432 "
            "user=nifty_collector password=offline-test-only"
        )
        ok = assess_nifty_ops_dsn_offline({NIFTY_OPS_DSN_ENV: good})
        self.assertEqual(ok.result, RESULT_PASS)
        self.assertIn("not_connected", ok.detail)

        uri = assess_nifty_ops_dsn_offline(
            {
                NIFTY_OPS_DSN_ENV: (
                    "postgresql://nifty_collector:x@127.0.0.1:5432/nifty_market_ops"
                )
            }
        )
        self.assertEqual(uri.result, RESULT_BLOCKED)
        self.assertIn("keyword=value", uri.detail)

        path_missing = assess_collector_status_log_path(None)
        self.assertEqual(path_missing.result, RESULT_BLOCKED)
        parent = self.root / "logs"
        parent.mkdir()
        log_path = parent / "nifty_collector_status.jsonl"
        path_ok = assess_collector_status_log_path(log_path)
        self.assertEqual(path_ok.result, RESULT_PASS)

    def test_09_template_desk_config_detail_is_actionable(self):
        template = self.root / "template_desk.json"
        template.write_text(
            '{"_documentation":"TEMPLATE ONLY — not operational",'
            '"environment":"PAPER_LIVE_DATA"}',
            encoding="utf-8",
        )
        report = assess_read_only_readiness(
            data_source=SOURCE_MOCK,
            now=NOW,
            desk_config_path=template,
            test_feed_health=False,
            test_collector=False,
            test_broker_read=False,
            test_kite_auth=False,
        )
        by_name = {c.name: c for c in report.checks}
        self.assertEqual(by_name["owner_risk_profile"].result, RESULT_BLOCKED)
        self.assertIn("template_only", by_name["owner_risk_profile"].detail.lower())
        self.assertEqual(report.overall, RESULT_BLOCKED)


class ValidationHarnessFailureRecoveryTests(unittest.TestCase):
    def setUp(self):
        from src.execution.real_operator import RealReadOnlyOperator
        from src.execution.real_readonly_desk_host import RealReadOnlyDeskHost as Host

        Host.reset_active_for_tests()
        RealReadOnlyOperator.reset_active_for_tests()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.desk = self.root / "desk_config.json"
        save_desk_config_json(self.desk, _owner_profile())
        self.collector_log = self.root / "collector.jsonl"
        self.collector_log.write_text("", encoding="utf-8")
        self.lock = self.root / "lock"
        self.underlying = bind_underlying_from_completed_bars(
            [_bar(NOW - timedelta(minutes=5))], max_age_seconds=120
        )
        self.options = _Feed(allowed=True)
        self.verifier = _Verdict(SupervisionVerdict(True, REASON_SUPERVISED, owner_pid=1))
        self.liveness = CollectorLivenessProbe(
            self.lock, ownership_verifier=self.verifier
        )
        self.broker = MockBrokerReadClient(
            snapshot=BrokerReadSnapshot(
                orders=(), trades=(), positions=(), complete=True, detail="ok"
            )
        )
        self.host = RealReadOnlyDeskHost(
            paths=RealReadOnlyDeskHostPaths(
                ledger=self.root / "ledger.sqlite",
                desk_config=self.desk,
                collector_status_log=self.collector_log,
                collector_lock_path=self.lock,
            ),
            broker_read=self.broker,
        )
        self.host.compose_bindings_from_sources(
            underlying_feed=self.underlying,
            options_feed=self.options,
            liveness_probe=self.liveness,
            max_collector_evidence_age_seconds=120,
        )
        _fresh_collector(self.host.feed_bundle.collector_source, NOW)
        self.harness = build_mock_validation_harness(
            evidence_path=self.root / "evidence.jsonl",
            host=self.host,
            broker_read=self.broker,
        )

    def tearDown(self):
        try:
            self.host.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.harness.evidence.started:
                self.harness.end()
        except Exception:  # noqa: BLE001
            pass
        from src.execution.real_operator import RealReadOnlyOperator
        from src.execution.real_readonly_desk_host import RealReadOnlyDeskHost as Host

        Host.reset_active_for_tests()
        RealReadOnlyOperator.reset_active_for_tests()
        self._tmp.cleanup()

    def test_10_harness_cycle_mock_source(self):
        self.harness.begin()
        cycle = self.harness.observe_cycle(now=NOW)
        self.assertEqual(cycle["data_source"], SOURCE_MOCK)
        self.assertEqual(cycle["broker_read"]["result"], "PASS")
        readiness = self.harness.assess_readiness(
            now=NOW,
            risk_session_confirmed=True,
            reconciliation_status="matched",
            kite_session_file_present=True,
        )
        self.assertEqual(readiness.data_source, SOURCE_MOCK)
        self.harness.end()
        ok, detail = self.harness.evidence.verify_integrity()
        self.assertTrue(ok, detail)

    def test_11_feed_disconnect_and_recovery_evidence(self):
        self.harness.begin()
        self.options.allowed = False
        self.options.state = FEED_DISCONNECTED
        self.harness.record_disconnect("options", "test_disconnect")
        cycle = self.harness.observe_cycle(now=NOW)
        self.assertFalse(cycle["feeds"]["options_feed_allowed"])
        self.options.allowed = True
        self.options.state = FEED_CONNECTED
        self.harness.record_recovery_event("options", "reconnected")
        cycle2 = self.harness.observe_cycle(now=NOW + timedelta(seconds=1))
        self.assertTrue(cycle2["feeds"]["options_feed_allowed"])
        self.harness.end()
        types = [e["event_type"] for e in self.harness.evidence.read_events()]
        self.assertIn("feed_state_change", types)
        self.assertIn("recovery_event", types)

    def test_12_collector_identity_mismatch_blocks_readiness(self):
        self.verifier.verdict = SupervisionVerdict(
            False, REASON_OWNER_IDENTITY_MISMATCH, owner_pid=9
        )
        report = self.harness.assess_readiness(
            now=NOW,
            risk_session_confirmed=True,
            kite_session_file_present=True,
            reconciliation_status="matched",
        )
        by_name = {c.name: c for c in report.checks}
        self.assertEqual(by_name["collector_process"].result, RESULT_BLOCKED)
        self.assertIn("IDENTITY_MISMATCH", by_name["collector_process"].detail)

    def test_13_broker_read_failure_and_incomplete_snapshot(self):
        self.harness.begin()
        self.broker.set_error(TimeoutError("down"))
        cycle = self.harness.observe_cycle(now=NOW)
        self.assertEqual(cycle["broker_read"]["result"], "BLOCKED")
        self.broker.set_error(None)
        self.broker.set_snapshot(BrokerReadSnapshot.incomplete("truncated"))
        cycle2 = self.harness.observe_cycle(now=NOW + timedelta(seconds=1))
        self.assertEqual(cycle2["broker_read"]["result"], "BLOCKED")
        self.harness.end()

    def test_14_runtime_restart_and_duplicate_prevention(self):
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        started = self.host.start(now=NOW)
        self.assertTrue(started["ready"])
        self.harness.begin()
        self.harness.observe_cycle(now=NOW + timedelta(seconds=1))
        self.host.stop()
        # Session enablement reset on new host.
        host2 = RealReadOnlyDeskHost(
            paths=RealReadOnlyDeskHostPaths(
                ledger=self.root / "ledger.sqlite",
                desk_config=self.desk,
                collector_status_log=self.collector_log,
                collector_lock_path=self.lock,
            ),
            broker_read=MockBrokerReadClient(
                snapshot=BrokerReadSnapshot(
                    orders=(), trades=(), positions=(), complete=True, detail="ok"
                )
            ),
        )
        self.assertFalse(host2.status()["session_real_enabled"])
        self.harness.record_recovery_event("runtime", "restart_clean")
        self.harness.end()

    def test_15_paper_regression_and_no_mutation(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        from src.desk_ops import live_paper_provider as lpp

        self.assertNotIn("ReadOnlyValidationHarness", inspect.getsource(lpp))
        for name in ("place_order", "modify_order", "cancel_order"):
            self.assertFalse(
                hasattr(self.harness, name) and callable(getattr(self.harness, name, None))
            )

    def test_16_synthetic_vs_mock_not_confused(self):
        mock_rec = SessionEvidenceRecorder(self.root / "m.jsonl", data_source=SOURCE_MOCK)
        syn_rec = SessionEvidenceRecorder(
            self.root / "s.jsonl", data_source=SOURCE_SYNTHETIC
        )
        mock_rec.start_session()
        syn_rec.start_session()
        self.assertEqual(mock_rec.read_events()[0]["data_source"], SOURCE_MOCK)
        self.assertEqual(syn_rec.read_events()[0]["data_source"], SOURCE_SYNTHETIC)
        mock_rec.stop_session()
        syn_rec.stop_session()


if __name__ == "__main__":
    unittest.main()
