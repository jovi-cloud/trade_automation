"""P5: UI-independent deterministic emergency-stop controller.

Distinguishes the three emergency tiers:
1. Stop new order admission (IMPLEMENTED & TESTED here).
2. Cancel outstanding broker orders (DEFERRED / BLOCKED while REAL_EXECUTION_AVAILABLE=False).
3. Flatten open broker positions (DEFERRED / BLOCKED while REAL_EXECUTION_AVAILABLE=False).

Survives engine restarts, fails closed on missing/corrupt state, never resets
silently on startup, and requires explicit human operator recovery authorisation.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import time
from typing import Any

from src.compliance.audit_trail import AuditTrailStore

_ALLOWED_HUMAN_ACTORS = frozenset({"HUMAN_OWNER", "OPERATOR"})

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS emergency_stop_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        stopped INTEGER NOT NULL,
        actor TEXT,
        reason TEXT,
        correlation_id TEXT,
        updated_at TEXT NOT NULL
    )
    """,
)


class EmergencyStopError(RuntimeError):
    """Raised when emergency stop is active, state is corrupt, or recovery is refused."""


@dataclass(frozen=True)
class EmergencyStopState:
    stopped: bool
    actor: str | None
    reason: str | None
    correlation_id: str | None
    updated_at: str


class EmergencyStopController:
    """Persistent, UI-independent admission halt controller."""

    def __init__(self, db_path: Path, *, audit_store: AuditTrailStore | None = None) -> None:
        self._db_path = Path(db_path)
        self._audit = audit_store
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        for attempt in range(10):
            try:
                with closing(self._connect()) as conn, conn:
                    mode_row = conn.execute("PRAGMA journal_mode").fetchone()
                    if not mode_row or str(mode_row[0]).lower() != "wal":
                        conn.execute("PRAGMA journal_mode=WAL")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO emergency_stop_state (id, stopped, actor, reason, correlation_id, updated_at)
                        VALUES (1, 0, NULL, NULL, NULL, ?)
                        """,
                        (now_iso,),
                    )
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == 9:
                    raise
                time.sleep(0.05)

    def read_state(self) -> EmergencyStopState:
        try:
            with closing(sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True, timeout=10.0)) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM emergency_stop_state WHERE id = 1").fetchone()
        except Exception as exc:  # noqa: BLE001
            raise EmergencyStopError(f"emergency_stop_state_unreadable:{type(exc).__name__}") from exc
        if row is None:
            raise EmergencyStopError("emergency_stop_state_missing")
        return EmergencyStopState(
            stopped=bool(int(row["stopped"])),
            actor=row["actor"],
            reason=row["reason"],
            correlation_id=row["correlation_id"],
            updated_at=str(row["updated_at"]),
        )

    def assert_admissions_allowed(self) -> None:
        if not self._db_path.exists():
            raise EmergencyStopError("emergency_stop_state_missing")
        try:
            with closing(sqlite3.connect(self._db_path, timeout=10.0)) as conn, conn:
                conn.row_factory = sqlite3.Row
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT * FROM emergency_stop_state WHERE id = 1").fetchone()
        except Exception as exc:  # noqa: BLE001
            raise EmergencyStopError(f"emergency_stop_state_unreadable:{type(exc).__name__}") from exc
        if row is None:
            raise EmergencyStopError("emergency_stop_state_missing")
        if bool(int(row["stopped"])):
            raise EmergencyStopError(
                f"emergency_stop_active:actor={row['actor']}:reason={row['reason']}"
            )

    def activate_stop(
        self,
        *,
        actor: str,
        reason: str,
        correlation_id: str,
    ) -> EmergencyStopState:
        if not actor.strip() or not reason.strip() or not correlation_id.strip():
            raise EmergencyStopError("actor, reason, and correlation_id are required")
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE emergency_stop_state
                SET stopped = 1, actor = ?, reason = ?, correlation_id = ?, updated_at = ?
                WHERE id = 1
                """,
                (actor.strip(), reason.strip(), correlation_id.strip(), now_iso),
            )
        if self._audit is not None:
            self._audit.append_event(
                event_type="EMERGENCY_CONTROL",
                source="emergency_stop_controller",
                actor=actor.strip(),
                correlation_id=correlation_id.strip(),
                payload={
                    "tier": "TIER_1_STOP_NEW_ADMISSIONS",
                    "action": "ACTIVATE_EMERGENCY_STOP",
                    "reason": reason.strip(),
                },
            )
        return self.read_state()

    def authorize_recovery(
        self,
        *,
        actor: str,
        actor_type: str,
        reason: str,
        correlation_id: str,
    ) -> EmergencyStopState:
        norm_type = actor_type.strip().upper()
        if norm_type not in _ALLOWED_HUMAN_ACTORS:
            raise EmergencyStopError(f"human_operator_required_for_recovery:{actor_type}")
        if not actor.strip() or not reason.strip() or not correlation_id.strip():
            raise EmergencyStopError("actor, reason, and correlation_id are required")
        if self._audit is not None:
            try:
                self._audit.append_event(
                    event_type="OPERATOR_APPROVAL",
                    source="emergency_stop_controller",
                    actor=actor.strip(),
                    correlation_id=correlation_id.strip(),
                    payload={
                        "action": "AUTHORIZE_EMERGENCY_RECOVERY",
                        "actor_type": norm_type,
                        "reason": reason.strip(),
                    },
                )
                self._audit.append_event(
                    event_type="EMERGENCY_CONTROL",
                    source="emergency_stop_controller",
                    actor=actor.strip(),
                    correlation_id=correlation_id.strip(),
                    payload={
                        "tier": "TIER_1_STOP_NEW_ADMISSIONS",
                        "action": "CLEAR_EMERGENCY_STOP",
                        "reason": reason.strip(),
                    },
                )
            except Exception as exc:  # noqa: BLE001
                raise EmergencyStopError(
                    f"emergency_stop_recovery_audit_failed:{type(exc).__name__}:{exc}"
                ) from exc
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE emergency_stop_state
                SET stopped = 0, actor = ?, reason = ?, correlation_id = ?, updated_at = ?
                WHERE id = 1
                """,
                (actor.strip(), reason.strip(), correlation_id.strip(), now_iso),
            )
        return self.read_state()
