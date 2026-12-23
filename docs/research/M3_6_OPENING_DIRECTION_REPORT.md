# QORVEX M3.6 research report: early-session direction discovery and the dynamic bias engine

Research only (final historical extension; research frozen after this run). Historical frequencies below are descriptive out-of-sample measurements, not probabilities and not trading signals. The model is NOT activated; real execution and order mutation remain disabled.

## 1. Run and provenance

- Run `D-7a9c6cfede9d` (published True, duplicate of None); results hash `01a6df4a3ef97f7e28a09872e2cf1e650d807eae44407d2ae06a1654f5ae5059`; independent re-run hash `01a6df4a3ef97f7e28a09872e2cf1e650d807eae44407d2ae06a1654f5ae5059` (match True).
- Config fingerprint `760d57d35e739dc4dd179c85837ac18842d5d9a9c4f440470e4da685b2b58b92`; registry fingerprint `92eb99530dc78d8a7fad6ba9325689d314b3f1ee49668f18e61cde5c1f01d6b6`; m = 133; Bonferroni alpha/m = 0.000376.
- Dataset `NIFTY50_5M_HISTORICAL_CSV:v0001`; file SHA-256 `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362` (verified True); content hash `2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f`; 203,175 candles; 2,709 sessions.
- Periods: DISCOVERY 2015-01-09..2020-07-24 (1354 sessions); CONFIRMATION 2020-07-27..2022-09-30 (542 sessions); HOLDOUT 2022-10-03..2026-01-21 (813 sessions)
- Evidence pack `data\historical_intelligence\live_evidence\qorvex_opening_direction_evidence_v1.json` (NOT ACTIVATED); content hash `bed4b02dc6fcfe33c46bb90cd1efcca4e8b5c08f7dab49cdc793223ddc3a04a7`; recommended policy: none (no policy met the recommendation rule).
- Versions: {"engine": "discovery_engine.m33.v1", "program": "program.m36.v1", "outcome": "opening_outcome.m36.v1", "core": "opening_direction.m36.v1"}.
- Status counts: {'PROMISING': 1, 'EXPLORATORY': 9, 'REJECTED': 123}.

## 2. Methodology

- Unit u: ATR(14) of 5-minute bars at the previous session's final close. Eligible sessions 2,694 of 2,709 ({"NO_PREVIOUS_SESSION": 1, "ELIGIBLE": 2694, "INTERVENING_ABNORMAL": 12, "SPECIAL_WEEKEND_SESSION": 1, "PREVIOUS_SPECIAL_WEEKEND": 1}).
- Horizons: NOON = close of bar 32 (12:00); 13:00 = close of bar 44 (13:00); CLOSE = close of bar 74 (15:30). Bar b closes at 09:20 + 5b minutes.
- Every outcome is measured from the model's decision close (the lock bar close; the session open only for the constant baselines) to the horizon close; movement before the decision is never credited. Drift-adjusted moves subtract the discovery mean per-bar move; hit excess subtracts the discovery frequency of the same direction from the same bar.
- Selection objective (discovery sessions only): mean over 12:00 / 13:00 / close of the drift-adjusted movement captured per discovery session in u (0 when no bias is committed before the horizon)
- Outcome definitions:

  - **segment**: reference price (decision close, or session open) to the horizon close; extremes over the bars after the reference up to the horizon
  - **n_min**: meaningful net move |N| >= 0.5 * sqrt(bars in segment) u
  - **BULLISH_DOMINANT / BEARISH_DOMINANT**: |N| >= n_min, efficiency |N|/range >= 0.5, adverse excursion <= 0.5 * |N|, >= 60% of closes on the final side
  - **REVERSAL**: |N| >= n_min, not dominant, adverse excursion >= n_min and reached before the favourable extreme (direction = final direction)
  - **SIDEWAYS**: |N| < n_min and both excursions < 1.5 * n_min
  - **MIXED_OR_UNCLEAR**: everything else (never forced into a direction)

- Models:

  - **A**: first 5-minute candle direction
  - **B**: first candle plus second-candle confirmation
  - **C**: first 10 minutes direction
  - **D**: first 15 minutes direction
  - **E**: first 20 minutes direction
  - **F**: first 30 minutes direction
  - **G**: dynamic confirmation with early lock (no reversal)
  - **H**: dynamic confirmation with one reversal (any time)
  - **HC**: dynamic confirmation with one reversal before a discovered cutoff
  - **I**: dynamic confirmation, one reversal, volatility-aware thresholds
  - **ORB30**: simple 30-minute opening-range breakout baseline
  - **MAJORITY**: historical majority-direction baseline
  - **ALWAYS_SIDEWAYS**: always-sideways baseline

- Selected (frozen on discovery) parameters:

```json
{
 "G": {
  "name": "G",
  "conf_disp": 0.75,
  "require_break": false,
  "first_bar_clv": 0.7,
  "min_eff": 0.0,
  "earliest_bar": 0,
  "lock_deadline_bar": 23,
  "hold_bars": 0,
  "prov_disp": 0.25,
  "allow_reversal": false,
  "rev_disp": 2.0,
  "rev_beyond_range": true,
  "rev_cutoff_bar": null,
  "regime_conf": null
 },
 "H": {
  "name": "H",
  "conf_disp": 0.75,
  "require_break": false,
  "first_bar_clv": 0.7,
  "min_eff": 0.0,
  "earliest_bar": 0,
  "lock_deadline_bar": 23,
  "hold_bars": 0,
  "prov_disp": 0.25,
  "allow_reversal": true,
  "rev_disp": 3.0,
  "rev_beyond_range": false,
  "rev_cutoff_bar": null,
  "regime_conf": null
 },
 "HC": {
  "name": "HC",
  "conf_disp": 0.75,
  "require_break": false,
  "first_bar_clv": 0.7,
  "min_eff": 0.0,
  "earliest_bar": 0,
  "lock_deadline_bar": 23,
  "hold_bars": 0,
  "prov_disp": 0.25,
  "allow_reversal": true,
  "rev_disp": 3.0,
  "rev_beyond_range": false,
  "rev_cutoff_bar": 44,
  "regime_conf": null
 },
 "I": {
  "name": "I",
  "conf_disp": 0.75,
  "require_break": false,
  "first_bar_clv": 0.7,
  "min_eff": 0.0,
  "earliest_bar": 0,
  "lock_deadline_bar": 23,
  "hold_bars": 0,
  "prov_disp": 0.25,
  "allow_reversal": true,
  "rev_disp": 3.0,
  "rev_beyond_range": false,
  "rev_cutoff_bar": null,
  "regime_conf": [
   1.5,
   0.5,
   0.75
  ]
 },
 "I_base": "H",
 "windows": {
  "A": {
   "W": 1,
   "dead": 0.0
  },
  "C": {
   "W": 2,
   "dead": 0.5
  },
  "D": {
   "W": 3,
   "dead": 0.0
  },
  "E": {
   "W": 4,
   "dead": 2.0
  },
  "F": {
   "W": 6,
   "dead": 3.0
  }
 }
}
```

## 3. Day-type labels measured from the open

| Horizon | Period | n | BULLISH_DOMINANT | BEARISH_DOMINANT | SIDEWAYS | REVERSAL | MIXED_OR_UNCLEAR | Reversal (up-ending) share |
|---|---|---|---|---|---|---|---|---|
| NOON | DISCOVERY | 1,347 | 14.8% | 25.6% | 36.1% | 3.5% | 20.0% | 2.1% |
| NOON | CONFIRMATION | 541 | 15.9% | 20.3% | 32.9% | 6.1% | 24.8% | 3.7% |
| NOON | HOLDOUT | 806 | 16.6% | 20.7% | 27.1% | 8.8% | 26.8% | 4.8% |
| NOON | ALL | 2,694 | 15.6% | 23.1% | 32.8% | 5.6% | 23.0% | 3.3% |
| 13:00 | DISCOVERY | 1,347 | 15.5% | 23.8% | 39.9% | 3.6% | 17.2% | 1.8% |
| 13:00 | CONFIRMATION | 541 | 16.4% | 19.0% | 36.4% | 3.7% | 24.4% | 2.6% |
| 13:00 | HOLDOUT | 806 | 17.0% | 21.0% | 31.6% | 6.6% | 23.8% | 4.5% |
| 13:00 | ALL | 2,694 | 16.2% | 22.0% | 36.7% | 4.5% | 20.6% | 2.8% |
| CLOSE | DISCOVERY | 1,347 | 16.1% | 24.3% | 35.2% | 4.4% | 20.0% | 2.5% |
| CLOSE | CONFIRMATION | 541 | 17.0% | 20.3% | 33.8% | 4.1% | 24.8% | 2.6% |
| CLOSE | HOLDOUT | 806 | 17.7% | 20.5% | 33.8% | 7.1% | 21.0% | 3.7% |
| CLOSE | ALL | 2,694 | 16.8% | 22.4% | 34.5% | 5.1% | 21.2% | 2.9% |

Label sensitivity (holdout strong accuracy of selected models, by outcome-parameter variant):

| Variant | Model | NOON | 13:00 | CLOSE |
|---|---|---|---|---|
| k_net=0.35 | A | 27.1% | 25.7% | 27.2% |
| k_net=0.35 | D | 27.7% | 26.1% | 27.5% |
| k_net=0.35 | F | 26.8% | 26.5% | 27.5% |
| k_net=0.35 | G | 26.9% | 25.9% | 27.4% |
| k_net=0.35 | H | 26.9% | 25.9% | 27.4% |
| k_net=0.35 | I | 27.7% | 26.9% | 28.7% |
| k_net=0.75 | A | 15.0% | 14.8% | 14.8% |
| k_net=0.75 | D | 14.7% | 13.5% | 14.2% |
| k_net=0.75 | F | 13.4% | 13.7% | 14.7% |
| k_net=0.75 | G | 14.3% | 14.4% | 13.3% |
| k_net=0.75 | H | 14.3% | 14.4% | 13.3% |
| k_net=0.75 | I | 14.8% | 14.5% | 14.3% |
| e_min=0.4 | A | 22.2% | 22.3% | 22.5% |
| e_min=0.4 | D | 22.1% | 20.4% | 21.9% |
| e_min=0.4 | F | 22.7% | 21.5% | 23.0% |
| e_min=0.4 | G | 22.3% | 22.0% | 22.3% |
| e_min=0.4 | H | 22.3% | 22.0% | 22.3% |
| e_min=0.4 | I | 23.1% | 22.8% | 23.6% |
| e_min=0.6 | A | 20.0% | 19.5% | 19.5% |
| e_min=0.6 | D | 19.8% | 17.3% | 18.9% |
| e_min=0.6 | F | 19.2% | 18.6% | 19.9% |
| e_min=0.6 | G | 19.7% | 19.4% | 18.9% |
| e_min=0.6 | H | 19.7% | 19.4% | 18.9% |
| e_min=0.6 | I | 19.8% | 19.8% | 20.2% |
| t_min=0.5 | A | 21.5% | 21.6% | 22.0% |
| t_min=0.5 | D | 22.0% | 20.0% | 21.2% |
| t_min=0.5 | F | 21.9% | 20.8% | 22.5% |
| t_min=0.5 | G | 21.3% | 21.5% | 21.6% |
| t_min=0.5 | H | 21.3% | 21.5% | 21.6% |
| t_min=0.5 | I | 22.1% | 22.3% | 22.6% |
| a_max=0.75 | A | 22.1% | 22.6% | 22.3% |
| a_max=0.75 | D | 22.7% | 20.6% | 22.0% |
| a_max=0.75 | F | 22.6% | 21.4% | 23.4% |
| a_max=0.75 | G | 22.1% | 22.1% | 22.1% |
| a_max=0.75 | H | 22.1% | 22.1% | 22.1% |
| a_max=0.75 | I | 22.6% | 22.9% | 23.0% |

## 4. Model comparison (HOLDOUT)

| Model | Horizon | Sessions | Coverage | Lock accuracy | 95% CI | Strong acc. | False commit | Hit excess | Captured/session (u) | Median decision bar | Remaining MFE (u) | Remaining MAE (u) | Credited-from-open acc. (NOT the score) | Reversals | Reversal acc. | Final-state acc. (survivorship-biased, NOT the score) | Balanced acc. (3-class) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | NOON | 806 | 100.0% | 47.4% | 44.0-50.8% | 21.3% | 22.5% | -0.034 | -0.070 | 0.0 | 2.82 | 2.95 | 64.1% | 0 | - | 47.4% | 32.5% |
| A | 13:00 | 806 | 100.0% | 47.8% | 44.3-51.2% | 21.6% | 22.3% | -0.028 | -0.058 | 0.0 | 3.16 | 3.33 | 61.0% | 0 | - | 47.8% | 32.6% |
| A | CLOSE | 806 | 100.0% | 48.3% | 44.8-51.7% | 21.8% | 22.5% | -0.022 | -0.266 | 0.0 | 3.85 | 4.09 | 59.1% | 0 | - | 48.3% | 32.9% |
| B | NOON | 806 | 33.9% | 49.8% | 43.9-55.7% | 22.7% | 27.1% | -0.0003 | -0.094 | 1.0 | 2.54 | 3.06 | 68.9% | 0 | - | 49.8% | 35.8% |
| B | 13:00 | 806 | 33.9% | 50.9% | 45.0-56.8% | 23.1% | 26.7% | 0.011 | -0.040 | 1.0 | 3.12 | 3.63 | 68.9% | 0 | - | 50.9% | 36.9% |
| B | CLOSE | 806 | 33.9% | 53.1% | 47.2-59.0% | 24.5% | 26.7% | 0.032 | -0.074 | 1.0 | 4.22 | 4.47 | 65.6% | 0 | - | 53.1% | 36.8% |
| C | NOON | 806 | 100.0% | 49.4% | 45.9-52.8% | 20.7% | 22.0% | -0.013 | -0.127 | 1.0 | 2.70 | 2.83 | 66.5% | 0 | - | 49.4% | 32.3% |
| C | 13:00 | 806 | 100.0% | 49.3% | 45.8-52.7% | 20.5% | 21.3% | -0.013 | -0.038 | 1.0 | 3.03 | 3.20 | 64.6% | 0 | - | 49.3% | 32.6% |
| C | CLOSE | 806 | 100.0% | 50.5% | 47.0-53.9% | 21.7% | 21.5% | 0.0007 | -0.175 | 1.0 | 4.02 | 3.90 | 62.4% | 0 | - | 50.5% | 33.4% |
| D | NOON | 806 | 99.9% | 50.1% | 46.6-53.5% | 21.9% | 21.4% | -0.006 | -0.133 | 2.0 | 2.69 | 2.68 | 68.9% | 0 | - | 50.1% | 33.7% |
| D | 13:00 | 806 | 99.9% | 51.5% | 48.1-55.0% | 19.9% | 20.6% | 0.010 | -0.048 | 2.0 | 3.08 | 3.07 | 66.8% | 0 | - | 51.5% | 32.8% |
| D | CLOSE | 806 | 99.9% | 49.9% | 46.5-53.4% | 20.9% | 21.5% | -0.004 | -0.158 | 2.0 | 3.89 | 3.97 | 63.2% | 0 | - | 49.9% | 33.1% |
| E | NOON | 806 | 100.0% | 48.6% | 45.2-52.1% | 21.5% | 22.5% | -0.017 | -0.109 | 3.0 | 2.43 | 2.58 | 69.5% | 0 | - | 48.6% | 32.7% |
| E | 13:00 | 806 | 100.0% | 50.2% | 46.8-53.7% | 20.6% | 21.7% | -0.0005 | -0.083 | 3.0 | 2.74 | 3.08 | 67.1% | 0 | - | 50.2% | 32.4% |
| E | CLOSE | 806 | 100.0% | 50.0% | 46.6-53.4% | 21.1% | 20.0% | -0.003 | -0.099 | 3.0 | 3.84 | 3.92 | 64.9% | 0 | - | 50.0% | 34.2% |
| F | NOON | 806 | 99.9% | 50.8% | 47.4-54.2% | 21.9% | 21.1% | 0.007 | -0.036 | 5.0 | 2.33 | 2.37 | 72.5% | 0 | - | 50.8% | 34.2% |
| F | 13:00 | 806 | 99.9% | 51.8% | 48.4-55.2% | 20.8% | 21.4% | 0.015 | 0.001 | 5.0 | 2.75 | 2.74 | 70.6% | 0 | - | 51.8% | 33.0% |
| F | CLOSE | 806 | 99.9% | 52.3% | 48.9-55.7% | 22.2% | 19.9% | 0.020 | 0.104 | 5.0 | 3.78 | 3.52 | 66.7% | 0 | - | 52.3% | 35.4% |
| G | NOON | 806 | 100.0% | 47.1% | 43.7-50.6% | 21.3% | 22.1% | -0.035 | -0.165 | 0.0 | 2.75 | 3.00 | 66.8% | 0 | - | 47.1% | 32.8% |
| G | 13:00 | 806 | 100.0% | 49.4% | 45.9-52.8% | 21.5% | 21.6% | -0.011 | -0.075 | 0.0 | 3.07 | 3.31 | 64.9% | 0 | - | 49.4% | 33.1% |
| G | CLOSE | 806 | 100.0% | 49.5% | 46.1-52.9% | 21.3% | 22.1% | -0.009 | -0.333 | 0.0 | 3.85 | 4.02 | 62.2% | 0 | - | 49.5% | 32.8% |
| H | NOON | 806 | 100.0% | 47.1% | 43.7-50.6% | 21.3% | 22.1% | -0.035 | -0.099 | 0.0 | 2.75 | 3.00 | 66.8% | 322 | 50.3% | 62.9% | 32.8% |
| H | 13:00 | 806 | 100.0% | 49.4% | 45.9-52.8% | 21.5% | 21.6% | -0.011 | 0.032 | 0.0 | 3.07 | 3.31 | 64.9% | 357 | 49.6% | 65.0% | 33.1% |
| H | CLOSE | 806 | 100.0% | 49.5% | 46.1-52.9% | 21.3% | 22.1% | -0.009 | 0.371 | 0.0 | 3.85 | 4.02 | 62.2% | 428 | 53.3% | 66.5% | 32.8% |
| HC | NOON | 806 | 100.0% | 47.1% | 43.7-50.6% | 21.3% | 22.1% | -0.035 | -0.099 | 0.0 | 2.75 | 3.00 | 66.8% | 322 | 50.3% | 62.9% | 32.8% |
| HC | 13:00 | 806 | 100.0% | 49.4% | 45.9-52.8% | 21.5% | 21.6% | -0.011 | 0.032 | 0.0 | 3.07 | 3.31 | 64.9% | 357 | 49.6% | 65.0% | 33.1% |
| HC | CLOSE | 806 | 100.0% | 49.5% | 46.1-52.9% | 21.3% | 22.1% | -0.009 | 0.303 | 0.0 | 3.85 | 4.02 | 62.2% | 362 | 53.9% | 63.1% | 32.8% |
| I | NOON | 806 | 99.8% | 48.6% | 45.2-52.1% | 22.0% | 21.8% | -0.020 | -0.024 | 0.0 | 2.78 | 2.77 | 69.5% | 309 | 50.8% | 64.2% | 33.7% |
| I | 13:00 | 806 | 99.8% | 50.0% | 46.6-53.4% | 22.1% | 21.1% | -0.005 | 0.104 | 0.0 | 3.07 | 3.17 | 67.4% | 344 | 49.7% | 65.5% | 34.0% |
| I | CLOSE | 806 | 99.8% | 49.6% | 46.2-53.1% | 22.5% | 21.3% | -0.007 | 0.337 | 0.0 | 3.84 | 4.06 | 63.1% | 425 | 54.6% | 67.4% | 34.2% |
| ORB30 | NOON | 806 | 81.6% | 53.0% | 49.2-56.8% | 16.4% | 19.9% | 0.031 | -0.049 | 9.0 | 1.90 | 1.92 | 83.1% | 0 | - | 53.0% | 32.8% |
| ORB30 | 13:00 | 806 | 81.6% | 50.8% | 46.9-54.6% | 18.2% | 17.8% | 0.009 | 0.129 | 9.0 | 2.35 | 2.41 | 80.4% | 0 | - | 50.8% | 35.5% |
| ORB30 | CLOSE | 806 | 81.6% | 54.9% | 51.0-58.6% | 21.1% | 18.2% | 0.049 | 0.166 | 9.0 | 3.46 | 3.35 | 73.2% | 0 | - | 54.9% | 37.2% |
| MAJORITY | NOON | 806 | 100.0% | 54.1% | 50.6-57.5% | 24.7% | 21.5% | -0.045 | -0.322 | -1.0 | 3.61 | 2.78 | 54.1% | 0 | - | 54.1% | 33.3% |
| MAJORITY | 13:00 | 806 | 100.0% | 54.6% | 51.1-58.0% | 23.1% | 21.5% | -0.038 | -0.324 | -1.0 | 4.01 | 3.05 | 54.6% | 0 | - | 54.6% | 33.3% |
| MAJORITY | CLOSE | 806 | 100.0% | 52.5% | 49.0-55.9% | 23.8% | 21.5% | -0.029 | -0.501 | -1.0 | 4.82 | 3.78 | 52.5% | 0 | - | 52.5% | 33.3% |
| ALWAYS_SIDEWAYS | NOON | 806 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| ALWAYS_SIDEWAYS | 13:00 | 806 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| ALWAYS_SIDEWAYS | CLOSE | 806 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| A* | NOON | 806 | 100.0% | 47.4% | 44.0-50.8% | 21.3% | 22.5% | -0.034 | -0.070 | 0.0 | 2.82 | 2.95 | 64.1% | 0 | - | 47.4% | 32.5% |
| A* | 13:00 | 806 | 100.0% | 47.8% | 44.3-51.2% | 21.6% | 22.3% | -0.028 | -0.058 | 0.0 | 3.16 | 3.33 | 61.0% | 0 | - | 47.8% | 32.6% |
| A* | CLOSE | 806 | 100.0% | 48.3% | 44.8-51.7% | 21.8% | 22.5% | -0.022 | -0.266 | 0.0 | 3.85 | 4.09 | 59.1% | 0 | - | 48.3% | 32.9% |
| C* | NOON | 806 | 82.5% | 48.4% | 44.6-52.2% | 20.4% | 22.7% | -0.024 | -0.177 | 1.0 | 2.67 | 2.97 | 68.6% | 0 | - | 48.4% | 32.7% |
| C* | 13:00 | 806 | 82.5% | 48.4% | 44.6-52.2% | 20.2% | 22.4% | -0.022 | -0.125 | 1.0 | 3.02 | 3.33 | 66.6% | 0 | - | 48.4% | 32.8% |
| C* | CLOSE | 806 | 82.5% | 50.2% | 46.4-54.0% | 21.2% | 22.6% | -0.003 | -0.229 | 1.0 | 4.03 | 4.04 | 64.4% | 0 | - | 50.2% | 33.3% |
| D* | NOON | 806 | 99.9% | 50.1% | 46.6-53.5% | 21.9% | 21.4% | -0.006 | -0.133 | 2.0 | 2.69 | 2.68 | 68.9% | 0 | - | 50.1% | 33.7% |
| D* | 13:00 | 806 | 99.9% | 51.5% | 48.1-55.0% | 19.9% | 20.6% | 0.010 | -0.048 | 2.0 | 3.08 | 3.07 | 66.8% | 0 | - | 51.5% | 32.8% |
| D* | CLOSE | 806 | 99.9% | 49.9% | 46.5-53.4% | 20.9% | 21.5% | -0.004 | -0.158 | 2.0 | 3.89 | 3.97 | 63.2% | 0 | - | 49.9% | 33.1% |
| E* | NOON | 806 | 49.4% | 50.0% | 45.1-54.9% | 23.6% | 23.4% | -0.005 | -0.053 | 3.0 | 2.67 | 2.55 | 79.7% | 0 | - | 50.0% | 37.1% |
| E* | 13:00 | 806 | 49.4% | 51.8% | 46.9-56.6% | 23.9% | 21.9% | 0.013 | 0.020 | 3.0 | 2.94 | 3.04 | 77.9% | 0 | - | 51.8% | 38.3% |
| E* | CLOSE | 806 | 49.4% | 51.3% | 46.4-56.1% | 24.4% | 20.3% | 0.008 | 0.040 | 3.0 | 4.17 | 4.12 | 73.4% | 0 | - | 51.3% | 39.1% |
| F* | NOON | 806 | 35.2% | 51.4% | 45.6-57.2% | 25.7% | 27.1% | 0.012 | -0.016 | 5.0 | 2.77 | 2.80 | 84.9% | 0 | - | 51.4% | 38.9% |
| F* | 13:00 | 806 | 35.2% | 52.5% | 46.7-58.2% | 23.9% | 23.2% | 0.019 | -0.0007 | 5.0 | 3.02 | 3.13 | 82.4% | 0 | - | 52.5% | 37.9% |
| F* | CLOSE | 806 | 35.2% | 51.1% | 45.3-56.8% | 23.6% | 24.6% | 0.005 | -0.103 | 5.0 | 4.15 | 4.15 | 74.7% | 0 | - | 51.1% | 38.1% |

