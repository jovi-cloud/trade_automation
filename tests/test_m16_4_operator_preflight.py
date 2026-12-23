"""M16.4 isolated tests: offline operator preflight (no Kite connect)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.config import paper_live_data_config
from src.desk_ops.operator_preflight import (
    FAIL,
    NOT_VERIFIED,
    PASS,
    OperatorPreflightPaths,
    run_operator_preflight,
)
from src.desk_ops.operator_preflight_main import main as preflight_main
from src.desk_ops.owner_inputs import OwnerInputError, load_completed_bars_json
from src.market_data.models import VOLUME_AVAILABLE
from tests.test_desk_ops import BULL_CLOSES, CollectorFile, collector_status
from tests.test_options_engine import NOW

_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _tmpdir() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="m16_4_preflight_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name)


def _write_desk_config(path: Path, *, bad_risk: bool = False) -> None:
    cfg = paper_live_data_config()
    risk = {
        "per_trade_risk": "999999" if bad_risk else str(cfg.risk_settings.per_trade_risk),
        "daily_loss_ceiling": str(cfg.risk_settings.daily_loss_ceiling),
        "max_trades_per_day": cfg.risk_settings.max_trades_per_day,
        "max_open_positions": cfg.risk_settings.max_open_positions,
        "max_exposure": str(cfg.risk_settings.max_exposure),
        "max_spread_pct": str(cfg.risk_settings.max_spread_pct),
        "min_volume": cfg.risk_settings.min_volume,
        "max_quote_age_seconds": cfg.risk_settings.max_quote_age_seconds,
        "max_metadata_age_days": cfg.risk_settings.max_metadata_age_days,
    }
    path.write_text(
        json.dumps(
            {
                "owner_approved": True,
                "environment": "PAPER_LIVE_DATA",
                "stop_freshness_seconds": cfg.stop_freshness_seconds,
                "max_underlying_age_seconds": cfg.max_underlying_age_seconds,
                "max_quote_age_seconds": cfg.max_quote_age_seconds,
                "max_collector_evidence_age_seconds": cfg.max_collector_evidence_age_seconds,
                "risk_settings": risk,
                "risk_bounds": {
                    "per_trade_risk": [str(x) for x in cfg.risk_bounds.per_trade_risk],
                    "daily_loss_ceiling": [str(x) for x in cfg.risk_bounds.daily_loss_ceiling],
                    "max_trades_per_day": list(cfg.risk_bounds.max_trades_per_day),
                    "max_open_positions": list(cfg.risk_bounds.max_open_positions),
                    "max_exposure": [str(x) for x in cfg.risk_bounds.max_exposure],
                    "max_spread_pct": [str(x) for x in cfg.risk_bounds.max_spread_pct],
                    "min_volume": list(cfg.risk_bounds.min_volume),
                    "max_quote_age_seconds": list(cfg.risk_bounds.max_quote_age_seconds),
                    "max_metadata_age_days": list(cfg.risk_bounds.max_metadata_age_days),
                },
                "cost_per_lot": {
                    "transaction_costs": str(cfg.cost_per_lot.transaction_costs),
                    "slippage": str(cfg.cost_per_lot.slippage),
                },
            }
        ),
        encoding="utf-8",
    )


def _write_bars(path: Path, *, synthetic: bool = False, empty: bool = False) -> None:
    if empty:
        path.write_text(json.dumps({"bars": []}), encoding="utf-8")
        return
    bars = []
    for i, close in enumerate(BULL_CLOSES):
        opened = NOW - timedelta(minutes=5 * (len(BULL_CLOSES) - i))
        bars.append(
            {
                "symbol": "NIFTY 50",
                "exchange": "NSE",
                "timeframe": "5m",
                "timestamp": opened.isoformat(),
                "open": str(close),
                "high": str(Decimal(close) + 1),
                "low": str(Decimal(close) - 1),
                "close": str(close),
                "volume": 1000,
                "source": "synthetic" if synthetic else "kite_historical",
                "is_complete": True,
                "volume_status": VOLUME_AVAILABLE,
            }
        )
    path.write_text(json.dumps({"bars": bars}), encoding="utf-8")


def _write_stop(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "stop_premium": "45",
                "source": "OWNER",
                "set_at": NOW.isoformat(),
                "contract_symbol": "NIFTY30JAN22100CE",
            }
        ),
        encoding="utf-8",
    )


def _by_name(report, name: str):
    return next(c for c in report.checks if c.name == name)


class M164OperatorPreflightTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        for folder in _FOLDERS:
            folder.cleanup()

    def test_01_valid_configuration_passes_offline_checks(self):
        root = _tmpdir()
        desk = root / "desk.json"
        bars = root / "bars.json"
        stop = root / "stop.json"
        journal = root / "paper.sqlite"
        _write_desk_config(desk)
        _write_bars(bars)
        _write_stop(stop)
        collector = CollectorFile()
        collector.append("status", collector_status(), NOW)
        report = run_operator_preflight(
            OperatorPreflightPaths(
                desk_config=desk,
                completed_bars=bars,
                manual_stop=stop,
                collector_status_log=collector.path,
                paper_journal=journal,
            ),
            now=NOW,
            process_alive=lambda: True,
        )
        self.assertEqual(_by_name(report, "owner_desk_config").status, PASS)
        self.assertEqual(_by_name(report, "owner_risk_settings").status, PASS)
        self.assertEqual(_by_name(report, "completed_underlying_bars").status, PASS)
        self.assertEqual(_by_name(report, "manual_stop").status, PASS)
        self.assertEqual(_by_name(report, "collector_status").status, PASS)
        self.assertEqual(_by_name(report, "paper_journal").status, PASS)
        self.assertEqual(_by_name(report, "live_options_feed").status, NOT_VERIFIED)
        self.assertEqual(_by_name(report, "m13_options_freshness").status, NOT_VERIFIED)
        self.assertEqual(_by_name(report, "broker_live_execution").status, PASS)
        # Overall may still FAIL if kite session file missing on this machine.
        kite = _by_name(report, "kite_session_file")
        self.assertIn(kite.status, (PASS, FAIL))

    def test_02_missing_dependencies_fail_closed(self):
        report = run_operator_preflight(OperatorPreflightPaths(), now=NOW)
        self.assertEqual(report.overall, FAIL)
        self.assertEqual(_by_name(report, "owner_desk_config").status, FAIL)
        self.assertEqual(_by_name(report, "completed_underlying_bars").status, FAIL)
        self.assertEqual(_by_name(report, "manual_stop").status, FAIL)
        self.assertEqual(_by_name(report, "collector_status").status, FAIL)
        self.assertEqual(_by_name(report, "paper_journal").status, FAIL)

    def test_03_invalid_environment_fails(self):
        root = _tmpdir()
        desk = root / "desk.json"
        desk.write_text(json.dumps({"environment": "LIVE"}), encoding="utf-8")
        report = run_operator_preflight(
            OperatorPreflightPaths(desk_config=desk, paper_journal=root / "j.sqlite"),
            now=NOW,
        )
        self.assertEqual(_by_name(report, "owner_desk_config").status, FAIL)
        self.assertEqual(report.overall, FAIL)

    def test_04_risk_out_of_bounds_fails(self):
        root = _tmpdir()
        desk = root / "desk.json"
        _write_desk_config(desk, bad_risk=True)
        report = run_operator_preflight(
            OperatorPreflightPaths(desk_config=desk, paper_journal=root / "j.sqlite"),
            now=NOW,
        )
        # Fail-closed: out-of-range settings are refused at desk_config load
        # (no separate owner_risk_settings check when the profile cannot activate).
        desk_check = _by_name(report, "owner_desk_config")
        self.assertEqual(desk_check.status, FAIL)
        self.assertIn("OUT_OF_RANGE", desk_check.detail.upper())
        self.assertEqual(report.overall, FAIL)

    def test_05_synthetic_bars_fail(self):
        root = _tmpdir()
        bars = root / "bars.json"
        _write_bars(bars, synthetic=True)
        with self.assertRaises(OwnerInputError):
            load_completed_bars_json(bars)
        report = run_operator_preflight(
            OperatorPreflightPaths(completed_bars=bars, paper_journal=root / "j.sqlite"),
            now=NOW,
        )
        self.assertEqual(_by_name(report, "completed_underlying_bars").status, FAIL)

    def test_06_empty_bars_fail(self):
        root = _tmpdir()
        bars = root / "bars.json"
        _write_bars(bars, empty=True)
        report = run_operator_preflight(
            OperatorPreflightPaths(completed_bars=bars, paper_journal=root / "j.sqlite"),
            now=NOW,
        )
        self.assertEqual(_by_name(report, "completed_underlying_bars").status, FAIL)

    def test_07_missing_manual_stop_fails(self):
        root = _tmpdir()
        report = run_operator_preflight(
            OperatorPreflightPaths(
                paper_journal=root / "j.sqlite",
                require_manual_stop=True,
            ),
            now=NOW,
        )
        self.assertEqual(_by_name(report, "manual_stop").status, FAIL)

    def test_08_stale_or_missing_collector_fails(self):
        root = _tmpdir()
        missing = root / "missing_collector.jsonl"
        report = run_operator_preflight(
            OperatorPreflightPaths(
                collector_status_log=missing,
                paper_journal=root / "j.sqlite",
            ),
            now=NOW,
        )
        self.assertEqual(_by_name(report, "collector_status").status, FAIL)

        bad = CollectorFile()  # no healthy append
        desk = root / "desk.json"
        _write_desk_config(desk)
        report2 = run_operator_preflight(
            OperatorPreflightPaths(
                desk_config=desk,
                collector_status_log=bad.path,
                paper_journal=root / "j2.sqlite",
            ),
            now=NOW,
            process_alive=lambda: True,
        )
        self.assertEqual(_by_name(report2, "collector_status").status, FAIL)

    def test_09_journal_path_creates_and_inspects(self):
        root = _tmpdir()
        journal = root / "sub" / "paper.sqlite"
        report = run_operator_preflight(
            OperatorPreflightPaths(paper_journal=journal),
            now=NOW,
        )
        self.assertEqual(_by_name(report, "paper_journal").status, PASS)
        self.assertTrue(journal.exists())

    def test_10_cli_preflight_prints_fail_closed(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = preflight_main([])
        text = buf.getvalue()
        self.assertEqual(code, 3)
        self.assertIn("preflight_overall=FAIL", text)
        self.assertIn("kite_connect=false", text)
        self.assertIn("runtime_started=false", text)
        self.assertIn("orders_placed=0", text)
        self.assertNotIn("access_token", text.lower())

    def test_11_cli_preflight_with_paths_file(self):
        root = _tmpdir()
        desk = root / "desk.json"
        bars = root / "bars.json"
        stop = root / "stop.json"
        journal = root / "paper.sqlite"
        _write_desk_config(desk)
        _write_bars(bars)
        _write_stop(stop)
        collector = CollectorFile()
        collector.append("status", collector_status(), NOW)
        paths_file = root / "paths.json"
        paths_file.write_text(
            json.dumps(
                {
                    "desk_config": str(desk),
                    "completed_bars": str(bars),
                    "manual_stop": str(stop),
                    "collector_status_log": str(collector.path),
                    "paper_journal": str(journal),
                }
            ),
            encoding="utf-8",
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = preflight_main(["--paths-file", str(paths_file)])
        text = buf.getvalue()
        self.assertIn("command=operator-preflight", text)
        self.assertIn("orders_placed=0", text)
        # Exit 0 only if kite session file also present; else 3 — both acceptable offline.
        self.assertIn(code, (0, 3))
        if code == 0:
            self.assertIn("preflight_overall=PASS", text)
        else:
            self.assertIn("preflight_overall=FAIL", text)

    def test_12_default_paths_file_resolves_repo_operator_layout(self):
        """Bare CLI must load config/operator/launch_paths.json — not report path_missing."""
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = preflight_main([])
        text = buf.getvalue()
        self.assertEqual(code, 3)
        self.assertIn("preflight_overall=FAIL", text)
        self.assertNotIn("desk_config_path_missing", text)
        self.assertNotIn("completed_bars_path_missing", text)
        self.assertNotIn("manual_stop_path_missing", text)
        self.assertNotIn("collector_status_log_path_missing", text)
        self.assertNotIn("paper_journal_path_missing", text)
        # Owner files may still be template-marked; that is fail-closed content, not path resolution.
        self.assertTrue(
            "desk_config_still_marked_template_only" in text
            or "owner_approved" in text
            or "environment=" in text
            or "desk_config" in text
        )

    def test_13_relative_paths_resolve_from_launch_paths_location(self):
        root = _tmpdir()
        op = root / "config" / "operator"
        op.mkdir(parents=True)
        (root / "logs").mkdir()
        (root / "data").mkdir()
        desk = op / "desk_config.json"
        bars = op / "completed_bars.json"
        stop = op / "manual_stop.json"
        journal = root / "data" / "paper_session.sqlite"
        _write_desk_config(desk)
        _write_bars(bars)
        _write_stop(stop)
        collector_log = root / "logs" / "nifty_collector_status.jsonl"
        collector_log.write_text(
            json.dumps({"event": "status", "status": collector_status()}) + "\n",
            encoding="utf-8",
        )
        paths_file = op / "launch_paths.json"
        paths_file.write_text(
            json.dumps(
                {
                    "desk_config": "config/operator/desk_config.json",
                    "completed_bars": "config/operator/completed_bars.json",
                    "manual_stop": "config/operator/manual_stop.json",
                    "collector_status_log": "logs/nifty_collector_status.jsonl",
                    "paper_journal": "data/paper_session.sqlite",
                }
            ),
            encoding="utf-8",
        )
        # Resolve relative to paths-file repo root even if cwd is elsewhere.
        other = root / "elsewhere"
        other.mkdir()
        buf = io.StringIO()
        with redirect_stdout(buf):
            import os

            prev = os.getcwd()
            try:
                os.chdir(other)
                code = preflight_main(["--paths-file", str(paths_file)])
            finally:
                os.chdir(prev)
        text = buf.getvalue()
        self.assertNotIn("desk_config_path_missing", text)
        self.assertNotIn("completed_bars_path_missing", text)
        self.assertNotIn("manual_stop_path_missing", text)
        self.assertNotIn("collector_status_log_path_missing", text)
        self.assertNotIn("paper_journal_path_missing", text)
        self.assertNotIn("collector_status_log_missing:", text)
        self.assertIn(code, (0, 3))
        # Desk/bars/stop should load when paths resolve.
        self.assertIn("environment=PAPER_LIVE_DATA", text)


if __name__ == "__main__":
    unittest.main()
