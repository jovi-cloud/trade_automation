# QORVEX M2.0 Target Data Architecture

**Design Goal:** Avoid duplicating `trading_desk` and `nifty_market_ops` while enforcing point-in-time identity, corporate-action references, licensing metadata, and causal timestamps. (No tables or migrations created in M2.0.)

## 1. Role Separation Between Existing Databases
- **`nifty_market_ops` (Operational Real-Time Buffer):** Dedicated exclusively to live collector ingestion (`1m`/`5m` completed index/VIX/sector bars) and low-latency reads by `PaperEngineService`.
- **`trading_desk` (Authoritative Research & Historical Store):** Houses multi-year historical bars, point-in-time constituent membership, sector mappings, corporate actions, macro observations, and reproducible research datasets.

## 2. Proposed Logical Entities (for Future M2.1–M2.5 Migrations)
1. `instrument_master` (`instrument_uid`, `isin`, `exchange`, `symbol`, `asset_class`, `sector_code`, `effective_from`, `effective_to`).
2. `index_constituent_membership` (`index_symbol`, `instrument_uid`, `weight`, `free_float_factor`, `effective_from`, `effective_to`, `source_id`, `provenance`).
3. `corporate_actions` (`instrument_uid`, `ex_date`, `action_type`, `adjustment_factor`, `source_id`).
4. `macro_observations` (`series_id`, `observation_period`, `release_timestamp`, `revision_timestamp`, `value`, `unit`, `source_id`).
5. `ingestion_batches` (`batch_id`, `source_id`, `licensing_status`, `checksum_sha256`, `ingested_at`, `row_count`).
