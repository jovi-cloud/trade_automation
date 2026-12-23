# L8.6: Controlled NIFTY 50 Bar-Range Distribution Research (`L8-Q-D4-01`)

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This study investigated **`L8-Q-D4-01`** (*Bar-Range Distribution*) across `NSE:NIFTY 50` `1m` (`NIFTY_1M_2024`, `NIFTY_1M_2025`, `NIFTY_1M_2026`; `270,804` bars total) and `5m` (`2024–2025` Exploratory `36,912` bars; `2026` Confirmation `17,250` bars) datasets. Both timeframes exhibit consistent **right-skewed, heavy-tailed** distributions (Pearson skewness `+0.69` to `+0.80`; `1.5*IQR` outlier rate `5.08%–6.00%`) and strong positive lag-1 autocorrelation (`0.40–0.54`). The `5m / 1m` mean-range scaling ratio (`2.434×` exploratory; `2.432×` confirmation) exceeds the $\sqrt{5} \approx 2.236\times$ i.i.d. benchmark, consistent with positive serial dependence. Session-mean ranges in `2026` were `~6.5%` higher than `2024–2025` (`p_adj = 0.01399`), though effect sizes were small (`|d| = 0.18–0.20`).

---

## 2. Exact Research Question
- **ID:** `L8-Q-D4-01` (Domain **D4 — Volatility & Range Distributions**, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md))
- **Objective:** *Characterize empirical 1m and 5m candle high-low range distributions (quantiles, skewness proxy, 1.5*IQR outlier rate).*
- **Null Hypothesis ($H_0$):** Session-mean candle high-low range does not differ between `2024–2025` (exploratory) and `2026` (confirmation) for `1m` or `5m` bars.
- **Alternative Hypothesis ($H_1$):** Non-directional — session-mean range differs between `2024–2025` and `2026`.

---

## 3. Protocol Definitions & Hashes
- **`1m` Protocol:** `proto_l8_q_d4_01_1m` `v1` (`frozen = True`, `VALID`, SHA-256 `cb153e634df8f01ffb3e164ca1bb572b3978052d274ba17e8326d907ba4c143e`)
- **`5m` Protocol:** `proto_l8_q_d4_01_5m` `v1` (`frozen = True`, `VALID`, SHA-256 `c8f1367d2684d3e7e28d06119701047c3d30bc603e944681558bba6b958a6695`)
- **Range Calculations:** `bar_range = high - low` (points) and `bar_range_pct = ((high - low) / open) * 100` (%).

---

## 4. Dataset Identifiers & Sample Details (All `<= 250,000` Rows)

| Partition | Dataset ID | Period | Rows | Sessions | Readiness |
|---|---|---|---:|---:|---|
| `1m_2024` (`NIFTY_1M_2024`) | `nifty-1m-9d0027775766df28` | `2024-01-01`–`2024-12-31` | `91,869` | `245` | `READY_WITH_LIMITATIONS` |
| `1m_2025` (`NIFTY_1M_2025`) | `nifty-1m-75a409d85d0e45e6` | `2025-01-01`–`2025-12-31` | `92,685` | `248` | `READY_WITH_LIMITATIONS` |
| `1m_2026` (`NIFTY_1M_2026`) | `nifty-1m-112e77b381f6c5e2` | `2026-01-01`–`2026-12-09` | `86,250` | `230` | `READY_WITH_LIMITATIONS` |
| `5m_exp` | `nifty-5m-8f0144920a769546` | `2024-01-01`–`2025-12-31` | `36,912` | `493` | `READY_WITH_LIMITATIONS` |
| `5m_conf` | `nifty-5m-f9968da35afa149a` | `2026-01-01`–`2026-12-09` | `17,250` | `230` | `READY_WITH_LIMITATIONS` |

---

## 5. Data-Quality Checks
- `0` incomplete rows, `0` duplicate primary keys, `volume_status = UNAVAILABLE` preserved.
- Known gaps (`2024-04-23` `369/375` `1m` bars; `7` weekend/evening-Muhurat dates) preserved under `READY_WITH_LIMITATIONS`.

---

## 6. Exploratory (`2024–2025`) & Confirmation (`2026`) Distribution Statistics

### 6.1 Bar Range in Index Points (`high - low`)

