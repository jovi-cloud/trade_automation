
-- AI Trading Desk
-- Initial database schema: Version 1

CREATE TABLE instruments (
    symbol VARCHAR(30) PRIMARY KEY,
    exchange VARCHAR(10) NOT NULL DEFAULT 'NSE',
    instrument_type VARCHAR(20) NOT NULL DEFAULT 'EQUITY',
    is_fno BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE market_bars (
    symbol VARCHAR(30) NOT NULL REFERENCES instruments(symbol),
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

CREATE TABLE agent_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agent_name VARCHAR(80) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'RUNNING',
    input_summary JSONB,
    output_summary JSONB,
    error_text TEXT
);

CREATE TABLE trade_signals (
    signal_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    symbol VARCHAR(30) NOT NULL REFERENCES instruments(symbol),
    timeframe VARCHAR(10) NOT NULL DEFAULT '5m',
    direction VARCHAR(5) NOT NULL,
    setup_name VARCHAR(100),
    entry_price NUMERIC(18,6),
    stop_price NUMERIC(18,6),
    target_price NUMERIC(18,6),
    status VARCHAR(20) NOT NULL DEFAULT 'WAIT',
    human_approved BOOLEAN NOT NULL DEFAULT FALSE,
    rationale TEXT,
    agent_run_id BIGINT REFERENCES agent_runs(run_id),

    CHECK (direction IN ('LONG', 'SHORT')),
    CHECK (status IN ('WAIT', 'READY', 'APPROVED', 'REJECTED', 'EXPIRED'))
);

CREATE TABLE trades (
    trade_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    signal_id BIGINT REFERENCES trade_signals(signal_id),
    symbol VARCHAR(30) NOT NULL REFERENCES instruments(symbol),
    direction VARCHAR(5) NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    entry_time TIMESTAMPTZ NOT NULL,
    entry_price NUMERIC(18,6) NOT NULL,
    stop_price NUMERIC(18,6),
    target_price NUMERIC(18,6),
    exit_time TIMESTAMPTZ,
    exit_price NUMERIC(18,6),
    gross_pnl NUMERIC(18,2),
    total_costs NUMERIC(18,2),
    net_pnl NUMERIC(18,2),
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',

    CHECK (direction IN ('LONG', 'SHORT')),
    CHECK (status IN ('OPEN', 'CLOSED', 'CANCELLED'))
);

CREATE TABLE trade_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trade_id BIGINT NOT NULL REFERENCES trades(trade_id),
    event_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    event_type VARCHAR(40) NOT NULL,
    event_price NUMERIC(18,6),
    details JSONB
);

-- Indexes for common queries

CREATE INDEX idx_market_bars_time
ON market_bars (bar_time);

CREATE INDEX idx_signals_created
ON trade_signals (created_at);

CREATE INDEX idx_trades_entry_time
ON trades (entry_time);

CREATE INDEX idx_agent_runs_started
ON agent_runs (started_at);

-- Version 2: desk report persistence.
-- The same statements live in migrations/002_desk_reports.sql.

CREATE TABLE desk_reports (
    report_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    idempotency_key UUID NOT NULL,
    trading_date DATE,
    evaluated_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL,
    candidate_outcome VARCHAR(40) NOT NULL,
    request_error TEXT,
    note TEXT NOT NULL,
    report_document JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT desk_reports_idempotency_key_unique UNIQUE (idempotency_key),
    CONSTRAINT desk_reports_status_check
        CHECK (status IN ('COMPLETED', 'PARTIAL', 'FAILED')),
    CONSTRAINT desk_reports_outcome_check
        CHECK (candidate_outcome IN (
            'CANDIDATES_FOR_REVIEW',
            'NO_TRADE_CANDIDATES',
            'EVALUATION_UNAVAILABLE'
        ))
);

CREATE INDEX idx_desk_reports_trading_date
ON desk_reports (trading_date, created_at DESC);

CREATE INDEX idx_desk_reports_status
ON desk_reports (status, created_at DESC);

CREATE TABLE desk_report_runs (
    report_id BIGINT NOT NULL REFERENCES desk_reports (report_id),
    component VARCHAR(80) NOT NULL,
    run_id BIGINT NOT NULL REFERENCES agent_runs (run_id),
    execution_status VARCHAR(20) NOT NULL,

    PRIMARY KEY (report_id, component),
    CHECK (execution_status IN ('COMPLETED', 'FAILED', 'SKIPPED'))
);

CREATE INDEX idx_desk_report_runs_run_id
ON desk_report_runs (run_id);

