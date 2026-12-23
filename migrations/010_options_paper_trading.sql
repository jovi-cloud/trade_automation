-- Version 10: NIFTY options paper trading (DRAFT, NOT APPLIED)
-- STATUS: DRAFT. Not applied to trading_desk, paper_test, or any other database.
--         Requires owner approval and an explicitly approved isolated database before any run.
--         The offline repository in src/options_paper/repository.py is the only implementation tested so far.
--
-- Purpose: persist options candidate records, paper option trades (whole lots, premium-based),
-- and an append-only journal of trade events. Index-point tables (migrations 006-009) are untouched.
--
-- Properties:
--   * Additive: creates new tables only. Alters nothing existing.
--   * Transactional: one BEGIN/COMMIT.
--   * Fail-fast: raises if any object already exists.
--   * At most one OPEN options paper position, enforced by a partial unique index.
--   * Journal rows are unique per event key, so replayed events cannot duplicate.

BEGIN;

DO $precheck$
BEGIN
    IF to_regclass('public.options_candidates') IS NOT NULL
       OR to_regclass('public.options_paper_trades') IS NOT NULL
       OR to_regclass('public.options_trade_events') IS NOT NULL
       OR to_regclass('public.options_trade_number_seq') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 010 objects already exist; refusing to apply over them';
    END IF;
END
$precheck$;

CREATE SEQUENCE options_trade_number_seq START 1;

CREATE TABLE options_candidates (
    trace_id            TEXT PRIMARY KEY,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    bias                TEXT,  -- NULL when a candidate row is created at admission without an evaluation record
    selected_symbol     TEXT,
    status              TEXT NOT NULL CHECK (status IN (
                            'NO_DIRECTIONAL_TRADE', 'REJECTED', 'BLOCKED', 'ADMITTED', 'DUPLICATE', 'CLOSED')),
    reason_code         TEXT,
    reason_detail       TEXT,
    paper_trade_id      TEXT,
    payload             JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE options_paper_trades (
    trade_id            TEXT PRIMARY KEY,
    trace_id            TEXT NOT NULL UNIQUE REFERENCES options_candidates(trace_id),
    symbol              TEXT NOT NULL,
    option_type         TEXT NOT NULL CHECK (option_type IN ('CE', 'PE')),
    status              TEXT NOT NULL CHECK (status IN ('OPEN', 'CLOSED')),
    entry_time          TIMESTAMPTZ NOT NULL,
    entry_premium       NUMERIC(14, 4) NOT NULL CHECK (entry_premium > 0),
    stop_premium        NUMERIC(14, 4) NOT NULL CHECK (stop_premium > 0),
    stop_source         TEXT NOT NULL,
    stop_set_at         TIMESTAMPTZ NOT NULL,
    target_premium      NUMERIC(14, 4) CHECK (target_premium IS NULL OR target_premium > 0),
    target_source       TEXT,
    lots                INTEGER NOT NULL CHECK (lots > 0),
    quantity            INTEGER NOT NULL CHECK (quantity > 0),
    multiplier          NUMERIC(14, 4) NOT NULL CHECK (multiplier > 0),
    cost_tx             NUMERIC(14, 2) NOT NULL CHECK (cost_tx >= 0),
    cost_slip           NUMERIC(14, 2) NOT NULL CHECK (cost_slip >= 0),
    last_mark_at        TIMESTAMPTZ,
    exit_time           TIMESTAMPTZ,
    exit_premium        NUMERIC(14, 4),
    exit_reason         TEXT,
    net_pnl             NUMERIC(14, 2),
    CONSTRAINT options_trade_closed_fields CHECK (
        (status = 'OPEN' AND exit_time IS NULL AND net_pnl IS NULL)
        OR (status = 'CLOSED' AND exit_time IS NOT NULL AND net_pnl IS NOT NULL AND exit_reason IS NOT NULL)
    )
);

-- At most one open paper position.
CREATE UNIQUE INDEX options_one_open_position ON options_paper_trades ((status)) WHERE status = 'OPEN';

CREATE TABLE options_trade_events (
    seq                 BIGSERIAL PRIMARY KEY,
    event_key           TEXT NOT NULL UNIQUE,
    trade_id            TEXT REFERENCES options_paper_trades(trade_id),
    trace_id            TEXT NOT NULL REFERENCES options_candidates(trace_id),
    event               TEXT NOT NULL,
    payload             JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMIT;
