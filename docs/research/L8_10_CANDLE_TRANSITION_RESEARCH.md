# L8.10: Controlled NIFTY 50 Directional vs Indecision Candle Transition Research (`L8-Q-D7-02`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Executive Summary
This Tier 2 experiment investigated **`L8-Q-D7-02`** (*Directional vs Indecision Candle Transitions*) across `NSE:NIFTY 50` `1m` (`NIFTY_1M_2024`, `NIFTY_1M_2025`, `NIFTY_1M_2026`; `268,804` valid transition pairs) and `5m` (`2024–2025` Exploratory `36,408` pairs; `2026` Confirmation `16,765` pairs) datasets, strictly within same-session boundaries. Using the exact catalogue-defined threshold (`narrow_body` / indecision: $\text{BTR} < 0.25$ vs `non_narrow_body`: $\text{BTR} \ge 0.25$), **11 of 12** Holm-adjusted session-level permutation tests were **not statistically significant** (`p_adj = 0.05495` to `1.00000`). Next-bar range and next-bar body-to-range ratio following narrow-body candles were statistically indistinguishable from non-narrow candles in both `2024–2025` Exploratory and `2026` Confirmation on both `1m` and `5m`. Only `5m_exp_p_N_given_N_vs_D` (`-0.0188`, `p_adj = 0.01199`) reached significance in Exploratory, and it failed to replicate in `2026` Confirmation (`p_adj = 0.10989`).

---

## 2. Exact Research Question & Catalogue Classification Definitions
- **ID:** `L8-Q-D7-02` (Domain **D7 — Candle Sequencing & Price Movement**, [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md))
- **Exact Objective:** *Measure empirical transition frequencies from narrow-body candles (`body/range < 0.25`) to next-bar range and body ratio.*
- **Catalogue Classification Rules:**
  - `event_bars` (**Narrow-Body / Indecision**): `abs(close - open) / (high - low) < 0.25` (for `high > low`).
  - `non_event_bars` (**Non-Narrow / Directional-Body**): `abs(close - open) / (high - low) >= 0.25` (for `high > low`).
  - **Zero-Range Exclusion (`high == low`):** Evaluates to `MISSING`; never coerced to `0` and never classified as an ordinary indecision candle.
  - **Session Boundaries:** `next_bar` (`offset = 1, length = 1`) is evaluated strictly within the same trading session; the final bar of every session is excluded to disallow cross-session lookahead.
- **Hypothesis (`hyp_68420f485df4`, user-approved):**
  - **Null Hypothesis ($H_0$):** Next-bar high-low range and body-to-range ratio do not differ following narrow-body (`body/range < 0.25`) candles versus non-narrow (`body/range >= 0.25`) candles.
  - **Alternative Hypothesis ($H_1$):** Non-directional — next-bar range and/or body-to-range ratio differ following narrow-body vs non-narrow candles.

---

## 3. Frozen Protocol Details & Hashes
- **`1m` Protocol:** `proto_l8_q_d7_02_1m` `v1` (`frozen = True`, `VALID`, SHA-256 `a7a3edba094d8a713b9fad7912c8a356563f960427e1a6b65ec764ae5503f3ce`)
- **`5m` Protocol:** `proto_l8_q_d7_02_5m` `v1` (`frozen = True`, `VALID`, SHA-256 `7c47849231f4361a03bc3825f2653f6545c87ec4620ded3f90dbfd760f0224b7`)
- **Variables, Event & Horizon:** `body_to_range_ratio = div(abs(sub(close, open)), sub(high, low))`, `bar_range = sub(high, low)`, `narrow_body_lt_025` (`body_to_range_ratio < 0.25`), `next_bar` (`unit="bars", offset=1, length=1`), `comparison_groups = ("event_bars", "non_event_bars")`.

---

## 4. Dataset Identifiers, Sample Periods & Data-Quality Exclusions

