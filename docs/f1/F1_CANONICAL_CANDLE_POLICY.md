# QORVEX F1 Canonical Candle Policy

Status: **implemented and tested offline (synthetic + disposable PostgreSQL); not activated.** The settlement
policy thresholds below remain a **candidate** policy: they are defaults, not owner-approved finality.

## 1. The mismatch: root cause

Two structural defects made settlement-aware qualification unreliable before this milestone.

1. **Raw store and verified value could diverge permanently.** `market_bars` holds one row per candle and is
   upserted in place by the collector (`src/database/bars.py:17-44`, `_UPSERT_BAR`). A `kite_historical` row may
   overwrite anything, a websocket row may not overwrite a historical one (`:42`). The collector reconciler sweeps
   every 300 s over a 60-minute lookback (`src/integrations/kite/reconciler.py:51`) and only replaces
   **non-historical** rows (`:664`). Once a row is `kite_historical` it is never refetched. If Kite revises a candle
   after that first historical snapshot, the settlement worker settles the revised value while `market_bars`
   keeps the old one forever. The old check (`classify_input_rows` → `VALUE_MISMATCH`) then blocked qualification
   for as long as the candle stayed in the 60 × 5m window (up to 5 hours).
2. **The 1m window was anchored at the newest 1m candle**, which can never be settled under the candidate policy
   (it needs ≥ 120 s age and a second observation ≥ 60 s later), so qualification was effectively impossible.

Secondary defects: a settled candle that kept changing flipped between `CORRECTED` and `SETTLED` and could never
become `SETTLEMENT_UNSTABLE`; observation timestamps were taken at response time, not request time.

## 2. Answers to the ten questions

| # | Question | Answer (code reference) |
|---|---|---|
| 1 | Where is the original candle stored? | `market_bars`, collector-owned, one row per candle, upserted in place (`src/database/bars.py:17`). Every raw value the worker sees is also appended as a `live`/`legacy` observation in `market_bar_observations` (012), and copied into `raw_*` on each canonical version (013). |
| 2 | Where is the verified candle stored? | `market_bar_settlement.settled_*` (012, current lifecycle state) and, since 013, the append-only `market_bar_canonical_versions` table. |
| 3 | How are versions linked? | `market_bar_canonical_versions(symbol, timeframe, bar_time, version)` is unique; version 1 has `reason = initial_settlement`, version n > 1 has `reason = late_correction` and `supersedes_version = n-1` (CHECK constraint). `market_bar_settlement.canonical_version` names the accepted version (composite FK). Both FKs reference the settlement row. |
| 4 | What does qualification compare? | Each of the 60 × 1m and 60 × 5m input candles must be `SETTLED` with a resolvable canonical version equal to the settled value (`src/settlement/canonical.py:126` `classify_row`, `:179` `resolve_window`). Then the engine is re-run on the canonical bars and must agree with the live decision (final decision, setup, risk `APPROVED`, 5m anchor) (`src/settlement/qualification.py:246` `_canonical_check`, `:277` `qualify_decision`). |
| 5 | Which candle does the engine use? | Live analysis uses `market_bars` via `read_ops_completed_bars` (`src/desk_ops/nifty_intelligence.py:230-235`). Indicators come only from the 60 × 5m bars (`:269` `assess_underlying`); 1m only feeds freshness. Qualification re-runs the same engine functions on canonical bars (`src/desk_ops/settled_qualification.py:45` `canonical_evaluator`). |
| 6 | Can a corrected version become canonical without destroying the original? | Yes. A confirmed correction appends version n+1; version n, the raw `market_bars` row and all observations stay (`src/settlement/pg.py:289` `_append_canonical`; append-only triggers; tested in `tests/test_f1_migration_012_pg.py` test_05). |
| 7 | Can the worker safely update or supersede a candle? | The worker never writes `market_bars` or `instruments` (checksum-verified in every disposable test). It inserts versions and moves the pointer forward only (`UPDATE … WHERE canonical_version IS NULL OR canonical_version < new`, `pg.py:281`). Each cycle is one transaction; a failure rolls back everything (test_06). |
| 8 | What happens to a late correction? | The EOD re-check re-observes settled candles; a differing value sets `CORRECTED` (blocks); two identical observations of the new value re-settle it and append `late_correction` version n+1 (tests `ReconcilerCanonicalTests`, PostgreSQL test_05). |
| 9 | Can a settled candle become unstable again? | Yes. `unstable_after_disagreements` (default 3) disagreeing runs after settlement give `SETTLEMENT_UNSTABLE` (`src/settlement/lifecycle.py:168`), which blocks. No new version is appended while unstable. |
| 10 | Do all consumers use the same canonical version? | Yes. Server `/api/decision` and `/api/bars`, the local desktop boundary and the remote desktop boundary all go through `qualify_engine_decision` and `PostgresSettlementInputProvider.bar_settlement` (`pg.py:403`); the read model `market_bars_canonical` exposes the same pointer for SQL readers. Consistency tests: `tests/test_f1_canonical.py` `ConsistencyTests`. |

