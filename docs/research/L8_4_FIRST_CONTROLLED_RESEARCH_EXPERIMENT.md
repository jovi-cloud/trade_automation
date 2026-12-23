# L8.4: First Controlled NIFTY 50 Research Experiment (`L8-Q-D1-01`)

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
The first controlled L8 experiment investigated **`L8-Q-D1-01`** (*Intraday Session Drift*: full-session open-to-close percentage returns on verified regular `NSE:NIFTY 50` `5m` sessions) across a chronological split of **`2024–2025` Exploratory** (`492` full regular sessions) and **`2026` Confirmation** (`230` full regular sessions). In both periods, mean open-to-close session returns were near zero (`-0.0228%` vs `-0.0071%`), both 95% block-bootstrap confidence intervals spanned zero, and the two-sample permutation test showed no statistically or practically meaningful difference between periods (`p = 0.7532`, Cohen's $d = -0.0229$).

---

## 2. Research Question
- **ID:** `L8-Q-D1-01` (Domain **D1**, Tier 1 Priority 1, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md))
- **Question:** *Describe the distribution of full-session open-to-close percentage returns on verified regular NIFTY sessions.*
- **Volume Independence:** Requires only OHLC (`open`, `close`); `VOLUME_UNAVAILABLE` does not affect eligibility.

---

## 3. Hypothesis
- **Null Hypothesis ($H_0$):** Mean full-session open-to-close return in `2024–2025` equals mean return in `2026` (no temporal regime shift); session returns center around empirical zero drift.
- **Alternative Hypothesis ($H_1$):** Non-directional — mean full-session open-to-close return differs between `2024–2025` and `2026`.

---

## 4. Frozen Protocol
- **Protocol ID / Version:** `proto_l8_q_d1_01` `v1` (`frozen = True`, `validation_status = VALID`)
- **Protocol SHA-256 Fingerprint:** `9c9938cf3a1fc380e1d0e5ed7405b057a8ba040fe6a72753cf579302b210391b`
- **Variables & Metrics:** `bar_pct_return = pct_change(open, close)`, `session_open = first(open) by session_date`, `session_close = last(close) by session_date`, `session_bar_count = count(close) by session_date`.
- **Exclusion Criteria:** Incomplete bars (`is_complete = false`) and non-75-bar sessions (e.g., `2025-10-21` Muhurat with `12` bars).
- **Chronological Split:** `2024-01-01`–`2025-12-31` (Exploratory) vs `2026-01-01`–`2026-12-09` (Confirmation).

---

## 5. Dataset and Sample Details
- **Exploratory (`2024–2025`, `5m`):** `nifty-5m-8f0144920a769546` (`36,912` bars across `493` sessions; `492` full 75-bar regular sessions + `1` excluded `12`-bar Muhurat session `2025-10-21`; SHA-256 `8f0144920a7695463205a66a31c1a76d94e71861946b10cee197915fb3c0070f`; Readiness: `READY_WITH_LIMITATIONS ('missing_data_sessions=5',)`).
- **Confirmation (`2026`, `5m`):** `nifty-5m-f9968da35afa149a` (`17,250` bars across `230` full 75-bar regular sessions; `0` excluded; SHA-256 `f9968da35afa149a4eeb4f29864a627cae87ab3f8c35741bbba9b6770f142c1e`; Readiness: `READY_WITH_LIMITATIONS ('missing_data_sessions=2',)`).

---

## 6. Data-Quality Checks
- `0` incomplete bars (`is_complete = false`), `0` duplicate timestamps, `0` excluded bars at L7.4 execution (`eligible_sample_count == input_sample_count`).
- `volume_status = UNAVAILABLE` preserved for all `54,162` bars.

---

## 7. Execution Details
- **Exploratory Execution:** `exec_b096d28bf117`, `result_fingerprint = 790b6911487d9d65d9ce55ea5b60a952aec09e0fd3bb00175735da701ca3f93c`.
- **Confirmation Execution:** `exec_6aae3848989d`, `result_fingerprint = d3c2259974e0f50af27a83ab4df8fd9b572d5097e1601f51d0b663b84f5a82ba`.
- **Repeated Confirmation Run:** Produced identical `result_fingerprint` (`True`).