| Run | Dataset ID | Sessions | Final-Bar Excl | Zero-Range Excl (Curr / Next) | Valid Transitions |
|---|---|---:|---:|---:|---:|
| `1m_2024` (`NIFTY_1M_2024`) | `nifty-1m-9d0027775766df28` | `245` | `245` | `0 / 0` | `91,624` |
| `1m_2025` (`NIFTY_1M_2025`) | `nifty-1m-75a409d85d0e45e6` | `248` | `248` | `1 / 1` | `92,435` |
| `1m_2026` (`NIFTY_1M_2026`) | `nifty-1m-112e77b381f6c5e2` | `230` | `230` | `1,152 / 123` | `84,745` |
| `5m_exp` (`2024–2025`) | `nifty-5m-8f0144920a769546` | `492` (`2025-10-21` excl.) | `492` | `0 / 0` | `36,408` |
| `5m_conf` (`2026`) | `nifty-5m-f9968da35afa149a` | `230` | `230` | `170 / 85` | `16,765` |

All datasets carry L6 readiness `READY_WITH_LIMITATIONS` (`VOLUME_UNAVAILABLE`; `2026-08-03..2026-12-04` late-session `15:15–15:28` zero-range bars excluded as `MISSING`).

---

## 5. Exploratory & Confirmation Transition Matrices & Probabilities

| Run | Narrow (`N`) | Non-Narrow (`D`) | `N -> N` | `N -> D` | `D -> N` | `D -> D` | $P(N \mid N)$ (Sess 95% CI) | $P(N \mid D)$ (Sess 95% CI) |
|---|---:|---:|---:|---:|---:|---:|---|---|
| `1m_2024` | `21,536` (`23.50%`) | `70,088` (`76.50%`) | `5,312` | `16,224` | `16,237` | `53,851` | `0.2467` (`[0.2315, 0.2463]`) | `0.2317` (`[0.2287, 0.2390]`) |
| `1m_2025` | `21,980` (`23.78%`) | `70,455` (`76.22%`) | `5,472` | `16,508` | `16,553` | `53,902` | `0.2490` (`[0.2348, 0.2488]`) | `0.2349` (`[0.2321, 0.2424]`) |
| `1m_2026` | `19,462` (`22.97%`) | `65,283` (`77.03%`) | `4,605` | `14,857` | `14,880` | `50,403` | `0.2366` (`[0.2224, 0.2374]`) | `0.2279` (`[0.2252, 0.2359]`) |
| `5m_exp` | `9,259` (`25.43%`) | `27,149` (`74.57%`) | `2,354` | `6,905` | `6,936` | `20,213` | `0.2542` (`[0.2334, 0.2502]`) | `0.2555` (`[0.2545, 0.2667]`) |
| `5m_conf` | `4,224` (`25.20%`) | `12,541` (`74.80%`) | `1,049` | `3,175` | `3,180` | `9,361` | `0.2483` (`[0.2256, 0.2513]`) | `0.2536` (`[0.2496, 0.2650]`) |

---

## 6. Next-Bar Range & Next-Bar Body Ratio Summaries (Bar-Level & Session-Level CIs)

| Run | Next Range After `N` (Mean / Med) | Next Range After `D` (Mean / Med) | Next BTR After `N` (Mean / Med) | Next BTR After `D` (Mean / Med) |
|---|---:|---:|---:|---:|
| `1m_2024` | `9.12` / `7.50` (`[8.88, 9.78]`) | `9.87` / `8.00` (`[9.36, 10.34]`) | `0.4777` / `0.4804` | `0.4930` / `0.5000` |
| `1m_2025` | `8.11` / `6.65` (`[7.99, 8.55]`) | `8.75` / `7.15` (`[8.39, 9.00]`) | `0.4746` / `0.4748` | `0.4923` / `0.5000` |
| `1m_2026` | `9.32` / `7.85` (`[9.23, 9.84]`) | `10.01` / `8.40` (`[9.59, 10.23]`) | `0.4874` / `0.4956` | `0.4997` / `0.5095` |
| `5m_exp` | `21.10` / `17.45` (`[20.72, 22.31]`) | `22.22` / `18.50` (`[21.32, 22.92]`) | `0.4653` / `0.4593` | `0.4674` / `0.4675` |
| `5m_conf` | `22.59` / `19.35` (`[21.89, 23.69]`) | `23.61` / `20.40` (`[22.60, 24.30]`) | `0.4751` / `0.4818` | `0.4695` / `0.4676` |

---

## 7. Statistical Evaluation (Session-Level Permutation Tests, Holm-Adjusted, `R=1000, seed=42`)

