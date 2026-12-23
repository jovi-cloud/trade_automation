"""Migrations 012/013 and settlement persistence against a DISPOSABLE PostgreSQL cluster.

Runs only under scripts/f1/run_disposable_migration_012.py, which creates a throwaway cluster on a free
localhost port and sets QORVEX_F1_PG_PORT / QORVEX_F1_PG_BIN. Skipped everywhere else (including the
isolated regression runner). Refuses the production (5432) and paper_test (55432) ports.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
PORT = os.environ.get("QORVEX_F1_PG_PORT")
PG_BIN = Path(os.environ.get("QORVEX_F1_PG_BIN", ""))
IST = ZoneInfo("Asia/Kolkata")
DAY = datetime(2026, 12, 22, tzinfo=IST)
MIGRATION = REPO / "migrations" / "012_candle_settlement_versions.sql"
ROLLBACK = REPO / "migrations" / "012_candle_settlement_versions_rollback.sql"
MIGRATION_013 = REPO / "migrations" / "013_canonical_candle_versions.sql"
ROLLBACK_013 = REPO / "migrations" / "013_canonical_candle_versions_rollback.sql"
BOOTSTRAP = REPO / "sql" / "nifty_market_ops_bootstrap.sql"
DB = "nifty_market_ops"
SETTLEMENT_COUNTS = (
    "SELECT (SELECT count(*) FROM market_bar_observations), (SELECT count(*) FROM market_bar_settlement), "
    "(SELECT count(*) FROM market_bar_settlement_events)"
)


def setUpModule() -> None:
    if not PORT:
        raise unittest.SkipTest("disposable PostgreSQL cluster not provided (run scripts/f1/run_disposable_migration_012.py)")
    if int(PORT) in (5432, 55432):
        raise RuntimeError("refusing to run against a non-disposable port")
    for var in ("NIFTY_OPS_DSN", "DB_PASSWORD", "PAPER_L11_TEST_DSN"):
        if os.environ.get(var):
            raise RuntimeError(f"{var} must not be set for disposable validation")


def at(h: int, m: int, s: int = 0) -> datetime:
    return DAY.replace(hour=h, minute=m, second=s)


def psql(*, file: Path | None = None, sql: str | None = None, user: str = "postgres", db: str = DB):
    args = [str(PG_BIN / "psql"), "-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1", "-p", PORT, "-U", user, "-d", db]
    args += ["-f", str(file)] if file else ["-c", sql]
    return subprocess.run(args, capture_output=True, text=True, timeout=120)


def connect(user: str = "postgres", db: str = DB, autocommit: bool = True):
    import psycopg

    return psycopg.connect(host="127.0.0.1", port=int(PORT), user=user, dbname=db, autocommit=autocommit)


def reset_database() -> None:
    with connect(db="postgres") as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {DB}")
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'nifty_collector'").fetchone():
            conn.execute("CREATE ROLE nifty_collector LOGIN")
    out = psql(file=BOOTSTRAP)
    assert out.returncode == 0, out.stderr


A = ("25600.10", "25610.00", "25595.50", "25605.25")
C = ("25601.00", "25611.00", "25596.00", "25604.00")
MINUTES = [at(10, m) for m in range(5)]


def seed_existing_data() -> None:
    with connect(user="nifty_collector") as conn:
        conn.execute("INSERT INTO instruments (symbol, exchange, instrument_type) VALUES ('NIFTY', 'NSE', 'INDEX')")
        rows = [("1m", t, "kite_websocket") for t in MINUTES] + [("5m", at(10, 0), "kite_historical"),
                                                               ("5m", at(9, 15), "kite_historical")]
        for tf, t, source in rows:
            conn.execute(
                "INSERT INTO market_bars (symbol, timeframe, bar_time, open, high, low, close, volume, volume_status, "
                "source, is_complete) VALUES ('NIFTY', %s, %s, %s, %s, %s, %s, 0, 'UNAVAILABLE', %s, TRUE)",
                (tf, t, *A, source),
            )


def checksum() -> tuple:
    with connect() as conn:
        return tuple(conn.execute(
            f"SELECT count(*), md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM {table} t"
        ).fetchone() for table in ("instruments", "market_bars"))


def relations() -> set[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND (relname LIKE 'market^_bar^_%' ESCAPE '^' "
            "OR relname = 'market_bars_canonical')"
        ).fetchall()
    return {r[0] for r in rows}


def versions(bar_time: datetime) -> list[tuple]:
    with connect() as conn:
        return [(r[0], str(r[1]), r[2], r[3]) for r in conn.execute(
            "SELECT version, close, reason, supersedes_version FROM market_bar_canonical_versions "
            "WHERE timeframe = '1m' AND bar_time = %s ORDER BY version", (bar_time,))]


class _Fetcher:
    def __init__(self) -> None:
        from src.settlement.lifecycle import Ohlc

        self.truth = {"1m": {t: Ohlc(*A) for t in MINUTES}, "5m": {at(10, 0): Ohlc(*A), at(9, 15): Ohlc(*A)}}
        self.raise_exc = None

    def fetch(self, symbol, timeframe, start, end):
        if self.raise_exc is not None:
            raise self.raise_exc
        return {t: o for t, o in self.truth[timeframe].items() if start <= t < end}


class Migration012DisposableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        reset_database()
        seed_existing_data()
        cls.before = checksum()

    def _apply(self, path: Path = MIGRATION, user: str = "postgres"):
        return psql(file=path, user=user)

    def test_01_upgrade_existing_schema(self) -> None:
        from src.settlement.pg import NOT_DEPLOYED, PostgresSettlementInputProvider, PostgresSettlementStore, \
            SettlementSchemaMissing

        provider = PostgresSettlementInputProvider(lambda: connect(user="nifty_collector"))
        self.assertIsNone(provider.assess_inputs("1m", MINUTES[-1], 5))
        self.assertEqual(provider.detail, NOT_DEPLOYED)
        with connect(user="nifty_collector", autocommit=False) as conn, self.assertRaises(SettlementSchemaMissing):
            PostgresSettlementStore(conn).require_schema()
        early_013 = self._apply(MIGRATION_013)
        self.assertNotEqual(early_013.returncode, 0)
        self.assertIn("apply 012 first", early_013.stderr)

        refused = self._apply(user="nifty_collector")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("expected postgres", refused.stderr)
        out = self._apply()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(relations() >= {"market_bar_observations", "market_bar_settlement",
                                         "market_bar_settlement_events", "market_bar_observations_bar_idx",
                                         "market_bar_settlement_evaluated_idx",
                                         "market_bar_settlement_events_bar_idx"}, True)
        with connect() as conn:
            triggers = {r[0] for r in conn.execute(
                "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgrelid::regclass::text LIKE 'market^_bar^_%' ESCAPE '^'")}
            grants = set(conn.execute(
                "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
                "WHERE grantee = 'nifty_collector' AND table_name LIKE 'market^_bar^_%' ESCAPE '^'").fetchall())
        self.assertEqual(triggers, {"market_bar_observations_append_only", "market_bar_observations_no_truncate",
                                    "market_bar_settlement_events_append_only",
                                    "market_bar_settlement_events_no_truncate"})
        self.assertEqual(grants, {("market_bar_observations", "SELECT"), ("market_bar_observations", "INSERT"),
                                  ("market_bar_settlement_events", "SELECT"),
                                  ("market_bar_settlement_events", "INSERT"),
                                  ("market_bar_settlement", "SELECT"), ("market_bar_settlement", "INSERT"),
                                  ("market_bar_settlement", "UPDATE")})
        self.assertEqual(checksum(), self.before)
        again = self._apply()
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already exist", again.stderr)
        self.assertEqual(checksum(), self.before)

    def test_02_constraints(self) -> None:
        import psycopg

        ins = ("INSERT INTO market_bar_observations (symbol, timeframe, bar_time, observed_at, source, "
               "observation_kind, open, high, low, close, volume, failure_reason) "
               "VALUES (%s, %s, %s, now(), 'x', %s, %s, %s, %s, %s, %s, %s)")
        bad = [
            ("NIFTY", "1m", at(10, 0), "bogus", 1, 2, 1, 2, 0, None),
            ("NIFTY", "1m", at(10, 0), "historical", 1, 1, 2, 1, 0, None),
            ("NIFTY", "1m", at(10, 0), "fetch_failure", 1, 2, 1, 2, 0, "x"),
            ("NIFTY", "1m", at(10, 0), "historical", None, None, None, None, None, None),
            ("NIFTY", "15m", at(10, 0), "historical", 1, 2, 1, 2, 0, None),
            ("NIFTY", "1m", at(10, 0), "historical", 1, 2, 1, 2, -1, None),
            ("BANKNIFTY", "1m", at(10, 0), "historical", 1, 2, 1, 2, 0, None),
        ]
        with connect(user="nifty_collector") as conn:
            for row in bad:
                with self.assertRaises((psycopg.errors.CheckViolation, psycopg.errors.ForeignKeyViolation), msg=row):
                    conn.execute(ins, row)
            with self.assertRaises(psycopg.errors.CheckViolation):
                conn.execute(
                    "INSERT INTO market_bar_settlement (symbol, timeframe, bar_time, state, policy_fingerprint, "
                    "evaluated_at) VALUES ('NIFTY', '1m', %s, 'SETTLED', 'fp', now())", (at(10, 0),))

    def test_03_append_only_and_privileges(self) -> None:
        import psycopg

        with connect(user="nifty_collector") as conn:
            conn.execute(
                "INSERT INTO market_bar_observations (symbol, timeframe, bar_time, observed_at, source, "
                "observation_kind, failure_reason) VALUES ('NIFTY', '1m', %s, %s, 'probe', 'fetch_failure', 'probe')",
                (at(9, 15), at(9, 30)))
            conn.execute(
                "INSERT INTO market_bar_settlement_events (symbol, timeframe, bar_time, new_state, policy_fingerprint, "
                "evaluated_at) VALUES ('NIFTY', '1m', %s, 'SETTLEMENT_PENDING', 'fp', now())", (at(9, 15),))
            for stmt in ("UPDATE market_bar_observations SET source = 'x'", "DELETE FROM market_bar_observations",
                         "TRUNCATE market_bar_observations", "DELETE FROM market_bar_settlement",
                         "CREATE TABLE should_not_exist (id int)"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege, msg=stmt):
                    conn.execute(stmt)
        with connect() as conn:
            for stmt in ("UPDATE market_bar_observations SET source = 'x'", "DELETE FROM market_bar_observations",
                         "TRUNCATE market_bar_observations", "UPDATE market_bar_settlement_events SET reason = 'x'",
                         "DELETE FROM market_bar_settlement_events", "TRUNCATE market_bar_settlement_events"):
                with self.assertRaises(psycopg.errors.RaiseException, msg=stmt):
                    conn.execute(stmt)
            self.assertEqual(conn.execute("SELECT count(*) FROM market_bar_observations").fetchone()[0], 1)

    def test_04_worker_integration_with_012_only(self) -> None:
        """012 without 013: verification works, but qualification fails closed (no canonical versions)."""
        from src.settlement.canonical import CANONICAL_NOT_DEPLOYED
        from src.settlement.lifecycle import Ohlc
        from src.settlement.pg import PostgresSettlementInputProvider, PostgresSettlementStore
        from src.settlement.reconciliation import SettlementReconciler
        from src.settlement.verifier import SettlementFetchFatal

        clock_t = [at(10, 7, 10)]
        fetcher = _Fetcher()
        conn = connect(user="nifty_collector", autocommit=False)
        rival = connect(user="nifty_collector", autocommit=False)
        try:
            store = PostgresSettlementStore(conn)
            store.require_schema()
            self.assertFalse(store.canonical_enabled)
            self.assertTrue(store.try_lock())
            self.assertFalse(PostgresSettlementStore(rival).try_lock())
            rec = SettlementReconciler(store=store, fetcher=fetcher, clock=lambda: clock_t[0])
            self.assertEqual(rec.run_cycle().states, {"SETTLEMENT_PENDING": 7})
            clock_t[0] = at(10, 8, 20)
            self.assertEqual(rec.run_cycle().states, {"SETTLED": 7})

            restarted = SettlementReconciler(store=PostgresSettlementStore(rival), fetcher=fetcher,
                                             clock=lambda: clock_t[0])
            clock_t[0] = at(10, 9, 30)
            self.assertEqual(restarted.run_cycle().changed, 0)

            provider = PostgresSettlementInputProvider(lambda: connect(user="nifty_collector"))
            self.assertEqual([s.state for s in provider.assess_inputs("1m", MINUTES[-1], 5)],
                             ["CANONICAL_UNRESOLVED"] * 5)
            self.assertEqual(provider.detail, CANONICAL_NOT_DEPLOYED)
            self.assertEqual(provider.assess_inputs("1m", at(10, 5), 5)[0].state, "MISSING")
            self.assertEqual(set(provider.bar_states("1m", MINUTES[0], MINUTES[-1]).values()), {"SETTLED"})
            self.assertIsNotNone(provider.stamp())

            fetcher.truth["1m"][MINUTES[-1]] = Ohlc(*C)
            clock_t[0] = at(15, 50)
            rec.run_cycle(recheck_settled=True)
            self.assertEqual(provider.assess_inputs("1m", MINUTES[-1], 5)[0].state, "CORRECTED")
            self.assertEqual(provider.bar_states("1m", MINUTES[-1], MINUTES[-1])[MINUTES[-1]], "CORRECTED")
            clock_t[0] = at(15, 51, 10)
            rec.run_cycle()
            self.assertEqual(provider.assess_inputs("1m", MINUTES[-1], 5)[0].state, "CANONICAL_UNRESOLVED")
            self.assertEqual(provider.bar_states("1m", MINUTES[-1], MINUTES[-1])[MINUTES[-1]], "SUPERSEDED")

            fetcher.raise_exc = SettlementFetchFatal("expired")
            for minute in MINUTES[:2]:
                fetcher.truth["1m"][minute] = Ohlc(*C)
            clock_t[0] = at(15, 53)
            with self.assertRaises(SettlementFetchFatal):
                rec.run_cycle(recheck_settled=True)
        finally:
            conn.close()
            rival.close()

        with connect() as check:
            hist = check.execute(
                "SELECT close FROM market_bar_observations WHERE timeframe = '1m' AND bar_time = %s "
                "AND observation_kind = 'historical' ORDER BY observed_at", (MINUTES[-1],)).fetchall()
            self.assertEqual([str(r[0]) for r in hist], ["25605.250000", "25605.250000", "25604.000000",
                                                         "25604.000000"])
            row = check.execute(
                "SELECT state, correction_count, settled_close FROM market_bar_settlement "
                "WHERE timeframe = '1m' AND bar_time = %s", (MINUTES[-1],)).fetchone()
            self.assertEqual((row[0], row[1], str(row[2])), ("SETTLED", 1, "25604.000000"))
            events = [r[0] for r in check.execute(
                "SELECT new_state FROM market_bar_settlement_events WHERE timeframe = '1m' AND bar_time = %s "
                "ORDER BY event_id", (MINUTES[-1],))]
            self.assertEqual(events, ["SETTLEMENT_PENDING", "SETTLED", "CORRECTED", "SETTLED"])
            failures = check.execute(
                "SELECT count(*) FROM market_bar_observations WHERE observation_kind = 'fetch_failure' "
                "AND failure_reason LIKE 'fetch_error:SettlementFetchFatal%'").fetchone()[0]
            self.assertGreaterEqual(failures, 1)
        self.assertEqual(checksum(), self.before, "worker must never write market_bars or instruments")

    def test_05_migration_013_canonical_versions(self) -> None:
        import psycopg

        from src.settlement.lifecycle import Ohlc
        from src.settlement.pg import PostgresSettlementInputProvider, PostgresSettlementStore
        from src.settlement.reconciliation import SettlementReconciler

        settlement_hash = (
            "SELECT md5(string_agg((t.symbol, t.timeframe, t.bar_time, t.state, t.settled_close, t.correction_count, "
            "t.evaluated_at)::text, '|' ORDER BY t.timeframe, t.bar_time)) FROM market_bar_settlement t")
        with connect() as conn:
            settlement_before = conn.execute(settlement_hash).fetchone()[0]
            counts_before = conn.execute(SETTLEMENT_COUNTS).fetchone()
        refused = self._apply(MIGRATION_013, user="nifty_collector")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("expected postgres", refused.stderr)
        out = self._apply(MIGRATION_013)
        self.assertEqual(out.returncode, 0, out.stderr)
        again = self._apply(MIGRATION_013)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already exist", again.stderr)
        self.assertLessEqual({"market_bar_canonical_versions", "market_bars_canonical"}, relations())
        with connect() as conn:
            self.assertEqual(conn.execute(SETTLEMENT_COUNTS).fetchone(), counts_before)
            self.assertEqual(conn.execute(settlement_hash).fetchone()[0], settlement_before)
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM market_bar_settlement WHERE canonical_version IS NOT NULL").fetchone()[0], 0)
            grants = set(conn.execute(
                "SELECT table_name, privilege_type FROM information_schema.role_table_grants WHERE grantee = "
                "'nifty_collector' AND table_name IN ('market_bar_canonical_versions', 'market_bars_canonical')"))
            triggers = {r[0] for r in conn.execute(
                "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal "
                "AND tgrelid = 'public.market_bar_canonical_versions'::regclass")}
        self.assertEqual(grants, {("market_bar_canonical_versions", "SELECT"),
                                  ("market_bar_canonical_versions", "INSERT"), ("market_bars_canonical", "SELECT")})
        self.assertEqual(triggers, {"market_bar_canonical_versions_append_only",
                                    "market_bar_canonical_versions_no_truncate"})
        self.assertEqual(checksum(), self.before)

        provider = PostgresSettlementInputProvider(lambda: connect(user="nifty_collector"))
        self.assertEqual([s.state for s in provider.assess_inputs("1m", MINUTES[-1], 5)],
                         ["CANONICAL_UNRESOLVED"] * 5)  # settled by 012 but no version yet: fail closed

        clock_t = [at(15, 55)]
        fetcher = _Fetcher()
        fetcher.truth["1m"][MINUTES[-1]] = Ohlc(*C)
        conn = connect(user="nifty_collector", autocommit=False)
        try:
            store = PostgresSettlementStore(conn)
            store.require_schema()
            self.assertTrue(store.canonical_enabled)
            self.assertTrue(store.try_lock())
            rec = SettlementReconciler(store=store, fetcher=fetcher, clock=lambda: clock_t[0])
            rec.run_cycle()
            self.assertEqual(versions(MINUTES[-1]), [(1, "25604.000000", "initial_settlement", None)])
            self.assertEqual(versions(MINUTES[0]), [(1, "25605.250000", "initial_settlement", None)])
            statuses = provider.assess_inputs("1m", MINUTES[-1], 5)
            self.assertEqual([s.state for s in statuses], ["SETTLED"] * 5)
            self.assertEqual([s.raw_matches for s in statuses], [False, True, True, True, True])
            self.assertEqual(statuses[0].canonical, Ohlc(*C))
            info = provider.bar_settlement("1m", MINUTES[-1], MINUTES[-1])[MINUTES[-1]]
            self.assertEqual((info.state, info.canonical_version, info.canonical), ("SUPERSEDED", 1, Ohlc(*C)))
            with connect(user="nifty_collector") as reader:
                row = reader.execute(
                    "SELECT canonical_status, raw_matches_canonical, canonical_close FROM market_bars_canonical "
                    "WHERE timeframe = '1m' AND bar_time = %s", (MINUTES[-1],)).fetchone()
            self.assertEqual((row[0], row[1], str(row[2])), ("CANONICAL", False, "25604.000000"))

            clock_t[0] = at(15, 56)
            self.assertEqual(rec.run_cycle().changed, 0)
            self.assertEqual(len(versions(MINUTES[-1])), 1)

            fetcher.truth["1m"][MINUTES[-1]] = Ohlc(*A)
            clock_t[0] = at(15, 58)
            rec.run_cycle(recheck_settled=True)
            self.assertEqual(provider.assess_inputs("1m", MINUTES[-1], 5)[0].state, "CORRECTED")
            self.assertEqual(len(versions(MINUTES[-1])), 1)
            clock_t[0] = at(15, 59, 10)
            rec.run_cycle()
            self.assertEqual(versions(MINUTES[-1]), [(1, "25604.000000", "initial_settlement", None),
                                                     (2, "25605.250000", "late_correction", 1)])
            latest = provider.assess_inputs("1m", MINUTES[-1], 5)[0]
            self.assertEqual((latest.state, latest.canonical_version, latest.raw_matches), ("SETTLED", 2, True))
        finally:
            conn.close()

        with connect() as conn:
            for stmt in ("UPDATE market_bar_canonical_versions SET close = 1",
                         "DELETE FROM market_bar_canonical_versions",
                         "TRUNCATE market_bar_canonical_versions CASCADE"):
                with self.assertRaises(psycopg.errors.RaiseException, msg=stmt):
                    conn.execute(stmt)
            with self.assertRaises(psycopg.errors.FeatureNotSupported):
                conn.execute("TRUNCATE market_bar_canonical_versions")
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                conn.execute("UPDATE market_bar_settlement SET canonical_version = 9 WHERE timeframe = '1m' "
                             "AND bar_time = %s", (MINUTES[-1],))
            with self.assertRaises(psycopg.errors.CheckViolation):
                conn.execute(
                    "INSERT INTO market_bar_canonical_versions (symbol, timeframe, bar_time, version, open, high, low, "
                    "close, volume, basis, reason, supersedes_version, qualifying_observations, policy_fingerprint, "
                    "accepted_at) VALUES ('NIFTY', '1m', %s, 3, 1, 2, 1, 2, 0, 'settled_historical', "
                    "'initial_settlement', NULL, 2, 'fp', now())", (MINUTES[-1],))
        with connect(user="nifty_collector") as conn:
            for stmt in ("UPDATE market_bar_canonical_versions SET close = 1",
                         "DELETE FROM market_bar_canonical_versions"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege, msg=stmt):
                    conn.execute(stmt)
        self.assertEqual(checksum(), self.before)

    def test_06_worker_hardening_incomplete_cycle_reconnect_and_lock(self) -> None:
        from src.settlement.lifecycle import Ohlc
        from src.settlement.pg import PostgresSettlementStore, SettlementLockLost
        from src.settlement.reconciliation import SettlementReconciler

        with connect() as conn:
            counts_before = conn.execute(SETTLEMENT_COUNTS).fetchone()
            versions_before = conn.execute("SELECT count(*) FROM market_bar_canonical_versions").fetchone()[0]
        fetcher = _Fetcher()
        fetcher.truth["1m"][MINUTES[1]] = Ohlc(*C)
        conn = connect(user="nifty_collector", autocommit=False)
        store = PostgresSettlementStore(conn, connect_fn=lambda: connect(user="nifty_collector", autocommit=False))
        try:
            store.require_schema()
            self.assertTrue(store.try_lock())
            rec = SettlementReconciler(store=store, fetcher=fetcher, clock=lambda: at(16, 0))

            def boom(*args, **kwargs):
                raise RuntimeError("simulated failure after observations were written")

            original = store._append_canonical
            store._append_canonical = boom
            with self.assertRaises(RuntimeError):
                rec.run_cycle(recheck_settled=True)
            store._append_canonical = original
            with connect() as check:
                self.assertEqual(check.execute(SETTLEMENT_COUNTS).fetchone(), counts_before,
                                 "an incomplete cycle must leave no observation, settlement or event behind")
                self.assertEqual(check.execute("SELECT count(*) FROM market_bar_canonical_versions").fetchone()[0],
                                 versions_before)

            self.assertFalse(store.recover())
            store._conn.close()
            self.assertTrue(store.connection_broken())
            self.assertTrue(store.recover())
            with connect(user="nifty_collector", autocommit=False) as rival:
                self.assertFalse(PostgresSettlementStore(rival).try_lock())
            store._conn.close()
            rival = connect(user="nifty_collector", autocommit=False)
            try:
                for _ in range(50):
                    if PostgresSettlementStore(rival).try_lock():
                        break
                else:
                    self.fail("lock was not released when the worker session closed")
                with self.assertRaises(SettlementLockLost):
                    store.recover()
            finally:
                rival.close()
        finally:
            store.close()
        self.assertEqual(checksum(), self.before)

    def test_07_rollback_backup_restore_and_reapply(self) -> None:
        from src.settlement.canonical import CANONICAL_NOT_DEPLOYED
        from src.settlement.pg import NOT_DEPLOYED, PostgresSettlementInputProvider, PostgresSettlementStore
        from src.settlement.reconciliation import SettlementReconciler

        with connect() as conn:
            counts = conn.execute(SETTLEMENT_COUNTS).fetchone()
            version_rows = conn.execute("SELECT count(*) FROM market_bar_canonical_versions").fetchone()[0]
        self.assertTrue(all(counts) and version_rows)
        provider = PostgresSettlementInputProvider(lambda: connect(user="nifty_collector"))
        with tempfile.TemporaryDirectory() as tmp:
            dump_013 = Path(tmp) / "canonical_013.dump"
            dump_012 = Path(tmp) / "settlement_012.dump"
            out = subprocess.run(
                [str(PG_BIN / "pg_dump"), "-h", "127.0.0.1", "-p", PORT, "-U", "postgres", "-d", DB, "-Fc",
                 "-t", "public.market_bar_canonical_versions", "-f", str(dump_013)],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(out.returncode, 0, out.stderr)

            blocked = self._apply(ROLLBACK)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("migration 013 is applied", blocked.stderr)
            self.assertNotEqual(self._apply(ROLLBACK_013, user="nifty_collector").returncode, 0)
            out = self._apply(ROLLBACK_013)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotIn("market_bar_canonical_versions", relations())
            self.assertNotIn("market_bars_canonical", relations())
            with connect() as conn:
                self.assertEqual(conn.execute(SETTLEMENT_COUNTS).fetchone(), counts)
            self.assertEqual([s.state for s in provider.assess_inputs("1m", MINUTES[-1], 5)],
                             ["CANONICAL_UNRESOLVED"] * 5)
            self.assertEqual(provider.detail, CANONICAL_NOT_DEPLOYED)

            out = subprocess.run(
                [str(PG_BIN / "pg_dump"), "-h", "127.0.0.1", "-p", PORT, "-U", "postgres", "-d", DB, "-Fc",
                 "-t", "public.market_bar_observations", "-t", "public.market_bar_settlement",
                 "-t", "public.market_bar_settlement_events", "-f", str(dump_012)],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotEqual(self._apply(ROLLBACK, user="nifty_collector").returncode, 0)
            out = self._apply(ROLLBACK)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(relations(), set())
            self.assertEqual(checksum(), self.before)
            self.assertIsNone(provider.assess_inputs("1m", MINUTES[-1], 5))
            self.assertEqual(provider.detail, NOT_DEPLOYED)

            for path in (MIGRATION, MIGRATION_013):
                out = self._apply(path)
                self.assertEqual(out.returncode, 0, out.stderr)
            for dump in (dump_012, dump_013):
                out = subprocess.run(
                    [str(PG_BIN / "pg_restore"), "-h", "127.0.0.1", "-p", PORT, "-U", "postgres", "-d", DB,
                     "--data-only", "--disable-triggers", str(dump)],
                    capture_output=True, text=True, timeout=120)
                self.assertEqual(out.returncode, 0, out.stderr)
        with connect() as conn:
            self.assertEqual(conn.execute(SETTLEMENT_COUNTS).fetchone(), counts)
            self.assertEqual(conn.execute("SELECT count(*) FROM market_bar_canonical_versions").fetchone()[0],
                             version_rows)
        self.assertEqual(provider.assess_inputs("1m", MINUTES[-1], 5)[0].state, "CANONICAL_UNRESOLVED")
        with connect(user="nifty_collector", autocommit=False) as conn:
            store = PostgresSettlementStore(conn)
            store.require_schema()
            SettlementReconciler(store=store, fetcher=_Fetcher(), clock=lambda: at(16, 5)).run_cycle()
        repaired = provider.assess_inputs("1m", MINUTES[-1], 5)
        self.assertEqual([s.state for s in repaired], ["SETTLED"] * 5)
        self.assertEqual(repaired[0].canonical_version, 2)
        with connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM market_bar_canonical_versions").fetchone()[0],
                             version_rows, "pointer repair must not create duplicate versions")
        self.assertEqual(checksum(), self.before)

    def test_08_fresh_install(self) -> None:
        from src.settlement.pg import PostgresSettlementStore
        from src.settlement.reconciliation import SettlementReconciler

        reset_database()
        for path in (MIGRATION, MIGRATION_013):
            out = self._apply(path)
            self.assertEqual(out.returncode, 0, out.stderr)
        self.assertLessEqual({"market_bar_observations", "market_bar_settlement", "market_bar_settlement_events",
                              "market_bar_canonical_versions", "market_bars_canonical"}, relations())
        with connect(user="nifty_collector", autocommit=False) as conn:
            store = PostgresSettlementStore(conn)
            store.require_schema()
            self.assertTrue(store.canonical_enabled)
            rec = SettlementReconciler(store=store, fetcher=_Fetcher(), clock=lambda: at(10, 10))
            self.assertEqual(rec.run_cycle().candidates, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
