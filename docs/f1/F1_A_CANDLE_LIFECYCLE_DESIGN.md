# F1-A — Candle Lifecycle, Versioning and Settlement Design

Status: DESIGN FOR REVIEW. Nothing here is applied to production. Migration 012 is prepared, not run.

## 1. Evidence driving the design (F0, 2026-12-21)
- Stored PostgreSQL candles differed from end-of-day Kite on 48/375 1m and 48/75 5m (close, max 3.80 points).
- Kite 1m values were final from ~66-68 s after close (57/57); ~81% differed at ~7 s.
- Root cause (VERIFIED in code):
  - `reconciler.py` `DEFAULT_COMPLETION_GRACE_SECONDS = 2.0` → historical bars stored ~2 s after close.
  - `reconciler.py` ~656-666: a complete `kite_historical` bar is never re-queued.
  - `database/bars.py` `_UPSERT_BAR`: a newer `kite_historical` row overwrites an older one in place
    (no version kept), so a naive re-fetch would destroy evidence.
- Kite anchors 5minute candles to the request `from`; the reconciler's windows start on missing bar opens
  (boundary-aligned), so stored 5m buckets are aligned. Any new fetcher must floor 5m `from` to 5 minutes.

## 2. Candle writer / reader inventory
Writers to `market_bars` (both in the collector process, the only production writer):
| Writer | Path | Behaviour |
|---|---|---|
| WebSocket persistence | `src/integrations/kite/persistence.py` → `PostgresMarketDataRepository.save_bars` | completed live candles, `kite_websocket` |
| Reconciler | `src/integrations/kite/reconciler.py` `_persist_confirmed_bars` → `save_bars_with_outcomes` | historical, upgrades WS rows, in-place overwrite |

Readers:
| Reader | Path | Use |
|---|---|---|
| Ops bars reader | `src/desk_ops/ops_bars_reader.py` | intelligence, decision engine, UI charts (`/api/bars`) |
| Paper session feed | `src/monitoring/paper_session.py` | completed 1m bars to the paper runner |
| Regime validation | `src/market_regime/historical_validation.py` | research |
| Dataset/feeds | `src/desk_ops/dataset.py`, `src/desk_ops/feeds.py`, `src/desk_control/dataset.py` | provider reads |
| Research | `src/research/dataset_builder.py`, `src/research/coverage/coverage_analyzer.py` | research |

Assessment / qualification path: `nifty_intelligence.evaluate_live_nifty_intelligence` →
`trade_decision_engine.evaluate_trade_decision` (DATA_UNAVAILABLE / REJECTED / WAIT / QUALIFIED) →
`run_trade_decision_cycle` (records to journal + audit). Callers: engine `live_paper_app_server.py`
(authoritative) and the desktop boundary's in-process fallback (`desktop_app/boundary.py`).

Live-process import closures (measured): collector 32 `src.*` modules (includes `src.database.bars`,
`src.market_data`), engine 161, UI 198. The supervisor auto-restarts the collector from on-disk code,
so F1 code must not be placed in collector-imported modules until a reviewed activation.

## 3. Lifecycle
| State | Meaning | Paper-qualification eligible |
|---|---|---|
| PROVISIONAL | live WebSocket candle and/or historical observations taken before min age | No |
| SETTLEMENT_PENDING | old enough; fewer than the required agreeing observations (incl. fetch failures) | No |
| SETTLED | ≥2 historical observations, each taken at age ≥ min age and ≥ min gap apart, identical OHLC (latest pair) | Yes |
| SETTLEMENT_UNSTABLE | qualifying observations disagreed ≥ N times without a confirming pair; verification continues | No |
| CORRECTED | a qualifying observation differs from previously settled values; awaiting re-confirmation | No |

Rules:
- State is derived purely from the append-only observation log (replayable, auditable); no mutable state.
- WebSocket observations are displayed but never count toward settlement.
- Fetch failures never settle a candle; they leave it PENDING and are counted.
- Re-confirmation of a CORRECTED candle returns it to SETTLED with `correction_count` incremented; prior
  settled values remain in the log.
- Display value = latest observation (live first, then historical), never delayed by verification.

## 4. Versioning (append-only)
New table `market_bar_observations` (migration 012, not applied): one row per observation
(`symbol, timeframe, bar_time, observed_at, source, open, high, low, close, volume, volume_status,
fetch_id, request_from, request_to, observation_kind`), unique on (symbol, timeframe, bar_time, observed_at,
source). Plus `market_bar_settlement` (derived snapshot: state, settled values, counts, policy fingerprint)
which is recomputable from observations and may be rebuilt at any time.
`market_bars` stays the display/latest table (no breaking change for the 8 readers). F1-B production wiring
will write observations before any `market_bars` overwrite, so no value is ever lost.

## 5. Policy configuration (governed)
`SettlementPolicy`: `min_age_seconds=120`, `required_matching_observations=2`,
`min_observation_gap_seconds=60`, `unstable_after_disagreements=3`.
Loaded from a dedicated JSON file (proposed `config/operator/settlement_policy.json`, not created) with
`schema_version`, owner approval fields and a fingerprint via `compliance.governance.compute_config_fingerprint`.
Unapproved or invalid files fall back to defaults and report `UNAPPROVED`/`INVALID`. Separate from
`desk_config.json`; risk settings untouched. The rule is an initial hypothesis under validation (F1-F).

## 6. Migration and rollback plan (requires separate approval)
1. Pre-checks (read-only): row counts per timeframe, `pg_dump --table market_bars` backup, confirm no
   active long transactions.
2. Apply `migrations/012_candle_settlement_versions.sql` in one transaction (additive: two new tables, indexes;
   no change to `market_bars`).
3. Verify: tables exist, zero rows, `market_bars` counts unchanged.
4. Backfill (optional, separate approval): seed observations from current `market_bars` rows as
   `observation_kind='legacy_snapshot'`; never mark them SETTLED (owner decision).
5. Rollback: `migrations/012_candle_settlement_versions_rollback.sql` drops only the two new tables
   (after exporting them if they contain evidence). `market_bars` is never altered, so rollback cannot lose
   existing candles.
6. Activation (separate approval): collector restart with settlement-aware reconciler (F1-B wiring).

## 7. Sub-milestones
| Id | Deliverable | Acceptance | Stop condition |
|---|---|---|---|
| F1-A | this design, migration 012 + rollback (unapplied) | reviewed inventory, plan approved | owner approval of design and migration |
| F1-B | `src/settlement/` pure lifecycle + verifier service + in-memory store + policy loader, tests | focused tests green, no live-process import | approval to wire into reconciler (needs migration + restart) |
| F1-C | read-model + chart status (provisional/settled styling, verification age, correction markers) | chart renders live candles immediately; status visible; UI tests | approval to restart UI |
| F1-D | provisional vs final assessment separation in intelligence/decision (engine-side) | provisional assessments labelled; final only on SETTLED inputs | approval to restart engine |
| F1-E | qualification boundary: POTENTIAL / WAIT / QUALIFIED; QUALIFIED requires SETTLED inputs + risk + gates | unsettled input can never qualify; tests | approval before any paper session |
| F1-F | aligned two-session convergence probe + analysis | ≥300 clean observations where practical, failures reported | approval to start the probe (Kite access) |
