-- AI Trading Desk
-- Forward migration 004: explicit volume availability on market_bars.
-- Additive. Preserves volume BIGINT NOT NULL.

ALTER TABLE market_bars
    ADD COLUMN IF NOT EXISTS volume_status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'market_bars_volume_status_check'
    ) THEN
        ALTER TABLE market_bars
            ADD CONSTRAINT market_bars_volume_status_check
                CHECK (volume_status IN ('AVAILABLE', 'UNAVAILABLE'));
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'market_bars_unavailable_volume_zero_check'
    ) THEN
        ALTER TABLE market_bars
            ADD CONSTRAINT market_bars_unavailable_volume_zero_check
                CHECK (volume_status = 'AVAILABLE' OR volume = 0);
    END IF;
END
$$;
