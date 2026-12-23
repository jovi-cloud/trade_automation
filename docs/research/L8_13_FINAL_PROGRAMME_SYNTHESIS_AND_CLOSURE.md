# L8.13: Final NIFTY Market Behaviour Research Programme Synthesis, Archive & Closure

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)  
**Programme Status:** **FORMALLY CLOSED** (Tier 1 & Core Tier 2 Complete; D8 & Tier 3 D9–D12 Formally Blocked)

---

## 1. Executive Summary
The **L8 NIFTY Market Behaviour Discovery Programme** systematically investigated the empirical behaviour of `NSE:NIFTY 50` (`instrument_token = 256265`) across `2024–2025` Exploratory and `2026` Confirmation (`2026-01-01`–`2026-12-09`) historical datasets (`324,966` total `1m` and `5m` bars) using the frozen L6/L7 research infrastructure.

Across **8 completed core research studies** (4 Tier 1 + 4 Tier 2):
- **Supported Structural Invariants:** Intraday volatility is heavily concentrated in the opening window (**D2**: `09:15–10:00 IST` `+70%–83%` wider, $d = 1.22–1.57$; **D3**: `09:15–09:45 IST` captures `51.8%–53.6%` of full-day range), bar ranges are right-skewed and serially correlated with super-$\sqrt{5}$ (`~2.43×`) `5m/1m` scaling (**D4**), and post-top-decile `30m` ranges remain elevated above baseline (**D5**: $d = 0.92$, `p_adj = 0.00400`) even while contracting relative to the initial spike bar (`91.3%–94.5%`).
- **Supported Morphology Difference:** `1m` bars exhibit moderately higher body-to-range ratios than `5m` bars (**D7-01**: $d = 0.54–0.67$, `p_adj = 0.00400`).
- **Null / Non-Replicating / Practically Null Findings:** Unconditional full-session open-to-close drift is indistinguishable from zero (**D1**), narrow-body (`< 0.25`) candle transitions do not predict next-bar range or body ratio (**D7-02**: `11/12` Holm tests non-significant), and 3-bar directional runs (**D6**) show virtually 50/50 persistence vs reversal in `2026` (`49.72%` vs `50.09%`).
- **Data-Quality & Scope Governance:** No trading strategies, profitability claims, or volume-based NIFTY proxies were introduced; a `2026-08-03..2026-12-04` late-session (`15:15–15:29 IST`) zero-range anomaly (`1,193` `1m`, `173` `5m` bars) was audited and isolated; and the L8.12 CI estimand discrepancy was resolved as two distinct, valid estimands (event-weighted vs unweighted session-mean).

---

## 2. Programme Objectives & Scope
- **In Scope:** `NSE:NIFTY 50` (`token = 256265`), `1m` and `5m` OHLC bars (`2024-01-01`–`2026-12-09`), verified `2024–2026` NSE calendar (`config/nse_calendar.json`), strict Exploratory (`2024–2025`) vs Confirmation (`2026`) splits, and reproducible `ResearchLabService` execution.
- **Out of Scope:** Trading strategies, entry/exit signals, profitability claims, volume-based indicators (`VOLUME_UNAVAILABLE`), individual stocks, live broker execution, and L4–L7 code changes.

---

## 3. Completed Stage Inventory
All 19 L8 stages (`L8.0` through `L8.12`, including calendar provenance `L8.1A`–`L8.1D` and backfill/audit `L8.2`–`L8.3`) are archived with full clickable links in [L8_RESEARCH_INDEX.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_RESEARCH_INDEX.md).

---

## 4. Tier 1 Synthesis (`D1 → D2 → D4 → D7`)

| Domain / Question | Protocol (`v1`) & SHA-256 | Exp (`2024–2025`) | Conf (`2026`) | Verdict & Interpretation |
|---|---|---|---|---|
| **D1: `L8-Q-D1-01`** *(Session Drift)* | `proto_l8_q_d1_01` `9c9938cf...02b210391b` | `492` sess, mean `-0.0228%` (`[-0.0745%, +0.0302%]`) | `230` sess, mean `-0.0071%` (`[-0.0857%, +0.0700%]`) | **Null:** No unconditional intraday drift (`p = 0.7532`, $d = -0.0229$). |
| **D2: `L8-Q-D2-01`** *(Time-of-Day Range)* | `proto_l8_q_d2_01` `20ef1893...ae5176280f` | `492` sess; `B1=36.25` vs `19.79–21.31` pts | `230` sess; `B1=39.32` vs `21.53–22.96` pts | **Supported:** `B1` (`09:15–10:00`) `+70–83%` larger ($d = 1.22–1.57$, `p_adj = 0.00599`); `B2/B3/B4` differences did not replicate. |
| **D4: `L8-Q-D4-01`** *(Bar-Range Dist.)* | `1m`: `cb153e63...` / `5m`: `c8f1367d...` | `1m` `91.9k`/`92.7k`; `5m` `36,912` (`mean 22.57`, `lag1=0.53`) | `1m` `86,250`; `5m` `17,250` (`mean 24.12`, `lag1=0.40`) | **Supported (skew/clustering/scaling `2.43×`) / Mixed** (`~6.5%` temporal shift, $|d| = 0.18–0.20$). |
| **D7: `L8-Q-D7-01`** *(Body-to-Range Ratio)* | `1m`: `fd5ce3c6...` / `5m`: `071efef5...` | `1m` `0.489`/`0.488`; `5m` `0.467` (`lag1=0.002`) | `1m` `0.497` (`1,193` `MISSING`); `5m` `0.474` (`173` `MISSING`) | **Supported (`1m > 5m`, $d = 0.54–0.67$, `p_adj = 0.004`) / Mixed** (`< 0.009` temporal shift). |