CREATE FUNCTION reject_desk_report_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION '% is insert-only', TG_TABLE_NAME;
END;
$$;

CREATE TRIGGER desk_reports_reject_update
BEFORE UPDATE ON desk_reports
FOR EACH ROW
EXECUTE FUNCTION reject_desk_report_mutation();

CREATE TRIGGER desk_reports_reject_delete
BEFORE DELETE ON desk_reports
FOR EACH ROW
EXECUTE FUNCTION reject_desk_report_mutation();

CREATE TRIGGER desk_report_runs_reject_update
BEFORE UPDATE ON desk_report_runs
FOR EACH ROW
EXECUTE FUNCTION reject_desk_report_mutation();

CREATE TRIGGER desk_report_runs_reject_delete
BEFORE DELETE ON desk_report_runs
FOR EACH ROW
EXECUTE FUNCTION reject_desk_report_mutation();

-- Version 3: desk job run control.
-- The same statements live in migrations/003_desk_jobs.sql.
-- This table is mutable process state. It does not replace desk_reports
-- or agent_runs. owner_process_started_at distinguishes a recycled PID
-- from the process that acquired the slot.

CREATE TABLE desk_jobs (
    job_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trading_date DATE NOT NULL,
    as_of TIMESTAMPTZ NOT NULL,
    trigger_kind VARCHAR(20) NOT NULL,
    data_origin VARCHAR(20),
    data_label TEXT,
    status VARCHAR(32) NOT NULL,
    idempotency_key UUID,
    report_id BIGINT REFERENCES desk_reports (report_id),
    error_text TEXT,
    owner_host TEXT,
    owner_pid INTEGER,
    owner_process_started_at TIMESTAMPTZ,
    requested_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    lease_expires_at TIMESTAMPTZ,

    CONSTRAINT desk_jobs_trigger_kind_check
        CHECK (trigger_kind IN ('MANUAL', 'SCHEDULED')),
    CONSTRAINT desk_jobs_data_origin_check
        CHECK (data_origin IS NULL OR data_origin IN ('HISTORICAL', 'SYNTHETIC')),
    CONSTRAINT desk_jobs_status_check
        CHECK (status IN (
            'RUNNING',
            'COMPLETED',
            'ORCHESTRATION_FAILED',
            'PERSISTENCE_FAILED',
            'INTERRUPTED',
            'SKIPPED'
        )),
    CONSTRAINT desk_jobs_data_label_check
        CHECK (data_label IS NULL OR char_length(btrim(data_label)) > 0),
    CONSTRAINT desk_jobs_owner_pid_check
        CHECK (owner_pid IS NULL OR owner_pid > 0),
    CONSTRAINT desk_jobs_skipped_shape_check
        CHECK (
            status <> 'SKIPPED'
            OR (
                started_at IS NULL
                AND lease_expires_at IS NULL
                AND finished_at IS NOT NULL
                AND owner_host IS NULL
                AND owner_pid IS NULL
                AND owner_process_started_at IS NULL
                AND report_id IS NULL
                AND idempotency_key IS NULL
            )
        ),
    CONSTRAINT desk_jobs_running_shape_check
        CHECK (
            status <> 'RUNNING'
            OR (
                started_at IS NOT NULL
                AND lease_expires_at IS NOT NULL
                AND finished_at IS NULL
                AND owner_host IS NOT NULL
                AND owner_pid IS NOT NULL
                AND owner_process_started_at IS NOT NULL
                AND data_origin IS NOT NULL
                AND data_label IS NOT NULL
                AND report_id IS NULL
            )
        ),
    CONSTRAINT desk_jobs_terminal_shape_check
        CHECK (
            status NOT IN (
                'COMPLETED',
                'ORCHESTRATION_FAILED',
                'PERSISTENCE_FAILED',
                'INTERRUPTED'
            )
            OR (
                finished_at IS NOT NULL
                AND lease_expires_at IS NULL
                AND started_at IS NOT NULL
                AND owner_host IS NOT NULL
                AND owner_pid IS NOT NULL
                AND owner_process_started_at IS NOT NULL
                AND data_origin IS NOT NULL
                AND data_label IS NOT NULL
            )
        ),
    CONSTRAINT desk_jobs_report_link_check
        CHECK (
            (status = 'COMPLETED' AND report_id IS NOT NULL)
            OR (status <> 'COMPLETED' AND report_id IS NULL)
        )
);

CREATE UNIQUE INDEX one_running_desk_job
ON desk_jobs ((true))
WHERE status = 'RUNNING';

CREATE INDEX idx_desk_jobs_trading_date
ON desk_jobs (trading_date, requested_at DESC);
