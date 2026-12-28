"""Durable broker order ledger (R1.1).

SQLite, same local-journal style as options PAPER. Records authorisations and
simulated broker outcomes. Never infers a fill from an acknowledgement alone.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from src.execution.authorisation import OrderAuthorisation

STATE_AUTHORISED = "AUTHORISED"
STATE_SUBMITTED = "SUBMITTED"
STATE_ACKED = "ACKED"
STATE_REJECTED = "REJECTED"
STATE_PARTIAL = "PARTIAL"
STATE_FILLED = "FILLED"
STATE_UNCERTAIN = "UNCERTAIN"
STATE_CANCELLED = "CANCELLED"

_ALL_STATES = frozenset(
    {
        STATE_AUTHORISED,
        STATE_SUBMITTED,
        STATE_ACKED,
        STATE_REJECTED,
        STATE_PARTIAL,
        STATE_FILLED,
        STATE_UNCERTAIN,
        STATE_CANCELLED,
    }
)

# States that block new admissions until reconciled.
_BLOCKING_STATES = frozenset({STATE_UNCERTAIN, STATE_SUBMITTED})

TERMINAL_STATES = frozenset({STATE_REJECTED, STATE_FILLED, STATE_CANCELLED})

_OUTCOMES = frozenset({STATE_ACKED, STATE_PARTIAL, STATE_FILLED, STATE_REJECTED, STATE_CANCELLED})
ALLOWED_TRANSITIONS: Mapping[str, frozenset[str]] = {
    STATE_AUTHORISED: frozenset({STATE_SUBMITTED, STATE_REJECTED, STATE_CANCELLED}),
    STATE_SUBMITTED: _OUTCOMES | {STATE_UNCERTAIN},
    STATE_ACKED: _OUTCOMES | {STATE_UNCERTAIN},
    STATE_PARTIAL: frozenset({STATE_PARTIAL, STATE_FILLED, STATE_CANCELLED, STATE_UNCERTAIN}),
    STATE_UNCERTAIN: _OUTCOMES | {STATE_UNCERTAIN},
    STATE_REJECTED: frozenset(),
    STATE_FILLED: frozenset(),
    STATE_CANCELLED: frozenset(),
}

_SCHEMA = (
    """
    CREATE TABLE broker_order_meta (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        schema_version INTEGER NOT NULL,
        reconciliation_mismatch INTEGER NOT NULL DEFAULT 0,
        mismatch_detail TEXT
    )
    """,
    """
    CREATE TABLE broker_orders (
        client_order_id TEXT PRIMARY KEY,
        authorisation_id TEXT NOT NULL,
        state TEXT NOT NULL,
        intent_type TEXT NOT NULL,
        broker_order_id TEXT,
        authorised_qty INTEGER NOT NULL,
        filled_qty INTEGER NOT NULL,
        average_fill_price TEXT,
        fingerprint TEXT NOT NULL,
        authorisation_payload TEXT NOT NULL,
        broker_payload TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE broker_order_events (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        client_order_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        payload TEXT NOT NULL,
        at TEXT NOT NULL
    )
    """,
)

SCHEMA_VERSION = 1


class LedgerError(RuntimeError):
    """Broker order ledger cannot be trusted or write refused."""


@dataclass(frozen=True)
class BrokerOrderRecord:
    client_order_id: str
    authorisation_id: str
    state: str
    intent_type: str
    broker_order_id: str | None
    authorised_qty: int
    filled_qty: int
    average_fill_price: str | None
    fingerprint: str
    authorisation_payload: dict[str, Any]
    broker_payload: dict[str, Any] | None
    created_at: str
    updated_at: str

    @property
    def blocks_admissions(self) -> bool:
        return self.state in _BLOCKING_STATES


def _dump(record: Mapping[str, Any]) -> str:
    return json.dumps(dict(record), sort_keys=True, separators=(",", ":"), default=str)


def _load(payload: str) -> dict[str, Any]:
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise LedgerError("ledger_payload_corrupt")
    return value


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class BrokerOrderLedger:
    """Local SQLite ledger for order intents and broker-like responses."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._ensure_schema()

    def close(self) -> None:
        self._conn.close()

    def _ensure_schema(self) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='broker_order_meta'"
        )
        if cur.fetchone() is None:
            for stmt in _SCHEMA:
                self._conn.execute(stmt)
            self._conn.execute(
                "INSERT INTO broker_order_meta (id, schema_version, reconciliation_mismatch) "
                "VALUES (1, ?, 0)",
                (SCHEMA_VERSION,),
            )
            self._conn.commit()
            return
        row = self._conn.execute(
            "SELECT schema_version FROM broker_order_meta WHERE id = 1"
        ).fetchone()
        if row is None or int(row["schema_version"]) != SCHEMA_VERSION:
            raise LedgerError("ledger_schema_version_mismatch")

    def _row_to_record(self, row: sqlite3.Row) -> BrokerOrderRecord:
        broker_raw = row["broker_payload"]
        return BrokerOrderRecord(
            client_order_id=row["client_order_id"],
            authorisation_id=row["authorisation_id"],
            state=row["state"],
            intent_type=row["intent_type"],
            broker_order_id=row["broker_order_id"],
            authorised_qty=int(row["authorised_qty"]),
            filled_qty=int(row["filled_qty"]),
            average_fill_price=row["average_fill_price"],
            fingerprint=row["fingerprint"],
            authorisation_payload=_load(row["authorisation_payload"]),
            broker_payload=None if broker_raw is None else _load(broker_raw),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def get(self, client_order_id: str) -> BrokerOrderRecord | None:
        row = self._conn.execute(
            "SELECT * FROM broker_orders WHERE client_order_id = ?",
            (client_order_id,),
        ).fetchone()
        return None if row is None else self._row_to_record(row)

    def list_orders(self) -> list[BrokerOrderRecord]:
        rows = self._conn.execute(
            "SELECT * FROM broker_orders ORDER BY created_at ASC"
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def list_blocking(self) -> list[BrokerOrderRecord]:
        return [r for r in self.list_orders() if r.blocks_admissions]

    def has_uncertain(self) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM broker_orders WHERE state = ? LIMIT 1",
            (STATE_UNCERTAIN,),
        ).fetchone()
        return row is not None

    def admissions_blocked(self) -> tuple[bool, str | None]:
        if self.reconciliation_mismatch():
            detail = self.mismatch_detail() or "reconciliation_mismatch"
            return True, f"reconciliation_mismatch:{detail}"
        blocking = self.list_blocking()
        if blocking:
            kinds = sorted({r.state for r in blocking})
            return True, "orders_in_blocking_state:" + ",".join(kinds)
        return False, None

    def reconciliation_mismatch(self) -> bool:
        row = self._conn.execute(
            "SELECT reconciliation_mismatch FROM broker_order_meta WHERE id = 1"
        ).fetchone()
        return bool(row and int(row["reconciliation_mismatch"]))

    def mismatch_detail(self) -> str | None:
        row = self._conn.execute(
            "SELECT mismatch_detail FROM broker_order_meta WHERE id = 1"
        ).fetchone()
        if row is None:
            return None
        return row["mismatch_detail"]

    def set_reconciliation_mismatch(self, mismatch: bool, detail: str | None = None) -> None:
        self._conn.execute(
            "UPDATE broker_order_meta SET reconciliation_mismatch = ?, mismatch_detail = ? "
            "WHERE id = 1",
            (1 if mismatch else 0, detail),
        )
        self._conn.commit()

    def clear_reconciliation_mismatch(self) -> None:
        self.set_reconciliation_mismatch(False, None)

    def _append_event(
        self, client_order_id: str, event_type: str, payload: Mapping[str, Any]
    ) -> None:
        self._conn.execute(
            "INSERT INTO broker_order_events (client_order_id, event_type, payload, at) "
            "VALUES (?, ?, ?, ?)",
            (client_order_id, event_type, _dump(payload), _now_iso()),
        )

    def record_authorised(self, auth: OrderAuthorisation) -> BrokerOrderRecord:
        """Persist AUTHORISED. Duplicate client_order_id with different fingerprint fails."""
        existing = self.get(auth.client_order_id)
        if existing is not None:
            if existing.fingerprint != auth.fingerprint:
                raise LedgerError("idempotency_conflict:client_order_id_payload_mismatch")
            return existing
        payload = auth.to_payload()
        now = _now_iso()
        try:
            self._conn.execute(
                "INSERT INTO broker_orders ("
                "client_order_id, authorisation_id, state, intent_type, broker_order_id, "
                "authorised_qty, filled_qty, average_fill_price, fingerprint, "
                "authorisation_payload, broker_payload, created_at, updated_at"
                ") VALUES (?, ?, ?, ?, NULL, ?, 0, NULL, ?, ?, NULL, ?, ?)",
                (
                    auth.client_order_id,
                    auth.authorisation_id,
                    STATE_AUTHORISED,
                    auth.intent_type,
                    auth.quantity,
                    auth.fingerprint,
                    _dump(payload),
                    now,
                    now,
                ),
            )
            self._append_event(
                auth.client_order_id,
                STATE_AUTHORISED,
                {"fingerprint": auth.fingerprint},
            )
            self._conn.commit()
        except sqlite3.IntegrityError as error:
            self._conn.rollback()
            raise LedgerError("idempotency_conflict:duplicate_insert") from error
        except Exception:
            self._conn.rollback()
            raise
        record = self.get(auth.client_order_id)
        if record is None:
            raise LedgerError("ledger_write_failed")
        return record

    def mark_submitted(self, client_order_id: str) -> BrokerOrderRecord:
        return self._transition(
            client_order_id,
            allowed_from={STATE_AUTHORISED},
            new_state=STATE_SUBMITTED,
            event_type=STATE_SUBMITTED,
        )

    def apply_broker_update(
        self,
        client_order_id: str,
        *,
        new_state: str,
        broker_order_id: str | None = None,
        filled_qty: int | None = None,
        average_fill_price: str | None = None,
        broker_payload: Mapping[str, Any] | None = None,
    ) -> BrokerOrderRecord:
        """Apply a broker-like result. ACK alone never sets filled_qty > 0."""
        if new_state not in _ALL_STATES:
            raise LedgerError(f"unknown_state:{new_state}")
        record = self.get(client_order_id)
        if record is None:
            raise LedgerError("order_not_found")

        if new_state not in ALLOWED_TRANSITIONS[record.state]:
            raise LedgerError(f"invalid_transition:{record.state}->{new_state}")

        qty = record.filled_qty if filled_qty is None else int(filled_qty)
        if new_state != STATE_ACKED and qty < record.filled_qty:
            raise LedgerError("filled_qty_must_not_decrease")
        if new_state == STATE_ACKED and record.filled_qty > 0:
            raise LedgerError("ack_must_not_reset_fills")
        if new_state == STATE_ACKED and qty > 0:
            raise LedgerError("ack_must_not_imply_fill")
        if new_state in {STATE_PARTIAL, STATE_FILLED} and qty <= 0:
            raise LedgerError("fill_requires_positive_filled_qty")
        if new_state == STATE_FILLED and qty != record.authorised_qty:
            # Allow FILLED only when fully filled; otherwise PARTIAL.
            if qty < record.authorised_qty:
                raise LedgerError("filled_state_requires_full_quantity")
            if qty > record.authorised_qty:
                raise LedgerError("filled_qty_exceeds_authorised")
        if qty > record.authorised_qty:
            raise LedgerError("filled_qty_exceeds_authorised")
        if new_state == STATE_PARTIAL and qty >= record.authorised_qty:
            raise LedgerError("partial_requires_unfilled_remainder")

        avg = record.average_fill_price if average_fill_price is None else average_fill_price
        if new_state in {STATE_PARTIAL, STATE_FILLED} and not avg:
            raise LedgerError("fill_requires_average_price")
        if new_state == STATE_ACKED:
            avg = None
            qty = 0

        boid = broker_order_id if broker_order_id is not None else record.broker_order_id
        bp = (
            record.broker_payload
            if broker_payload is None
            else json.loads(json.dumps(dict(broker_payload), default=str))
        )
        now = _now_iso()
        try:
            self._conn.execute(
                "UPDATE broker_orders SET state = ?, broker_order_id = ?, filled_qty = ?, "
                "average_fill_price = ?, broker_payload = ?, updated_at = ? "
                "WHERE client_order_id = ?",
                (
                    new_state,
                    boid,
                    qty,
                    avg,
                    None if bp is None else _dump(bp),
                    now,
                    client_order_id,
                ),
            )
            self._append_event(
                client_order_id,
                new_state,
                {
                    "broker_order_id": boid,
                    "filled_qty": qty,
                    "average_fill_price": avg,
                    "broker_payload": bp,
                },
            )
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        updated = self.get(client_order_id)
        if updated is None:
            raise LedgerError("ledger_update_failed")
        return updated

    def _transition(
        self,
        client_order_id: str,
        *,
        allowed_from: set[str],
        new_state: str,
        event_type: str,
    ) -> BrokerOrderRecord:
        record = self.get(client_order_id)
        if record is None:
            raise LedgerError("order_not_found")
        if record.state == new_state:
            return record
        if record.state not in allowed_from:
            raise LedgerError(
                f"invalid_transition:{record.state}->{new_state}"
            )
        return self.apply_broker_update(client_order_id, new_state=new_state)

    def mark_uncertain(self, client_order_id: str, *, detail: str) -> BrokerOrderRecord:
        return self.apply_broker_update(
            client_order_id,
            new_state=STATE_UNCERTAIN,
            broker_payload={"reason": "timeout_or_unknown", "detail": detail},
        )
