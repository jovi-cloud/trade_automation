-- =============================================================================
-- M16.4.8 / M16.4.9 — nifty_market_ops bootstrap (PROPOSED — DO NOT APPLY WITHOUT APPROVAL)
-- =============================================================================
-- Target database : nifty_market_ops
-- Run as          : postgres (database / object owner)
-- Schema          : public
-- Collector role  : nifty_collector  (must already exist; CONNECT already granted)
--
-- Scope: minimum collector persistence schema only.
--   - public.instruments
--   - public.market_bars  (includes volume_status + CHECKs from schema.sql)
--   - public.idx_market_bars_time
-- Compatible with: src/database/bars.py (PostgresMarketDataRepository)
--
-- NOT included: desk/paper/options tables; migrations 002–010.
-- Does not read secrets. Does not touch trading_desk or paper_test.
--
-- How to apply (owner, later):
--   1. Connect as postgres to 127.0.0.1:5432 database nifty_market_ops
--   2. Review this file
--   3. Execute in a single session
--   4. Run verification queries (section E)
--   5. Run negative-permission tests as nifty_collector (section F) in a separate session
-- =============================================================================

BEGIN;

-- Transaction-local search_path: pg_catalog first (system objects), then public.
SET LOCAL search_path TO pg_catalog, public;

-- -----------------------------------------------------------------------------
-- A. Preconditions (fail closed if unexpected objects already exist)
-- -----------------------------------------------------------------------------
DO $precheck$
DECLARE
    collector pg_roles%ROWTYPE;
BEGIN
    IF current_database() <> 'nifty_market_ops' THEN
        RAISE EXCEPTION
            'bootstrap refused: connected database is %, expected nifty_market_ops',
            current_database();
    END IF;

    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION
            'bootstrap refused: current_user is %, expected postgres',
            current_user;
    END IF;

    IF to_regclass('public.instruments') IS NOT NULL
       OR to_regclass('public.market_bars') IS NOT NULL THEN
        RAISE EXCEPTION
            'bootstrap refused: public.instruments and/or public.market_bars already exist';
    END IF;

    IF to_regclass('public.idx_market_bars_time') IS NOT NULL THEN
        RAISE EXCEPTION
            'bootstrap refused: public.idx_market_bars_time already exists';
    END IF;

    SELECT * INTO collector
    FROM pg_roles
    WHERE rolname = 'nifty_collector';

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'bootstrap refused: role nifty_collector does not exist';
    END IF;

    IF NOT collector.rolcanlogin THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must have LOGIN';
    END IF;

    IF collector.rolsuper THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must not be SUPERUSER';
    END IF;

    IF collector.rolcreatedb THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must not have CREATEDB';
    END IF;

    IF collector.rolcreaterole THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must not have CREATEROLE';
    END IF;

    IF collector.rolreplication THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must not have REPLICATION';
    END IF;

    IF collector.rolbypassrls THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must not have BYPASSRLS';
    END IF;

    -- Fail closed on any role membership that could inherit or grant privileges.
    -- pg_auth_members.member  = role that receives privileges of roleid
    -- pg_auth_members.roleid  = role whose privileges are inherited
    -- Both directions:
    --   member = nifty_collector  → collector inherits from another role
    --   roleid = nifty_collector  → another role inherits from collector
    -- Either path breaks least-privilege isolation for a dedicated collector login.
    IF EXISTS (
        SELECT 1
        FROM pg_auth_members m
        JOIN pg_roles r_member ON r_member.oid = m.member
        JOIN pg_roles r_granted ON r_granted.oid = m.roleid
        WHERE r_member.rolname = 'nifty_collector'
           OR r_granted.rolname = 'nifty_collector'
    ) THEN
        RAISE EXCEPTION
            'bootstrap refused: nifty_collector must have no pg_auth_members '
            'rows (no inherited roles and must not be granted to other roles)';
    END IF;
END
$precheck$;

-- -----------------------------------------------------------------------------
-- B. DDL — column/constraint definitions from src/database/schema.sql
--    (instruments + market_bars only; objects schema-qualified as public.*)
-- -----------------------------------------------------------------------------