---

## 5. Tier 2 Synthesis (`D3`, `D7-02`, `D6`, `D5`)

| Domain / Question | Protocol (`v1`) & SHA-256 | Exp (`2024–2025`) | Conf (`2026`) | Verdict & Interpretation |
|---|---|---|---|---|
| **D3: `L8-Q-D3-01`** *(Opening 30m Share)* | `proto_l8_q_d3_01_clean` `78c5dc83...0520503` | `492` sess, mean `0.5183` (`[0.5007, 0.5353]`) | `230` sess, mean `0.5357` (`[0.5133, 0.5594]`) | **Supported:** Opening 30m captures `~52%–54%` of full-day range (`p = 0.28971`, $d = -0.0900$). |
| **D7-02: `L8-Q-D7-02`** *(Narrow-Body Trans.)* | `1m`: `a7a3edba...` / `5m`: `7c478492...` | `1m` `184,059` pairs; `5m` `36,408` pairs | `1m` `84,745` pairs; `5m` `16,765` pairs | **Null / Not Supported:** `11/12` Holm tests non-significant; `5m_exp` $P(N \mid N)$ diff did not replicate (`p_adj = 0.10989`). |
| **D6: `L8-Q-D6-01`** *(3-Bar Persist/Rev)* | `proto_l8_q_d6_01` `60242d4f...10ef2c5` | `8,084` events (`47.40%` persist / `52.47%` rev) | `4,039` events (`49.72%` persist / `50.09%` rev) | **Mixed / Practically Null:** Weak `2024–2025` reversal attenuated to `~50/50` in `2026` (`~0.001%` cont. return). |
| **D5: `L8-Q-D5-01`** *(Fwd 6-Bar Range)* | `proto_l8_q_d5_01` `eda5fd12...bd1b24` | `3,461` events (`>39.20`), `36.80` vs `19.85` ctrl | `1,806` events, `33.92` vs `21.40` ctrl | **Supported:** Post-spike 30m range elevated above ctrl ($d = 0.92$, `p_adj = 0.00400`), contracting vs anchor (`91%–95%`). |

---

## 6. Statistical Methodology Audit
- **Bootstrap & Permutation Tests (`stats_math.py`):** Bar-level `session_aware_block_percentile` preserves within-session dependence, while session-level aggregation + `iid_percentile` + Phipson-Smyth permutation tests eliminate within-session autocorrelation. Cross-day volatility clustering (`D4`, `D5`) remains a caveat for strict cross-day exchangeability, addressed by pairing p-values with effect sizes (`Cohen's d`, `Hedges' g`, `Cliff's delta`).
- **Event-Weighted vs Unweighted Session Statistics:** Large event-count sessions weigh more in pooled summaries (`D5`, `D6`), whereas unweighted session-mean tests treat every day equally. Both must be reported when event counts vary across days.
- **Multiple Testing & Reproducibility:** Holm-Bonferroni FWER correction was applied per test family; all runs used `seed = 42`, `R = 1000`, strict chronological OOS splits, and SHA-256 fingerprints (`determinism_match = True` verified on repeated `5m_conf` runs in `L8.4`–`L8.12`).

---

## 7. L8.12 Confidence Interval Discrepancy Resolution
- **Observed Discrepancy:** `L8.12` reported pooled event forward 6-bar means (`36.80` pts Exp; `33.92` pts Conf) alongside session-mean 95% CIs (`[27.72, 29.38]` Exp; `[27.53, 29.25]` Conf) that did not contain `36.80` or `33.92`.
- **Verification (`l8_12_results.json`):** No calculation error occurred; the two figures represent **different estimands**:
  1. **Pooled Event-Weighted Mean (`36.80` Exp / `33.92` Conf):** Average across all `3,461` / `1,806` qualifying events, giving higher weight to volatile sessions that generate many top-decile bars.
  2. **Unweighted Session-Level Mean (`point_estimate = 28.51` Exp, `CI [27.72, 29.38]`; `28.39` Conf, `CI [27.53, 29.25]`):** Average of per-session event means across `485` / `228` sessions, giving equal weight to each trading day.
- **Resolution:** Both estimands are mathematically valid; `L8.12` original records remain untouched, and future reports should explicitly list the session-level `point_estimate` (`28.51` / `28.39`) directly beside its session-mean CI.

---

