"""Durable OMS store (SQLite, WAL).

Every mutation (order state, event, trades and derived positions) commits in one
``BEGIN IMMEDIATE`` transaction, so a crash never leaves a position without its fill, a fill
without its event, or a state change without its audit event.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from src.execution.oms import states as S
from src.execution.oms.broker import BrokerTrade
from src.execution.oms.model import SIDE_BUY, OrderRequest

SCHEMA_VERSION = 1

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS oms_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """
    CREATE TABLE IF NOT EXISTS oms_orders (
        client_order_id TEXT PRIMARY KEY,
        broker_tag TEXT NOT NULL UNIQUE,
        broker_order_id TEXT UNIQUE,
        state TEXT NOT NULL,
        intent TEXT NOT NULL,
        exchange TEXT NOT NULL,
        tradingsymbol TEXT NOT NULL,
        side TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        filled_qty INTEGER NOT NULL DEFAULT 0,
        average_price TEXT,
        order_type TEXT NOT NULL,
        price TEXT,
        trigger_price TEXT,
        market_protection TEXT,
        product TEXT NOT NULL,
        validity TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        request_json TEXT NOT NULL,
        modification_count INTEGER NOT NULL DEFAULT 0,
        last_broker_status TEXT,
        reason TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 0
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_oms_orders_state ON oms_orders(state)",
    """
    CREATE TABLE IF NOT EXISTS oms_events (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        client_order_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        from_state TEXT,
        to_state TEXT,
        payload_json TEXT NOT NULL,
        at TEXT NOT NULL,
        prev_hash TEXT NOT NULL,
        event_hash TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_oms_events_order ON oms_events(client_order_id)",
    """
    CREATE TABLE IF NOT EXISTS oms_trades (
        trade_id TEXT PRIMARY KEY,
        client_order_id TEXT NOT NULL,
        broker_order_id TEXT NOT NULL,
        exchange TEXT NOT NULL,
        tradingsymbol TEXT NOT NULL,
        side TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        price TEXT NOT NULL,
        fill_timestamp TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS oms_positions (
        exchange TEXT NOT NULL,
        tradingsymbol TEXT NOT NULL,
        net_qty INTEGER NOT NULL,
        buy_qty INTEGER NOT NULL,
        sell_qty INTEGER NOT NULL,
        buy_value TEXT NOT NULL,
        sell_value TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (exchange, tradingsymbol)
    )
    """,
)

_UPDATABLE = frozenset(
    {
        "broker_order_id",
        "filled_qty",
        "average_price",
        "price",
        "trigger_price",
        "quantity",
        "order_type",
        "modification_count",
        "last_broker_status",
        "reason",
    }
)


class OmsStoreError(RuntimeError):
    pass


class ConcurrentModificationError(OmsStoreError):
    pass


@dataclass(frozen=True)
class OmsOrder:
    client_order_id: str
    broker_tag: str
    broker_order_id: str | None
    state: str
    intent: str
    exchange: str
    tradingsymbol: str
    side: str
    quantity: int
    filled_qty: int
    average_price: Decimal | None
    order_type: str
    price: Decimal | None
    trigger_price: Decimal | None
    market_protection: Decimal | None
    product: str
    validity: str
    fingerprint: str
    modification_count: int
    last_broker_status: str | None
    reason: str | None
    created_at: str
    updated_at: str
    version: int
    lot_size: int = 1
    strategy_ref: str = ""

    @property
    def is_terminal(self) -> bool:
        return self.state in S.TERMINAL_STATES

    @property
    def remaining_qty(self) -> int:
        return max(0, self.quantity - self.filled_qty)


@dataclass(frozen=True)
class OmsEvent:
    seq: int
    client_order_id: str
    event_type: str
    from_state: str | None
    to_state: str | None
    payload: Mapping[str, Any]
    at: str


@dataclass(frozen=True)
class OmsPosition:
    exchange: str
    tradingsymbol: str
    net_qty: int
    buy_qty: int
    sell_qty: int
    buy_value: Decimal
    sell_value: Decimal


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _txt(value: Any) -> str | None:
    return None if value is None else str(value)


def _iso(ts: datetime) -> str:
    return ts.isoformat()


class OmsStore:
    def __init__(self, db_path: Path | str) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @property
    def path(self) -> Path:
        return self._path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        for attempt in range(10):
            try:
                with closing(self._connect()) as conn:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute("BEGIN IMMEDIATE")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                    row = conn.execute("SELECT value FROM oms_meta WHERE key='schema_version'").fetchone()
                    if row is None:
                        conn.execute(
                            "INSERT INTO oms_meta(key, value) VALUES ('schema_version', ?)",
                            (str(SCHEMA_VERSION),),
                        )
                    elif int(row["value"]) != SCHEMA_VERSION:
                        conn.execute("ROLLBACK")
                        raise OmsStoreError(f"oms_schema_version_mismatch:{row['value']}")
                    conn.execute("COMMIT")
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == 9:
                    raise
                time.sleep(0.05)

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    # ----------------------------------------------------------------- reads

    @staticmethod
    def _row_to_order(row: sqlite3.Row) -> OmsOrder:
        original = json.loads(row["request_json"])
        return OmsOrder(
            lot_size=int(original.get("lot_size", 1)),
            strategy_ref=str(original.get("strategy_ref", "")),
            client_order_id=row["client_order_id"],
            broker_tag=row["broker_tag"],
            broker_order_id=row["broker_order_id"],
            state=row["state"],
            intent=row["intent"],
            exchange=row["exchange"],
            tradingsymbol=row["tradingsymbol"],
            side=row["side"],
            quantity=int(row["quantity"]),
            filled_qty=int(row["filled_qty"]),
            average_price=_dec(row["average_price"]),
            order_type=row["order_type"],
            price=_dec(row["price"]),
            trigger_price=_dec(row["trigger_price"]),
            market_protection=_dec(row["market_protection"]),
            product=row["product"],
            validity=row["validity"],
            fingerprint=row["fingerprint"],
            modification_count=int(row["modification_count"]),
            last_broker_status=row["last_broker_status"],
            reason=row["reason"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            version=int(row["version"]),
        )

    def get(self, client_order_id: str) -> OmsOrder | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM oms_orders WHERE client_order_id=?", (client_order_id,)).fetchone()
        return None if row is None else self._row_to_order(row)

    def get_by_broker_order_id(self, broker_order_id: str) -> OmsOrder | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM oms_orders WHERE broker_order_id=?", (broker_order_id,)).fetchone()
        return None if row is None else self._row_to_order(row)

    def get_by_tag(self, tag: str) -> OmsOrder | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM oms_orders WHERE broker_tag=?", (tag,)).fetchone()
        return None if row is None else self._row_to_order(row)

    def list_orders(self, states: Iterable[str] | None = None) -> list[OmsOrder]:
        with closing(self._connect()) as conn:
            if states is None:
                rows = conn.execute("SELECT * FROM oms_orders ORDER BY created_at, client_order_id").fetchall()
            else:
                wanted = sorted(set(states))
                if not wanted:
                    return []
                marks = ",".join("?" for _ in wanted)
                rows = conn.execute(
                    f"SELECT * FROM oms_orders WHERE state IN ({marks}) ORDER BY created_at, client_order_id",
                    wanted,
                ).fetchall()
        return [self._row_to_order(r) for r in rows]

    def events(self, client_order_id: str | None = None) -> list[OmsEvent]:
        with closing(self._connect()) as conn:
            if client_order_id is None:
                rows = conn.execute("SELECT * FROM oms_events ORDER BY seq").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM oms_events WHERE client_order_id=? ORDER BY seq", (client_order_id,)
                ).fetchall()
        return [
            OmsEvent(
                seq=int(r["seq"]),
                client_order_id=r["client_order_id"],
                event_type=r["event_type"],
                from_state=r["from_state"],
                to_state=r["to_state"],
                payload=json.loads(r["payload_json"]),
                at=r["at"],
            )
            for r in rows
        ]

    def trades(self, client_order_id: str | None = None) -> list[BrokerTrade]:
        with closing(self._connect()) as conn:
            if client_order_id is None:
                rows = conn.execute("SELECT * FROM oms_trades ORDER BY fill_timestamp, trade_id").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM oms_trades WHERE client_order_id=? ORDER BY fill_timestamp, trade_id",
                    (client_order_id,),
                ).fetchall()
        return [
            BrokerTrade(
                trade_id=r["trade_id"],
                broker_order_id=r["broker_order_id"],
                tradingsymbol=r["tradingsymbol"],
                exchange=r["exchange"],
                transaction_type=r["side"],
                quantity=int(r["quantity"]),
                price=Decimal(r["price"]),
                fill_timestamp=datetime.fromisoformat(r["fill_timestamp"]),
            )
            for r in rows
        ]

    def position(self, exchange: str, tradingsymbol: str) -> OmsPosition:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM oms_positions WHERE exchange=? AND tradingsymbol=?", (exchange, tradingsymbol)
            ).fetchone()
        if row is None:
            return OmsPosition(exchange, tradingsymbol, 0, 0, 0, Decimal("0"), Decimal("0"))
        return OmsPosition(
            exchange=row["exchange"],
            tradingsymbol=row["tradingsymbol"],
            net_qty=int(row["net_qty"]),
            buy_qty=int(row["buy_qty"]),
            sell_qty=int(row["sell_qty"]),
            buy_value=Decimal(row["buy_value"]),
            sell_value=Decimal(row["sell_value"]),
        )

    def positions(self) -> list[OmsPosition]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT exchange, tradingsymbol FROM oms_positions ORDER BY tradingsymbol").fetchall()
        return [self.position(r["exchange"], r["tradingsymbol"]) for r in rows]

    # ---------------------------------------------------------------- writes

    def create_authorised(self, req: OrderRequest, *, now: datetime) -> tuple[OmsOrder, bool]:
        """Insert an AUTHORISED order; returns (order, created). Existing ids are returned unchanged."""
        at = _iso(now)
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM oms_orders WHERE client_order_id=?", (req.client_order_id,)
            ).fetchone()
            if row is not None:
                return self._row_to_order(row), False
            conn.execute(
                """
                INSERT INTO oms_orders (
                    client_order_id, broker_tag, state, intent, exchange, tradingsymbol, side, quantity,
                    order_type, price, trigger_price, market_protection, product, validity, fingerprint,
                    request_json, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    req.client_order_id,
                    req.broker_tag,
                    S.AUTHORISED,
                    req.intent,
                    req.exchange,
                    req.tradingsymbol,
                    req.side,
                    int(req.quantity),
                    req.order_type,
                    _txt(req.price),
                    _txt(req.trigger_price),
                    _txt(req.market_protection),
                    req.product,
                    req.validity,
                    req.fingerprint,
                    json.dumps(req.canonical(), sort_keys=True),
                    at,
                    at,
                ),
            )
            self._insert_event(conn, req.client_order_id, "AUTHORISED", None, S.AUTHORISED, {"fingerprint": req.fingerprint}, at)
            row = conn.execute("SELECT * FROM oms_orders WHERE client_order_id=?", (req.client_order_id,)).fetchone()
        return self._row_to_order(row), True

    @staticmethod
    def _event_hash(prev_hash: str, client_order_id: str, event_type: str, from_state: Any, to_state: Any, payload_json: str, at: str) -> str:
        material = json.dumps(
            [prev_hash, client_order_id, event_type, from_state, to_state, payload_json, at],
            separators=(",", ":"),
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    @classmethod
    def _insert_event(
        cls,
        conn: sqlite3.Connection,
        client_order_id: str,
        event_type: str,
        from_state: str | None,
        to_state: str | None,
        payload: Mapping[str, Any],
        at: str,
    ) -> None:
        last = conn.execute("SELECT event_hash FROM oms_events ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = "GENESIS" if last is None else str(last[0])
        payload_json = json.dumps(dict(payload), sort_keys=True, default=str)
        event_hash = cls._event_hash(prev_hash, client_order_id, event_type, from_state, to_state, payload_json, at)
        conn.execute(
            "INSERT INTO oms_events (client_order_id, event_type, from_state, to_state, payload_json, at, prev_hash, event_hash)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (client_order_id, event_type, from_state, to_state, payload_json, at, prev_hash, event_hash),
        )

    def verify_event_chain(self) -> list[str]:
        """Return integrity issues in the event hash chain (empty when intact)."""
        issues: list[str] = []
        prev = "GENESIS"
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT * FROM oms_events ORDER BY seq").fetchall()
        for r in rows:
            if r["prev_hash"] != prev:
                issues.append(f"chain_break_at_seq:{r['seq']}")
            expected = self._event_hash(
                r["prev_hash"], r["client_order_id"], r["event_type"], r["from_state"], r["to_state"], r["payload_json"], r["at"]
            )
            if r["event_hash"] != expected:
                issues.append(f"event_tampered_at_seq:{r['seq']}")
            prev = r["event_hash"]
        return issues

    def append_event(self, client_order_id: str, event_type: str, payload: Mapping[str, Any], *, now: datetime) -> None:
        with self._tx() as conn:
            row = conn.execute("SELECT state FROM oms_orders WHERE client_order_id=?", (client_order_id,)).fetchone()
            state = None if row is None else row["state"]
            self._insert_event(conn, client_order_id, event_type, state, state, payload, _iso(now))

    def apply(
        self,
        client_order_id: str,
        *,
        to_state: str,
        event_type: str,
        now: datetime,
        updates: Mapping[str, Any] | None = None,
        trades: Sequence[BrokerTrade] = (),
        payload: Mapping[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> tuple[OmsOrder, list[BrokerTrade]]:
        """Atomically change state/fields, record new trades and update positions.

        ``to_state`` equal to the current state applies field updates without a state transition.
        Returns the updated order and the trades that were newly recorded.
        """
        at = _iso(now)
        fields = dict(updates or {})
        unknown = set(fields) - _UPDATABLE
        if unknown:
            raise OmsStoreError(f"non_updatable_fields:{sorted(unknown)}")
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM oms_orders WHERE client_order_id=?", (client_order_id,)).fetchone()
            if row is None:
                raise OmsStoreError(f"unknown_order:{client_order_id}")
            cur = self._row_to_order(row)
            if expected_version is not None and cur.version != expected_version:
                raise ConcurrentModificationError(f"version_mismatch:{cur.version}!={expected_version}")
            if to_state != cur.state:
                S.assert_transition(cur.state, to_state)
            elif cur.state in S.TERMINAL_STATES and (fields or trades):
                raise S.InvalidTransitionError(cur.state, to_state)

            new_trades: list[BrokerTrade] = []
            traded_total = int(
                conn.execute(
                    "SELECT COALESCE(SUM(quantity), 0) FROM oms_trades WHERE client_order_id=?", (client_order_id,)
                ).fetchone()[0]
            )
            for tr in trades:
                if tr.tradingsymbol != cur.tradingsymbol or tr.exchange != cur.exchange:
                    raise OmsStoreError(f"trade_instrument_mismatch:{tr.trade_id}")
                if tr.transaction_type != cur.side:
                    raise OmsStoreError(f"trade_side_mismatch:{tr.trade_id}")
                if cur.broker_order_id is not None and tr.broker_order_id != cur.broker_order_id:
                    if fields.get("broker_order_id") != tr.broker_order_id:
                        raise OmsStoreError(f"trade_order_mismatch:{tr.trade_id}")
                if tr.quantity <= 0:
                    raise OmsStoreError(f"trade_quantity_invalid:{tr.trade_id}")
                exists = conn.execute("SELECT 1 FROM oms_trades WHERE trade_id=?", (tr.trade_id,)).fetchone()
                if exists is not None:
                    continue
                traded_total += int(tr.quantity)
                if traded_total > int(fields.get("quantity", cur.quantity)):
                    raise OmsStoreError(f"trades_exceed_order_quantity:{client_order_id}")
                conn.execute(
                    """
                    INSERT INTO oms_trades (trade_id, client_order_id, broker_order_id, exchange, tradingsymbol,
                        side, quantity, price, fill_timestamp, recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        tr.trade_id,
                        client_order_id,
                        tr.broker_order_id,
                        tr.exchange,
                        tr.tradingsymbol,
                        tr.transaction_type,
                        int(tr.quantity),
                        str(tr.price),
                        _iso(tr.fill_timestamp),
                        at,
                    ),
                )
                self._apply_position(conn, tr, at)
                new_trades.append(tr)

            if "filled_qty" in fields:
                S.assert_fill_progress(
                    old_filled=cur.filled_qty,
                    new_filled=int(fields["filled_qty"]),
                    quantity=int(fields.get("quantity", cur.quantity)),
                )
            sets = ["state=?", "updated_at=?", "version=version+1"]
            params: list[Any] = [to_state, at]
            for key, value in fields.items():
                sets.append(f"{key}=?")
                if key in ("average_price", "price", "trigger_price"):
                    params.append(_txt(value))
                else:
                    params.append(value)
            params.append(client_order_id)
            conn.execute(f"UPDATE oms_orders SET {', '.join(sets)} WHERE client_order_id=?", params)
            event_payload = dict(payload or {})
            if fields:
                event_payload["updates"] = {k: _txt(v) if isinstance(v, Decimal) else v for k, v in fields.items()}
            if new_trades:
                event_payload["trade_ids"] = [t.trade_id for t in new_trades]
            self._insert_event(conn, client_order_id, event_type, cur.state, to_state, event_payload, at)
            row = conn.execute("SELECT * FROM oms_orders WHERE client_order_id=?", (client_order_id,)).fetchone()
        return self._row_to_order(row), new_trades

    @staticmethod
    def _apply_position(conn: sqlite3.Connection, tr: BrokerTrade, at: str) -> None:
        row = conn.execute(
            "SELECT * FROM oms_positions WHERE exchange=? AND tradingsymbol=?", (tr.exchange, tr.tradingsymbol)
        ).fetchone()
        net = 0 if row is None else int(row["net_qty"])
        buy_q = 0 if row is None else int(row["buy_qty"])
        sell_q = 0 if row is None else int(row["sell_qty"])
        buy_v = Decimal("0") if row is None else Decimal(row["buy_value"])
        sell_v = Decimal("0") if row is None else Decimal(row["sell_value"])
        value = Decimal(str(tr.price)) * int(tr.quantity)
        if tr.transaction_type == SIDE_BUY:
            net += int(tr.quantity)
            buy_q += int(tr.quantity)
            buy_v += value
        else:
            net -= int(tr.quantity)
            sell_q += int(tr.quantity)
            sell_v += value
        conn.execute(
            """
            INSERT INTO oms_positions (exchange, tradingsymbol, net_qty, buy_qty, sell_qty, buy_value, sell_value, updated_at)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(exchange, tradingsymbol) DO UPDATE SET
                net_qty=excluded.net_qty, buy_qty=excluded.buy_qty, sell_qty=excluded.sell_qty,
                buy_value=excluded.buy_value, sell_value=excluded.sell_value, updated_at=excluded.updated_at
            """,
            (tr.exchange, tr.tradingsymbol, net, buy_q, sell_q, str(buy_v), str(sell_v), at),
        )