## 3. The policy

1. **Raw is preserved.** `market_bars` stays the collector's raw record and is never modified by F1. Raw values
   observed by the worker are kept as observations and as `raw_*` on each version.
2. **Every version is preserved.** `market_bar_canonical_versions` is append-only (UPDATE/DELETE/TRUNCATE rejected
   by trigger; the worker role has SELECT/INSERT only).
3. **One accepted version, named unambiguously.** `market_bar_settlement.canonical_version`. The pointer always
   names the latest version; the worker repairs a missing or lagging pointer (e.g. after a restore) without
   creating duplicate versions.
4. **Consumers do not silently disagree.**
   - Qualification uses canonical inputs and re-evaluates the engine on them; the live decision only qualifies
     when the canonical re-evaluation agrees.
   - Display shows `SUPERSEDED` (gold outline, "canonical vN O/H/L/C") when the raw bar differs from the accepted
     value, distinct from lifecycle `CORRECTED` (amber, blocks).
   - Without a canonical evaluator, raw ≠ canonical falls back to the original `VALUE_MISMATCH` → `WAIT`.
     **The mismatch check was not removed.**
5. **Fail closed.** An input is eligible only if `SETTLED` and its canonical version resolves and equals the
   settled value. Otherwise: `PROVISIONAL`, `SETTLEMENT_PENDING`, `CORRECTED`, `SETTLEMENT_UNSTABLE`,
   `UNVERIFIED`, `MISSING`, `OUT_OF_SESSION`, `CANONICAL_UNRESOLVED` (no version, or migration 013 absent) or
   `CANONICAL_CONFLICT` (version ≠ settled). Windows older than 420 s after the 5m anchor closes are stale.
   Any of these → `WAIT`. `executable` is always false; risk `APPROVED` is mandatory.
6. **Aligned windows.** The 1m window ends at the 5m anchor + 4 minutes (the last 1m candle inside the anchor
   5m candle), so 1m and 5m describe the same span and both can be settled.
7. **Gap detection** uses the session calendar (`src.market_data.session.session_bar_times`): an intra-day gap is
   `MISSING`, a slot outside the session is `OUT_OF_SESSION`. Limitation: a wholly absent trading day between
   two sessions cannot be detected from the window alone.

## 4. Timing consequence

Under the candidate policy a 5m candle can settle ~3.5–5 minutes after it closes (≥ 120 s age, then a second
identical observation ≥ 60 s later, at a 30 s worker cadence), and the window goes stale 420 s after the anchor
closes. Qualification is therefore available for roughly 1.5 minutes of every 5-minute cycle; the rest of the
time the outcome is `WAIT` with the reason shown. Live analysis and display are never delayed: provisional
analysis and live candles are shown immediately.

## 5. Candidate settlement policy review (WP-E)

| Parameter | Default | Semantics |
|---|---|---|
| `min_age_seconds` | 120 | measured from candle **close** (`bar_time + interval`) to the **request start** of the observation |
| `required_matching_observations` | 2 | consecutive historical observations with identical O/H/L/C |
| `min_observation_gap_seconds` | 60 | between the request starts of the matching observations |
| `unstable_after_disagreements` | 3 | disagreeing runs (before settlement, or after it) that make the candle `SETTLEMENT_UNSTABLE` |

- **Timestamp semantics.** `bar_time` is the candle start in IST; close = start + 1 or 5 minutes. Observation
  time is the start of the successful request (`kite_fetcher.last_request_started_at`), never the response time,
  so a slow response cannot make a candle look older than it was when Kite produced the data. Rows whose close
  is after the request start are discarded as incomplete.
- **Comparison fields and precision.** O/H/L/C compared exactly after quantising to 6 dp (`NUMERIC(18,6)`,
  `ROUND_HALF_UP`). Volume is not compared (index volume is unavailable).
- **1m vs 5m.** Settled independently with the same policy; 5m requests start on 5-minute boundaries.
- **Corrections.** See question 8. Every correction is counted (`correction_count`) and evented.
- **Configurability.** An owner-approved `config/operator/settlement_policy.json` may override the defaults; the
  worker logs status and fingerprint. No such file was created; risk configuration was not changed.
- **Not claimed.** Two identical observations are evidence of stability, not of permanent finality; the F1-F
  convergence probe exists to measure how often Kite revises candles after 120 s.
