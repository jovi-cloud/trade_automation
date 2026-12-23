"""Operator entry for continuous live-data PAPER (M16.2 / M16.3).

Binds concrete provider factories from non-secret owner JSON paths and
delegates to ``src.desk_ops.cli.main``. Does not place broker orders.

For the local dashboard application prefer:
  python -m src.desk_ops.live_paper_app_main ...

Automated verification must not execute production options factories against live Kite.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from src.desk_ops.cli import main as desk_main
from src.desk_ops.config import DeskConfig
from src.desk_ops.live_paper_provider import (
    LivePaperComposeContext,
    LivePaperComposeError,
    compose_live_paper_bundle,
    production_live_paper_factories,
)
from src.desk_ops.live_paper_runtime import validate_paper_live_config
from src.desk_ops.owner_inputs import (
    OwnerInputError,
    load_completed_bars_json,
    load_desk_config_json,
    load_manual_stop_json,
    load_target_json,
)
from src.market_data.models import MarketBar
from src.options_paper.service import ManualStop, TargetInput


def _supervised_collector_liveness() -> Callable[[], bool]:
    """Read-only collector liveness from the supervisor lock (never starts or stops anything)."""
    from src.execution.collector_liveness import CollectorLivenessProbe

    return CollectorLivenessProbe().process_alive


def _take_path(args: list[str], flag: str) -> Path | None:
    if flag not in args:
        return None
    idx = args.index(flag)
    if idx + 1 >= len(args):
        raise LivePaperComposeError(f"{flag} requires a path")
    path = Path(args[idx + 1])
    del args[idx : idx + 2]
    return path


def _parse_operator_extras(argv: list[str]) -> tuple[list[str], dict[str, Path | None]]:
    """Pull operator-only flags; leave the rest for desk_ops CLI parse."""
    args = list(argv)
    paths = {
        "collector_status_log": _take_path(args, "--collector-status-log"),
        "desk_config": _take_path(args, "--desk-config"),
        "completed_bars": _take_path(args, "--completed-bars"),
        "manual_stop": _take_path(args, "--manual-stop"),
        "target": _take_path(args, "--target"),
    }
    return args, paths


def run_operator(
    argv: list[str] | None = None,
    *,
    config: DeskConfig | None = None,
    stop: ManualStop | None = None,
    target: TargetInput | None = None,
    completed_bars: list[MarketBar] | tuple[MarketBar, ...] | None = None,
    process_alive: Callable[[], bool] | None = None,
    reconciliation_factory: Callable[[LivePaperComposeContext], Any] | None = None,
    clock_start: datetime | None = None,
    session_end: datetime | None = None,
    factories: Any | None = None,
) -> int:
    """Compose the live PAPER bundle then run the continuous kite-live CLI path."""
    raw = list(sys.argv[1:] if argv is None else argv)
    try:
        desk_argv, paths = _parse_operator_extras(raw)
    except LivePaperComposeError as error:
        print(f"status=REFUSED reason={error}")
        return 3

    try:
        if config is None and paths["desk_config"] is not None:
            config = load_desk_config_json(paths["desk_config"])
        if completed_bars is None and paths["completed_bars"] is not None:
            completed_bars = load_completed_bars_json(paths["completed_bars"])
        if stop is None and paths["manual_stop"] is not None:
            stop = load_manual_stop_json(paths["manual_stop"])
        if target is None and paths["target"] is not None:
            target = load_target_json(paths["target"])
    except OwnerInputError as error:
        print(f"status=REFUSED reason={error}")
        print("live_quotes_reached_paper=false")
        print("orders_placed=0")
        print("shutdown=complete")
        return 3

    if config is None:
        print(
            "status=REFUSED reason="
            "owner_desk_config_required: pass --desk-config <json> or config="
        )
        return 3
    try:
        validate_paper_live_config(config)
    except Exception as error:  # noqa: BLE001
        print(f"status=REFUSED reason={error}")
        return 3

    clock = clock_start
    if clock is None:
        from src.market_data.session import IST

        clock = datetime.now(IST)
    if session_end is None:
        session_end = clock + timedelta(hours=6)

    provider = factories
    if provider is None:
        # Without an injected factory, reconciliation is read from the collector's own status
        # records; nothing is assumed caught up.
        provider = production_live_paper_factories(reconciliation_factory=reconciliation_factory)

    ctx = LivePaperComposeContext(
        clock_start=clock,
        config=config,
        collector_status_log=paths["collector_status_log"],
        process_alive=process_alive or _supervised_collector_liveness(),
        stop=stop,
        target=target,
        session_end=session_end,
        completed_bars=completed_bars,
    )
    print("composition=running")
    print("operator_entry=live_paper_operator")
    try:
        result = compose_live_paper_bundle(ctx, provider)
    except LivePaperComposeError as error:
        print(f"status=REFUSED reason={error}")
        print("live_quotes_reached_paper=false")
        print("orders_placed=0")
        print("shutdown=complete")
        return 3
    print("composition=ok")
    print("bundle_constructed=true")

    return desk_main(
        desk_argv,
        config=result.config,
        stop=stop,
        target=target,
        live_paper_bundle=result.bundle,
    )


def main(argv: list[str] | None = None) -> int:
    return run_operator(argv)


if __name__ == "__main__":
    raise SystemExit(main())
