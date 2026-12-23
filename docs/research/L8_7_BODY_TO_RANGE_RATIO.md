# L8.7: Controlled NIFTY 50 Body-to-Range Ratio Research (`L8-Q-D7-01`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This experiment investigated **`L8-Q-D7-01`** (*Body-to-Range Ratio Distribution*) across `NSE:NIFTY 50` `1m` (`NIFTY_1M_2024`, `NIFTY_1M_2025`, `NIFTY_1M_2026`; `270,804` input bars) and `5m` (`2024–2025` Exploratory `36,912` bars; `2026` Confirmation `17,250` bars) datasets. All valid ratios satisfy $0 \le \frac{|C - O|}{H - L} \le 1$, while zero-range candles (`high == low`) are explicitly marked `MISSING` (`0` in `1m_2024` and `5m_exp`, `1` in `1m_2025`, `1,193` in `1m_2026`, and `173` in `5m_conf`) and never coerced to `0`. Across both timeframes, the empirical body-to-range distribution is nearly symmetric and broad (`mean ≈ 0.488–0.497` on `1m`, `0.467–0.474` on `5m`; `std dev ≈ 0.265–0.274`; `IQR ≈ 0.439–0.455`), with near-zero lag-1 autocorrelation (`-0.0068` to `+0.0445`). Cross-timeframe comparison shows **`1m` bars have a moderately higher mean body-to-range ratio than `5m` bars** (`+0.0217` exploratory, Cohen's $d = 0.5424$, `p_adj = 0.00400`; `+0.0237` confirmation, $d = 0.6720$, `p_adj = 0.00400`). Temporal differences between `2024–2025` and `2026` are statistically significant (`p_adj = 0.00599` for `1m`; `p_adj = 0.02098` for `5m`) but practically small (`< 0.009` ratio shift, $|d| = 0.17–0.23$).

---

## 2. Exact Research Question
- **ID:** `L8-Q-D7-01` (Domain **D7 — Candle Sequencing & Price Movement**, Tier 1 Priority 4, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md))
- **Exact Objective:** *Describe the distribution of `abs(close - open) / (high - low)` across `5m` candles* (extended here to both `5m` and `1m` registered datasets per L8.7 authorization).
- **Variables & Outcomes:** `abs(close - open)`, `high - low`, quantiles, and explicit count of `MISSING` when `high == low` (zero-range bars must not be coerced to `0`).
- **Hypothesis (`hyp_94b15826c1be`, user-approved):**
  - **Null Hypothesis ($H_0$):** Session-mean candle body-to-range ratio does not differ between `2024–2025` (exploratory) and `2026` (confirmation), nor between `1m` and `5m` timeframes.
  - **Alternative Hypothesis ($H_1$):** Non-directional — session-mean candle body-to-range ratio differs between `2024–2025` and `2026` and/or between `1m` and `5m` timeframes.
- **Volume Independence:** Uses only OHLC fields (`open`, `high`, `low`, `close`); `VOLUME_UNAVAILABLE` has zero impact on eligibility.

---

## 3. Frozen Protocol Details & Hashes
- **`1m` Protocol:** `proto_l8_q_d7_01_1m` `v1` (`frozen = True`, `validation_status = VALID`)
  - **SHA-256 Fingerprint:** `fd5ce3c69df7040e85c769e2245423d80ecbb8cdc41d74426a52feb8269a1422`
- **`5m` Protocol:** `proto_l8_q_d7_01_5m` `v1` (`frozen = True`, `validation_status = VALID`)
  - **SHA-256 Fingerprint:** `071efef55d3dec837c4920f6f9c88b79094407fda7d4e5ca7da440dbd8df47a6`
- **Declarative Variables & Metrics:**
  - `body_to_range_ratio = div(abs(sub(close, open)), sub(high, low))` (evaluates to `MISSING` when `high == low`)
  - `body_size = abs(sub(close, open))`, `bar_range = sub(high, low)`
  - `mean_btr_by_session = mean(body_to_range_ratio) grouped by session_date`
- **Exclusions & Dependence Treatment:** Incomplete bars excluded; zero-range bars (`high == low`) mapped to `MISSING` via safe division; session-level means used for permutation tests with Holm-Bonferroni correction across the 4-test family (`seed = 42`, `resamples = 1000`).

---

## 4. Dataset Identifiers & Sample Periods (All `<= 250,000` Rows)

