-- Rollback for Version 5: L10.2 Operational Risk Guard & PostgreSQL Trade Journal
-- Note: Dropping columns/tables will remove L10.2 operational risk & journal metadata.

DROP INDEX IF EXISTS idx_risk_decision_log_session;
DROP TABLE IF EXISTS risk_decision_log;
DROP TABLE IF EXISTS daily_risk_state;

DROP INDEX IF EXISTS idx_trade_events_trade_id_time;
ALTER TABLE trade_events
    DROP CONSTRAINT IF EXISTS uq_trade_events_idempotency_key,
    DROP COLUMN IF EXISTS lifecycle_state,
    DROP COLUMN IF EXISTS idempotency_key;

DROP INDEX IF EXISTS idx_trades_session_status;
ALTER TABLE trades
    DROP CONSTRAINT IF EXISTS chk_trades_lifecycle_state,
    DROP CONSTRAINT IF EXISTS uq_trades_client_trade_id,
    DROP COLUMN IF EXISTS metadata,
    DROP COLUMN IF EXISTS updated_at,
    DROP COLUMN IF EXISTS created_at,
    DROP COLUMN IF EXISTS is_paper,
    DROP COLUMN IF EXISTS lifecycle_state,
    DROP COLUMN IF EXISTS rationale,
    DROP COLUMN IF EXISTS setup_name,
    DROP COLUMN IF EXISTS risk_at_entry,
    DROP COLUMN IF EXISTS session_date,
    DROP COLUMN IF EXISTS client_trade_id;

ALTER TABLE trade_signals
    DROP CONSTRAINT IF EXISTS uq_trade_signals_idempotency_key,
    DROP COLUMN IF EXISTS metadata,
    DROP COLUMN IF EXISTS session_date,
    DROP COLUMN IF EXISTS idempotency_key;
