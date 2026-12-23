-- Rollback for Version 6: L10.4 NIFTY index-point shadow paper trades
-- Drops only the paper_shadow_trades table created by migration 006.
-- Does not touch trades, trade_signals, trade_events, or daily_risk_state.

BEGIN;

DROP INDEX IF EXISTS idx_paper_shadow_trades_session;
DROP TABLE IF EXISTS paper_shadow_trades;

COMMIT;
