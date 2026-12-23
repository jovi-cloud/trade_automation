-- Version 8: L10.4 A-2 remediation, fix forward (orphan lifecycle events).
-- STATUS: DRAFT v1 - NOT APPLIED TO trading_desk. Requires migration 007 (already applied to trading_desk).
--         Production application needs explicit approval. Verified ONLY in the disposable cluster.
--
-- Defect fixed: paper_event_transition_check() accepted an event when some event in the same
-- transaction carried the position's current state. A position opened in the same transaction
-- (ENTRY event) therefore let an orphan ABANDONED or RECONCILE_REQUIRED event commit with no
-- position transition behind it.
--
-- Fix (no table changes, no data changes):
--   1. paper_record_transition(): an IMMEDIATE row trigger on paper_positions records every
--      state transition in a transaction-local setting ("paper.tx_transitions"). Illegal
--      transitions are refused at once.
--   2. paper_event_transition_check() is replaced. An event is accepted only if the number of
--      matching events written in this transaction does not exceed the number of matching
--      transitions recorded in it (type and state, per signal). Duplicates are counted.
--
-- Properties:
--   * Additive except for the body replacement of paper_event_transition_check().
--   * Transactional: one BEGIN/COMMIT.
--   * Fail-fast: refuses to run unless 007 is present and 008 is absent.

BEGIN;

DO $precheck$
BEGIN
    IF to_regclass('public.paper_positions') IS NULL OR to_regclass('public.paper_trade_events') IS NULL THEN
        RAISE EXCEPTION 'migration 008 requires migration 007 (paper_positions, paper_trade_events); not applied';
    END IF;
    IF to_regprocedure('public.paper_record_transition()') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 008 already applied (paper_record_transition exists); refusing to apply again';
    END IF;
END
$precheck$;

-- 1. Record each state transition made by this transaction. Immediate, so the record exists
--    before COMMIT. Signal keys may not contain the separators used in the record.
CREATE FUNCTION paper_record_transition() RETURNS trigger
LANGUAGE plpgsql AS $rec$
DECLARE
    ev_type text;
    entry   text;
BEGIN
    IF NEW.signal_key LIKE '%|%' OR NEW.signal_key LIKE '%;%' THEN
        RAISE EXCEPTION 'signal key % contains a reserved character (| or ;)', NEW.signal_key;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.state <> 'OPEN' THEN
            RAISE EXCEPTION 'position % must be created OPEN, not %', NEW.signal_key, NEW.state;
        END IF;
        ev_type := 'ENTRY';
    ELSIF NEW.state IS NOT DISTINCT FROM OLD.state THEN
        RETURN NULL;
    ELSIF OLD.state = 'OPEN' AND NEW.state = 'RECONCILE_REQUIRED' THEN
        ev_type := 'RECONCILE_REQUIRED';
    ELSIF OLD.state = 'RECONCILE_REQUIRED' AND NEW.state = 'OPEN' THEN
        ev_type := 'RECONCILED';
    ELSIF OLD.state IN ('OPEN', 'RECONCILE_REQUIRED') AND NEW.state = 'CLOSED' THEN
        ev_type := 'EXIT';
    ELSIF OLD.state = 'RECONCILE_REQUIRED' AND NEW.state = 'ABANDONED' THEN
        ev_type := 'ABANDONED';
    ELSE
        RAISE EXCEPTION 'illegal position transition % -> % for %', OLD.state, NEW.state, NEW.signal_key;
    END IF;
    entry := ';' || NEW.signal_key || '|' || ev_type || '|' || NEW.state || ';';
    PERFORM set_config('paper.tx_transitions',
                       coalesce(current_setting('paper.tx_transitions', true), '') || entry, true);
    RETURN NULL;
END;
$rec$;

CREATE TRIGGER trg_paper_positions_record_transition
    AFTER INSERT OR UPDATE OF state ON paper_positions
    FOR EACH ROW EXECUTE FUNCTION paper_record_transition();

-- 2. Replace the event check (body only). Deferred, evaluated at COMMIT.
CREATE OR REPLACE FUNCTION paper_event_transition_check() RETURNS trigger
LANGUAGE plpgsql AS $evt_tx$
DECLARE
    cur_xid  bigint := (pg_current_xact_id()::text::bigint % 4294967296);
    rec      text := coalesce(current_setting('paper.tx_transitions', true), '');
    needed   text := ';' || NEW.signal_key || '|' || NEW.event_type || '|' || NEW.state_after || ';';
    recorded integer;
    written  integer;
BEGIN
    -- Occurrences of this (signal, type, state) transition recorded in this transaction.
    recorded := (length(rec) - length(replace(rec, needed, ''))) / length(needed);
    -- Events of the same (signal, type, state) written by this transaction.
    SELECT count(*) INTO written
    FROM paper_trade_events e
    WHERE e.signal_key = NEW.signal_key
      AND e.event_type = NEW.event_type
      AND e.state_after = NEW.state_after
      AND e.xmin::text::bigint = cur_xid;
    IF written > recorded THEN
        RAISE EXCEPTION 'event % (%) lacks a matching position transition in the same transaction',
            NEW.event_key, NEW.event_type;
    END IF;
    RETURN NULL;
END;
$evt_tx$;

COMMIT;
