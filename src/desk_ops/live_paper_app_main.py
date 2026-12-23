"""CLI entry for the local NIFTY PAPER application (M16.3 / M16.4).

Example:

  python -B -m src.desk_ops.live_paper_app_main ^
    --confirm-live-market-data-paper ^
    --paths-file config\\operator\\launch_paths.json ^
    --bind 127.0.0.1 --port 8765

Transport connect stays disabled. Does not auto-start trading unless --auto-start.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.live_paper_app_server import LivePaperAppServer


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Local NIFTY live-data PAPER operator application (PAPER only)."
    )
    parser.add_argument("--paper-journal", type=Path, default=None)
    parser.add_argument("--desk-config", type=Path, default=None)
    parser.add_argument("--completed-bars", type=Path, default=None)
    parser.add_argument("--manual-stop", type=Path, default=None)
    parser.add_argument("--target", type=Path, default=None)
    parser.add_argument("--collector-status-log", type=Path, default=None)
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=None,
        help="Non-secret JSON with paper_journal, desk_config, completed_bars, manual_stop, collector_status_log.",
    )
    parser.add_argument(
        "--confirm-live-market-data-paper",
        action="store_true",
        help="Required for START. Approves live market data into PAPER only.",
    )
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--auto-start",
        action="store_true",
        help="Attempt START immediately after UI bind (still requires confirm + inputs).",
    )
    return parser


def _load_paths(args: argparse.Namespace) -> LivePaperAppPaths:
    data: dict = {}
    if args.paths_file is not None:
        payload = json.loads(Path(args.paths_file).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("paths_file_must_be_object")
        data = payload

    def pick(name: str) -> Path | None:
        cli = getattr(args, name, None)
        if cli is not None:
            return Path(cli)
        raw = data.get(name)
        return None if raw in (None, "") else Path(str(raw))

    journal = pick("paper_journal")
    if journal is None:
        raise ValueError("paper_journal_required")
    return LivePaperAppPaths(
        journal=journal,
        desk_config=pick("desk_config"),
        completed_bars=pick("completed_bars"),
        manual_stop=pick("manual_stop"),
        target=pick("target"),
        collector_status_log=pick("collector_status_log"),
    )


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        paths = _load_paths(args)
    except Exception as error:  # noqa: BLE001
        print(f"status=REFUSED reason={error}")
        print("orders_placed=0")
        return 3
    app = LivePaperApplication(
        paths=paths,
        confirm_live_market_data_paper=bool(args.confirm_live_market_data_paper),
        connect_on_start=False,
        clock_start=datetime.now().astimezone(),
    )
    server = LivePaperAppServer(app, host=args.bind, port=args.port)
    url = server.start()
    print("execution_mode=PAPER")
    print("broker_execution=disabled")
    print("orders_placed=0")
    print("connect_on_start=false")
    print("auto_start=" + str(bool(args.auto_start)).lower())
    print(f"confirm_live_market_data_paper={str(args.confirm_live_market_data_paper).lower()}")
    print(f"ui_url={url}")
    print(f"paper_journal={paths.journal}")
    gaps = app.prerequisite_gaps()
    print(f"missing_dependencies={','.join(gaps) if gaps else 'none'}")
    print("status=UI_READY")
    if args.auto_start:
        try:
            app.start()
            print("status=STARTED")
        except Exception as error:  # noqa: BLE001
            print(f"status=REFUSED reason={error}")
    print("operator_hint=run offline preflight; open ui_url; START only after written approval")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("status=STOPPING")
        try:
            app.stop()
        except Exception:  # noqa: BLE001
            pass
        server.stop()
        print("shutdown=complete")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
