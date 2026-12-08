-- AI Trading Desk
-- Forward migration 002: persist desk reports.
-- Additive. This script does not alter or recreate existing tables.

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
