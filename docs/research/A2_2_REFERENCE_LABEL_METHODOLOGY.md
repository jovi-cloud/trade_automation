# QORVEX A2.2 Reference-Label Methodology

**Runner:** `src/market_regime/historical_validation.py` (`derive_provisional_reference_labels`)  
**Strict Label Distinction (`src/market_regime/validation.py`):**
- `VERIFIED`: Human-analyst verified ground-truth labels (`0` samples currently exist).
- `PROVISIONAL`: Independently derived structural labels using 12-bar window net return (`±0.20%`), directional bar consistency (`>= 60%`), and 5-bar vs 24-bar median range ratio (`>= 1.40` expansion, `<= 0.70` contraction).
- `UNLABELLED`: Excluded from accuracy/confusion metrics.

**Important:** All metrics in A2.2 are computed against `PROVISIONAL` labels (`reference_labels_verified = False`). They measure structural consistency, not human-verified market accuracy.
