"""Independent background PAPER engine service with single-instance lock & local IPC."""

from __future__ import annotations

import argparse
import json
import os
import signal
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.monitoring.errors import DuplicateCollectorError
from src.monitoring.lock import SingleInstanceCollectorLock
from src.operations.log_redaction import install as install_log_redaction

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_ENGINE_LOCK_REL = Path("logs") / "nifty_paper_engine.lock"
DEFAULT_ENGINE_ENDPOINT_REL = Path("logs") / "nifty_paper_engine_endpoint.json"


def _resolve_path(root: Path, raw: object) -> Path | None:
    if raw in (None, ""):
        return None
    p = Path(str(raw))
    return p if p.is_absolute() else (root / p)


class PaperEngineService:
    """Standalone background PAPER engine process wrapper with single-instance protection."""

    def __init__(
        self,
        *,
        project_root: Path,
        paths: LivePaperAppPaths,
        host: str = "127.0.0.1",
        port: int = 8765,
        confirm_live_market_data_paper: bool = False,
        lock_path: Path | None = None,
        endpoint_path: Path | None = None,
    ) -> None:
        self._root = Path(project_root)
        self._paths = paths
        self._host = host
        self._port = port
        self._lock_path = lock_path or (self._root / DEFAULT_ENGINE_LOCK_REL)
        self._endpoint_path = endpoint_path or (self._root / DEFAULT_ENGINE_ENDPOINT_REL)
        self._lock = SingleInstanceCollectorLock(
            self._lock_path,
            role="nifty_paper_engine_service",
        )
        self._stop_event = threading.Event()
        self.app = LivePaperApplication(
            paths=paths,
            confirm_live_market_data_paper=confirm_live_market_data_paper,
            connect_on_start=False,
            clock_start=datetime.now(IST),
        )
        self.server = LivePaperAppServer(
            self.app,
            host=host,
            port=port,
            on_shutdown=self.request_shutdown,
        )
        self.url: str | None = None

    @property
    def stop_event(self) -> threading.Event:
        return self._stop_event

    def request_shutdown(self) -> None:
        self._stop_event.set()

    def start(self) -> str:
        self._lock.acquire()
        try:
            self.url = self.server.start()
            self._endpoint_path.parent.mkdir(parents=True, exist_ok=True)
            self._endpoint_path.write_text(
                json.dumps(
                    {
                        "url": self.url.rstrip("/"),
                        "host": self._host,
                        "port": self.server.bound_port,
                        "pid": os.getpid(),
                        "started_at": datetime.now(IST).isoformat(),
                        "real_execution_available": REAL_EXECUTION_AVAILABLE,
                        "order_mutation_enabled": order_mutation_enabled(),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            return self.url
        except Exception:
            self._lock.release()
            raise

    def stop(self) -> None:
        try:
            if getattr(self.app, "app_state", "") in ("APP_RUNNING", "APP_PAUSED", "RUNNING", "PAUSED"):
                try:
                    self.app.stop()
                except Exception:  # noqa: BLE001
                    pass
            self.server.stop()
        finally:
            try:
                self._endpoint_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._lock.release()


def read_running_engine_endpoint(
    project_root: Path,
    *,
    endpoint_path: Path | None = None,
) -> dict[str, object] | None:
    target = endpoint_path or (Path(project_root) / DEFAULT_ENGINE_ENDPOINT_REL)
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def main(argv: list[str] | None = None) -> int:
    install_log_redaction()
    parser = argparse.ArgumentParser(description="QORVEX Independent PAPER Engine Service")
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
    )
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=None,
    )
    parser.add_argument("--bind", "--host", dest="bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--lock-path",
        type=Path,
        default=None,
        help="Optional isolated lock path. Production default remains logs/nifty_paper_engine.lock.",
    )
    parser.add_argument(
        "--endpoint-path",
        type=Path,
        default=None,
        help="Optional isolated endpoint path. Production default remains logs/nifty_paper_engine_endpoint.json.",
    )
    parser.add_argument("--confirm-live-market-data-paper", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.project_root)
    paths_file = args.paths_file or (root / "config" / "operator" / "launch_paths.json")
    if not paths_file.exists():
        print(f"status=REFUSED reason=paths_file_missing:{paths_file}", flush=True)
        return 2
    payload = json.loads(paths_file.read_text(encoding="utf-8"))
    journal = _resolve_path(root, payload.get("paper_journal"))
    if journal is None:
        print("status=REFUSED reason=paper_journal_required", flush=True)
        return 2
    paths = LivePaperAppPaths(
        journal=journal,
        desk_config=_resolve_path(root, payload.get("desk_config")),
        completed_bars=_resolve_path(root, payload.get("completed_bars")),
        manual_stop=_resolve_path(root, payload.get("manual_stop")),
        target=_resolve_path(root, payload.get("target")),
        collector_status_log=_resolve_path(root, payload.get("collector_status_log")),
    )
    service = PaperEngineService(
        project_root=root,
        paths=paths,
        host=args.bind,
        port=args.port,
        confirm_live_market_data_paper=bool(args.confirm_live_market_data_paper),
        lock_path=args.lock_path,
        endpoint_path=args.endpoint_path,
    )
    try:
        url = service.start()
    except DuplicateCollectorError as exc:
        print(f"status=REFUSED reason=duplicate_engine:{exc}", flush=True)
        return 4

    def _sig(_signum, _frame):
        service.request_shutdown()

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)

    print(f"status=ENGINE_READY pid={os.getpid()} url={url} real_execution_available={REAL_EXECUTION_AVAILABLE}", flush=True)
    try:
        while not service.stop_event.is_set():
            time.sleep(0.25)
    finally:
        service.stop()
        print("status=ENGINE_STOPPED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
