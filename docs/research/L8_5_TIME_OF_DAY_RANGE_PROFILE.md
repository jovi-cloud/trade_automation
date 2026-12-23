# L8.5: Controlled NIFTY 50 Time-of-Day Range Profile Research (`L8-Q-D2-01`)

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This experiment evaluated **`L8-Q-D2-01`** (*Time-of-Day 5m Range Profile*) across four non-overlapping IST clock buckets (`B1: 09:15–10:00`, `B2: 10:00–12:30`, `B3: 12:30–14:30`, `B4: 14:30–15:30`) on `NSE:NIFTY 50` `5m` candles (`2024–2025` Exploratory: `492` full sessions; `2026` Confirmation: `230` full sessions). In both periods, the opening 45-minute bucket (`B1`) exhibited a **`+70.1%` to `+83.2%` larger mean 5m range** (`36.25` pts exploratory; `39.32` pts confirmation) than all three later buckets (`19.79–22.96` pts), with large effect sizes (`Cohen's d = 1.22–1.57`, Holm-adjusted `p = 0.00599`). By contrast, differences among `B2`, `B3`, and `B4` were small (`|d| <= 0.18`) and did **not** replicate in `2026`.

---

## 2. Research Question
- **ID:** `L8-Q-D2-01` (Domain **D2 — Time-of-Day Effects**, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md))
- **Exact Objective:** *Compare 5m high-low range distributions across IST clock buckets (`09:15–10:00`, `10:00–12:30`, `12:30–14:30`, `14:30–15:30`).*
- **Null Hypothesis ($H_0$):** Mean 5m high-low range is equal across all four IST clock buckets.
- **Alternative Hypothesis ($H_1$):** At least one pair of IST clock buckets differs in mean 5m high-low range.

---

## 3. Protocol Definition and Hash
- **Protocol ID / Version:** `proto_l8_q_d2_01` `v1` (`frozen = True`, `validation_status = VALID`)
- **Protocol SHA-256 Fingerprint:** `20ef189337837deaf8c2e0b0b69d1a332d039a41a5a096180c4883ae5176280f`
- **Variable & Metric:** `bar_range = high - low` (index points), `mean_range_by_tod = mean(bar_range) grouped by time_of_day`.
- **Exclusions:** Incomplete bars and non-75-bar sessions (`2025-10-21` Muhurat `12` bars excluded).

---

## 4. Dataset and Sample Details
- **Exploratory (`2024-01-01`–`2025-12-31`, `5m`):** `nifty-5m-8f0144920a769546` (`36,912` bars; `492` full 75-bar sessions = `36,900` bars analyzed; `READY_WITH_LIMITATIONS`).
- **Confirmation (`2026-01-01`–`2026-12-09`, `5m`):** `nifty-5m-f9968da35afa149a` (`17,250` bars; `230` full 75-bar sessions = `17,250` bars analyzed; `READY_WITH_LIMITATIONS`).

---

## 5. IST Clock Bucket Definitions (`75` Bars/Session, Gap-Free)
- **`B1_0915_1000`:** Bar opens `09:15`–`09:55 IST` (`9` bars/session)
- **`B2_1000_1230`:** Bar opens `10:00`–`12:25 IST` (`30` bars/session)
- **`B3_1230_1430`:** Bar opens `12:30`–`14:25 IST` (`24` bars/session)
- **`B4_1430_1530`:** Bar opens `14:30`–`15:25 IST` (`12` bars/session)

---

## 6. Data-Quality Checks
- `0` incomplete bars, `0` duplicates, `volume_status = UNAVAILABLE` preserved.
- Dependence diagnostics flagged strong serial correlation (`lag1_autocorrelation = 0.5266` exploratory, `0.3951` confirmation) and session clustering; `session_aware_block_percentile` was used for bar-level CIs and session-level bucket means were used for pairwise permutation tests.

---

## 7. Exploratory Results (`2024–2025`, `n = 492` Sessions)

| Bucket | Bars (`n`) | Mean (pts) | 95% Block-Bootstrap CI | Median | Std Dev | IQR | P05 / P95 | Outliers |
|---|---:|---:|---|---:|---:|---:|---|---:|
| `B1_0915_1000` | `4,428` | `36.25` | `[34.97, 37.63]` | `30.15` | `24.33` | `22.35` | `14.02 / 77.23` | `216` |
| `B2_1000_1230` | `14,760` | `21.18` | `[20.09, 21.70]` | `17.55` | `14.62` | `12.45` | `8.25 / 45.70` | `855` |
| `B3_1230_1430` | `11,808` | `19.79` | `[18.98, 20.54]` | `16.45` | `13.94` | `11.41` | `8.00 / 40.95` | `608` |
| `B4_1430_1530` | `5,904` | `21.31` | `[20.56, 22.05]` | `18.20` | `13.10` | `12.30` | `8.61 / 44.49` | `311` |

---

## 8. Confirmation Results (`2026`, `n = 230` Sessions)