CREATE TABLE public.instruments (
    symbol VARCHAR(30) PRIMARY KEY,
    exchange VARCHAR(10) NOT NULL DEFAULT 'NSE',
    instrument_type VARCHAR(20) NOT NULL DEFAULT 'EQUITY',
    is_fno BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.market_bars (
    symbol VARCHAR(30) NOT NULL REFERENCES public.instruments(symbol),
    timeframe VARCHAR(10) NOT NULL,
    bar_time TIMESTAMPTZ NOT NULL,
    open NUMERIC(18,6) NOT NULL,
    high NUMERIC(18,6) NOT NULL,
    low NUMERIC(18,6) NOT NULL,
    close NUMERIC(18,6) NOT NULL,
    volume BIGINT NOT NULL,
    volume_status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE',
    source VARCHAR(50),
    is_complete BOOLEAN NOT NULL DEFAULT TRUE,

    PRIMARY KEY (symbol, timeframe, bar_time),

    CHECK (high >= low),
    CHECK (volume >= 0),
    CONSTRAINT market_bars_volume_status_check
        CHECK (volume_status IN ('AVAILABLE', 'UNAVAILABLE')),
    CONSTRAINT market_bars_unavailable_volume_zero_check
        CHECK (volume_status = 'AVAILABLE' OR volume = 0)
);

CREATE INDEX idx_market_bars_time
ON public.market_bars (bar_time);

-- Explicit ownership (no-op if already postgres; documents intent)
ALTER TABLE public.instruments OWNER TO postgres;
ALTER TABLE public.market_bars OWNER TO postgres;
ALTER INDEX public.idx_market_bars_time OWNER TO postgres;

-- -----------------------------------------------------------------------------
-- C. PUBLIC hardening (dedicated ops DB — safe and recommended)
-- -----------------------------------------------------------------------------
-- Remove broad PUBLIC rights so only explicit grants apply.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON TABLE public.instruments FROM PUBLIC;
REVOKE ALL ON TABLE public.market_bars FROM PUBLIC;

-- postgres retains full control as owner; reaffirm schema usage for owner role.
GRANT USAGE, CREATE ON SCHEMA public TO postgres;

-- -----------------------------------------------------------------------------
-- D. Least-privilege grants for nifty_collector
-- -----------------------------------------------------------------------------
-- CONNECT is expected to already exist; GRANT is idempotent.
GRANT CONNECT ON DATABASE nifty_market_ops TO nifty_collector;

GRANT USAGE ON SCHEMA public TO nifty_collector;

GRANT SELECT, INSERT, UPDATE ON TABLE public.instruments TO nifty_collector;
GRANT SELECT, INSERT, UPDATE ON TABLE public.market_bars TO nifty_collector;

-- Explicit denials of dangerous rights (belt-and-braces; not a substitute for no GRANT)
REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.instruments FROM nifty_collector;
REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.market_bars FROM nifty_collector;
REVOKE CREATE ON SCHEMA public FROM nifty_collector;

COMMIT;

-- =============================================================================
-- E. Verification queries (run as postgres on nifty_market_ops after apply)
-- =============================================================================
-- Expected: two tables, owner postgres; index present; CHECKs named as above;
-- nifty_collector LOGIN, not elevated; USAGE + SELECT/INSERT/UPDATE only;
-- no CREATE on public; no DELETE/TRUNCATE/REFERENCES/TRIGGER on either table.

-- E1. Tables / index ownership
-- SELECT c.relname AS object_name,
--        c.relkind,
--        pg_get_userbyid(c.relowner) AS owner
-- FROM pg_class c
-- JOIN pg_namespace n ON n.oid = c.relnamespace
-- WHERE n.nspname = 'public'
--   AND c.relname IN ('instruments', 'market_bars', 'idx_market_bars_time')
-- ORDER BY c.relname;

-- E2. Columns (structure)
-- SELECT table_name, column_name, data_type, is_nullable, column_default
-- FROM information_schema.columns
-- WHERE table_schema = 'public'
--   AND table_name IN ('instruments', 'market_bars')
-- ORDER BY table_name, ordinal_position;

-- E3. Constraints
-- SELECT conrelid::regclass AS table_name, conname, contype, pg_get_constraintdef(oid) AS definition
-- FROM pg_constraint
-- WHERE conrelid IN ('public.instruments'::regclass, 'public.market_bars'::regclass)
-- ORDER BY table_name::text, conname;

-- E4. Indexes
-- SELECT tablename, indexname, indexdef
-- FROM pg_indexes
-- WHERE schemaname = 'public'
--   AND tablename IN ('instruments', 'market_bars')
-- ORDER BY tablename, indexname;

-- E5. Role attributes for nifty_collector
-- SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls
-- FROM pg_roles
-- WHERE rolname = 'nifty_collector';
-- Expected: LOGIN true; SUPERUSER/CREATEDB/CREATEROLE/REPLICATION/BYPASSRLS all false.

-- E6. Direct table grants to nifty_collector
-- SELECT table_schema, table_name, privilege_type, is_grantable
-- FROM information_schema.role_table_grants
-- WHERE grantee = 'nifty_collector'
--   AND table_schema = 'public'
--   AND table_name IN ('instruments', 'market_bars')
-- ORDER BY table_name, privilege_type;

-- E7. Effective table privileges (includes PUBLIC + role inheritance)
-- SELECT t.tablename,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'SELECT') AS sel,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'INSERT') AS ins,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'UPDATE') AS upd,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'DELETE') AS del,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'TRUNCATE') AS trunc,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'REFERENCES') AS refs,
--        has_table_privilege('nifty_collector', format('public.%I', t.tablename), 'TRIGGER') AS trig
-- FROM (VALUES ('instruments'), ('market_bars')) AS t(tablename)
-- ORDER BY t.tablename;
-- Expected: sel/ins/upd true; del/trunc/refs/trig false.

