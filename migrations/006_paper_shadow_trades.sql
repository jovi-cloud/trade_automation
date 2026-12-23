-- Version 6: L10.4 NIFTY index-point shadow paper trades
-- Additive migration. Creates one new table only. Does not alter L1-L10.2 tables or data.
-- All P&L in this table is in NIFTY INDEX POINTS, never rupees.

BEGIN;

CREATE TABLE IF NOT EXISTS paper_shadow_trades (
    trade_id BIGSERIAL PRIMARY KEY,
    signal_id VARCHAR(128) NOT NULL,
    symbol VARCHAR(30) NOT NULL,
    session_date DATE NOT NULL,
    direction VARCHAR(5) NOT NULL,
    signal_time TIMESTAMPTZ NOT NULL,
    entry_time TIMESTAMPTZ NOT NULL,
    entry_price NUMERIC(18,4) NOT NULL,
    stop_price NUMERIC(18,4) NOT NULL,
    target_price NUMERIC(18,4) NOT NULL,
    exit_time TIMESTAMPTZ NOT NULL,
    exit_price NUMERIC(18,4) NOT NULL,
    exit_reason VARCHAR(30) NOT NULL,
    gross_points NUMERIC(18,4) NOT NULL,
    cost_points NUMERIC(18,4) NOT NULL,
    net_points NUMERIC(18,4) NOT NULL,
    same_bar_conflict BOOLEAN NOT NULL DEFAULT FALSE,
    unit VARCHAR(20) NOT NULL DEFAULT 'INDEX_POINTS',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_paper_shadow_trades_signal_id UNIQUE (signal_id),
    CONSTRAINT chk_paper_shadow_trades_direction CHECK (direction IN ('LONG', 'SHORT')),
    CONSTRAINT chk_paper_shadow_trades_unit CHECK (unit = 'INDEX_POINTS'),
    CONSTRAINT chk_paper_shadow_trades_exit_reason CHECK (
        exit_reason IN ('STOP', 'TARGET', 'GAP_STOP', 'GAP_TARGET', 'EOD', 'DATA_END')
    )
);

CREATE INDEX IF NOT EXISTS idx_paper_shadow_trades_session
    ON paper_shadow_trades (session_date, entry_time);

COMMIT;
