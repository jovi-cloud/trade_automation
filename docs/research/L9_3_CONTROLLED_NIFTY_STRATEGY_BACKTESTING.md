# L9.3: Controlled NIFTY Strategy Backtesting (`L9-H-01` – `L9-H-04`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`) | L8 Closed (`L8.13`)  
**Status:** Controlled Exploratory (`2024–2025`) & Confirmation (`2026`) Experiments Complete (no live trading, no options data, no L4–L7 changes)

---

## 1. Preflight Test-Coverage Matrix (`tests/test_backtest_engine.py`, **8/8 Passed in `0.086s`**)

| Preflight Requirement | Test Coverage | Status |
|---|---|---|
| Next-bar `1m` entry (`>= signal_complete_time`) | `test_01_signal_timestamp_and_next_bar_1m_execution` | **Passed** |
| Stop-loss execution | `test_02`, `test_05` | **Passed** |
| Target execution | `test_01` | **Passed** |
| Gap-through-stop (`EXIT_GAP_STOP`) | `test_03_gap_stop_and_gap_target_handling` | **Passed** |
| Gap-through-target (`EXIT_GAP_TARGET`) | `test_03_gap_stop_and_gap_target_handling` | **Passed** |
| Same-bar stop/target conflict (`stop_first`) | `test_02_stop_loss_and_same_bar_conflict_stop_first` | **Passed** |
| Transaction costs & slippage applied once | `test_04_transaction_costs_and_slippage_applied_once` | **Passed** |
| Daily loss limit enforcement | `test_05_max_trades_per_day_and_daily_loss_limit_and_eod_liquidation` | **Passed** |
| Maximum 3 trades per day | `test_05_max_trades_per_day_and_daily_loss_limit_and_eod_liquidation` | **Passed** |
| EOD liquidation (`15:10 IST`) | `test_05`, `test_08` | **Passed** |
| Missing bars (`missing_1m_bars_through_eod_cutoff`) | `test_08_missing_bars_and_zero_range_anomaly_exclusion` | **Passed** |
| Zero-range anomaly (`15:15–15:29`) exclusion | `test_08_missing_bars_and_zero_range_anomaly_exclusion` | **Passed** |
| Reproducibility (`result_fingerprint` match) | `test_07_synthetic_h01_h02_h03_h04_and_reproducibility` | **Passed** |

---

## 2. Dataset Fingerprints & Frozen Experiment Configurations
- **`5m` Exploratory (`2024–2025`):** `nifty-5m-8f0144920a769546` (`36,912` rows, SHA-256 `8f014492...`); `492` eligible sessions (`2025-10-21` Muhurat `12`-bar session excluded).
- **`5m` Confirmation (`2026-01-01`–`2026-12-09`):** `nifty-5m-f9968da35afa149a` (`17,250` rows, SHA-256 `f9968da3...`); `230` eligible sessions.
- **`1m` Datasets:** `NIFTY_1M_2024` (`nifty-1m-9d0027775766df28`, `91,869` rows), `NIFTY_1M_2025` (`nifty-1m-75a409d85d0e45e6`, `92,685` rows), `NIFTY_1M_2026` (`nifty-1m-112e77b381f6c5e2`, `86,250` rows).
- **Frozen Shared Risk & Cost Assumptions (Zero Confirmation Tuning):**
  - `max_trades_per_day = 3`, `max_daily_loss_r = 4`, `eod_cutoff = 15:10 IST`, `same_bar_conflict_policy = "stop_first"`.
  - `1×` costs: `1.0` pt cost/side + `0.5` pt slippage/side = **`3.0` index points round-trip** (`2×` = `6.0` pts, `3×` = `9.0` pts).

---

## 3. Core `1×` Results (`L9-H-01` through `L9-H-04`, Index Points & R)

| Hypothesis (Period) | Config / Result Hash | Trades | Win Rate | Gross (pts) | Net (pts) | Exp (pts / R) | Avg W / Avg L | PF | Max DD (pts) | Streak | Daily 95% CI (pts) |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| **`H-01` Exp** | `c2c21ef` / `eb66892` | `602` | `49.8%` | `+4,305.6` | `+2,499.6` | `+4.15` / `+0.021R` | `+83.89 / -75.31` | `1.11` | `1,757.9` | `7` | `[-5.49, +14.66]` |
| **`H-01` Conf** | `703d831` / `f713826` | `273` | `52.0%` | `+1,917.4` | `+1,098.4` | `+4.02` / `+0.022R` | `+91.98 / -91.31` | `1.09` | `1,740.0` | `11` | `[-10.33, +20.14]` |
| **`H-02` Exp** | `4c5e047` / `e9a3eab` | `417` | `50.1%` | `+3,968.6` | `+2,717.6` | `+6.52` / `+0.036R` | `+95.93 / -83.33` | `1.16` | `1,525.6` | `8` | `[-3.83, +14.65]` |
| **`H-02` Conf** | `ac3343e` / `ae783f1` | `191` | `52.9%` | `+2,633.6` | `+2,060.6` | `+10.79` / `+0.070R` | `+108.37 / -98.72` | `1.23` | `1,462.4` | `8` | `[-4.24, +22.41]` |
| **`H-03` Exp** | `4436e56` / `a079924` | `899` | `32.4%` | `-522.1` | `-3,219.1` | `-3.58` / `-0.292R` | `+31.95 / -20.58` | `0.74` | `3,300.8` | `26` | `[-9.92, -3.14]` |
| **`H-03` Conf** | `8182ca9` / `885908c` | `429` | `32.2%` | `+440.4` | `-846.6` | `-1.97` / `-0.180R` | `+41.21 / -22.45` | `0.87` | `1,242.5` | `10` | `[-8.96, +1.61]` |
| **`H-04` Exp** | `1faefdb` / `ed2d4cf` | `372` | `47.6%` | `+2,208.4` | `+1,092.4` | `+2.94` / `+0.015R` | `+60.85 / -49.63` | `1.11` | `868.0` | `11` | `[-3.82, +8.22]` |
| **`H-04` Conf** | `c3e0947` / `ec4baa7` | `194` | `49.0%` | `+2,111.3` | `+1,529.3` | `+7.88` / `+0.046R` | `+70.21 / -51.92` | `1.30` | `703.2` | `5` | `[-2.55, +16.05]` |