---

## 8. Statistical Results (Observed Facts)

| Metric | Exploratory (`2024–2025`) | Confirmation (`2026`) |
|---|---:|---:|
| Full Regular Sessions (`n`) | `492` | `230` |
| Positive / Negative / Zero | `234 / 258 / 0` | `116 / 114 / 0` |
| Mean Return (%) | `-0.0228%` | `-0.0071%` |
| 95% Block-Bootstrap CI (`seed=42, R=1000`) | `[-0.0745%, +0.0302%]` | `[-0.0857%, +0.0700%]` |
| Median Return (%) | `-0.0414%` | `+0.0136%` |
| Sample Std Dev (%) | `0.6760%` | `0.6984%` |
| Q25 / Q75 / IQR (%) | `-0.4045% / +0.3752% / 0.7798%` | `-0.4180% / +0.4004% / 0.8184%` |
| Min / Max (%) | `-5.1039% / +2.2042%` | `-2.2550% / +2.0056%` |
| P05 / P95 (%) | `-1.0965% / +1.0233%` | `-1.2328% / +1.0280%` |
| IQR Outliers (retained) | `13` | `6` |

- **Group Comparison (`exploratory_vs_confirmation`):**
  - Mean Difference: `-0.0157%` | Cohen's $d = -0.0229$ | Hedges' $g = -0.0229$ | Cliff's $\delta = -0.0313$.
  - Two-Sided Permutation Test (`R=1000, seed=42`): `p = 0.7532` (Holm-adjusted `p = 0.7532`, `rejected = False` at $\alpha = 0.05$).
- **Dependence Diagnostics (L7.5):** Bar-level `lag1_autocorrelation` was `0.0073` (exploratory) and `0.0059` (confirmation), with `session_clustering_detected = True` (`session_aware_block_percentile` used).

---

## 9. Exploratory Findings (`2024–2025`)
Observed full-session open-to-close returns exhibited slight negative sample skew (`min = -5.1039%`, `13` IQR outliers) with a nearly balanced positive/negative count (`47.6%` positive vs `52.4%` negative) and a 95% CI spanning zero.

## 10. Confirmation Findings (`2026`)
Observed `2026` sessions showed the same near-zero centering (`mean = -0.0071%`, `median = +0.0136%`, `50.4%` positive vs `49.6%` negative), nearly identical dispersion (`std_dev = 0.6984%` vs `0.6760%`), and no statistically significant shift from `2024–2025` (`p = 0.7532`).

---

## 11. Limitations
- `7` weekend/evening-Muhurat sessions (`2024–2026`) are absent due to frozen L4 `_is_regular_nse_open()`.
- `2025-10-21` Muhurat (`12` bars) was excluded from full-session drift.
- Overnight gaps (`close[t-1] -> open[t]`) are not included in open-to-close intraday drift.

## 12. Interpretation
Observed NIFTY 50 regular-session open-to-close returns show no meaningful unconditional directional drift and remain statistically consistent between `2024–2025` and `2026`. These descriptive results do not imply tradability or predictive edge.

## 13. Final Verdict
**Not supported** (no evidence of non-zero unconditional session drift or temporal shift between `2024–2025` and `2026`; $H_0$ not rejected, `p = 0.7532`).

## 14. Reproducibility Information
- Protocol: `proto_l8_q_d1_01` `v1` (`9c9938cf3a1fc380e1d0e5ed7405b057a8ba040fe6a72753cf579302b210391b`)
- Statistical Evaluation Fingerprints: Exploratory `c4ebdc1585469e002f7873943b7e7aa7c7cfbbce7ed2fdf0f952a27d75bdac0f`, Confirmation `7767681cf79bd13bf6dba188d658e211934a66d0bb7da0503ff9619d8b4558a1` (`seed=42`, `resamples=1000`, `session_aware_block_percentile`).

## 15. Recommended Next Research Question
**`L8-Q-D2-01`** (*Time-of-Day 5m Range Profile*): Compare `5m` high-low range distributions across IST clock buckets (`09:15–10:00`, `10:00–12:30`, `12:30–14:30`, `14:30–15:30`) using `2024–2025` exploratory vs `2026` confirmation.
