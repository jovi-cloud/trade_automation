# L8.8: Tier 1 Research Consolidation and Remaining L8 Programme Planning

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)  
**Status:** Read-Only Audit, Consolidation & Planning (no new experiments, no data/calendar/code modifications)

---

## 1. Executive Summary
All four Tier 1 baseline domains (**D1**, **D2**, **D4**, **D7**) of the L8 NIFTY 50 Market Behaviour Discovery Programme are complete (`L8.4`–`L8.7`), evaluated across `2024–2025` Exploratory and `2026` Confirmation splits on verified `1m` and `5m` datasets (`324,966` total input bars across `5` registered partitions).

Key consolidated conclusions:
1. **No Unconditional Intraday Drift (`D1`):** Full-session open-to-close returns center near zero (`-0.0228%` vs `-0.0071%`, `p = 0.7532`).
2. **Strong Opening-Window Volatility Elevation (`D2`):** The `09:15–10:00 IST` `5m` range is `+70.1%` to `+83.2%` larger (`d = 1.22–1.57`, `p_adj = 0.00599`) than all later buckets (`10:00–15:30 IST`), replicating cleanly in `2026`.
3. **Right-Skewed, Serially Dependent, Super-$\sqrt{5}$ Range Scaling (`D4`):** Bar ranges show positive skewness (`+0.69` to `+0.80`), `5.08%–6.00%` outliers, strong lag-1 autocorrelation (`0.40–0.54`), and `~2.43×` `5m/1m` mean scaling.
4. **Broad, Memoryless Body-to-Range Morphology (`D7`):** Body-to-range ratios average `~0.47` (`5m`) and `~0.49` (`1m`) with near-zero `lag1` (`<= 0.0445`) and moderately higher ratios on `1m` than `5m` (`d = 0.54–0.67`).
5. **2026 Zero-Range Data-Quality Anomaly:** A read-only PostgreSQL audit confirmed `1,193` (`1m`) and `173` (`5m`) contiguous `O = H = L = C` bars between `15:15–15:29 IST` across `85/88` trading days from `2026-08-03` to `2026-12-04` (`source = 'kite_historical'`), whose upstream root cause remains unresolved.

---

## 2. Tier 1 Research Synthesis (`D1 → D2 → D4 → D7`)

