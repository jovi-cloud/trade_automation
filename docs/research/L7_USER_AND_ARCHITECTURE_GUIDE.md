# L7 Research Question Discovery & Experimentation Platform — Architecture & User Guide

## 1. Architecture Overview
L7 (`src/research/lab/`) is an additive, strategy-neutral research discovery and experimentation layer built on top of frozen L4 (`bf89b0b`), L5 (`d679a4b`), and L6 (`4502356`).

- **L7.1 Question Workspace & History Store** (`models.py`, `store.py`, `workspace.py`): Local atomic JSON/JSONL persistence (`workspace.json`, `history.jsonl`, `refinements.jsonl`, `hypotheses.json`, `protocols.json`, `executions.json`, `statistical_evaluations.json`) with PID-verified lock safety, backup/restore, and search/filtering.
- **L7.2 Question Refinement & Feasibility** (`refinement_models.py`, `refinement.py`): Non-destructive ambiguity detection, L6 readiness/coverage feasibility checks, and NIFTY `VOLUME_UNAVAILABLE` awareness.
- **L7.3 Hypothesis Management & Experiment Protocol** (`hypothesis.py`, `expressions.py`, `protocol.py`): Optional user-approved hypotheses, safe declarative AST expressions (no `eval()`/`exec()`), immutable frozen protocol versions, and SHA-256 protocol fingerprints.
- **L7.4 Deterministic Execution Engine** (`execution_models.py`, `evaluator.py`, `executor.py`): Pre-execution readiness gates, resource budgets, sample/exclusion accounting, observation provenance capture (`ExecutionObservationBundle`), and deterministic result fingerprints.
- **L7.5 Statistical Evaluation Engine** (`stats_models.py`, `stats_math.py`, `stats_engine.py`): `Decimal`-first descriptive statistics, effect sizes, session-aware block bootstrap CIs, permutation tests, dependence/adequacy heuristics, and explicit-family multiple-testing corrections.
- **L7.6 Integrated Workflow** (`workflow.py`): `ResearchLabService` and `ResearchDossier` unifying the complete lifecycle.

## 2. Public API Guide & Lifecycle
Use `ResearchLabService(workspace_dir)` as the primary entry point:
1. `create_idea(...)` — Save rough ideas immediately without requiring a hypothesis or protocol.
2. `refine_question(...)` — Assess clarity and feasibility without overwriting the original question.
3. `create_hypothesis(...)` — Optionally attach a user-approved null/alternative hypothesis.
4. `create_protocol(...)` / `freeze_protocol(...)` / `revise_protocol(...)` — Design declarative protocols and freeze immutable versions.
5. `execute_protocol(...)` — Execute frozen protocols against `READY` or `READY_WITH_LIMITATIONS` L6 `ResearchDataset`s.
6. `evaluate_execution(...)` / `evaluate_test_family(...)` — Compute uncertainty, effect sizes, dependence diagnostics, and multiple-testing adjustments.
7. `get_research_dossier(question_id)` — Retrieve a structured `ResearchDossier` separating observed data, estimates, uncertainty, researcher interpretation, and unresolved questions.

## 3. Declarative Expression Reference
All protocol variables, metrics, events, windows, and outcomes use typed `ExpressionNode` ASTs (`EXPRESSION_SCHEMA_VERSION = 1`):
- `FieldRef`, `LiteralValue`, `ArithmeticExpr` (`add`, `sub`, `mul`, `div`, `abs`, `neg`, `pct_change`), `ComparisonExpr` (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`), `BooleanExpr` (`and`, `or`, `not`), `ConditionalExpr`, `AggregateExpr` (`mean`, `median`, `sum`, `min`, `max`, `std`, `count`, `first`, `last`), `GroupingSpec`, `TimeWindowSpec` (`bars`, `minutes`, `session_clock`, `sessions`), `EventConditionExpr`, `MissingValueExpr` (`drop`, `propagate`, `default`, `error`, `require_available`).
- Raw code strings, `eval()`, `exec()`, dynamic imports, and external I/O are rejected at both validation and evaluation time.

## 4. Reproducibility & Provenance
- Every protocol, expression, execution, observation bundle, and statistical report computes a deterministic SHA-256 fingerprint over canonical JSON excluding non-deterministic IDs and timestamps.
- `StatisticalEvaluationEngine` verifies `ExecutionObservationBundle` provenance before evaluating any execution and rejects mismatched caller-supplied observations.

## 5. Worked Synthetic NIFTY Example
See [test_research_lab_e2e.py](file:///c:/Users/jovin/Projects/ai_trading_desk/tests/test_research_lab_e2e.py) (`test_scenario_a_simple_descriptive_lifecycle_and_dossier`) for a complete end-to-end synthetic 5m NIFTY execution from rough idea through `ResearchDossier`.

## 6. Known Limitations & Assumptions
- `config/nse_calendar.json` remains an empty template until populated with verified NSE holiday/session schedules; `UNVERIFIED` datasets are blocked by default.
- NIFTY index volume is `VOLUME_UNAVAILABLE`; volume-dependent protocols are blocked.
- Dependence checks (`lag1_autocorrelation >= 0.20`, overlapping windows, session clustering) are diagnostic warning heuristics, not formal proof of dependence or independence.
- Automated pairwise comparisons in `evaluate_execution()` compare the first two sorted groups; multi-arm test families are evaluated explicitly via `evaluate_test_family()`.
