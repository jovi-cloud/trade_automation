-- =============================================================================
-- QORVEX F1 migration 013: canonical candle versions (append-only) and the accepted-version pointer
-- PREPARED, NOT APPLIED. Requires separate owner approval (docs/f1/F1_ACTIVATION_RUNBOOK.md).
-- =============================================================================
-- Target database : nifty_market_ops       Run as : postgres (object owner)
-- Prerequisite    : migration 012 (market_bar_settlement, qorvex_reject_append_only_mutation)
-- Additive only   : market_bars, instruments and every 012 row are untouched; one nullable column
--                   (market_bar_settlement.canonical_version) is added.
-- Policy          : docs/f1/F1_CANONICAL_CANDLE_POLICY.md. market_bars stays the collector-owned raw
--                   record; each verified value is a numbered version; the pointer names the accepted one.
-- Writer          : the settlement worker (src.settlement.worker_cli) as nifty_collector.
-- Readers         : the engine and desktop (settlement provider) as nifty_collector.
-- Apply           : psql -v ON_ERROR_STOP=1 -d nifty_market_ops -f migrations/013_canonical_candle_versions.sql
-- Rollback        : migrations/013_canonical_candle_versions_rollback.sql
-- =============================================================================

BEGIN;

SET LOCAL search_path TO pg_catalog, public;

-- A. Preconditions (fail closed)
DO $precheck$
BEGIN
    IF current_database() <> 'nifty_market_ops' THEN
        RAISE EXCEPTION 'migration 013 refused: connected database is %, expected nifty_market_ops',
            current_database();
    END IF;
    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION 'migration 013 refused: current_user is %, expected postgres', current_user;
    END IF;
    IF to_regclass('public.market_bar_settlement') IS NULL
       OR to_regclass('public.market_bar_observations') IS NULL
       OR to_regclass('public.market_bar_settlement_events') IS NULL
       OR to_regprocedure('public.qorvex_reject_append_only_mutation()') IS NULL THEN
        RAISE EXCEPTION 'migration 013 refused: migration 012 objects missing (apply 012 first)';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nifty_collector') THEN
        RAISE EXCEPTION 'migration 013 refused: role nifty_collector does not exist';
    END IF;
    IF to_regclass('public.market_bar_canonical_versions') IS NOT NULL
       OR to_regclass('public.market_bars_canonical') IS NOT NULL
       OR EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public'
                  AND table_name = 'market_bar_settlement' AND column_name = 'canonical_version') THEN
        RAISE EXCEPTION 'migration 013 refused: canonical objects already exist (already applied?)';
    END IF;
END
$precheck$;

-- B. Append-only canonical versions. Version 1 = first settled value; version n+1 supersedes n after a
--    confirmed late correction. raw_* records the market_bars value at acceptance (audit only).
CREATE TABLE public.market_bar_canonical_versions (
    canonical_version_id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(30) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    bar_time TIMESTAMPTZ NOT NULL,
    version INTEGER NOT NULL,
    open NUMERIC(18,6) NOT NULL,
    high NUMERIC(18,6) NOT NULL,
    low NUMERIC(18,6) NOT NULL,
    close NUMERIC(18,6) NOT NULL,
    volume BIGINT NOT NULL,
    basis VARCHAR(30) NOT NULL,
    reason VARCHAR(30) NOT NULL,
    supersedes_version INTEGER,
    raw_open NUMERIC(18,6),
    raw_high NUMERIC(18,6),
    raw_low NUMERIC(18,6),
    raw_close NUMERIC(18,6),
    raw_source VARCHAR(50),
    qualifying_observations INTEGER NOT NULL,
    policy_fingerprint VARCHAR(64) NOT NULL,
    accepted_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT market_bar_canonical_versions_unique UNIQUE (symbol, timeframe, bar_time, version),
    CONSTRAINT market_bar_canonical_versions_settlement_fk FOREIGN KEY (symbol, timeframe, bar_time)
        REFERENCES public.market_bar_settlement (symbol, timeframe, bar_time),
    CONSTRAINT market_bar_canonical_versions_timeframe_check CHECK (timeframe IN ('1m', '5m')),
    CONSTRAINT market_bar_canonical_versions_version_check CHECK (
        (version = 1 AND supersedes_version IS NULL AND reason = 'initial_settlement')
        OR (version > 1 AND supersedes_version = version - 1 AND reason = 'late_correction')),
    CONSTRAINT market_bar_canonical_versions_basis_check CHECK (basis = 'settled_historical'),
    CONSTRAINT market_bar_canonical_versions_high_low_check CHECK (high >= low),
    CONSTRAINT market_bar_canonical_versions_volume_check CHECK (volume >= 0),
    CONSTRAINT market_bar_canonical_versions_observations_check CHECK (qualifying_observations >= 2)
);

