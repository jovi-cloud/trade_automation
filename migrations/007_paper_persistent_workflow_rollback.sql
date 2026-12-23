-- Rollback for Version 7: L10.4 persistent paper-trading workflow
-- STATUS: DRAFT v4 (A-2 remediation) - NOT RUN ON trading_desk.
--         Executed and verified ONLY in a disposable local cluster (see
--         docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md, Sections 15-16).
--
-- Removes only objects created by migration 007, dependents first.
-- Triggers are dropped with their tables. DROP TABLE does not fire row or
-- statement triggers, so none of the append-only or terminal guards block this rollback.
-- Migration 006 (paper_shadow_trades) and all L1-L10.2 objects are not touched.
--
-- Dependency order: paper_positions references paper_feed_incidents, so positions are
-- dropped BEFORE incidents. The view depends on paper_positions and paper_shadow_trades,
-- so it is dropped first.
--
-- Safety: refuses to run while any paper position is still active (OPEN or
-- RECONCILE_REQUIRED). ABANDONED and CLOSED rows are not active and do not block rollback,
-- but rollback deletes them. Take a logical dump first if the history must be kept.

BEGIN;

DO $precheck$
BEGIN
    IF to_regclass('public.paper_shadow_trades') IS NULL THEN
        RAISE EXCEPTION 'rollback 007 refused: migration 006 table paper_shadow_trades is missing';
    END IF;
    -- Nested so the query is never evaluated when the table is already gone (re-run case).
    IF to_regclass('public.paper_positions') IS NOT NULL THEN
        IF EXISTS (
            SELECT 1 FROM paper_positions
            WHERE state IN ('OPEN', 'RECONCILE_REQUIRED')
        ) THEN
            RAISE EXCEPTION 'rollback 007 refused: active paper positions exist; close or reconcile them first';
        END IF;
    END IF;
END
$precheck$;

DROP VIEW IF EXISTS paper_abandoned_conflicts;

DROP TABLE IF EXISTS paper_daily_reports;
DROP TABLE IF EXISTS paper_runner_state;
DROP TABLE IF EXISTS paper_trade_events;
DROP TABLE IF EXISTS paper_positions;        -- references paper_feed_incidents and paper_signals
DROP TABLE IF EXISTS paper_feed_incidents;   -- referenced by paper_positions, so dropped after it
DROP TABLE IF EXISTS paper_signal_decisions;
DROP TABLE IF EXISTS paper_signals;

DROP FUNCTION IF EXISTS paper_abandonment_consistency();
DROP FUNCTION IF EXISTS paper_position_transition_check();
DROP FUNCTION IF EXISTS paper_event_transition_check();
DROP FUNCTION IF EXISTS paper_append_only_guard();

COMMIT;
