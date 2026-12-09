# Stage L7.0: Research Question Discovery and Experimentation Framework — Architecture Discovery

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`, 481/481 tests passed)  
**Scope:** Discovery and architecture design only. Zero source, schema, or configuration changes.

---

## 1. Existing L6 Architecture Findings

**Existing Verified Capabilities (`src/research/`, commit `4502356`):**
- **Dataset Builder (`L6.1`)**: `ResearchDatasetBuilder` (`src/research/dataset_builder.py`) retrieves bounded `1m`/`5m` `NIFTY` bars via `MarketDataProvider.get_historical_bars()`, applies `NseMarketCalendar`, `MarketSessionIntegrityChecker`, and `CandleQualityValidator`, and emits immutable `ResearchDataset` + `ResearchDatasetManifest` with a deterministic `sha256_fingerprint` and content-derived `dataset_id`.
- **Export & Verification (`L6.2`)**: `export_dataset()`, `load_exported_dataset()`, and `verify_exported_dataset()` provide byte-identical CSV/JSONL + `manifest.json` packages and independent SHA-256 verification.
- **Descriptive Analytics (`L6.3`)**: `src/research/analytics/` provides 5 strategy-free descriptive modules (`session_returns`, `range_profiles`, `overnight_gaps`, `time_of_day`, `volatility_profiles`) linked to `dataset_id` and `sha256_fingerprint` via `AnalyticsMetadata`.
- **Coverage & Readiness (`L6.4`)**: `HistoricalCoverageAnalyzer`, `assess_coverage_readiness()`, and `assess_dataset_readiness()` classify datasets/ranges as `READY`, `READY_WITH_LIMITATIONS`, `NOT_READY`, or `UNVERIFIED`.
- **Persistence Pattern (`src/database/desk_reports.py`)**: Existing PostgreSQL repositories use caller-owned transactions and canonical JSONB serialization (`report_codec.py`) with idempotency keys.
- **Runtime Stack**: Pure Python stdlib (`Decimal`, `statistics`, `math`, `hashlib`, `json`, `csv`, `dataclasses`) + `psycopg` 3.3.9 (`pandas`/`numpy` are not installed).

**Gaps for L7:**
- No workspace for storing rough/unstructured research ideas, tags, priorities, or follow-up questions.
- No structured question-refinement / ambiguity-detection workflow.
- No optional hypothesis model (null/alternative/directional/non-directional).
- No question-agnostic `ExperimentProtocol` specification or versioned execution engine.
- No statistical evaluation layer (confidence intervals, effect sizes, hypothesis tests, multiple-testing awareness).
- No searchable research history linking questions -> protocols -> runs -> findings -> follow-up questions.

---

## 2. Proposed L7 Architecture

Create an additive, strategy-neutral `src/research/lab/` (or `src/research_lab/`) package consuming L6 via public interfaces only:

```
[User Brainstorming]
        |
        v
ResearchQuestionWorkspace (ideas, tags, notes, status, links, follow-ups)
        | (optional refinement)
        v
QuestionRefinementEngine (ambiguities, missing definitions, data/calendar feasibility)
        | (optional hypothesis + protocol)
        v
ExperimentProtocol (versioned, question-agnostic, declarative spec)
        |
        v
ExperimentExecutor ---> L6 ResearchDatasetBuilder / verify_exported_dataset()
        |               L6 assess_dataset_readiness() (gate / warning)
        v               L6 analytics / declarative feature & event evaluator
StatisticalEvaluator (distributions, CIs, effect sizes, tests, multiple-testing notes)
        |
        v
