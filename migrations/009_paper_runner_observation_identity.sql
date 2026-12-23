-- Version 9: L10.4.1 observation identity (additive).
-- STATUS: DRAFT v1 - NOT APPLIED TO trading_desk. Requires migration 008 (applied to trading_desk).
--         Production application needs explicit approval.
--
-- Adds the identity of the last processed observation to paper_runner_state, so a repeated
-- timestamp can be compared with the stored candle after a restart:
--   last_observation_fingerprint  CHAR(64)  SHA-256 of the canonical observation (observation.py)
--   last_observation_payload      JSONB     canonical fields, kept for conflict diagnostics
--
-- Precheck: refuses when any session already has a processed observation. Such an observation
-- has no stored identity and cannot be verified, so it must not be guessed at.
-- Additive: no existing column, constraint, trigger or row is altered. paper_runner_state has no triggers.

BEGIN;

DO $precheck$
BEGIN
    IF to_regclass('public.paper_runner_state') IS NULL THEN
        RAISE EXCEPTION 'migration 009 requires paper_runner_state (migration 007); not applied';
    END IF;
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'paper_runner_state'
                 AND column_name = 'last_observation_fingerprint') THEN
        RAISE EXCEPTION 'migration 009 already applied (last_observation_fingerprint exists); refusing to apply again';
    END IF;
    IF EXISTS (SELECT 1 FROM paper_runner_state WHERE last_processed_bar_time IS NOT NULL) THEN
        RAISE EXCEPTION 'migration 009 refused: a session has a processed observation without a stored identity';
    END IF;
END
$precheck$;

ALTER TABLE paper_runner_state
    ADD COLUMN last_observation_fingerprint CHAR(64),
    ADD COLUMN last_observation_payload     JSONB,
    ADD CONSTRAINT chk_paper_runner_state_identity CHECK (
        (last_processed_bar_time IS NULL) = (last_observation_fingerprint IS NULL)
        AND (last_observation_fingerprint IS NULL) = (last_observation_payload IS NULL)
    ),
    ADD CONSTRAINT chk_paper_runner_state_fingerprint_hex CHECK (
        last_observation_fingerprint IS NULL OR last_observation_fingerprint ~ '^[0-9a-f]{64}$'
    );

COMMIT;
