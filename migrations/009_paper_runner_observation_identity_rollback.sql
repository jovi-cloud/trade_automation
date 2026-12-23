-- Rollback for Version 9: removes the observation identity columns.
-- STATUS: DRAFT v1 - NOT RUN ON trading_desk.
-- Refused while any session has a processed observation, because removing the identity would
-- make that observation's replay unverifiable. Also restores 008 behaviour exactly (no other objects touched).

BEGIN;

DO $precheck$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'paper_runner_state'
                     AND column_name = 'last_observation_fingerprint') THEN
        RAISE EXCEPTION 'rollback 009 refused: migration 009 is not applied';
    END IF;
    IF EXISTS (SELECT 1 FROM paper_runner_state WHERE last_processed_bar_time IS NOT NULL) THEN
        RAISE EXCEPTION 'rollback 009 refused: a session has a processed observation; its identity would be lost';
    END IF;
END
$precheck$;

ALTER TABLE paper_runner_state
    DROP CONSTRAINT IF EXISTS chk_paper_runner_state_fingerprint_hex,
    DROP CONSTRAINT IF EXISTS chk_paper_runner_state_identity,
    DROP COLUMN IF EXISTS last_observation_payload,
    DROP COLUMN IF EXISTS last_observation_fingerprint;

COMMIT;
