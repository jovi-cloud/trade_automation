# L8.9: Controlled NIFTY 50 Opening 30-Minute Range Share Research (`L8-Q-D3-01`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This Tier 2 experiment investigated **`L8-Q-D3-01`** (*Opening 30-Minute Range Share*) across complete 75-bar regular `NSE:NIFTY 50` `5m` sessions (`2024–2025` Exploratory: `492` sessions; `2026` Confirmation: `230` sessions). Across both periods, the opening 30 minutes (`09:15–09:45 IST`, six `5m` bars `09:15`–`09:40`) accounted for **just over half** of the full-session high-low range on average (`51.83%` exploratory, `95% CI [50.07%, 53.53%]`, median `49.35%`; `53.57%` confirmation, `95% CI [51.33%, 55.94%]`, median `53.15%`). Dispersion across sessions was wide (`SD ≈ 0.19`, `IQR ≈ 0.26–0.27`, spanning `0.0911` to `1.0000`), and the difference between `2024–2025` and `2026` was small and not statistically significant (`diff = -0.0174`, Cohen's $d = -0.0900$, `p = 0.28971`).

---

## 2. Exact Research Question
- **ID:** `L8-Q-D3-01` (Domain **D3 — Opening-Session Behaviour**, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md) & [L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md))
- **Exact Objective:** *Measure what fraction of total daily high-low range occurs within the opening 30 minutes (`09:15–09:45 IST`).*
- **Variables & Timeframe:** `open_30m_range`, `full_session_range`, and their ratio on verified NIFTY `5m`.
- **Hypothesis (`hyp_877bb449d86c`, user-approved):**
  - **Null Hypothesis ($H_0$):** Mean opening 30-minute (`09:15–09:45 IST`) range share of full-session range does not differ between `2024–2025` (exploratory) and `2026` (confirmation).
  - **Alternative Hypothesis ($H_1$):** Non-directional — mean opening 30-minute range share differs between `2024–2025` and `2026`.
- **Volume Independence:** Uses only `high`, `low`, `close`, and `is_complete`; `VOLUME_UNAVAILABLE` has no impact.

---

## 3. Protocol Definition & Hash
- **Protocol ID / Version:** `proto_l8_q_d3_01_clean` `v1` (`frozen = True`, `validation_status = VALID`)
- **Protocol SHA-256 Fingerprint:** `78c5dc83183c17246ce1f79f170e07c9be9336f78b27de05ffb489e280520503`
- **Declarative Variables & Metrics:** `bar_range = high - low`, `session_high = max(high)` by `session_date`, `session_low = min(low)` by `session_date`, `session_bar_count = count(close)` by `session_date`.
- **Exclusion Rules:** Incomplete bars, non-75-bar sessions (`2025-10-21` Muhurat `12` bars), and `full_session_range == 0` (`MISSING`, never coerced to `0`).
- **Dependence & Reproducibility:** Session-level ratios (`1` observation per session), `iid_percentile` 95% bootstrap CIs (`R=1000, seed=42`), two-sample permutation test (`R=1000, seed=42`), and consecutive-session `lag1_autocorrelation`.

---

## 4. Dataset Identifiers & Sample Periods

| Period | Dataset ID | Dataset SHA-256 | Input Bars | Eligible Sessions | Excluded Sessions |
|---|---|---|---:|---:|---|
| **Exploratory (`2024–2025`, `5m`)** | `nifty-5m-8f0144920a769546` | `8f0144920a7695463205a66a31c1a76d94e71861946b10cee197915fb3c0070f` | `36,912` | `492` | `2025-10-21` (`12` bars, Muhurat) |
| **Confirmation (`2026-01-01`–`2026-12-09`, `5m`)** | `nifty-5m-f9968da35afa149a` | `f9968da35afa149a4eeb4f29864a627cae87ab3f8c35741bbba9b6770f142c1e` | `17,250` | `230` | `0` |

Both datasets carry L6 readiness `READY_WITH_LIMITATIONS` (`missing_data_sessions=5` exp, `missing_data_sessions=2` conf).

---

## 5. Opening-Window & Full-Session Range Calculations
- **Opening 30-Minute Range (`09:15–09:45 IST`):** Computed across the exact **6** five-minute bars with IST open timestamps `09:15`, `09:20`, `09:25`, `09:30`, `09:35`, and `09:40`:
  $$\text{open\_30m\_range} = \max_{t \in [09:15, 09:40]} (\text{high}_t) - \min_{t \in [09:15, 09:40]} (\text{low}_t)$$
- **Full-Session Range:** Computed across all `75` complete `5m` bars (`09:15–15:25 IST`):
  $$\text{full\_session\_range} = \text{session\_high} - \text{session\_low}$$
- **Range Share Ratio:** $\text{open\_30m\_share} = \frac{\text{open\_30m\_range}}{\text{full\_session\_range}}$ (if $\text{full\_session\_range} == 0$, evaluates to `MISSING`).

---

## 6. Data-Quality Checks
- `0` incomplete bars (`is_complete = false`), `0` opening-window bar-count mismatches (all `722` eligible sessions had exactly `6` bars in `09:15–09:40`), `0` zero-denominator sessions, and `0` out-of-bounds ratios (`0 < share <= 1` for all `722` sessions).
- The `2026-08-03..2026-12-04` `15:15–15:25` zero-range anomaly (`Section 4` of `L8.8`) does not zero out full-session range because all `230` confirmation sessions have positive `full_session_range` (`min = 72.90` pts).

---

## 7. Exploratory (`2024–2025`) & Confirmation (`2026`) Results

