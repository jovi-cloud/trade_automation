# QORVEX A2 Historical Validation Gaps

**Inspected Module:** `src/desk_ops/decision_validation_harness.py` (`evaluate_historical_replay`)

## 1. Existing Strengths
- Strictly causal replay (`_bar_completion_time(b) <= eval_time`, `is_complete=True`), deterministic outputs, and reproducible `decision_id` hashing.
- Tested across synthetic and historical bars in `tests/test_historical_decision_validation.py`.

## 2. Identified Gaps
1. **No Labelled Regime Reference Dataset:** There is no ground-truth labelled dataset tagging trending, sideways, high-volatility, low-volatility, gap, or transition sessions; therefore regime classification accuracy cannot yet be measured quantitatively.
2. **No Accuracy / Confusion-Matrix Metrics:** `HistoricalValidationSummary` reports replay counts (`regimes_observed`, `setup_counts`, `decision_counts`, `regime_transitions`) but no precision, recall, transition lag, or false-flip rate.
3. **Sample-Size & Market-Condition Coverage:** `nifty_market_ops` holds recent bars from December 2026 (`1,875` 1m / `375` 5m); broader historical coverage in `trading_desk` (`270,804` 1m / `54,170` 5m) is not yet systematically segmented by session type.
