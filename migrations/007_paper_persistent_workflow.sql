-- Version 7: L10.4 persistent paper-trading workflow
-- STATUS: DRAFT v4 - D-3, D-5 and A-2 remediation (F1, F2, F3) IMPLEMENTED.
--         A-2 approval NOT YET GIVEN. A-1 approved. NOT APPLIED TO trading_desk.
--         Verified ONLY in a disposable local cluster (see docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md).
--
-- Purpose: persist paper signals, their decisions, open and reconciling paper
-- positions, append-only lifecycle events, runner restart state, feed/reconciliation
-- incidents, operator-authorised abandonment, and persisted daily reports.
-- Completed trades remain in paper_shadow_trades (migration 006) and are referenced, never copied.
--
-- Properties:
--   * Additive: creates new tables, one view, two functions and triggers. Alters nothing existing.
--   * Transactional: one BEGIN/COMMIT. Any failure leaves the database unchanged.
--   * Fail-fast: no IF NOT EXISTS. If any object already exists, or 006 is missing,
--     the migration raises and changes nothing.
--   * Index points only. No rupee column exists in any table created here.
--   * Canonical identity: symbol is constrained to 'NIFTY' and references instruments(symbol).
--   * Abandonment (D-5) is terminal, operator-authorised, audited in paper_trade_events.details,
--     and enforced at commit by a deferred constraint trigger.

BEGIN;

-- Preconditions. Run before any DDL; any RAISE aborts the whole transaction.
DO $precheck$
BEGIN
    IF to_regclass('public.paper_shadow_trades') IS NULL THEN
        RAISE EXCEPTION 'migration 007 requires migration 006 (paper_shadow_trades); not applied';
    END IF;
    IF to_regclass('public.instruments') IS NULL THEN
        RAISE EXCEPTION 'migration 007 requires table instruments; not applied';
    END IF;
    IF to_regclass('public.paper_signals') IS NOT NULL
       OR to_regclass('public.paper_signal_decisions') IS NOT NULL
       OR to_regclass('public.paper_positions') IS NOT NULL
       OR to_regclass('public.paper_trade_events') IS NOT NULL
       OR to_regclass('public.paper_runner_state') IS NOT NULL
       OR to_regclass('public.paper_feed_incidents') IS NOT NULL
       OR to_regclass('public.paper_daily_reports') IS NOT NULL
       OR to_regclass('public.paper_abandoned_conflicts') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 007 objects already exist; refusing to apply over them';
    END IF;
    IF to_regprocedure('public.paper_append_only_guard()') IS NOT NULL
       OR to_regprocedure('public.paper_abandonment_consistency()') IS NOT NULL
       OR to_regprocedure('public.paper_position_transition_check()') IS NOT NULL
       OR to_regprocedure('public.paper_event_transition_check()') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 007 functions already exist; refusing to apply over them';
    END IF;
END
$precheck$;

-- 1. paper_signals: immutable definition of each signal (D-3: append-only, see triggers).
--    signal_key is the same value later stored as signal_id in paper_shadow_trades.
CREATE TABLE paper_signals (
    signal_key              VARCHAR(128)  NOT NULL,
    symbol                  VARCHAR(30)   NOT NULL,
    session_date            DATE          NOT NULL,
    direction               VARCHAR(5)    NOT NULL,
    signal_time             TIMESTAMPTZ   NOT NULL,
    registered_at           TIMESTAMPTZ   NOT NULL,
    stop_distance_points    NUMERIC(18,4) NOT NULL,
    target_distance_points  NUMERIC(18,4) NOT NULL,
    content_hash            CHAR(64)      NOT NULL,
    source                  VARCHAR(64)   NOT NULL,
    created_at              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_signals PRIMARY KEY (signal_key),
    CONSTRAINT fk_paper_signals_symbol FOREIGN KEY (symbol) REFERENCES instruments (symbol),
    CONSTRAINT uq_paper_signals_session_content UNIQUE (session_date, content_hash),
    CONSTRAINT chk_paper_signals_symbol CHECK (symbol = 'NIFTY'),
    CONSTRAINT chk_paper_signals_direction CHECK (direction IN ('LONG', 'SHORT')),
    CONSTRAINT chk_paper_signals_distances CHECK (stop_distance_points > 0 AND target_distance_points > 0),
    CONSTRAINT chk_paper_signals_registered CHECK (registered_at >= signal_time)
);

