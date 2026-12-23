"""SQLite paper journal for the existing options ledger.

This is the same repository contract as the in-memory ledger. It does not open
PostgreSQL, place orders, or decide entries and exits. Admissions and exits
commit in one transaction. An uncommitted write is discarded.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from src.options_paper.repository import DuplicateKeyError

IST = ZoneInfo("Asia/Kolkata")
SCHEMA_VERSION = 2

_SCHEMA = (
    """
    CREATE TABLE options_paper_meta (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        schema_version INTEGER NOT NULL,
        trade_no INTEGER NOT NULL,
        seq INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE options_paper_candidates (
        trace_id TEXT PRIMARY KEY,
        payload TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE options_paper_trades (
        trade_id TEXT PRIMARY KEY,
        trace_id TEXT NOT NULL,
        status TEXT NOT NULL,
        payload TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE options_paper_events (
        seq INTEGER PRIMARY KEY,
        event_key TEXT NOT NULL UNIQUE,
        payload TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE options_paper_sessions (
        session_id TEXT PRIMARY KEY,
        status TEXT NOT NULL,
        opened_at TEXT NOT NULL,
        closed_at TEXT,
        last_observation_at TEXT
    )
    """,
)


class PaperJournalError(Exception):
    """The local paper journal cannot be trusted. Trading must not start."""


@dataclass(frozen=True)
class PaperRecovery:
    session_id: str
    resumed: bool
    trade_count: int
    open_positions: int
    open_trade_id: str | None
    last_observation_at: str | None = None


def _dump(record: dict[str, Any]) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"))


def _load(payload: str) -> dict[str, Any]:
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise PaperJournalError("paper journal is corrupt or incomplete")
    return value


class SqliteOptionsPaperRepository:
    """Durable options paper ledger in one local SQLite file."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.commit_guard = None
        self._txn = False
        try:
            # check_same_thread=False: continuous loop + local operator UI may share
            # one journal connection in-process (M16.3). Callers must serialize access.
            self._conn = sqlite3.connect(
                self.path, isolation_level=None, check_same_thread=False
            )
        except sqlite3.Error as error:
            raise PaperJournalError("paper journal is corrupt or incomplete") from error
        self._conn.row_factory = sqlite3.Row
        try:
            self._prepare()
        except Exception:
            self._conn.close()
            raise

    def ping(self) -> bool:
        row = self._conn.execute("SELECT 1").fetchone()
        return row is not None

    def close(self) -> None:
        if self._txn:
            self._conn.rollback()
            self._txn = False
        self._conn.close()
        self._conn = None

    def abandon(self) -> None:
        """Drop an open transaction and close. Used when a write is interrupted."""
        try:
            if self._txn:
                self._conn.rollback()
                self._txn = False
        finally:
            self._conn.close()

    def inspect_session(self) -> PaperRecovery:
        """Read session and position state without creating or closing a session."""
        problems = self._problems()
        if problems:
            raise PaperJournalError("paper journal is corrupt or incomplete: " + "; ".join(problems))
        open_sessions = self._conn.execute(
            "SELECT session_id, last_observation_at FROM options_paper_sessions "
            "WHERE status = 'OPEN' ORDER BY opened_at"
        ).fetchall()
        if len(open_sessions) > 1:
            raise PaperJournalError("paper journal is corrupt or incomplete: more than one open session")
        open_trade = self.open_trade()
        if not open_sessions:
            return PaperRecovery(
                session_id="",
                resumed=False,
                trade_count=len(self.list_trades()),
                open_positions=0 if open_trade is None else 1,
                open_trade_id=None if open_trade is None else open_trade["trade_id"],
                last_observation_at=None,
            )
        return PaperRecovery(
            session_id=open_sessions[0]["session_id"],
            resumed=True,
            trade_count=len(self.list_trades()),
            open_positions=0 if open_trade is None else 1,
            open_trade_id=None if open_trade is None else open_trade["trade_id"],
            last_observation_at=open_sessions[0]["last_observation_at"],
        )

    def open_session(self) -> PaperRecovery:
        problems = self._problems()
        if problems:
            raise PaperJournalError("paper journal is corrupt or incomplete: " + "; ".join(problems))
        open_sessions = self._conn.execute(
            "SELECT session_id, last_observation_at FROM options_paper_sessions "
            "WHERE status = 'OPEN' ORDER BY opened_at"
        ).fetchall()
        if len(open_sessions) > 1:
            raise PaperJournalError("paper journal is corrupt or incomplete: more than one open session")
        resumed = bool(open_sessions)
        last_observation_at = None
        if resumed:
            session_id = open_sessions[0]["session_id"]
            last_observation_at = open_sessions[0]["last_observation_at"]
        else:
            session_id = uuid.uuid4().hex
            opened = datetime.now(IST).isoformat()
            self._transaction(lambda: self._conn.execute(
                "INSERT INTO options_paper_sessions "
                "(session_id, status, opened_at, closed_at, last_observation_at) "
                "VALUES (?, 'OPEN', ?, NULL, NULL)",
                (session_id, opened),
            ))
        open_trade = self.open_trade()
        return PaperRecovery(
            session_id=session_id,
            resumed=resumed,
            trade_count=len(self.list_trades()),
            open_positions=0 if open_trade is None else 1,
            open_trade_id=None if open_trade is None else open_trade["trade_id"],
            last_observation_at=last_observation_at,
        )

    def close_session(self) -> None:
        closed = datetime.now(IST).isoformat()
        self._transaction(lambda: self._conn.execute(
            "UPDATE options_paper_sessions SET status = 'CLOSED', closed_at = ? WHERE status = 'OPEN'",
            (closed,),
        ))

    def record_observation(self, at: datetime) -> None:
        """Persist the last applied observation time on the open session. Not a market price."""
        if at.tzinfo is None:
            raise ValueError("observation time must be timezone-aware")
        stamped = at.isoformat()

        def write() -> None:
            row = self._conn.execute(
                "SELECT session_id FROM options_paper_sessions WHERE status = 'OPEN'"
            ).fetchone()
            if row is None:
                raise PaperJournalError("paper journal has no open session")
            self._conn.execute(
                "UPDATE options_paper_sessions SET last_observation_at = ? WHERE status = 'OPEN'",
                (stamped,),
            )

        self._transaction(write)

    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self._transaction(lambda: self._put_candidate(trace_id, record))

    def get_candidate(self, trace_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT payload FROM options_paper_candidates WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        return None if row is None else _load(row["payload"])

    def list_candidates(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT payload FROM options_paper_candidates ORDER BY trace_id"
        ).fetchall()
        return [_load(row["payload"]) for row in rows]

    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        self._transaction(lambda: self._put_trade(trade_id, record))

    def get_trade(self, trade_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT payload FROM options_paper_trades WHERE trade_id = ?", (trade_id,)
        ).fetchone()
        return None if row is None else _load(row["payload"])

    def list_trades(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT payload FROM options_paper_trades ORDER BY trade_id"
        ).fetchall()
        return [_load(row["payload"]) for row in rows]

    def open_trade(self) -> dict[str, Any] | None:
        rows = self._conn.execute(
            "SELECT payload FROM options_paper_trades WHERE status = 'OPEN' ORDER BY trade_id"
        ).fetchall()
        if not rows:
            return None
        return _load(rows[0]["payload"])

    def append_event(self, key: str, record: dict[str, Any]) -> bool:
        return self._transaction(lambda: self._append_event(key, record))

    def list_events(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT seq, event_key, payload FROM options_paper_events ORDER BY seq"
        ).fetchall()
        events = []
        for row in rows:
            stored = _load(row["payload"])
            stored["seq"] = row["seq"]
            stored["key"] = row["event_key"]
            events.append(stored)
        return events

    def next_trade_number(self) -> int:
        return self._transaction(self._next_trade_number)

    def snapshot(self) -> dict[str, Any]:
        meta = self._conn.execute(
            "SELECT trade_no, seq FROM options_paper_meta WHERE id = 1"
        ).fetchone()
        return {
            "candidates": {row["trace_id"]: _load(row["payload"]) for row in self._conn.execute(
                "SELECT trace_id, payload FROM options_paper_candidates"
            )},
            "trades": {row["trade_id"]: _load(row["payload"]) for row in self._conn.execute(
                "SELECT trade_id, payload FROM options_paper_trades"
            )},
            "events": self.list_events(),
            "event_keys": {
                row["event_key"]: _load(row["payload"])
                for row in self._conn.execute("SELECT event_key, payload FROM options_paper_events")
            },
            "seq": meta["seq"],
            "trade_no": meta["trade_no"],
        }

    def restore(self, state: dict[str, Any]) -> None:
        required = ("candidates", "trades", "events", "event_keys", "seq", "trade_no")
        if not isinstance(state, dict) or any(name not in state for name in required):
            raise PaperJournalError("paper journal is corrupt or incomplete")

        def write() -> None:
            self._conn.execute("DELETE FROM options_paper_candidates")
            self._conn.execute("DELETE FROM options_paper_trades")
            self._conn.execute("DELETE FROM options_paper_events")
            for trace_id, record in state["candidates"].items():
                self._put_candidate(trace_id, record)
            for trade_id, record in state["trades"].items():
                self._put_trade(trade_id, record)
            for event in state["events"]:
                key = event["key"]
                payload = state["event_keys"][key]
                self._conn.execute(
                    "INSERT INTO options_paper_events (seq, event_key, payload) VALUES (?, ?, ?)",
                    (event["seq"], key, _dump(payload)),
                )
            self._conn.execute(
                "UPDATE options_paper_meta SET trade_no = ?, seq = ? WHERE id = 1",
                (state["trade_no"], state["seq"]),
            )

        self._transaction(write)

    def begin_admission(self) -> "SqliteAdmissionUnitOfWork":
        if self._txn:
            raise RuntimeError("admission unit of work is already open")
        self._conn.execute("BEGIN IMMEDIATE")
        self._txn = True
        return SqliteAdmissionUnitOfWork(self)

    def begin_exit(self) -> "SqliteAdmissionUnitOfWork":
        return self.begin_admission()

    def _prepare(self) -> None:
        try:
            check = self._conn.execute("PRAGMA quick_check").fetchone()[0]
        except sqlite3.DatabaseError as error:
            raise PaperJournalError("paper journal is corrupt or incomplete") from error
        if check != "ok":
            raise PaperJournalError("paper journal is corrupt or incomplete")
        names = {row["name"] for row in self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )}
        if not names:
            self._create()
            return
        required = {
            "options_paper_meta",
            "options_paper_candidates",
            "options_paper_trades",
            "options_paper_events",
            "options_paper_sessions",
        }
        if not required <= names:
            raise PaperJournalError("paper journal is corrupt or incomplete")
        row = self._conn.execute(
            "SELECT schema_version FROM options_paper_meta WHERE id = 1"
        ).fetchone()
        if row is None:
            raise PaperJournalError("paper journal is corrupt or incomplete")
        version = int(row["schema_version"])
        if version == 1:
            self._migrate_v1_to_v2()
            version = SCHEMA_VERSION
        if version != SCHEMA_VERSION:
            raise PaperJournalError("paper journal is corrupt or incomplete")
        columns = {
            info["name"]
            for info in self._conn.execute("PRAGMA table_info(options_paper_sessions)")
        }
        if "last_observation_at" not in columns:
            raise PaperJournalError("paper journal is corrupt or incomplete")

    def _migrate_v1_to_v2(self) -> None:
        def migrate() -> None:
            columns = {
                info["name"]
                for info in self._conn.execute("PRAGMA table_info(options_paper_sessions)")
            }
            if "last_observation_at" not in columns:
                self._conn.execute(
                    "ALTER TABLE options_paper_sessions ADD COLUMN last_observation_at TEXT"
                )
            self._conn.execute(
                "UPDATE options_paper_meta SET schema_version = ? WHERE id = 1",
                (SCHEMA_VERSION,),
            )

        self._transaction(migrate)

    def _create(self) -> None:
        def build() -> None:
            for statement in _SCHEMA:
                self._conn.execute(statement)
            self._conn.execute(
                "INSERT INTO options_paper_meta (id, schema_version, trade_no, seq) VALUES (1, ?, 0, 0)",
                (SCHEMA_VERSION,),
            )

        self._transaction(build)

    def _transaction(self, fn):
        if self._txn:
            return fn()
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            result = fn()
            self._conn.commit()
            return result
        except Exception:
            self._conn.rollback()
            raise

    def _put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO options_paper_candidates (trace_id, payload) VALUES (?, ?) "
            "ON CONFLICT(trace_id) DO UPDATE SET payload = excluded.payload",
            (trace_id, _dump(record)),
        )

    def _put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        trace_id = record.get("trace_id")
        status = record.get("status")
        if not isinstance(trace_id, str) or not isinstance(status, str):
            raise PaperJournalError("paper journal trade is missing identity or status")
        self._conn.execute(
            "INSERT INTO options_paper_trades (trade_id, trace_id, status, payload) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(trade_id) DO UPDATE SET trace_id = excluded.trace_id, "
            "status = excluded.status, payload = excluded.payload",
            (trade_id, trace_id, status, _dump(record)),
        )

    def _append_event(self, key: str, record: dict[str, Any]) -> bool:
        existing = self._conn.execute(
            "SELECT payload FROM options_paper_events WHERE event_key = ?", (key,)
        ).fetchone()
        if existing is not None:
            if _load(existing["payload"]) == record:
                return False
            raise DuplicateKeyError(f"event key {key!r} already recorded with a different payload")
        self._conn.execute("UPDATE options_paper_meta SET seq = seq + 1 WHERE id = 1")
        seq = self._conn.execute("SELECT seq FROM options_paper_meta WHERE id = 1").fetchone()["seq"]
        self._conn.execute(
            "INSERT INTO options_paper_events (seq, event_key, payload) VALUES (?, ?, ?)",
            (seq, key, _dump(record)),
        )
        return True

    def _next_trade_number(self) -> int:
        self._conn.execute("UPDATE options_paper_meta SET trade_no = trade_no + 1 WHERE id = 1")
        return self._conn.execute(
            "SELECT trade_no FROM options_paper_meta WHERE id = 1"
        ).fetchone()["trade_no"]

    def _problems(self) -> list[str]:
        problems: list[str] = []
        try:
            trades = self.list_trades()
            events = self.list_events()
        except (PaperJournalError, sqlite3.Error, json.JSONDecodeError):
            return ["unreadable journal rows"]
        by_trade: dict[str, set[str]] = {}
        for event in events:
            key = event.get("key")
            if not isinstance(key, str) or ":" not in key:
                continue
            if event.get("event") in ("ENTRY", "EXIT", "MARK"):
                by_trade.setdefault(key.split(":")[0], set()).add(event["event"])
        open_ids = []
        seen_traces: dict[str, int] = {}
        for trade in trades:
            trade_id = trade.get("trade_id")
            trace_id = trade.get("trace_id")
            status = trade.get("status")
            if not isinstance(trade_id, str) or not isinstance(trace_id, str):
                problems.append("trade is missing identity")
                continue
            seen_traces[trace_id] = seen_traces.get(trace_id, 0) + 1
            if "ENTRY" not in by_trade.get(trade_id, set()):
                problems.append(f"{trade_id}: missing ENTRY event")
            if self.get_candidate(trace_id) is None:
                problems.append(f"{trade_id}: no candidate record")
            if status == "OPEN":
                open_ids.append(trade_id)
                if "EXIT" in by_trade.get(trade_id, set()):
                    problems.append(f"{trade_id}: EXIT recorded while still OPEN")
                for field in ("exit_time", "exit_premium", "exit_reason", "net_pnl"):
                    if trade.get(field) is not None:
                        problems.append(f"{trade_id}: open trade has {field}")
            elif status == "CLOSED":
                if "EXIT" not in by_trade.get(trade_id, set()):
                    problems.append(f"{trade_id}: closed without EXIT event")
                for field in ("exit_time", "exit_premium", "exit_reason", "net_pnl", "gross_pnl", "costs"):
                    if trade.get(field) in (None, ""):
                        problems.append(f"{trade_id}: closed trade is missing {field}")
            else:
                problems.append(f"{trade_id}: unknown status")
        if len(open_ids) > 1:
            problems.append("more than one open trade")
        for trace_id, count in seen_traces.items():
            if count > 1:
                problems.append(f"{trace_id}: duplicate trade")
        return problems


class SqliteAdmissionUnitOfWork:
    """One SQLite transaction. commit persists every staged write, or rollback drops them all."""

    def __init__(self, repo: SqliteOptionsPaperRepository) -> None:
        self._repo = repo
        self._open = True

    def _use(self) -> SqliteOptionsPaperRepository:
        if not self._open:
            raise RuntimeError("admission unit of work is already finished")
        return self._repo

    def find_trade_by_trace(self, trace_id: str) -> dict[str, Any] | None:
        repo = self._use()
        row = repo._conn.execute(
            "SELECT payload FROM options_paper_trades WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        return None if row is None else _load(row["payload"])

    def find_open_trade(self) -> dict[str, Any] | None:
        return self._use().open_trade()

    def get_trade(self, trade_id: str) -> dict[str, Any] | None:
        return self._use().get_trade(trade_id)

    def get_candidate(self, trace_id: str) -> dict[str, Any] | None:
        return self._use().get_candidate(trace_id)

    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self._use()._put_candidate(trace_id, record)

    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        self._use()._put_trade(trade_id, record)

    def append_event(self, key: str, record: dict[str, Any]) -> bool:
        return self._use()._append_event(key, record)

    def next_trade_number(self) -> int:
        return self._use()._next_trade_number()

    def commit(self) -> None:
        repo = self._use()
        try:
            if repo.commit_guard is not None:
                repo.commit_guard()
            repo._conn.commit()
        except Exception:
            self.rollback()
            raise
        self._open = False
        repo._txn = False

    def rollback(self) -> None:
        if not self._open:
            return
        try:
            self._repo._conn.rollback()
        except sqlite3.Error:
            pass
        self._open = False
        self._repo._txn = False