| Bucket | Bars (`n`) | Mean (pts) | 95% Block-Bootstrap CI | Median | Std Dev | IQR | P05 / P95 | Outliers |
|---|---:|---:|---|---:|---:|---:|---|---:|
| `B1_0915_1000` | `2,070` | `39.32` | `[37.53, 41.02]` | `31.58` | `29.97` | `24.99` | `13.62 / 94.40` | `128` |
| `B2_1000_1230` | `6,900` | `22.11` | `[20.89, 22.41]` | `19.35` | `11.93` | `12.85` | `9.25 / 44.35` | `289` |
| `B3_1230_1430` | `5,520` | `21.53` | `[20.65, 22.11]` | `18.70` | `11.86` | `12.90` | `8.80 / 43.36` | `220` |
| `B4_1430_1530` | `2,760` | `22.96` | `[21.88, 24.04]` | `19.90` | `16.18` | `15.10` | `0.00 / 51.00` | `134` |

---

## 9. Statistical Comparisons & Effect Sizes (Holm-Corrected, `R=1000`, `seed=42`)

| Pairwise Comparison | Exp Mean Diff | Exp $d$ / $\delta$ | Exp $p_{\text{adj}}$ (Rej?) | Conf Mean Diff | Conf $d$ / $\delta$ | Conf $p_{\text{adj}}$ (Rej?) |
|---|---:|---|---|---:|---|---|
| `B1` vs `B2` | `+15.07` (`+71.2%`) | `1.22 / 0.77` | `0.00599` (Yes) | `+17.21` (`+77.8%`) | `1.52 / 0.77` | `0.00599` (Yes) |
| `B1` vs `B3` | `+16.46` (`+83.2%`) | `1.32 / 0.83` | `0.00599` (Yes) | `+17.79` (`+82.7%`) | `1.57 / 0.79` | `0.00599` (Yes) |
| `B1` vs `B4` | `+14.94` (`+70.1%`) | `1.25 / 0.78` | `0.00599` (Yes) | `+16.36` (`+71.3%`) | `1.37 / 0.72` | `0.00599` (Yes) |
| `B2` vs `B3` | `+1.39` (`+7.0%`) | `0.14 / 0.12` | `0.04995` (Yes) | `+0.58` (`+2.7%`) | `0.08 / 0.04` | `0.52947` (No) |
| `B2` vs `B4` | `-0.13` (`-0.6%`) | `-0.01 / -0.05` | `0.83117` (No) | `-0.85` (`-3.7%`) | `-0.11 / -0.03` | `0.52947` (No) |
| `B3` vs `B4` | `-1.52` (`-7.1%`) | `-0.16 / -0.17` | `0.03596` (Yes) | `-1.43` (`-6.2%`) | `-0.18 / -0.07` | `0.14685` (No) |

---

## 10. Limitations & Interpretation
- Larger opening 5m ranges reflect overnight information absorption and opening order-flow dispersion, **not** a trading signal or profitability edge.
- `B4_1430_1530` in `2026` has `minimum = 0.00` (`p05 = 0E-8` — inspectable in future quality follow-ups if any flat closing-minute index quotes occurred).
- `7` weekend/evening-Muhurat sessions are absent due to frozen L4 `_is_regular_nse_open()`.

## 11. Final Verdict
**Supported (for opening-bucket `B1` elevation) / Mixed (among `B2`, `B3`, `B4`):** `B1 (09:15–10:00 IST)` shows a large, consistent, and out-of-sample-replicated elevation in 5m range vs `10:00–15:30 IST`, whereas `B2`, `B3`, and `B4` are practically similar and their small exploratory differences do not replicate in `2026`.

## 12. Reproducibility Details
- Protocol: `proto_l8_q_d2_01` `v1` (`20ef189337837deaf8c2e0b0b69d1a332d039a41a5a096180c4883ae5176280f`)
- Executions: Exploratory `exec_32bc52db8709` (`004b7d4074aebaf58d9297f856533d7e4c53231b3aae72ce989dfebd7629dca8`), Confirmation `exec_a35caee2a8e3` (`d4d6beacdf1b1fc9254e5b5811b4da2db0237fd5ca2e41573c74a48d0c2fb4a5`)
- Statistical Fingerprints: Exploratory `665c8d91546eca18f80a47e2ee84d68543bfcc02f778875218e7d21d851b8f64`, Confirmation `a83267c8633f542f4c8f4d2cb4f1f5665da61dd7f8de64bdeb9af686b847d9a4`.

## 13. L8.4 Permutation-Methodology Review (Read-Only)
In `src/research/lab/stats_math.py`, `two_sample_permutation_test()` shuffles individual observations across groups assuming exchangeability under $H_0$. In **L8.4**, observations were 1-per-day full-session returns (`lag1_autocorrelation` near zero, no intra-day clustering), so shuffling did not break within-day structure, though multi-day volatility clustering (heteroskedasticity) still makes exchangeability only approximate. For **intraday** 5m bars (`lag1 = 0.53` / `0.40`), shuffling raw 5m bars would violate exchangeability; therefore, L8.5 aggregated bars to **session-level bucket means** before permutation testing.

## 14. Recommended Next Research Question
**`L8-Q-D4-01`** (*Bar-Range Distribution*): Characterize empirical `1m` and `5m` candle high-low range quantiles, skewness, and IQR outlier rates across `2024`, `2025`, and `2026` (next in approved Tier 1 order `D1 -> D2 -> D4 -> D7`).