-- 2. paper_signal_decisions: exactly one final decision per signal. Append-only.
CREATE TABLE paper_signal_decisions (
    decision_id       BIGINT       GENERATED ALWAYS AS IDENTITY,
    signal_key        VARCHAR(128) NOT NULL,
    observation_time  TIMESTAMPTZ  NOT NULL,
    decision          VARCHAR(12)  NOT NULL,
    reason_code       VARCHAR(64)  NOT NULL,
    feed_state        VARCHAR(40)  NOT NULL,
    details           JSONB,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_signal_decisions PRIMARY KEY (decision_id),
    CONSTRAINT uq_paper_signal_decisions_signal UNIQUE (signal_key),
    CONSTRAINT fk_paper_signal_decisions_signal FOREIGN KEY (signal_key) REFERENCES paper_signals (signal_key),
    CONSTRAINT chk_paper_signal_decisions_decision CHECK (decision IN ('ACCEPTED', 'REJECTED'))
);

-- 3. paper_feed_incidents: feed-health and reconciliation incidents. Mutable open/resolved record.
--    Created before paper_positions because paper_positions references it (D-5).
CREATE TABLE paper_feed_incidents (
    incident_id    BIGINT       GENERATED ALWAYS AS IDENTITY,
    incident_key   VARCHAR(192) NOT NULL,
    session_date   DATE         NOT NULL,
    incident_kind  VARCHAR(24)  NOT NULL,
    incident_type  VARCHAR(48)  NOT NULL,
    started_at     TIMESTAMPTZ  NOT NULL,
    resolved_at    TIMESTAMPTZ,
    status         VARCHAR(12)  NOT NULL DEFAULT 'OPEN',
    details        JSONB,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_feed_incidents PRIMARY KEY (incident_id),
    CONSTRAINT uq_paper_feed_incidents_key UNIQUE (incident_key),
    CONSTRAINT chk_paper_feed_incidents_kind CHECK (incident_kind IN ('FEED_HEALTH', 'RECONCILIATION', 'DATA_QUALITY')),
    CONSTRAINT chk_paper_feed_incidents_status CHECK (status IN ('OPEN', 'RESOLVED')),
    CONSTRAINT chk_paper_feed_incidents_resolution CHECK ((status = 'RESOLVED') = (resolved_at IS NOT NULL)),
    CONSTRAINT chk_paper_feed_incidents_order CHECK (resolved_at IS NULL OR resolved_at >= started_at)
);

-- At most one open incident of a given kind and type per session (duplicate prevention after reconnect).
CREATE UNIQUE INDEX uq_paper_feed_incidents_one_open
    ON paper_feed_incidents (session_date, incident_kind, incident_type)
    WHERE status = 'OPEN';

