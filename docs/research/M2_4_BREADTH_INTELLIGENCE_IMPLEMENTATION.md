# QORVEX M2.4: NIFTY Breadth & Constituent Participation Foundation — Implementation

## 1. Architecture and Isolation

`src/breadth_intelligence/` is an independent research module:

| File | Responsibility |
| :--- | :--- |
| `models.py` | Permission states, provenance classes, frozen dataclasses for sources, permissions, memberships, prices, weights and every report |
| `registry.py` | Default source catalogue and the fail-closed `evaluate_permission` gate |
| `store.py` | `BreadthResearchStore` — independent SQLite WAL store, transactional ingestion, point-in-time read queries |
| `analytics.py` | Pure, deterministic breadth analytics and `BreadthAnalyticsConfig` research thresholds |
| `service.py` | Read-only `BreadthResearchService` that composes store reads and analytics |
| `__init__.py` | Public exports |

Isolation guarantees (enforced by tests in `IsolationTests`):

- No imports of `src.execution`, `src.desk_ops`, `src.risk`, `src.integrations`, `src.desktop_app`, `src.qorvex_ui`, `src.paper_trading`, `psycopg`, `kiteconnect`, `requests` or `urllib`.
- `TradeDecisionEngine` (`src/desk_ops/trade_decision_engine.py`) does not reference the module.
- No network access, no PostgreSQL access, no desktop UI changes.
- The store requires an explicit `db_path`. It never opens the macro, sector, volatility, knowledge, compliance or paper-session databases. No production breadth database was created during M2.4; tests use temporary directories only. Suggested future location: `data/research/breadth_intelligence.sqlite`.

## 2. Data Modes and Provenance

Every membership, price and weight row carries `source_id`, `provenance`, `retrieved_at`, `published_at`, `revision_id` and `quality_status`.

Provenance: `GENUINE_HISTORICAL`, `GENUINE_LIVE`, `DERIVED`, `SYNTHETIC_TEST_FIXTURE`.

Rows are stored in a physical `data_partition` (`GENUINE` or `SYNTHETIC`). Queries take a `data_mode`:

- `GENUINE_ONLY` (default) — only genuine partition rows whose source is **currently** authorised for the use. Revoking a source removes its rows from results immediately.
- `SYNTHETIC_ONLY` — only synthetic fixtures. Results carry the `SYNTHETIC_TEST_FIXTURE_NOT_MARKET_EVIDENCE` disclaimer.

Genuine and synthetic data are never mixed in a single result. Any other mode raises `BreadthValidationError`.

## 3. Models

### 3.1 Point-in-time membership (`ConstituentMembership`)

Fields: `index_id`, `membership_id` (one tenure of one instrument), `constituent_id`, `instrument_symbol`, `instrument_name` (optional), `effective_from`, `effective_to` (nullable, **exclusive**), `source_id`, `provenance`, `revision_id` (store-assigned), `published_at`, `retrieved_at`, `quality_status`.

Revision model (bitemporal):

- Revision 1 is the original record for a `membership_id` and is always eligible.
- A changed record for the same `membership_id` becomes revision N+1 and must have a strictly later `published_at`.
- Corrections (revision ≥ 2) are visible to a query only when `published_at <= known_as_of`. `known_as_of` defaults to `as_of`, so later corrections never leak into earlier as-of queries. Callers can pass a later `known_as_of` to request a corrected-history view explicitly.
- An identical re-submission is counted as a duplicate and logged as a quality event.

Integrity rules: `effective_to > effective_from`; a `membership_id` cannot change constituent; tenures of the same constituent in the same index and partition may not overlap (adjacent tenures where one ends exactly when the next starts are allowed). No query ever falls back to a "current constituents" list.

### 3.2 Prices (`PriceObservation`)

Constituent or index (`instrument_kind`) bars with optional OHLC/volume and mandatory positive close. The index series uses `instrument_id = index_id`. OHLC consistency is validated when supplied. An observation timestamped after its own `retrieved_at` is rejected as a future timestamp. Revisions follow the same rule as membership.

### 3.3 Weights (`ConstituentWeight`)

`weight_pct` in (0, 100], `effective_at`, source and provenance. Weight revisions are not supported (a conflicting value is rejected). Weights are only returned from currently authorised sources.

## 4. Storage (`BreadthResearchStore`)

