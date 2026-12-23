-- Rollback for 011_compliance_audit_and_governance.sql

BEGIN;

DROP TABLE IF EXISTS strategy_governance_versions;
DROP INDEX IF EXISTS idx_compliance_audit_correlation;
DROP INDEX IF EXISTS idx_compliance_audit_occurred_at;
DROP TABLE IF EXISTS compliance_audit_events;

COMMIT;
