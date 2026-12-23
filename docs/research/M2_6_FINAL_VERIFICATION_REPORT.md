# QORVEX M2.6 — Final Verification Report

Date: 2026-12-20. Engine version `m2.6.0`.

## 1. Status

**PASS WITH LIMITATIONS.** The integration layer, evidence model, conflict
analysis, scenarios, confidence and read-only service are implemented and fully
tested with synthetic fixtures and test-only authorised sources. No genuine
research data is currently authorised or present, so a genuine-mode assessment
today correctly returns `INSUFFICIENT_EVIDENCE` with data confidence `UNAVAILABLE`.

## 2. Files created (14, all untracked)

- `src/institutional_intelligence/`: `__init__.py`, `models.py`, `evidence.py`, `adapters.py`,
  `conflict_analysis.py`, `scenario_engine.py`, `confidence.py`, `assessment.py`, `service.py`
- `scripts/run_isolated_tests.py`
- `tests/test_m2_6_institutional_intelligence.py`
- `docs/research/M2_6_INSTITUTIONAL_INTELLIGENCE_IMPLEMENTATION.md`,
  `M2_6_EVIDENCE_AND_SCENARIO_METHODOLOGY.md`, `M2_6_FINAL_VERIFICATION_REPORT.md`

No existing file was modified. M1–M2.5 implementations are unchanged.

## 3–10. Functionality

See the implementation and methodology documents. Summary of verified behaviour:

- Six read-only adapters (price/regime, macro, sector, volatility, breadth, dataset quality).
- Evidence items are deterministic, validated (no look-ahead, no promotion of
  interpretations to observations, no genuine-on-synthetic lineage) and traceable.
- Pairwise agreement, eight explicit conflict rules with meaningfulness, quality,
  freshness and resolving evidence; mixed results preserved.
- Five conditional scenarios with preconditions, confirmation (always awaiting
  future observation) and invalidation conditions; no probabilities, no targets.
- Ordinal data / analytical / scenario confidence with every factor explained;
  not applicable in synthetic mode; synthetic data cannot raise genuine confidence.
- Explicit, timezone-aware `as_of` not after the clock; one `as_of` across all
  departments; publication and revision gating; bar-start stores queried at
  `as_of − timeframe`.

### Genuine vs synthetic availability (current state)

| Department | Genuine | Synthetic fixtures (tests) |
|---|---|---|
| Price/regime | no authorised genuine build | available |
| Macro | authorised licensing, no database on disk | available |
| Sector | permission blocked (no authorised source) | available |
| Volatility | VIX permission blocked; realised vol needs a genuine build | available |
| Breadth | permission blocked (no point-in-time membership) | available |
| Dataset quality | no genuine certified build | available |

## 11. Focused tests

`tests.test_m2_6_institutional_intelligence`: **50 tests, OK** (also OK through
`scripts/run_isolated_tests.py`).

## 12. Regression (DSN removed from the test process only)

| Module | Result |
|---|---|
| m2_6 | 50 OK |
| m2_5 | 37 OK |
| m2_4 | 45 OK |
| m2_3 / m2_2 | 5 OK / 5 OK |
| m2_1 / m2_1_1 | 7 OK / 5 OK |
| m1_knowledge_library / m1_2_reliability | 3 OK / 5 OK |
| market_sentiment / momentum_scanner | 14 OK / 18 OK |
| a2_1_market_regime | 6 OK |
| historical_decision_validation | 5 OK (1 skipped, DSN-guarded) |
| a2_2_historical_regime_validation | 1 error — pre-existing, PostgreSQL test without skip guard |
| nifty_intelligence_pipeline | 1 failure, 1 skipped — pre-existing |
| trade_decision_engine | 1 error — pre-existing |

The three failures match the pre-M2.6 baseline exactly and were not modified.

## 13. Environment isolation

- Every test command removed `NIFTY_OPS_DSN` from the shell process only; the
  user-level persistent setting remains present (checked as a boolean; value never read).
- The M2.6 test module withholds DSN/password/token/API-key/PG*/KITE_* variables
  process-locally and restores them after the module; `psycopg.connect` is
  patched to fail and was never called.
- `scripts/run_isolated_tests.py --list-postgres-tests` statically lists
  PostgreSQL-dependent modules (21 at verification time).
- No DSN, password or API key was printed.

## 14. Git preservation

HEAD `17e3802`; staged 0; stash 0; status entries 639 → 653 (only the 14 new
M2.6 files added; no baseline entry removed or changed). No staging, commit or push.

## 15. Risk hash and execution safety

- `config/operator/desk_config.json` SHA-256 `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged).
- `REAL_EXECUTION_AVAILABLE = False`; `order_mutation_enabled() = False`.
- M2.6 imports no execution, risk, desk_ops, broker, UI, paper-trading,
  psycopg or network module (verified by AST test).
- SQLite `compliance_audit` (16:13:16) and `paper_session` (20:30:21), the
  historical CSV (11,217,782 bytes, 19:21:20) and both lock files are unchanged.
- UI processes (pythonw PIDs 28096 and 3056, started 15:56:18) untouched.
- No external source accessed.

## 16. Known limitations

1. No genuine authorised data exists, so genuine-mode output is `INSUFFICIENT_EVIDENCE`.
2. Price freshness inherits the classifier's 420 s limit: historical assessments
   must use an `as_of` shortly after a completed bar or the price department is `STALE`.
3. M2.5 certification is computed over the full build range; when that range
   extends beyond `as_of` a limitation is recorded (evidence still uses only data available by `as_of`).
4. Sector: the benchmark row's source is not exposed by M2.2; per-row checks use
   each sector's latest candle source.
5. VIX analytics points carry no `source_id`; per-row permission cannot be verified.
6. Intraday realised volatility includes overnight gaps.
7. Macro direction requires an owner-supplied interpretation map; none is validated.
8. Breadth evidence timestamps are the `as_of` of the M2.4 computation.
9. Scenario templates and thresholds (65% participation, 60% advance share) are
   research conventions, not empirically validated.
10. Upstream M2.1–M2.3 freshness reports ignore `as_of`; M2.6 does not use them.

## 17. Deferred work

- Authorise genuine sources (NIFTY bars, sector indices, India VIX, point-in-time
  constituents) and build certified genuine datasets.
- Validate scenario templates and the macro interpretation map on genuine history.
- Optional upstream improvements (separate authorisation): `as_of`-aware freshness
  reports, VIX `source_id` exposure, benchmark source exposure, completion-time filtering.
- M3 is not started. Research output is not connected to trading decisions or execution.