| Run | `n` | Mean | Median | Std Dev | Q25 / Q75 / IQR | P05 / P95 | Min / Max | Skewness | Outliers (`%`) | `lag1` |
|---|---:|---:|---:|---:|---|---|---|---|---|---:|
| `1m_2024` | `91,869` | `9.82` | `7.90` | `7.77` | `5.65 / 11.45 / 5.80` | `3.75 / 21.50` | `0.50 / 454.70` | `+0.74` | `5,516` (`6.00%`) | `0.5386` |
| `1m_2025` | `92,685` | `8.73` | `7.05` | `6.34` | `5.10 / 10.35 / 5.25` | `3.40 / 19.25` | `0.00 / 294.25` | `+0.80` | `5,465` (`5.90%`) | `0.4593` |
| `1m_2026` | `86,250` | `9.92` | `8.20` | `7.46` | `5.90 / 11.85 / 5.95` | `3.85 / 21.00` | `0.00 / 559.45` | `+0.69` | `4,472` (`5.18%`) | `0.4311` |
| `5m_exp` | `36,912` | `22.57` | `18.40` | `16.50` | `13.00 / 26.70 / 13.70` | `8.40 / 50.20` | `3.55 / 454.70` | `+0.76` | `2,206` (`5.98%`) | `0.5266` |
| `5m_conf` | `17,250` | `24.12` | `20.20` | `16.83` | `14.30 / 29.00 / 14.70` | `9.00 / 51.28` | `0.00 / 574.55` | `+0.70` | `877` (`5.08%`) | `0.3951` |

### 6.2 Normalized Bar Range (`(high - low) / open * 100`)
- **`1m` Mean / Median (%):** `2024`: `0.0419% / 0.0337%`; `2025`: `0.0358% / 0.0287%`; `2026`: `0.0411% / 0.0340%`.
- **`5m` Mean / Median (%):** `2024–2025`: `0.0946% / 0.0767%`; `2026`: `0.1000% / 0.0832%`.

---

## 7. `1m` vs `5m` Aggregation Scaling & Statistical Evaluation
- **Interval Scaling Ratio (`mean_5m / mean_1m`):**
  - Exploratory (`2024–2025`): `22.5661 / 9.2702 = 2.434×` (vs $\sqrt{5} \approx 2.236\times$).
  - Confirmation (`2026`): `24.1236 / 9.9192 = 2.432×`.
- **Exploratory (`2024–2025`) vs Confirmation (`2026`) Session-Mean Tests (Holm-adjusted, `R=1000`, `seed=42`):**
  - **`1m`:** Mean diff `-0.6483` pts (`-6.54%`), `Cohen's d = -0.2026`, `Cliff's delta = -0.1826`, `p_raw = 0.00699`, `p_adj = 0.01399` (`rejected = True`).
  - **`5m`:** Mean diff `-1.5587` pts (`-6.46%`), `Cohen's d = -0.1824`, `Cliff's delta = -0.1652`, `p_raw = 0.01399`, `p_adj = 0.01399` (`rejected = True`).

---

## 8. Limitations, Interpretation & Final Verdict
- **Limitations:** Zero-range (`0.00`) bars appear in `1m_2025`, `1m_2026`, and `5m_conf`; `2025` had noticeably lower volatility (`8.73` pts `1m`) than `2024` (`9.82`) and `2026` (`9.92`), explaining the small (`|d| ≈ 0.18–0.20`) temporal shift.
- **Interpretation:** NIFTY 50 bar ranges are robustly right-skewed, serially correlated, and super-$\sqrt{5}$ scaled from `1m` to `5m`. Statistical significance in temporal shift reflects large sample size rather than a large practical shift.
- **Final Verdict:** **Supported (for right-skewed, heavy-tailed, serially dependent range distribution and stable `~2.43×` `5m/1m` scaling) / Mixed (small `~6.5%` temporal shift across periods)**.

---

## 9. Reproducibility Details
- `1m` Executions: `exec_54d85c95625d` (`d2a9c184...`), `exec_4d8441d858ad` (`65d1522d...`), `exec_e464175b0843` (`6e975bf0...`).
- `5m` Executions: `exec_0cb887c5ccca` (`f4eb680e...`), `exec_6e701ad30c10` (`6516853c...`).

## 10. Recommended Next Question
**`L8-Q-D7-01`** (*5m Body-to-Range Ratio Distribution*): `abs(close - open) / (high - low)` across `2024–2025` exploratory vs `2026` confirmation (completing the approved Tier 1 order `D1 -> D2 -> D4 -> D7`).