SQLite in WAL mode with `PRAGMA foreign_keys = ON` on every connection.

| Table | Purpose / key constraints |
| :--- | :--- |
| `breadth_sources` | Source catalogue (PK `source_id`) |
| `breadth_permissions` | Append-only permission reviews (FK source; CHECK on status) — latest record with `effective_date <= now` applies |
| `breadth_indices` | Registered indices |
| `breadth_ingestion_batches` | One row per batch; `COMMITTED` or `FAILED_ROLLED_BACK` with detail |
| `breadth_constituents` | Membership revisions; UNIQUE(index, partition, membership_id, revision); CHECK(effective_to > effective_from); FKs to index, source, batch |
| `breadth_price_observations` | UNIQUE(instrument, timeframe, timestamp, partition, revision); FKs to source, batch |
| `breadth_constituent_weights` | UNIQUE(index, constituent, effective_at, partition) |
| `breadth_quality_events` | Duplicates, failed batches and other quality events |

Writes:

- Each ingestion batch must contain exactly one `source_id` and one provenance. The permission gate runs before any write.
- The whole batch runs in one `BEGIN IMMEDIATE` transaction. Any validation or integrity failure rolls back every row of the batch, then a `FAILED_ROLLED_BACK` batch record and `BATCH_FAILED` quality event are written in a separate transaction.
- Lock contention is retried a bounded number of times (`max_lock_retries`, `lock_retry_delay_seconds`, `busy_timeout_seconds`); exhaustion raises `BreadthStorageError`.
- Timestamps are stored as fixed-width UTC ISO strings so SQL comparisons are chronological.

## 5. Analytics (`analytics.py`)