### 2.1 D1: Intraday Session Drift (`L8-Q-D1-01`, L8.4)
- **Observed & Statistically Supported Findings:** Across `492` Exploratory (`2024–2025`) and `230` Confirmation (`2026`) full 75-bar `5m` sessions, mean open-to-close return was `-0.0228%` (`95% CI [-0.0745%, +0.0302%]`, median `-0.0414%`, SD `0.6760%`) vs `-0.0071%` (`95% CI [-0.0857%, +0.0700%]`, median `+0.0136%`, SD `0.6984%`). Two-sample permutation test showed no significant difference (`p = 0.7532`, Cohen's $d = -0.0229$).
- **Practical Interpretation:** No unconditional intraday directional drift exists on regular NIFTY 50 sessions.
- **Limitations & Unresolved Hypotheses:** Excludes `2025-10-21` Muhurat (`12` bars); conditional drift (by overnight gap `D10`, prior-day regime `D11`, or opening range `D3`) remains untested.

### 2.2 D2: Time-of-Day Range Profile (`L8-Q-D2-01`, L8.5)
- **Observed & Statistically Supported Findings:** Across four IST clock buckets (`B1: 09:15–10:00`, `B2: 10:00–12:30`, `B3: 12:30–14:30`, `B4: 14:30–15:30`), `B1` exhibited `36.25` pts (`2024–2025`) and `39.32` pts (`2026`) mean `5m` range vs `19.79–21.31` pts (`2024–2025`) and `21.53–22.96` pts (`2026`) in `B2–B4` (`d = 1.22–1.57`, Holm `p_adj = 0.00599` for all `B1` vs `B2/B3/B4` pairs in both periods). By contrast, `B2` vs `B3` (`p_adj = 0.04995` exp -> `0.52947` conf) and `B2/B3` vs `B4` were small (`|d| <= 0.18`) and did not replicate.
- **Practical Interpretation:** Intraday range dispersion is strongly concentrated in the opening 45 minutes; mid-day and closing buckets are comparatively flat.
- **Limitations & Data-Quality Note:** `B4_1430_1530` in `2026` had `P05 = 0.00` due to the `15:15–15:25` zero-range anomaly (`Section 4`).

### 2.3 D4: Bar-Range Distribution (`L8-Q-D4-01`, L8.6)
- **Observed & Statistically Supported Findings:** All five runs (`1m_2024`: `91,869`, `1m_2025`: `92,685`, `1m_2026`: `86,250`, `5m_exp`: `36,912`, `5m_conf`: `17,250`) are right-skewed (Pearson skewness `+0.69` to `+0.80`), heavy-tailed (`5.08%–6.00%` `1.5*IQR` outliers), and positively autocorrelated (`lag1 = 0.4311–0.5386` on `1m`; `0.3951–0.5266` on `5m`). The `5m/1m` mean-range ratio (`2.434×` exp, `2.432×` conf) exceeds the i.i.d. $\sqrt{5} \approx 2.236\times$ benchmark.
- **Temporal Comparison:** `2026` session-mean ranges were `~6.5%` higher than `2024–2025` (`p_adj = 0.01399` for both `1m` and `5m`), driven by lower `2025` volatility (`8.73` pts `1m` vs `9.82` in `2024` and `9.92` in `2026`), with small effect sizes (`|d| = 0.18–0.20`).
- **Practical Interpretation:** Volatility clustering and heavy tails are persistent structural properties; the `2024–2025` vs `2026` shift is statistically detectable due to sample size but practically modest.

### 2.4 D7: Body-to-Range Ratio (`L8-Q-D7-01`, L8.7)
- **Observed & Statistically Supported Findings:** Valid ratios satisfy $0 \le \text{BTR} \le 1$, with zero-range bars (`high == low`) mapped to `MISSING` (`0` in `1m_2024`/`5m_exp`, `1` in `1m_2025`, `1,193` in `1m_2026`, `173` in `5m_conf`). Mean/median BTR is `~0.488–0.497` (`1m`) and `~0.467–0.474` (`5m`), with `SD ≈ 0.27` and near-zero `lag1` (`-0.0068` to `+0.0445`). `1m` bars have moderately higher BTR than `5m` bars (`d = 0.5424` exp, `0.6720` conf, `p_adj = 0.00400`). Temporal shifts (`< 0.009`) are statistically significant (`p_adj = 0.00599` `1m`, `0.02098` `5m`) but practically small (`|d| = 0.17–0.23`).
- **Practical Interpretation:** Candle bodies average just under half the bar range with minimal bar-to-bar memory; `5m` aggregation introduces slightly larger wicks than `1m`.

---

## 3. Cross-Domain Findings
1. **Magnitude vs Morphology Decoupling:** Bar *range* (`D4`) exhibits strong serial correlation (`lag1 = 0.40–0.54`) and sharp time-of-day concentration (`D2`), whereas bar *body-to-range ratio* (`D7`) and *session drift* (`D1`) exhibit near-zero autocorrelation (`lag1 <= 0.045`). Volatility clusters strongly; candle-body proportion and session direction do not.
2. **Sample-Size Sensitivity vs Effect Size:** Across `230–493` sessions, small temporal shifts (`~6.5%` in range, `< 0.009` in BTR) cross `p_adj < 0.05` despite `|d| <= 0.23`. Effect sizes (`|d| >= 0.5`) and out-of-sample replication (`D2` `B1` elevation, `D7` `1m > 5m`) are essential to separate structural invariants from sample-size artifacts.

---

## 4. 2026 Zero-Range Data-Quality Anomaly Investigation (Read-Only)
A direct read-only PostgreSQL audit of `market_bars` (`symbol = 'NIFTY'`) established:
- **Exact Counts & Integrity:** `1,194` `1m` zero-range bars (`1` before `2026-08-03` on `2025-12-15 15:16:00 IST` at `26026.65`; `1,193` from `2026-08-03` onward) and `173` `5m` zero-range bars (`0` before `2026-08-03`; `173` from `2026-08-03` onward). In **100%** of cases (`1,194/1,194` and `173/173`), `open == high == low == close`, `is_complete = True`, `source = 'kite_historical'`, and `volume_status = 'UNAVAILABLE'`.
- **Exact Affected Dates:** `85` consecutive trading days from **`2026-08-03` through `2026-12-04`** (out of `88` total trading days since `2026-08-03`; the `3` unaffected dates are `2026-12-07`, `2026-12-08`, and `2026-12-09`).
- **Exact Timestamps & Contiguity:**
  - `1m`: `15:15:00` through `15:27:00 IST` (`13` contiguous bars) are zero-range on all `85/85` days; `15:28:00` is zero-range on `47/85` days; `15:29:00` is zero-range on `41/85` days (`13×85 + 47 + 41 = 1,193`).
  - `5m`: `15:15:00` and `15:20:00` are zero-range on all `85/85` days; `15:25:00` is zero-range on `3/85` days (`2026-11-23`, `2026-11-30`, `2026-12-03`), totaling `173`.
- **Sample Inspection (`2026-08-03`):** Normal price movement through `15:14` (`24577.35–24584.05–24569.00–24573.55`), then completely frozen `O=H=L=C = 24573.35` from `15:15` through `15:28`, followed by a `+200.95` pt single-minute jump at `15:29` (`24573.35 -> 24774.30`, reflected in `5m` `15:25`).
- **Assessment & Unresolved Cause:** These bars match the stored `kite_historical` provider records and represent a contiguous late-session flat-price feed anomaly (`15:15–15:28 IST`) between `2026-08-03` and `2026-12-04`. Because raw tick logs and upstream Kite/NSE feed diagnostics are unavailable for those historical dates, the exact upstream cause remains **unresolved**. Any future `15:15–15:30 IST` or `1m` zero-range study (`L8-Q-D4-02`, `D2` late-session checks) must explicitly flag or exclude this window.

---

## 5. Statistical Methodology Audit (`src/research/lab/stats_math.py`)
1. **Block-Bootstrap (`_resample_indices`, `bootstrap_confidence_interval`):** Correctly partitions by `session_labels` without crossing session boundaries (`block_size = max(2, int(n ** (1/3)))`). However: (a) passing `1` observation per session (session-level means) triggers `insufficient_within_session_observations_for_block_bootstrap`, requiring `iid_percentile` on session means; (b) `Decimal` bar-level bootstrap on `n ~ 92,000` (`1m`) takes ~100s+ per run.
2. **Permutation Tests (`two_sample_permutation_test`):** Uses Phipson & Smyth (2010) `(k + 1) / (R + 1)` p-values. Aggregating to session-level means removes within-session autocorrelation, though cross-day volatility clustering (`D4`) still partially weakens strict cross-day exchangeability; effect sizes (`Cohen's d`, `Hedges' g`, `Cliff's delta`) must always accompany p-values.
3. **Multiple Testing (`adjust_p_values`):** Holm-Bonferroni FWER control was properly applied per test family (`D2`: 6 tests, `D4`: 2 tests, `D7`: 4 tests).
4. **Reproducibility & Splits:** Strict `2024–2025` Exploratory vs `2026` Confirmation splits, `seed = 42`, `R = 1000`, and SHA-256 protocol/dataset/result/statistical fingerprints held across all experiments.

---

## 6. Remaining L8 Catalogue Classification (`L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md`)

| Question ID | Domain | Classification | Readiness / Blocker |
|---|---|---|---|
| `L8-Q-D1-01`, `L8-Q-D2-01`, `L8-Q-D4-01`, `L8-Q-D7-01` | D1, D2, D4, D7 | **Completed (Tier 1)** | Completed in `L8.4`–`L8.7`. |
| `L8-Q-D3-01` | D3 (Opening 30m Range Share) | **Tier 2: Ready** | Uses `5m` full 75-bar sessions; depends on D2 (done). |
| `L8-Q-D7-02` | D7 (Narrow-Body Transitions) | **Tier 2: Ready** | Uses `5m` (`body/range < 0.25`, `offset=1`); depends on D7 (done). |
| `L8-Q-D6-01` | D6 (3-Bar Run Persistence/Reversal) | **Tier 2: Ready** | Uses `5m` (`offset=1`); requires Holm correction; depends on D1 (done). |
| `L8-Q-D5-01` | D5 (Forward 6-Bar Range Expansion) | **Tier 2: Ready w/ Caution** | Uses `5m`; overlapping 6-bar windows require `overlapping_windows=True` / declustering. |
| `L8-Q-D1-02` | D1 (Session Close Location) | **Tier 2/Optional: Ready** | `(close - low)/(high - low)` on `5m` full sessions. |
| `L8-Q-D1-03` | D1 (Intraday Path Efficiency) | **Tier 2/Optional: Ready** | Net session move vs sum of `5m` `|close - open|`. |
| `L8-Q-D2-02` | D2 (Signed Return Symmetry by Hour) | **Tier 2/Optional: Ready** | Hourly `5m` `pct_change(open, close)` with Holm correction. |
| `L8-Q-D4-02` | D4 (1m Zero-Range / Micro-Compression) | **Confounded / Deferred** | Confounded by `2026-08-03..12-04` `15:15–15:28` zero-range anomaly unless restricted to `2024–2025`. |
| `L8-Q-D9-01` | D9 (Prior-Session H/L Conditioning) | **Tier 3: Blocked (L7 Scope)** | L7.4 AST lacks cross-session prior-day H/L injection. |
| `L8-Q-D10-01` | D10 (Overnight Gaps & First-Hour Range) | **Tier 3: Blocked (L7 Scope)** | L7.4 AST lacks consecutive-session gap context (L6 `overnight_gaps.py` exists separately). |
| `L8-Q-D11-01` | D11 (Prior-Day Range Regimes) | **Tier 3: Blocked (L7 Scope)** | L7.4 AST lacks multi-session rolling/prior-day regime context. |
| `L8-Q-D12-01` | D12 (1m Dispersion Inside Wide 5m Bars) | **Tier 3: Blocked (L7 Scope)** | L7.4 executes one `ResearchDataset` (single timeframe) per protocol. |
| `L8-Q-D8-01` | D8 (Session VWAP) | **Permanently Blocked** | `VOLUME_UNAVAILABLE` on NIFTY 50 index. |

---

## 7. Recommended Tier 2 & Tier 3 Execution Roadmap
To complete L8 efficiently without modifying frozen L4–L7 internals:
1. **Recommended Tier 2 Core Sequence (`5m` Exploratory `2024–2025` vs Confirmation `2026`):**
   - **Step 1 (`L8.9`): `L8-Q-D3-01`** (*Opening 30m Range Share*) — Low complexity, high foundational value, zero lookahead/overlap issues; excludes incomplete/special sessions (`2025-10-21`).
   - **Step 2 (`L8.10`): `L8-Q-D7-02`** (*Narrow-Body Candle Transitions*) — Low complexity, `offset=1` non-overlapping, excludes final bar of session & `high == low` bars.
   - **Step 3 (`L8.11`): `L8-Q-D6-01`** (*3-Bar Directional Run Persistence vs Reversal*) — Moderate complexity, `offset=1`, explicit Holm-corrected family.
   - **Step 4 (`L8.12`): `L8-Q-D5-01`** (*Forward 6-Bar Range Expansion After Top-Decile `5m` Bars*) — Moderate-high complexity due to overlapping 6-bar windows (`overlapping_windows=True` + non-overlapping declustered sensitivity check).
   - *(Optional low-priority `D1/D2` additions `L8-Q-D1-02`, `L8-Q-D1-03`, `L8-Q-D2-02` can be batched or skipped if core Tier 2 suffices; `L8-Q-D4-02` should be deferred/excluded due to the 2026 `15:15–15:28` data-quality artifact.)*
2. **Tier 3 Disposition (`D9`–`D12`):**
   - Keep `D9`–`D12` **formally documented as blocked by L7.4 single-session/single-timeframe AST scope** unless a separate, explicitly approved L7/L8 cross-session context extension stage is authorized. Do not build parallel research engines outside `ResearchLabService`.

---

## 8. L8 Programme Closure Criteria
L8 may be declared complete only when:
1. All core Tier 1 (`D1`, `D2`, `D4`, `D7`) and approved Tier 2 (`L8-Q-D3-01`, `L8-Q-D7-02`, `L8-Q-D6-01`, `L8-Q-D5-01`) questions have frozen protocols, executed results, statistical evaluations, and written reports (never marking a question complete from a protocol alone).
2. All blocked questions (`D8` by `VOLUME_UNAVAILABLE`; `D9`–`D12` by L7.4 single-session/timeframe scope) have formal documented blocker records.
3. The `2026-08-03..2026-12-04` `15:15–15:28 IST` zero-range anomaly and all calendar/dataset provenance limitations (`2020–2023` `UNVERIFIED`, `2024–2026` verified with `7` special-session exceptions) are preserved.
4. Full L4–L7 regression passes with `0` changes to frozen `src/` and `tests/`, and a final L8 Programme Synthesis Report is approved.

---

## 9. Recommended Next Stage
Await explicit user approval to begin **L8.9: `L8-Q-D3-01` (Opening 30-Minute `09:15–09:45 IST` Range Share of Full-Session Range)**.
