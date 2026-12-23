# L9: Final Programme Closure & Archive Report

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`) | L8 Closed (`L8.13`)  
**Programme Status:** **FORMALLY CLOSED (L9.5)**

---

## 1. Executive Summary
The **L9 Strategy Hypothesis Formulation & Controlled Backtesting Programme** evaluated whether empirical NIFTY 50 market-structure findings from L8 translate into statistically robust, transaction-cost-resilient trading edges at the index level. Across four pre-registered hypotheses (`L9-H-01` through `L9-H-04`) tested with an isolated, deterministic `5m`-signal / `1m`-execution backtesting engine (`src/backtest/`) over `2024–2025` Exploratory (`492` sessions) and `2026` Confirmation (`230` sessions), **none of the four hypotheses demonstrated a statistically robust, outlier-independent net edge**. Consequently, **no strategy is promoted or authorised for live trading**, historical options data acquisition has been dropped from this programme, `src/backtest/` is preserved as reusable research infrastructure, and **L9 is formally closed**.

---

## 2. Programme Objectives & Stage Summary
- **L9.1:** Read-only audit of the existing trading desk and formulation of a falsifiable hypothesis register (`L9-H-01`–`L9-H-07`). Confirmed `0` pre-existing backtesting modules and noted F&O equity agents (`MarketSentimentAgent`, `MomentumScanner`, `TradeCandidateEvaluator`) are not applicable to NIFTY index/options strategies.
- **L9.2:** Built an isolated, deterministic NIFTY 50 index-level backtesting engine (`src/backtest/`) with `5m` signal generation, next-bar `1m` open fills, `1m` stop/target/gap/same-bar-conflict (`stop_first`) resolution, `15:10 IST` EOD liquidation (avoiding the `15:15–15:29` zero-range anomaly), `PointCostModel` (`TradeCosts` integration), and `DailyRiskState` (`3` trades/day, `4R` daily cap).
- **L9.3:** Executed `L9-H-01` through `L9-H-04` independently across `2024–2025` and `2026` at `1×` (`3.0` pts RT), `2×` (`6.0` pts RT), and `3×` (`9.0` pts RT) costs with Holm multiple-testing correction.
- **L9.4:** Conducted outlier, threshold-sensitivity, time-of-day, and drawdown/recovery audits on `L9-H-02`.

---

## 3. Final Hypothesis Classifications & Empirical Evidence

| Hypothesis | `1×` Exp Net (PF / Daily 95% CI) | `1×` Conf Net (PF / Daily 95% CI) | Final Classification |
|---|---|---|---|
| **`L9-H-01`: Opening Range Breakout** | `+2,499.6` (`1.11`, `[-5.49, +14.66]`) | `+1,098.4` (`1.09`, `[-10.33, +20.14]`) | **Mixed / Inconclusive** |
| **`L9-H-02`: Volatility-Conditioned Expansion** | `+2,717.6` (`1.16`, `[-3.83, +14.65]`) | `+2,060.6` (`1.23`, `[-4.24, +22.41]`) | **Mixed / Outlier-Dependent; not robust for strategy promotion** |
| **`L9-H-03`: Failed-Breakout Fade** | `-3,219.1` (`0.74`, `[-9.92, -3.14]`) | `-846.6` (`0.87`, `[-8.96, +1.61]`) | **Archived / Falsified** |
| **`L9-H-04`: Afternoon Range Breakout** | `+1,092.4` (`1.11`, `[-3.82, +8.22]`) | `+1,529.3` (`1.30`, `[-2.55, +16.05]`) | **Mixed / Inconclusive** |

### Why No Strategy Qualified for Promotion
1. **Outlier Dominance in `L9-H-02`:** Removing just the **10 most profitable sessions** turned **both** Exploratory (`+2,717.6` → **`-688.6` pts**) and Confirmation (`+2,060.6` → **`-444.9` pts**) **negative**. Top 10% of sessions accounted for `383.3%` (Exp) and `238.6%` (Conf) of total net profit, while daily all-session median P&L was `0.00` pts.
2. **Uncertainty & Statistical Indistinguishability:** All positive `1×` daily 95% CIs spanned zero, and across all 5 `D5` thresholds (`35`–`45` pts), `L9-H-02` was statistically indistinguishable from unconditioned `L9-H-01` (`p_adj = 1.00000`).
3. **Drawdowns & Cost Fragility:** `L9-H-01` and `L9-H-04` turned negative under `2×`–`3×` costs; `L9-H-02` suffered `1,462–1,526` pt drawdowns and ended `253` sessions underwater in Exploratory; `L9-H-03` was strictly negative.
4. **Index-Point vs Executable Profitability:** Positive index-point backtest results do **not** establish executable trading profitability without a verified tradable contract, lot size, bid/ask spread, and rupee brokerage/margin model.

---

## 4. Backtesting Infrastructure Preservation (`src/backtest/`)
`src/backtest/` and [test_backtest_engine.py](file:///c:/Users/jovin/Projects/ai_trading_desk/tests/test_backtest_engine.py) (`8/8` passed in `0.083s`) are preserved intact as deterministic research infrastructure:
- **Capabilities:** Aligned `5m`/`1m` loading, `NseMarketCalendar` gating, next-bar `1m` fills, gap/conflict (`stop_first`) handling, `15:10 IST` EOD flat, point-cost `1×`/`2×`/`3×` scaling, `DailyRiskState`, SHA-256 `config_hash` & `result_fingerprint`.
- **Limitations:** Not a production live-execution system; models index points rather than INR options/futures contracts, lot sizes, or live order routing.

---

## 5. Deferred/Dropped Scope, Isolation & Git Audit
- **Deferred / Dropped:** Historical NIFTY options data acquisition and `L9-H-07` options simulation were dropped from L9; `L9-H-05` (`D8` VWAP) remains blocked by `VOLUME_UNAVAILABLE`; `L9-H-06` (`D9`/`D10`) remains deferred.
- **Frozen-Layer Isolation:** Verified commits L4 `bf89b0b`, L5 `d679a4b`, L6 `4502356`, L7 `17e3802`. `git diff --stat 17e3802` confirmed `0` changes to frozen L4–L7 `src/` modules and `config/nse_calendar.json` unchanged since `L8.2B`. No Git commits or pushes were made.

---

## 6. Formal Closure & Recommended Next Programme
**L9 is formally closed.** No strategy is approved for live or automated execution.

**Recommended Next Programme (Awaiting Explicit Approval):** **Operational AI Trading Desk Readiness** — focusing on live NIFTY market-data monitoring, feed-health & freshness monitoring, market-session controls, market-condition/volatility reporting, deterministic risk monitoring, alerts/notifications, trade journal & reporting, an operational dashboard, and paper-trading infrastructure (without automated strategy execution).
