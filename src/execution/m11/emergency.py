"""M11H persistent emergency-stop.

A local stop blocks admission immediately. Persistence survives process
restart of the isolated store. Local cancellation preparation is never treated
as broker-side cancellation. Live cancel requests are not transmitted.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.execution.gates import broker_cancel_all_enabled, order_mutation_enabled
from src.execution.m9.contracts import require_aware
from src.execution.m10.emergency import evaluate_m10_emergency_stop


class EmergencyStopStoreError(RuntimeError):
    """Emergency-stop persistence failed closed."""


@dataclass
class PersistentEmergencyStop:
    path: Path
    actor: str = "m11"

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"stopped": False, "generation": 0, "reason": "", "actor": "", "correlation_id": ""}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise EmergencyStopStoreError(f"emergency_stop_unreadable:{type(exc).__name__}") from exc
        if not isinstance(data, dict) or "stopped" not in data:
            raise EmergencyStopStoreError("emergency_stop_corrupt_fail_closed")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)

    def snapshot(self) -> dict[str, Any]:
        try:
            data = self._read()
            corrupt = False
        except EmergencyStopStoreError:
            data = {"stopped": True, "generation": 1, "reason": "STATE_LOST_FAIL_CLOSED"}
            corrupt = True
        return {
            "stopped": bool(data.get("stopped")),
            "generation": int(data.get("generation") or 0),
            "reason": data.get("reason") or "",
            "actor": data.get("actor") or "",
            "correlation_id": data.get("correlation_id") or "",
            "updated_at": data.get("updated_at"),
            "corrupt_fail_closed": corrupt,
            "admission_blocked": bool(data.get("stopped")) or corrupt,
            "live_cancel_transmitted": False,
            "broker_cancel_all_enabled": bool(broker_cancel_all_enabled()),
            "order_mutation_enabled": bool(order_mutation_enabled()),
        }

    def activate(self, *, reason: str, correlation_id: str, now: datetime | None = None) -> dict[str, Any]:
        stamp = now or datetime.now(timezone.utc)
        require_aware(stamp, "now")
        if not reason.strip() or not correlation_id.strip():
            raise EmergencyStopStoreError("reason_and_correlation_id_required")
        current = self.snapshot()
        payload = {
            "stopped": True,
            "generation": int(current.get("generation") or 0) + 1,
            "reason": reason.strip(),
            "actor": self.actor,
            "correlation_id": correlation_id.strip(),
            "updated_at": stamp.isoformat(),
        }
        self._write(payload)
        return self.snapshot()

    def reset(self, *, reason: str, correlation_id: str, owner_authorized: bool, now: datetime | None = None) -> dict[str, Any]:
        stamp = now or datetime.now(timezone.utc)
        require_aware(stamp, "now")
        if not owner_authorized:
            raise EmergencyStopStoreError("reset_requires_explicit_owner_authorization")
        current = self.snapshot()
        payload = {
            "stopped": False,
            "generation": int(current.get("generation") or 0) + 1,
            "reason": reason.strip() or "reset",
            "actor": self.actor,
            "correlation_id": correlation_id.strip(),
            "updated_at": stamp.isoformat(),
        }
        self._write(payload)
        return self.snapshot()

    def evaluate(
        self,
        *,
        now: datetime,
        outstanding_orders: list[dict[str, Any]] | None = None,
        remaining_positions: dict[str, int] | None = None,
        reconciliation_status: str = "UNKNOWN",
    ) -> dict[str, Any]:
        snap = self.snapshot()
        report = evaluate_m10_emergency_stop(
            now=now,
            local_stop_active=bool(snap["admission_blocked"]),
            admission_refused=bool(snap["admission_blocked"]),
            outstanding_orders=outstanding_orders,
            remaining_positions=remaining_positions,
            reconciliation_status=reconciliation_status,
        )
        payload = report.to_dict()
        payload.update(snap)
        payload["local_preparation_is_not_broker_cancel"] = True
        payload["live_cancel_transmitted"] = False
        return payload


DEFAULT_P5_EMERGENCY_STOP_PATH = Path("data") / "emergency_stop.sqlite"


def observe_existing_emergency_stop_active(
    path: Path | str | None = None,
) -> bool | None:
    """Read an existing P5 stop store without creating or mutating it.

    Missing evidence returns None so the UI stays UNVERIFIED. Corrupt or
    unreadable existing state fails closed as active. Isolated tests skip the
    production default path.
    """
    isolated = os.environ.get("QORVEX_ISOLATED_TEST_RUN", "").strip() == "1"
    if path is None and isolated:
        return None
    target = Path(path) if path is not None else DEFAULT_P5_EMERGENCY_STOP_PATH
    if not target.exists():
        return None
    try:
        uri = target.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2.0)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT stopped FROM emergency_stop_state WHERE id = 1"
            ).fetchone()
    except Exception:  # noqa: BLE001 - unreadable existing state fails closed
        return True
    if row is None:
        return True
    return bool(int(row["stopped"]))
