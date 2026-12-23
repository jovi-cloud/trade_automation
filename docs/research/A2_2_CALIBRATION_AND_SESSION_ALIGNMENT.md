# QORVEX A2.2 Calibration & Session-Alignment Verification

## 1. Threshold Calibration Comparison
Tested candidate (`efficiency_sideways_max=0.32`, `atr_expansion_ratio=1.18`, `atr_contraction_ratio=0.82`) on `TRAIN_NOV` and evaluated on OOS splits:
- Improved `VOLATILITY_CONTRACTION` F1 (`0.075 -> 0.305` Train; `0.194 -> 0.385` OOS A; `0.263 -> 0.537` OOS B) and reduced `false_dir` to `0` on both OOS splits.
- Did **not** improve overall accuracy (`0.3943 -> 0.3813` Train) because `SIDEWAYS_RANGE` is gated by `dir_5m == SIDEWAYS` (`±0.04%`).
- **Decision:** Baseline `RegimeConfig()` defaults are **preserved unchanged** per A2.2 rules.

## 2. Session-Alignment Audit (`aggregate_5m_to_15m`)
- Verified across `nifty_market_ops` (`375` 5m bars -> `125` 15m bars, `0` incomplete/invalid skipped) and multi-day boundary tests (`test_02_session_alignment_never_crosses_dates_or_missing_bars`): never crosses IST dates, hours, or missing 5m bars.