## 5. Model comparison (CONFIRMATION)

| Model | Horizon | Sessions | Coverage | Lock accuracy | 95% CI | Strong acc. | False commit | Hit excess | Captured/session (u) | Median decision bar | Remaining MFE (u) | Remaining MAE (u) | Credited-from-open acc. (NOT the score) | Reversals | Reversal acc. | Final-state acc. (survivorship-biased, NOT the score) | Balanced acc. (3-class) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | NOON | 541 | 100.0% | 50.1% | 45.9-54.3% | 18.7% | 18.1% | -0.0002 | -0.025 | 0.0 | 2.58 | 2.65 | 63.2% | 0 | - | 50.1% | 33.9% |
| A | 13:00 | 541 | 100.0% | 49.7% | 45.5-53.9% | 17.2% | 19.6% | -0.004 | -0.189 | 0.0 | 2.96 | 3.00 | 61.6% | 0 | - | 49.7% | 31.2% |
| A | CLOSE | 541 | 100.0% | 51.2% | 47.0-55.4% | 20.2% | 19.2% | 0.011 | 0.240 | 0.0 | 3.89 | 4.07 | 60.6% | 0 | - | 51.2% | 34.1% |
| B | NOON | 541 | 40.1% | 47.0% | 40.5-53.6% | 16.6% | 18.0% | -0.023 | -0.082 | 1.0 | 2.40 | 2.58 | 70.0% | 0 | - | 47.0% | 32.6% |
| B | 13:00 | 541 | 40.1% | 44.7% | 38.2-51.3% | 17.1% | 25.4% | -0.047 | -0.140 | 1.0 | 2.83 | 3.19 | 64.1% | 0 | - | 44.7% | 32.6% |
| B | CLOSE | 541 | 40.1% | 51.1% | 44.5-57.7% | 19.4% | 21.7% | 0.016 | 0.139 | 1.0 | 3.64 | 4.70 | 64.1% | 0 | - | 51.1% | 33.1% |
| C | NOON | 541 | 100.0% | 49.5% | 45.3-53.7% | 17.9% | 17.9% | -0.006 | -0.154 | 1.0 | 2.39 | 2.48 | 66.0% | 0 | - | 49.5% | 33.4% |
| C | 13:00 | 541 | 100.0% | 48.4% | 44.2-52.6% | 17.2% | 22.0% | -0.017 | -0.272 | 1.0 | 2.75 | 2.95 | 61.4% | 0 | - | 48.4% | 29.2% |
| C | CLOSE | 541 | 100.0% | 50.6% | 46.4-54.8% | 19.0% | 21.6% | 0.005 | 0.020 | 1.0 | 3.69 | 4.22 | 60.4% | 0 | - | 50.6% | 31.2% |
| D | NOON | 541 | 100.0% | 50.3% | 46.1-54.5% | 17.4% | 17.7% | 0.002 | -0.018 | 2.0 | 2.34 | 2.35 | 68.6% | 0 | - | 50.3% | 32.9% |
| D | 13:00 | 541 | 100.0% | 50.5% | 46.3-54.7% | 17.7% | 19.8% | 0.004 | -0.167 | 2.0 | 2.64 | 2.82 | 65.1% | 0 | - | 50.5% | 31.5% |
| D | CLOSE | 541 | 100.0% | 50.3% | 46.1-54.5% | 19.2% | 20.5% | 0.002 | -0.000 | 2.0 | 3.51 | 3.92 | 60.8% | 0 | - | 50.3% | 32.2% |
| E | NOON | 541 | 100.0% | 49.2% | 45.0-53.4% | 18.3% | 17.6% | -0.009 | -0.121 | 3.0 | 2.21 | 2.30 | 69.0% | 0 | - | 49.2% | 34.1% |
| E | 13:00 | 541 | 100.0% | 49.4% | 45.2-53.6% | 16.3% | 18.9% | -0.007 | -0.250 | 3.0 | 2.53 | 2.68 | 65.8% | 0 | - | 49.4% | 30.9% |
| E | CLOSE | 541 | 100.0% | 50.3% | 46.1-54.5% | 19.6% | 18.9% | 0.002 | 0.108 | 3.0 | 3.48 | 3.82 | 61.9% | 0 | - | 50.3% | 34.1% |
| F | NOON | 541 | 100.0% | 49.4% | 45.2-53.6% | 16.3% | 17.4% | -0.006 | -0.071 | 5.0 | 2.08 | 2.00 | 71.4% | 0 | - | 49.4% | 32.3% |
| F | 13:00 | 541 | 100.0% | 48.6% | 44.4-52.8% | 17.0% | 16.6% | -0.015 | -0.076 | 5.0 | 2.44 | 2.59 | 69.0% | 0 | - | 48.6% | 33.9% |
| F | CLOSE | 541 | 100.0% | 54.7% | 50.5-58.9% | 20.3% | 18.5% | 0.046 | 0.503 | 5.0 | 3.56 | 3.75 | 66.9% | 0 | - | 54.7% | 35.1% |
| G | NOON | 541 | 100.0% | 50.8% | 46.6-55.0% | 18.1% | 16.8% | 0.006 | 0.015 | 0.0 | 2.51 | 2.54 | 67.5% | 0 | - | 50.8% | 34.7% |
| G | 13:00 | 541 | 100.0% | 50.6% | 46.4-54.8% | 17.6% | 19.4% | 0.004 | -0.117 | 0.0 | 2.93 | 2.97 | 65.1% | 0 | - | 50.6% | 31.7% |
| G | CLOSE | 541 | 100.0% | 51.9% | 47.7-56.1% | 20.5% | 18.7% | 0.018 | 0.440 | 0.0 | 3.83 | 4.01 | 63.0% | 0 | - | 51.9% | 34.8% |
| H | NOON | 541 | 100.0% | 50.8% | 46.6-55.0% | 18.1% | 16.8% | 0.006 | -0.239 | 0.0 | 2.51 | 2.54 | 67.5% | 187 | 43.9% | 61.9% | 34.7% |
| H | 13:00 | 541 | 100.0% | 50.6% | 46.4-54.8% | 17.6% | 19.4% | 0.004 | -0.185 | 0.0 | 2.93 | 2.97 | 65.1% | 224 | 46.9% | 64.3% | 31.7% |
| H | CLOSE | 541 | 100.0% | 51.9% | 47.7-56.1% | 20.5% | 18.7% | 0.018 | -0.221 | 0.0 | 3.83 | 4.01 | 63.0% | 300 | 46.7% | 63.6% | 34.8% |
| HC | NOON | 541 | 100.0% | 50.8% | 46.6-55.0% | 18.1% | 16.8% | 0.006 | -0.239 | 0.0 | 2.51 | 2.54 | 67.5% | 187 | 43.9% | 61.9% | 34.7% |
| HC | 13:00 | 541 | 100.0% | 50.6% | 46.4-54.8% | 17.6% | 19.4% | 0.004 | -0.185 | 0.0 | 2.93 | 2.97 | 65.1% | 224 | 46.9% | 64.3% | 31.7% |
| HC | CLOSE | 541 | 100.0% | 51.9% | 47.7-56.1% | 20.5% | 18.7% | 0.018 | -0.135 | 0.0 | 3.83 | 4.01 | 63.0% | 226 | 46.5% | 58.6% | 34.8% |
| I | NOON | 541 | 99.5% | 51.5% | 47.3-55.7% | 18.6% | 17.1% | 0.013 | -0.224 | 0.0 | 2.46 | 2.58 | 68.8% | 187 | 44.9% | 63.0% | 35.3% |
| I | 13:00 | 541 | 99.5% | 50.4% | 46.2-54.6% | 17.3% | 20.4% | 0.002 | -0.175 | 0.0 | 2.86 | 3.00 | 65.2% | 224 | 49.1% | 65.1% | 30.7% |
| I | CLOSE | 541 | 99.5% | 51.1% | 46.9-55.3% | 20.4% | 19.9% | 0.010 | -0.182 | 0.0 | 3.75 | 4.05 | 63.2% | 299 | 47.8% | 63.9% | 33.6% |
| ORB30 | NOON | 541 | 82.6% | 46.3% | 41.7-50.9% | 15.0% | 15.7% | -0.035 | -0.095 | 9.0 | 1.74 | 1.79 | 83.5% | 0 | - | 46.3% | 32.7% |
| ORB30 | 13:00 | 541 | 82.6% | 48.5% | 43.9-53.2% | 17.2% | 16.3% | -0.013 | 0.014 | 9.0 | 2.24 | 2.20 | 81.4% | 0 | - | 48.5% | 32.8% |
| ORB30 | CLOSE | 541 | 82.6% | 55.0% | 50.4-59.6% | 21.5% | 17.4% | 0.051 | 0.466 | 9.0 | 3.33 | 3.49 | 72.7% | 0 | - | 55.0% | 36.2% |
| MAJORITY | NOON | 541 | 100.0% | 52.1% | 47.9-56.3% | 22.7% | 19.6% | -0.065 | -0.514 | -1.0 | 3.27 | 2.48 | 52.1% | 0 | - | 52.1% | 33.3% |
| MAJORITY | 13:00 | 541 | 100.0% | 49.0% | 44.8-53.2% | 20.2% | 19.0% | -0.094 | -0.644 | -1.0 | 3.64 | 2.78 | 49.0% | 0 | - | 49.0% | 33.3% |
| MAJORITY | CLOSE | 541 | 100.0% | 48.8% | 44.6-53.0% | 21.8% | 19.6% | -0.066 | -0.498 | -1.0 | 4.74 | 3.64 | 48.8% | 0 | - | 48.8% | 33.3% |
| ALWAYS_SIDEWAYS | NOON | 541 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| ALWAYS_SIDEWAYS | 13:00 | 541 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| ALWAYS_SIDEWAYS | CLOSE | 541 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| A* | NOON | 541 | 100.0% | 50.1% | 45.9-54.3% | 18.7% | 18.1% | -0.0002 | -0.025 | 0.0 | 2.58 | 2.65 | 63.2% | 0 | - | 50.1% | 33.9% |
| A* | 13:00 | 541 | 100.0% | 49.7% | 45.5-53.9% | 17.2% | 19.6% | -0.004 | -0.189 | 0.0 | 2.96 | 3.00 | 61.6% | 0 | - | 49.7% | 31.2% |
| A* | CLOSE | 541 | 100.0% | 51.2% | 47.0-55.4% | 20.2% | 19.2% | 0.011 | 0.240 | 0.0 | 3.89 | 4.07 | 60.6% | 0 | - | 51.2% | 34.1% |
| C* | NOON | 541 | 83.5% | 49.6% | 45.0-54.1% | 17.5% | 17.9% | -0.007 | -0.088 | 1.0 | 2.53 | 2.47 | 68.6% | 0 | - | 49.6% | 33.6% |
| C* | 13:00 | 541 | 83.5% | 49.8% | 45.2-54.4% | 17.7% | 23.0% | -0.004 | -0.189 | 1.0 | 2.84 | 2.93 | 64.8% | 0 | - | 49.8% | 31.9% |
| C* | CLOSE | 541 | 83.5% | 51.1% | 46.5-55.7% | 19.7% | 21.5% | 0.010 | 0.208 | 1.0 | 3.76 | 4.22 | 62.8% | 0 | - | 51.1% | 32.8% |
| D* | NOON | 541 | 100.0% | 50.3% | 46.1-54.5% | 17.4% | 17.7% | 0.002 | -0.018 | 2.0 | 2.34 | 2.35 | 68.6% | 0 | - | 50.3% | 32.9% |
| D* | 13:00 | 541 | 100.0% | 50.5% | 46.3-54.7% | 17.7% | 19.8% | 0.004 | -0.167 | 2.0 | 2.64 | 2.82 | 65.1% | 0 | - | 50.5% | 31.5% |
| D* | CLOSE | 541 | 100.0% | 50.3% | 46.1-54.5% | 19.2% | 20.5% | 0.002 | -0.000 | 2.0 | 3.51 | 3.92 | 60.8% | 0 | - | 50.3% | 32.2% |
| E* | NOON | 541 | 43.4% | 49.8% | 43.5-56.1% | 17.4% | 21.3% | -0.005 | -0.206 | 3.0 | 2.26 | 2.53 | 78.3% | 0 | - | 49.8% | 35.2% |
| E* | 13:00 | 541 | 43.4% | 47.7% | 41.4-54.0% | 17.4% | 23.4% | -0.026 | -0.262 | 3.0 | 2.74 | 3.12 | 72.8% | 0 | - | 47.7% | 35.5% |
| E* | CLOSE | 541 | 43.4% | 48.9% | 42.6-55.3% | 20.4% | 18.3% | -0.013 | -0.052 | 3.0 | 3.48 | 4.60 | 69.4% | 0 | - | 48.9% | 36.6% |
| F* | NOON | 541 | 27.9% | 55.0% | 47.0-62.7% | 19.9% | 12.6% | 0.048 | 0.079 | 5.0 | 2.85 | 1.88 | 92.7% | 0 | - | 55.0% | 35.8% |
| F* | 13:00 | 541 | 27.9% | 49.0% | 41.2-56.9% | 15.2% | 15.9% | -0.014 | -0.004 | 5.0 | 3.26 | 2.61 | 86.8% | 0 | - | 49.0% | 32.6% |
| F* | CLOSE | 541 | 27.9% | 51.0% | 43.1-58.8% | 23.8% | 20.5% | 0.006 | 0.098 | 5.0 | 4.41 | 4.27 | 76.8% | 0 | - | 51.0% | 38.8% |

