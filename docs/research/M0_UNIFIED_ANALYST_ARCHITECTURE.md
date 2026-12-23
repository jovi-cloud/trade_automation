# QORVEX M0: Unified Analyst Architecture

## 1. Department Interface Contract
Every analytical department (`Dept 1`–`Dept 7`) implements a deterministic Python interface returning `DepartmentEvidence`:
- `department_id`, `as_of`, `data_freshness` (`FRESH | STALE | UNAVAILABLE`), `stance` (`BULLISH | BEARISH | NEUTRAL | EXPANDING | CONTRACTING | UNCERTAIN`), `evidence_strength` (`0.00`–`1.00`, calibrated rule-based, never a fabricated probability), `key_metrics`, `invalidation_conditions`, `warnings`, `provenance`.

## 2. Unified Aggregation & Conflict Handling
- **Deterministic Core:** Python `UnifiedAnalystAggregator` weights departments by `data_freshness` and `credibility`, explicitly surfacing `AGREEMENT` vs `CONFLICTING_EVIDENCE` (never hiding contradictions).
- **Fail-Closed Freshness:** If core price/regime departments (`Dept 1`, `Dept 4`) are `STALE` or `UNAVAILABLE`, overall stance fails closed to `UNKNOWN_STALE_OR_UNAVAILABLE` (separating `historical_bias`).
- **Scenario & Invalidation Generation:** Outputs base/bull/bear scenarios with explicit quantitative invalidation levels (e.g., support/resistance/ATR bounds).
- **Optional LLM Layer:** An LLM may summarise `DepartmentEvidence` + Knowledge Library citations into readable institutional prose, **never** computing numbers, overriding deterministic stances, or authorising orders.
- **Persistence & Post-Hoc Evaluation:** Reports persist to SQLite/PG (`unified_analyst_reports`) with `evaluated_at`, enabling automated post-hoc accuracy/calibration scoring against subsequent realized NIFTY bars.
