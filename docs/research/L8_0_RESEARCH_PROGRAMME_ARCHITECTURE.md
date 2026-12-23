# L8.0: NIFTY Market Behaviour Discovery Programme — Architecture & Research Planning

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`, 533/533 tests passed)
**Status:** Discovery and Planning Only (no code, schema, or live-workspace changes)

---

## 1. L8 Objectives

The **L8 NIFTY Market Behaviour Discovery Programme** systematically investigates the empirical, statistical behaviour of the **NSE:NIFTY 50** index (`instrument_token = 256265`) using the frozen L6 Market Data Research Foundation and L7 Research Question Discovery & Experimentation Platform.

### Core Objectives
1. Establish an organized, extensible research programme across intraday, multi-session, volatility, directional, and structural market-behaviour domains.
2. Curate a prioritized, dependency-aware catalogue of measurable, strategy-neutral research questions.
3. Enforce strict data-readiness, volume-unavailability, and calendar-verification gates before any experiment executes.
4. Execute reproducible, provenance-verified experiments and statistical evaluations through `ResearchLabService` (`src/research/lab/workflow.py`).
5. Preserve all positive, negative, and inconclusive findings in auditable `ResearchDossier` records without forcing trading rules or profitability claims.

### Non-Objectives
- No trading strategies, entry/exit signals, position sizing, or order execution.
- No live Kite API calls, WebSocket collection, or PostgreSQL schema migrations.
- No fabrication of NSE holiday dates or substitution of zero for `VOLUME_UNAVAILABLE`.

---

## 2. Research Domain Taxonomy

Questions in L8 are organized into a three-level hierarchy (**Domain -> Subdomain -> Theme**) using L7 `category` and `tags` metadata so new domains can be added later without schema changes:

| ID | Domain | Subdomains / Themes | Current L6/L7 Support |
|---|---|---|---|
| D1 | **Intraday Session Behaviour** | Session return distributions, open-to-close drift, close-location-value | **Feasible** (once calendar verified) |
| D2 | **Time-of-Day Effects** | Intraday 5m/1m return & range profiles by IST clock bucket (open, mid-day, close) | **Feasible** (once calendar verified) |
| D3 | **Opening-Session Behaviour** | First 15m/30m/60m range share, opening-period range vs rest-of-day range | **Feasible** (once calendar verified) |
| D4 | **Volatility & Range Distributions** | Bar-level and session-level high-low range quantiles, tail frequency, skewness | **Feasible** (once calendar verified) |
| D5 | **Range Expansion & Contraction** | Post-wide-bar / post-narrow-bar forward range, volatility clustering | **Feasible** (once calendar verified) |
| D6 | **Directional Persistence & Reversal** | Consecutive same-sign bar/session runs, conditional next-bar sign frequencies | **Feasible** (once calendar verified) |
| D7 | **Candle Sequencing & Price Movement** | Close-relative-to-range ratios, body-to-range proportions, multi-bar sequences | **Feasible** (once calendar verified) |
| D8 | **Session VWAP Relationships** | Price distance from volume-weighted average price | **BLOCKED** (`VOLUME_UNAVAILABLE` on NIFTY index) |
| D9 | **Previous-Session High/Low Relationships** | Prior-day H/L/C reference interactions, break vs containment distributions | **Feasible with Limitations** (requires session-context variable support) |
| D10 | **Overnight Gaps & Subsequent Behaviour** | Close-to-open gap distribution, gap fill vs continuation frequencies | **Feasible with Limitations** (L6 `overnight_gaps.py` exists; L7 AST needs prior-close context) |
| D11 | **Market Regime Characteristics** | Rolling realized-range regimes, quiet vs elevated dispersion regimes | **Feasible with Limitations** (requires multi-session rolling context) |
| D12 | **Cross-Timeframe Relationships** | 1m micro-structure inside 5m expansion bars | **Feasible with Limitations** (L7 executes single-timeframe `ResearchDataset` per protocol) |

---

## 3. Initial Research Question Catalogue

> **Note:** Questions are catalogued here for review only and are **not** yet created in the live L7 workspace.

| ID | Domain | Research Objective | Required Data & Timeframe | Measurable Variables & Outcomes | Known Data Limitations |
|---|---|---|---|---|---|
| Q-D1-01 | D1 | Describe the empirical distribution of regular-session open-to-close percentage returns. | Verified NIFTY `5m` | `session_open`, `session_close`, `pct_change(open, close)` | Blocked until `config/nse_calendar.json` is verified for target dates. |
| Q-D2-01 | D2 | Compare 5m high-low range distributions across IST time-of-day buckets (09:15-10:00, 10:00-14:30, 14:30-15:30). | Verified NIFTY `5m` | `high - low`, `time_of_day` grouping | Intraday autocorrelation & session clustering require session-aware block bootstrap. |
| Q-D3-01 | D3 | Measure what fraction of total daily high-low range occurs within the opening 30 minutes (09:15-09:45 IST). | Verified NIFTY `5m` | `open_30m_range`, `full_session_range`, ratio | Requires verified full-session completeness (no `PARTIAL_SESSION` bias). |
| Q-D4-01 | D4 | Characterize 1m and 5m candle range quantiles (p05, median, q75, p95, IQR outliers). | Verified NIFTY `1m`, `5m` | `high - low`, `(high - low) / open` | Heavy tails and intraday seasonality. |
| Q-D5-01 | D5 | Compare forward 6-bar (30m) mean range following wide-range 5m bars vs non-wide bars. | Verified NIFTY `5m` | `bar_range > threshold`, `next_6_bars` mean range | Overlapping measurement windows when wide bars cluster. |
| Q-D6-01 | D6 | Measure conditional frequency of same-sign vs opposite-sign 5m bar following 3 consecutive directional bars. | Verified NIFTY `5m` | `sign(close - open)`, 3-bar run event | High multiple-testing risk across run lengths; requires Holm/BH correction. |
| Q-D7-01 | D7 | Describe the distribution of candle body-to-range ratios `abs(close - open) / (high - low)` across sessions. | Verified NIFTY `5m` | `body_ratio` (missing/undefined if `high == low`) | Zero-range bars yield `MISSING` under `div`, must not be coerced to 0. |
| Q-D8-01 | D8 | Evaluate price deviations from session VWAP. | NIFTY `1m`/`5m` + **Volume** | VWAP | **BLOCKED**: NIFTY index volume is `VOLUME_UNAVAILABLE`. |
| Q-D9-01 | D9 | Measure conditional intraday return and range when price opens above/below prior session high/low. | Verified NIFTY `5m` (multi-session) | `prior_session_high`, `prior_session_low` | Requires cross-session reference variable injection or L8 context builder. |
| Q-D10-01 | D10 | Describe overnight close-to-open gap distribution and subsequent first-hour range. | Verified NIFTY `5m` (consecutive sessions) | `overnight_gap_pct`, `first_hour_range` | Must exclude non-consecutive sessions across holidays/missing days. |
| Q-D11-01 | D11 | Compare intraday range profiles across low-dispersion vs high-dispersion prior-day regimes. | Verified NIFTY `5m` | Prior-day range terciles, current-day range | Regime thresholds must be pre-specified in frozen protocol to prevent snooping. |
| Q-D12-01 | D12 | Measure how 1m bar-range dispersion behaves inside top-decile 5m range bars. | Verified NIFTY `1m` + `5m` | 1m intra-bar range sum / max | Requires aligned `1m` and `5m` datasets; L7 currently binds one dataset per protocol. |

---

## 4. Question Prioritization Methodology

Questions are scored transparently on a 1-5 scale across seven unweighted/explicit criteria (never prioritized by resemblance to popular trading setups):

1. **Data Availability (1-5):** Are all required fields (`OHLC`, `is_complete`) present without `VOLUME_UNAVAILABLE`?
2. **Testability in L7 (1-5):** Can the question be expressed directly with current L7.3 AST operators without new engine features?
3. **Sample Requirements (1-5):** Can adequate independent sessions be obtained from available history?
4. **Misleading-Conclusion Risk (1-5, inverted):** Lower risk of overlapping windows, look-ahead bias, or regime overfitting scores higher.
5. **Research Value (1-5):** Does the finding establish foundational baseline distributions needed by downstream questions?
6. **Implementation Complexity (1-5, inverted):** Simpler, single-dataset, single-horizon designs score higher for Phase 1.
7. **Follow-Up Potential (1-5):** Does it unlock clear follow-up hypotheses?

### Initial Priority Tiers
- **Tier 1 (Foundational Baselines — Immediate after Calendar Verification):** D1 (`Q-D1-01`), D2 (`Q-D2-01`), D4 (`Q-D4-01`), D7 (`Q-D7-01`).
- **Tier 2 (Intraday Conditional Structure):** D3 (`Q-D3-01`), D5 (`Q-D5-01`), D6 (`Q-D6-01`).
- **Tier 3 (Multi-Session & Cross-Timeframe Extensions):** D9 (`Q-D9-01`), D10 (`Q-D10-01`), D11 (`Q-D11-01`), D12 (`Q-D12-01`).
- **Blocked / Deferred:** D8 (`Q-D8-01` — requires volume-bearing instrument data).

---

## 5. Data Requirements & Limitations

Observed directly from [config/nse_calendar.json](file:///c:/Users/jovin/Projects/ai_trading_desk/config/nse_calendar.json), [src/research/__init__.py](file:///c:/Users/jovin/Projects/ai_trading_desk/src/research/__init__.py), and L6/L7:

1. **Symbol & Timeframe Scope:** `SUPPORTED_RESEARCH_SYMBOLS = ("NIFTY",)`, `SUPPORTED_RESEARCH_TIMEFRAMES = ("1m", "5m")`.
2. **Volume Unavailability:** NIFTY 50 index bars carry `volume_status = "UNAVAILABLE"`. L7 `validate_protocol()` and `evaluate_expression()` reject/block volume-dependent protocols (`Q-D8-01`).
3. **Calendar Verification Gate:** `config/nse_calendar.json` currently has `"verified_date_ranges": []` and `"entries": []`. Until verified NSE trading dates, holidays, and special sessions are populated (or supplied via an explicitly verified test/research calendar), L6 `assess_dataset_readiness()` classifies datasets as `UNVERIFIED`, and L7 `ExperimentExecutionEngine` blocks execution by default.
4. **Cross-Session & Cross-Timeframe Scope:** L7.4 executes one `ResearchDataset` (single symbol, single timeframe) per `ExperimentProtocol`. Multi-session reference fields (prior-day H/L/C) and `1m`+`5m` joins require an explicit, additive context/dataset-alignment layer in a later L8 stage.

---

## 6. Research Dependency Map

```mermaid
flowchart TD
    CAL["Prerequisite: Verified NSE Calendar & L6 Dataset Readiness"] --> D1["D1: Intraday Session Returns"]
    CAL --> D2["D2: Time-of-Day Profiles"]
    CAL --> D4["D4: Volatility & Range Distributions"]
    CAL --> D7["D7: Candle Sequencing & Ratios"]

    D2 --> D3["D3: Opening-Session Behaviour"]
    D4 --> D5["D5: Range Expansion & Contraction"]
    D1 --> D6["D6: Directional Persistence & Reversal"]

    D1 --> D10["D10: Overnight Gaps (needs consecutive-session check)"]
    D4 --> D9["D9: Prior-Session H/L Relationships"]
    D4 --> D11["D11: Market Regime Characteristics"]
    D2 --> D12["D12: Cross-Timeframe (1m inside 5m)"]
    D5 --> D12

    VOL["Blocked: Volume-Bearing Data"] -.-> D8["D8: Session VWAP (BLOCKED for NIFTY Index)"]