## 6. Model comparison (DISCOVERY)

| Model | Horizon | Sessions | Coverage | Lock accuracy | 95% CI | Strong acc. | False commit | Hit excess | Captured/session (u) | Median decision bar | Remaining MFE (u) | Remaining MAE (u) | Credited-from-open acc. (NOT the score) | Reversals | Reversal acc. | Final-state acc. (survivorship-biased, NOT the score) | Balanced acc. (3-class) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | NOON | 1,347 | 99.9% | 56.0% | 53.3-58.7% | 21.3% | 14.3% | 0.052 | 0.289 | 0.0 | 2.64 | 2.00 | 71.8% | 0 | - | 56.0% | 39.1% |
| A | 13:00 | 1,347 | 99.9% | 56.3% | 53.6-58.9% | 20.6% | 14.1% | 0.057 | 0.320 | 0.0 | 2.96 | 2.23 | 70.4% | 0 | - | 56.3% | 38.9% |
| A | CLOSE | 1,347 | 99.9% | 54.6% | 51.9-57.2% | 25.0% | 18.4% | 0.041 | 0.512 | 0.0 | 4.28 | 3.27 | 63.7% | 0 | - | 54.6% | 37.9% |
| B | NOON | 1,347 | 35.5% | 49.8% | 45.3-54.3% | 17.2% | 18.0% | 0.0009 | -0.045 | 1.0 | 2.17 | 2.36 | 74.1% | 0 | - | 49.8% | 33.0% |
| B | 13:00 | 1,347 | 35.5% | 52.7% | 48.2-57.2% | 15.1% | 16.7% | 0.030 | 0.005 | 1.0 | 2.56 | 2.49 | 72.2% | 0 | - | 52.7% | 31.9% |
| B | CLOSE | 1,347 | 35.5% | 51.3% | 46.8-55.7% | 20.5% | 22.8% | 0.015 | -0.091 | 1.0 | 3.74 | 3.51 | 68.0% | 0 | - | 51.3% | 32.6% |
| C | NOON | 1,347 | 99.9% | 53.8% | 51.1-56.4% | 20.5% | 15.2% | 0.029 | 0.128 | 1.0 | 2.44 | 2.03 | 72.1% | 0 | - | 53.8% | 37.5% |
| C | 13:00 | 1,347 | 99.9% | 54.2% | 51.5-56.8% | 18.9% | 15.1% | 0.034 | 0.205 | 1.0 | 2.80 | 2.31 | 69.6% | 0 | - | 54.2% | 36.4% |
| C | CLOSE | 1,347 | 99.9% | 52.1% | 49.5-54.8% | 23.2% | 19.6% | 0.016 | 0.228 | 1.0 | 3.86 | 3.40 | 64.0% | 0 | - | 52.1% | 35.6% |
| D | NOON | 1,347 | 99.9% | 53.4% | 50.7-56.1% | 18.6% | 15.9% | 0.025 | 0.097 | 2.0 | 2.33 | 1.92 | 72.8% | 0 | - | 53.4% | 35.4% |
| D | 13:00 | 1,347 | 99.9% | 54.5% | 51.8-57.1% | 20.3% | 13.8% | 0.038 | 0.245 | 2.0 | 2.70 | 2.15 | 71.5% | 0 | - | 54.5% | 39.0% |
| D | CLOSE | 1,347 | 99.9% | 54.0% | 51.3-56.7% | 23.6% | 17.5% | 0.036 | 0.413 | 2.0 | 4.01 | 3.28 | 65.6% | 0 | - | 54.0% | 37.8% |
| E | NOON | 1,347 | 100.0% | 51.7% | 49.1-54.4% | 15.9% | 16.2% | 0.014 | -0.030 | 3.0 | 2.08 | 1.97 | 74.7% | 0 | - | 51.7% | 32.3% |
| E | 13:00 | 1,347 | 100.0% | 52.9% | 50.3-55.6% | 16.6% | 15.3% | 0.026 | 0.075 | 3.0 | 2.44 | 2.28 | 73.1% | 0 | - | 52.9% | 34.0% |
| E | CLOSE | 1,347 | 100.0% | 52.3% | 49.6-54.9% | 21.1% | 18.1% | 0.019 | 0.175 | 3.0 | 3.88 | 3.31 | 65.8% | 0 | - | 52.3% | 35.6% |
| F | NOON | 1,347 | 99.9% | 50.1% | 47.4-52.8% | 16.8% | 16.2% | -0.0008 | -0.101 | 5.0 | 1.99 | 1.81 | 75.5% | 0 | - | 50.1% | 33.0% |
| F | 13:00 | 1,347 | 99.9% | 52.1% | 49.5-54.8% | 16.7% | 15.5% | 0.017 | -0.026 | 5.0 | 2.33 | 2.07 | 74.1% | 0 | - | 52.1% | 33.9% |
| F | CLOSE | 1,347 | 99.9% | 52.0% | 49.3-54.6% | 19.9% | 18.5% | 0.015 | 0.057 | 5.0 | 3.69 | 3.19 | 66.5% | 0 | - | 52.0% | 34.4% |
| G | NOON | 1,347 | 99.9% | 53.8% | 51.1-56.4% | 20.3% | 15.4% | 0.030 | 0.152 | 0.0 | 2.46 | 2.04 | 73.5% | 0 | - | 53.8% | 37.3% |
| G | 13:00 | 1,347 | 99.9% | 55.4% | 52.7-58.0% | 19.0% | 14.6% | 0.047 | 0.261 | 0.0 | 2.80 | 2.26 | 72.5% | 0 | - | 55.4% | 37.1% |
| G | CLOSE | 1,347 | 99.9% | 54.6% | 51.9-57.2% | 24.1% | 18.8% | 0.041 | 0.458 | 0.0 | 4.02 | 3.24 | 65.3% | 0 | - | 54.6% | 37.0% |
| H | NOON | 1,347 | 99.9% | 53.8% | 51.1-56.4% | 20.3% | 15.4% | 0.030 | 0.170 | 0.0 | 2.46 | 2.04 | 73.5% | 370 | 48.4% | 65.2% | 37.3% |
| H | 13:00 | 1,347 | 99.9% | 55.4% | 52.7-58.0% | 19.0% | 14.6% | 0.047 | 0.325 | 0.0 | 2.80 | 2.26 | 72.5% | 428 | 48.8% | 67.4% | 37.1% |
| H | CLOSE | 1,347 | 99.9% | 54.6% | 51.9-57.2% | 24.1% | 18.8% | 0.041 | 0.934 | 0.0 | 4.02 | 3.24 | 65.3% | 622 | 54.2% | 71.6% | 37.0% |
| HC | NOON | 1,347 | 99.9% | 53.8% | 51.1-56.4% | 20.3% | 15.4% | 0.030 | 0.170 | 0.0 | 2.46 | 2.04 | 73.5% | 370 | 48.4% | 65.2% | 37.3% |
| HC | 13:00 | 1,347 | 99.9% | 55.4% | 52.7-58.0% | 19.0% | 14.6% | 0.047 | 0.325 | 0.0 | 2.80 | 2.26 | 72.5% | 428 | 48.8% | 67.4% | 37.1% |
| HC | CLOSE | 1,347 | 99.9% | 54.6% | 51.9-57.2% | 24.1% | 18.8% | 0.041 | 0.742 | 0.0 | 4.02 | 3.24 | 65.3% | 432 | 53.5% | 65.1% | 37.0% |
| I | NOON | 1,347 | 99.4% | 54.6% | 51.9-57.2% | 20.1% | 14.7% | 0.038 | 0.206 | 0.0 | 2.45 | 1.97 | 74.9% | 351 | 47.6% | 65.3% | 37.6% |
| I | 13:00 | 1,347 | 99.4% | 55.3% | 52.6-57.9% | 19.1% | 14.3% | 0.047 | 0.371 | 0.0 | 2.75 | 2.22 | 73.5% | 409 | 50.6% | 67.7% | 37.5% |
| I | CLOSE | 1,347 | 99.4% | 55.3% | 52.6-57.9% | 24.3% | 18.8% | 0.048 | 0.984 | 0.0 | 4.19 | 3.16 | 66.1% | 603 | 54.6% | 72.1% | 37.1% |
| ORB30 | NOON | 1,347 | 75.3% | 48.0% | 45.0-51.1% | 11.8% | 15.8% | -0.021 | -0.090 | 9.0 | 1.54 | 1.61 | 82.5% | 0 | - | 48.0% | 30.3% |
| ORB30 | 13:00 | 1,347 | 75.3% | 48.9% | 45.9-52.0% | 13.8% | 14.7% | -0.012 | -0.060 | 9.0 | 1.95 | 2.01 | 78.4% | 0 | - | 48.9% | 33.1% |
| ORB30 | CLOSE | 1,347 | 75.3% | 53.2% | 50.1-56.2% | 19.6% | 17.2% | 0.030 | 0.181 | 9.0 | 3.43 | 3.07 | 73.0% | 0 | - | 53.2% | 34.0% |
| MAJORITY | NOON | 1,347 | 100.0% | 58.6% | 55.9-61.2% | 27.0% | 16.9% | -0.000 | 0.000 | -1.0 | 3.46 | 1.98 | 58.6% | 0 | - | 58.6% | 33.3% |
| MAJORITY | 13:00 | 1,347 | 100.0% | 58.4% | 55.7-61.0% | 25.7% | 17.3% | 0.000 | 0.000 | -1.0 | 3.75 | 2.19 | 58.4% | 0 | - | 58.4% | 33.3% |
| MAJORITY | CLOSE | 1,347 | 100.0% | 55.4% | 52.7-58.0% | 26.3% | 18.6% | -0.000 | 0.000 | -1.0 | 4.86 | 3.20 | 55.4% | 0 | - | 55.4% | 33.3% |
| ALWAYS_SIDEWAYS | NOON | 1,347 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| ALWAYS_SIDEWAYS | 13:00 | 1,347 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| ALWAYS_SIDEWAYS | CLOSE | 1,347 | 0.0% | - | - | - | - | - | 0.000 | - | - | - | - | - | - | - | 33.3% |
| A* | NOON | 1,347 | 99.9% | 56.0% | 53.3-58.7% | 21.3% | 14.3% | 0.052 | 0.289 | 0.0 | 2.64 | 2.00 | 71.8% | 0 | - | 56.0% | 39.1% |
| A* | 13:00 | 1,347 | 99.9% | 56.3% | 53.6-58.9% | 20.6% | 14.1% | 0.057 | 0.320 | 0.0 | 2.96 | 2.23 | 70.4% | 0 | - | 56.3% | 38.9% |
| A* | CLOSE | 1,347 | 99.9% | 54.6% | 51.9-57.2% | 25.0% | 18.4% | 0.041 | 0.512 | 0.0 | 4.28 | 3.27 | 63.7% | 0 | - | 54.6% | 37.9% |
| C* | NOON | 1,347 | 83.2% | 54.7% | 51.8-57.6% | 21.9% | 14.8% | 0.037 | 0.150 | 1.0 | 2.51 | 2.00 | 76.2% | 0 | - | 54.7% | 39.6% |
| C* | 13:00 | 1,347 | 83.2% | 56.0% | 53.1-58.9% | 19.9% | 14.3% | 0.051 | 0.233 | 1.0 | 2.87 | 2.27 | 74.1% | 0 | - | 56.0% | 38.1% |
| C* | CLOSE | 1,347 | 83.2% | 53.5% | 50.5-56.4% | 24.8% | 18.9% | 0.028 | 0.329 | 1.0 | 4.05 | 3.34 | 67.2% | 0 | - | 53.5% | 37.4% |
| D* | NOON | 1,347 | 99.9% | 53.4% | 50.7-56.1% | 18.6% | 15.9% | 0.025 | 0.097 | 2.0 | 2.33 | 1.92 | 72.8% | 0 | - | 53.4% | 35.4% |
| D* | 13:00 | 1,347 | 99.9% | 54.5% | 51.8-57.1% | 20.3% | 13.8% | 0.038 | 0.245 | 2.0 | 2.70 | 2.15 | 71.5% | 0 | - | 54.5% | 39.0% |
| D* | CLOSE | 1,347 | 99.9% | 54.0% | 51.3-56.7% | 23.6% | 17.5% | 0.036 | 0.413 | 2.0 | 4.01 | 3.28 | 65.6% | 0 | - | 54.0% | 37.8% |
| E* | NOON | 1,347 | 49.2% | 53.8% | 50.0-57.6% | 18.4% | 15.8% | 0.031 | 0.034 | 3.0 | 2.24 | 1.90 | 85.8% | 0 | - | 53.8% | 36.8% |
| E* | 13:00 | 1,347 | 49.2% | 54.1% | 50.3-57.9% | 18.7% | 14.5% | 0.035 | 0.096 | 3.0 | 2.66 | 2.19 | 83.9% | 0 | - | 54.1% | 37.1% |
| E* | CLOSE | 1,347 | 49.2% | 56.1% | 52.3-59.8% | 25.2% | 17.3% | 0.055 | 0.327 | 3.0 | 4.55 | 3.10 | 76.8% | 0 | - | 56.1% | 39.1% |
| F* | NOON | 1,347 | 32.1% | 51.0% | 46.3-55.7% | 20.5% | 17.3% | 0.006 | 0.007 | 5.0 | 2.19 | 1.83 | 90.3% | 0 | - | 51.0% | 36.7% |
| F* | 13:00 | 1,347 | 32.1% | 55.4% | 50.7-60.0% | 20.5% | 16.6% | 0.046 | 0.065 | 5.0 | 2.77 | 2.08 | 88.0% | 0 | - | 55.4% | 37.1% |
| F* | CLOSE | 1,347 | 32.1% | 56.8% | 52.1-61.4% | 24.5% | 16.2% | 0.060 | 0.233 | 5.0 | 4.32 | 2.94 | 82.5% | 0 | - | 56.8% | 37.2% |

## 7. Hypothesis results

### Domain R: Early-session direction: opening windows, first / subsequent candles and opening context

#### EXPLORATORY

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| RF10 | first-candle lower wick (u) -> move from 09:20 to CLOSE | EXPLORATORY | -0.1876 | 0.3318 | -1.1273 | 806 | 0.009 | 0.377 |