| Partition | Dataset ID | Dataset SHA-256 | Period | Input Bars | Valid Bars | `MISSING` (`H == L`) | Sessions |
|---|---|---|---|---:|---:|---:|---:|
| `1m_2024` (`NIFTY_1M_2024`) | `nifty-1m-9d0027775766df28` | `9d0027775766df28f5d16c952372bb59c51b3191829541ee3e8ab6763498fa2d` | `2024-01-01`–`2024-12-31` | `91,869` | `91,869` | `0` | `245` |
| `1m_2025` (`NIFTY_1M_2025`) | `nifty-1m-75a409d85d0e45e6` | `75a409d85d0e45e64c0663ccd860ac5c88ad2ca9baf28a144b006a4b908d9ace` | `2025-01-01`–`2025-12-31` | `92,685` | `92,684` | `1` | `248` |
| `1m_2026` (`NIFTY_1M_2026`) | `nifty-1m-112e77b381f6c5e2` | `112e77b381f6c5e2afabd05bf952f05b0422c4e5bd82f55b1a491d10a694e83c` | `2026-01-01`–`2026-12-09` | `86,250` | `85,057` | `1,193` | `230` |
| `5m_exp` | `nifty-5m-8f0144920a769546` | `8f0144920a7695463205a66a31c1a76d94e71861946b10cee197915fb3c0070f` | `2024-01-01`–`2025-12-31` | `36,912` | `36,912` | `0` | `493` |
| `5m_conf` | `nifty-5m-f9968da35afa149a` | `f9968da35afa149a4eeb4f29864a627cae87ab3f8c35741bbba9b6770f142c1e` | `2026-01-01`–`2026-12-09` | `17,250` | `17,077` | `173` | `230` |

All datasets carry L6 readiness `READY_WITH_LIMITATIONS` due to documented calendar/session exceptions (`2025-10-21` Muhurat `12`-bar session, `2024-04-23` `369/375` `1m` bars, and `7` weekend/evening special sessions).

---

## 5. Ratio Calculation & Data-Quality Checks
- **Formula:** $\text{BTR} = \frac{|\text{Close} - \text{Open}|}{\text{High} - \text{Low}}$ when $\text{High} > \text{Low}$, else `MISSING`.
- **Bounds & OHLC Validity:** `0` invalid OHLC bars, `0` incomplete bars (`is_complete = false`), and `0` out-of-bounds ratios (`< 0` or `> 1`) across all `324,966` total input bars.
- **Zero-Range (`high == low`) Audit:**
  - `2024`: `0` zero-range bars (`1m` and `5m`).
  - `2025`: `1` zero-range `1m` bar (`2025-12-15`); `0` in `5m`.
  - `2026`: `1,193` zero-range `1m` bars and `173` zero-range `5m` bars. Starting `2026-08-03` through `2026-12-04`, every trading day exhibits `14` consecutive zero-range `1m` bars (`15:15–15:28 IST`) and `2` zero-range `5m` bars (`15:15`, `15:20 IST`), plus `1` extra intraday zero-range bar on `2026-11-23`, `2026-11-30`, and `2026-12-03`. Because `L8-Q-D7-01` maps `high == low` to `MISSING`, these flat bars are cleanly excluded rather than distorting the `0` bin.

---

## 6. Distribution Statistics (Exploratory `2024–2025` & Confirmation `2026`)

| Run | Valid `n` | Mean | Session-Mean 95% CI | Median | Std Dev | Q25 / Q75 / IQR | P01 / P05 / P10 | P90 / P95 / P99 | Skew Proxy | `lag1` |
|---|---:|---:|---|---:|---:|---|---|---|---:|---:|
| `1m_2024` | `91,869` | `0.4894` | `[0.4846, 0.4938]` | `0.4943` | `0.2713` | `0.2634 / 0.7126 / 0.4492` | `0.0110 / 0.0541 / 0.1078` | `0.8566 / 0.9188 / 0.9965` | `-0.0546` | `0.0369` |
| `1m_2025` | `92,684` | `0.4881` | `[0.4832, 0.4927]` | `0.4933` | `0.2717` | `0.2609 / 0.7124 / 0.4515` | `0.0109 / 0.0541 / 0.1074` | `0.8571 / 0.9175 / 0.9920` | `-0.0574` | `0.0445` |
| `1m_2026` | `85,057` | `0.4973` | `[0.4918, 0.5015]` | `0.5068` | `0.2735` | `0.2688 / 0.7237 / 0.4549` | `0.0109 / 0.0549 / 0.1100` | `0.8659 / 0.9245 / 0.9948` | `-0.1034` | `0.0308` |
| `5m_exp` | `36,912` | `0.4672` | `[0.4633, 0.4703]` | `0.4656` | `0.2654` | `0.2447 / 0.6833 / 0.4386` | `0.0097 / 0.0500 / 0.0991` | `0.8322 / 0.8927 / 0.9685` | `+0.0171` | `0.0024` |
| `5m_conf` | `17,077` | `0.4736` | `[0.4692, 0.4777]` | `0.4741` | `0.2677` | `0.2473 / 0.6917 / 0.4444` | `0.0114 / 0.0537 / 0.1034` | `0.8409 / 0.9083 / 0.9851` | `-0.0062` | `-0.0068` |

