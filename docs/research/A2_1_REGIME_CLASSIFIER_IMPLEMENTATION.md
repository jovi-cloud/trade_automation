# QORVEX A2.1 Regime Classifier Implementation

**Package:** `src/market_regime/` (`models.py`, `features.py`, `timeframe.py`, `classifier.py`, `validation.py`, `__init__.py`).  
**Design:** Independent, deterministic, causal, and decoupled from order execution (`REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`).

## Architecture
- `RegimeConfig` (`configuration_version="regime_v1.0.0"`): versioned thresholds for swings, efficiency, ATR, persistence, and staleness.
- `MarketRegimeClassifier`: stateful classifier with `persistence_bars` hysteresis and immediate fail-closed `UNKNOWN_STALE_OR_UNAVAILABLE` handling.
- `RegimeContext`: 23+ field output separating `confirmed_regime` / `candidate_regime` from `historical_bias` and `volatility_state`.
- `evaluate_regime_predictions()`: causal historical labelled validation interface (`confusion_matrix`, `precision`, `recall`, `false_regime_transitions`, `reference_labels_verified`).