#### REJECTED

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| RC01 | second candle closes beyond the first candle's extreme in its direction -> first-candle-oriented move to NOON | REJECTED | -0.3913 | -0.2599 | -0.0702 | 806 | 0.432 | 0.982 |
| RC02 | second candle closes beyond the first candle's extreme in its direction -> first-candle-oriented move to CLOSE | REJECTED | -0.7926 | 0.1231 | 0.0527 | 806 | 0.535 | 0.982 |
| RC03 | second candle closes beyond the first candle's opposite extreme -> first-candle-oriented move to NOON | REJECTED | 0.3020 | 0.1764 | 0.8249 | 806 | 0.124 | 0.982 |
| RC04 | second candle closes beyond the first candle's opposite extreme -> first-candle-oriented move to CLOSE | REJECTED | 0.4488 | -0.8345 | 0.3553 | 806 | 0.371 | 0.982 |
| RC05 | second candle pierces the first candle's extreme but closes back inside (failed breakout) -> first-candle-oriented move to NOON | REJECTED | 0.3918 | -0.0644 | -0.2212 | 806 | 0.743 | 0.982 |
| RC06 | second candle pierces the first candle's extreme but closes back inside (failed breakout) -> first-candle-oriented move to CLOSE | REJECTED | 0.3442 | 0.0575 | -0.7849 | 806 | 0.937 | 0.982 |
| RC07 | log(second-candle range / first-candle range) -> first-candle-oriented move to NOON | REJECTED | -0.2622 | 0.0693 | -0.3028 | 806 | 0.215 | 0.982 |
| RC08 | log(second-candle range / first-candle range) -> first-candle-oriented move to CLOSE | REJECTED | -0.5088 | -0.7448 | -0.1480 | 806 | 0.406 | 0.982 |
| RC09 | second-candle rejection wick against the first candle's direction (u) -> first-candle-oriented move to NOON | REJECTED | -0.1938 | -0.2614 | 0.0827 | 806 | 0.543 | 0.982 |
| RC10 | second-candle rejection wick against the first candle's direction (u) -> first-candle-oriented move to CLOSE | REJECTED | -0.0978 | -0.6251 | 0.2603 | 806 | 0.629 | 0.982 |
| RC11 | number of the first three candles in the first candle's colour -> first-candle-oriented move to NOON | REJECTED | -0.0301 | -0.2644 | 0.0038 | 806 | 0.506 | 0.982 |
| RC12 | number of the first three candles in the first candle's colour -> first-candle-oriented move to CLOSE | REJECTED | 0.3059 | -0.1714 | 0.0230 | 806 | 0.471 | 0.982 |
| RC13 | third candle closes beyond the 10-minute opening range in the first candle's direction -> first-candle-oriented move to NOON | REJECTED | -0.0240 | -0.5704 | 0.5087 | 806 | 0.852 | 0.982 |
| RC14 | third candle closes beyond the 10-minute opening range in the first candle's direction -> first-candle-oriented move to CLOSE | REJECTED | -0.1716 | -0.3323 | 0.6677 | 806 | 0.852 | 0.982 |
| RF01 | first-candle signed body / range -> move from 09:20 to NOON | REJECTED | 0.4509 | 0.0645 | -0.1733 | 806 | 0.715 | 0.982 |
| RF02 | first-candle signed body / range -> move from 09:20 to CLOSE | REJECTED | 0.8591 | 0.5521 | -0.6123 | 806 | 0.900 | 0.982 |
| RF03 | first-candle signed body (u) -> move from 09:20 to NOON | REJECTED | 0.0398 | 0.0572 | 0.0795 | 806 | 0.287 | 0.982 |
| RF04 | first-candle signed body (u) -> move from 09:20 to CLOSE | REJECTED | 0.2254 | 0.1910 | -0.0124 | 806 | 0.530 | 0.982 |
| RF05 | first-candle close location minus 0.5 -> move from 09:20 to NOON | REJECTED | 0.5238 | 0.3322 | -0.4835 | 806 | 0.817 | 0.982 |
| RF06 | first-candle close location minus 0.5 -> move from 09:20 to CLOSE | REJECTED | 0.4624 | 1.6890 | -1.7524 | 806 | 0.982 | 0.982 |
| RF07 | first-candle direction (+1 / -1) -> move from 09:20 to NOON | REJECTED | 0.2996 | -0.0210 | -0.0432 | 806 | 0.596 | 0.982 |
| RF08 | first-candle direction (+1 / -1) -> move from 09:20 to CLOSE | REJECTED | 0.5300 | 0.2443 | -0.2143 | 806 | 0.790 | 0.982 |
| RF09 | first-candle lower wick (u) -> move from 09:20 to NOON | REJECTED | 0.1163 | -0.0793 | -0.7255 | 806 | 0.948 | 0.982 |
| RF11 | first-candle range (u) signed by its direction -> move from 09:20 to NOON | REJECTED | 0.0419 | 0.0300 | 0.0479 | 806 | 0.291 | 0.982 |
| RF12 | first-candle range (u) signed by its direction -> move from 09:20 to CLOSE | REJECTED | 0.1637 | 0.1381 | 0.0067 | 806 | 0.474 | 0.982 |
| RF13 | first-candle upper wick (u) -> move from 09:20 to NOON | REJECTED | 0.2181 | 0.0067 | 0.0247 | 806 | 0.460 | 0.982 |
| RF14 | first-candle upper wick (u) -> move from 09:20 to CLOSE | REJECTED | 1.0832 | -0.1992 | 0.2918 | 806 | 0.245 | 0.982 |
| RF15 | opening gap (u) -> move from 09:20 to NOON | REJECTED | -0.0201 | -0.0370 | 0.0426 | 806 | 0.897 | 0.982 |
| RF16 | opening gap (u) -> move from 09:20 to CLOSE | REJECTED | -0.0823 | -0.0005 | 0.0372 | 806 | 0.712 | 0.982 |
| RW01 | Model A (first 5-minute candle direction): captured movement to NOON | REJECTED | 0.2896 | -0.0254 | -0.0701 | 806 | 0.656 | 0.982 |
| RW02 | Model A (first 5-minute candle direction): lock-decision hit excess to NOON | REJECTED | 0.0519 | -0.0002 | -0.0335 | 806 | 0.973 | 0.982 |
| RW03 | Model A (first 5-minute candle direction): captured movement to 13:00 | REJECTED | 0.3204 | -0.1885 | -0.0580 | 806 | 0.615 | 0.982 |
| RW04 | Model A (first 5-minute candle direction): lock-decision hit excess to 13:00 | REJECTED | 0.0567 | -0.0039 | -0.0281 | 806 | 0.941 | 0.982 |
| RW05 | Model A (first 5-minute candle direction): captured movement to CLOSE | REJECTED | 0.5123 | 0.2402 | -0.2658 | 806 | 0.846 | 0.982 |
| RW06 | Model A (first 5-minute candle direction): lock-decision hit excess to CLOSE | REJECTED | 0.0406 | 0.0111 | -0.0223 | 806 | 0.899 | 0.982 |
| RW07 | Model C (first 10 minutes direction): captured movement to NOON | REJECTED | 0.1276 | -0.1539 | -0.1268 | 806 | 0.775 | 0.982 |
| RW08 | Model C (first 10 minutes direction): lock-decision hit excess to NOON | REJECTED | 0.0286 | -0.0063 | -0.0130 | 806 | 0.785 | 0.982 |
| RW09 | Model C (first 10 minutes direction): captured movement to 13:00 | REJECTED | 0.2052 | -0.2721 | -0.0376 | 806 | 0.581 | 0.982 |
| RW10 | Model C (first 10 minutes direction): lock-decision hit excess to 13:00 | REJECTED | 0.0338 | -0.0171 | -0.0131 | 806 | 0.778 | 0.982 |
| RW11 | Model C (first 10 minutes direction): captured movement to CLOSE | REJECTED | 0.2280 | 0.0202 | -0.1750 | 806 | 0.760 | 0.982 |
| RW12 | Model C (first 10 minutes direction): lock-decision hit excess to CLOSE | REJECTED | 0.0157 | 0.0054 | 0.0007 | 806 | 0.484 | 0.982 |
| RW13 | Model D (first 15 minutes direction): captured movement to NOON | REJECTED | 0.0972 | -0.0181 | -0.1329 | 805 | 0.802 | 0.982 |
| RW14 | Model D (first 15 minutes direction): lock-decision hit excess to NOON | REJECTED | 0.0253 | 0.0020 | -0.0061 | 805 | 0.639 | 0.982 |
| RW15 | Model D (first 15 minutes direction): captured movement to 13:00 | REJECTED | 0.2448 | -0.1671 | -0.0482 | 805 | 0.608 | 0.982 |
| RW16 | Model D (first 15 minutes direction): lock-decision hit excess to 13:00 | REJECTED | 0.0376 | 0.0043 | 0.0103 | 805 | 0.285 | 0.982 |
| RW17 | Model D (first 15 minutes direction): captured movement to CLOSE | REJECTED | 0.4131 | -8.03e-06 | -0.1580 | 805 | 0.738 | 0.982 |
| RW18 | Model D (first 15 minutes direction): lock-decision hit excess to CLOSE | REJECTED | 0.0359 | 0.0024 | -0.0039 | 805 | 0.587 | 0.982 |
| RW19 | Model E (first 20 minutes direction): captured movement to NOON | REJECTED | -0.0299 | -0.1208 | -0.1087 | 806 | 0.770 | 0.982 |
| RW20 | Model E (first 20 minutes direction): lock-decision hit excess to NOON | REJECTED | 0.0137 | -0.0088 | -0.0169 | 806 | 0.849 | 0.982 |
| RW21 | Model E (first 20 minutes direction): captured movement to 13:00 | REJECTED | 0.0747 | -0.2503 | -0.0830 | 806 | 0.692 | 0.982 |
| RW22 | Model E (first 20 minutes direction): lock-decision hit excess to 13:00 | REJECTED | 0.0259 | -0.0069 | -0.0005 | 806 | 0.511 | 0.982 |
| RW23 | Model E (first 20 minutes direction): captured movement to CLOSE | REJECTED | 0.1751 | 0.1078 | -0.0992 | 806 | 0.670 | 0.982 |
| RW24 | Model E (first 20 minutes direction): lock-decision hit excess to CLOSE | REJECTED | 0.0193 | 0.0018 | -0.0030 | 806 | 0.578 | 0.982 |
| RW25 | Model F (first 30 minutes direction): captured movement to NOON | REJECTED | -0.1007 | -0.0715 | -0.0360 | 805 | 0.602 | 0.982 |
| RW26 | Model F (first 30 minutes direction): lock-decision hit excess to NOON | REJECTED | -0.0008 | -0.0064 | 0.0070 | 805 | 0.345 | 0.982 |
| RW27 | Model F (first 30 minutes direction): captured movement to 13:00 | REJECTED | -0.0262 | -0.0764 | 0.0010 | 805 | 0.498 | 0.982 |
| RW28 | Model F (first 30 minutes direction): lock-decision hit excess to 13:00 | REJECTED | 0.0169 | -0.0145 | 0.0152 | 805 | 0.189 | 0.982 |
| RW29 | Model F (first 30 minutes direction): captured movement to CLOSE | REJECTED | 0.0573 | 0.5029 | 0.1039 | 805 | 0.328 | 0.982 |
| RW30 | Model F (first 30 minutes direction): lock-decision hit excess to CLOSE | REJECTED | 0.0154 | 0.0465 | 0.0202 | 805 | 0.122 | 0.982 |
| RX01 | Context: gap of at least 0.25% in the 15-minute direction -> 15-minute-direction move to NOON | REJECTED | 0.3912 | -0.3482 | 0.7496 | 805 | 0.060 | 0.887 |
| RX02 | Context: gap of at least 0.25% in the 15-minute direction -> 15-minute-direction move to CLOSE | REJECTED | 0.8069 | -0.0664 | 0.5766 | 805 | 0.207 | 0.982 |
| RX03 | Context: gap of at least 0.25% against the 15-minute direction -> 15-minute-direction move to NOON | REJECTED | -0.0791 | 0.2629 | 0.0874 | 805 | 0.602 | 0.982 |
| RX04 | Context: gap of at least 0.25% against the 15-minute direction -> 15-minute-direction move to CLOSE | REJECTED | 0.1189 | -0.3284 | -0.2718 | 805 | 0.709 | 0.982 |
| RX05 | Context: high volatility regime (M3.3 20-day rank > 2/3) -> 15-minute-direction move to NOON | REJECTED | -0.5146 | -0.1903 | -0.5578 | 805 | 0.074 | 0.901 |
| RX06 | Context: high volatility regime (M3.3 20-day rank > 2/3) -> 15-minute-direction move to CLOSE | REJECTED | -0.4367 | -0.0383 | -0.7457 | 805 | 0.108 | 0.982 |
| RX07 | Context: first-candle range above the discovery median (u) -> 15-minute-direction move to NOON | REJECTED | 0.2797 | 0.0925 | -0.4099 | 805 | 0.905 | 0.982 |
| RX08 | Context: first-candle range above the discovery median (u) -> 15-minute-direction move to CLOSE | REJECTED | 0.4161 | 0.7903 | -0.9034 | 805 | 0.968 | 0.982 |
| RX09 | Context: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction -> 15-minute-direction move to NOON | REJECTED | 0.4431 | -0.4877 | -0.3620 | 805 | 0.794 | 0.982 |
| RX10 | Context: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction -> 15-minute-direction move to CLOSE | REJECTED | 0.4072 | -0.7728 | -0.0339 | 805 | 0.519 | 0.982 |
| RX11 | Context: previous session closed in its half on the 15-minute direction side -> 15-minute-direction move to NOON | REJECTED | -0.1706 | 0.0400 | 0.5769 | 805 | 0.963 | 0.982 |
| RX12 | Context: previous session closed in its half on the 15-minute direction side -> 15-minute-direction move to CLOSE | REJECTED | -0.7256 | -0.8294 | -0.0336 | 805 | 0.474 | 0.982 |
| RX13 | Context: previous session closed in the 15-minute direction -> 15-minute-direction move to NOON | REJECTED | -0.2847 | -0.2671 | 0.4730 | 805 | 0.924 | 0.982 |
| RX14 | Context: previous session closed in the 15-minute direction -> 15-minute-direction move to CLOSE | REJECTED | -0.5205 | -0.5077 | -0.0111 | 805 | 0.491 | 0.982 |
| RX15 | Context: previous-session range in the top third of the trailing 250 sessions -> 15-minute-direction move to NOON | REJECTED | -0.2313 | -0.6092 | 0.0793 | 805 | 0.591 | 0.982 |
| RX16 | Context: previous-session range in the top third of the trailing 250 sessions -> 15-minute-direction move to CLOSE | REJECTED | -0.3131 | -0.4850 | 0.2888 | 805 | 0.699 | 0.982 |

### Domain S: Dynamic directional bias engine, one-reversal policies and model comparisons

#### PROMISING

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| SM36 | Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to CLOSE | PROMISING | 0.0304 | 0.0514 | 0.0493 | 658 | 0.003 | 0.377 |

#### EXPLORATORY

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| SM04 | Model B (first candle plus second-candle confirmation): lock-decision hit excess to 13:00 | EXPLORATORY | 0.0297 | -0.0471 | 0.0105 | 273 | 0.351 | 0.982 |
| SM06 | Model B (first candle plus second-candle confirmation): lock-decision hit excess to CLOSE | EXPLORATORY | 0.0145 | 0.0159 | 0.0321 | 273 | 0.133 | 0.982 |
| SM17 | Model H (dynamic confirmation with one reversal (any time)): captured movement to CLOSE | EXPLORATORY | 0.9352 | -0.2206 | 0.3713 | 806 | 0.045 | 0.756 |
| SM32 | Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to NOON | EXPLORATORY | -0.0211 | -0.0352 | 0.0311 | 658 | 0.034 | 0.643 |
| SR03 | Model H: the revised direction after a reversal is right by CLOSE | EXPLORATORY | 0.5156 | -0.5956 | 0.6633 | 428 | 0.010 | 0.377 |
| SR06 | Model HC: the revised direction after a reversal is right by CLOSE | EXPLORATORY | 0.4423 | -0.6883 | 0.7084 | 362 | 0.015 | 0.393 |
| SX09 | Model H captures more than model G by CLOSE | EXPLORATORY | 0.4762 | -0.6605 | 0.7045 | 806 | 0.011 | 0.377 |
| SX12 | Model HC captures more than model G by CLOSE | EXPLORATORY | 0.2837 | -0.5750 | 0.6363 | 806 | 0.019 | 0.415 |

#### REJECTED

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| SM01 | Model B (first candle plus second-candle confirmation): captured movement to NOON | REJECTED | -0.1282 | -0.2045 | -0.2773 | 273 | 0.807 | 0.982 |
| SM02 | Model B (first candle plus second-candle confirmation): lock-decision hit excess to NOON | REJECTED | 0.0009 | -0.0230 | -0.0003 | 273 | 0.504 | 0.982 |
| SM03 | Model B (first candle plus second-candle confirmation): captured movement to 13:00 | REJECTED | 0.0150 | -0.3487 | -0.1177 | 273 | 0.630 | 0.982 |
| SM05 | Model B (first candle plus second-candle confirmation): captured movement to CLOSE | REJECTED | -0.2562 | 0.3459 | -0.2183 | 273 | 0.666 | 0.982 |
| SM07 | Model G (dynamic confirmation with early lock (no reversal)): captured movement to NOON | REJECTED | 0.1520 | 0.0146 | -0.1648 | 806 | 0.826 | 0.982 |
| SM08 | Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to NOON | REJECTED | 0.0298 | 0.0062 | -0.0347 | 806 | 0.976 | 0.982 |
| SM09 | Model G (dynamic confirmation with early lock (no reversal)): captured movement to 13:00 | REJECTED | 0.2611 | -0.1165 | -0.0755 | 806 | 0.647 | 0.982 |
| SM10 | Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to 13:00 | REJECTED | 0.0474 | 0.0045 | -0.0110 | 806 | 0.730 | 0.982 |
| SM11 | Model G (dynamic confirmation with early lock (no reversal)): captured movement to CLOSE | REJECTED | 0.4587 | 0.4400 | -0.3332 | 806 | 0.902 | 0.982 |
| SM12 | Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to CLOSE | REJECTED | 0.0409 | 0.0178 | -0.0090 | 806 | 0.695 | 0.982 |
| SM13 | Model H (dynamic confirmation with one reversal (any time)): captured movement to NOON | REJECTED | 0.1701 | -0.2395 | -0.0991 | 806 | 0.728 | 0.982 |
| SM14 | Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to NOON | REJECTED | 0.0298 | 0.0062 | -0.0347 | 806 | 0.976 | 0.982 |
| SM15 | Model H (dynamic confirmation with one reversal (any time)): captured movement to 13:00 | REJECTED | 0.3251 | -0.1855 | 0.0324 | 806 | 0.429 | 0.982 |
| SM16 | Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to 13:00 | REJECTED | 0.0474 | 0.0045 | -0.0110 | 806 | 0.730 | 0.982 |
| SM18 | Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to CLOSE | REJECTED | 0.0409 | 0.0178 | -0.0090 | 806 | 0.695 | 0.982 |
| SM19 | Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to NOON | REJECTED | 0.1701 | -0.2395 | -0.0991 | 806 | 0.728 | 0.982 |
| SM20 | Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to NOON | REJECTED | 0.0298 | 0.0062 | -0.0347 | 806 | 0.976 | 0.982 |
| SM21 | Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to 13:00 | REJECTED | 0.3251 | -0.1855 | 0.0324 | 806 | 0.429 | 0.982 |
| SM22 | Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to 13:00 | REJECTED | 0.0474 | 0.0045 | -0.0110 | 806 | 0.730 | 0.982 |
| SM23 | Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to CLOSE | REJECTED | 0.7426 | -0.1351 | 0.3031 | 806 | 0.090 | 0.918 |
| SM24 | Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to CLOSE | REJECTED | 0.0409 | 0.0178 | -0.0090 | 806 | 0.695 | 0.982 |
| SM25 | Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to NOON | REJECTED | 0.2069 | -0.2257 | -0.0235 | 804 | 0.557 | 0.982 |
| SM26 | Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to NOON | REJECTED | 0.0382 | 0.0130 | -0.0196 | 804 | 0.868 | 0.982 |
| SM27 | Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to 13:00 | REJECTED | 0.3733 | -0.1761 | 0.1046 | 804 | 0.283 | 0.982 |
| SM28 | Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to 13:00 | REJECTED | 0.0468 | 0.0021 | -0.0046 | 804 | 0.599 | 0.982 |
| SM29 | Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to CLOSE | REJECTED | 0.9893 | -0.1827 | 0.3381 | 804 | 0.069 | 0.901 |
| SM30 | Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to CLOSE | REJECTED | 0.0476 | 0.0097 | -0.0075 | 804 | 0.661 | 0.982 |
| SM31 | Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to NOON | REJECTED | -0.1192 | -0.1146 | -0.0595 | 658 | 0.663 | 0.982 |
| SM33 | Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to 13:00 | REJECTED | -0.0803 | 0.0166 | 0.1580 | 658 | 0.155 | 0.982 |
| SM34 | Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to 13:00 | REJECTED | -0.0118 | -0.0132 | 0.0087 | 658 | 0.317 | 0.982 |
| SM35 | Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to CLOSE | REJECTED | 0.2401 | 0.5644 | 0.2035 | 658 | 0.164 | 0.982 |
| SR01 | Model H: the revised direction after a reversal is right by NOON | REJECTED | 0.0330 | -0.3674 | 0.0822 | 322 | 0.353 | 0.982 |
| SR02 | Model H: the revised direction after a reversal is right by 13:00 | REJECTED | 0.1006 | -0.0833 | 0.1218 | 357 | 0.296 | 0.982 |
| SR04 | Model HC: the revised direction after a reversal is right by NOON | REJECTED | 0.0330 | -0.3674 | 0.0822 | 322 | 0.353 | 0.982 |
| SR05 | Model HC: the revised direction after a reversal is right by 13:00 | REJECTED | 0.1006 | -0.0833 | 0.1218 | 357 | 0.296 | 0.982 |
| SX01 | Model G captures more than model A by NOON | REJECTED | -0.1375 | 0.0399 | -0.0947 | 806 | 0.764 | 0.982 |
| SX02 | Model G captures more than model A by 13:00 | REJECTED | -0.0593 | 0.0720 | -0.0175 | 806 | 0.552 | 0.982 |
| SX03 | Model G captures more than model A by CLOSE | REJECTED | -0.0535 | 0.1998 | -0.0674 | 806 | 0.653 | 0.982 |
| SX04 | Model G captures more than model F by NOON | REJECTED | 0.2524 | 0.0860 | -0.1288 | 806 | 0.770 | 0.982 |
| SX05 | Model G captures more than model F by 13:00 | REJECTED | 0.2871 | -0.0401 | -0.0764 | 806 | 0.668 | 0.982 |
| SX06 | Model G captures more than model F by CLOSE | REJECTED | 0.4011 | -0.0629 | -0.4370 | 806 | 0.974 | 0.982 |
| SX07 | Model H captures more than model G by NOON | REJECTED | 0.0181 | -0.2540 | 0.0657 | 806 | 0.353 | 0.982 |
| SX08 | Model H captures more than model G by 13:00 | REJECTED | 0.0639 | -0.0690 | 0.1079 | 806 | 0.299 | 0.982 |
| SX10 | Model HC captures more than model G by NOON | REJECTED | 0.0181 | -0.2540 | 0.0657 | 806 | 0.353 | 0.982 |
| SX11 | Model HC captures more than model G by 13:00 | REJECTED | 0.0639 | -0.0690 | 0.1079 | 806 | 0.299 | 0.982 |
| SX13 | Model I captures more than model H by NOON | REJECTED | 0.0357 | 0.0150 | 0.0756 | 806 | 0.088 | 0.918 |
| SX14 | Model I captures more than model H by 13:00 | REJECTED | 0.0463 | 0.0104 | 0.0719 | 806 | 0.129 | 0.982 |
| SX15 | Model I captures more than model H by CLOSE | REJECTED | 0.0489 | 0.0389 | -0.0340 | 806 | 0.647 | 0.982 |

