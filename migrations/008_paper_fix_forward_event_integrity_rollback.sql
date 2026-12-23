-- Rollback for Version 8: restores the migration 007 definitions exactly.
-- STATUS: DRAFT v1 - NOT RUN ON trading_desk.
-- Removes: trigger trg_paper_positions_record_transition and function paper_record_transition(),
-- and restores the 007 body of paper_event_transition_check(). Tables and data are not touched.
-- Migration 006 and migration 007 objects are not dropped by this file.

BEGIN;

DO $precheck$
BEGIN
    IF to_regprocedure('public.paper_record_transition()') IS NULL THEN
        RAISE EXCEPTION 'rollback 008 refused: migration 008 is not applied (paper_record_transition missing)';
    END IF;
END
$precheck$;

DROP TRIGGER IF EXISTS trg_paper_positions_record_transition ON paper_positions;
DROP FUNCTION IF EXISTS paper_record_transition();

CREATE OR REPLACE FUNCTION paper_event_transition_check() RETURNS trigger
LANGUAGE plpgsql AS $evt_tx$
DECLARE
    cur_xid       bigint := (pg_current_xact_id()::text::bigint % 4294967296);
    current_state VARCHAR(24);
BEGIN
    SELECT p.state INTO current_state FROM paper_positions p WHERE p.signal_key = NEW.signal_key;
    IF current_state IS NULL THEN
        RAISE EXCEPTION 'event % lacks a position for %', NEW.event_key, NEW.signal_key;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM paper_positions p
        WHERE p.signal_key = NEW.signal_key AND p.xmin::text::bigint = cur_xid
    ) THEN
        RAISE EXCEPTION 'event % (%) lacks a matching position transition in the same transaction',
            NEW.event_key, NEW.event_type;
    END IF;
    IF NEW.state_after <> current_state AND NOT EXISTS (
        SELECT 1 FROM paper_trade_events e
        WHERE e.signal_key = NEW.signal_key
          AND e.state_after = current_state
          AND e.xmin::text::bigint = cur_xid
    ) THEN
        RAISE EXCEPTION 'event % (%) does not lead to position state % in the same transaction',
            NEW.event_key, NEW.event_type, current_state;
    END IF;
    RETURN NULL;
END;
$evt_tx$;

COMMIT;