-- 4. paper_positions: state of each position. Active states are OPEN and RECONCILE_REQUIRED.
--    Terminal states are CLOSED (linked to a completed trade in paper_shadow_trades) and
--    ABANDONED (operator-authorised, linked to the incident that was resolved; no trade, no price).
--    Terminal rows are immutable (trigger below). Exit price and P&L live only in paper_shadow_trades.
CREATE TABLE paper_positions (
    position_id           BIGINT        GENERATED ALWAYS AS IDENTITY,
    signal_key            VARCHAR(128)  NOT NULL,
    symbol                VARCHAR(30)   NOT NULL,
    session_date          DATE          NOT NULL,
    direction             VARCHAR(5)    NOT NULL,
    state                 VARCHAR(24)   NOT NULL,
    entry_time            TIMESTAMPTZ   NOT NULL,
    entry_price           NUMERIC(18,4) NOT NULL,
    stop_price            NUMERIC(18,4) NOT NULL,
    target_price          NUMERIC(18,4) NOT NULL,
    last_observation_time TIMESTAMPTZ   NOT NULL,
    closed_trade_id       BIGINT,
    closed_at             TIMESTAMPTZ,            -- terminal time: CLOSED or ABANDONED
    abandoned_incident_id BIGINT,
    created_at            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_positions PRIMARY KEY (position_id),
    CONSTRAINT uq_paper_positions_signal UNIQUE (signal_key),
    CONSTRAINT uq_paper_positions_closed_trade UNIQUE (closed_trade_id),
    CONSTRAINT uq_paper_positions_abandoned_incident UNIQUE (abandoned_incident_id),
    CONSTRAINT fk_paper_positions_signal FOREIGN KEY (signal_key) REFERENCES paper_signals (signal_key),
    CONSTRAINT fk_paper_positions_symbol FOREIGN KEY (symbol) REFERENCES instruments (symbol),
    CONSTRAINT fk_paper_positions_closed_trade FOREIGN KEY (closed_trade_id) REFERENCES paper_shadow_trades (trade_id),
    CONSTRAINT fk_paper_positions_abandoned_incident FOREIGN KEY (abandoned_incident_id) REFERENCES paper_feed_incidents (incident_id),
    CONSTRAINT chk_paper_positions_symbol CHECK (symbol = 'NIFTY'),
    CONSTRAINT chk_paper_positions_direction CHECK (direction IN ('LONG', 'SHORT')),
    CONSTRAINT chk_paper_positions_state CHECK (state IN ('OPEN', 'RECONCILE_REQUIRED', 'CLOSED', 'ABANDONED')),
    -- A position is CLOSED exactly when it is linked to a completed trade.
    CONSTRAINT chk_paper_positions_closed_link CHECK (
        (state = 'CLOSED') = (closed_trade_id IS NOT NULL AND closed_at IS NOT NULL)
    ),
    -- A position is ABANDONED exactly when it carries an incident reference and a terminal time,
    -- and has no completed trade. No price or P&L can be attached to an abandoned position.
    CONSTRAINT chk_paper_positions_abandoned CHECK (
        (state = 'ABANDONED') = (abandoned_incident_id IS NOT NULL AND closed_at IS NOT NULL AND closed_trade_id IS NULL)
    ),
    -- Stop and target must sit on the correct sides of the fill for the direction.
    CONSTRAINT chk_paper_positions_levels CHECK (
        (direction = 'LONG'  AND stop_price < entry_price AND target_price > entry_price)
        OR
        (direction = 'SHORT' AND stop_price > entry_price AND target_price < entry_price)
    )
);

-- At most one ACTIVE (OPEN or RECONCILE_REQUIRED) position per symbol. ABANDONED and CLOSED rows
-- are excluded, so an authorised abandonment frees the symbol as soon as it commits.
CREATE UNIQUE INDEX uq_paper_positions_one_active_per_symbol
    ON paper_positions (symbol)
    WHERE state IN ('OPEN', 'RECONCILE_REQUIRED');

CREATE INDEX idx_paper_positions_session_state
    ON paper_positions (session_date, state);