*Note: `0` same-bar stop/target conflicts occurred across all runs; `H-01`–`H-02` entries occurred across `B1` (`~27–33%`), `B2` (`~46–60%`), and `B3` (`~13–22%`); `H-04` occurred in `B3` (`~92–94%`) and `B4` (`~6–8%`).*

---

## 4. Transaction-Cost Sensitivity (`1× = 3.0`, `2× = 6.0`, `3× = 9.0` pts RT)

| Hypothesis | Exp `1×` Net (PF) | Exp `2×` Net (PF) | Exp `3×` Net (PF) | Conf `1×` Net (PF) | Conf `2×` Net (PF) | Conf `3×` Net (PF) |
|---|---:|---:|---:|---:|---:|---:|
| **`L9-H-01`** | `+2,499.6` (`1.11`) | `+693.6` (`1.03`) | `-1,112.4` (`0.95`) | `+1,098.4` (`1.09`) | `+279.4` (`1.02`) | `-539.6` (`0.96`) |
| **`L9-H-02`** | `+2,717.6` (`1.16`) | `+1,466.6` (`1.08`) | `+215.6` (`1.01`) | `+2,060.6` (`1.23`) | `+1,487.6` (`1.16`) | `+914.6` (`1.10`) |
| **`L9-H-03`** | `-3,219.1` (`0.74`) | `-5,812.8` (`0.59`) | `-8,180.4` (`0.48`) | `-846.6` (`0.87`) | `-2,145.2` (`0.71`) | `-3,388.4` (`0.58`) |
| **`L9-H-04`** | `+1,092.4` (`1.11`) | `-23.6` (`1.00`) | `-1,139.6` (`0.90`) | `+1,529.3` (`1.30`) | `+947.3` (`1.17`) | `+365.3` (`1.06`) |

---

## 5. Exploratory vs Confirmation Statistical Comparison (`1×` Daily Net Points, Holm-Adjusted)
- **`L9-H-01`:** `diff = +0.3049`, $d = +0.0027$, `p_raw = 0.96603`, `p_adj = 1.00000` (`rejected = False`)
- **`L9-H-02`:** `diff = -3.4356`, $d = -0.0326$, `p_raw = 0.66933`, `p_adj = 1.00000` (`rejected = False`)
- **`L9-H-03`:** `diff = -2.8621`, $d = -0.0709$, `p_raw = 0.36963`, `p_adj = 1.00000` (`rejected = False`)
- **`L9-H-04`:** `diff = -4.4287`, $d = -0.0642$, `p_raw = 0.44156`, `p_adj = 1.00000` (`rejected = False`)

---

## 6. Hypothesis Acceptance Classifications & Limitations
1. **`L9-H-03` (Opening 30m Failed-Breakout Fade): NOT SUPPORTED (Falsified).** Strictly negative `1×` expectancy in Exploratory (`-3,219.1` pts, `95% CI [-9.92, -3.14]`) and negative in Confirmation (`-846.6` pts).
2. **`L9-H-01` (Opening 30m Range Breakout): MIXED / INCONCLUSIVE.** Positive at `1×`, but `95%` daily CIs span zero (`[-5.49, +14.66]`, `[-10.33, +20.14]`) and turns negative at `3×` costs in both periods.
3. **`L9-H-04` (Afternoon Range Breakout): MIXED / INCONCLUSIVE.** Exploratory turns negative at `2×` (`-23.6` pts) and `3×` (`-1,139.6` pts); daily CIs span zero.
4. **`L9-H-02` (Post-Top-Decile `D5` Volatility-Conditioned Breakout): SUPPORTED FOR FURTHER INVESTIGATION.** Only hypothesis positive at `1×`, `2×`, and `3×` costs in **both** Exploratory (`+2,717.6` / `+1,466.6` / `+215.6` pts) and Confirmation (`+2,060.6` / `+1,487.6` / `+914.6` pts). However, daily `95%` CIs still span zero (`[-3.83, +14.65]`, `[-4.24, +22.41]`), `maxDD` is `1,462–1,526` pts, and index-level points do not yet model tradable options/futures sizing or ₹100/trade risk.

---

## 7. Recommended Next Stage (**L9.4**)
Stop here and await review. If approved, **L9.4** should focus strictly on **deepening `L9-H-02` validation** (parameter-stability checks around `D5` lookback/`R:R`, outlier-session dependence, and defining the tradable instrument / options-data acquisition plan for ₹10,000 capital & ₹100/trade risk), while formally archiving `L9-H-03` as rejected.