-- E8. PUBLIC effective table privileges (should be false after hardening)
-- SELECT t.tablename,
--        has_table_privilege('public', format('public.%I', t.tablename), 'SELECT') AS pub_sel,
--        has_table_privilege('public', format('public.%I', t.tablename), 'INSERT') AS pub_ins,
--        has_table_privilege('public', format('public.%I', t.tablename), 'UPDATE') AS pub_upd,
--        has_table_privilege('public', format('public.%I', t.tablename), 'DELETE') AS pub_del
-- FROM (VALUES ('instruments'), ('market_bars')) AS t(tablename)
-- ORDER BY t.tablename;

-- E9. Schema privileges (USAGE yes, CREATE no for collector)
-- SELECT has_schema_privilege('nifty_collector', 'public', 'USAGE') AS has_usage,
--        has_schema_privilege('nifty_collector', 'public', 'CREATE') AS has_create,
--        has_schema_privilege('public', 'public', 'USAGE') AS public_usage,
--        has_schema_privilege('public', 'public', 'CREATE') AS public_create;

-- E10. Database CONNECT
-- SELECT has_database_privilege('nifty_collector', 'nifty_market_ops', 'CONNECT') AS has_connect;

-- E11. Role membership (inheritance paths that could elevate rights)
-- SELECT r.rolname AS member,
--        g.rolname AS member_of,
--        m.admin_option
-- FROM pg_auth_members m
-- JOIN pg_roles r ON r.oid = m.member
-- JOIN pg_roles g ON g.oid = m.roleid
-- WHERE r.rolname = 'nifty_collector'
--    OR g.rolname = 'nifty_collector'
-- ORDER BY member, member_of;
-- Expected for a dedicated collector: typically zero rows (no inherited elevating roles).

-- =============================================================================
-- F. Negative-permission test plan (separate session as nifty_collector)
-- =============================================================================
-- Connect as nifty_collector to nifty_market_ops (password private; not in this file).
-- Each statement below must FAIL (permission denied / insufficient privilege).
--
-- F1. Must FAIL — no CREATE on schema:
--   CREATE TABLE public.nifty_collector_should_not_create (id int);
--
-- F2. Must FAIL — no DELETE:
--   DELETE FROM public.instruments;
--   DELETE FROM public.market_bars;
--
-- F3. Must FAIL — no TRUNCATE:
--   TRUNCATE public.market_bars;
--
-- F4. Must FAIL — no DDL:
--   ALTER TABLE public.market_bars ADD COLUMN leak text;
--   DROP TABLE public.market_bars;
--   DROP TABLE public.instruments;
--
-- F5. Must FAIL — no ownership transfer:
--   ALTER TABLE public.market_bars OWNER TO nifty_collector;
--
-- F6. Must SUCCEED — minimal allowed path (cleanup optional / rollback):
--   BEGIN;
--   SET LOCAL search_path TO public, pg_catalog;
--   INSERT INTO public.instruments (symbol, exchange, instrument_type, is_fno, is_active)
--   VALUES ('NIFTY', 'NSE', 'INDEX', FALSE, TRUE)
--   ON CONFLICT (symbol) DO UPDATE SET
--     exchange = EXCLUDED.exchange,
--     instrument_type = EXCLUDED.instrument_type,
--     is_fno = EXCLUDED.is_fno,
--     is_active = EXCLUDED.is_active,
--     updated_at = NOW();
--   INSERT INTO public.market_bars (
--     symbol, timeframe, bar_time, open, high, low, close, volume,
--     volume_status, source, is_complete
--   ) VALUES (
--     'NIFTY', '5m', TIMESTAMPTZ '2020-01-01 09:15:00+05:30',
--     1, 1, 1, 1, 0, 'UNAVAILABLE', 'bootstrap_probe', TRUE
--   )
--   ON CONFLICT (symbol, timeframe, bar_time) DO UPDATE SET
--     open = EXCLUDED.open,
--     high = EXCLUDED.high,
--     low = EXCLUDED.low,
--     close = EXCLUDED.close,
--     volume = EXCLUDED.volume,
--     volume_status = EXCLUDED.volume_status,
--     source = EXCLUDED.source,
--     is_complete = EXCLUDED.is_complete;
--   SELECT symbol, timeframe, bar_time, volume_status, source
--   FROM public.market_bars WHERE symbol = 'NIFTY' LIMIT 5;
--   ROLLBACK;   -- leave DB clean after probe
--
-- =============================================================================
-- G. Rollback considerations (owner only, if bootstrap must be undone)
-- =============================================================================
-- Only if no production collector data must be retained:
--   BEGIN;
--   SET LOCAL search_path TO public, pg_catalog;
--   DROP TABLE IF EXISTS public.market_bars;
--   DROP TABLE IF EXISTS public.instruments;
--   -- Optionally: REVOKE USAGE ON SCHEMA public FROM nifty_collector;
--   -- Optionally: REVOKE CONNECT ON DATABASE nifty_market_ops FROM nifty_collector;
--   COMMIT;
-- Re-applying this script after a clean DROP is supported (precheck expects absence).
-- =============================================================================