-- 5. paper_trade_events: append-only lifecycle history. Carries transitions, not prices.
--    The ABANDONED event is the authoritative audit record of the operator's decision:
--    operator_id, reason_code and reason_text are stored in details (no duplicate columns).
--    The incident reference lives once, as paper_positions.abandoned_incident_id.
CREATE TABLE paper_trade_events (
    event_id     BIGINT       GENERATED ALWAYS AS IDENTITY,
    event_key    VARCHAR(192) NOT NULL,
    signal_key   VARCHAR(128) NOT NULL,
    event_type   VARCHAR(40)  NOT NULL,
    event_time   TIMESTAMPTZ  NOT NULL,
    state_after  VARCHAR(24)  NOT NULL,
    trade_id     BIGINT,
    details      JSONB,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_trade_events PRIMARY KEY (event_id),
    CONSTRAINT uq_paper_trade_events_key UNIQUE (event_key),
    CONSTRAINT fk_paper_trade_events_signal FOREIGN KEY (signal_key) REFERENCES paper_signals (signal_key),
    CONSTRAINT fk_paper_trade_events_trade FOREIGN KEY (trade_id) REFERENCES paper_shadow_trades (trade_id),
    CONSTRAINT chk_paper_trade_events_type CHECK (event_type IN (
        'ENTRY', 'EXIT', 'RECONCILE_REQUIRED', 'RECONCILED', 'RECOVERED', 'ABANDONED'
    )),
    CONSTRAINT chk_paper_trade_events_state CHECK (state_after IN ('OPEN', 'RECONCILE_REQUIRED', 'CLOSED', 'ABANDONED')),
    -- EXIT events, and only EXIT events, reference the completed trade.
    CONSTRAINT chk_paper_trade_events_exit_trade CHECK (
        (event_type = 'EXIT') = (trade_id IS NOT NULL)
    ),
    -- ABANDONED is the only event that sets state ABANDONED, and vice versa.
    CONSTRAINT chk_paper_trade_events_abandoned_state CHECK (
        (state_after = 'ABANDONED') = (event_type = 'ABANDONED')
    ),
    -- Audit content of an abandonment. COALESCE makes a NULL value fail the check instead of passing it.
    CONSTRAINT chk_paper_trade_events_abandon_audit CHECK (
        event_type <> 'ABANDONED' OR (
            details IS NOT NULL
            AND details ? 'operator_id'
            AND details ? 'reason_code'
            AND details ? 'reason_text'
            AND COALESCE(length(btrim(details->>'operator_id')) > 0, false)
            AND COALESCE(length(btrim(details->>'reason_text')) > 0, false)
            AND COALESCE((details->>'reason_code') IN ('PERSISTENT_NO_BARS', 'UNRESOLVABLE_DATA_GAP', 'OPERATOR_DECISION'), false)
        )
    ),
    -- Each event type maps to exactly one state. RECOVERED has no defined position transition
    -- in this lifecycle, so it cannot be recorded until one is defined.
    CONSTRAINT chk_paper_trade_events_type_state CHECK (
        (event_type IN ('ENTRY', 'RECONCILED') AND state_after = 'OPEN')
        OR (event_type = 'RECONCILE_REQUIRED' AND state_after = 'RECONCILE_REQUIRED')
        OR (event_type = 'EXIT' AND state_after = 'CLOSED')
        OR (event_type = 'ABANDONED' AND state_after = 'ABANDONED')
    )
);

CREATE INDEX idx_paper_trade_events_signal
    ON paper_trade_events (signal_key, event_id);

-- 6. paper_runner_state: one row per session. Mutable restart checkpoint.
CREATE TABLE paper_runner_state (
    session_date            DATE         NOT NULL,
    symbol                  VARCHAR(30)  NOT NULL,
    last_processed_bar_time TIMESTAMPTZ,
    feed_state              VARCHAR(40)  NOT NULL DEFAULT 'UNKNOWN',
    reconciliation_state    VARCHAR(24)  NOT NULL DEFAULT 'CLEAN',
    run_status              VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE',
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_runner_state PRIMARY KEY (session_date),
    CONSTRAINT fk_paper_runner_state_symbol FOREIGN KEY (symbol) REFERENCES instruments (symbol),
    CONSTRAINT chk_paper_runner_state_symbol CHECK (symbol = 'NIFTY'),
    CONSTRAINT chk_paper_runner_state_reconciliation CHECK (
        reconciliation_state IN ('CLEAN', 'RECONCILE_REQUIRED', 'RECONCILED')
    ),
    CONSTRAINT chk_paper_runner_state_run_status CHECK (run_status IN ('ACTIVE', 'COMPLETED', 'HALTED'))
);