```

---

## 7. L7 Integration Design

L8 will consume L7 **without modifying frozen L4–L7 internals**, orchestrating everything through `ResearchLabService` ([workflow.py](file:///c:/Users/jovin/Projects/ai_trading_desk/src/research/lab/workflow.py)):

1. **Idea & Taxonomy:** `lab.create_idea(title=..., category=domain_id, tags=(subdomain, theme))`
2. **Refinement & Feasibility:** `lab.refine_question(question_id, clarification=..., dataset=dataset)` — preserves original title, flags `VOLUME_UNAVAILABLE` and `UNVERIFIED` dates.
3. **Optional Hypothesis:** `lab.create_hypothesis(..., user_approved=True)` — only when a directional/non-directional hypothesis is explicitly approved by the researcher.
4. **Protocol & Freeze:** `lab.create_protocol(..., freeze=True, dataset=dataset)` — binds `dataset_id`, `dataset_fingerprint`, declarative ASTs, and `protocol_fingerprint`.
5. **Deterministic Execution:** `lab.execute_protocol(protocol_id, dataset)` — enforces `READY`/`READY_WITH_LIMITATIONS` gates, tracks exclusions, and captures `ExecutionObservationBundle`.
6. **Statistical Evaluation:** `lab.evaluate_execution(execution_id, config=...)` — enforces observation provenance, applies session-aware block bootstrap (`session_aware_block_percentile`), and flags dependence heuristics.
7. **Multiple-Testing Families:** `lab.evaluate_test_family(...)` — groups related tests within a domain/theme using Holm or Benjamini-Hochberg correction.
8. **Synthesis:** `lab.get_research_dossier(question_id)` — produces traceable `ResearchDossier` separating observed data, estimates, uncertainty, interpretation, and follow-up questions.

---

## 8. Research Execution Methodology

1. **Workspace Isolation:** Store L8 programme artifacts in a dedicated L8 workspace directory (e.g., `research_workspaces/nifty_l8/`), keeping test fixtures separate.
2. **Pre-Registration Discipline:** Freeze each `ExperimentProtocol` **before** inspecting outcome statistics; any parameter change requires `revise_protocol(..., allow_new_version=True)`.
3. **In-Sample vs Out-of-Sample Split:** For exploratory questions that tune thresholds (e.g., D5 wide-bar cutoffs, D11 regime terciles), split verified dates chronologically into an **exploratory window** and a **held-out confirmation window** before freezing the confirmation protocol.
4. **Negative & Inconclusive Preservation:** Archive or conclude questions with null/inconclusive findings in `ResearchDossier` with explicit `notes` and `follow_up_question_ids`.

---

## 9. Bias & Statistical Safeguards

- **Look-Ahead Bias:** Prevented by L7.4 `resolve_time_window()` (`offset >= 1` for forward windows) and `EXCLUSION_INSUFFICIENT_LOOKAHEAD` tracking at session/dataset ends.
- **Data Snooping / Multiple Testing:** Group all exploratory variations within a domain into an explicit `evaluate_test_family()` call; report both raw and adjusted p-values (`holm` / `benjamini_hochberg`).
- **Time-Series Dependence:** Use `BOOTSTRAP_METHOD_SESSION_BLOCK` (`session_aware_block_percentile`) by default for intraday NIFTY observations; never treat intraday bars as IID when `lag1_autocorrelation >= 0.20`, overlapping windows, or session clustering is flagged.
- **Volume & Missing-Data Integrity:** Never coerce `VOLUME_UNAVAILABLE` or zero-range divisions to `0`; preserve `MISSING` and audit all exclusions.
- **Calendar Uncertainty:** Never fabricate regular-session expectations for unverified dates; block `UNVERIFIED` datasets at execution time.

---

## 10. Proposed L8 Stage Roadmap

| Stage | Scope | Key Deliverable |
|---|---|---|
| **L8.0 (Current)** | Discovery, taxonomy, catalogue, prioritization, readiness & bias design | `docs/research/L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md` |
| **L8.1** | **Data & Calendar Readiness Preparation:** Populate/verify NSE calendar for target historical window and build verified L6 `ResearchDataset`s (`1m`, `5m`); inventory actual PostgreSQL coverage. | Verified calendar & L6 coverage/readiness report |
| **L8.2** | **Programme Seeding & Tier 1 Baselines (D1, D2, D4, D7):** Seed Tier 1 questions in L8 workspace, refine, freeze protocols, execute, and evaluate statistically. | Tier 1 `ResearchDossier`s + baseline report |
| **L8.3** | **Tier 2 Intraday Structure (D3, D5, D6):** Opening-session, range expansion/contraction, and directional run studies with explicit multiple-testing families. | Tier 2 `ResearchDossier`s + family correction report |
| **L8.4** | **Cross-Session & Cross-Timeframe Extensions (D9, D10, D11, D12):** Add any approved read-only session-context helper if needed, then execute Tier 3 studies with out-of-sample splits. | Tier 3 `ResearchDossier`s |
| **L8.5** | **Programme Synthesis & Archive:** Cross-domain synthesis report, inconclusive/negative findings archive, and L8 release freeze. | L8 Final Research Synthesis Report |

---

## 11. Design Decisions Requiring User Approval

Before starting **L8.1**, please confirm:
1. **Calendar Verification Source:** How should official NSE holiday and special-session dates for the target historical range be supplied into `config/nse_calendar.json` (e.g., official NSE holiday circular data)?
2. **Historical Date Range & Sample Horizon:** What target historical date range in PostgreSQL should be audited in L8.1 for `1m` and `5m` NIFTY data?
3. **Domain 8 (VWAP) Disposition:** Confirm that Domain 8 remains **marked BLOCKED** for NIFTY index bars (since `VOLUME_UNAVAILABLE`) rather than introducing any synthetic volume proxy.
4. **Tier 1 Execution Order:** Approve starting empirical execution with Tier 1 baseline domains (**D1, D2, D4, D7**) in L8.2 before moving to conditional/multi-session domains.