| Test (`after_narrow` vs `after_non_narrow`) | Mean Diff | Cohen's $d$ | Cliff's $\delta$ | $p_{\text{raw}}$ | $p_{\text{adj}}$ (Holm) | Rejected ($\alpha=0.05$) |
|---|---:|---:|---:|---:|---:|---|
| `5m_exp_next_range_N_vs_D` | `-0.5902` pts | `-0.0647` | `-0.0676` | `0.34565` | `1.00000` | `False` |
| `5m_conf_next_range_N_vs_D` | `-0.6570` pts | `-0.0915` | `-0.0539` | `0.30669` | `1.00000` | `False` |
| `5m_exp_next_btr_N_vs_D` | `+0.0086` | `+0.1473` | `+0.0552` | `0.03497` | `0.24476` | `False` |
| `5m_conf_next_btr_N_vs_D` | `+0.0114` | `+0.2212` | `+0.0927` | `0.02098` | `0.18881` | `False` |
| `5m_exp_p_N_given_N_vs_D` | `-0.0188` | `-0.2173` | `-0.1205` | `0.00100` | `0.01199` | **`True`** |
| `5m_conf_p_N_given_N_vs_D` | `-0.0187` | `-0.2285` | `-0.1121` | `0.01099` | `0.10989` | `False` |
| `1m_exp_next_range_N_vs_D` | `-0.4715` pts | `-0.1433` | `-0.1185` | `0.02498` | `0.19980` | `False` |
| `1m_conf_next_range_N_vs_D` | `-0.3684` pts | `-0.1393` | `-0.0817` | `0.12787` | `0.76723` | `False` |
| `1m_exp_next_btr_N_vs_D` | `-0.0081` | `-0.1844` | `-0.1023` | `0.00500` | `0.05495` | `False` |
| `1m_conf_next_btr_N_vs_D` | `-0.0043` | `-0.1008` | `-0.0603` | `0.28372` | `1.00000` | `False` |
| `1m_exp_p_N_given_N_vs_D` | `+0.0050` | `+0.0978` | `+0.0505` | `0.12987` | `0.76723` | `False` |
| `1m_conf_p_N_given_N_vs_D` | `-0.0004` | `-0.0088` | `-0.0226` | `0.92707` | `1.00000` | `False` |

---

## 8. `1m` vs `5m` Comparison, Limitations & Final Verdict
- **`1m` vs `5m`:** Narrow-body (`< 0.25`) incidence is slightly lower on `1m` (`22.97%–23.78%`) than `5m` (`25.20%–25.43%`), consistent with `L8.7`. Across **both** timeframes, narrow-body candles do **not** materially alter next-bar range or next-bar body ratio once session-level dependence and Holm multiple-testing correction are applied.
- **Limitations:** `2026-08-03..2026-12-04` `15:15–15:28` zero-range bars excluded as `MISSING`; `2025-10-21` Muhurat (`12` bars) excluded from `5m_exp`; `VOLUME_UNAVAILABLE`; purely descriptive (`next_bar` transition frequencies do not imply directional continuation or reversal profitability).
- **Final Verdict:** **Null / Not Supported (for narrow-body `< 0.25` transitions predicting next-bar range or body ratio)**. Consistent with `L8.7` (`lag1 <= 0.0445`), single-bar body-to-range morphology shows negligible next-bar predictive structure.

---

## 9. Reproducibility & Regression Verification
- **Executions:** `1m_2024`: `exec_3f4330d0d5f3`, `1m_2025`: `exec_240684b329e4`, `1m_2026`: `exec_20b325dc6a6e`, `5m_exp`: `exec_04f00bf209fe`, `5m_conf`: `exec_d91fbc1b2787` (repeated non-persisted `5m_conf` run matched `result_fingerprint` identically: `True`).
- **L7 Regression Suite:** `52/52` passed (`3.353s`).
- **Frozen-Layer Isolation:** `git diff --stat 17e3802 -- src/ tests/ config/nse_calendar.json` confirmed `0` changes in `src/` and `tests/`.

---

## 10. Recommended Next Stage
Proceed to **L8.11: `L8-Q-D6-01` (Next-bar sign persistence vs reversal after 3 consecutive same-sign `5m` bars)** upon explicit user approval.
