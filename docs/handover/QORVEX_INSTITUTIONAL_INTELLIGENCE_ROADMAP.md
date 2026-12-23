# QORVEX Institutional Intelligence Roadmap

> **Note:** M2.4 is the immediate next milestone. Do NOT begin M2.4 implementation until the owner explicitly instructs Cursor to start.

## 1. M2.4: NIFTY Breadth and Constituent Participation Foundation (Next)
- **Objective:** Distinguish broad NIFTY 50 constituent participation from index moves concentrated in a few heavyweights.
- **Deliverable:** Independent `src/breadth_intelligence/` module (registry, point-in-time membership model, SQLite WAL store, breadth/concentration analytics, permission gate, read-only service, deterministic tests, docs).
- **Dependencies:** M2.0–M2.3 patterns.
- **Data & Permission Requirements:** Point-in-time NIFTY 50 constituent membership & weights; `PAID_SUBSCRIPTION_REQUIRED` / `AVAILABLE_PERMISSION_UNCONFIRMED` must fail closed without survivorship bias or fabrication.
- **Acceptance Criteria & Stop Condition:** Zero survivorship bias, zero look-ahead bias, synthetic fixtures separated, deterministic tests pass; stop after delivering foundation + report.

## 2. M2.5: Reproducible Dataset Builder and Quality Certification
- **Objective:** Assemble versioned, `as_of`-aligned multi-modal research datasets (NIFTY price, regime, macro, sector, volatility, breadth) with explicit quality certification manifests.
- **Deliverable:** Dataset builder + quality certification pipeline + SHA-256 manifests.
- **Dependencies:** M2.1–M2.4.
- **Data & Permission Requirements:** Only authorised/verified datasets; unverified CSVs/synthetic fixtures explicitly tagged and isolated.
- **Acceptance Criteria & Stop Condition:** Reproducible dataset checksums, zero look-ahead leakage, all quality gates enforced; stop on certification report.

## 3. M2.6: Unified Institutional Intelligence Integration
- **Objective:** Synthesize macro, sector, volatility, breadth, and price-regime evidence into a unified descriptive market interpretation snapshot (read-only).
- **Deliverable:** Unified Institutional Analyst research schema and read-only UI/API summary.
- **Dependencies:** M2.5.
- **Data & Permission Requirements:** Authorised live/research feeds; honest degradation when optional components are unavailable.
- **Acceptance Criteria & Stop Condition:** Deterministic synthesis, no trading recommendations or execution coupling; stop on verification report.

## 4. M3: Historical Intelligence Lab
- **Objective:** Chronological offline laboratory for testing multi-factor regime, volatility, sector, and breadth hypotheses without look-ahead bias.
- **Deliverable:** Reproducible experiment runner, walk-forward/out-of-sample evaluator, and evidence ledger.
- **Dependencies:** M2.5–M2.6.
- **Acceptance Criteria & Stop Condition:** Reproducible experiments recorded in knowledge/research store; stop after M3 validation report.

## 5. Future Phases (Post-M3, Strictly Gated)
1. **Historical Analogue Research:** Retrieving structurally similar historical market regimes.
2. **Conditional Market Scenarios & Evidence-Based Probability Estimation:** Out-of-sample calibrated conditional distributions.
3. **Scenario Invalidation & Forecast Outcome Tracking:** Tracking when/why scenarios fail and logging forecast accuracy.
4. **Unified AI Institutional Analyst & Strategy Intelligence:** Combining validated research with strategy selection.
5. **Controlled Integration with Deterministic Risk Engine:** Only after explicit owner approval and statistical validation.
6. **Broker Integration & Production Readiness:** Only after Zerodha/exchange approvals, static IP/whitelisting, and explicit owner authorisation to change safety gates.