-- 7. paper_daily_reports: derived, regenerable report cache. Index points only.
CREATE TABLE paper_daily_reports (
    session_date       DATE        NOT NULL,
    unit               VARCHAR(20) NOT NULL DEFAULT 'INDEX_POINTS',
    report_payload     JSONB       NOT NULL,
    source_fingerprint CHAR(64)    NOT NULL,
    generated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_daily_reports PRIMARY KEY (session_date),
    CONSTRAINT chk_paper_daily_reports_unit CHECK (unit = 'INDEX_POINTS')
);

-- 8. Functions.

-- 8a. Append-only guard. Raises unconditionally; attached to tables and to terminal rows.
CREATE FUNCTION paper_append_only_guard() RETURNS trigger
LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION 'paper_append_only: % on % is not permitted', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END;
$guard$;

-- 8b. Commit-time checks (A-2 remediation). Each compares a row's xmin with the current
--     transaction id (low 32 bits), so only rows written by THIS transaction count.
--     Limitation: rows written inside a SAVEPOINT carry a sub-transaction id and are not
--     recognised. The runner must not wrap lifecycle writes in savepoints. A failure is safe:
--     the transaction is refused and rolled back.

-- ABANDONED: the ABANDONED event and a resolved RECONCILIATION incident must be in the same transaction.
CREATE FUNCTION paper_abandonment_consistency() RETURNS trigger
LANGUAGE plpgsql AS $abandon$
DECLARE
    cur_xid bigint := (pg_current_xact_id()::text::bigint % 4294967296);
BEGIN
    IF NEW.state = 'ABANDONED' THEN
        IF NOT EXISTS (
            SELECT 1 FROM paper_trade_events e
            WHERE e.signal_key = NEW.signal_key
              AND e.event_type = 'ABANDONED'
              AND e.state_after = 'ABANDONED'
              AND e.xmin::text::bigint = cur_xid
        ) THEN
            RAISE EXCEPTION 'abandonment of % lacks its ABANDONED event in the same transaction', NEW.signal_key;
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM paper_feed_incidents i
            WHERE i.incident_id = NEW.abandoned_incident_id
              AND i.incident_kind = 'RECONCILIATION'
              AND i.status = 'RESOLVED'
        ) THEN
            RAISE EXCEPTION 'abandonment of % lacks a resolved RECONCILIATION incident', NEW.signal_key;
        END IF;
    END IF;
    RETURN NULL;
END;
$abandon$;

-- Position-state transitions. The lifecycle is:
--   (insert) -> OPEN                      requires ENTRY           (state OPEN)
--   OPEN -> RECONCILE_REQUIRED            requires RECONCILE_REQUIRED
--   RECONCILE_REQUIRED -> OPEN            requires RECONCILED      (state OPEN)
--   OPEN -> CLOSED                        requires EXIT            (normal stop/target exit)
--   RECONCILE_REQUIRED -> CLOSED          requires EXIT
--   RECONCILE_REQUIRED -> ABANDONED       requires ABANDONED       (operator-authorised)
--   any other change, including OPEN -> ABANDONED, is refused. CLOSED and ABANDONED are terminal.
--   An UPDATE that does not change state (e.g. last_observation_time) needs no event.
CREATE FUNCTION paper_position_transition_check() RETURNS trigger
LANGUAGE plpgsql AS $pos_tx$
DECLARE
    cur_xid        bigint := (pg_current_xact_id()::text::bigint % 4294967296);
    required_event text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state <> 'OPEN' THEN
            RAISE EXCEPTION 'position % must be created OPEN, not %', NEW.signal_key, NEW.state;
        END IF;
        required_event := 'ENTRY';
    ELSIF NEW.state IS NOT DISTINCT FROM OLD.state THEN
        RETURN NULL;
    ELSIF OLD.state = 'OPEN' AND NEW.state = 'RECONCILE_REQUIRED' THEN
        required_event := 'RECONCILE_REQUIRED';
    ELSIF OLD.state = 'RECONCILE_REQUIRED' AND NEW.state = 'OPEN' THEN
        required_event := 'RECONCILED';
    ELSIF OLD.state IN ('OPEN', 'RECONCILE_REQUIRED') AND NEW.state = 'CLOSED' THEN
        required_event := 'EXIT';
    ELSIF OLD.state = 'RECONCILE_REQUIRED' AND NEW.state = 'ABANDONED' THEN
        required_event := 'ABANDONED';
    ELSE
        RAISE EXCEPTION 'illegal position transition % -> % for %', OLD.state, NEW.state, NEW.signal_key;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM paper_trade_events e
        WHERE e.signal_key = NEW.signal_key
          AND e.event_type = required_event
          AND e.state_after = NEW.state
          AND e.xmin::text::bigint = cur_xid
    ) THEN
        RAISE EXCEPTION 'position % transition to % lacks its % event in the same transaction',
            NEW.signal_key, NEW.state, required_event;
    END IF;
    RETURN NULL;
