# QORVEX M2.6 — Unified Institutional Market Intelligence: Implementation

Status: implemented, awaiting owner review. Research only — no connection to
execution, risk gates, TradeDecisionEngine, broker APIs or the UI.

## 1. Purpose

M2.6 integrates the existing research departments (M1–M2.5) through read-only
adapters into one evidence-driven NIFTY assessment for an explicit `as_of`
timestamp. It answers: what is happening, what drives it, participation breadth,
sector messages, volatility, macro evidence, departmental agreement, evidence
reliability, conditional scenarios and their invalidation conditions.

## 2. Architecture

```
src/institutional_intelligence/
  models.py            constants, frozen dataclasses (evidence, departments, conflicts, scenarios, confidence)
  evidence.py          EvidenceBuilder (deterministic IDs + validation), EvidenceCatalogue (lineage tracing)
  adapters.py          six read-only department adapters
  conflict_analysis.py pairwise agreement, explicit conflict rules, overall descriptive stance
  scenario_engine.py   five conditional scenarios (preconditions / confirmation / invalidation)
  confidence.py        ordinal data / analytical / scenario confidence with explained factors
  assessment.py        mode partitioning, as-of consistency, market condition, quality report
  service.py           InstitutionalIntelligenceService (read-only public API)
scripts/run_isolated_tests.py   child-process test runner with DB/secret variables withheld
tests/test_m2_6_institutional_intelligence.py
```

Data flow: `service.assess(as_of)` → validate `as_of` (timezone-aware, not after
the clock) → every adapter's `assess(as_of, retrieved_at)` → `build_assessment`
(partition by mode, verify one `as_of`, build catalogue, agreement, conflicts,
scenarios, confidence) → frozen `UnifiedAssessment`. Results are cached per
`as_of` within a service instance.

## 3. Modes

| Mode | Accepts | Confidence |
|---|---|---|
| `GENUINE` | only non-synthetic evidence from authorised sources | ordinal labels |
| `SYNTHETIC_TEST_FIXTURE` | only synthetic evidence | `NOT_APPLICABLE_SYNTHETIC_FIXTURES` |

Each adapter runs in exactly one mode; the service refuses adapters whose mode
differs. `build_assessment` additionally drops any item outside the requested
partition (and anything resting on a dropped item) and counts the exclusions.

## 4. Department adapters

| Department | Upstream (read API only) | Genuine-mode behaviour today |
|---|---|---|
| Price structure & regime | M2.5 `ResearchDatasetService` (certified 5m OHLC build) + A2.1 `classify_market_regime` | No authorised genuine NIFTY build exists → `UNAVAILABLE` (no build configured) or `PERMISSION_BLOCKED` / `SYNTHETIC_EXCLUDED` |
| Macroeconomic | M2.1 `MacroResearchService.get_indicator_history(as_of)` | Authorised licensing labels only; no macro database present on disk → `UNAVAILABLE` |
| Sector | M2.2 `SectorResearchService.get_relative_strength_overview` | No authorised sector source → `PERMISSION_BLOCKED` (service not queried) |
| Volatility | M2.3 `VolatilityResearchService` (VIX analytics, realised vol) + M2.5 build for bars | No authorised VIX source → VIX `PERMISSION_BLOCKED`; realised vol needs a certified genuine build |
| Breadth | M2.4 `BreadthResearchService` (GENUINE_ONLY / SYNTHETIC_ONLY) | No authorised point-in-time membership → `PERMISSION_BLOCKED` |
| Dataset quality | M2.5 `manifest` / `suitability` | Synthetic builds excluded; certification reported per build |

Key adapter rules:

- **Price**: observations filtered by M2.5 (`observation_timestamp <= as_of` and
  `available_at <= as_of`); bars are converted to `MarketBar` and classified with
  `now=as_of`. The classifier's 420 s staleness limit applies; a stale or
  unknown regime yields `STALE`/`UNAVAILABLE` with no directional stance, and
  `historical_bias` is recorded as a limitation, never as a current condition.
  Suitability for `PRICE_STRUCTURE` must be `CERTIFIED` or
  `CERTIFIED_WITH_LIMITATIONS` (the latter → `PARTIAL`, exclusions listed).
- **Macro**: uses the publication/revision-gated `get_indicator_history(as_of)`;
  unknown-release observations are counted and excluded. A directional stance is
  produced only from an explicit `interpretation_map`; otherwise `UNINTERPRETED`.
  Per-frequency staleness (daily 5 d, weekly 14 d, monthly 70 d, quarterly 200 d).
- **Sector**: queried with cut-off `as_of − timeframe` because the M2.2 store
  filters by bar start time; genuine rows must come from an authorised source in
  `HISTORICAL_RESEARCH`/`GENUINE_LIVE` mode.
- **Volatility**: VIX queried with cut-off `as_of − 1d`; never reconstructed from
  spot. Synthetic rows are refused in genuine mode and mixed classifications are
  refused in synthetic mode. Implied-minus-realised is computed only when the VIX
  and bar timeframes are equal. Stance is always `NOT_DIRECTIONAL`.
- **Breadth**: all M2.4 reports use the same `as_of`, data mode and timeframe.
  Freshness is `STALE` when more than half of constituents are stale.
- **Dataset quality**: one derived certification item per build, with content
  hash, partition, permission and per-purpose status. When certification spans
  data after `as_of`, a limitation is recorded (the evidence itself remains
  restricted to observations available by `as_of`).

Adapter failures are reported as `UNAVAILABLE` with `ADAPTER_ERROR:<type>`;
evidence-integrity violations (`EvidenceValidationError`) are re-raised.

## 5. Public API (`InstitutionalIntelligenceService`)

`assess`, `historical_assessment`, `department_assessments`,
`department_assessment`, `evidence_catalogue`, `trace_evidence`, `agreement`,
`conflicts`, `scenarios`, `confidence_report`, `data_availability_report`.
All take an explicit `as_of`. There are no write, ingest, order or execution
methods.

## 6. Data availability and permissions (current repository state)

No genuine research database exists on disk for M2.1–M2.4, no sector/VIX/breadth
source is authorised, and no authorised genuine NIFTY dataset build exists. A
genuine-mode assessment therefore reports `INSUFFICIENT_EVIDENCE` with data
confidence `UNAVAILABLE`, and lists every blocked or missing department with its
reason. This is the correct fail-closed outcome, not a defect.

## 7. Testing

```
.venv\Scripts\python.exe scripts\run_isolated_tests.py tests.test_m2_6_institutional_intelligence
.venv\Scripts\python.exe scripts\run_isolated_tests.py --list-postgres-tests
```

The runner removes DSN/password/token/API-key/PG*/KITE_* variables from the
child process only and prints withheld names, never values. The test module also
withholds those variables process-locally (restored after the module) and
patches `psycopg.connect` to fail if called. All fixtures are temporary
SQLite stores populated with `SYNTHETIC_TEST_FIXTURE` data or test-only
authorised sources created inside the temporary directory.

## 8. Limitations

See `M2_6_FINAL_VERIFICATION_REPORT.md` §16. Upstream behaviours documented, not
changed: M2.1–M2.3 freshness reports ignore `as_of` (not used by M2.6); sector
and VIX stores filter by bar timestamp only (cut-off workaround); VIX points carry
no `source_id`; the sector benchmark row's source is not exposed; intraday
realised volatility includes overnight gaps.
