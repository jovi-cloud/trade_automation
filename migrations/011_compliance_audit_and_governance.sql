-- Task 09B: Compliance Audit Trail & AI/Strategy Governance Schema (Reversible Plan)
-- NOT executed against production databases during Task 09B.
-- Excludes Kite-originated market-data payloads (ticks/candles).

BEGIN;

CREATE TABLE IF NOT EXISTS compliance_audit_events (
    seq BIGSERIAL PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    occurred_at TIMESTAMPTZ NOT NULL,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    payload_hash TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL UNIQUE
);

CREATE INDEX IF NOT EXISTS idx_compliance_audit_occurred_at
    ON compliance_audit_events (occurred_at);

CREATE INDEX IF NOT EXISTS idx_compliance_audit_correlation
    ON compliance_audit_events (correlation_id);

CREATE TABLE IF NOT EXISTS strategy_governance_versions (
    version_id TEXT PRIMARY KEY,
    strategy_id TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    ai_provider TEXT,
    model_id TEXT,
    prompt_or_policy_version TEXT,
    config_fingerprint TEXT NOT NULL,
    code_release_id TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    validation_evidence_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    approval_actor TEXT,
    approval_actor_type TEXT,
    approved_at TIMESTAMPTZ,
    deployment_status TEXT NOT NULL,
    rollback_from_version_id TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    UNIQUE (strategy_id, strategy_version)
);

COMMIT;
