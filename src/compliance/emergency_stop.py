"""P5: UI-independent deterministic emergency-stop controller.

Distinguishes the three emergency tiers:
1. Stop new order admission (IMPLEMENTED & TESTED here).
2. Cancel outstanding broker orders (DEFERRED / BLOCKED while REAL_EXECUTION_AVAILABLE=False).
3. Flatten open broker positions (DEFERRED / BLOCKED while REAL_EXECUTION_AVAILABLE=False).

Survives engine restarts, fails closed on missing/corrupt state, never resets
silently on startup, and requires explicit human operator recovery authorisation.

Integrity (M4.3): every state change increments a generation counter and is mirrored in an
anchor file (``<db>.anchor.json``) written inside the same database transaction. Admission is
refused when either copy says stopped, when the anchor is missing or corrupt, or when the
database generation is older than the anchor (restored backup / rollback). A lost database is
re-created from the anchor or, failing that, from the audit trail; it is created "clear" only on
first provisioning with no prior evidence.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any

from src.compliance.audit_trail import AuditTrailStore

_ALLOWED_HUMAN_ACTORS = frozenset({"HUMAN_OWNER", "OPERATOR"})

ANCHOR_SCHEMA = "qorvex.emergency_stop_anchor.v1"
_SOURCE = "emergency_stop_controller"

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS emergency_stop_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        stopped INTEGER NOT NULL,
        actor TEXT,
        reason TEXT,
        correlation_id TEXT,
        updated_at TEXT NOT NULL,
        generation INTEGER NOT NULL DEFAULT 0
    )
    """,
)


class EmergencyStopError(RuntimeError):
    """Raised when emergency stop is active, state is corrupt, or recovery is refused."""


class EmergencyStopAuditError(EmergencyStopError):
    """The state change is durable but its audit record could not be written."""


@dataclass(frozen=True)
class EmergencyStopState:
    stopped: bool
    actor: str | None
    reason: str | None
    correlation_id: str | None
    updated_at: str
    generation: int = 0