## 8. First-candle analysis (move measured from the 09:20 close)

Body-size tercile cuts (discovery, u): [0.8711074633, 2.0785028998]; base day labels (open to close): {"DISCOVERY": {"bull": 0.1856, "bear": 0.2628, "sideways": 0.3519, "unclear": 0.1997}, "HOLDOUT": {"bull": 0.2146, "bear": 0.2382, "sideways": 0.3375, "unclear": 0.2097}}.

| First candle | Split | Period | n | NOON same-dir / adj u | 13:00 same-dir / adj u | CLOSE same-dir / adj u | Day label same dir | Day label opposite |
|---|---|---|---|---|---|---|---|---|
| BULL | ALL=ALL | DISCOVERY | 550 | 51.6% / 0.359 | 53.4% / 0.395 | 52.0% / 0.632 | 30.2% | 11.8% |
| BULL | ALL=ALL | HOLDOUT | 337 | 47.5% / 0.121 | 48.1% / 0.137 | 48.7% / 0.100 | 31.2% | 18.1% |
| BULL | SIZE=SMALL | DISCOVERY | 220 | 49.1% / 0.292 | 55.0% / 0.290 | 52.3% / 0.633 | 22.3% | 15.0% |
| BULL | SIZE=SMALL | HOLDOUT | 117 | 50.4% / 0.344 | 47.9% / 0.251 | 48.7% / 0.239 | 26.5% | 21.4% |
| BULL | SIZE=MEDIUM | DISCOVERY | 186 | 51.6% / 0.349 | 48.9% / 0.486 | 53.2% / 0.448 | 32.3% | 9.1% |
| BULL | SIZE=MEDIUM | HOLDOUT | 122 | 45.9% / -0.036 | 47.5% / -0.062 | 47.5% / -0.063 | 28.7% | 17.2% |
| BULL | SIZE=LARGE | DISCOVERY | 144 | 55.6% / 0.476 | 56.9% / 0.438 | 50.0% / 0.867 | 39.6% | 10.4% |
| BULL | SIZE=LARGE | HOLDOUT | 98 | 45.9% / 0.050 | 49.0% / 0.249 | 50.0% / 0.136 | 39.8% | 15.3% |
| BULL | CLOSE_LOCATION=CLOSE_HIGH | DISCOVERY | 373 | 52.8% / 0.382 | 53.9% / 0.468 | 50.9% / 0.574 | 31.1% | 11.3% |
| BULL | CLOSE_LOCATION=CLOSE_HIGH | HOLDOUT | 217 | 45.2% / 0.138 | 48.9% / 0.093 | 47.5% / -0.111 | 30.4% | 17.5% |
| BULL | CLOSE_LOCATION=CLOSE_MID | DISCOVERY | 156 | 48.7% / 0.249 | 51.9% / 0.165 | 53.2% / 0.445 | 26.3% | 13.5% |
| BULL | CLOSE_LOCATION=CLOSE_MID | HOLDOUT | 98 | 53.1% / 0.348 | 48.0% / 0.520 | 52.0% / 0.693 | 32.6% | 19.4% |
| BULL | CLOSE_LOCATION=CLOSE_LOW | DISCOVERY | 21 | 52.4% / 0.770 | 57.1% / 0.817 | 61.9% / 3.042 | 42.9% | 9.5% |
| BULL | CLOSE_LOCATION=CLOSE_LOW | HOLDOUT | 22 | 45.5% / -1.065 | 40.9% / -1.135 | 45.5% / -0.467 | 31.8% | 18.2% |
| BEAR | ALL=ALL | DISCOVERY | 796 | 59.1% / 0.241 | 58.3% / 0.269 | 56.4% / 0.430 | 36.2% | 10.5% |
| BEAR | ALL=ALL | HOLDOUT | 469 | 47.3% / -0.207 | 47.5% / -0.198 | 48.0% / -0.528 | 27.9% | 14.5% |
| BEAR | SIZE=SMALL | DISCOVERY | 228 | 60.1% / 0.189 | 56.6% / 0.153 | 50.4% / 0.072 | 21.5% | 14.5% |
| BEAR | SIZE=SMALL | HOLDOUT | 143 | 48.2% / -0.065 | 48.9% / -0.009 | 53.1% / 0.306 | 22.4% | 13.3% |
| BEAR | SIZE=MEDIUM | DISCOVERY | 263 | 55.9% / 0.172 | 57.4% / 0.100 | 57.4% / 0.480 | 33.5% | 9.1% |
| BEAR | SIZE=MEDIUM | HOLDOUT | 164 | 47.6% / -0.441 | 46.9% / -0.506 | 44.5% / -0.848 | 25.6% | 16.5% |
| BEAR | SIZE=LARGE | DISCOVERY | 305 | 61.0% / 0.340 | 60.3% / 0.501 | 60.0% / 0.653 | 49.5% | 8.8% |
| BEAR | SIZE=LARGE | HOLDOUT | 162 | 46.3% / -0.096 | 46.9% / -0.053 | 46.9% / -0.943 | 35.2% | 13.6% |
| BEAR | CLOSE_LOCATION=CLOSE_HIGH | DISCOVERY | 56 | 62.5% / 0.461 | 53.6% / 0.432 | 55.4% / 1.452 | 28.6% | 10.7% |
| BEAR | CLOSE_LOCATION=CLOSE_HIGH | HOLDOUT | 26 | 50.0% / -0.078 | 57.7% / 0.112 | 57.7% / 0.892 | 23.1% | 15.4% |
| BEAR | CLOSE_LOCATION=CLOSE_MID | DISCOVERY | 267 | 57.7% / 0.584 | 61.1% / 0.662 | 58.1% / 1.057 | 31.5% | 7.5% |
| BEAR | CLOSE_LOCATION=CLOSE_MID | HOLDOUT | 163 | 51.5% / 0.007 | 49.7% / -0.097 | 49.7% / -0.146 | 27.0% | 14.1% |
| BEAR | CLOSE_LOCATION=CLOSE_LOW | DISCOVERY | 473 | 59.4% / 0.022 | 57.3% / 0.027 | 55.6% / -0.045 | 39.8% | 12.3% |
| BEAR | CLOSE_LOCATION=CLOSE_LOW | HOLDOUT | 280 | 44.6% / -0.344 | 45.4% / -0.285 | 46.1% / -0.883 | 28.9% | 14.6% |

## 9. First + second candle combinations (move measured from the 09:25 close)

| First | Second | Gap | Period | n | NOON continuation / adj u | CLOSE continuation / adj u |
|---|---|---|---|---|---|---|
| BULL | CONTINUE | ALL | DISCOVERY | 187 | 46.5% / -0.030 | 49.2% / -0.278 |
| BULL | CONTINUE | ALL | HOLDOUT | 99 | 51.5% / 0.332 | 51.5% / 0.597 |
| BULL | CONTINUE | GAP_WITH | DISCOVERY | 74 | 52.7% / 0.477 | 54.0% / -0.207 |
| BULL | CONTINUE | GAP_WITH | HOLDOUT | 25 | 64.0% / 1.885 | 60.0% / 2.492 |
| BULL | CONTINUE | FLAT | DISCOVERY | 78 | 43.6% / -0.757 | 44.9% / -1.015 |
| BULL | CONTINUE | FLAT | HOLDOUT | 53 | 50.9% / 0.475 | 54.7% / 1.026 |
| BULL | CONTINUE | GAP_AGAINST | DISCOVERY | 35 | 40.0% / 0.517 | 48.6% / 1.214 |
| BULL | CONTINUE | GAP_AGAINST | HOLDOUT | 21 | 38.1% / -1.876 | 33.3% / -2.743 |
| BULL | INSIDE_WITH | ALL | DISCOVERY | 108 | 53.7% / 0.426 | 50.0% / 1.566 |
| BULL | INSIDE_WITH | ALL | HOLDOUT | 80 | 38.8% / -0.423 | 43.8% / -0.803 |
| BULL | INSIDE_WITH | GAP_WITH | DISCOVERY | 50 | 62.0% / 1.077 | 64.0% / 2.355 |
| BULL | INSIDE_WITH | GAP_WITH | HOLDOUT | 15 | 40.0% / -0.328 | 46.7% / -1.476 |
| BULL | INSIDE_WITH | FLAT | DISCOVERY | 43 | 48.8% / -0.176 | 37.2% / 0.445 |
| BULL | INSIDE_WITH | FLAT | HOLDOUT | 45 | 35.6% / -0.539 | 42.2% / -1.029 |
| BULL | INSIDE_WITH | GAP_AGAINST | DISCOVERY | 15 | 40.0% / -0.015 | 40.0% / 2.153 |
| BULL | INSIDE_WITH | GAP_AGAINST | HOLDOUT | 20 | 45.0% / -0.230 | 45.0% / 0.212 |
| BULL | INSIDE_AGAINST | ALL | DISCOVERY | 218 | 51.4% / 0.685 | 52.3% / 0.953 |
| BULL | INSIDE_AGAINST | ALL | HOLDOUT | 138 | 48.5% / 0.164 | 47.1% / 0.286 |
| BULL | INSIDE_AGAINST | GAP_WITH | DISCOVERY | 78 | 52.6% / 0.872 | 52.6% / 0.829 |
| BULL | INSIDE_AGAINST | GAP_WITH | HOLDOUT | 30 | 46.7% / 0.232 | 36.7% / -0.445 |
| BULL | INSIDE_AGAINST | FLAT | DISCOVERY | 105 | 50.5% / 0.377 | 53.3% / 0.813 |
| BULL | INSIDE_AGAINST | FLAT | HOLDOUT | 81 | 50.6% / 0.243 | 49.4% / 0.241 |
| BULL | INSIDE_AGAINST | GAP_AGAINST | DISCOVERY | 35 | 51.4% / 1.190 | 48.6% / 1.648 |
| BULL | INSIDE_AGAINST | GAP_AGAINST | HOLDOUT | 27 | 44.4% / -0.147 | 51.8% / 1.232 |
| BULL | FAIL | ALL | DISCOVERY | 37 | 51.3% / -0.229 | 48.6% / 0.168 |
| BULL | FAIL | ALL | HOLDOUT | 20 | 55.0% / 0.956 | 35.0% / -0.022 |
| BULL | FAIL | GAP_WITH | DISCOVERY | 11 | 63.6% / -0.291 | 45.5% / -0.458 |
| BULL | FAIL | GAP_WITH | HOLDOUT | 3 | 0.0% / -5.729 | 33.3% / 1.610 |
| BULL | FAIL | FLAT | DISCOVERY | 21 | 42.9% / -0.374 | 52.4% / 0.184 |
| BULL | FAIL | FLAT | HOLDOUT | 13 | 69.2% / 2.828 | 30.8% / -0.387 |
| BULL | FAIL | GAP_AGAINST | DISCOVERY | 5 | 60.0% / 0.516 | 40.0% / 1.478 |
| BULL | FAIL | GAP_AGAINST | HOLDOUT | 4 | 50.0% / -0.117 | 50.0% / -0.060 |
| BEAR | CONTINUE | ALL | DISCOVERY | 190 | 59.5% / -0.004 | 56.8% / 0.109 |
| BEAR | CONTINUE | ALL | HOLDOUT | 113 | 47.8% / -0.615 | 49.6% / -1.043 |
| BEAR | CONTINUE | GAP_WITH | DISCOVERY | 18 | 55.6% / -1.220 | 50.0% / -2.201 |
| BEAR | CONTINUE | GAP_WITH | HOLDOUT | 15 | 46.7% / 0.082 | 60.0% / 0.157 |
| BEAR | CONTINUE | FLAT | DISCOVERY | 86 | 61.6% / 0.304 | 60.5% / 0.814 |
| BEAR | CONTINUE | FLAT | HOLDOUT | 59 | 50.8% / -0.705 | 47.5% / -1.987 |
| BEAR | CONTINUE | GAP_AGAINST | DISCOVERY | 86 | 58.1% / -0.056 | 54.6% / -0.112 |
| BEAR | CONTINUE | GAP_AGAINST | HOLDOUT | 39 | 43.6% / -0.745 | 48.7% / -0.078 |
| BEAR | INSIDE_WITH | ALL | DISCOVERY | 191 | 58.1% / 0.594 | 60.2% / 1.306 |
| BEAR | INSIDE_WITH | ALL | HOLDOUT | 123 | 53.7% / 0.314 | 54.5% / 0.131 |
| BEAR | INSIDE_WITH | GAP_WITH | DISCOVERY | 23 | 56.5% / 1.236 | 65.2% / 2.609 |
| BEAR | INSIDE_WITH | GAP_WITH | HOLDOUT | 11 | 54.5% / 1.074 | 45.5% / 1.703 |
| BEAR | INSIDE_WITH | FLAT | DISCOVERY | 94 | 63.8% / 0.994 | 60.6% / 0.814 |
| BEAR | INSIDE_WITH | FLAT | HOLDOUT | 66 | 53.0% / 0.171 | 60.6% / 0.328 |
| BEAR | INSIDE_WITH | GAP_AGAINST | DISCOVERY | 74 | 51.3% / -0.113 | 58.1% / 1.528 |
| BEAR | INSIDE_WITH | GAP_AGAINST | HOLDOUT | 46 | 54.4% / 0.338 | 47.8% / -0.526 |
| BEAR | INSIDE_AGAINST | ALL | DISCOVERY | 351 | 60.4% / -0.002 | 54.4% / -0.085 |
| BEAR | INSIDE_AGAINST | ALL | HOLDOUT | 192 | 46.9% / -0.663 | 44.3% / -0.980 |
| BEAR | INSIDE_AGAINST | GAP_WITH | DISCOVERY | 46 | 67.4% / 0.184 | 65.2% / 1.540 |
| BEAR | INSIDE_AGAINST | GAP_WITH | HOLDOUT | 15 | 33.3% / -2.540 | 33.3% / -3.145 |
| BEAR | INSIDE_AGAINST | FLAT | DISCOVERY | 171 | 59.1% / -0.084 | 53.8% / 0.104 |
| BEAR | INSIDE_AGAINST | FLAT | HOLDOUT | 101 | 44.5% / -0.790 | 43.6% / -0.810 |
| BEAR | INSIDE_AGAINST | GAP_AGAINST | DISCOVERY | 134 | 59.7% / 0.037 | 51.5% / -0.885 |
| BEAR | INSIDE_AGAINST | GAP_AGAINST | HOLDOUT | 76 | 52.6% / -0.124 | 47.4% / -0.780 |
| BEAR | FAIL | ALL | DISCOVERY | 64 | 68.8% / 0.992 | 59.4% / 1.328 |
| BEAR | FAIL | ALL | HOLDOUT | 41 | 46.3% / 0.489 | 39.0% / 0.029 |
| BEAR | FAIL | GAP_WITH | DISCOVERY | 8 | 87.5% / 0.469 | 62.5% / 0.226 |
| BEAR | FAIL | GAP_WITH | HOLDOUT | 7 | 57.1% / 0.067 | 42.9% / -1.452 |
| BEAR | FAIL | FLAT | DISCOVERY | 36 | 63.9% / 0.719 | 61.1% / 1.550 |
| BEAR | FAIL | FLAT | HOLDOUT | 22 | 50.0% / 1.272 | 45.5% / 1.732 |
| BEAR | FAIL | GAP_AGAINST | DISCOVERY | 20 | 70.0% / 1.692 | 55.0% / 1.368 |
| BEAR | FAIL | GAP_AGAINST | HOLDOUT | 12 | 33.3% / -0.701 | 25.0% / -2.231 |

## 10. Opening context (model D, 15-minute direction; committed sessions)

