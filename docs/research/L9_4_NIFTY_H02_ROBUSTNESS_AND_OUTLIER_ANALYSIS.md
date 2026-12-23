# L9.4: NIFTY Strategy Robustness, Outlier & Stability Analysis (`L9-H-02`)

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`) | L8 Closed (`L8.13`)  
**Status:** Complete (Index-level only; no options data, no live trading, L9.3 originals preserved)

---

## 1. Original L9.3 Baseline (`L9-H-02`, Frozen `P90 = 39.20` pts, `1× = 3.0` pts RT)
- **Exploratory (`2024–2025`, `492` eligible / `336` active sessions, `417` trades):** Net `+2,717.6` pts (`+6.52` pts/trade, `+0.036R`, `PF = 1.157`, `maxDD = 1,525.6` pts, daily `95% CI [-3.83, +14.65]`).
- **Confirmation (`2026`, `230` eligible / `161` active sessions, `191` trades):** Net `+2,060.6` pts (`+10.79` pts/trade, `+0.070R`, `PF = 1.232`, `maxDD = 1,462.4` pts, daily `95% CI [-4.24, +22.41]`).

---

## 2. Outlier Analysis (`L9-H-02` `1×`, Original Records Unmodified)

| Metric | Exploratory (`2024–2025`, `492` sess) | Confirmation (`2026`, `230` sess) |
|---|---:|---:|
| **Total Net P&L (pts)** | `+2,717.60` | `+2,060.60` |
| **Net P&L Excluding Top 5 Sessions** | `+692.38` (`-74.5%` drop) | `+719.53` (`-65.1%` drop) |
| **Net P&L Excluding Top 10 Sessions** | **`-688.63`** (turns **negative**) | **`-444.88`** (turns **negative**) |
| **Top 1% / 5% / 10% Session Profit Share** | `74.5%` (`k=5`) / `239.5%` (`k=25`) / `383.3%` (`k=49`) | `27.6%` (`k=2`) / `142.0%` (`k=12`) / `238.6%` (`k=23`) |
| **Daily Net P&L Mean / Median (All Sess)** | `+5.52` / `0.00` pts | `+8.96` / `0.00` pts |
| **Daily Net P&L Mean / Median (Active Sess)** | `+8.09` / `+5.03` pts | `+12.80` / `+14.20` pts |
| **Trade Net Expectancy Mean / Median** | `+6.52` / `+0.60` pts | `+10.79` / `+12.75` pts |
| **Top 5 Winning Sessions** | `2024-06-04` (`+443.95`), `2024-06-05` (`+440.25`), `2025-04-17` (`+431.68`), `2024-01-23` (`+364.78`), `2024-06-07` (`+344.58`) | `2026-11-06` (`+292.85`), `2026-02-19` (`+274.88`), `2026-03-11` (`+269.63`), `2026-09-15` (`+260.88`), `2026-03-13` (`+242.85`) |

**Finding:** `L9-H-02` profits are **heavily dominated by a small tail of extreme sessions**. Removing just the top 10 sessions turns **both** Exploratory (`-688.6` pts) and Confirmation (`-444.9` pts) negative.

---

## 3. Threshold Sensitivity (Exploratory `2024–2025` Only; Confirmation Untouched)

| `D5` Threshold | Trades | `1×` Net (Exp pts / PF / MaxDD) | `2×` Net (PF) | `3×` Net (PF) | vs `H-01` (`d` / Holm `p_adj`) |
|---|---:|---|---:|---:|---|
| `35` pts (`l9_4_thresh_35`) | `460` | `+2,263.3` (`+4.92`, `1.120`, `1,741.6`) | `+883.3` (`1.045`) | `-496.7` (`0.976`) | `d = -0.0044`, `p_adj = 1.000` |
| `37` pts (`l9_4_thresh_37`) | `445` | `+2,459.4` (`+5.53`, `1.133`, `1,669.2`) | `+1,124.4` (`1.058`) | `-210.6` (`0.989`) | `d = -0.0008`, `p_adj = 1.000` |
| `39.20` pts *(Original)* | `417` | `+2,717.6` (`+6.52`, `1.157`, `1,525.6`) | `+1,466.6` (`1.082`) | `+215.6` (`1.012`) | `d = +0.0041`, `p_adj = 1.000` |
| `42` pts (`l9_4_thresh_42`) | `387` | `+2,962.6` (`+7.66`, `1.184`, `1,754.5`) | `+1,801.6` (`1.108`) | `+640.6` (`1.037`) | `d = +0.0088`, `p_adj = 1.000` |
| `45` pts (`l9_4_thresh_45`) | `357` | `+3,131.9` (`+8.77`, `1.211`, `1,654.2`) | `+2,060.9` (`1.134`) | `+989.9` (`1.062`) | `d = +0.0122`, `p_adj = 1.000` |

**Finding:** Expectancy increases monotonically with threshold height (smooth parameter surface), **but no threshold differs statistically from the unconditioned `L9-H-01` control** (`p_raw = 0.834–0.993`, Holm `p_adj = 1.00000`, $|d| \le 0.0122$).

---

## 4. Time-of-Day Analysis (`1×` Costs)
- **Exploratory (`2024–2025`):** `B1 (09:15–10:00)`: `137` trades (`+614.0` net pts); `B2 (10:00–12:30)`: `217` trades (`+2,191.9` net pts); `B3 (12:30–14:30)`: `63` trades (`-88.3` net pts). Excluding `B1` (`l9_4_h02_no_b1_exploratory_1x`): `359` trades, **`+2,748.0` pts** (`PF = 1.185`).
- **Confirmation (`2026`):** `B1`: `61` trades (`+2,490.3` net pts); `B2`: `88` trades (`-1,003.4` net pts); `B3`: `42` trades (`+573.8` net pts). Excluding `B1` (`l9_4_h02_no_b1_confirmation_1x`): `166` trades, **`+1,051.9` pts** (`PF = 1.134`).
- **Finding:** Time-of-day profit concentration **flipped** between `2024–2025` (`B2`-led) and `2026` (`B1`-led), indicating regime sensitivity rather than a stable clock-bucket edge.

---

## 5. Drawdown, Losing-Sequence & Cost Robustness
- **Exploratory:** `maxDD = 1,525.6` pts, `max_consecutive_losses = 8`, max completed recovery = `78` sessions, **`253` sessions underwater at end of 2025**, `0` daily `4R` breaches. Worst 5 days: `2025-05-27` (`-468.95`), `2025-05-02` (`-351.45`), `2025-02-12` (`-305.30`), `2025-05-14` (`-280.30`), `2024-08-07` (`-269.30`); worst 6–10: `-252.80`, `-241.60`, `-223.10`, `-215.05`, `-213.60`.
- **Confirmation:** `maxDD = 1,462.4` pts, `max_consecutive_losses = 8`, max completed recovery = `118` sessions, `4` sessions underwater at end, `0` daily `4R` breaches. Worst 5 days: `2026-01-21` (`-325.65`), `2026-05-07` (`-286.55`), `2026-02-02` (`-279.65`), `2026-04-30` (`-232.35`), `2026-03-16` (`-231.95`); worst 6–10: `-222.20`, `-215.65`, `-205.65`, `-192.25`, `-176.20`.
- **Cost Robustness:** `L9-H-02` (`39.20`) remains positive at `1×`/`2×`/`3×` in both periods (`+2,717.6`/`+1,466.6`/`+215.6` Exp; `+2,060.6`/`+1,487.6`/`+914.6` Conf), whereas `35` and `37` turn negative at `3×` in Exploratory.

---

## 6. Statistical Interpretation, `L9-H-02` Verdict & Updated Status
- **Statistical Interpretation:** Although `L9-H-02` stayed net positive at `1×`–`3×` costs, (1) `95%` daily CIs span zero (`[-3.83, +14.65]` Exp, `[-4.24, +22.41]` Conf), (2) removing the top 10 sessions turns **both** periods negative (`-688.6` / `-444.9` pts), (3) `L9-H-02` is statistically indistinguishable from `L9-H-01` across all 5 thresholds (`p_adj = 1.00000`), and (4) `253` sessions ended underwater in Exploratory.
- **Instrument Limitation:** Index-point backtests do **not** establish executable trading profitability; no options/futures contract sizing or INR brokerage is modeled.
- **Updated Register Status:**
  - **`L9-H-02`:** **Downgraded to Mixed / Outlier-Dependent (Not Robust for Strategy Promotion)**.
  - **`L9-H-01`:** **Mixed / Inconclusive** (cost-fragile, CIs span zero).
  - **`L9-H-03`:** **Archived — Falsified / Not Supported**.
  - **`L9-H-04`:** **Mixed / Inconclusive**.

---

## 7. Recommended Next Stage
Stop here and await review. Because **none** of `L9-H-01`–`L9-H-04` demonstrated a statistically robust, outlier-independent net edge on NIFTY 50 index OHLC, the recommended next stage (**L9.5**) is **L9 Programme Closure & Research Archive** (or, only if explicitly desired, formulating new non-breakout hypotheses outside `H-01`–`H-04` without options data).
