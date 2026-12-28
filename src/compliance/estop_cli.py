"""UI-independent emergency stop: ``python -m src.compliance.estop_cli --db <path> status|activate``.

Works directly on the persistent ``EmergencyStopController`` state file, so it does not need the desktop UI,
the engine HTTP endpoint or a broker connection. ``activate`` only blocks new risk-increasing admissions; exits and
cancels stay permitted. Clearing a stop is deliberately not offered here: recovery uses the authorised recovery
workflow. There is no default path; the operator names the state file explicitly.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from src.compliance.audit_trail import AuditTrailStore
from src.compliance.emergency_stop import EmergencyStopController


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m src.compliance.estop_cli", description=__doc__.splitlines()[0])
    p.add_argument("--db", required=True, type=Path, help="Emergency-stop SQLite state file.")
    p.add_argument("--audit-db", type=Path, default=None, help="Audit trail SQLite file to record the activation.")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    act = sub.add_parser("activate")
    act.add_argument("--actor", required=True)
    act.add_argument("--reason", required=True)
    return p


def main(argv: list[str] | None = None, *, out=print) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "status" and not args.db.exists():
        out(json.dumps({"stopped": None, "detail": "state file not found", "db": str(args.db)}))
        return 2
    audit = AuditTrailStore(args.audit_db) if args.audit_db else None
    ctl = EmergencyStopController(args.db, audit_store=audit)
    if args.command == "activate":
        state = ctl.activate_stop(actor=args.actor, reason=args.reason,
                                  correlation_id=f"estop-cli-{uuid.uuid4().hex[:12]}")
    else:
        state = ctl.read_state()
    blocked, why = ctl.is_admission_blocked()
    out(json.dumps({"stopped": state.stopped, "admissions_blocked": blocked, "detail": why,
                    "generation": state.generation, "updated_at": state.updated_at,
                    "integrity_issues": ctl.verify_integrity()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