*Note: All runs had `0` `1.5*IQR` outliers because BTR is bounded on `[0, 1]` and `IQR ≈ 0.44–0.45`.*

### Exploratory Descriptive Bins & Extreme Observations
*(Descriptive summaries only; `< 0.25` aligns with the narrow-body definition in catalogue question `L8-Q-D7-02`; `[0.25, 0.75]` and `> 0.75` are descriptive exploratory partitions rather than pre-registered hypotheses.)*

| Run | Exact `0` (`O == C`) | Exact `1` (`|C-O| == H-L`) | `< 0.25` (Narrow-Body) | `[0.25, 0.75]` (Mid-Body) | `> 0.75` (High-Body) |
|---|---:|---:|---:|---:|---:|
| `1m_2024` | `349` (`0.38%`) | `891` (`0.97%`) | `21,606` (`23.52%`) | `51,184` (`55.71%`) | `19,079` (`20.77%`) |
| `1m_2025` | `419` (`0.45%`) | `791` (`0.85%`) | `22,076` (`23.82%`) | `51,388` (`55.44%`) | `19,220` (`20.74%`) |
| `1m_2026` | `289` (`0.34%`) | `777` (`0.91%`) | `19,537` (`22.97%`) | `46,796` (`55.02%`) | `18,724` (`22.01%`) |
| `5m_exp` | `65` (`0.18%`) | `74` (`0.20%`) | `9,411` (`25.50%`) | `20,848` (`56.48%`) | `6,653` (`18.02%`) |
| `5m_conf` | `21` (`0.12%`) | `117` (`0.69%`) | `4,290` (`25.12%`) | `9,628` (`56.38%`) | `3,159` (`18.50%`) |

---

## 7. Exploratory Findings, Confirmation Findings & `1m` vs `5m` Comparisons
- **Exploratory (`2024–2025`):** Both `1m` (`mean ≈ 0.489`) and `5m` (`mean = 0.4672`) exhibit broad, near-symmetric distributions centered slightly below `0.50`, with `~23.7%` (`1m`) and `25.5%` (`5m`) narrow-body bars (`< 0.25`) and `~20.8%` (`1m`) vs `18.0%` (`5m`) high-body bars (`> 0.75`).
- **Confirmation (`2026`):** Replicates the same distribution shape (`mean = 0.4973` on `1m`, `0.4736` on `5m`; `22.97%` and `25.12%` narrow-body; `22.01%` and `18.50%` high-body), with slightly higher mean ratio (`+0.0086` on `1m`, `+0.0066` on `5m`) after excluding `15:15–15:28` zero-range bars.
- **`1m` vs `5m`:** `1m` bars consistently exhibit higher mean body-to-range ratios (`~0.022–0.024` higher) and higher `> 0.75` incidence (`~20.8–22.0%` vs `18.0–18.5%`) than `5m` bars, reflecting intra-bar wick formation when five `1m` bars aggregate into one `5m` bar.

---

## 8. Statistical Evaluation (Session-Mean Permutation Tests, Holm-Adjusted, `R=1000, seed=42`)

| Comparison | Mean Diff | Rel Diff (%) | Cohen's $d$ | Hedges' $g$ | Cliff's $\delta$ | $p_{\text{raw}}$ | $p_{\text{adj}}$ (Holm) | Rejected ($\alpha=0.05$) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `1m_exp_vs_conf` | `-0.008584` | `-1.73%` | `-0.2259` | `-0.2257` | `-0.1417` | `0.00300` | `0.00599` | `True` |
| `5m_exp_vs_conf` | `-0.006595` | `-1.39%` | `-0.1691` | `-0.1689` | `-0.0917` | `0.02098` | `0.02098` | `True` |
| `exp_1m_vs_5m` | `+0.021666` | `+4.64%` | `+0.5424` | `+0.5420` | `+0.3117` | `0.00100` | `0.00400` | `True` |
| `conf_1m_vs_5m` | `+0.023655` | `+5.00%` | `+0.6720` | `+0.6709` | `+0.3975` | `0.00100` | `0.00400` | `True` |

- **Dependence & Practical Significance:** Unlike bar range (`lag1 ≈ 0.40–0.54`), body-to-range ratio has near-zero serial dependence (`lag1 <= 0.0445`), though `session_clustering_detected = True` in all runs; session-level aggregation appropriately handles within-session dependence. Temporal shifts (`|d| = 0.17–0.23`) are statistically significant due to large sample sizes (`493` vs `230` sessions) but practically minor (`< 0.009`), whereas the `1m` vs `5m` difference (`d = 0.54–0.67`) is both statistically and practically moderate.

