-- Rollback for Version 10: NIFTY options paper trading (DRAFT, NOT RUN)
-- Removes only objects created by migration 010, dependents first. Not run on any database.

BEGIN;

DROP TABLE IF EXISTS options_trade_events;
DROP INDEX IF EXISTS options_one_open_position;
DROP TABLE IF EXISTS options_paper_trades;
DROP TABLE IF EXISTS options_candidates;
DROP SEQUENCE IF EXISTS options_trade_number_seq;

COMMIT;