## 8. Dataset, Calendar & Data-Quality Anomaly Assessment
- **Instrument:** `NSE:NIFTY 50` (`token = 256265`, `source = 'kite_historical'`, `volume_status = 'UNAVAILABLE'`).
- **Registered Partitions (`<= 250,000` rows/execution):**
  - `1m`: `NIFTY_1M_2024` (`nifty-1m-9d0027775766df28`, `91,869` rows, `245` sess), `NIFTY_1M_2025` (`nifty-1m-75a409d85d0e45e6`, `92,685` rows, `248` sess), `NIFTY_1M_2026` (`nifty-1m-112e77b381f6c5e2`, `86,250` rows, `230` sess). Total: `270,804` `1m` rows.
  - `5m`: Exploratory `2024–2025` (`nifty-5m-8f0144920a769546`, `36,912` rows, `493` sess incl. `12`-bar `2025-10-21` Muhurat), Confirmation `2026` (`nifty-5m-f9968da35afa149a`, `17,250` rows, `230` sess). Total: `54,162` `5m` rows.
- **Calendar Boundaries & Readiness:** `2024-01-01`–`2026-12-31` verified in `config/nse_calendar.json` (with `2024-11-20` corrected to `HOLIDAY` in `L8.2B`); `2020–2023` remains `UNVERIFIED`. All datasets carry `READY_WITH_LIMITATIONS` (`2024-04-23` `369/375` `1m` bars; `7` weekend/evening special sessions).
- **2026 Zero-Range Anomaly:** `1,193` (`1m`) and `173` (`5m`) contiguous `O = H = L = C` bars (`is_complete = True`, `source = 'kite_historical'`) from **`2026-08-03` through `2026-12-04`** (`85/88` trading days) concentrated at `15:15–15:29 IST` (plus `1` earlier `1m` bar on `2025-12-15 15:16 IST`). Upstream cause remains **unresolved**.

---

## 9. Remaining L8.1 Catalogue Classification

| Question ID | Domain | Final Classification | Reason / Notes |
|---|---|---|---|
| `L8-Q-D1-01`, `D2-01`, `D4-01`, `D7-01`, `D3-01`, `D7-02`, `D6-01`, `D5-01` | D1–D7 | **Completed** | All 8 core Tier 1 & Tier 2 studies executed and documented. |
| `L8-Q-D8-01` | D8 (Session VWAP) | **Formally Blocked** | `VOLUME_UNAVAILABLE` on NIFTY 50 index. |
| `L8-Q-D9-01`, `D10-01`, `D11-01` | D9–D11 (Cross-Session) | **Formally Blocked** | L7.4 AST lacks cross-session prior-day H/L/C/regime injection. |
| `L8-Q-D12-01` | D12 (Cross-Timeframe) | **Formally Blocked** | L7.4 executes one `ResearchDataset` (single timeframe) per protocol. |
| `L8-Q-D1-02`, `L8-Q-D1-03`, `L8-Q-D2-02` | D1 / D2 | **Optional / Not Required** | Exploratory extensions not required for programme closure. |
| `L8-Q-D4-02` | D4 (1m Micro-Compression) | **Deferred (Confounded)** | Confounded by `2026-08-03..12-04` `15:15–15:28` zero-range anomaly. |

---

## 10. Frozen-Layer Isolation, Regression & Git State
- **Frozen Commits Verified:** L4 `bf89b0b`, L5 `d679a4b`, L6 `4502356`, L7 `17e3802`.
- **Frozen-Layer Isolation:** `git diff --stat 17e3802 -- src/ tests/ config/nse_calendar.json` shows `0` changes in `src/` and `tests/`, and `config/nse_calendar.json` unchanged since `L8.2B`. No Git commits or pushes were made.
- **Regression Results:**
  - L7 Research Suite (`6` modules): **`52/52` passed** (`3.690s`).
  - Full Discovery (`unittest discover -s tests`, `BypassSandbox: true`): **`532/533` passed** (`1` thread-timing failure in `test_08_to_15_session_renewal_lifecycle_and_provider_token_reload` under full-suite load); standalone `tests.test_recovery_runtime_integration` passed **`5/5`** (`0.552s`).

---

## 11. Final Programme Verdict & Recommended Next Project Level
- **L8 Research Programme:** **COMPLETED** (all 4 Tier 1 + 4 core Tier 2 studies executed with reproducible SHA-256 provenance).
- **Formally Blocked Questions:** `D8` (`VOLUME_UNAVAILABLE`) and `D9`–`D12` (L7.4 single-session/timeframe scope).
- **Pending Platform / Trading Capabilities:** Cross-session/cross-timeframe L7.4 context support, volume-bearing instrument data (e.g., NIFTY futures), and any L9 strategy-design / backtesting / execution layers remain **unimplemented** and out of scope for L8.
- **Recommended Next Project Level:** **L9 — Strategy Hypothesis Formulation & Controlled Backtesting Architecture** (or, if `D9`–`D12` multi-session/cross-timeframe NIFTY research is desired first, an explicit L7.4 cross-session context extension), **awaiting explicit user approval**.
