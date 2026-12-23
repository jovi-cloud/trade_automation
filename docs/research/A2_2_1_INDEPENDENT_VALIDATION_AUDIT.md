# QORVEX A2.2.1 Independent Validation Evidence Audit

**Audit Mode:** Read-Only (no code, configuration, data, risk settings, or running processes modified).  
**Final Result:** **PASS WITH LIMITATIONS**

---

## 1. Independence of Provisional Reference Labels
- **Inspected:** `derive_provisional_reference_labels()` (`src/market_regime/historical_validation.py`) vs `MarketRegimeClassifier` (`src/market_regime/classifier.py`).
- **Finding:** No circularity or shared classifier calls. The provisional labeller uses 12-bar open-to-close `net_pct`, directional bar ratio (`>= 60%`), and 5-bar vs 24-bar median H-L range ratio. The classifier uses 10-bar close-to-close direction, 15m aggregation, `2+2` swing pivots, `ER(10)`, and Wilder `ATR(5)/ATR(14)`.
- **Limitation:** Because both derive from the same `5m` OHLC series without human analyst sign-off, labels are explicitly tagged `LABEL_PROVISIONAL` (`reference_labels_verified = False`).

## 2. Training vs Out-of-Sample Isolation
- **Verified:** Disjoint IST date splits: `TRAIN_NOV` (`2026-11-02..30`), `OOS_DEC_1_10` (`2026-12-01..10`), and `OOS_OPS_14_18` (`2026-12-14..18`). Baseline `RegimeConfig()` defaults were preserved unchanged.

## 3. Mathematical Verification of Metrics
- **Verified (`src/market_regime/validation.py`):** `evaluate_regime_predictions()` computes confusion matrix counts, per-regime precision (`tp / pred`), recall (`tp / true`), harmonic F1 (`2*pr*rc / (pr+rc)`), overall accuracy (`sum(tp) / labelled_n`), false directional classifications, false transitions (within constant true regime), and mean persistence. Unlabelled samples (`LABEL_UNLABELLED`) are excluded from accuracy/confusion denominators.

## 4. `false_directional` Observations (`0`–`2`)
- **Finding:** Genuine, not a metric or filtering artifact. `OOS_OPS_14_18` contains `36` provisional `TRENDING_BULLISH` and `17` `TRENDING_BEARISH` samples (`53` directional total) with `0` opposite-direction flips because `HH_HL`/`LH_LL` + `15m` alignment + `ER >= 0.35` routes ambiguous cases to `TRANSITIONAL_UNCERTAIN`.

## 5. Why `VOLATILITY_EXPANSION` Has `0.0` Training F1
- **Root Cause (Threshold + Hysteresis + Precedence):** On `TRAIN_NOV` (`1,083` samples), `max_atr_ratio` (`ATR(5)/ATR(14)`) is `1.3023` and `atr_ratio >= 1.30` occurs only **1 time**. With `persistence_bars = 2`, a single-bar occurrence can never confirm `VOLATILITY_EXPANSION`. Furthermore, `CONFLICTING` timeframes (`TRANSITIONAL_UNCERTAIN`) and `TRENDING_BULLISH`/`BEARISH` take precedence over `VOLATILITY_EXPANSION` in `classifier.py`.

## 6. Why `SIDEWAYS_RANGE` Is Gated by `dir_5m == SIDEWAYS`
- **Finding:** Out of `331` provisional `SIDEWAYS_RANGE` bars in `TRAIN_NOV`, **`225` (`68.0%`) failed `dir_5m == SIDEWAYS`** (`±0.04%` = `±10` NIFTY points over 10 bars), whereas `97` (`29.3%`) failed `ER <= 0.25`. Requiring `±0.04%` net move over 50 minutes is overly strict for NIFTY 5m bars and routes valid range-bound bars into `TRANSITIONAL_UNCERTAIN`.

## 7. 15-Minute Aggregation & NSE `09:15` Session Open
- **Verified (`src/market_regime/timeframe.py`, `aggregate_5m_to_15m`):** `(ts_ist.minute // 15) * 15` aligns all 25 regular NSE buckets (`09:15`, `09:30`, ..., `15:15`, final bucket `15:15+15:20+15:25`), skips incomplete/missing-bar buckets, and rejects cross-date aggregation (`test_02_session_alignment_never_crosses_dates_or_missing_bars`). Note: hypothetical special sessions opening off 15-minute multiples (e.g., `18:10`) would skip the initial partial bucket.

## 8. Independent Reproducibility
- **Verified:** All dataset counts and metrics in `A2_2_PERFORMANCE_AND_CONFUSION_REPORT.md` are deterministically reproducible from `trading_desk` and `nifty_market_ops` (`test_04_real_postgres_nifty_ops_reproducible_validation`).

## 9. PostgreSQL Provenance Comparison
- Both `trading_desk` (`2024-01-01..2026-12-10`, `54,170` 5m bars) and `nifty_market_ops` (`2026-12-14..2026-12-18`, `375` 5m bars) share identical provenance `('NIFTY', '5m', 'kite_historical')` with zero overlap and a 1-session gap (`2026-12-11`).

## 10. Git Status & Preservation
- `git status --short -uno` confirms all 15 pre-existing modified tracked files and all untracked A2/A2.1/A2.2/P5–P8 work remain completely intact. `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`, and `config/operator/desk_config.json` is unchanged.
