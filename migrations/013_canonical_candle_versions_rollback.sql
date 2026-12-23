-- =============================================================================
-- QORVEX F1 migration 013 ROLLBACK: removes canonical candle versions and the accepted-version pointer.
-- DESTROYS canonical version history. Back it up first (runbook section 9):
--   pg_dump -Fc -t public.market_bar_canonical_versions -t public.market_bar_settlement ...
-- Leaves migration 012 (observations, settlement, events), market_bars and instruments untouched.
-- Stop the settlement worker before running. The engine fails closed (canonical versions not deployed).
-- Run as postgres:  psql -v ON_ERROR_STOP=1 -d nifty_market_ops -f migrations/013_canonical_candle_versions_rollback.sql
-- =============================================================================

BEGIN;

SET LOCAL search_path TO pg_catalog, public;

DO $precheck$
BEGIN
    IF current_database() <> 'nifty_market_ops' THEN
        RAISE EXCEPTION '013 rollback refused: connected database is %, expected nifty_market_ops',
            current_database();
    END IF;
    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION '013 rollback refused: current_user is %, expected postgres', current_user;
    END IF;
END
$precheck$;

DROP VIEW IF EXISTS public.market_bars_canonical;
ALTER TABLE IF EXISTS public.market_bar_settlement DROP CONSTRAINT IF EXISTS market_bar_settlement_canonical_version_fk;
ALTER TABLE IF EXISTS public.market_bar_settlement DROP COLUMN IF EXISTS canonical_version;
DROP TABLE IF EXISTS public.market_bar_canonical_versions;

COMMIT;