END;
$pos_tx$;

-- Lifecycle events. An event must belong to a position change made in the same transaction, and
-- its state must lead to the position's state at COMMIT (directly, or through a later event in the
-- same transaction). This permits multi-step transactions such as OPEN -> RECONCILE_REQUIRED -> CLOSED.
CREATE FUNCTION paper_event_transition_check() RETURNS trigger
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

-- 9. Triggers.

-- D-3: paper_signals is append-only.
CREATE TRIGGER trg_paper_signals_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_signals
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_signals_no_truncate
    BEFORE TRUNCATE ON paper_signals
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

-- Decisions and events are append-only.
CREATE TRIGGER trg_paper_signal_decisions_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_signal_decisions
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_signal_decisions_no_truncate
    BEFORE TRUNCATE ON paper_signal_decisions
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_trade_events_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_trade_events
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_trade_events_no_truncate
    BEFORE TRUNCATE ON paper_trade_events
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

-- Terminal positions (CLOSED or ABANDONED) are immutable and cannot be deleted.
-- Active positions (OPEN, RECONCILE_REQUIRED) remain mutable for legitimate state transitions.
CREATE TRIGGER trg_paper_positions_terminal_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_positions
    FOR EACH ROW WHEN (OLD.state IN ('CLOSED', 'ABANDONED'))
    EXECUTE FUNCTION paper_append_only_guard();

-- Positions are durable history: no statement may truncate the table.
CREATE TRIGGER trg_paper_positions_no_truncate
    BEFORE TRUNCATE ON paper_positions
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

-- Deferred: an ABANDONED state must be accompanied by its event and resolved incident at COMMIT.
CREATE CONSTRAINT TRIGGER trg_paper_positions_abandonment_consistency
    AFTER INSERT OR UPDATE OF state ON paper_positions
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION paper_abandonment_consistency();

-- Deferred: every position-state transition has its lifecycle event in the same transaction.
CREATE CONSTRAINT TRIGGER trg_paper_positions_transition_events
    AFTER INSERT OR UPDATE ON paper_positions
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION paper_position_transition_check();

-- Deferred: every lifecycle event belongs to a position transition in the same transaction.
CREATE CONSTRAINT TRIGGER trg_paper_trade_events_transition_consistency
    AFTER INSERT ON paper_trade_events
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION paper_event_transition_check();

-- 10. Late-arrival audit view (D-5 requirement 6). Read-only; flags, never converts.
--     Lists completed trades in migration 006 that were written for a signal whose position was
--     ABANDONED. Migration 006 is not modified, so the database cannot block such an insert;
--     this view makes it visible for audit and for the daily report.
CREATE VIEW paper_abandoned_conflicts AS
SELECT p.position_id,
       p.signal_key,
       p.abandoned_incident_id,
       t.trade_id   AS late_trade_id,
       t.exit_time  AS late_exit_time,
       t.exit_reason AS late_exit_reason
FROM paper_positions p
JOIN paper_shadow_trades t ON t.signal_id = p.signal_key
WHERE p.state = 'ABANDONED';

COMMIT;
