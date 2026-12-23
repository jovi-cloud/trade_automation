"""Phase E validation tests for independent PaperEngineService and UI separation."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import unittest
import urllib.request
import uuid
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.desk_ops.paper_engine_service import read_running_engine_endpoint
from src.desktop_app.composition import compose_desktop_boundary
from src.desktop_app.models import DeskCommand
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.qorvex_ui.main_window import QorvexMainWindow


REPO_ROOT = Path(__file__).resolve().parents[1]


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _write_temp_workspace(tmp_root: Path) -> Path:
    (tmp_root / "config" / "operator").mkdir(parents=True, exist_ok=True)
    (tmp_root / "data").mkdir(parents=True, exist_ok=True)
    (tmp_root / "logs").mkdir(parents=True, exist_ok=True)

    desk_cfg = tmp_root / "config" / "operator" / "desk_config.json"
    desk_cfg.write_text(
        (REPO_ROOT / "config" / "operator" / "desk_config.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    bars = [
        {
            "symbol": "NIFTY 50",
            "exchange": "NSE",
            "timeframe": "5m",
            "timestamp": (now_ist - timedelta(minutes=5 * (12 - i))).isoformat(),
            "open": str(22000 + i),
            "high": str(22010 + i),
            "low": str(21990 + i),
            "close": str(22005 + i),
            "volume": 1000 + i * 10,
            "source": "kite_historical",
            "is_complete": True,
            "volume_status": "AVAILABLE",
        }
        for i in range(12)
    ]
    stop_ts = (now_ist - timedelta(minutes=2)).isoformat()
    (tmp_root / "config" / "operator" / "completed_bars.json").write_text(
        json.dumps({"bars": bars}),
        encoding="utf-8",
    )
    (tmp_root / "config" / "operator" / "manual_stop.json").write_text(
        json.dumps(
            {
                "stop_premium": "45.00",
                "source": "OWNER",
                "set_at": stop_ts,
                "contract_symbol": "NIFTY25JAN24000CE",
            }
        ),
        encoding="utf-8",
    )
    (tmp_root / "logs" / "nifty_collector_status.jsonl").write_text(
        json.dumps(
            {
                "recorded_at": now_ist.isoformat(),
                "connection_state": "CONNECTED",
                "last_tick_at": (now_ist - timedelta(seconds=1)).isoformat(),
                "latest_1m_timestamp": (now_ist - timedelta(minutes=1)).isoformat(),
                "latest_5m_timestamp": (now_ist - timedelta(minutes=5)).isoformat(),
                "accepted_ticks": 120,
                "rejected_ticks": 0,
                "dropped_ticks": 0,
                "last_price": "22005.00",
                "persistence_enabled": True,
                "persistence_healthy": True,
                "reconcile_healthy": True,
                "feed_overall_state": "HEALTHY",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    paths_file = tmp_root / "config" / "operator" / "launch_paths.json"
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
    return paths_file


def _spawn_engine(
    tmp_root: Path,
    paths_file: Path,
    *,
    confirm_live_market_data_paper: bool = False,
) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    cmd = [
        sys.executable,
        "-m",
        "src.desk_ops.paper_engine_service",
        "--project-root",
        str(tmp_root),
        "--paths-file",
        str(paths_file),
        "--host",
        "127.0.0.1",
        "--port",
        "0",
    ]
    if confirm_live_market_data_paper:
        cmd.append("--confirm-live-market-data-paper")
    return subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _wait_for_endpoint(tmp_root: Path, timeout_s: float = 10.0) -> dict[str, object]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        ep = read_running_engine_endpoint(tmp_root)
        if isinstance(ep, dict) and ep.get("url"):
            try:
                with urllib.request.urlopen(f"{ep['url']}/api/health", timeout=1.0) as resp:
                    if resp.status == 200:
                        return ep
            except Exception:
                pass
        time.sleep(0.1)
    raise TimeoutError(f"PaperEngineService did not publish healthy endpoint under {tmp_root}")


def _shutdown_engine(url: str, proc: subprocess.Popen[str]) -> None:
    try:
        req = urllib.request.Request(
            f"{url.rstrip('/')}/api/shutdown",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2.0):
            pass
    except Exception:
        pass
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        proc.terminate()
        proc.wait(timeout=3.0)


class PaperEngineProcessSeparationTests(unittest.TestCase):
    def test_01_safety_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_start_ui_close_ui_reconnect_and_no_duplicate_sessions(self) -> None:
        import tempfile

        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            paths_file = _write_temp_workspace(tmp_root)
            proc = _spawn_engine(tmp_root, paths_file, confirm_live_market_data_paper=True)
            url = ""
            try:
                ep = _wait_for_endpoint(tmp_root)
                url = str(ep["url"])
                engine_pid = int(ep["pid"])

                # 1. Launch UI boundary -> discovers running PaperEngineService
                comp1 = compose_desktop_boundary(project_root=tmp_root, paths_file=paths_file)
                self.assertTrue(comp1.remote_attached)
                self.assertTrue(comp1.paper_attached)
                self.assertIsInstance(comp1.boundary, RemoteDeskEngineBoundary)

                win1 = QorvexMainWindow(
                    boundary=comp1.boundary,
                    journal_path=comp1.journal_path,
                    preferences_path=tmp_root / "ui_prefs.json",
                    project_root=tmp_root,
                )
                self.assertIn("CONNECTED", win1.pill_eng.text())

                # Confirm risk via UI boundary (updates in-memory state in remote PaperEngineService)
                r_conf = comp1.boundary.send_command(
                    DeskCommand(action="paper_confirm_risk", payload={"approved_by": "test_owner"})
                )
                self.assertTrue(r_conf.accepted, r_conf.message)

                ws1 = comp1.boundary.read_paper_workspace()
                self.assertTrue(ws1.paper_available)
                self.assertTrue(ws1.risk_confirmed)

                # Safety gate: without an active live collector, paper_start refuses cleanly
                r_start = comp1.boundary.send_command(DeskCommand(action="paper_start"))
                self.assertFalse(r_start.accepted)

                # 2. Close UI while engine remains running
                win1.close()
                time.sleep(0.15)

                # 3. Confirm engine process is still alive with same PID & preserved risk_confirmed state
                self.assertIsNone(proc.poll())
                with urllib.request.urlopen(f"{url}/api/health", timeout=2.0) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["pid"], engine_pid)
                session_id_1 = health.get("session_id")

                # 4. Restart UI and reconnect to existing service without creating a second session
                comp2 = compose_desktop_boundary(project_root=tmp_root, paths_file=paths_file)
                self.assertTrue(comp2.remote_attached)
                win2 = QorvexMainWindow(
                    boundary=comp2.boundary,
                    journal_path=comp2.journal_path,
                    preferences_path=tmp_root / "ui_prefs.json",
                    project_root=tmp_root,
                )
                ws2 = comp2.boundary.read_paper_workspace()
                self.assertTrue(ws2.paper_available)
                self.assertTrue(ws2.risk_confirmed)
                with urllib.request.urlopen(f"{url}/api/health", timeout=2.0) as resp:
                    health2 = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health2["pid"], engine_pid)
                self.assertEqual(health2.get("session_id"), session_id_1)
                win2.close()

                # 5. Verify SQLite has no duplicate session/trade rows
                journal_db = tmp_root / "data" / "paper_session.sqlite"
                if journal_db.exists():
                    with closing(sqlite3.connect(journal_db)) as conn:
                        tables = {
                            r[0]
                            for r in conn.execute(
                                "SELECT name FROM sqlite_master WHERE type='table'"
                            ).fetchall()
                        }
                        if "paper_trades" in tables:
                            cnt = conn.execute("SELECT COUNT(*) FROM paper_trades").fetchone()[0]
                            self.assertEqual(cnt, 0)

                # 6. Explicit shutdown
                _shutdown_engine(url, proc)
                stdout_txt = proc.stdout.read() if proc.stdout else ""
                stderr_txt = proc.stderr.read() if proc.stderr else ""
                self.assertEqual(proc.returncode, 0, f"stdout={stdout_txt!r} stderr={stderr_txt!r}")
                self.assertFalse((tmp_root / "logs" / "nifty_paper_engine_endpoint.json").exists())
            finally:
                if proc.poll() is None:
                    _shutdown_engine(url, proc)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()

    def test_03_single_instance_lock_refuses_second_engine(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            paths_file = _write_temp_workspace(tmp_root)
            proc1 = _spawn_engine(tmp_root, paths_file)
            url = ""
            try:
                ep = _wait_for_endpoint(tmp_root)
                url = str(ep["url"])

                # Attempt second engine launch on same workspace/lock
                proc2 = _spawn_engine(tmp_root, paths_file)
                try:
                    rc = proc2.wait(timeout=8.0)
                    out = (proc2.stdout.read() if proc2.stdout else "") + (proc2.stderr.read() if proc2.stderr else "")
                    self.assertEqual(rc, 4)
                    self.assertIn("duplicate_engine", out)
                finally:
                    if proc2.poll() is None:
                        proc2.terminate()
                        proc2.wait(timeout=3.0)
            finally:
                _shutdown_engine(url, proc1)

    def test_04_disconnect_reconnect_and_restart_recovery(self) -> None:
        import tempfile

        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            paths_file = _write_temp_workspace(tmp_root)
            proc1 = _spawn_engine(tmp_root, paths_file)
            url1 = ""
            try:
                ep1 = _wait_for_endpoint(tmp_root)
                url1 = str(ep1["url"])
                comp = compose_desktop_boundary(
                    project_root=tmp_root,
                    paths_file=paths_file,
                    engine_url=url1,
                )
                self.assertTrue(comp.remote_attached)
                self.assertTrue(comp.paper_attached)

                # Save a risk profile before shutting down engine 1
                cfg_payload = json.loads(
                    (tmp_root / "config" / "operator" / "desk_config.json").read_text(encoding="utf-8")
                )
                cfg_payload["risk_settings"]["per_trade_risk"] = "250"
                save_res = comp.boundary.send_command(
                    DeskCommand(
                        action="paper_save_risk_profile",
                        payload=cfg_payload,
                    )
                )
                self.assertTrue(save_res.accepted, save_res.message)

                # Disconnect by shutting down engine 1
                _shutdown_engine(url1, proc1)

                dash_down = comp.boundary.read_dashboard()
                self.assertIn("DISCONNECTED", dash_down.trading_engine_status)
                ws_down = comp.boundary.read_paper_workspace()
                self.assertFalse(ws_down.paper_available)
                self.assertEqual(ws_down.session_state, "DISCONNECTED")

                # Commands while disconnected must NOT succeed silently
                fail_cmd = comp.boundary.send_command(DeskCommand(action="paper_start"))
                self.assertFalse(fail_cmd.accepted)
                self.assertEqual(fail_cmd.status, "DISCONNECTED")

                # Restart engine 2 on same workspace -> recovers persisted risk profile
                proc2 = _spawn_engine(tmp_root, paths_file)
                url2 = ""
                try:
                    ep2 = _wait_for_endpoint(tmp_root)
                    url2 = str(ep2["url"])
                    comp2 = compose_desktop_boundary(
                        project_root=tmp_root,
                        paths_file=paths_file,
                        engine_url=url2,
                    )
                    dash_up = comp2.boundary.read_dashboard()
                    self.assertIn("REMOTE PID", dash_up.trading_engine_status)
                    risk_cfg = comp2.boundary.read_risk_config()
                    self.assertEqual(str(risk_cfg.settings.get("per_trade_risk")), "250")
                finally:
                    _shutdown_engine(url2, proc2)
            finally:
                if proc1.poll() is None:
                    _shutdown_engine(url1, proc1)

    def test_05_duplicate_request_id_and_forbidden_commands(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            paths_file = _write_temp_workspace(tmp_root)
            proc = _spawn_engine(tmp_root, paths_file, confirm_live_market_data_paper=True)
            url = ""
            try:
                ep = _wait_for_endpoint(tmp_root)
                url = str(ep["url"])
                comp = compose_desktop_boundary(
                    project_root=tmp_root,
                    paths_file=paths_file,
                    engine_url=url,
                )
                req_id = f"req-{uuid.uuid4()}"
                first = comp.boundary.send_command(
                    DeskCommand(
                        action="paper_confirm_risk",
                        payload={"approved_by": "test_owner", "request_id": req_id},
                    )
                )
                self.assertTrue(first.accepted)
                self.assertFalse(first.data.get("deduplicated"))

                retry = comp.boundary.send_command(
                    DeskCommand(
                        action="paper_confirm_risk",
                        payload={"approved_by": "test_owner", "request_id": req_id},
                    )
                )
                self.assertTrue(retry.accepted)
                self.assertTrue(retry.data.get("deduplicated"))

                forbidden = comp.boundary.send_command(DeskCommand(action="place_order"))
                self.assertFalse(forbidden.accepted)
                self.assertEqual(forbidden.status, "BLOCKED_BY_SAFETY_GATE")
            finally:
                _shutdown_engine(url, proc)

    def test_06_default_composition_no_silent_fallback_and_stale_endpoint_rejection(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        import tempfile
        import threading
        from src.desktop_app.boundary import LocalDeskEngineBoundary

        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            paths_file = _write_temp_workspace(tmp_root)

            # 1. Ordinary composition without running engine must NOT fall back to LocalDeskEngineBoundary
            comp = compose_desktop_boundary(
                project_root=tmp_root,
                paths_file=paths_file,
                engine_url="http://127.0.0.1:1",  # guaranteed unreachable
            )
            self.assertTrue(comp.remote_attached)
            self.assertFalse(comp.paper_attached)
            self.assertIsInstance(comp.boundary, RemoteDeskEngineBoundary)
            win = QorvexMainWindow(
                boundary=comp.boundary,
                journal_path=comp.journal_path,
                preferences_path=tmp_root / "ui_prefs.json",
                project_root=tmp_root,
            )
            self.assertIn("DISCONNECTED", win.pill_eng.text())
            win.close()

            # 2. Stale endpoint pointing to an unrelated HTTP service must be rejected
            class _UnrelatedHandler(BaseHTTPRequestHandler):
                def log_message(self, fmt, *args):
                    return

                def do_GET(self):
                    body = json.dumps({"status": "OK", "pid": os.getpid()}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            srv = HTTPServer(("127.0.0.1", 0), _UnrelatedHandler)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                stale_url = f"http://127.0.0.1:{srv.server_address[1]}"
                (tmp_root / "logs" / "nifty_paper_engine_endpoint.json").write_text(
                    json.dumps({"url": stale_url, "pid": 999999}),
                    encoding="utf-8",
                )
                comp_stale = compose_desktop_boundary(project_root=tmp_root, paths_file=paths_file)
                self.assertTrue(comp_stale.remote_attached)
                self.assertFalse(comp_stale.paper_attached)
                self.assertIsInstance(comp_stale.boundary, RemoteDeskEngineBoundary)
            finally:
                srv.shutdown()
                srv.server_close()

            # 3. Explicit development/test selection enables in-process LocalDeskEngineBoundary
            comp_local = compose_desktop_boundary(
                project_root=tmp_root,
                paths_file=paths_file,
                allow_in_process_fallback=True,
            )
            self.assertFalse(comp_local.remote_attached)
            self.assertIsInstance(comp_local.boundary, LocalDeskEngineBoundary)

    def test_07_malformed_ipc_request_fails_safely(self) -> None:
        import tempfile
        import urllib.error

        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            paths_file = _write_temp_workspace(tmp_root)
            proc = _spawn_engine(tmp_root, paths_file)
            url = ""
            try:
                ep = _wait_for_endpoint(tmp_root)
                url = str(ep["url"])
                req = urllib.request.Request(
                    f"{url}/api/command",
                    data=b"{bad-json",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=2.0)
                self.assertEqual(ctx.exception.code, 400)
                ctx.exception.close()

                # Engine stays healthy after malformed request
                with urllib.request.urlopen(f"{url}/api/health", timeout=2.0) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "OK")
                self.assertEqual(health["service"], "qorvex_paper_engine")
            finally:
                _shutdown_engine(url, proc)


if __name__ == "__main__":
    unittest.main()