| Context | Period | Horizon | With context: n acc (CI) | Without: n acc (CI) |
|---|---|---|---|---|
| CTX_GAP_ALIGNED | DISCOVERY | NOON | 311: 56.3% (50.7-61.7%) | 1,035: 52.6% (49.5-55.6%) |
| CTX_GAP_ALIGNED | DISCOVERY | CLOSE | 311: 58.5% (53.0-63.9%) | 1,035: 52.7% (49.6-55.7%) |
| CTX_GAP_ALIGNED | HOLDOUT | NOON | 132: 55.3% (46.8-63.5%) | 673: 49.0% (45.3-52.8%) |
| CTX_GAP_ALIGNED | HOLDOUT | CLOSE | 132: 53.8% (45.3-62.1%) | 673: 49.2% (45.4-52.9%) |
| CTX_GAP_OPPOSED | DISCOVERY | NOON | 401: 51.6% (46.7-56.5%) | 945: 54.2% (51.0-57.3%) |
| CTX_GAP_OPPOSED | DISCOVERY | CLOSE | 401: 54.4% (49.5-59.2%) | 945: 53.9% (50.7-57.0%) |
| CTX_GAP_OPPOSED | HOLDOUT | NOON | 233: 50.2% (43.8-56.6%) | 572: 50.0% (45.9-54.1%) |
| CTX_GAP_OPPOSED | HOLDOUT | CLOSE | 233: 46.8% (40.5-53.2%) | 572: 51.2% (47.1-55.3%) |
| CTX_PREV_DIR_ALIGNED | DISCOVERY | NOON | 710: 53.9% (50.3-57.6%) | 636: 52.8% (48.9-56.7%) |
| CTX_PREV_DIR_ALIGNED | DISCOVERY | CLOSE | 710: 53.2% (49.6-56.9%) | 636: 54.9% (51.0-58.7%) |
| CTX_PREV_DIR_ALIGNED | HOLDOUT | NOON | 382: 52.1% (47.1-57.1%) | 423: 48.2% (43.5-53.0%) |
| CTX_PREV_DIR_ALIGNED | HOLDOUT | CLOSE | 382: 49.2% (44.2-54.2%) | 423: 50.6% (45.8-55.3%) |
| CTX_OPEN_OUTSIDE_ALIGNED | DISCOVERY | NOON | 248: 56.0% (49.8-62.1%) | 1,098: 52.8% (49.9-55.8%) |
| CTX_OPEN_OUTSIDE_ALIGNED | DISCOVERY | CLOSE | 248: 55.6% (49.4-61.7%) | 1,098: 53.6% (50.7-56.6%) |
| CTX_OPEN_OUTSIDE_ALIGNED | HOLDOUT | NOON | 124: 47.6% (39.0-56.3%) | 681: 50.5% (46.8-54.3%) |
| CTX_OPEN_OUTSIDE_ALIGNED | HOLDOUT | CLOSE | 124: 50.8% (42.1-59.5%) | 681: 49.8% (46.0-53.5%) |
| CTX_HIGH_VOL | DISCOVERY | NOON | 386: 49.7% (44.8-54.7%) | 960: 54.9% (51.7-58.0%) |
| CTX_HIGH_VOL | DISCOVERY | CLOSE | 386: 53.1% (48.1-58.0%) | 960: 54.4% (51.2-57.5%) |
| CTX_HIGH_VOL | HOLDOUT | NOON | 236: 44.9% (38.7-51.3%) | 569: 52.2% (48.1-56.3%) |
| CTX_HIGH_VOL | HOLDOUT | CLOSE | 236: 46.6% (40.4-53.0%) | 569: 51.3% (47.2-55.4%) |
| CTX_LARGE_FIRST_CANDLE | DISCOVERY | NOON | 674: 56.2% (52.5-59.9%) | 672: 50.6% (46.8-54.4%) |
| CTX_LARGE_FIRST_CANDLE | DISCOVERY | CLOSE | 674: 56.1% (52.3-59.8%) | 672: 51.9% (48.2-55.7%) |
| CTX_LARGE_FIRST_CANDLE | HOLDOUT | NOON | 528: 47.7% (43.5-52.0%) | 277: 54.5% (48.6-60.3%) |
| CTX_LARGE_FIRST_CANDLE | HOLDOUT | CLOSE | 528: 46.4% (42.2-50.7%) | 277: 56.7% (50.8-62.4%) |
| CTX_PREV_RANGE_WIDE | DISCOVERY | NOON | 372: 52.7% (47.6-57.7%) | 728: 53.8% (50.2-57.4%) |
| CTX_PREV_RANGE_WIDE | DISCOVERY | CLOSE | 372: 56.2% (51.1-61.1%) | 728: 53.3% (49.7-56.9%) |
| CTX_PREV_RANGE_WIDE | HOLDOUT | NOON | 214: 48.1% (41.5-54.8%) | 591: 50.8% (46.7-54.8%) |
| CTX_PREV_RANGE_WIDE | HOLDOUT | CLOSE | 214: 50.5% (43.8-57.1%) | 591: 49.8% (45.7-53.8%) |
| CTX_PREV_CLOSE_LOC_ALIGNED | DISCOVERY | NOON | 698: 53.6% (49.9-57.2%) | 648: 53.2% (49.4-57.0%) |
| CTX_PREV_CLOSE_LOC_ALIGNED | DISCOVERY | CLOSE | 698: 52.1% (48.4-55.8%) | 648: 56.0% (52.2-59.8%) |
| CTX_PREV_CLOSE_LOC_ALIGNED | HOLDOUT | NOON | 383: 52.7% (47.7-57.7%) | 422: 47.6% (42.9-52.4%) |
| CTX_PREV_CLOSE_LOC_ALIGNED | HOLDOUT | CLOSE | 383: 50.1% (45.1-55.1%) | 422: 49.8% (45.0-54.5%) |

## 11. Lock times (actual lock bar; outcome from the lock close)

### Model G, PRE_HOLDOUT

Lock histogram: {"09:20 (bar 0)": 1357, "09:25 (bar 1)": 261, "09:30 (bar 2)": 123, "09:35-09:45": 106, "09:50-10:15": 34, "10:20-11:15": 6, "no_bias": 1}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 1,357 | 54.8% | 52.2-57.5% | 0.234 | 2.74 | 2.18 |
| NOON | 09:25 (bar 1) | 261 | 49.4% | 43.4-55.5% | -0.259 | 2.20 | 2.41 |
| NOON | 09:30 (bar 2) | 123 | 48.0% | 39.3-56.7% | -0.245 | 1.96 | 2.42 |
| NOON | 09:35-09:45 | 106 | 44.3% | 35.2-53.8% | -0.200 | 1.62 | 2.26 |
| NOON | 09:50-10:15 | 34 | 50.0% | 34.1-65.9% | 0.355 | 1.86 | 1.28 |
| NOON | 10:20-11:15 | 6 | 50.0% | 18.8-81.2% | 0.394 | 1.07 | 0.98 |
| 13:00 | 09:20 (bar 0) | 1,357 | 55.1% | 52.5-57.8% | 0.248 | 3.10 | 2.46 |
| 13:00 | 09:25 (bar 1) | 261 | 52.1% | 46.1-58.1% | -0.195 | 2.39 | 2.60 |
| 13:00 | 09:30 (bar 2) | 123 | 50.4% | 41.7-59.1% | -0.173 | 2.07 | 2.61 |
| 13:00 | 09:35-09:45 | 106 | 49.1% | 39.7-58.4% | -0.279 | 2.03 | 2.48 |
| 13:00 | 09:50-10:15 | 34 | 52.9% | 36.7-68.5% | 1.381 | 2.52 | 1.73 |
| 13:00 | 10:20-11:15 | 6 | 50.0% | 18.8-81.2% | 1.062 | 1.51 | 0.99 |
| CLOSE | 09:20 (bar 0) | 1,357 | 54.4% | 51.7-57.0% | 0.492 | 4.37 | 3.60 |
| CLOSE | 09:25 (bar 1) | 261 | 50.6% | 44.5-56.6% | -0.138 | 3.41 | 3.58 |
| CLOSE | 09:30 (bar 2) | 123 | 47.1% | 38.6-55.9% | -0.228 | 2.77 | 3.70 |
| CLOSE | 09:35-09:45 | 106 | 55.7% | 46.2-64.8% | 1.339 | 3.62 | 3.19 |
| CLOSE | 09:50-10:15 | 34 | 73.5% | 56.9-85.4% | 3.077 | 4.47 | 2.15 |
| CLOSE | 10:20-11:15 | 6 | 66.7% | 30.0-90.3% | 0.973 | 1.79 | 1.94 |

### Model G, HOLDOUT

Lock histogram: {"09:20 (bar 0)": 570, "09:25 (bar 1)": 117, "09:30 (bar 2)": 63, "09:35-09:45": 50, "09:50-10:15": 6, "10:20-11:15": 0, "no_bias": 0}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 570 | 46.0% | 41.9-50.1% | -0.192 | 2.85 | 3.06 |
| NOON | 09:25 (bar 1) | 117 | 53.0% | 44.0-61.8% | 0.434 | 2.73 | 2.72 |
| NOON | 09:30 (bar 2) | 63 | 47.6% | 35.8-59.7% | -0.598 | 2.43 | 3.19 |
| NOON | 09:35-09:45 | 50 | 46.0% | 33.0-59.6% | -0.547 | 1.96 | 2.40 |
| NOON | 09:50-10:15 | 6 | 50.0% | 18.8-81.2% | -1.499 | 2.75 | 1.93 |
| NOON | 10:20-11:15 | 0 | - | - | - | - | - |
| 13:00 | 09:20 (bar 0) | 570 | 46.8% | 42.8-50.9% | -0.152 | 3.20 | 3.37 |
| 13:00 | 09:25 (bar 1) | 117 | 56.4% | 47.4-65.0% | 0.742 | 3.12 | 3.17 |
| 13:00 | 09:30 (bar 2) | 63 | 57.1% | 44.9-68.6% | -0.278 | 2.73 | 3.50 |
| 13:00 | 09:35-09:45 | 50 | 54.0% | 40.4-67.0% | -0.656 | 2.41 | 2.49 |
| 13:00 | 09:50-10:15 | 6 | 33.3% | 9.7-70.0% | -1.809 | 2.75 | 1.93 |
| 13:00 | 10:20-11:15 | 0 | - | - | - | - | - |
| CLOSE | 09:20 (bar 0) | 570 | 46.7% | 42.6-50.8% | -0.548 | 3.85 | 4.19 |
| CLOSE | 09:25 (bar 1) | 117 | 62.4% | 53.3-70.6% | 0.893 | 4.57 | 3.64 |
| CLOSE | 09:30 (bar 2) | 63 | 52.4% | 40.3-64.2% | 0.079 | 3.27 | 3.56 |
| CLOSE | 09:35-09:45 | 50 | 50.0% | 36.6-63.4% | -0.995 | 3.48 | 3.61 |
| CLOSE | 09:50-10:15 | 6 | 33.3% | 9.7-70.0% | -2.678 | 2.75 | 1.93 |
| CLOSE | 10:20-11:15 | 0 | - | - | - | - | - |

### Model H, PRE_HOLDOUT

Lock histogram: {"09:20 (bar 0)": 1357, "09:25 (bar 1)": 261, "09:30 (bar 2)": 123, "09:35-09:45": 106, "09:50-10:15": 34, "10:20-11:15": 6, "no_bias": 1}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 1,357 | 54.8% | 52.2-57.5% | 0.234 | 2.74 | 2.18 |
| NOON | 09:25 (bar 1) | 261 | 49.4% | 43.4-55.5% | -0.259 | 2.20 | 2.41 |
| NOON | 09:30 (bar 2) | 123 | 48.0% | 39.3-56.7% | -0.245 | 1.96 | 2.42 |
| NOON | 09:35-09:45 | 106 | 44.3% | 35.2-53.8% | -0.200 | 1.62 | 2.26 |
| NOON | 09:50-10:15 | 34 | 50.0% | 34.1-65.9% | 0.355 | 1.86 | 1.28 |
| NOON | 10:20-11:15 | 6 | 50.0% | 18.8-81.2% | 0.394 | 1.07 | 0.98 |
| 13:00 | 09:20 (bar 0) | 1,357 | 55.1% | 52.5-57.8% | 0.248 | 3.10 | 2.46 |
| 13:00 | 09:25 (bar 1) | 261 | 52.1% | 46.1-58.1% | -0.195 | 2.39 | 2.60 |
| 13:00 | 09:30 (bar 2) | 123 | 50.4% | 41.7-59.1% | -0.173 | 2.07 | 2.61 |
| 13:00 | 09:35-09:45 | 106 | 49.1% | 39.7-58.4% | -0.279 | 2.03 | 2.48 |
| 13:00 | 09:50-10:15 | 34 | 52.9% | 36.7-68.5% | 1.381 | 2.52 | 1.73 |
| 13:00 | 10:20-11:15 | 6 | 50.0% | 18.8-81.2% | 1.062 | 1.51 | 0.99 |
| CLOSE | 09:20 (bar 0) | 1,357 | 54.4% | 51.7-57.0% | 0.492 | 4.37 | 3.60 |
| CLOSE | 09:25 (bar 1) | 261 | 50.6% | 44.5-56.6% | -0.138 | 3.41 | 3.58 |
| CLOSE | 09:30 (bar 2) | 123 | 47.1% | 38.6-55.9% | -0.228 | 2.77 | 3.70 |
| CLOSE | 09:35-09:45 | 106 | 55.7% | 46.2-64.8% | 1.339 | 3.62 | 3.19 |
| CLOSE | 09:50-10:15 | 34 | 73.5% | 56.9-85.4% | 3.077 | 4.47 | 2.15 |
| CLOSE | 10:20-11:15 | 6 | 66.7% | 30.0-90.3% | 0.973 | 1.79 | 1.94 |

### Model H, HOLDOUT

Lock histogram: {"09:20 (bar 0)": 570, "09:25 (bar 1)": 117, "09:30 (bar 2)": 63, "09:35-09:45": 50, "09:50-10:15": 6, "10:20-11:15": 0, "no_bias": 0}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 570 | 46.0% | 41.9-50.1% | -0.192 | 2.85 | 3.06 |
| NOON | 09:25 (bar 1) | 117 | 53.0% | 44.0-61.8% | 0.434 | 2.73 | 2.72 |
| NOON | 09:30 (bar 2) | 63 | 47.6% | 35.8-59.7% | -0.598 | 2.43 | 3.19 |
| NOON | 09:35-09:45 | 50 | 46.0% | 33.0-59.6% | -0.547 | 1.96 | 2.40 |
| NOON | 09:50-10:15 | 6 | 50.0% | 18.8-81.2% | -1.499 | 2.75 | 1.93 |
| NOON | 10:20-11:15 | 0 | - | - | - | - | - |
| 13:00 | 09:20 (bar 0) | 570 | 46.8% | 42.8-50.9% | -0.152 | 3.20 | 3.37 |
| 13:00 | 09:25 (bar 1) | 117 | 56.4% | 47.4-65.0% | 0.742 | 3.12 | 3.17 |
| 13:00 | 09:30 (bar 2) | 63 | 57.1% | 44.9-68.6% | -0.278 | 2.73 | 3.50 |
| 13:00 | 09:35-09:45 | 50 | 54.0% | 40.4-67.0% | -0.656 | 2.41 | 2.49 |
| 13:00 | 09:50-10:15 | 6 | 33.3% | 9.7-70.0% | -1.809 | 2.75 | 1.93 |
| 13:00 | 10:20-11:15 | 0 | - | - | - | - | - |
| CLOSE | 09:20 (bar 0) | 570 | 46.7% | 42.6-50.8% | -0.548 | 3.85 | 4.19 |
| CLOSE | 09:25 (bar 1) | 117 | 62.4% | 53.3-70.6% | 0.893 | 4.57 | 3.64 |
| CLOSE | 09:30 (bar 2) | 63 | 52.4% | 40.3-64.2% | 0.079 | 3.27 | 3.56 |
| CLOSE | 09:35-09:45 | 50 | 50.0% | 36.6-63.4% | -0.995 | 3.48 | 3.61 |
| CLOSE | 09:50-10:15 | 6 | 33.3% | 9.7-70.0% | -2.678 | 2.75 | 1.93 |
| CLOSE | 10:20-11:15 | 0 | - | - | - | - | - |

### Model HC, PRE_HOLDOUT

Lock histogram: {"09:20 (bar 0)": 1357, "09:25 (bar 1)": 261, "09:30 (bar 2)": 123, "09:35-09:45": 106, "09:50-10:15": 34, "10:20-11:15": 6, "no_bias": 1}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 1,357 | 54.8% | 52.2-57.5% | 0.234 | 2.74 | 2.18 |
| NOON | 09:25 (bar 1) | 261 | 49.4% | 43.4-55.5% | -0.259 | 2.20 | 2.41 |
| NOON | 09:30 (bar 2) | 123 | 48.0% | 39.3-56.7% | -0.245 | 1.96 | 2.42 |
| NOON | 09:35-09:45 | 106 | 44.3% | 35.2-53.8% | -0.200 | 1.62 | 2.26 |
| NOON | 09:50-10:15 | 34 | 50.0% | 34.1-65.9% | 0.355 | 1.86 | 1.28 |
| NOON | 10:20-11:15 | 6 | 50.0% | 18.8-81.2% | 0.394 | 1.07 | 0.98 |
| 13:00 | 09:20 (bar 0) | 1,357 | 55.1% | 52.5-57.8% | 0.248 | 3.10 | 2.46 |
| 13:00 | 09:25 (bar 1) | 261 | 52.1% | 46.1-58.1% | -0.195 | 2.39 | 2.60 |
| 13:00 | 09:30 (bar 2) | 123 | 50.4% | 41.7-59.1% | -0.173 | 2.07 | 2.61 |
| 13:00 | 09:35-09:45 | 106 | 49.1% | 39.7-58.4% | -0.279 | 2.03 | 2.48 |
| 13:00 | 09:50-10:15 | 34 | 52.9% | 36.7-68.5% | 1.381 | 2.52 | 1.73 |
| 13:00 | 10:20-11:15 | 6 | 50.0% | 18.8-81.2% | 1.062 | 1.51 | 0.99 |
| CLOSE | 09:20 (bar 0) | 1,357 | 54.4% | 51.7-57.0% | 0.492 | 4.37 | 3.60 |
| CLOSE | 09:25 (bar 1) | 261 | 50.6% | 44.5-56.6% | -0.138 | 3.41 | 3.58 |
| CLOSE | 09:30 (bar 2) | 123 | 47.1% | 38.6-55.9% | -0.228 | 2.77 | 3.70 |
| CLOSE | 09:35-09:45 | 106 | 55.7% | 46.2-64.8% | 1.339 | 3.62 | 3.19 |
| CLOSE | 09:50-10:15 | 34 | 73.5% | 56.9-85.4% | 3.077 | 4.47 | 2.15 |
| CLOSE | 10:20-11:15 | 6 | 66.7% | 30.0-90.3% | 0.973 | 1.79 | 1.94 |

