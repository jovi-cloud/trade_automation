-- =============================================================================
-- QORVEX F1 migration 012: append-only candle observations, settlement state, settlement events
-- PREPARED, NOT APPLIED. Requires separate owner approval (docs/f1/F1_ACTIVATION_RUNBOOK.md).
-- =============================================================================
-- Target database : nifty_market_ops       Run as : postgres (object owner)
-- Prerequisite    : sql/nifty_market_ops_bootstrap.sql (instruments, market_bars, nifty_collector)
-- Additive only   : market_bars and instruments are not altered; no existing row is touched.
-- Writer          : the settlement worker (src.settlement.worker_cli) as nifty_collector.
-- Readers         : the engine and desktop (settlement provider) as nifty_collector.
-- Apply           : psql -v ON_ERROR_STOP=1 -d nifty_market_ops -f migrations/012_candle_settlement_versions.sql
-- Rollback        : migrations/012_candle_settlement_versions_rollback.sql
-- =============================================================================

BEGIN;

SET LOCAL search_path TO pg_catalog, public;

-- A. Preconditions (fail closed)
DO $precheck$
BEGIN
    IF current_database() <> 'nifty_market_ops' THEN
        RAISE EXCEPTION 'migration 012 refused: connected database is %, expected nifty_market_ops',
            current_database();
    END IF;
    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION 'migration 012 refused: current_user is %, expected postgres', current_user;
    END IF;
    IF to_regclass('public.instruments') IS NULL OR to_regclass('public.market_bars') IS NULL THEN
        RAISE EXCEPTION 'migration 012 refused: public.instruments / public.market_bars missing (bootstrap first)';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nifty_collector') THEN
        RAISE EXCEPTION 'migration 012 refused: role nifty_collector does not exist';
    END IF;
    IF to_regclass('public.market_bar_observations') IS NOT NULL
       OR to_regclass('public.market_bar_settlement') IS NOT NULL
       OR to_regclass('public.market_bar_settlement_events') IS NOT NULL
       OR to_regprocedure('public.qorvex_reject_append_only_mutation()') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 012 refused: settlement objects already exist (already applied?)';
    END IF;
END
$precheck$;

-- B. Append-only observation log: every live snapshot, historical observation and fetch failure.
CREATE TABLE public.market_bar_observations (
    observation_id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(30) NOT NULL REFERENCES public.instruments(symbol),
    timeframe VARCHAR(10) NOT NULL,
    bar_time TIMESTAMPTZ NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    source VARCHAR(50) NOT NULL,
    observation_kind VARCHAR(30) NOT NULL,
    open NUMERIC(18,6),
    high NUMERIC(18,6),
    low NUMERIC(18,6),
    close NUMERIC(18,6),
    volume BIGINT,
    failure_reason VARCHAR(200),
    fetch_id VARCHAR(64),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT market_bar_observations_unique
        UNIQUE (symbol, timeframe, bar_time, observed_at, source, observation_kind),
    CONSTRAINT market_bar_observations_timeframe_check CHECK (timeframe IN ('1m', '5m')),
    CONSTRAINT market_bar_observations_kind_check
        CHECK (observation_kind IN ('live', 'historical', 'legacy_snapshot', 'fetch_failure')),
    CONSTRAINT market_bar_observations_payload_check CHECK (
        (observation_kind = 'fetch_failure'
            AND open IS NULL AND high IS NULL AND low IS NULL AND close IS NULL AND volume IS NULL
            AND failure_reason IS NOT NULL)
        OR (observation_kind <> 'fetch_failure'
            AND open IS NOT NULL AND high IS NOT NULL AND low IS NOT NULL AND close IS NOT NULL
            AND volume IS NOT NULL AND failure_reason IS NULL)),
    CONSTRAINT market_bar_observations_high_low_check CHECK (high >= low),
    CONSTRAINT market_bar_observations_volume_check CHECK (volume >= 0)
);

CREATE INDEX market_bar_observations_bar_idx
    ON public.market_bar_observations (symbol, timeframe, bar_time, observed_at);

-- C. Current settlement state (one row per candle; derived, recomputable from the observation log).
CREATE TABLE public.market_bar_settlement (
    symbol VARCHAR(30) NOT NULL REFERENCES public.instruments(symbol),
    timeframe VARCHAR(10) NOT NULL,
    bar_time TIMESTAMPTZ NOT NULL,
    state VARCHAR(30) NOT NULL,
    settled_open NUMERIC(18,6),
    settled_high NUMERIC(18,6),
    settled_low NUMERIC(18,6),
    settled_close NUMERIC(18,6),
    first_settled_at TIMESTAMPTZ,
    correction_count INTEGER NOT NULL DEFAULT 0,
    disagreement_count INTEGER NOT NULL DEFAULT 0,
    verification_failures INTEGER NOT NULL DEFAULT 0,
    qualifying_observations INTEGER NOT NULL DEFAULT 0,
    last_observed_at TIMESTAMPTZ,
    reason VARCHAR(300) NOT NULL DEFAULT '',
    policy_fingerprint VARCHAR(64) NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (symbol, timeframe, bar_time),
    CONSTRAINT market_bar_settlement_timeframe_check CHECK (timeframe IN ('1m', '5m')),
    CONSTRAINT market_bar_settlement_state_check CHECK (state IN (
        'PROVISIONAL', 'SETTLEMENT_PENDING', 'SETTLED', 'SETTLEMENT_UNSTABLE', 'CORRECTED')),
    CONSTRAINT market_bar_settlement_settled_values_check CHECK (
        state NOT IN ('SETTLED', 'CORRECTED')
        OR (settled_open IS NOT NULL AND settled_high IS NOT NULL
            AND settled_low IS NOT NULL AND settled_close IS NOT NULL)),
    CONSTRAINT market_bar_settlement_counts_check CHECK (
        correction_count >= 0 AND disagreement_count >= 0 AND verification_failures >= 0
        AND qualifying_observations >= 0)
);

