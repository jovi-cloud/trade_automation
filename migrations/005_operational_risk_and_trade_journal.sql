-- Version 5: L10.2 Operational Risk Guard & PostgreSQL Trade Journal
-- Additive migration. Does not reset, drop, or alter existing historical data.

ALTER TABLE trade_signals
    ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(128),
    ADD COLUMN IF NOT EXISTS session_date DATE,
    ADD COLUMN IF NOT EXISTS metadata JSONB;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_trade_signals_idempotency_key'
    ) THEN
        ALTER TABLE trade_signals
            ADD CONSTRAINT uq_trade_signals_idempotency_key UNIQUE (idempotency_key);
    END IF;
END $$;

ALTER TABLE trades
    ADD COLUMN IF NOT EXISTS client_trade_id VARCHAR(128),
    ADD COLUMN IF NOT EXISTS session_date DATE,
    ADD COLUMN IF NOT EXISTS risk_at_entry NUMERIC(18,2),
    ADD COLUMN IF NOT EXISTS setup_name VARCHAR(100),
    ADD COLUMN IF NOT EXISTS rationale TEXT,
    ADD COLUMN IF NOT EXISTS lifecycle_state VARCHAR(32) NOT NULL DEFAULT 'PAPER_ENTRY',
    ADD COLUMN IF NOT EXISTS is_paper BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ADD COLUMN IF NOT EXISTS metadata JSONB;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_trades_client_trade_id'
    ) THEN
        ALTER TABLE trades
            ADD CONSTRAINT uq_trades_client_trade_id UNIQUE (client_trade_id);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_trades_lifecycle_state'
    ) THEN
        ALTER TABLE trades
            ADD CONSTRAINT chk_trades_lifecycle_state CHECK (
                lifecycle_state IN (
                    'SIGNAL_CREATED',
                    'RISK_APPROVED',
                    'PAPER_ENTRY',
                    'PAPER_EXIT',
                    'JOURNALED',
                    'REJECTED',
                    'CANCELLED',
                    'FAILED'
                )
            );
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_trades_session_status
    ON trades (session_date, status);

ALTER TABLE trade_events
    ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(128),
    ADD COLUMN IF NOT EXISTS lifecycle_state VARCHAR(32);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_trade_events_idempotency_key'
    ) THEN
        ALTER TABLE trade_events
            ADD CONSTRAINT uq_trade_events_idempotency_key UNIQUE (idempotency_key);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_trade_events_trade_id_time
    ON trade_events (trade_id, event_time);

CREATE TABLE IF NOT EXISTS daily_risk_state (
    session_date DATE PRIMARY KEY,
    starting_capital NUMERIC(18,2) NOT NULL CHECK (starting_capital > 0),
    realized_gross_pnl NUMERIC(18,2) NOT NULL DEFAULT 0,
    realized_charges NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (realized_charges >= 0),
    realized_net_pnl NUMERIC(18,2) NOT NULL DEFAULT 0,
    open_risk_reserved NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (open_risk_reserved >= 0),
    entries_count INTEGER NOT NULL DEFAULT 0 CHECK (entries_count >= 0),
    open_positions_count INTEGER NOT NULL DEFAULT 0 CHECK (open_positions_count >= 0),
    active_trade_id BIGINT REFERENCES trades(trade_id),
    is_locked BOOLEAN NOT NULL DEFAULT FALSE,
    lock_reason VARCHAR(120),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS risk_decision_log (
    decision_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id VARCHAR(128) UNIQUE,
    session_date DATE NOT NULL,
    symbol VARCHAR(30) NOT NULL,
    approved BOOLEAN NOT NULL,
    reason_code VARCHAR(64) NOT NULL,
    reason_detail TEXT NOT NULL,
    estimated_risk NUMERIC(18,2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_risk_decision_log_session
    ON risk_decision_log (session_date, created_at DESC);