### Model HC, HOLDOUT

Lock histogram: {"09:20 (bar 0)": 570, "09:25 (bar 1)": 117, "09:30 (bar 2)": 63, "09:35-09:45": 50, "09:50-10:15": 6, "10:20-11:15": 0, "no_bias": 0}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 570 | 46.0% | 41.9-50.1% | -0.192 | 2.85 | 3.06 |
| NOON | 09:25 (bar 1) | 117 | 53.0% | 44.0-61.8% | 0.434 | 2.73 | 2.72 |
| NOON | 09:30 (bar 2) | 63 | 47.6% | 35.8-59.7% | -0.598 | 2.43 | 3.19 |
| NOON | 09:35-09:45 | 50 | 46.0% | 33.0-59.6% | -0.547 | 1.96 | 2.40 |
| NOON | 09:50-10:15 | 6 | 50.0% | 18.8-81.2% | -1.499 | 2.75 | 1.93 |
| NOON | 10:20-11:15 | 0 | - | - | - | - | - |
| 13:00 | 09:20 (bar 0) | 570 | 46.8% | 42.8-50.9% | -0.152 | 3.20 | 3.37 |
| 13:00 | 09:25 (bar 1) | 117 | 56.4% | 47.4-65.0% | 0.742 | 3.12 | 3.17 |
| 13:00 | 09:30 (bar 2) | 63 | 57.1% | 44.9-68.6% | -0.278 | 2.73 | 3.50 |
| 13:00 | 09:35-09:45 | 50 | 54.0% | 40.4-67.0% | -0.656 | 2.41 | 2.49 |
| 13:00 | 09:50-10:15 | 6 | 33.3% | 9.7-70.0% | -1.809 | 2.75 | 1.93 |
| 13:00 | 10:20-11:15 | 0 | - | - | - | - | - |
| CLOSE | 09:20 (bar 0) | 570 | 46.7% | 42.6-50.8% | -0.548 | 3.85 | 4.19 |
| CLOSE | 09:25 (bar 1) | 117 | 62.4% | 53.3-70.6% | 0.893 | 4.57 | 3.64 |
| CLOSE | 09:30 (bar 2) | 63 | 52.4% | 40.3-64.2% | 0.079 | 3.27 | 3.56 |
| CLOSE | 09:35-09:45 | 50 | 50.0% | 36.6-63.4% | -0.995 | 3.48 | 3.61 |
| CLOSE | 09:50-10:15 | 6 | 33.3% | 9.7-70.0% | -2.678 | 2.75 | 1.93 |
| CLOSE | 10:20-11:15 | 0 | - | - | - | - | - |

### Model I, PRE_HOLDOUT

Lock histogram: {"09:20 (bar 0)": 1294, "09:25 (bar 1)": 260, "09:30 (bar 2)": 125, "09:35-09:45": 118, "09:50-10:15": 60, "10:20-11:15": 20, "no_bias": 11}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 1,294 | 56.0% | 53.3-58.7% | 0.291 | 2.73 | 2.13 |
| NOON | 09:25 (bar 1) | 260 | 48.9% | 42.8-54.9% | -0.234 | 2.11 | 2.51 |
| NOON | 09:30 (bar 2) | 125 | 46.4% | 37.9-55.1% | -0.586 | 1.66 | 2.66 |
| NOON | 09:35-09:45 | 118 | 46.6% | 37.9-55.6% | 0.069 | 1.77 | 2.00 |
| NOON | 09:50-10:15 | 60 | 50.0% | 37.7-62.3% | 0.607 | 2.17 | 1.84 |
| NOON | 10:20-11:15 | 20 | 65.0% | 43.3-81.9% | 0.589 | 1.48 | 0.91 |
| 13:00 | 09:20 (bar 0) | 1,294 | 56.0% | 53.3-58.7% | 0.323 | 3.11 | 2.42 |
| 13:00 | 09:25 (bar 1) | 260 | 50.0% | 44.0-56.0% | -0.293 | 2.39 | 2.83 |
| 13:00 | 09:30 (bar 2) | 125 | 42.4% | 34.1-51.2% | -0.738 | 1.82 | 2.95 |
| 13:00 | 09:35-09:45 | 118 | 49.1% | 40.3-58.1% | -0.178 | 2.17 | 2.18 |
| 13:00 | 09:50-10:15 | 60 | 58.3% | 45.7-69.9% | 1.311 | 2.31 | 2.12 |
| 13:00 | 10:20-11:15 | 20 | 50.0% | 29.9-70.1% | 0.644 | 1.81 | 0.93 |
| CLOSE | 09:20 (bar 0) | 1,294 | 55.3% | 52.5-57.9% | 0.622 | 4.40 | 3.42 |
| CLOSE | 09:25 (bar 1) | 260 | 48.9% | 42.8-54.9% | -0.280 | 3.35 | 3.66 |
| CLOSE | 09:30 (bar 2) | 125 | 46.4% | 37.9-55.1% | -0.685 | 2.36 | 4.14 |
| CLOSE | 09:35-09:45 | 118 | 55.1% | 46.1-63.8% | 0.323 | 3.83 | 3.17 |
| CLOSE | 09:50-10:15 | 60 | 61.7% | 49.0-72.9% | 2.658 | 4.32 | 2.64 |
| CLOSE | 10:20-11:15 | 20 | 65.0% | 43.3-81.9% | 1.631 | 2.59 | 2.86 |

### Model I, HOLDOUT

Lock histogram: {"09:20 (bar 0)": 479, "09:25 (bar 1)": 125, "09:30 (bar 2)": 70, "09:35-09:45": 80, "09:50-10:15": 36, "10:20-11:15": 14, "no_bias": 2}; median first provisional bar 0.0; median confirmation bar 0.0.

| Horizon | Lock time | n | Accuracy | 95% CI | Mean adj move (u) | Remaining MFE (u) | Remaining MAE (u) |
|---|---|---|---|---|---|---|---|
| NOON | 09:20 (bar 0) | 479 | 48.0% | 43.6-52.5% | 0.009 | 3.00 | 2.88 |
| NOON | 09:25 (bar 1) | 125 | 46.4% | 37.9-55.1% | -0.305 | 2.60 | 3.22 |
| NOON | 09:30 (bar 2) | 70 | 55.7% | 44.1-66.8% | -0.005 | 3.01 | 2.92 |
| NOON | 09:35-09:45 | 80 | 48.8% | 38.1-59.5% | 0.006 | 2.30 | 2.25 |
| NOON | 09:50-10:15 | 36 | 58.3% | 42.2-72.9% | 0.144 | 2.34 | 1.88 |
| NOON | 10:20-11:15 | 14 | 28.6% | 11.7-54.6% | -0.836 | 0.91 | 1.77 |
| 13:00 | 09:20 (bar 0) | 479 | 48.0% | 43.6-52.5% | 0.020 | 3.27 | 3.29 |
| 13:00 | 09:25 (bar 1) | 125 | 52.0% | 43.3-60.6% | 0.088 | 2.98 | 3.53 |
| 13:00 | 09:30 (bar 2) | 70 | 54.3% | 42.7-65.4% | 0.113 | 3.08 | 3.55 |
| 13:00 | 09:35-09:45 | 80 | 55.0% | 44.1-65.4% | 0.294 | 2.57 | 2.40 |
| 13:00 | 09:50-10:15 | 36 | 55.6% | 39.6-70.5% | 0.552 | 2.95 | 2.10 |
| 13:00 | 10:20-11:15 | 14 | 35.7% | 16.3-61.2% | -0.694 | 1.43 | 3.27 |
| CLOSE | 09:20 (bar 0) | 479 | 49.3% | 44.8-53.7% | -0.336 | 3.85 | 4.08 |
| CLOSE | 09:25 (bar 1) | 125 | 53.6% | 44.9-62.1% | 0.025 | 4.13 | 4.53 |
| CLOSE | 09:30 (bar 2) | 70 | 55.7% | 44.1-66.8% | 0.288 | 4.10 | 4.10 |
| CLOSE | 09:35-09:45 | 80 | 41.2% | 31.1-52.2% | -0.194 | 3.86 | 4.03 |
| CLOSE | 09:50-10:15 | 36 | 50.0% | 34.5-65.5% | -0.200 | 3.44 | 3.33 |
| CLOSE | 10:20-11:15 | 14 | 42.9% | 21.4-67.4% | 0.134 | 2.19 | 3.50 |

## 12. Earliness curve (best discovery policy per lock deadline)

| Deadline bar | Deadline time | Horizon | Period | Coverage | Accuracy | 95% CI | Captured/session (u) | Median decision bar |
|---|---|---|---|---|---|---|---|---|
| 0 | 09:20 | NOON | DISCOVERY | 80.7% | 55.9% | 53.0-58.9% | 0.228 | 0.0 |
| 0 | 09:20 | NOON | CONFIRMATION | 83.0% | 51.0% | 46.4-55.6% | 0.051 | 0.0 |
| 0 | 09:20 | NOON | HOLDOUT | 81.0% | 46.4% | 42.6-50.2% | -0.106 | 0.0 |
| 0 | 09:20 | 13:00 | DISCOVERY | 80.7% | 56.3% | 53.3-59.2% | 0.277 | 0.0 |
| 0 | 09:20 | 13:00 | CONFIRMATION | 83.0% | 50.1% | 45.5-54.7% | -0.065 | 0.0 |
| 0 | 09:20 | 13:00 | HOLDOUT | 81.0% | 47.6% | 43.8-51.5% | -0.088 | 0.0 |
| 0 | 09:20 | CLOSE | DISCOVERY | 80.7% | 55.0% | 52.0-58.0% | 0.400 | 0.0 |
| 0 | 09:20 | CLOSE | CONFIRMATION | 83.0% | 51.4% | 46.8-56.0% | 0.342 | 0.0 |
| 0 | 09:20 | CLOSE | HOLDOUT | 81.0% | 47.9% | 44.1-51.8% | -0.347 | 0.0 |
| 1 | 09:25 | NOON | DISCOVERY | 92.6% | 54.9% | 52.2-57.7% | 0.207 | 0.0 |
| 1 | 09:25 | NOON | CONFIRMATION | 94.8% | 51.3% | 46.9-55.6% | 0.043 | 0.0 |
| 1 | 09:25 | NOON | HOLDOUT | 92.7% | 47.5% | 44.0-51.1% | -0.052 | 0.0 |
| 1 | 09:25 | 13:00 | DISCOVERY | 92.6% | 56.2% | 53.4-59.0% | 0.285 | 0.0 |
| 1 | 09:25 | 13:00 | CONFIRMATION | 94.8% | 50.1% | 45.8-54.4% | -0.139 | 0.0 |
| 1 | 09:25 | 13:00 | HOLDOUT | 92.7% | 49.0% | 45.4-52.6% | -0.002 | 0.0 |
| 1 | 09:25 | CLOSE | DISCOVERY | 92.6% | 54.6% | 51.8-57.4% | 0.387 | 0.0 |
| 1 | 09:25 | CLOSE | CONFIRMATION | 94.8% | 50.7% | 46.4-55.0% | 0.262 | 0.0 |
| 1 | 09:25 | CLOSE | HOLDOUT | 92.7% | 49.5% | 46.0-53.1% | -0.236 | 0.0 |
| 2 | 09:30 | NOON | DISCOVERY | 88.6% | 54.9% | 52.0-57.7% | 0.179 | 0.0 |
| 2 | 09:30 | NOON | CONFIRMATION | 90.2% | 50.8% | 46.4-55.2% | 0.004 | 0.0 |
| 2 | 09:30 | NOON | HOLDOUT | 88.8% | 47.1% | 43.4-50.7% | -0.097 | 0.0 |
| 2 | 09:30 | 13:00 | DISCOVERY | 88.6% | 56.2% | 53.4-59.0% | 0.277 | 0.0 |
| 2 | 09:30 | 13:00 | CONFIRMATION | 90.2% | 50.2% | 45.8-54.6% | -0.146 | 0.0 |
| 2 | 09:30 | 13:00 | HOLDOUT | 88.8% | 48.7% | 45.1-52.4% | -0.012 | 0.0 |
| 2 | 09:30 | CLOSE | DISCOVERY | 88.6% | 54.9% | 52.1-57.7% | 0.376 | 0.0 |
| 2 | 09:30 | CLOSE | CONFIRMATION | 90.2% | 50.6% | 46.2-55.0% | 0.241 | 0.0 |
| 2 | 09:30 | CLOSE | HOLDOUT | 88.8% | 49.7% | 46.1-53.4% | -0.223 | 0.0 |
| 3 | 09:35 | NOON | DISCOVERY | 90.9% | 54.7% | 51.9-57.4% | 0.173 | 0.0 |
| 3 | 09:35 | NOON | CONFIRMATION | 91.1% | 50.5% | 46.1-54.9% | -0.012 | 0.0 |
| 3 | 09:35 | NOON | HOLDOUT | 93.0% | 46.5% | 43.0-50.1% | -0.145 | 0.0 |
| 3 | 09:35 | 13:00 | DISCOVERY | 90.9% | 56.0% | 53.2-58.7% | 0.262 | 0.0 |
| 3 | 09:35 | 13:00 | CONFIRMATION | 91.1% | 50.1% | 45.7-54.5% | -0.166 | 0.0 |
| 3 | 09:35 | 13:00 | HOLDOUT | 93.0% | 48.5% | 45.0-52.1% | -0.052 | 0.0 |
| 3 | 09:35 | CLOSE | DISCOVERY | 90.9% | 55.0% | 52.2-57.8% | 0.402 | 0.0 |
| 3 | 09:35 | CLOSE | CONFIRMATION | 91.1% | 50.3% | 45.9-54.7% | 0.197 | 0.0 |
| 3 | 09:35 | CLOSE | HOLDOUT | 93.0% | 49.3% | 45.8-52.9% | -0.277 | 0.0 |
| 5 | 09:45 | NOON | DISCOVERY | 92.2% | 54.8% | 52.0-57.5% | 0.180 | 0.0 |
| 5 | 09:45 | NOON | CONFIRMATION | 92.2% | 50.3% | 45.9-54.7% | -0.002 | 0.0 |
| 5 | 09:45 | NOON | HOLDOUT | 94.2% | 46.6% | 43.1-50.2% | -0.133 | 0.0 |
| 5 | 09:45 | 13:00 | DISCOVERY | 92.2% | 55.8% | 53.0-58.5% | 0.266 | 0.0 |
| 5 | 09:45 | 13:00 | CONFIRMATION | 92.2% | 49.7% | 45.3-54.1% | -0.157 | 0.0 |
| 5 | 09:45 | 13:00 | HOLDOUT | 94.2% | 48.9% | 45.3-52.4% | -0.033 | 0.0 |
| 5 | 09:45 | CLOSE | DISCOVERY | 92.2% | 55.1% | 52.3-57.8% | 0.423 | 0.0 |
| 5 | 09:45 | CLOSE | CONFIRMATION | 92.2% | 50.3% | 45.9-54.7% | 0.218 | 0.0 |
| 5 | 09:45 | CLOSE | HOLDOUT | 94.2% | 49.5% | 46.0-53.1% | -0.252 | 0.0 |
| 8 | 10:00 | NOON | DISCOVERY | 92.5% | 54.6% | 51.9-57.4% | 0.177 | 0.0 |
| 8 | 10:00 | NOON | CONFIRMATION | 93.0% | 50.5% | 46.1-54.9% | -0.004 | 0.0 |
| 8 | 10:00 | NOON | HOLDOUT | 94.7% | 46.7% | 43.1-50.2% | -0.150 | 0.0 |
| 8 | 10:00 | 13:00 | DISCOVERY | 92.5% | 55.7% | 52.9-58.4% | 0.261 | 0.0 |
| 8 | 10:00 | 13:00 | CONFIRMATION | 93.0% | 49.9% | 45.6-54.2% | -0.150 | 0.0 |
| 8 | 10:00 | 13:00 | HOLDOUT | 94.7% | 48.8% | 45.2-52.3% | -0.062 | 0.0 |
| 8 | 10:00 | CLOSE | DISCOVERY | 92.5% | 55.1% | 52.3-57.8% | 0.425 | 0.0 |
| 8 | 10:00 | CLOSE | CONFIRMATION | 93.0% | 50.7% | 46.3-55.0% | 0.258 | 0.0 |
| 8 | 10:00 | CLOSE | HOLDOUT | 94.7% | 49.4% | 45.9-52.9% | -0.281 | 0.0 |
| 11 | 10:15 | NOON | DISCOVERY | 92.7% | 54.5% | 51.7-57.3% | 0.174 | 0.0 |
| 11 | 10:15 | NOON | CONFIRMATION | 93.0% | 50.5% | 46.1-54.9% | -0.004 | 0.0 |
| 11 | 10:15 | NOON | HOLDOUT | 94.7% | 46.7% | 43.1-50.2% | -0.150 | 0.0 |
| 11 | 10:15 | 13:00 | DISCOVERY | 92.7% | 55.6% | 52.9-58.4% | 0.260 | 0.0 |
| 11 | 10:15 | 13:00 | CONFIRMATION | 93.0% | 49.9% | 45.6-54.2% | -0.150 | 0.0 |
| 11 | 10:15 | 13:00 | HOLDOUT | 94.7% | 48.8% | 45.2-52.3% | -0.062 | 0.0 |
| 11 | 10:15 | CLOSE | DISCOVERY | 92.7% | 55.0% | 52.2-57.7% | 0.427 | 0.0 |
| 11 | 10:15 | CLOSE | CONFIRMATION | 93.0% | 50.7% | 46.3-55.0% | 0.258 | 0.0 |
| 11 | 10:15 | CLOSE | HOLDOUT | 94.7% | 49.4% | 45.9-52.9% | -0.281 | 0.0 |
| 17 | 10:45 | NOON | DISCOVERY | 99.9% | 53.8% | 51.1-56.4% | 0.152 | 0.0 |
| 17 | 10:45 | NOON | CONFIRMATION | 100.0% | 50.8% | 46.6-55.0% | 0.015 | 0.0 |
| 17 | 10:45 | NOON | HOLDOUT | 100.0% | 47.1% | 43.7-50.6% | -0.165 | 0.0 |
| 17 | 10:45 | 13:00 | DISCOVERY | 99.9% | 55.4% | 52.7-58.0% | 0.261 | 0.0 |
| 17 | 10:45 | 13:00 | CONFIRMATION | 100.0% | 50.6% | 46.4-54.8% | -0.117 | 0.0 |
| 17 | 10:45 | 13:00 | HOLDOUT | 100.0% | 49.4% | 45.9-52.8% | -0.075 | 0.0 |
| 17 | 10:45 | CLOSE | DISCOVERY | 99.9% | 54.6% | 51.9-57.2% | 0.458 | 0.0 |
| 17 | 10:45 | CLOSE | CONFIRMATION | 100.0% | 51.9% | 47.7-56.1% | 0.440 | 0.0 |
| 17 | 10:45 | CLOSE | HOLDOUT | 100.0% | 49.5% | 46.1-52.9% | -0.333 | 0.0 |
| 23 | 11:15 | NOON | DISCOVERY | 99.9% | 53.8% | 51.1-56.4% | 0.152 | 0.0 |
| 23 | 11:15 | NOON | CONFIRMATION | 100.0% | 50.8% | 46.6-55.0% | 0.015 | 0.0 |
| 23 | 11:15 | NOON | HOLDOUT | 100.0% | 47.1% | 43.7-50.6% | -0.165 | 0.0 |
| 23 | 11:15 | 13:00 | DISCOVERY | 99.9% | 55.4% | 52.7-58.0% | 0.261 | 0.0 |
| 23 | 11:15 | 13:00 | CONFIRMATION | 100.0% | 50.6% | 46.4-54.8% | -0.117 | 0.0 |
| 23 | 11:15 | 13:00 | HOLDOUT | 100.0% | 49.4% | 45.9-52.8% | -0.075 | 0.0 |
| 23 | 11:15 | CLOSE | DISCOVERY | 99.9% | 54.6% | 51.9-57.2% | 0.458 | 0.0 |
| 23 | 11:15 | CLOSE | CONFIRMATION | 100.0% | 51.9% | 47.7-56.1% | 0.440 | 0.0 |
| 23 | 11:15 | CLOSE | HOLDOUT | 100.0% | 49.5% | 46.1-52.9% | -0.333 | 0.0 |

