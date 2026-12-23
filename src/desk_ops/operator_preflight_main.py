"""CLI entry for offline operator preflight (M16.4).

Does not connect to Kite, start the runtime, admit trades, or print secrets.

Preferred (uses config/operator/launch_paths.json when present):

  .\\.venv\\Scripts\\python.exe -B -m src.desk_ops.operator_preflight_main

Or explicitly:

  .\\.venv\\Scripts\\python.exe -B -m src.desk_ops.operator_preflight_main ^
    --paths-file config\\operator\\launch_paths.json
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from src.desk_ops.operator_preflight import (
    OperatorPreflightPaths,
    preflight_exit_code,
    run_operator_preflight,
)

# Standard operator layout: <repo>/config/operator/launch_paths.json
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_LAUNCH_PATHS = _REPO_ROOT / "config" / "operator" / "launch_paths.json"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Offline preflight for NIFTY live-data PAPER (no Kite connect)."
    )
    parser.add_argument("--desk-config", type=Path, default=None)
    parser.add_argument("--completed-bars", type=Path, default=None)
    parser.add_argument("--manual-stop", type=Path, default=None)
    parser.add_argument("--collector-status-log", type=Path, default=None)
    parser.add_argument("--paper-journal", type=Path, default=None)
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=None,
        help=(
            "JSON with desk_config/completed_bars/manual_stop/collector_status_log/"
            "paper_journal paths (non-secret). Defaults to "
            "config/operator/launch_paths.json when that file exists."
        ),
    )
    parser.add_argument(
        "--allow-missing-manual-stop",
        action="store_true",
        help="Mark manual_stop as NOT_VERIFIED instead of FAIL when omitted.",
    )
    return parser


def _discover_default_paths_file() -> Path | None:
    """Prefer cwd-relative launch_paths, then the repo-standard location."""
    cwd_candidate = Path("config") / "operator" / "launch_paths.json"
    if cwd_candidate.is_file():
        return cwd_candidate
    if _DEFAULT_LAUNCH_PATHS.is_file():
        return _DEFAULT_LAUNCH_PATHS
    return None


def _resolution_root(paths_file: Path) -> Path:
    """Repo-root relative entries in the standard operator layout."""
    resolved = paths_file.resolve()
    if resolved.parent.name == "operator" and resolved.parent.parent.name == "config":
        return resolved.parents[2]
    return Path.cwd()


def _resolve_path(raw: str | Path, *, base: Path) -> Path:
    path = Path(raw)
    if path.is_absolute():
        return path
    return (base / path).resolve()


def _merge_paths_file(args: argparse.Namespace) -> OperatorPreflightPaths:
    data: dict = {}
    paths_file = args.paths_file
    if paths_file is None:
        paths_file = _discover_default_paths_file()
    base = Path.cwd()
    if paths_file is not None:
        paths_file = Path(paths_file)
        payload = json.loads(paths_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("paths_file must be a JSON object")
        data = payload
        base = _resolution_root(paths_file)

    def pick(name: str) -> Path | None:
        cli = getattr(args, name.replace("-", "_"), None)
        if cli is not None:
            return _resolve_path(cli, base=Path.cwd()) if not Path(cli).is_absolute() else Path(cli)
        raw = data.get(name) or data.get(name.replace("_", "-"))
        if raw in (None, ""):
            return None
        return _resolve_path(str(raw), base=base)

    return OperatorPreflightPaths(
        desk_config=pick("desk_config"),
        completed_bars=pick("completed_bars"),
        manual_stop=pick("manual_stop"),
        collector_status_log=pick("collector_status_log"),
        paper_journal=pick("paper_journal"),
        require_manual_stop=not args.allow_missing_manual_stop,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        paths = _merge_paths_file(args)
    except Exception as error:  # noqa: BLE001
        print(f"status=REFUSED reason=paths_file_invalid:{type(error).__name__}")
        print("orders_placed=0")
        return 3
    report = run_operator_preflight(paths, now=datetime.now().astimezone())
    for line in report.to_status_lines():
        print(line)
    if report.ok:
        print("status=PASS")
        print(
            "next=launch_ui_then_start_only_after_written_owner_approval_and_market_open"
        )
    else:
        print("status=FAIL")
        print("next=fix_FAIL_checks_before_any_live_data_PAPER_start")
    print("shutdown=complete")
    return preflight_exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