def _digest(generation: int, stopped: bool, actor: Any, reason: Any, correlation_id: Any, updated_at: Any) -> str:
    material = json.dumps(
        {
            "generation": int(generation),
            "stopped": bool(stopped),
            "actor": actor,
            "reason": reason,
            "correlation_id": correlation_id,
            "updated_at": updated_at,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class _AnchorCorrupt(Exception):
    pass


class EmergencyStopController:
    """Persistent, UI-independent admission halt controller."""

    def __init__(self, db_path: Path, *, audit_store: AuditTrailStore | None = None) -> None:
        self._db_path = Path(db_path)
        self._anchor_path = self._db_path.with_name(self._db_path.name + ".anchor.json")
        self._audit = audit_store
        self._init_db()

    @property
    def anchor_path(self) -> Path:
        return self._anchor_path

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    # ---------------------------------------------------------------- anchor

    def _read_anchor(self) -> dict[str, Any] | None:
        """Return the anchor, None when absent; raise _AnchorCorrupt when unusable."""
        for attempt in range(5):
            try:
                raw = self._anchor_path.read_text(encoding="utf-8")
                break
            except FileNotFoundError:
                return None
            except PermissionError:
                if attempt == 4:
                    raise _AnchorCorrupt("anchor_unreadable")
                time.sleep(0.02)
        try:
            data = json.loads(raw)
            gen = int(data["generation"])
            stopped = data["stopped"]
            if data.get("schema") != ANCHOR_SCHEMA or not isinstance(stopped, bool):
                raise ValueError("schema")
            expected = _digest(gen, stopped, data.get("actor"), data.get("reason"), data.get("correlation_id"), data.get("updated_at"))
            if data.get("digest") != expected:
                raise ValueError("digest")
        except Exception as exc:  # noqa: BLE001
            raise _AnchorCorrupt(f"anchor_corrupt:{type(exc).__name__}") from exc
        return data

    def _write_anchor(self, *, generation: int, stopped: bool, actor: Any, reason: Any, correlation_id: Any, updated_at: str) -> None:
        payload = {
            "schema": ANCHOR_SCHEMA,
            "generation": int(generation),
            "stopped": bool(stopped),
            "actor": actor,
            "reason": reason,
            "correlation_id": correlation_id,
            "updated_at": updated_at,
            "digest": _digest(generation, stopped, actor, reason, correlation_id, updated_at),
        }
        tmp = self._anchor_path.with_name(f"{self._anchor_path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
        for attempt in range(20):
            try:
                os.replace(tmp, self._anchor_path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.02)

    def _audit_says_stopped(self) -> bool:
        if self._audit is None:
            return False
        last = None
        for ev in self._audit.list_events(event_type="EMERGENCY_CONTROL"):
            if ev.source != _SOURCE:
                continue
            action = ev.payload.get("action")
            if action in ("ACTIVATE_EMERGENCY_STOP", "CLEAR_EMERGENCY_STOP", "RESTORE_EMERGENCY_STOP"):
                last = action
        return last in ("ACTIVATE_EMERGENCY_STOP", "RESTORE_EMERGENCY_STOP")

    # ------------------------------------------------------------------ init

    def _init_db(self) -> None:
        for attempt in range(10):
            try:
                self._init_once()
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == 9:
                    raise
                time.sleep(0.05)

    def _init_once(self) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn:
            mode_row = conn.execute("PRAGMA journal_mode").fetchone()
            if not mode_row or str(mode_row[0]).lower() != "wal":
                conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("BEGIN IMMEDIATE")
            try:
                for stmt in _SCHEMA:
                    conn.execute(stmt)
                cols = {r["name"] for r in conn.execute("PRAGMA table_info(emergency_stop_state)")}
                if "generation" not in cols:
                    conn.execute("ALTER TABLE emergency_stop_state ADD COLUMN generation INTEGER NOT NULL DEFAULT 0")
                row = conn.execute("SELECT * FROM emergency_stop_state WHERE id = 1").fetchone()
                if row is None:
                    self._provision(conn, now_iso)
                else:
                    try:
                        anchor = self._read_anchor()
                    except _AnchorCorrupt:
                        anchor = {}
                    if anchor is None:
                        # Legacy database without an anchor: mirror the database.
                        self._write_anchor(
                            generation=int(row["generation"]),
                            stopped=bool(int(row["stopped"])),
                            actor=row["actor"],
                            reason=row["reason"],
                            correlation_id=row["correlation_id"],
                            updated_at=str(row["updated_at"]),
                        )
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def _provision(self, conn: sqlite3.Connection, now_iso: str) -> None:
        """Create the state row. Restores 'stopped' from any surviving evidence."""
        restored_reason: str | None = None
        generation = 0
        try:
            anchor = self._read_anchor()
        except _AnchorCorrupt:
            anchor = None
            restored_reason = "STATE_LOST_ANCHOR_CORRUPT_FAIL_CLOSED"
            generation = 1
        if anchor is not None:
            generation = int(anchor["generation"]) + 1
            if anchor["stopped"]:
                restored_reason = "STATE_RESTORED_FROM_ANCHOR"
        if restored_reason is None:
            try:
                if self._audit_says_stopped():
                    restored_reason = "STATE_RESTORED_FROM_AUDIT_TRAIL"
            except Exception:  # noqa: BLE001
                restored_reason = "STATE_LOST_AUDIT_UNREADABLE_FAIL_CLOSED"
        if restored_reason is None and anchor is not None:
            # Anchor says clear: continue its lineage, still clear.
            restored_reason = None
        stopped = restored_reason is not None
        actor = "SYSTEM" if stopped else None
        conn.execute(
            """
            INSERT INTO emergency_stop_state (id, stopped, actor, reason, correlation_id, updated_at, generation)
            VALUES (1, ?, ?, ?, NULL, ?, ?)
            """,
            (1 if stopped else 0, actor, restored_reason, now_iso, generation),
        )
        self._write_anchor(
            generation=generation, stopped=stopped, actor=actor, reason=restored_reason, correlation_id=None, updated_at=now_iso
        )
        if stopped and self._audit is not None:
            try:
                self._audit.append_event(
                    event_type="EMERGENCY_CONTROL",
                    source=_SOURCE,
                    actor="SYSTEM",
                    correlation_id=f"estop-restore-{generation}",
                    payload={
                        "tier": "TIER_1_STOP_NEW_ADMISSIONS",
                        "action": "RESTORE_EMERGENCY_STOP",
                        "reason": restored_reason,
                        "generation": generation,
                    },
                )
            except Exception:  # noqa: BLE001
                pass  # state already fails closed; verify_integrity reports the gap

    # ----------------------------------------------------------------- reads

    def read_state(self) -> EmergencyStopState:
        try:
            with closing(sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True, timeout=10.0)) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM emergency_stop_state WHERE id = 1").fetchone()
        except Exception as exc:  # noqa: BLE001
            raise EmergencyStopError(f"emergency_stop_state_unreadable:{type(exc).__name__}") from exc
        if row is None:
            raise EmergencyStopError("emergency_stop_state_missing")
        keys = row.keys()
        return EmergencyStopState(
            stopped=bool(int(row["stopped"])),
            actor=row["actor"],
            reason=row["reason"],
            correlation_id=row["correlation_id"],
            updated_at=str(row["updated_at"]),
            generation=int(row["generation"]) if "generation" in keys else 0,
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
        try:
            anchor = self._read_anchor()
        except _AnchorCorrupt as exc:
            raise EmergencyStopError(f"emergency_stop_{exc}") from exc
        if anchor is None:
            raise EmergencyStopError("emergency_stop_anchor_missing")
        row_gen = int(row["generation"]) if "generation" in row.keys() else 0
        if int(anchor["generation"]) > row_gen:
            raise EmergencyStopError(
                f"emergency_stop_state_rollback_detected:db={row_gen}:anchor={anchor['generation']}"
            )
        if anchor["stopped"]:
            raise EmergencyStopError(f"emergency_stop_active:anchor:reason={anchor.get('reason')}")

    def is_admission_blocked(self) -> tuple[bool, str]:
        try:
            self.assert_admissions_allowed()
        except EmergencyStopError as exc:
            return True, str(exc)
        return False, ""

    def verify_integrity(self) -> list[str]:
        """Return detected integrity issues (empty when consistent)."""
        issues: list[str] = []
        try:
            state = self.read_state()
        except EmergencyStopError as exc:
            return [str(exc)]
        try:
            anchor = self._read_anchor()
        except _AnchorCorrupt as exc:
            return [str(exc)]
        if anchor is None:
            issues.append("anchor_missing")
        else:
            if int(anchor["generation"]) > state.generation:
                issues.append("rollback_detected")
            if bool(anchor["stopped"]) != state.stopped:
                issues.append("anchor_db_state_mismatch")
        if self._audit is not None:
            try:
                audit_stopped = self._audit_says_stopped()
            except Exception as exc:  # noqa: BLE001
                issues.append(f"audit_unreadable:{type(exc).__name__}")
            else:
                if audit_stopped != state.stopped:
                    issues.append("audit_state_mismatch")
        return issues

    # ---------------------------------------------------------------- writes

    def _change(self, *, stopped: bool, actor: str, reason: str, correlation_id: str, strict_anchor: bool) -> int:
        """Atomically update the row and anchor; returns the new generation."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT generation FROM emergency_stop_state WHERE id = 1").fetchone()
                if row is None:
                    raise EmergencyStopError("emergency_stop_state_missing")
                try:
                    anchor = self._read_anchor()
                except _AnchorCorrupt:
                    anchor = None
                anchor_gen = int(anchor["generation"]) if anchor else 0
                generation = max(int(row["generation"]), anchor_gen) + 1
                conn.execute(
                    """
                    UPDATE emergency_stop_state
                    SET stopped = ?, actor = ?, reason = ?, correlation_id = ?, updated_at = ?, generation = ?
                    WHERE id = 1
                    """,
                    (1 if stopped else 0, actor, reason, correlation_id, now_iso, generation),
                )
                anchor_error: Exception | None = None
                try:
                    self._write_anchor(
                        generation=generation,
                        stopped=stopped,
                        actor=actor,
                        reason=reason,
                        correlation_id=correlation_id,
                        updated_at=now_iso,
                    )
                except Exception as exc:  # noqa: BLE001
                    anchor_error = exc
                    if strict_anchor:
                        raise EmergencyStopError(f"emergency_stop_anchor_write_failed:{type(exc).__name__}") from exc
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        if anchor_error is not None:
            raise EmergencyStopError(f"emergency_stop_active_but_anchor_write_failed:{type(anchor_error).__name__}")
        return generation

    def activate_stop(
        self,
        *,
        actor: str,
        reason: str,
        correlation_id: str,
    ) -> EmergencyStopState:
        if not actor.strip() or not reason.strip() or not correlation_id.strip():
            raise EmergencyStopError("actor, reason, and correlation_id are required")
        # The stop takes effect first; an anchor failure still leaves the database stopped.
        generation = self._change(
            stopped=True, actor=actor.strip(), reason=reason.strip(), correlation_id=correlation_id.strip(), strict_anchor=False
        )
        if self._audit is not None:
            try:
                self._audit.append_event(
                    event_type="EMERGENCY_CONTROL",
                    source=_SOURCE,
                    actor=actor.strip(),
                    correlation_id=correlation_id.strip(),
                    payload={
                        "tier": "TIER_1_STOP_NEW_ADMISSIONS",
                        "action": "ACTIVATE_EMERGENCY_STOP",
                        "reason": reason.strip(),
                        "generation": generation,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                raise EmergencyStopAuditError(
                    f"emergency_stop_active_but_audit_failed:{type(exc).__name__}"
                ) from exc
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
            # The approval must be on record before the stop is cleared.
            try:
                self._audit.append_event(
                    event_type="OPERATOR_APPROVAL",
                    source=_SOURCE,
                    actor=actor.strip(),
                    correlation_id=correlation_id.strip(),
                    payload={
                        "action": "AUTHORIZE_EMERGENCY_RECOVERY",
                        "actor_type": norm_type,
                        "reason": reason.strip(),
                    },
                )
            except Exception as exc:  # noqa: BLE001
                raise EmergencyStopError(
                    f"emergency_stop_recovery_audit_failed:{type(exc).__name__}:{exc}"
                ) from exc
        generation = self._change(
            stopped=False, actor=actor.strip(), reason=reason.strip(), correlation_id=correlation_id.strip(), strict_anchor=True
        )
        if self._audit is not None:
            try:
                self._audit.append_event(
                    event_type="EMERGENCY_CONTROL",
                    source=_SOURCE,
                    actor=actor.strip(),
                    correlation_id=correlation_id.strip(),
                    payload={
                        "tier": "TIER_1_STOP_NEW_ADMISSIONS",
                        "action": "CLEAR_EMERGENCY_STOP",
                        "reason": reason.strip(),
                        "generation": generation,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                # A clear without its audit record is not allowed to stand.
                self._change(
                    stopped=True,
                    actor="SYSTEM",
                    reason="RECOVERY_AUDIT_FAILED_RESTOPPED",
                    correlation_id=correlation_id.strip(),
                    strict_anchor=False,
                )
                raise EmergencyStopError(
                    f"emergency_stop_recovery_audit_failed:{type(exc).__name__}:{exc}"
                ) from exc
        return self.read_state()
