-- =============================================================================
-- QORVEX F1 migration 012 ROLLBACK: removes only the settlement objects created by 012.
-- market_bars and instruments are not touched.
-- DESTROYS settlement observations and events: take the backup in the runbook first:
--   pg_dump -d nifty_market_ops -t public.market_bar_observations -t public.market_bar_settlement
--           -t public.market_bar_settlement_events -Fc -f <backup>.dump
-- Run as postgres:
--   psql -v ON_ERROR_STOP=1 -d nifty_market_ops -f migrations/012_candle_settlement_versions_rollback.sql
-- =============================================================================

BEGIN;

SET LOCAL search_path TO pg_catalog, public;

DO $precheck$
BEGIN
    IF current_database() <> 'nifty_market_ops' THEN
        RAISE EXCEPTION 'rollback 012 refused: connected database is %, expected nifty_market_ops',
            current_database();
    END IF;
    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION 'rollback 012 refused: current_user is %, expected postgres', current_user;
    END IF;
    IF to_regclass('public.market_bar_canonical_versions') IS NOT NULL
       OR to_regclass('public.market_bars_canonical') IS NOT NULL THEN
        RAISE EXCEPTION 'rollback 012 refused: migration 013 is applied; run 013_canonical_candle_versions_rollback.sql first';
    END IF;
END
$precheck$;

-- Dropping a table removes its triggers; the append-only triggers do not block DROP.
DROP TABLE IF EXISTS public.market_bar_settlement_events;
DROP TABLE IF EXISTS public.market_bar_settlement;
DROP TABLE IF EXISTS public.market_bar_observations;
DROP FUNCTION IF EXISTS public.qorvex_reject_append_only_mutation();

COMMIT;
