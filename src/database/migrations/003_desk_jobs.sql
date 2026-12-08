-- AI Trading Desk
-- Forward migration 003: desk job run control.
-- Additive. This script does not alter or recreate existing tables.
-- owner_process_started_at distinguishes a recycled PID from the process
-- that acquired the slot.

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
