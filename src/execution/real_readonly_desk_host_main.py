"""CLI host entry for REAL read-only desk (R1.6).

Does not auto-start. Does not place/modify/cancel orders.
Does not automatically open live Kite transports.
Feed objects must be bound by an in-process integrator; this CLI supports
status inspection and documents the sustained host API.

For sustained operation with genuine feeds, construct ``RealReadOnlyDeskHost``
in-process, call ``compose_bindings_from_sources(...)``, then confirm/enable/start.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.real_readonly_desk_host import (
    RealDeskHostError,
    RealReadOnlyDeskHost,
    RealReadOnlyDeskHostPaths,
)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="REAL read-only desk host CLI (no order mutation)."
    )
    parser.add_argument(
        "command",
        choices=("status",),
        help="status=inspect host gaps without starting",
    )
    parser.add_argument("--ledger", type=Path, default=None)
    parser.add_argument("--desk-config", type=Path, default=None)
    parser.add_argument("--collector-status-log", type=Path, default=None)
    parser.add_argument("--collector-lock-path", type=Path, default=None)
    parser.add_argument("--paths-file", type=Path, default=None)
    return parser


def _merge_paths(args: argparse.Namespace) -> RealReadOnlyDeskHostPaths:
    data: dict[str, Any] = {}
    if args.paths_file is not None:
        payload = json.loads(Path(args.paths_file).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("paths_file_must_be_object")
        data = payload

    def pick(name: str) -> Path | None:
        attr = name.replace("-", "_")
        cli = getattr(args, attr, None)
        if cli is not None:
            return Path(cli)
        raw = data.get(name) or data.get(attr)
        return None if raw in (None, "") else Path(str(raw))

    ledger = pick("ledger")
    if ledger is None:
        raise ValueError("ledger_required")
    return RealReadOnlyDeskHostPaths(
        ledger=ledger,
        desk_config=pick("desk_config"),
        collector_status_log=pick("collector_status_log"),
        collector_lock_path=pick("collector_lock_path"),
    )


def _print_status(payload: dict[str, Any]) -> None:
    print(f"host_state={payload.get('host_state')}")
    print(f"session_real_enabled={str(bool(payload.get('session_real_enabled'))).lower()}")
    print(f"risk_confirmation_present={str(bool(payload.get('risk_confirmation_present'))).lower()}")
    print(f"collector_process_state={payload.get('collector_process_state')}")
    print(f"collector_data_freshness={payload.get('collector_data_freshness')}")
    print(f"collector_health_state={payload.get('collector_health_state')}")
    print(f"underlying_feed_state={payload.get('underlying_feed_state')}")
    print(f"options_feed_state={payload.get('options_feed_state')}")
    print(f"broker_connection_state={payload.get('broker_connection_state')}")
    print(f"reconciliation_status={payload.get('reconciliation_status')}")
    print(
        "last_successful_reconciliation_at="
        f"{payload.get('last_successful_reconciliation_at')}"
    )
    print(f"unresolved_discrepancy_count={payload.get('unresolved_discrepancy_count')}")
    blocked = payload.get("blocked_reasons") or []
    print(f"blocked_reasons={','.join(str(x) for x in blocked) if blocked else 'none'}")
    print(f"order_mutation_enabled={str(bool(payload.get('order_mutation_enabled'))).lower()}")
    print(f"real_execution_available={str(bool(REAL_EXECUTION_AVAILABLE)).lower()}")
    print("endurance_claim=none")


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    print("orders_placed=0")
    print(f"order_mutation_enabled={str(order_mutation_enabled()).lower()}")
    print("real_read_only_desk_host=true")
    try:
        paths = _merge_paths(args)
    except Exception as error:  # noqa: BLE001
        print(f"status=REFUSED reason={error}")
        return 3

    host = RealReadOnlyDeskHost(paths=paths)
    if args.command == "status":
        try:
            payload = host.status()
        except RealDeskHostError as error:
            print(f"status=REFUSED reason={error}")
            return 2
        print("status=OK")
        _print_status(payload)
        print(
            "operator_hint=bind genuine feeds via RealReadOnlyDeskHost."
            "compose_bindings_from_sources then confirm/enable/start in-process"
        )
        return 0
    print("status=REFUSED reason=unknown_command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
