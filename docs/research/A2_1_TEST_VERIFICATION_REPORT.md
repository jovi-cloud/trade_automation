# QORVEX A2.1 Test Verification Report

- **Focused A2.1 Suite** (`.\.venv\Scripts\python.exe -m unittest tests.test_a2_1_market_regime -v`): **6/6 passed** (`Ran 6 tests in 0.006s — OK`).
  - Covers TR, ATR warm-up, ER, causal non-repainting swings, 15m aggregation, all 7 primary regime states, determinism, conflicting timeframes, hysteresis, stale-data separation (`historical_bias` vs `UNKNOWN_STALE_OR_UNAVAILABLE`), forming-candle rejection, and labelled validation metrics.
- **Note on Historical Accuracy:** No labelled ground-truth NIFTY regime dataset exists yet (`reference_labels_verified=False`); unit tests prove deterministic correctness on synthetic fixtures, not statistical market accuracy.