ResearchHistoryStore (immutable protocols, runs, results, negative/inconclusive findings)
```

---

## 3. Component and Module Boundaries

Proposed modules under `src/research/lab/`:
- `models.py`: Immutable entities (`ResearchIdea`, `ResearchQuestion`, `RefinementAssessment`, `Hypothesis`, `ExperimentProtocol`, `ExperimentRun`, `StatisticalEvaluation`, `ResearchFinding`, `FollowUpLink`).
- `workspace.py`: Question & idea CRUD, tagging, status transitions, duplicate/similarity search, and question graph linking (supports standalone rough notes with no experiment required).
- `refinement.py`: Question refinement & feasibility checker (surfaces ambiguities, undefined windows/metrics, unavailable fields such as NIFTY `VOLUME_UNAVAILABLE`, and unverified calendar dates via L6.4 `HistoricalCoverageAnalyzer` without inventing assumptions).
- `protocol.py`: Declarative, question-agnostic `ExperimentProtocol` builder, validator, and canonical SHA-256 `protocol_version_id`.
- `executor.py`: Deterministic runner binding an approved `ResearchDataset` (verified via L6 `verify_dataset_preconditions()` / `assess_dataset_readiness()`) to a declarative protocol without mutating source data.
- `statistics.py`: Pure-stdlib statistical evaluation (bootstrap/empirical CIs, effect sizes, non-parametric & parametric tests, sample adequacy, Bonferroni/BH multiple-testing awareness).
- `store.py`: Read/write persistence abstraction (local JSON/JSONL file store initially, with optional PostgreSQL JSONB adapter if approved later).
- `search.py`: Full-text, tag, status, dataset-fingerprint, and finding search across complete research history.

---

## 4. Suggested Data Models and Entity Relationships

- **`ResearchQuestion`** (`1 -> 0..N` `Hypothesis`, `1 -> 0..N` `ExperimentProtocol`, `N <-> N` related/duplicate `ResearchQuestion`, `1 -> 0..N` follow-up `ResearchQuestion`):
  - `question_id`, `title`, `raw_idea_text`, `refined_statement`, `description`, `observations`, `tags`, `priority`, `status` (`IDEA`, `REFINING`, `READY_FOR_PROTOCOL`, `EXPERIMENTING`, `CONCLUDED`, `ARCHIVED`, `PARKED`), `created_at`, `updated_at`, `notes`, `related_ids`, `duplicate_of_id`, `parent_question_id`.
- **`Hypothesis`** (optional):
  - `hypothesis_id`, `question_id`, `null_statement`, `alternative_statement`, `direction` (`TWO_SIDED`, `GREATER`, `LESS`, `NON_DIRECTIONAL`), `rationale`.
- **`ExperimentProtocol`** (immutable once executed; versioned by `protocol_fingerprint`):
  - `protocol_id`, `version`, `question_id`, `hypothesis_id` (optional), `objective`, `dataset_spec` (`symbol`, `timeframe`, `start`, `end`, `dataset_id`, `dataset_fingerprint`), `population_filter`, `variables` (declarative expressions/field mappings), `event_definitions`, `measurement_horizons`, `outcomes`, `comparison_groups`, `stratification_controls`, `exclusion_criteria`, `statistical_plan`, `multiple_testing_plan`, `known_limitations`, `reproducibility_metadata`.
- **`ExperimentRun` & `ResearchFinding`**:
  - `run_id`, `protocol_id`, `protocol_fingerprint`, `dataset_id`, `dataset_fingerprint`, `readiness_status`, `sample_size_used`, `sample_size_excluded`, `exclusion_breakdown`, `raw_metrics`, `statistical_evaluation`, `warnings`, `limitations`, `conclusion_status` (`SUPPORTED`, `REJECTED`, `INCONCLUSIVE`, `DESCRIPTIVE_ONLY`), `interpretation`, `follow_up_question_ids`, `executed_at`.

---

## 5. Proposed Question-to-Experiment Lifecycle

1. **Capture (`IDEA`)**: User logs any rough thought (`"Do high-range mornings behave differently?"`) with zero required schema fields beyond text/title.
2. **Explore & Organize**: Tagging, observations, linking related/duplicate questions, parking or archiving ideas without forcing an experiment.
3. **Refine (`REFINING`)**: `QuestionRefinementEngine` inspects the question + target L6 coverage/calendar state and lists concrete gaps (e.g., `"horizon not specified"`, `"NIFTY volume is UNAVAILABLE"`, `"calendar dates unverified"`).
4. **Optional Hypothesis (`Hypothesis`)**: User attaches null/alternative/rationale if testing a claim, or keeps it purely exploratory (`DESCRIPTIVE_ONLY`).
5. **Protocol Design (`ExperimentProtocol`)**: Locked, fingerprinted specification defining population, events, horizons, comparisons, exclusions, and statistical tests.
6. **Execution (`ExperimentRun`)**: Runs deterministically on a verified L6 `ResearchDataset` (respecting L6.4 readiness gates).
7. **Evaluation & History (`ResearchFinding`)**: Records statistical outputs, effect sizes, CIs, warnings, rejected/inconclusive outcomes, and spawns linked follow-up questions.

---

## 6. Reuse vs. New Implementation Analysis

| Capability | Status | Source |
| --- | --- | --- |
| Historical `1m`/`5m` retrieval | **Existing (Reuse)** | `PostgresMarketDataRepository.get_historical_bars()` |
| Immutable datasets & SHA-256 fingerprint | **Existing (Reuse)** | `L6.1` (`ResearchDatasetBuilder`, `compute_dataset_fingerprint()`) |
| Export, reload & tamper verification | **Existing (Reuse)** | `L6.2` (`export_dataset()`, `verify_exported_dataset()`) |
| Verified session grouping & `Decimal` stats | **Existing (Reuse)** | `L6.3` (`group_verified_sessions()`, `compute_descriptive_stats()`) |
| Coverage & readiness diagnostics | **Existing (Reuse)** | `L6.4` (`HistoricalCoverageAnalyzer`, `assess_dataset_readiness()`) |
| Question workspace, tags, notes, search | **New (L7)** | `src/research/lab/workspace.py`, `search.py` |
| Ambiguity & feasibility refinement | **New (L7)** | `src/research/lab/refinement.py` |
| Question-agnostic protocol & DSL/evaluator | **New (L7)** | `src/research/lab/protocol.py`, `executor.py` |
| CIs, effect sizes, hypothesis & multiple tests | **New (L7)** | `src/research/lab/statistics.py` |

---

## 7. Database and Persistence Recommendations

- **Recommendation for L7 Phase 1**: Use an **isolated, append-friendly local JSON/JSONL workspace store** (e.g., `research_workspace/` or user-configured directory, git-ignored by default) backed by canonical JSON serialization (`sort_keys=True`, `Decimal`-safe).
  - **Rationale**: Zero database schema migrations required, preserves L4/L5/L6 database structures untouched, easy to inspect/version/test deterministically.
- **Future Option (Requires Separate Approval)**: If multi-user concurrency or SQL querying over thousands of runs is needed later, add a dedicated additive migration (`005_research_lab.sql`) modeled on `desk_reports` (`idempotency_key`, `JSONB` documents) — **never** altering `market_bars` or `instruments`.

---

## 8. Statistical Evaluation Architecture

Built purely on Python stdlib (`Decimal`, `math`, `statistics`, deterministic `random.Random(seed)` for bootstrap):
- **Distributions**: Mean, median, IQR/quantiles, min, max, sample std dev (`N - 1`), skewness/tail counts.
- **Uncertainty**: Bootstrap confidence intervals (deterministic seeded resampling) and standard errors.
- **Effect Sizes**: Mean/median difference, standardized mean difference (Cohen's d / Glass's delta), rank-biserial / proportion differences.
- **Statistical Tests**: Two-sample Welch's t-test / permutation test (exact/seeded Monte Carlo, zero SciPy dependency!), Mann-Whitney U / Wilcoxon signed-rank, chi-square / Fisher-style proportion comparisons.
- **Sample Adequacy & Multiple Testing**: Minimum-N warnings, effective independent observation checks (preventing overlapping-bar pseudoreplication), Bonferroni / Benjamini-Hochberg adjusted p-value reporting.
- **Guardrails**: Explicit disclaimer/flag that statistical significance does **not** imply causality or trading profitability.

---

## 9. Reproducibility and Audit Requirements

Every `ExperimentRun` and `ResearchFinding` must record:
- `protocol_id` and `protocol_fingerprint` (SHA-256 of canonical protocol spec)
- `dataset_id` and `dataset_fingerprint` (SHA-256 from L6.1)
- `dataset_readiness_status` (from L6.4)
- Explicit `seed` (for any bootstrap/permutation test)
- Exact `sample_size_used`, `sample_size_excluded`, and `exclusion_breakdown`
- Separation of `executed_at` timestamp from deterministic numerical outputs

---

## 10. Testing Strategy

- Synthetic `ResearchDataset` fixtures with known analytical answers (zero network/Kite calls).
- Workspace lifecycle tests (rough idea -> parked -> refined -> protocol -> executed -> follow-up).
- Determinism tests (same dataset + protocol + seed = identical results).
- Statistical accuracy tests (known distributions, zero-variance/empty/N=1 edge cases, permutation symmetry, BH correction).
- Readiness gate tests (`NOT_READY` / `UNVERIFIED` datasets flagged or blocked per protocol policy).
- Read-only L6/DB isolation tests confirming L4/L5/L6 remain unmodified.

---

## 11. Risks, Limitations, and Design Decisions Requiring User Approval

1. **Persistence Backend Choice**: Approve local JSON/JSONL store for initial L7 stages vs. proposing a new PostgreSQL migration (`005_research_lab.sql`).
2. **Readiness Gate Policy**: Should `ExperimentExecutor` block `NOT_READY` / `UNVERIFIED` datasets by default (with explicit `allow_unverified=True` override for exploratory work)? *(Recommended: warn + require explicit opt-in for `UNVERIFIED`/`NOT_READY`.)*
3. **Question-Agnostic Expression Model**: Approve a safe, declarative AST/operator-based variable & event spec (no `eval()`/`exec()`) for defining arbitrary candle/session comparisons without hardcoding topics.
4. **Numerical Scope**: `pandas`/`numpy`/`scipy` are not installed; exact permutation tests and bootstrap CIs in pure Python are fast for NIFTY `1m`/`5m` research datasets (thousands to ~100k bars), while multi-million-row matrix work later would require explicit package approval.

---

## 12. Staged L7 Implementation Roadmap

1. **L7.1 — Research Question Workspace & History Store**: Capture rough ideas, notes, tags, priorities, statuses, relationships, duplicates, follow-ups, and search.
2. **L7.2 — Question Refinement & Feasibility Engine**: Surface ambiguities, missing operational definitions, NIFTY data constraints (`VOLUME_UNAVAILABLE`), and L6.4 calendar/coverage feasibility.
3. **L7.3 — Hypothesis & Question-Agnostic Experiment Protocol**: Declarative, fingerprinted `ExperimentProtocol` and optional `Hypothesis` models + validation.
4. **L7.4 — Deterministic Experiment Executor**: Safe, read-only protocol execution over verified L6 `ResearchDataset` objects with readiness checks and exclusion tracking.
5. **L7.5 — Statistical Evaluation Engine**: Distributions, seeded bootstrap CIs, permutation/non-parametric tests, effect sizes, sample adequacy, and multiple-testing adjustments.
6. **L7.6 — Integrated Research CLI / Workflow & Acceptance Audit**: End-to-end research history search, exportable findings, full regression audit, and release freeze.