-- C. Accepted-version pointer on the settlement row (NULL = no canonical version yet).
ALTER TABLE public.market_bar_settlement ADD COLUMN canonical_version INTEGER;
ALTER TABLE public.market_bar_settlement
    ADD CONSTRAINT market_bar_settlement_canonical_version_fk
        FOREIGN KEY (symbol, timeframe, bar_time, canonical_version)
        REFERENCES public.market_bar_canonical_versions (symbol, timeframe, bar_time, version);

-- D. Append-only enforcement (reuses the 012 function).
CREATE TRIGGER market_bar_canonical_versions_append_only
    BEFORE UPDATE OR DELETE ON public.market_bar_canonical_versions
    FOR EACH ROW EXECUTE FUNCTION public.qorvex_reject_append_only_mutation();
CREATE TRIGGER market_bar_canonical_versions_no_truncate
    BEFORE TRUNCATE ON public.market_bar_canonical_versions
    FOR EACH STATEMENT EXECUTE FUNCTION public.qorvex_reject_append_only_mutation();

-- E. One unambiguous read model for every consumer (security_invoker: caller's privileges apply).
CREATE VIEW public.market_bars_canonical WITH (security_invoker = true) AS
SELECT
    b.symbol,
    b.timeframe,
    b.bar_time,
    b.is_complete,
    b.open AS raw_open,
    b.high AS raw_high,
    b.low AS raw_low,
    b.close AS raw_close,
    b.volume AS raw_volume,
    b.source AS raw_source,
    s.state AS settlement_state,
    s.canonical_version,
    v.open AS canonical_open,
    v.high AS canonical_high,
    v.low AS canonical_low,
    v.close AS canonical_close,
    v.volume AS canonical_volume,
    v.accepted_at AS canonical_accepted_at,
    CASE
        WHEN s.state = 'SETTLED' AND v.version IS NOT NULL
             AND (v.open, v.high, v.low, v.close) = (s.settled_open, s.settled_high, s.settled_low, s.settled_close)
            THEN 'CANONICAL'
        WHEN s.state = 'SETTLED' AND v.version IS NOT NULL THEN 'CANONICAL_CONFLICT'
        WHEN s.state = 'SETTLED' THEN 'CANONICAL_UNRESOLVED'
        WHEN s.state IS NULL THEN 'UNVERIFIED'
        ELSE s.state
    END AS canonical_status,
    (v.version IS NOT NULL
        AND (b.open, b.high, b.low, b.close) IS NOT DISTINCT FROM (v.open, v.high, v.low, v.close))
        AS raw_matches_canonical
FROM public.market_bars b
LEFT JOIN public.market_bar_settlement s
    ON s.symbol = b.symbol AND s.timeframe = b.timeframe AND s.bar_time = b.bar_time
LEFT JOIN public.market_bar_canonical_versions v
    ON v.symbol = s.symbol AND v.timeframe = s.timeframe AND v.bar_time = s.bar_time
   AND v.version = s.canonical_version;

ALTER TABLE public.market_bar_canonical_versions OWNER TO postgres;
ALTER VIEW public.market_bars_canonical OWNER TO postgres;

-- F. Least-privilege grants
REVOKE ALL ON TABLE public.market_bar_canonical_versions, public.market_bars_canonical FROM PUBLIC;
GRANT SELECT, INSERT ON TABLE public.market_bar_canonical_versions TO nifty_collector;
GRANT USAGE ON SEQUENCE public.market_bar_canonical_versions_canonical_version_id_seq TO nifty_collector;
GRANT SELECT ON TABLE public.market_bars_canonical TO nifty_collector;
REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.market_bar_canonical_versions
    FROM nifty_collector;

COMMIT;

-- =============================================================================
-- G. Verification (run as postgres after apply; expected results in the runbook)
-- =============================================================================
-- SELECT to_regclass('public.market_bar_canonical_versions'), to_regclass('public.market_bars_canonical');
-- SELECT column_name FROM information_schema.columns
--  WHERE table_name = 'market_bar_settlement' AND column_name = 'canonical_version';
-- SELECT tgname FROM pg_trigger WHERE NOT tgisinternal
--  AND tgrelid = 'public.market_bar_canonical_versions'::regclass ORDER BY 1;
-- SELECT table_name, privilege_type FROM information_schema.role_table_grants
--  WHERE grantee = 'nifty_collector' AND table_name IN ('market_bar_canonical_versions', 'market_bars_canonical')
--  ORDER BY 1, 2;
-- SELECT count(*) FROM public.market_bars;   -- unchanged from the pre-migration count