CREATE INDEX market_bar_settlement_evaluated_idx ON public.market_bar_settlement (evaluated_at);

-- D. Append-only settlement event log: every state transition and settled-value version.
CREATE TABLE public.market_bar_settlement_events (
    event_id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(30) NOT NULL REFERENCES public.instruments(symbol),
    timeframe VARCHAR(10) NOT NULL,
    bar_time TIMESTAMPTZ NOT NULL,
    previous_state VARCHAR(30),
    new_state VARCHAR(30) NOT NULL,
    settled_open NUMERIC(18,6),
    settled_high NUMERIC(18,6),
    settled_low NUMERIC(18,6),
    settled_close NUMERIC(18,6),
    correction_count INTEGER NOT NULL DEFAULT 0,
    reason VARCHAR(300) NOT NULL DEFAULT '',
    policy_fingerprint VARCHAR(64) NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT market_bar_settlement_events_state_check CHECK (new_state IN (
        'PROVISIONAL', 'SETTLEMENT_PENDING', 'SETTLED', 'SETTLEMENT_UNSTABLE', 'CORRECTED'))
);

CREATE INDEX market_bar_settlement_events_bar_idx
    ON public.market_bar_settlement_events (symbol, timeframe, bar_time, event_id);

-- E. Append-only enforcement (applies to every role, including owners).
CREATE FUNCTION public.qorvex_reject_append_only_mutation() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    RAISE EXCEPTION 'append-only table %: % is not permitted', TG_TABLE_NAME, TG_OP;
END
$fn$;

CREATE TRIGGER market_bar_observations_append_only
    BEFORE UPDATE OR DELETE ON public.market_bar_observations
    FOR EACH ROW EXECUTE FUNCTION public.qorvex_reject_append_only_mutation();
CREATE TRIGGER market_bar_observations_no_truncate
    BEFORE TRUNCATE ON public.market_bar_observations
    FOR EACH STATEMENT EXECUTE FUNCTION public.qorvex_reject_append_only_mutation();
CREATE TRIGGER market_bar_settlement_events_append_only
    BEFORE UPDATE OR DELETE ON public.market_bar_settlement_events
    FOR EACH ROW EXECUTE FUNCTION public.qorvex_reject_append_only_mutation();
CREATE TRIGGER market_bar_settlement_events_no_truncate
    BEFORE TRUNCATE ON public.market_bar_settlement_events
    FOR EACH STATEMENT EXECUTE FUNCTION public.qorvex_reject_append_only_mutation();

ALTER TABLE public.market_bar_observations OWNER TO postgres;
ALTER TABLE public.market_bar_settlement OWNER TO postgres;
ALTER TABLE public.market_bar_settlement_events OWNER TO postgres;
ALTER FUNCTION public.qorvex_reject_append_only_mutation() OWNER TO postgres;

-- F. Least-privilege grants
REVOKE ALL ON TABLE public.market_bar_observations, public.market_bar_settlement,
    public.market_bar_settlement_events FROM PUBLIC;
REVOKE ALL ON FUNCTION public.qorvex_reject_append_only_mutation() FROM PUBLIC;

GRANT SELECT, INSERT ON TABLE public.market_bar_observations TO nifty_collector;
GRANT SELECT, INSERT ON TABLE public.market_bar_settlement_events TO nifty_collector;
GRANT SELECT, INSERT, UPDATE ON TABLE public.market_bar_settlement TO nifty_collector;
GRANT USAGE ON SEQUENCE public.market_bar_observations_observation_id_seq TO nifty_collector;
GRANT USAGE ON SEQUENCE public.market_bar_settlement_events_event_id_seq TO nifty_collector;

REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.market_bar_observations FROM nifty_collector;
REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.market_bar_settlement_events FROM nifty_collector;
REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.market_bar_settlement FROM nifty_collector;

COMMIT;

-- =============================================================================
-- G. Verification (run as postgres after apply; expected results in the runbook)
-- =============================================================================
-- SELECT to_regclass('public.market_bar_observations'), to_regclass('public.market_bar_settlement'),
--        to_regclass('public.market_bar_settlement_events');
-- SELECT conrelid::regclass, conname FROM pg_constraint
--  WHERE conrelid::regclass::text LIKE 'market^_bar^_%' ESCAPE '^' ORDER BY 1, 2;
-- SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgrelid::regclass::text LIKE 'market^_bar^_%' ESCAPE '^' ORDER BY 1;
-- SELECT table_name, privilege_type FROM information_schema.role_table_grants
--  WHERE grantee = 'nifty_collector' AND table_name LIKE 'market^_bar^_%' ESCAPE '^' ORDER BY 1, 2;
-- SELECT count(*) FROM public.market_bars;   -- unchanged from the pre-migration count
