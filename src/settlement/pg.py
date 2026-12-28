"""PostgreSQL persistence for settlement (migrations 012/013) and the engine's read-only settlement provider.

Writes go only to market_bar_observations, market_bar_settlement, market_bar_settlement_events and (013)
market_bar_canonical_versions; market_bars is read, never written. Observation, event and version
tables are append-only (DB triggers).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence
from zoneinfo import ZoneInfo

from types import SimpleNamespace

from src.market_data.data_policy import refuse_kite_persistence
from src.settlement.canonical import (
    CANONICAL_NOT_DEPLOYED,
    CANONICAL_TABLE,
    STATUS_MISSING,
    STATUS_UNVERIFIED,
    CanonicalRow,
    CanonicalVersion,
    InputCandleStatus,
    display_state_for,
    next_canonical_version,
    resolve_window,
)
from src.settlement.lifecycle import (
    KIND_HISTORICAL,
    CandleKey,
    CandleObservation,
    Ohlc,
    SettlementAssessment,
)
from src.settlement.reconciliation import StoredBar, assessment_signature
from src.settlement.verifier import FailureRecord, InMemoryObservationStore

IST = ZoneInfo("Asia/Kolkata")
SETTLEMENT_TABLES = ("market_bar_observations", "market_bar_settlement", "market_bar_settlement_events")
WORKER_LOCK_KEY = 7_120_012_001  # pg advisory lock: one settlement worker per database
NOT_DEPLOYED = "settlement verification not deployed (migration 012 pending)"

# Legacy status for a SETTLED candle whose stored value differs from the settled value when no
# canonical re-evaluation is available (qualification then fails closed on it).
STATUS_VALUE_MISMATCH = "VALUE_MISMATCH"

_FAILURE_KIND = "fetch_failure"


_KITE_HISTORICAL_MARKER = SimpleNamespace(source="kite_historical")


def schema_available(conn: Any) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT " + ", ".join(f"to_regclass('public.{t}') IS NOT NULL" for t in SETTLEMENT_TABLES)
        )
        return all(cur.fetchone())


def canonical_available(conn: Any) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT to_regclass('public.{CANONICAL_TABLE}') IS NOT NULL AND EXISTS (SELECT 1 FROM "
            "information_schema.columns WHERE table_schema = 'public' AND table_name = 'market_bar_settlement' "
            "AND column_name = 'canonical_version')"
        )
        return bool(cur.fetchone()[0])


class SettlementSchemaMissing(RuntimeError):
    pass


class SettlementLockLost(RuntimeError):
    """The worker lock could not be re-acquired after a reconnect (another worker took over)."""


def _ist(dt: datetime) -> datetime:
    return dt.astimezone(IST)


def _ohlc(row: Sequence[Any], offset: int, volume: Any = 0) -> Ohlc:
    return Ohlc(row[offset], row[offset + 1], row[offset + 2], row[offset + 3], int(volume or 0))


def read_market_bars(conn: Any, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[StoredBar]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT bar_time, open, high, low, close, volume, COALESCE(source, 'UNKNOWN') FROM market_bars "
            "WHERE symbol = %s AND timeframe = %s AND bar_time >= %s AND bar_time < %s AND is_complete "
            "ORDER BY bar_time",
            (symbol, timeframe, start, end),
        )
        return [StoredBar(_ist(r[0]), _ohlc(r, 1, r[5]), r[6]) for r in cur.fetchall()]


class PostgresSettlementStore(InMemoryObservationStore):
    """Write-through store: the in-memory view is rebuilt from the database by hydrate() each cycle."""

    def __init__(self, conn: Any, *, connect_fn: Callable[[], Any] | None = None) -> None:
        super().__init__()
        self._conn = conn
        self._connect = connect_fn
        self._persisted: dict[CandleKey, tuple] = {}
        self._canonical: dict[CandleKey, CanonicalVersion] = {}  # latest stored version per candle
        self._pointer: dict[CandleKey, int | None] = {}  # market_bar_settlement.canonical_version
        self.canonical_enabled = False

    def require_schema(self) -> None:
        if not schema_available(self._conn):
            raise SettlementSchemaMissing(NOT_DEPLOYED)
        self.canonical_enabled = canonical_available(self._conn)
        self._conn.commit()

    def try_lock(self) -> bool:
        with self._conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (WORKER_LOCK_KEY,))
            locked = bool(cur.fetchone()[0])
        self._conn.commit()
        return locked

    def release(self) -> None:
        """Explicit unlock on clean shutdown (closing the session also releases it)."""
        try:
            with self._conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", (WORKER_LOCK_KEY,))
            self._conn.commit()
        except Exception:  # noqa: BLE001 - connection already gone; the server released the lock
            pass

    def connection_broken(self) -> bool:
        return bool(getattr(self._conn, "closed", False) or getattr(self._conn, "broken", False))

    def recover(self) -> bool:
        """Reconnect after a lost connection and re-take the lock. Returns True if it reconnected."""
        if not self.connection_broken():
            return False
        if self._connect is None:
            raise SettlementLockLost("connection lost and no reconnect function configured")
        try:
            self._conn.close()
        except Exception:  # noqa: BLE001
            pass
        self._conn = self._connect()
        self.require_schema()
        if not self.try_lock():
            raise SettlementLockLost("another settlement worker holds the lock after reconnect")
        return True

    def close(self) -> None:
        self.release()
        try:
            self._conn.close()
        except Exception:  # noqa: BLE001
            pass

    def hydrate(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> None:
        for mapping in (self._obs, self._failures):
            for key in [k for k in mapping if k.symbol == symbol and k.timeframe == timeframe]:
                del mapping[key]
        self._seen = {s for s in self._seen if not (s[0].symbol == symbol and s[0].timeframe == timeframe)}
        for mapping in (self._persisted, self._canonical, self._pointer):
            for key in [k for k in mapping if k.symbol == symbol and k.timeframe == timeframe]:
                del mapping[key]
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT bar_time, observed_at, source, observation_kind, open, high, low, close, volume, "
                "fetch_id, failure_reason FROM market_bar_observations "
                "WHERE symbol = %s AND timeframe = %s AND bar_time >= %s AND bar_time < %s "
                "ORDER BY observed_at, observation_id",
                (symbol, timeframe, start, end),
            )
            for row in cur.fetchall():
                key = CandleKey(symbol, timeframe, _ist(row[0]))
                if row[3] == _FAILURE_KIND:
                    super().append_failure(FailureRecord(key, _ist(row[1]), row[10]))
                else:
                    super().append(CandleObservation(key, _ohlc(row, 4, row[8]), _ist(row[1]), row[2], row[3], row[9]))
            cur.execute(
                "SELECT bar_time, state, settled_open, settled_high, settled_low, settled_close, correction_count, "
                "disagreement_count, verification_failures, qualifying_observations FROM market_bar_settlement "
                "WHERE symbol = %s AND timeframe = %s AND bar_time >= %s AND bar_time < %s",
                (symbol, timeframe, start, end),
            )
            for row in cur.fetchall():
                settled = _ohlc(row, 2).prices() if row[2] is not None else None
                self._persisted[CandleKey(symbol, timeframe, _ist(row[0]))] = (
                    row[1], settled, row[6], row[7], row[8], row[9])
            if self.canonical_enabled:
                cur.execute(
                    "SELECT DISTINCT ON (v.bar_time) v.bar_time, v.version, v.open, v.high, v.low, v.close, v.volume, "
                    "v.reason, v.supersedes_version, v.accepted_at, v.policy_fingerprint, v.qualifying_observations, "
                    f"s.canonical_version FROM {CANONICAL_TABLE} v JOIN market_bar_settlement s "
                    "ON s.symbol = v.symbol AND s.timeframe = v.timeframe AND s.bar_time = v.bar_time "
                    "WHERE v.symbol = %s AND v.timeframe = %s AND v.bar_time >= %s AND v.bar_time < %s "
                    "ORDER BY v.bar_time, v.version DESC",
                    (symbol, timeframe, start, end),
                )
                for row in cur.fetchall():
                    key = CandleKey(symbol, timeframe, _ist(row[0]))
                    self._canonical[key] = CanonicalVersion(
                        key, int(row[1]), _ohlc(row, 2, row[6]), row[7], row[8], _ist(row[9]), row[10], int(row[11]))
                    self._pointer[key] = int(row[12]) if row[12] is not None else None

    def append(self, obs: CandleObservation) -> bool:
        refuse_kite_persistence((obs,), sink="postgres.market_bar_observations")
        if not super().append(obs):
            return False
        k, o = obs.key, obs.ohlc
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO market_bar_observations (symbol, timeframe, bar_time, observed_at, source, "
                "observation_kind, open, high, low, close, volume, fetch_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (k.symbol, k.timeframe, k.bar_time, obs.observed_at, obs.source, obs.kind,
                 o.open, o.high, o.low, o.close, o.volume, obs.fetch_id),
            )
        return True

    def append_failure(self, record: FailureRecord) -> None:
        refuse_kite_persistence((_KITE_HISTORICAL_MARKER,), sink="postgres.market_bar_observations")
        super().append_failure(record)
        k = record.key
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO market_bar_observations (symbol, timeframe, bar_time, observed_at, source, "
                "observation_kind, failure_reason) VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (k.symbol, k.timeframe, k.bar_time, record.at, "kite_historical", _FAILURE_KIND, record.reason[:200]),
            )

    def read_market_bars(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[StoredBar]:
        return read_market_bars(self._conn, symbol, timeframe, start, end)

    def persisted_signature(self, key: CandleKey) -> tuple | None:
        return self._persisted.get(key)

    def canonical_current(self, key: CandleKey) -> CanonicalVersion | None:
        return self._canonical.get(key)

    def canonical_pending(self, a: SettlementAssessment) -> bool:
        """A new version is due, or the pointer does not name the latest stored version (e.g. after a restore)."""
        if not self.canonical_enabled:
            return False
        latest = self._canonical.get(a.key)
        if latest is not None and self._pointer.get(a.key) != latest.version:
            return True
        return next_canonical_version(a, latest, now=a.key.close_time) is not None

    def record_assessment(self, a: SettlementAssessment, previous: tuple | None, *, now: datetime) -> None:
        # Settled and canonical OHLC are derived only from Kite historical observations.
        refuse_kite_persistence((_KITE_HISTORICAL_MARKER,), sink="postgres.market_bar_settlement")
        k, s = a.key, a.settled
        settled = (s.open, s.high, s.low, s.close) if s is not None else (None, None, None, None)
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO market_bar_settlement (symbol, timeframe, bar_time, state, settled_open, settled_high, "
                "settled_low, settled_close, first_settled_at, correction_count, disagreement_count, "
                "verification_failures, qualifying_observations, last_observed_at, reason, policy_fingerprint, "
                "evaluated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (symbol, timeframe, bar_time) DO UPDATE SET state = EXCLUDED.state, "
                "settled_open = EXCLUDED.settled_open, settled_high = EXCLUDED.settled_high, "
                "settled_low = EXCLUDED.settled_low, settled_close = EXCLUDED.settled_close, "
                "first_settled_at = COALESCE(market_bar_settlement.first_settled_at, EXCLUDED.first_settled_at), "
                "correction_count = EXCLUDED.correction_count, disagreement_count = EXCLUDED.disagreement_count, "
                "verification_failures = EXCLUDED.verification_failures, "
                "qualifying_observations = EXCLUDED.qualifying_observations, "
                "last_observed_at = EXCLUDED.last_observed_at, reason = EXCLUDED.reason, "
                "policy_fingerprint = EXCLUDED.policy_fingerprint, evaluated_at = EXCLUDED.evaluated_at "
                "WHERE market_bar_settlement.evaluated_at <= EXCLUDED.evaluated_at",
                (k.symbol, k.timeframe, k.bar_time, a.state, *settled, a.first_settled_at, a.correction_count,
                 a.disagreement_count, a.verification_failures, a.qualifying_observations, a.last_observed_at,
                 a.reason[:300], a.policy_fingerprint, now),
            )
            sig = assessment_signature(a)
            if previous is None or previous[0] != sig[0] or previous[1] != sig[1]:
                cur.execute(
                    "INSERT INTO market_bar_settlement_events (symbol, timeframe, bar_time, previous_state, new_state, "
                    "settled_open, settled_high, settled_low, settled_close, correction_count, reason, "
                    "policy_fingerprint, evaluated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (k.symbol, k.timeframe, k.bar_time, previous[0] if previous else None, a.state, *settled,
                     a.correction_count, a.reason[:300], a.policy_fingerprint, now),
                )
            if self.canonical_enabled:
                self._append_canonical(cur, a, now)
        self._persisted[k] = assessment_signature(a)

    def _set_pointer(self, cur: Any, key: CandleKey, version: int) -> None:
        cur.execute(
            "UPDATE market_bar_settlement SET canonical_version = %s WHERE symbol = %s AND timeframe = %s "
            "AND bar_time = %s AND (canonical_version IS NULL OR canonical_version < %s)",
            (version, key.symbol, key.timeframe, key.bar_time, version),
        )
        self._pointer[key] = version

    def _append_canonical(self, cur: Any, a: SettlementAssessment, now: datetime) -> None:
        latest = self._canonical.get(a.key)
        version = next_canonical_version(a, latest, now=now)
        if version is None:
            if latest is not None and self._pointer.get(a.key) != latest.version:
                self._set_pointer(cur, a.key, latest.version)
            return
        k, o = a.key, version.ohlc
        cur.execute(
            f"INSERT INTO {CANONICAL_TABLE} (symbol, timeframe, bar_time, version, open, high, low, close, volume, "
            "basis, reason, supersedes_version, raw_open, raw_high, raw_low, raw_close, raw_source, "
            "qualifying_observations, policy_fingerprint, accepted_at) "
            "SELECT %s, %s, %s, %s, %s, %s, %s, %s, %s, 'settled_historical', %s, %s, "
            "b.open, b.high, b.low, b.close, b.source, %s, %s, %s "
            "FROM (SELECT 1) AS one LEFT JOIN market_bars b "
            "ON b.symbol = %s AND b.timeframe = %s AND b.bar_time = %s",
            (k.symbol, k.timeframe, k.bar_time, version.version, o.open, o.high, o.low, o.close, o.volume,
             version.reason, version.supersedes, version.qualifying_observations, version.policy_fingerprint, now,
             k.symbol, k.timeframe, k.bar_time),
        )
        self._set_pointer(cur, k, version.version)
        self._canonical[k] = version

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        try:
            self._conn.rollback()
        except Exception:  # noqa: BLE001 - a broken connection has nothing to roll back; recover() reconnects
            pass


@dataclass(frozen=True)
class BarSettlement:
    """Display annotation for one stored candle. `state` is a lifecycle state or SUPERSEDED."""

    state: str
    canonical_version: int | None = None
    canonical: Ohlc | None = None


def _canonical_select(versions: bool) -> str:
    version_cols = ("s.canonical_version, v.open, v.high, v.low, v.close, v.volume" if versions
                    else "NULL, NULL, NULL, NULL, NULL, NULL")
    version_join = (f" LEFT JOIN {CANONICAL_TABLE} v ON v.symbol = s.symbol AND v.timeframe = s.timeframe "
                    "AND v.bar_time = s.bar_time AND v.version = s.canonical_version" if versions else "")
    return (
        "SELECT b.bar_time, b.open, b.high, b.low, b.close, b.volume, COALESCE(b.source, ''), "
        "COALESCE(b.volume_status, 'AVAILABLE'), s.state, s.settled_open, s.settled_high, s.settled_low, "
        f"s.settled_close, {version_cols} FROM market_bars b LEFT JOIN market_bar_settlement s "
        "ON s.symbol = b.symbol AND s.timeframe = b.timeframe AND s.bar_time = b.bar_time" + version_join
    )


def _canonical_row(r: Sequence[Any]) -> CanonicalRow:
    return CanonicalRow(
        bar_time=_ist(r[0]),
        raw=_ohlc(r, 1, r[5]),
        raw_source=r[6],
        volume_status=r[7],
        state=r[8],
        settled=_ohlc(r, 9) if r[9] is not None else None,
        canonical_version=int(r[13]) if r[13] is not None else None,
        canonical=_ohlc(r, 14, r[18]) if r[14] is not None else None,
    )


class PostgresSettlementInputProvider:
    """Engine-side, read-only: canonical resolution of the exact candles the decision engine analysed."""

    def __init__(self, connect_fn: Callable[[], Any], *, symbol: str = "NIFTY", exchange: str = "NSE") -> None:
        self._connect = connect_fn
        self.symbol = symbol
        self.exchange = exchange
        self.detail = NOT_DEPLOYED
        self.versions_available = False

    def _with_conn(self, fn: Callable[[Any], Any]) -> Any:
        conn = None
        try:
            conn = self._connect()
            if not schema_available(conn):
                self.detail = NOT_DEPLOYED
                return None
            self.versions_available = canonical_available(conn)
            self.detail = "" if self.versions_available else CANONICAL_NOT_DEPLOYED
            return fn(conn)
        except Exception as exc:  # noqa: BLE001 - unavailable status, never qualifies
            self.detail = f"settlement status unavailable ({type(exc).__name__})"
            return None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass

    def assess_inputs(self, timeframe: str, anchor: datetime, count: int) -> list[InputCandleStatus] | None:
        """Canonical statuses for the `count` stored candles ending at `anchor` (gaps become MISSING)."""
        def _query(conn: Any) -> list[InputCandleStatus]:
            with conn.cursor() as cur:
                cur.execute(
                    _canonical_select(self.versions_available)
                    + " WHERE b.symbol = %s AND b.timeframe = %s AND b.is_complete AND b.bar_time <= %s "
                    "ORDER BY b.bar_time DESC LIMIT %s",
                    (self.symbol, timeframe, anchor, int(count)),
                )
                rows = [_canonical_row(r) for r in cur.fetchall()]
            return resolve_window(rows, anchor=anchor, timeframe=timeframe,
                                  versions_available=self.versions_available)

        return self._with_conn(_query)

    def bar_settlement(self, timeframe: str, start: datetime, end: datetime) -> dict[datetime, BarSettlement] | None:
        def _query(conn: Any) -> dict[datetime, BarSettlement]:
            with conn.cursor() as cur:
                cur.execute(
                    _canonical_select(self.versions_available)
                    + " WHERE b.symbol = %s AND b.timeframe = %s AND b.bar_time >= %s AND b.bar_time <= %s",
                    (self.symbol, timeframe, start, end),
                )
                rows = [_canonical_row(r) for r in cur.fetchall()]
            out = {}
            for row in rows:
                state = display_state_for(row)
                if state is not None:
                    out[row.bar_time] = BarSettlement(state, row.canonical_version, row.canonical)
            return out

        return self._with_conn(_query)

    def bar_states(self, timeframe: str, start: datetime, end: datetime) -> dict[datetime, str] | None:
        info = self.bar_settlement(timeframe, start, end)
        return None if info is None else {t: b.state for t, b in info.items()}

    def stamp(self) -> str | None:
        def _query(conn: Any) -> str | None:
            with conn.cursor() as cur:
                cur.execute("SELECT max(evaluated_at), count(*) FROM market_bar_settlement")
                row = cur.fetchone()
                return f"{row[0].isoformat() if row[0] else None}:{row[1]}"

        return self._with_conn(_query)


def settlement_provider_from_env(environ: Mapping[str, str] | None = None) -> Any:
    """Always the unavailable provider.

    Settlement tables hold only persisted Kite historical candles, which the live engine must not
    rely on (permanent Kite storage is prohibited). ``PostgresSettlementInputProvider`` remains for
    explicit, owner-run inspection of existing data.
    """
    from src.settlement.qualification import UnavailableSettlementProvider

    del environ
    return UnavailableSettlementProvider()


__all__ = [
    "KIND_HISTORICAL",
    "NOT_DEPLOYED",
    "STATUS_MISSING",
    "STATUS_UNVERIFIED",
    "STATUS_VALUE_MISMATCH",
    "BarSettlement",
    "InputCandleStatus",
    "PostgresSettlementInputProvider",
    "PostgresSettlementStore",
    "SettlementLockLost",
    "SettlementSchemaMissing",
    "canonical_available",
    "schema_available",
    "settlement_provider_from_env",
]
