# QORVEX A2.2 Performance & Confusion Report (Provisional Labels)

| Split | Bars | Samples (`PROVISIONAL`) | `VERIFIED` | Overall Acc | False Directional | False Transitions | Uncertain Share |
|---|---:|---:|---:|---:|---:|---:|---:|
| **TRAIN_NOV** (`2026-11-02..30`) | 1,425 | 1,083 | 0 | `0.3943` | `2` | `102` | `0.6353` |
| **OOS_DEC_1_10** (`2026-12-01..10`) | 533 | 399 | 0 | `0.3409` | `1` | `36` | `0.7093` |
| **OOS_OPS_14_18** (`2026-12-14..18`) | 375 | 285 | 0 | `0.3754` | `0` | `17` | `0.7825` |

## Regime-by-Regime Findings
- **False Directional Classifications:** Near zero (`2/1083` Train, `1/399` OOS A, `0/285` OOS B).
- **TRENDING_BULLISH / BEARISH:** High precision (`0.58–0.81` Bullish, `0.56–0.71` Bearish on Nov/Ops), conservative recall due to strict `HH_HL`/`LH_LL` + `ER >= 0.35` + 2-bar hysteresis.
- **SIDEWAYS_RANGE & TRANSITIONAL_UNCERTAIN:** `SIDEWAYS_RANGE` precision is high (`0.63–0.81`), but recall is low (`0.14–0.25`) because requiring `dir_5m == SIDEWAYS` (`±0.04%` net move) routes mildly drifting sideways ranges into `TRANSITIONAL_UNCERTAIN`.
- **VOLATILITY_EXPANSION:** `0.00` recall under baseline `atr_expansion_ratio = 1.30`, as Wilder `ATR(5)/ATR(14)` rarely reaches `1.30` on 5m NIFTY bars.