All functions take `as_of` explicitly and discard observations after it (defence in depth on top of the store's own as-of filter). Missing data returns `None` plus an exclusion reason, never zero.

Exclusion reasons per constituent: `NO_OBSERVATION_AT_OR_BEFORE_AS_OF`, `STALE_OBSERVATION` (latest observation older than `stale_after_seconds`), `NON_VALID_QUALITY` (latest observation not `VALID`), `INSUFFICIENT_HISTORY`.

| Analytic | Definition |
| :--- | :--- |
| Constituent return | Close-to-close % over `periods` of the constituent's own VALID observations ending at its latest fresh observation |
| Advance / decline | Advancing: return > tolerance; declining: < −tolerance; unchanged otherwise. **Denominator = members with a valid return.** Coverage reports member count, valid count and every excluded member with reason. A/D ratio is `None` when there are no decliners (`ADVANCE_DECLINE_RATIO_UNDEFINED_NO_DECLINERS`). Status `AVAILABLE` / `PARTIAL_COVERAGE` / `UNAVAILABLE` |
| MA participation | For each window (default 20/50/200): % of members whose latest close is strictly above the simple mean of their last N VALID closes at `as_of`. Fewer than N observations → `INSUFFICIENT_HISTORY`; no valid members → window `UNAVAILABLE` |
| Participation | Positive / negative participation % over `participation_return_periods` (default 5). Breadth momentum = net-advance % now − net-advance % `momentum_lag` snapshots earlier. Expansion / deterioration when \|momentum\| ≥ `trend_threshold_pct`. Persistence = consecutive latest snapshots with advance (decline) % > 50 |
| Concentration | Positive / negative driver counts; top-N share of positive returns (**equal-weight return concentration, not index contribution**); equal-weight mean return vs index return (`AGREE` / `DIVERGENT` / `NEUTRAL`) when an index series exists |
| Weighted contribution | Only when authorised weights cover **every** valid member: contribution = weight × return / 100 and top-N share of absolute contribution. Otherwise `UNAVAILABLE_NO_AUTHORISED_WEIGHTS` or `UNAVAILABLE_INCOMPLETE_WEIGHTS`. Labelled `WEIGHTED_RETURN_APPROXIMATION_NOT_OFFICIAL_INDEX_CONTRIBUTION` |
| Leadership | Top-N leaders / laggards by return, leader persistence (consecutive snapshots in the top N), rotation rate = 1 − overlap(current, previous top N) / N, and `CONCENTRATED_LEADERSHIP` / `BROAD_LEADERSHIP` from top-N share of positive returns |
| Regime | See section 5.1 |

Historical series (participation, leadership) are evaluated on a timeline built from observations of **every constituent ever recorded** for the index, and each snapshot uses the membership effective at that snapshot's timestamp. This prevents survivorship bias.

### 5.1 Breadth regimes (descriptive, not signals)

Evaluated in order:

1. No point-in-time membership, or no valid constituent → `UNKNOWN_STALE_OR_UNAVAILABLE`.
2. Valid constituents < `min_valid_constituents` (default 5) or coverage < `min_coverage_pct` (default 80) → `INSUFFICIENT_DATA`.
3. Advance % ≥ `broad_threshold_pct` (default 65) → `BROAD_POSITIVE_PARTICIPATION`.
4. Decline % ≥ `broad_threshold_pct` → `BROAD_NEGATIVE_PARTICIPATION`.
5. Direction > 0 and advance % ≤ `narrow_max_pct` (default 50) → `NARROW_POSITIVE_PARTICIPATION`.
6. Direction < 0 and decline % ≤ `narrow_max_pct` → `NARROW_NEGATIVE_PARTICIPATION`.
7. Otherwise → `MIXED_PARTICIPATION`.

Direction basis: the index's own return when an index series is stored in the same data mode, otherwise the equal-weight mean constituent return (`direction_basis` records which). Every regime report carries `DESCRIPTIVE_RESEARCH_ONLY_NOT_A_TRADING_SIGNAL`.

All thresholds live in `BreadthAnalyticsConfig`, which is research configuration only and unrelated to `desk_config.json`.

## 6. Research Service API (`BreadthResearchService`)

Read-only. Every report is wrapped in `ResearchResult` with `index_id`, `data_mode`, `as_of`, `known_as_of`, membership status/reason and disclaimers.

| Method | Returns |
| :--- | :--- |
| `source_catalogue()` | Sources with current permission |
| `permission_status(source_id, use=, provenance=)` | `PermissionDecision` |
| `membership_as_of(index_id, as_of, data_mode=, known_as_of=)` | `MembershipSnapshot` |
| `constituent_coverage(...)` | `Coverage` |
| `advance_decline_report(...)` | `AdvanceDeclineReport` |
| `moving_average_participation(...)` | `MovingAverageParticipationReport` |
| `participation_report(...)` | `ParticipationReport` |
| `concentration_report(...)` | `ConcentrationReport` |
| `leadership_report(...)` | `LeadershipReport` |
| `breadth_regime(...)` | `BreadthRegimeReport` |
| `data_quality_report(...)` | `DataQualityReport` (stale, missing, non-valid, future-excluded count, duplicate events, unauthorised rows excluded, suspect memberships) |

Ingestion and permission changes are store operations (`register_source`, `record_permission`, `register_index`, `ingest_memberships`, `ingest_prices`, `ingest_weights`) and are not exposed by the service.

## 7. Tests

`tests/test_m2_4_breadth_intelligence.py` — 45 deterministic `unittest` cases on synthetic fixtures covering permission gates, membership effective dates and revisions, as-of filtering, SQLite integrity (WAL, foreign keys, uniqueness), duplicate prevention, transaction rollback, bounded lock retries, advance/decline, missing and stale observations, moving averages, coverage, concentration, weights, leadership persistence and rotation, regimes, synthetic/genuine separation, no-look-ahead and survivorship protection. Results: `M2_4_FINAL_VERIFICATION_REPORT.md`.

## 8. Limitations

- No genuine point-in-time NIFTY 50 membership, constituent prices or weights are available or authorised. All verified behaviour is on synthetic fixtures; no output is market evidence.
- Returns use each constituent's own observation sequence. A missed bar makes a "1-period" return span two sessions; the module does not align constituents to an exchange calendar.
- Corporate actions are not adjusted by the module; adjusted prices must come from an authorised source.
- Weight revisions are not modelled; weighted contribution is an approximation and not the official NSE index contribution.
- Moving averages are simple means over VALID observations only; no exponential variants.
- Historical snapshots in the service re-query the store per timestamp; acceptable for research volumes, not optimised for long backtests.

## 9. Future Integration Boundaries

- Genuine ingestion requires an owner-recorded `AVAILABLE_AND_AUTHORISED` permission with storage (and, for history, replay) rights; see `M2_4_CONSTITUENT_SOURCES_AND_PERMISSIONS.md`.
- No integration into `TradeDecisionEngine`, risk, execution or the desktop UI was performed. Any such integration is a later milestone requiring owner approval and validation on genuine data.
