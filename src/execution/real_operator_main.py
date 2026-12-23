"""CLI / process host for the REAL read-only runtime operator (R1.5).

Sustained control keeps ``RealReadOnlyOperator`` in-process (session enablement
is memory-local). One-shot ``status`` inspects prerequisite gaps without starting.

Examples:

  python -B -m src.execution.real_operator_main status --ledger ... --desk-config ...
  python -B -m src.execution.real_operator_main run ^
    --confirm-real-read-only --ledger ... --desk-config ... --collector-status-log ...

Does not auto-start without ``run`` + ``--confirm-real-read-only``.
Does not place/modify/cancel orders. Does not stop the market-data collector.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.real_operator import (
    RealOperatorError,
    RealOperatorHealthBindings,
    RealOperatorPaths,
    RealReadOnlyOperator,
)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="REAL read-only runtime operator (no order mutation)."
    )
    parser.add_argument(
        "command",
        choices=("status", "run", "stop-signal-check"),
        help="status=inspect gaps; run=in-process enable+start+tick loop",
    )
    parser.add_argument("--ledger", type=Path, default=None)
    parser.add_argument("--desk-config", type=Path, default=None)
    parser.add_argument("--collector-status-log", type=Path, default=None)
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=None,
        help="Non-secret JSON with ledger, desk_config, collector_status_log.",
    )
    parser.add_argument(
        "--confirm-real-read-only",
        action="store_true",
        help="Required for run. Enables session-scoped REAL read-only mode only.",
    )
    parser.add_argument(
        "--allow-live-broker-read",
        action="store_true",
        help=(
            "Compose KiteBrokerReadClient from existing LocalTokenStore for read-only "
            "reconcile. Still never enables order mutation."
        ),
    )
    parser.add_argument(
        "--after-restart",
        action="store_true",
        help="Use AFTER_APPLICATION_RESTART reconciliation trigger on start.",
    )
    parser.add_argument(
        "--tick-seconds",
        type=float,
        default=1.0,
        help="Host loop sleep between maybe_run_periodic checks.",
    )
    parser.add_argument(
        "--stop-file",
        type=Path,
        default=None,
        help="Optional stop signal file path; when present, run loop exits cleanly.",
    )
    return parser


def _merge_paths(args: argparse.Namespace) -> RealOperatorPaths:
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
    return RealOperatorPaths(
        ledger=ledger,
        desk_config=pick("desk_config"),
        collector_status_log=pick("collector_status_log"),
    )


def _print_status(payload: dict[str, Any]) -> None:
    print(f"app_state={payload.get('app_state')}")
    print(f"execution_mode={payload.get('execution_mode')}")
    print(f"order_mutation_enabled={str(bool(payload.get('order_mutation_enabled'))).lower()}")
    print(f"real_execution_available={str(bool(REAL_EXECUTION_AVAILABLE)).lower()}")
    print(f"session_real_enabled={str(bool(payload.get('session_real_enabled'))).lower()}")
    print(f"started={str(bool(payload.get('started'))).lower()}")
    print(f"ready={str(bool(payload.get('ready'))).lower()}")
    print(f"broker_connection_state={payload.get('broker_connection_state')}")
    print(f"reconciliation_status={payload.get('reconciliation_status')}")
    print(
        "last_successful_reconciliation_at="
        f"{payload.get('last_successful_reconciliation_at')}"
    )
    print(f"open_broker_order_count={payload.get('open_broker_order_count')}")
    print(f"broker_position_count={payload.get('broker_position_count')}")
    print(f"unresolved_discrepancy_count={payload.get('unresolved_discrepancy_count')}")
    print(f"real_execution_gate_status={payload.get('real_execution_gate_status')}")
    print(f"risk_profile_id={payload.get('risk_profile_id')}")
    print(
        "risk_confirmation_present="
        f"{str(bool(payload.get('risk_confirmation_present'))).lower()}"
    )
    blocked = payload.get("blocked_reasons") or []
    print(f"blocked_reasons={','.join(str(x) for x in blocked) if blocked else 'none'}")
    if payload.get("last_refuse_reason"):
        print(f"last_refuse_reason={payload.get('last_refuse_reason')}")
    prereq = payload.get("prerequisites") or {}
    gaps = prereq.get("gaps") or []
    print(f"prerequisite_gaps={','.join(str(x) for x in gaps) if gaps else 'none'}")


def _build_operator(args: argparse.Namespace, paths: RealOperatorPaths) -> RealReadOnlyOperator:
    return RealReadOnlyOperator(
        paths=paths,
        health=RealOperatorHealthBindings(),
        allow_production_kite_read=bool(args.allow_live_broker_read),
    )


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    print("orders_placed=0")
    print(f"order_mutation_enabled={str(order_mutation_enabled()).lower()}")
    print("real_read_only_operator=true")

    try:
        paths = _merge_paths(args)
    except Exception as error:  # noqa: BLE001
        print(f"status=REFUSED reason={error}")
        return 3

    if args.command == "stop-signal-check":
        stop_file = args.stop_file
        present = bool(stop_file is not None and Path(stop_file).exists())
        print(f"stop_signal={str(present).lower()}")
        print("status=OK")
        return 0

    operator = _build_operator(args, paths)

    if args.command == "status":
        try:
            payload = operator.status()
        except Exception as error:  # noqa: BLE001
            print(f"status=REFUSED reason={type(error).__name__}")
            return 2
        print("status=OK")
        _print_status(payload)
        return 0

    if args.command == "run":
        if not args.confirm_real_read_only:
            print("status=REFUSED reason=confirm_real_read_only_required")
            return 2
        if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
            print("status=REFUSED reason=order_mutation_gate_must_remain_disabled")
            return 2
        try:
            if paths.desk_config is not None:
                confirmed = operator.confirm_risk_profile()
                print(f"risk_profile_id={confirmed.get('risk_profile_id')}")
                print("risk_confirmation=session_confirmed")
            operator.enable_session(explicit=True)
            payload = operator.start(
                now=datetime.now().astimezone(),
                after_restart=bool(args.after_restart),
            )
            print("status=STARTED")
            _print_status(payload)
            print("operator_hint=Ctrl+C or stop-file ends loop; collector is not signalled")
            stop_file = args.stop_file
            try:
                while True:
                    if stop_file is not None and Path(stop_file).exists():
                        print("status=STOP_SIGNAL")
                        break
                    operator.tick(now=datetime.now().astimezone())
                    time.sleep(max(0.1, float(args.tick_seconds)))
            except KeyboardInterrupt:
                print("status=INTERRUPT")
            finally:
                stopped = operator.stop()
                print("status=STOPPED")
                _print_status(stopped)
            return 0
        except RealOperatorError as error:
            print(f"status=REFUSED reason={error}")
            try:
                operator.stop()
            except Exception:  # noqa: BLE001
                pass
            return 2
        except Exception as error:  # noqa: BLE001
            print(f"status=REFUSED reason={type(error).__name__}")
            try:
                operator.stop()
            except Exception:  # noqa: BLE001
                pass
            return 2

    print("status=REFUSED reason=unknown_command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