---

## 9. Limitations, Interpretation & Final Verdict
- **Limitations:** Systematic `15:15–15:28 IST` zero-range bars from `2026-08-03` onward reduce valid `2026` sample counts (`1,193` `1m` and `173` `5m` bars mapped to `MISSING`); `2025-10-21` Muhurat (`12` bars) and `2024-04-23` (`369/375` `1m` bars) remain incomplete/special sessions; NIFTY index volume is `VOLUME_UNAVAILABLE`.
- **Interpretation:** NIFTY 50 candle bodies occupy roughly half of their high-low range on average (`~0.47` on `5m`, `~0.49` on `1m`) with wide dispersion (`SD ≈ 0.27`) and negligible bar-to-bar autocorrelation. A high body-to-range ratio describes single-bar morphology only and does **not** imply directional continuation or tradable edge.
- **Final Verdict:** **Supported (for broad, near-symmetric `[0, 1]` distribution, negligible serial autocorrelation, and moderate `1m > 5m` body-ratio difference) / Mixed (small `< 0.009` temporal shift between `2024–2025` and `2026`)**.

---

## 10. Reproducibility Information
- **Workspace:** `scratch/l8_4_workspace` (`ResearchLabService`)
- **Execution IDs & Result Fingerprints:**
  - `1m_2024`: `exec_8703205def44` | `4465ba2f482781a9f1f4d75513162cd06f1e9f1113b4827522eaeb2c20f918d3`
  - `1m_2025`: `exec_d4ee49cdb48b` | `6e91add9bd70cfdc38efdb7c779f6f2c55c51bf005382563d405db7c8d805884`
  - `1m_2026`: `exec_e9c4b297f690` | `80274aaf1f4eee821c0f6f817b379f46a937dcc5445524c64d36cf07f061334d`
  - `5m_exp`: `exec_ef625f0e5b05` | `0a73b067d5e561fb4346f1e109e9ec0be7e51ec5c771ef18e1f76aba3c6fccad`
  - `5m_conf`: `exec_c5a3f4b6c22e` | `5143cd420e1b62e522b58af3c08204c413c63fb5f878420cef08052333c3cd83` (repeated non-persisted execution matched identically: `True`).

---

## 11. Tier 1 Synthesis (`D1 → D2 → D4 → D7`)

| Domain | Question ID | Established Empirical Observations (`2024–2025` Exp & `2026` Conf) | Untested Hypotheses / Open Questions |
|---|---|---|---|
| **D1** | `L8-Q-D1-01` | Full-session open-to-close return averages near zero (`-0.0228%` vs `-0.0071%`, CIs span zero, `p = 0.7532`); no evidence of unconditional intraday drift. | Conditional drift conditioned on overnight gaps (`D10`), prior-day regimes (`D11`), or opening range (`D3`). |
| **D2** | `L8-Q-D2-01` | Opening 45m (`09:15–10:00 IST`) `5m` range is `+70.1%` to `+83.2%` larger (`36.25–39.32` pts, $d = 1.22–1.57$, `p_adj = 0.00599`) than `10:00–15:30 IST`; mid/late buckets differ minimally and do not replicate. | Finer-grained `5m` or `1m` opening-30m range share (`L8-Q-D3-01`). |
| **D4** | `L8-Q-D4-01` | `1m` and `5m` bar ranges are right-skewed (`skew +0.69` to `+0.80`), heavy-tailed (`5.08%–6.00%` outliers), serially correlated (`lag1 = 0.40–0.54`), and scale at `~2.43×` ($> \sqrt{5}$). | Conditional forward range expansion/contraction after top-decile range bars (`L8-Q-D5-01`). |
| **D7** | `L8-Q-D7-01` | Body-to-range ratio is broad and near-symmetric (`mean ≈ 0.47` `5m`, `0.49` `1m`, `SD ≈ 0.27`), with near-zero `lag1` (`<= 0.045`), `1m > 5m` ($d = 0.54–0.67$), and explicit `MISSING` handling for `high == low` bars (`1,193` `1m_2026` / `173` `5m_conf`). | Forward transition behaviour after narrow-body (`< 0.25`) or wide-body candles (`L8-Q-D7-02`). |

---

## 12. Recommended Next Stage
Proceed to **L8.8** (upon explicit user approval): Tier 1 Consolidation & Tier 2 Planning — prioritizing **`L8-Q-D7-02`** (*Directional vs Indecision Candle Transitions*) or Tier 2 **`L8-Q-D3-01`** (*Opening 30m Range Share*).
