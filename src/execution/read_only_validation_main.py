"""CLI for REAL read-only readiness / live checklist (R1.7).

Examples:

  python -B -m src.execution.read_only_validation_main checklist
  python -B -m src.execution.read_only_validation_main readiness --data-source MOCK

Does not connect to Kite, start the collector, open a database, or place orders.
Uses config/operator/launch_paths.json when present (same discovery as operator preflight).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.live_validation_checklist import format_live_validation_checklist
from src.execution.read_only_readiness import assess_read_only_readiness
from src.execution.validation_sources import SOURCE_MOCK, require_source

# Standard operator layout: <repo>/config/operator/launch_paths.json
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_LAUNCH_PATHS = _REPO_ROOT / "config" / "operator" / "launch_paths.json"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="REAL read-only readiness and live validation checklist (no live connect)."
    )
    parser.add_argument(
        "command",
        choices=("checklist", "readiness"),
        help="checklist=print live approval gate; readiness=offline/mock readiness assessment",
    )
    parser.add_argument(
        "--data-source",
        default=SOURCE_MOCK,
        help="Mandatory source label for readiness (default MOCK).",
    )
    parser.add_argument("--desk-config", type=Path, default=None)
    parser.add_argument("--collector-status-log", type=Path, default=None)
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=None,
        help=(
            "Non-secret JSON with desk_config/collector_status_log paths. "
            "Defaults to config/operator/launch_paths.json when present."
        ),
    )
    return parser


def _discover_default_paths_file() -> Path | None:
    cwd_candidate = Path("config") / "operator" / "launch_paths.json"
    if cwd_candidate.is_file():
        return cwd_candidate
    if _DEFAULT_LAUNCH_PATHS.is_file():
        return _DEFAULT_LAUNCH_PATHS
    return None


def _resolution_root(paths_file: Path) -> Path:
    resolved = paths_file.resolve()
    if resolved.parent.name == "operator" and resolved.parent.parent.name == "config":
        return resolved.parents[2]
    return Path.cwd()


def _resolve_path(raw: str | Path, *, base: Path) -> Path:
    path = Path(raw)
    if path.is_absolute():
        return path
    return (base / path).resolve()


def _merge_offline_paths(args: argparse.Namespace) -> tuple[Path | None, Path | None]:
    """Resolve desk_config + collector_status_log from CLI / launch_paths (no secrets)."""
    data: dict = {}
    paths_file = args.paths_file
    if paths_file is None:
        paths_file = _discover_default_paths_file()
    base = Path.cwd()
    if paths_file is not None:
        paths_file = Path(paths_file)
        payload = json.loads(paths_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("paths_file_must_be_object")
        data = payload
        base = _resolution_root(paths_file)

    def pick(name: str) -> Path | None:
        attr = name.replace("-", "_")
        cli = getattr(args, attr, None)
        if cli is not None:
            return _resolve_path(cli, base=Path.cwd())
        raw = data.get(name) or data.get(name.replace("_", "-"))
        if raw in (None, ""):
            return None
        return _resolve_path(str(raw), base=base)

    return pick("desk_config"), pick("collector_status_log")


def _kite_session_file_present() -> bool | None:
    """Path existence only — never read session contents."""
    try:
        from src.integrations.kite.config import DEFAULT_TOKEN_STORE_PATH
        from src.integrations.kite.storage import LocalTokenStore

        return LocalTokenStore(DEFAULT_TOKEN_STORE_PATH).path.is_file()
    except Exception:  # noqa: BLE001
        return None


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    print("orders_placed=0")
    print(f"order_mutation_enabled={str(order_mutation_enabled()).lower()}")
    print(f"real_execution_available={str(bool(REAL_EXECUTION_AVAILABLE)).lower()}")

    if args.command == "checklist":
        print("status=OK")
        print(format_live_validation_checklist())
        print("live_connection_initiated=false")
        return 0

    if args.command == "readiness":
        try:
            source = require_source(args.data_source)
        except ValueError as error:
            print(f"status=REFUSED reason={error}")
            return 2
        if source in {"LIVE_MARKET_DATA", "LIVE_BROKER_READ"}:
            print("status=REFUSED reason=live_readiness_requires_harness_approval")
            print("operator_hint=use checklist; do not pass live sources to this offline CLI")
            return 2
        try:
            desk_config, collector_status_log = _merge_offline_paths(args)
        except Exception as error:  # noqa: BLE001
            print(f"status=REFUSED reason=paths_file_invalid:{type(error).__name__}")
            return 3

        kite_present = _kite_session_file_present()
        report = assess_read_only_readiness(
            data_source=source,
            now=datetime.now().astimezone(),
            desk_config_path=desk_config,
            collector_status_log_path=collector_status_log,
            kite_session_file_present=kite_present,
            # Offline CLI: no live feeds/collector process/broker — those stay NOT_TESTED.
            test_feed_health=False,
            test_collector=False,
            test_broker_read=False,
            # Session-file path presence is offline-safe; do not mark auth as PASS without it.
            test_kite_auth=True,
            test_nifty_ops_dsn=True,
            test_collector_status_log_path=True,
        )
        print("status=OK")
        for line in report.to_status_lines():
            print(line)
        return 0

    print("status=REFUSED reason=unknown_command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
