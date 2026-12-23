"""M16.4.1: placeholder / unmodified template inputs must never PASS offline preflight."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.config import paper_live_data_config
from src.desk_ops.operator_preflight import (
    FAIL,
    PASS,
    OperatorPreflightPaths,
    run_operator_preflight,
)
from src.desk_ops.owner_inputs import (
    MIN_OPERATIONAL_COMPLETED_BARS,
    OwnerInputError,
    load_completed_bars_json,
    load_desk_config_json,
    load_manual_stop_json,
)
from src.market_data.models import VOLUME_AVAILABLE
from tests.test_desk_ops import BULL_CLOSES, CollectorFile, collector_status

_FOLDERS: list[tempfile.TemporaryDirectory] = []

# Matches the operator evidence clock (real calendar day of the defect report).
EVIDENCE_NOW = datetime(2026, 12, 16, 19, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
REPO = Path(__file__).resolve().parents[1]
TEMPLATES = REPO / "config" / "operator_templates"


def _tmpdir() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="m16_4_1_preflight_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name)


def _by_name(report, name: str):
    return next(c for c in report.checks if c.name == name)


def _copy_template(name: str, dest: Path) -> None:
    src = TEMPLATES / name
    shutil.copyfile(src, dest)


def _write_approved_desk(path: Path) -> None:
    cfg = paper_live_data_config()
    path.write_text(
        json.dumps(
            {
                "owner_approved": True,
                "environment": "PAPER_LIVE_DATA",
                "stop_freshness_seconds": cfg.stop_freshness_seconds,
                "max_underlying_age_seconds": cfg.max_underlying_age_seconds,
                "max_quote_age_seconds": cfg.max_quote_age_seconds,
                "max_collector_evidence_age_seconds": cfg.max_collector_evidence_age_seconds,
                "risk_settings": {
                    "per_trade_risk": str(cfg.risk_settings.per_trade_risk),
                    "daily_loss_ceiling": str(cfg.risk_settings.daily_loss_ceiling),
                    "max_trades_per_day": cfg.risk_settings.max_trades_per_day,
                    "max_open_positions": cfg.risk_settings.max_open_positions,
                    "max_exposure": str(cfg.risk_settings.max_exposure),
                    "max_spread_pct": str(cfg.risk_settings.max_spread_pct),
                    "min_volume": cfg.risk_settings.min_volume,
                    "max_quote_age_seconds": cfg.risk_settings.max_quote_age_seconds,
                    "max_metadata_age_days": cfg.risk_settings.max_metadata_age_days,
                },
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


def _write_genuine_bars(path: Path, *, now: datetime, count: int | None = None) -> None:
    n = count if count is not None else len(BULL_CLOSES)
    assert n >= 1
    closes = BULL_CLOSES[-n:] if n <= len(BULL_CLOSES) else (
        BULL_CLOSES + [BULL_CLOSES[-1] + i for i in range(1, n - len(BULL_CLOSES) + 1)]
    )
    bars = []
    for i, close in enumerate(closes):
        opened = now - timedelta(minutes=5 * (len(closes) - i))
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
                "source": "kite_historical",
                "is_complete": True,
                "volume_status": VOLUME_AVAILABLE,
            }
        )
    path.write_text(json.dumps({"bars": bars}), encoding="utf-8")


def _write_genuine_stop(path: Path, *, now: datetime) -> None:
    path.write_text(
        json.dumps(
            {
                "stop_premium": "45",
                "source": "OWNER",
                "set_at": now.isoformat(),
                "contract_symbol": "NIFTY30JAN22100CE",
            }
        ),
        encoding="utf-8",
    )


class M1641PlaceholderValidationTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        for folder in _FOLDERS:
            folder.cleanup()

    def test_01_evidence_unmodified_templates_fail_closed(self):
        """Reproduce the operator evidence: template copies must not PASS."""
        root = _tmpdir()
        desk = root / "desk_config.json"
        bars = root / "completed_bars.json"
        stop = root / "manual_stop.json"
        _copy_template("desk_config.PAPER_LIVE_DATA.template.json", desk)
        _copy_template("completed_bars.template.json", bars)
        _copy_template("manual_stop.template.json", stop)
        journal = root / "paper.sqlite"
        missing_collector = root / "nifty_collector_status.jsonl"

        report = run_operator_preflight(
            OperatorPreflightPaths(
                desk_config=desk,
                completed_bars=bars,
                manual_stop=stop,
                collector_status_log=missing_collector,
                paper_journal=journal,
            ),
            now=EVIDENCE_NOW,
        )

        self.assertEqual(report.overall, FAIL)
        desk_check = _by_name(report, "owner_desk_config")
        self.assertEqual(desk_check.status, FAIL)
        self.assertTrue(
            "template" in desk_check.detail.lower() or "owner_approved" in desk_check.detail.lower(),
            desk_check.detail,
        )

        bars_check = _by_name(report, "completed_underlying_bars")
        self.assertEqual(bars_check.status, FAIL)
        self.assertNotIn("bars_loaded=1 source=REPLACE_WITH_APPROVED_SOURCE", bars_check.detail)
        self.assertTrue(
            "placeholder" in bars_check.detail.lower()
            or "forbidden" in bars_check.detail.lower()
            or "template" in bars_check.detail.lower()
            or "future" in bars_check.detail.lower(),
            bars_check.detail,
        )

        stop_check = _by_name(report, "manual_stop")
        self.assertEqual(stop_check.status, FAIL)
        self.assertNotIn("contract=REPLACE_WITH_NIFTY_OPTION_TRADINGSYMBOL", stop_check.detail)
        self.assertTrue(
            "placeholder" in stop_check.detail.lower()
            or "template" in stop_check.detail.lower()
            or "future" in stop_check.detail.lower(),
            stop_check.detail,
        )

        self.assertEqual(_by_name(report, "collector_status").status, FAIL)
        self.assertEqual(_by_name(report, "operational_vs_syntactic").status, FAIL)

    def test_02_placeholder_bar_source_rejected_by_loader(self):
        root = _tmpdir()
        bars = root / "bars.json"
        bars.write_text(
            json.dumps(
                {
                    "bars": [
                        {
                            "symbol": "NIFTY 50",
                            "exchange": "NSE",
                            "timeframe": "5m",
                            "timestamp": "2030-01-04T10:00:00+05:30",
                            "open": "22000",
                            "high": "22010",
                            "low": "21990",
                            "close": "22005",
                            "volume": 1000,
                            "source": "REPLACE_WITH_APPROVED_SOURCE",
                            "is_complete": True,
                            "volume_status": "AVAILABLE",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(OwnerInputError) as ctx:
            load_completed_bars_json(bars, now=EVIDENCE_NOW)
        self.assertIn("REPLACE_WITH_APPROVED_SOURCE", str(ctx.exception))

    def test_03_future_bar_timestamp_rejected(self):
        root = _tmpdir()
        bars = root / "bars.json"
        future = EVIDENCE_NOW + timedelta(days=30)
        payload_bars = []
        for i in range(MIN_OPERATIONAL_COMPLETED_BARS):
            payload_bars.append(
                {
                    "symbol": "NIFTY 50",
                    "exchange": "NSE",
                    "timeframe": "5m",
                    "timestamp": (future - timedelta(minutes=5 * i)).isoformat(),
                    "open": "22000",
                    "high": "22010",
                    "low": "21990",
                    "close": "22005",
                    "volume": 1000,
                    "source": "kite_historical",
                    "is_complete": True,
                    "volume_status": "AVAILABLE",
                }
            )
        bars.write_text(json.dumps({"bars": payload_bars}), encoding="utf-8")
        with self.assertRaises(OwnerInputError) as ctx:
            load_completed_bars_json(bars, now=EVIDENCE_NOW)
        self.assertIn("future", str(ctx.exception).lower())

    def test_04_single_genuine_bar_insufficient(self):
        root = _tmpdir()
        bars = root / "bars.json"
        _write_genuine_bars(bars, now=EVIDENCE_NOW, count=1)
        with self.assertRaises(OwnerInputError) as ctx:
            load_completed_bars_json(bars, now=EVIDENCE_NOW)
        self.assertIn("insufficient", str(ctx.exception).lower())

    def test_05_unsupported_bar_source_rejected(self):
        root = _tmpdir()
        bars = root / "bars.json"
        _write_genuine_bars(bars, now=EVIDENCE_NOW)
        payload = json.loads(bars.read_text(encoding="utf-8"))
        for row in payload["bars"]:
            row["source"] = "nse_fixture"
        bars.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(OwnerInputError) as ctx:
            load_completed_bars_json(bars, now=EVIDENCE_NOW)
        self.assertIn("unsupported", str(ctx.exception).lower())

    def test_06_placeholder_contract_symbol_rejected(self):
        root = _tmpdir()
        stop = root / "stop.json"
        stop.write_text(
            json.dumps(
                {
                    "stop_premium": "45.00",
                    "source": "OWNER",
                    "set_at": EVIDENCE_NOW.isoformat(),
                    "contract_symbol": "REPLACE_WITH_NIFTY_OPTION_TRADINGSYMBOL",
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(OwnerInputError) as ctx:
            load_manual_stop_json(stop, now=EVIDENCE_NOW)
        self.assertIn("placeholder", str(ctx.exception).lower())

    def test_07_future_manual_stop_rejected(self):
        root = _tmpdir()
        stop = root / "stop.json"
        stop.write_text(
            json.dumps(
                {
                    "stop_premium": "45.00",
                    "source": "OWNER",
                    "set_at": (EVIDENCE_NOW + timedelta(hours=2)).isoformat(),
                    "contract_symbol": "NIFTY30JAN22100CE",
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(OwnerInputError) as ctx:
            load_manual_stop_json(stop, now=EVIDENCE_NOW)
        self.assertIn("future", str(ctx.exception).lower())

    def test_08_desk_config_without_owner_approved_fails(self):
        root = _tmpdir()
        desk = root / "desk.json"
        _write_approved_desk(desk)
        payload = json.loads(desk.read_text(encoding="utf-8"))
        payload["owner_approved"] = False
        desk.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(OwnerInputError) as ctx:
            load_desk_config_json(desk)
        self.assertIn("owner_approved", str(ctx.exception))

    def test_09_desk_config_template_documentation_fails(self):
        root = _tmpdir()
        desk = root / "desk.json"
        _write_approved_desk(desk)
        payload = json.loads(desk.read_text(encoding="utf-8"))
        payload["_documentation"] = "TEMPLATE ONLY — still a template"
        desk.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(OwnerInputError) as ctx:
            load_desk_config_json(desk)
        self.assertIn("template", str(ctx.exception).lower())

    def test_10_legitimate_inputs_still_pass_offline_owner_checks(self):
        root = _tmpdir()
        desk = root / "desk.json"
        bars = root / "bars.json"
        stop = root / "stop.json"
        journal = root / "paper.sqlite"
        _write_approved_desk(desk)
        _write_genuine_bars(bars, now=EVIDENCE_NOW)
        _write_genuine_stop(stop, now=EVIDENCE_NOW)
        collector = CollectorFile()
        collector.append("status", collector_status(), EVIDENCE_NOW)

        report = run_operator_preflight(
            OperatorPreflightPaths(
                desk_config=desk,
                completed_bars=bars,
                manual_stop=stop,
                collector_status_log=collector.path,
                paper_journal=journal,
            ),
            now=EVIDENCE_NOW,
            process_alive=lambda: True,
        )
        self.assertEqual(_by_name(report, "owner_desk_config").status, PASS)
        self.assertEqual(_by_name(report, "owner_risk_settings").status, PASS)
        self.assertEqual(_by_name(report, "completed_underlying_bars").status, PASS)
        self.assertEqual(_by_name(report, "manual_stop").status, PASS)
        self.assertEqual(_by_name(report, "collector_status").status, PASS)
        self.assertEqual(_by_name(report, "paper_journal").status, PASS)
        self.assertEqual(_by_name(report, "operational_vs_syntactic").status, PASS)
        self.assertNotEqual(_by_name(report, "completed_underlying_bars").detail.find("kite_historical"), -1)

    def test_11_naive_stop_timestamp_fails(self):
        root = _tmpdir()
        stop = root / "stop.json"
        stop.write_text(
            json.dumps(
                {
                    "stop_premium": "45.00",
                    "source": "OWNER",
                    "set_at": "2026-12-16T10:15:00",
                    "contract_symbol": "NIFTY30JAN22100CE",
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(OwnerInputError) as ctx:
            load_manual_stop_json(stop, now=EVIDENCE_NOW)
        self.assertIn("timezone", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