| Metric | Exploratory (`2024–2025`, `n = 492`) | Confirmation (`2026`, `n = 230`) |
|---|---:|---:|
| **Mean Range Share** | `0.5183` (`51.83%`) | `0.5357` (`53.57%`) |
| **95% Bootstrap CI (`R=1000, seed=42`)** | `[0.5007, 0.5353]` | `[0.5133, 0.5594]` |
| **Median Range Share** | `0.4935` (`49.35%`) | `0.5315` (`53.15%`) |
| **Std Dev / Variance** | `0.1968 / 0.0387` | `0.1859 / 0.0346` |
| **Q25 / Q75 / IQR** | `0.3704 / 0.6441 / 0.2737` | `0.3871 / 0.6480 / 0.2609` |
| **Min / Max** | `0.0911 / 1.0000` | `0.1780 / 1.0000` |
| **P01 / P05 / P10** | `0.1486 / 0.2326 / 0.2749` | `0.2095 / 0.2741 / 0.3075` |
| **P90 / P95 / P99** | `0.7784 / 0.8789 / 1.0000` | `0.7871 / 0.8842 / 1.0000` |
| **Pearson Skewness Proxy** | `+0.3774` | `+0.0674` |
| **`exact_1` Sessions (`share == 1.0`)** | `13` (`2.64%`) | `4` (`1.74%`) |
| **Consecutive-Session `lag1`** | `-0.0406` | `-0.0130` |
| **Mean `open_30m_range` (pts)** | `106.16` (med `94.30`, SD `55.56`) | `125.03` (med `114.40`, SD `62.19`) |
| **Mean `full_session_range` (pts)** | `226.70` (med `200.33`, SD `131.49`) | `250.33` (med `223.23`, SD `115.04`) |

---

## 8. Statistical Comparison, Effect Sizes & Confidence Intervals
- **Exploratory (`2024–2025`, `n = 492`) vs Confirmation (`2026`, `n = 230`):**
  - **Mean Difference:** `-0.017405` (`-1.74` percentage points; relative `-3.25%`)
  - **Effect Sizes:** Cohen's $d = -0.0900$, Hedges' $g = -0.0899$, Cliff's $\delta = -0.0556$
  - **Two-Sided Permutation Test (`R=1000, seed=42`):** `p = 0.28971` (`rejected = False` at $\alpha = 0.05$; single-test family, no multiple-testing adjustment needed).
- **Session-Level Dependence:** Consecutive-session `lag1` is near zero (`-0.0406` exp, `-0.0130` conf), supporting session-level exchangeability under $H_0$.

---

## 9. Qualified Comparison with L8.5 (`L8-Q-D2-01`)
- **What Differs:** `L8.5` (`L8-Q-D2-01`) measured **individual 5m bar ranges** across the opening **45-minute** bucket (`09:15–10:00 IST`, 9 bars/session), finding `36.25–39.32` pts per bar (`+70.1%` to `+83.2%` above mid-day/close). `L8.9` (`L8-Q-D3-01`) measures the **cumulative 30-minute** (`09:15–09:45 IST`, 6 bars/session) session-window range divided by the **full-session high-low range**.
- **Consistency & Non-Interchangeability:** Both findings are directionally consistent — opening activity contributes disproportionately to intraday price excursion (`~52–54%` of daily range in the first `8%` of session time, `6/75` bars). However, they are **not interchangeable**: `B1` bar-range averages do not capture how often the opening 30m high/low contains later intraday extremes (`exact_1 = 1.74%–2.64%`), nor the wide session-to-session dispersion (`IQR ≈ 0.26–0.27`, `P05 ≈ 0.23–0.27` to `P95 ≈ 0.88`).

---

## 10. Limitations & Final Verdict
- **Limitations:** Excludes `2025-10-21` Muhurat (`12` bars); `2026-08-03..2026-12-04` has late-session `15:15–15:25` flat bars (without zeroing `full_session_range`, though any suppressed late-day move could slightly inflate `open_30m_share` on those days); `volume_status = UNAVAILABLE`; `open_30m_share` is purely descriptive and does **not** imply that opening range predicts final-day direction or breakout profitability.
- **Final Verdict:** **Supported (for stable `~52%–54%` mean opening 30m range share with wide cross-session dispersion and no significant shift between `2024–2025` and `2026`, `p = 0.28971`)**.

---

## 11. Reproducibility & Regression Verification
- **Exploratory Execution:** `exec_f2d6d5fb6535` | `result_fingerprint = e159eb5590e721bd02d35cf22872023832cc7706ec252b3d42655324a8adb5b7` | `stat_fp = 695c6db94a953c72adedc0b2a018fa5d3bbab0637eb750257d55918635652355`
- **Confirmation Execution:** `exec_894dcac138fd` | `result_fingerprint = a22931f99b7512020ff6095ed4cc77195eeb01977411f01efef14645c5472491` | `stat_fp = b8c02861e75fbd1ea5f454360e0908f5ec01f3af77685a2c5a4db04e2c10aa5d` (repeated run matched identically: `True`).
- **L7 Regression Suite:** `52/52` passed (`3.338s`).
- **Frozen-Layer Isolation:** `git diff --stat 17e3802 -- src/ tests/ config/nse_calendar.json` confirmed `0` changes in `src/` and `tests/`.

---

## 12. Recommended Next Stage
Proceed to **L8.10: `L8-Q-D7-02` (Directional vs Indecision Candle Transitions — forward next-bar range and body ratio after narrow-body `< 0.25` `5m` candles)** upon explicit user approval.
