"""PostgreSQL implementation of the options paper repository (migration 010 schema).

Each public call is one transaction: commit on success, rollback on failure. Connection
or statement failures are raised as DatabaseUnavailable so the runtime can fail closed.

Admission runs through begin_admission(): one connection, one transaction, one commit. The
candidate, trade, ENTRY journal event and candidate status update are written together, or
none of them persists. Every SQL operation is defined once (the _op_* functions) and is used by
both the public methods and the admission unit of work, so there is no second lifecycle copy.

Status: written and tested with a FAKE connection only. It has NOT been run against a
real PostgreSQL database. Migration 010 is a draft and has not been applied anywhere.
Values are parameterised. Nothing is interpolated into SQL.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

from src.options_paper.repository import DuplicateKeyError


class DatabaseUnavailable(Exception):
    """Raised when the database cannot be reached or a transaction fails."""


_TRADE_COLUMNS = (
    "trade_id", "trace_id", "symbol", "option_type", "status", "entry_time", "entry_premium",
    "stop_premium", "stop_source", "stop_set_at", "target_premium", "target_source", "lots",
    "quantity", "multiplier", "cost_tx", "cost_slip", "last_mark_at", "exit_time", "exit_premium",
    "exit_reason", "net_pnl",
)
_TIMESTAMP_TRADE_FIELDS = {"entry_time", "stop_set_at", "last_mark_at", "exit_time"}
_DECIMAL_TRADE_FIELDS = {"entry_premium", "stop_premium", "target_premium", "multiplier", "cost_tx",
                         "cost_slip", "exit_premium", "net_pnl"}
_CANDIDATE_COLUMNS = (
    "trace_id", "bias", "selected_symbol", "status", "reason_code", "reason_detail", "paper_trade_id",
)
# Transaction-scoped advisory lock: admissions are serialised so the duplicate and open-position
# checks made inside a unit of work cannot race with another admission.
_ADMISSION_LOCK_KEY = "options_paper_admission"


def _trade_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    """Normalise database types back to the strings the service stores."""
    out: dict[str, Any] = {}
    for name, value in zip(_TRADE_COLUMNS, row):
        if value is None:
            out[name] = None
        elif name in _TIMESTAMP_TRADE_FIELDS:
            out[name] = value.isoformat() if isinstance(value, datetime) else str(value)
        elif name in _DECIMAL_TRADE_FIELDS:
            out[name] = str(value)
        else:
            out[name] = value
    return out


def _candidate_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    rec = dict(row[7] or {})
    rec.update(dict(zip(_CANDIDATE_COLUMNS, row[:7])))
    return rec


# ---- SQL operations: each takes a cursor. Shared by the repository and the admission unit of work.

_CANDIDATE_SELECT = ("SELECT trace_id, bias, selected_symbol, status, reason_code, reason_detail, "
                     "paper_trade_id, payload FROM options_candidates")
_TRADE_SELECT = f"SELECT {', '.join(_TRADE_COLUMNS)} FROM options_paper_trades"


def _op_lock_admissions(cur) -> None:
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (_ADMISSION_LOCK_KEY,))


def _op_put_candidate(cur, trace_id: str, record: dict[str, Any]) -> None:
    payload = {k: v for k, v in record.items() if k not in _CANDIDATE_COLUMNS}
    cur.execute(
        """
        INSERT INTO options_candidates
            (trace_id, bias, selected_symbol, status, reason_code, reason_detail, paper_trade_id, payload)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (trace_id) DO UPDATE SET
            bias = EXCLUDED.bias,
            selected_symbol = EXCLUDED.selected_symbol,
            status = EXCLUDED.status,
            reason_code = EXCLUDED.reason_code,
            reason_detail = EXCLUDED.reason_detail,
            paper_trade_id = EXCLUDED.paper_trade_id,
            payload = EXCLUDED.payload
        """,
        (trace_id, record.get("bias"), record.get("selected_symbol"), record["status"],
         record.get("reason_code"), record.get("reason_detail"), record.get("paper_trade_id"),
         json.dumps(payload, default=str)),
    )


def _op_get_candidate(cur, trace_id: str) -> dict[str, Any] | None:
    cur.execute(_CANDIDATE_SELECT + " WHERE trace_id = %s", (trace_id,))
    row = cur.fetchone()
    return None if row is None else _candidate_from_row(row)


def _op_list_candidates(cur) -> list[dict[str, Any]]:
    cur.execute(_CANDIDATE_SELECT + " ORDER BY trace_id")
    return [_candidate_from_row(row) for row in cur.fetchall()]


def _op_put_trade(cur, trade_id: str, record: dict[str, Any]) -> None:
    values = [record.get(c) for c in _TRADE_COLUMNS]
    placeholders = ", ".join(["%s"] * len(_TRADE_COLUMNS))
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in _TRADE_COLUMNS if c not in ("trade_id", "trace_id"))
    cur.execute(
        f"INSERT INTO options_paper_trades ({', '.join(_TRADE_COLUMNS)}) VALUES ({placeholders}) "
        f"ON CONFLICT (trade_id) DO UPDATE SET {updates}",
        tuple(values),
    )


def _op_get_trade(cur, trade_id: str) -> dict[str, Any] | None:
    cur.execute(_TRADE_SELECT + " WHERE trade_id = %s", (trade_id,))
    row = cur.fetchone()
    return None if row is None else _trade_from_row(row)


def _op_find_trade_by_trace(cur, trace_id: str) -> dict[str, Any] | None:
    cur.execute(_TRADE_SELECT + " WHERE trace_id = %s LIMIT 1", (trace_id,))
    row = cur.fetchone()
    return None if row is None else _trade_from_row(row)


def _op_list_trades(cur) -> list[dict[str, Any]]:
    cur.execute(_TRADE_SELECT + " ORDER BY trade_id")
    return [_trade_from_row(r) for r in cur.fetchall()]


def _op_open_trade(cur) -> dict[str, Any] | None:
    cur.execute(_TRADE_SELECT + " WHERE status = 'OPEN' ORDER BY trade_id LIMIT 1")
    row = cur.fetchone()
    return None if row is None else _trade_from_row(row)


def _op_sequence_trade_number(cur) -> int:
    cur.execute("SELECT nextval('options_trade_number_seq')")
    return int(cur.fetchone()[0])


def _op_next_admission_trade_number(cur) -> int:
    """MAX+1 inside the transaction. Unlike a sequence, a rolled-back admission leaves no gap."""
    cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(trade_id FROM 7) AS INTEGER)), 0) + 1 "
                "FROM options_paper_trades")
    return int(cur.fetchone()[0])


def _op_append_event(cur, key: str, record: dict[str, Any]) -> bool:
    trade_id = key.split(":")[0] if key.startswith("PAPER-") else None
    cur.execute(
        """
        INSERT INTO options_trade_events (event_key, trade_id, trace_id, event, payload)
        VALUES (%s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (event_key) DO NOTHING
        RETURNING seq
        """,
        (key, trade_id, record["trace_id"], record["event"], json.dumps(record, default=str)),
    )
    if cur.fetchone() is not None:
        return True
    cur.execute("SELECT payload FROM options_trade_events WHERE event_key = %s", (key,))
    stored = cur.fetchone()
    if stored is not None and stored[0] == json.loads(json.dumps(record, default=str)):
        return False
    raise DuplicateKeyError(f"event key {key!r} already recorded with a different payload")


def _op_list_events(cur) -> list[dict[str, Any]]:
    cur.execute("SELECT seq, event_key, payload FROM options_trade_events ORDER BY seq")
    return [dict(p, seq=s, key=k) for s, k, p in cur.fetchall()]


class PostgresAdmissionUnitOfWork:
    """All statements share one connection, so they share one transaction. Nothing is visible until commit()."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn
        self._open = True

    def _run(self, fn: Callable[..., Any], *args: Any) -> Any:
        if not self._open:
            raise RuntimeError("admission unit of work is already finished")
        try:
            with self._conn.cursor() as cur:
                return fn(cur, *args)
        except DuplicateKeyError:
            raise
        except Exception as exc:  # noqa: BLE001 - any statement failure aborts the admission
            raise DatabaseUnavailable(f"admission statement failed: {type(exc).__name__}") from exc

    def find_trade_by_trace(self, trace_id: str) -> dict[str, Any] | None:
        return self._run(_op_find_trade_by_trace, trace_id)

    def find_open_trade(self) -> dict[str, Any] | None:
        return self._run(_op_open_trade)

    def get_trade(self, trade_id: str) -> dict[str, Any] | None:
        return self._run(_op_get_trade, trade_id)

    def get_candidate(self, trace_id: str) -> dict[str, Any] | None:
        return self._run(_op_get_candidate, trace_id)

    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self._run(_op_put_candidate, trace_id, record)

    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        self._run(_op_put_trade, trade_id, record)

    def append_event(self, key: str, record: dict[str, Any]) -> bool:
        return self._run(_op_append_event, key, record)

    def next_trade_number(self) -> int:
        return self._run(_op_next_admission_trade_number)

    def commit(self) -> None:
        if not self._open:
            raise RuntimeError("admission unit of work is already finished")
        try:
            self._conn.commit()
        except Exception as exc:  # noqa: BLE001
            self.rollback()
            raise DatabaseUnavailable(f"commit failed: {type(exc).__name__}") from exc
        self._finish()

    def rollback(self) -> None:
        if not self._open:
            return
        try:
            self._conn.rollback()
        except Exception:  # noqa: BLE001 - rollback failure is secondary; the server aborts the transaction
            pass
        self._finish()

    def _finish(self) -> None:
        self._open = False
        try:
            self._conn.close()
        except Exception:  # noqa: BLE001
            pass


class PostgresOptionsPaperRepository:
    def __init__(self, connect: Callable[[], Any]) -> None:
        self._connect = connect

    # ---- transaction boundary -------------------------------------------------
    def _transaction(self, fn: Callable[[Any], Any]) -> Any:
        try:
            conn = self._connect()
        except Exception as exc:  # noqa: BLE001 - any connection failure fails closed
            raise DatabaseUnavailable(f"connection failed: {type(exc).__name__}") from exc
        try:
            with conn.cursor() as cur:
                result = fn(cur)
            conn.commit()
            return result
        except DuplicateKeyError:
            conn.rollback()
            raise
        except Exception as exc:  # noqa: BLE001
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001 - rollback failure is secondary
                pass
            raise DatabaseUnavailable(f"transaction failed: {type(exc).__name__}") from exc
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass

    def begin_exit(self) -> PostgresAdmissionUnitOfWork:
        """Same unit of work as admission: one connection, one transaction, serialised by the position lock."""
        return self.begin_admission()

    def begin_admission(self) -> PostgresAdmissionUnitOfWork:
        """Open one connection for an admission and take the admission lock inside its transaction."""
        try:
            conn = self._connect()
        except Exception as exc:  # noqa: BLE001 - fails before any statement, so nothing can persist
            raise DatabaseUnavailable(f"connection failed: {type(exc).__name__}") from exc
        uow = PostgresAdmissionUnitOfWork(conn)
        try:
            uow._run(_op_lock_admissions)
        except BaseException:
            uow.rollback()
            raise
        return uow

    def ping(self) -> bool:
        def run(cur):
            cur.execute("SELECT 1")
            row = cur.fetchone()
            return row is not None and row[0] == 1
        return self._transaction(run)

    # ---- candidates -----------------------------------------------------------
    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self._transaction(lambda cur: _op_put_candidate(cur, trace_id, record))

    def get_candidate(self, trace_id: str) -> dict[str, Any] | None:
        return self._transaction(lambda cur: _op_get_candidate(cur, trace_id))

    def list_candidates(self) -> list[dict[str, Any]]:
        return self._transaction(_op_list_candidates)

    # ---- trades ---------------------------------------------------------------
    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        self._transaction(lambda cur: _op_put_trade(cur, trade_id, record))

    def get_trade(self, trade_id: str) -> dict[str, Any] | None:
        return self._transaction(lambda cur: _op_get_trade(cur, trade_id))

    def list_trades(self) -> list[dict[str, Any]]:
        return self._transaction(_op_list_trades)

    def open_trade(self) -> dict[str, Any] | None:
        return self._transaction(_op_open_trade)

    def next_trade_number(self) -> int:
        return self._transaction(_op_sequence_trade_number)

    # ---- journal --------------------------------------------------------------
    def append_event(self, key: str, record: dict[str, Any]) -> bool:
        """Insert once per key. A replay with the same payload returns False; a conflict raises."""
        return self._transaction(lambda cur: _op_append_event(cur, key, record))

    def list_events(self) -> list[dict[str, Any]]:
        return self._transaction(_op_list_events)

    # ---- snapshot -------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """Durable state is already in the database. This is a read-only view for inspection."""
        return {
            "candidates": {c["trace_id"]: c for c in self.list_candidates()},
            "trades": {t["trade_id"]: t for t in self.list_trades()},
            "events": self.list_events(),
        }

    def restore(self, state: dict[str, Any]) -> None:
        raise NotImplementedError("PostgreSQL state is durable; restore by reconnecting, not by loading snapshots")