## 13. One-reversal policies

| Model | Period | Horizon | Locks | Reversals | Rate | False reversal | Median bar | Benefit/reversal vs G (u) | Share improving | Damage when wrong (u) | Benefit/session (u) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H | DISCOVERY | NOON | 1,346 | 370 | 27.5% | 51.6% | 11.0 | 0.066 | 48.1% | -4.313 | 0.0181 |
| H | DISCOVERY | 13:00 | 1,346 | 428 | 31.8% | 51.2% | 13.0 | 0.201 | 49.8% | -5.050 | 0.0639 |
| H | DISCOVERY | CLOSE | 1,346 | 622 | 46.2% | 45.8% | 22.0 | 1.031 | 55.3% | -7.312 | 0.4762 |
| H | CONFIRMATION | NOON | 541 | 187 | 34.6% | 56.1% | 10.0 | -0.735 | 45.5% | -5.188 | -0.2540 |
| H | CONFIRMATION | 13:00 | 541 | 224 | 41.4% | 53.1% | 12.0 | -0.167 | 47.8% | -5.511 | -0.0690 |
| H | CONFIRMATION | CLOSE | 541 | 300 | 55.5% | 53.3% | 19.0 | -1.191 | 48.3% | -9.096 | -0.6605 |
| H | HOLDOUT | NOON | 806 | 322 | 40.0% | 49.7% | 9.0 | 0.164 | 51.2% | -5.298 | 0.0657 |
| H | HOLDOUT | 13:00 | 806 | 357 | 44.3% | 50.4% | 10.0 | 0.244 | 50.7% | -5.864 | 0.1079 |
| H | HOLDOUT | CLOSE | 806 | 428 | 53.1% | 46.7% | 13.5 | 1.327 | 53.7% | -8.275 | 0.7045 |
| HC | DISCOVERY | NOON | 1,346 | 370 | 27.5% | 51.6% | 11.0 | 0.066 | 48.1% | -4.313 | 0.0181 |
| HC | DISCOVERY | 13:00 | 1,346 | 428 | 31.8% | 51.2% | 13.0 | 0.201 | 49.8% | -5.050 | 0.0639 |
| HC | DISCOVERY | CLOSE | 1,346 | 432 | 32.1% | 46.5% | 13.0 | 0.885 | 54.9% | -8.512 | 0.2837 |
| HC | CONFIRMATION | NOON | 541 | 187 | 34.6% | 56.1% | 10.0 | -0.735 | 45.5% | -5.188 | -0.2540 |
| HC | CONFIRMATION | 13:00 | 541 | 224 | 41.4% | 53.1% | 12.0 | -0.167 | 47.8% | -5.511 | -0.0690 |
| HC | CONFIRMATION | CLOSE | 541 | 226 | 41.8% | 53.5% | 12.5 | -1.377 | 47.8% | -10.367 | -0.5750 |
| HC | HOLDOUT | NOON | 806 | 322 | 40.0% | 49.7% | 9.0 | 0.164 | 51.2% | -5.298 | 0.0657 |
| HC | HOLDOUT | 13:00 | 806 | 357 | 44.3% | 50.4% | 10.0 | 0.244 | 50.7% | -5.864 | 0.1079 |
| HC | HOLDOUT | CLOSE | 806 | 362 | 44.9% | 46.1% | 10.0 | 1.417 | 54.1% | -9.101 | 0.6363 |
| I | DISCOVERY | NOON | 1,339 | 351 | 26.2% | 52.4% | 11.0 | - | - | - | - |
| I | DISCOVERY | 13:00 | 1,339 | 409 | 30.6% | 49.1% | 13.0 | - | - | - | - |
| I | DISCOVERY | CLOSE | 1,339 | 603 | 45.0% | 45.3% | 24.0 | - | - | - | - |
| I | CONFIRMATION | NOON | 538 | 187 | 34.8% | 55.1% | 9.0 | - | - | - | - |
| I | CONFIRMATION | 13:00 | 538 | 224 | 41.6% | 50.9% | 12.0 | - | - | - | - |
| I | CONFIRMATION | CLOSE | 538 | 299 | 55.6% | 52.2% | 18.0 | - | - | - | - |
| I | HOLDOUT | NOON | 804 | 309 | 38.4% | 49.2% | 10.0 | - | - | - | - |
| I | HOLDOUT | 13:00 | 804 | 344 | 42.8% | 50.3% | 11.0 | - | - | - | - |
| I | HOLDOUT | CLOSE | 804 | 425 | 52.9% | 45.4% | 15.0 | - | - | - | - |

## 14. Robustness

### By unit regime (all eligible sessions)

| Model | Regime | Horizon | Sessions | Coverage | Accuracy | 95% CI | Captured/session (u) |
|---|---|---|---|---|---|---|---|
| A | LOW | NOON | 1,029 | 100.0% | 50.6% | 47.6-53.7% | -0.005 |
| A | LOW | 13:00 | 1,029 | 100.0% | 50.0% | 47.0-53.1% | -0.030 |
| A | LOW | CLOSE | 1,029 | 100.0% | 51.0% | 48.0-54.1% | 0.006 |
| A | NORMAL | NOON | 853 | 99.9% | 57.4% | 54.0-60.7% | 0.466 |
| A | NORMAL | 13:00 | 853 | 99.9% | 57.0% | 53.7-60.3% | 0.442 |
| A | NORMAL | CLOSE | 853 | 99.9% | 54.6% | 51.2-57.9% | 0.627 |
| A | HIGH | NOON | 812 | 100.0% | 48.9% | 45.5-52.3% | -0.089 |
| A | HIGH | 13:00 | 812 | 100.0% | 50.6% | 47.2-54.0% | -0.079 |
| A | HIGH | CLOSE | 812 | 100.0% | 50.6% | 47.2-54.0% | 0.080 |
| D | LOW | NOON | 1,029 | 99.9% | 51.9% | 48.9-55.0% | -0.057 |
| D | LOW | 13:00 | 1,029 | 99.9% | 51.3% | 48.2-54.3% | 0.039 |
| D | LOW | CLOSE | 1,029 | 99.9% | 51.1% | 48.0-54.1% | 0.016 |
| D | NORMAL | NOON | 853 | 100.0% | 53.8% | 50.4-57.1% | 0.230 |
| D | NORMAL | 13:00 | 853 | 100.0% | 55.8% | 52.4-59.1% | 0.256 |
| D | NORMAL | CLOSE | 853 | 100.0% | 51.6% | 48.2-54.9% | 0.186 |
| D | HIGH | NOON | 812 | 99.9% | 49.5% | 46.0-52.9% | -0.152 |
| D | HIGH | 13:00 | 812 | 99.9% | 51.5% | 48.1-55.0% | -0.072 |
| D | HIGH | CLOSE | 812 | 99.9% | 53.8% | 50.3-57.2% | 0.312 |
| F | LOW | NOON | 1,029 | 99.8% | 48.4% | 45.4-51.4% | -0.183 |
| F | LOW | 13:00 | 1,029 | 99.8% | 49.9% | 46.8-52.9% | -0.131 |
| F | LOW | CLOSE | 1,029 | 99.8% | 52.1% | 49.0-55.1% | -0.024 |
| F | NORMAL | NOON | 853 | 100.0% | 52.0% | 48.7-55.4% | 0.067 |
| F | NORMAL | 13:00 | 853 | 100.0% | 53.9% | 50.6-57.2% | 0.073 |
| F | NORMAL | CLOSE | 853 | 100.0% | 51.6% | 48.2-54.9% | 0.279 |
| F | HIGH | NOON | 812 | 99.9% | 50.4% | 47.0-53.9% | -0.088 |
| F | HIGH | 13:00 | 812 | 99.9% | 50.4% | 47.0-53.9% | -0.004 |
| F | HIGH | CLOSE | 812 | 99.9% | 54.4% | 50.9-57.8% | 0.270 |
| G | LOW | NOON | 1,029 | 100.0% | 49.3% | 46.2-52.3% | -0.156 |
| G | LOW | 13:00 | 1,029 | 100.0% | 50.1% | 47.1-53.2% | -0.082 |
| G | LOW | CLOSE | 1,029 | 100.0% | 51.2% | 48.2-54.3% | -0.079 |
| G | NORMAL | NOON | 853 | 99.9% | 54.7% | 51.3-58.0% | 0.321 |
| G | NORMAL | 13:00 | 853 | 99.9% | 56.8% | 53.5-60.1% | 0.373 |
| G | NORMAL | CLOSE | 853 | 99.9% | 54.1% | 50.7-57.4% | 0.456 |
| G | HIGH | NOON | 812 | 100.0% | 50.0% | 46.6-53.4% | -0.041 |
| G | HIGH | 13:00 | 812 | 100.0% | 51.3% | 47.9-54.8% | -0.009 |
| G | HIGH | CLOSE | 812 | 100.0% | 52.6% | 49.1-56.0% | 0.345 |
| H | LOW | NOON | 1,029 | 100.0% | 49.3% | 46.2-52.3% | -0.033 |
| H | LOW | 13:00 | 1,029 | 100.0% | 50.1% | 47.1-53.2% | 0.136 |
| H | LOW | CLOSE | 1,029 | 100.0% | 51.2% | 48.2-54.3% | 0.631 |
| H | NORMAL | NOON | 853 | 99.9% | 54.7% | 51.3-58.0% | 0.271 |
| H | NORMAL | 13:00 | 853 | 99.9% | 56.8% | 53.5-60.1% | 0.319 |
| H | NORMAL | CLOSE | 853 | 99.9% | 54.1% | 50.7-57.4% | 0.603 |
| H | HIGH | NOON | 812 | 100.0% | 50.0% | 46.6-53.4% | -0.219 |
| H | HIGH | 13:00 | 812 | 100.0% | 51.3% | 47.9-54.8% | -0.059 |
| H | HIGH | CLOSE | 812 | 100.0% | 52.6% | 49.1-56.0% | 0.339 |
| HC | LOW | NOON | 1,029 | 100.0% | 49.3% | 46.2-52.3% | -0.033 |
| HC | LOW | 13:00 | 1,029 | 100.0% | 50.1% | 47.1-53.2% | 0.136 |
| HC | LOW | CLOSE | 1,029 | 100.0% | 51.2% | 48.2-54.3% | 0.507 |
| HC | NORMAL | NOON | 853 | 99.9% | 54.7% | 51.3-58.0% | 0.271 |
| HC | NORMAL | 13:00 | 853 | 99.9% | 56.8% | 53.5-60.1% | 0.319 |
| HC | NORMAL | CLOSE | 853 | 99.9% | 54.1% | 50.7-57.4% | 0.435 |
| HC | HIGH | NOON | 812 | 100.0% | 50.0% | 46.6-53.4% | -0.219 |
| HC | HIGH | 13:00 | 812 | 100.0% | 51.3% | 47.9-54.8% | -0.059 |
| HC | HIGH | CLOSE | 812 | 100.0% | 52.6% | 49.1-56.0% | 0.342 |
| I | LOW | NOON | 1,029 | 98.7% | 50.4% | 47.3-53.5% | 0.019 |
| I | LOW | 13:00 | 1,029 | 98.7% | 49.9% | 46.8-53.0% | 0.179 |
| I | LOW | CLOSE | 1,029 | 98.7% | 52.2% | 49.1-55.2% | 0.546 |
| I | NORMAL | NOON | 853 | 100.0% | 56.4% | 53.0-59.7% | 0.346 |
| I | NORMAL | 13:00 | 853 | 100.0% | 57.3% | 54.0-60.6% | 0.414 |
| I | NORMAL | CLOSE | 853 | 100.0% | 53.6% | 50.2-56.9% | 0.776 |
| I | HIGH | NOON | 812 | 100.0% | 50.0% | 46.6-53.4% | -0.219 |
| I | HIGH | 13:00 | 812 | 100.0% | 51.3% | 47.9-54.8% | -0.059 |
| I | HIGH | CLOSE | 812 | 100.0% | 52.6% | 49.1-56.0% | 0.339 |

### By year (CLOSE horizon)

- A: 2015: 55.0% / 1.088; 2016: 57.7% / 1.293; 2017: 50.6% / 0.041; 2018: 62.0% / 0.958; 2019: 49.0% / -0.838; 2020: 49.2% / 0.329; 2021: 52.2% / 0.393; 2022: 54.2% / 0.210; 2023: 41.6% / -1.187; 2024: 48.1% / -0.291; 2025: 53.5% / 0.585; 2026: 35.7% / -1.183
- D: 2015: 52.8% / 1.016; 2016: 58.1% / 1.147; 2017: 49.2% / -0.214; 2018: 60.0% / 0.515; 2019: 46.3% / -0.853; 2020: 53.2% / 0.440; 2021: 50.2% / -0.145; 2022: 55.1% / 0.548; 2023: 45.1% / -0.862; 2024: 49.0% / -0.339; 2025: 54.3% / 0.485; 2026: 35.7% / 0.788
- F: 2015: 49.8% / 0.359; 2016: 49.2% / 0.046; 2017: 50.0% / -0.367; 2018: 58.4% / 0.564; 2019: 52.1% / -0.380; 2020: 51.8% / 0.427; 2021: 51.0% / 0.089; 2022: 59.1% / 0.934; 2023: 48.8% / -0.911; 2024: 50.6% / 0.200; 2025: 58.4% / 0.787; 2026: 42.9% / 0.438
- G: 2015: 53.7% / 1.049; 2016: 56.5% / 1.123; 2017: 50.0% / -0.330; 2018: 61.2% / 0.837; 2019: 49.6% / -0.665; 2020: 52.4% / 0.750; 2021: 51.8% / 0.375; 2022: 56.7% / 0.475; 2023: 45.3% / -0.981; 2024: 46.1% / -0.493; 2025: 55.1% / 0.308; 2026: 42.9% / -0.421
- H: 2015: 53.7% / 1.078; 2016: 56.5% / 1.432; 2017: 50.0% / 0.611; 2018: 61.2% / 1.047; 2019: 49.6% / 0.545; 2020: 52.4% / 0.038; 2021: 51.8% / 0.038; 2022: 56.7% / 0.038; 2023: 45.3% / -0.122; 2024: 46.1% / -0.045; 2025: 55.1% / 1.220; 2026: 42.9% / 1.077
- HC: 2015: 53.7% / 0.821; 2016: 56.5% / 1.373; 2017: 50.0% / 0.151; 2018: 61.2% / 0.880; 2019: 49.6% / 0.373; 2020: 52.4% / 0.172; 2021: 51.8% / -0.029; 2022: 56.7% / 0.094; 2023: 45.3% / -0.302; 2024: 46.1% / 0.027; 2025: 55.1% / 1.207; 2026: 42.9% / 1.077
- I: 2015: 53.7% / 1.008; 2016: 58.0% / 1.339; 2017: 51.2% / 0.650; 2018: 61.2% / 1.152; 2019: 49.6% / 0.874; 2020: 52.6% / -0.046; 2021: 50.0% / 0.039; 2022: 57.1% / 0.189; 2023: 44.0% / -0.118; 2024: 46.1% / -0.180; 2025: 57.1% / 1.222; 2026: 42.9% / 0.950

## 15. Replay, parity and look-ahead checks

- Live core (`opening_direction.m36.v1`) vs vectorised research runner, all eligible holdout sessions: {"G": {"sessions": 806, "mismatches": 0}, "H": {"sessions": 806, "mismatches": 0}, "HC": {"sessions": 806, "mismatches": 0}, "I": {"sessions": 806, "mismatches": 0}}.
- Unit recomputed from 14 sessions of prior bars only: max |u_history - u_research| = 0.000e+00; decision mismatches with the history unit: {"G": 0, "H": 0, "HC": 0, "I": 0}.
- Truncation (no look-ahead) check on 40 holdout sessions x 75 bars x 4 policies: violations 0.

## 16. Limitations

- Genuine 5-minute candles only: the first 1-minute candle and 3-minute behaviour are NOT tested and no 1-minute candles were reconstructed. The earliest decision point is the close of the first 5-minute bar (09:20).
- M3.6 reuses the registered chronological split; the holdout has been examined by M3.2-M3.5 families on other questions. No M3.6 parameter was tuned on confirmation or holdout data; only forward data is fully independent.
- Inside a 5-minute bar the order of high and low is unknown; excursion timing uses bar order only.
- Outcome labels use documented thresholds in ATR units (sensitivity reported); statistical tests use continuous drift-adjusted moves, so the label thresholds do not change hypothesis statuses.
- Volume is zero in the dataset; no order-flow, options or breadth information is available.
- Reversal models are scored per decision (the lock from the lock close, the reversal from its own close). The final-state accuracy is survivorship-biased (losing locks are reversed away) and is reported only as such.
