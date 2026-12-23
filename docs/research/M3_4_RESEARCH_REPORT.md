# QORVEX M3.4 — Forward validation, volatility intelligence and previous-session market structure

Generated 2026-12-22T07:56:14+00:00 by `scripts/run_m3_4_research.py`. Research only: nothing here is a trading signal or feeds the engine, risk, execution or the evidence gate.

## 0. Provenance

- Dataset `NIFTY50_5M_HISTORICAL_CSV:v0001` (GENUINE), SHA-256 `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362` (verified: True), content hash `2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f`, quality report `76bf4518817ce22be994951285d0970874cbdd6c09a701d7348f1dcbb4cea921`.
- Frame: 2,709 complete sessions (2015-01-09 to 2026-01-21), 203,175 candles.
- Periods: DISCOVERY 2015-01-09 to 2020-07-24 (1354 sessions); CONFIRMATION 2020-07-27 to 2022-09-30 (542 sessions); HOLDOUT 2022-10-03 to 2026-01-21 (813 sessions) (identical to M3.2 / M3.3).
- M3.4 run `D-24e29d610df0` (published True, duplicate of None); results hash `9efd2ebbbd5cf621493f683a80de8d6079d0d8ce3f610961cdae4f0e5ead6945`; config fingerprint `9ca2b34be896d861684de9a09e4c469165be27a85133d8ee53104e5458ff65ca`; registry fingerprint `64fc09b48da700248ead2d0f0e47716a41827817c85f90f4bba0181104848b23`; reproducibility re-run match: True.
- Store: `C:\Users\jovin\Projects\ai_trading_desk\data\historical_intelligence\historical_m34_research.sqlite` (separate file). M3.3 baseline run `D-6e0a4a2c207e` and the M3.2 evidence store are read-only inputs and were not modified.

## 1. Summary of results

- 144 hypotheses (m = 144, Bonferroni alpha/m = 0.000347); statuses {'VALIDATED': 27, 'PROMISING': 11, 'EXPLORATORY': 22, 'INSUFFICIENT_DATA': 21, 'REJECTED': 63}.
- By domain: L (Previous-session levels (PDH / PDL / midpoint)): {'PROMISING': 6, 'EXPLORATORY': 12, 'INSUFFICIENT_DATA': 13, 'REJECTED': 43}; M (Level context: opening position, range class, interactions and sequences): {'PROMISING': 3, 'EXPLORATORY': 10, 'INSUFFICIENT_DATA': 8, 'REJECTED': 13}; V (Volatility forecasting and expansion / contraction): {'VALIDATED': 27, 'PROMISING': 2, 'REJECTED': 7}.
- VALIDATED: VC01, VC02, VF01, VF02, VF03, VF04, VF05, VF06, VF08, VF09, VF10, VF11, VF12, VF13, VF15, VF16, VF17, VF18, VF19, VF20, VF22, VF23, VF24, VF25, VF26, VF27, VC04.
- PROMISING: VC05, MR01, LP05, LP24, MO11, VF28, LP11, LS05, LS01, MO05, LE04.
- Forward validation: BLOCKED (NOT_TESTED).

## 2. Forward validation of the 17 M3.3 VALIDATED hypotheses

**Status: BLOCKED — NOT_TESTED.** No registered genuine NIFTY data exists after the original dataset (last bar 2026-01-22T14:25:00+05:30). The only later genuine bars are 6 collector sessions (2026-12-14..21) in the operational database: unregistered, below every frozen minimum, with a gap of about 11 months; retrieving more needs broker access and owner approval.

Data inventory (genuine NIFTY data after the original dataset's final observation):

- **registered_lab_datasets**: [{"dataset_id": "NIFTY50_5M_HISTORICAL_CSV:v0001", "partition": "GENUINE", "timeframe": "5m", "first_timestamp": "2015-01-09T09:15:00+05:30", "last_timestamp": "2026-01-22T14:25:00+05:30"}]
- **registered_datasets_extending_beyond_original**: []
- **local_research_csv_files**: ["research\\candidate_datasets\\NIFTY 50_5minute.csv"]
- **operational_database_observation**: {"observed_at": "2026-12-22 (M3.4 inspection, read-only SELECT)", "table": "market_bars (operational collector database)", "rows_after_2026_01_21": {"NIFTY 5m kite_historical": 450, "NIFTY 1m kite_historical": 2250}, "first_bar": "2026-12-14 09:15 IST", "last_bar": "2026-12-21 15:25 IST", "sessions": 6, "gap": "no genuine NIFTY data exists anywhere locally for 2026-01-22 .. 2026-12-11", "not_used_because": ["not registered in the Historical Intelligence lab (no provenance / quality report / research permission for collector-derived broker data)", "6 sessions is below every frozen minimum (events 20, relations 100 observations after the frozen sampling rules), so all 17 would be INSUFFICIENT_DATA", "filling the gap would require broker data retrieval, which needs separate owner approval"]}

Frozen definitions were read from the M3.3 registration records of run `D-6e0a4a2c207e` (read-only) and each reproduces its registered fingerprint. Re-evaluating every frozen definition on the original holdout reproduces the published holdout sample size and effect, which proves the frozen family is exactly what was validated. Historical VALIDATED status is unchanged and separate from forward confirmation.

| ID | Hypothesis | Fingerprint verified | Holdout reproduced | M3.3 holdout effect | Historical status | Forward status |
|---|---|---|---|---|---|---|
| AUTO-S7-01 | Forward 12-bar range in the morning segment of LOW volatility regimes | yes | yes | 0.8515 | VALIDATED | NOT_TESTED |
| AUTO-S7-02 | Forward 12-bar range in the morning segment of MID volatility regimes | yes | yes | 0.7040 | VALIDATED | NOT_TESTED |
| AUTO-S7-03 | Forward 12-bar range in the morning segment of HIGH volatility regimes | yes | yes | 0.6690 | VALIDATED | NOT_TESTED |
| B01 | Intraday volatility clustering | yes | yes | 0.4826 | VALIDATED | NOT_TESTED |
| B02 | Volatility persistence across sessions | yes | yes | 0.2024 | VALIDATED | NOT_TESTED |
| B05 | Large-candle frequency and subsequent range | yes | yes | 0.2204 | VALIDATED | NOT_TESTED |
| B06 | Volatility after unusually quiet periods | yes | yes | 0.4762 | VALIDATED | NOT_TESTED |
| B09 | Opening 30-minute volatility and later session range | yes | yes | 0.4395 | VALIDATED | NOT_TESTED |
| C09 | Midday compression and afternoon expansion | yes | yes | 0.5436 | VALIDATED | NOT_TESTED |
| C10 | Afternoon bars are wider than midday bars | yes | yes | 0.1441 | VALIDATED | NOT_TESTED |
| C13 | Session high or low formed in the opening 30 minutes, versus a random walk | yes | yes | 0.1749 | VALIDATED | NOT_TESTED |
| C14 | Session range predicted by first-hour range | yes | yes | 0.5289 | VALIDATED | NOT_TESTED |
| F01 | Causal volatility regime persistence | yes | yes | 0.4698 | VALIDATED | NOT_TESTED |
| I03 | Overnight (gap) return drift | yes | yes | 0.0857 | VALIDATED | NOT_TESTED |
| F04 | Data-driven (k-means) regimes predict session range | yes | yes | 0.8191 | VALIDATED | NOT_TESTED |
| I05 | Upside versus downside excursion over 12 bars | yes | yes | 0.1679 | VALIDATED | NOT_TESTED |
| C05 | First-hour directional bias | yes | yes | 0.0409 | VALIDATED | NOT_TESTED |

Forward family: m = 17, Bonferroni alpha/m = 0.00294; classification rules in `forward.py` (FORWARD_CONFIRMED / WEAKENED / REVERSED / INSUFFICIENT_DATA / NOT_TESTED).

## 3. Volatility intelligence

### 3.1 The 17 M3.3 findings mapped to volatility themes

| Theme | Hypotheses | Titles |
|---|---|---|
| PERSISTENCE_AND_CLUSTERING | B01, B02, B05, B09, C14, F01, F04 | Intraday volatility clustering; Volatility persistence across sessions; Large-candle frequency and subsequent range; Opening 30-minute volatility and later session range; Session range predicted by first-hour range; Causal volatility regime persistence; Data-driven (k-means) regimes predict session range |
| TIME_OF_DAY_STRUCTURE | AUTO-S7-01, AUTO-S7-02, AUTO-S7-03, C10, C13 | Forward 12-bar range in the morning segment of LOW volatility regimes; Forward 12-bar range in the morning segment of MID volatility regimes; Forward 12-bar range in the morning segment of HIGH volatility regimes; Afternoon bars are wider than midday bars; Session high or low formed in the opening 30 minutes, versus a random walk |
| COMPRESSION_THEN_EXPANSION | B06, C09 | Volatility after unusually quiet periods; Midday compression and afternoon expansion |
| DIRECTIONAL_OR_ASYMMETRY | I03, C05, I05 | Overnight (gap) return drift; First-hour directional bias; Upside versus downside excursion over 12 bars |

14 of the 17 are statements about volatility structure (persistence, clustering, time-of-day shape, compression then expansion); only I03 (overnight drift) and C05 (first-hour bias) are directional, and I05 is an excursion asymmetry.

### 3.2 Forecast evaluation (holdout, log-range squared error)

Out-of-sample R² is 1 - MSE(model) / MSE(baseline). Bias = mean(forecast - realised) in log units (positive = over-forecast).

**Window 15m**

| Model | Holdout n | MSE | MAE | Bias | Corr | R² vs SEASONAL | R² vs PERSIST | Confirmation R² vs SEASONAL | Range MAPE |
|---|---|---|---|---|---|---|---|---|---|
| SEASONAL | 19,512 | 0.2770 | 0.4223 | 0.159 | 0.238 | 0.000 | -0.126 | 0.000 | 0.515 |
| PERSIST | 19,512 | 0.2461 | 0.3944 | 0.041 | 0.562 | 0.112 | 0.000 | 0.134 | 0.438 |
| ATR | 19,512 | 0.1503 | 0.3078 | 0.044 | 0.662 | 0.457 | 0.389 | 0.445 | 0.328 |
| PARKINSON | 19,512 | 0.1577 | 0.3164 | 0.061 | 0.646 | 0.431 | 0.359 | 0.435 | 0.345 |
| EWMA | 19,512 | 0.1546 | 0.3097 | 0.006 | 0.645 | 0.442 | 0.372 | 0.429 | 0.319 |
| HAR | 19,512 | 0.1511 | 0.3076 | 0.014 | 0.655 | 0.454 | 0.386 | 0.465 | 0.319 |

**Window 30m**

| Model | Holdout n | MSE | MAE | Bias | Corr | R² vs SEASONAL | R² vs PERSIST | Confirmation R² vs SEASONAL | Range MAPE |
|---|---|---|---|---|---|---|---|---|---|
| SEASONAL | 18,699 | 0.2823 | 0.4266 | 0.170 | 0.201 | 0.000 | -0.134 | 0.000 | 0.526 |
| PERSIST | 18,699 | 0.2489 | 0.3961 | 0.056 | 0.565 | 0.118 | 0.000 | 0.131 | 0.448 |
| ATR | 18,699 | 0.1529 | 0.3106 | 0.061 | 0.652 | 0.459 | 0.386 | 0.433 | 0.337 |
| PARKINSON | 18,699 | 0.1611 | 0.3196 | 0.080 | 0.636 | 0.430 | 0.353 | 0.422 | 0.354 |
| EWMA | 18,699 | 0.1554 | 0.3108 | 0.024 | 0.636 | 0.449 | 0.376 | 0.421 | 0.325 |
| HAR | 18,699 | 0.1558 | 0.3108 | 0.026 | 0.634 | 0.448 | 0.374 | 0.453 | 0.326 |

**Window 60m**

| Model | Holdout n | MSE | MAE | Bias | Corr | R² vs SEASONAL | R² vs PERSIST | Confirmation R² vs SEASONAL | Range MAPE |
|---|---|---|---|---|---|---|---|---|---|
| SEASONAL | 17,073 | 0.2922 | 0.4374 | 0.182 | 0.144 | 0.000 | -0.018 | 0.000 | 0.545 |
| PERSIST | 17,073 | 0.2872 | 0.4286 | 0.121 | 0.535 | 0.017 | 0.000 | -0.045 | 0.520 |
| ATR | 17,073 | 0.1625 | 0.3222 | 0.084 | 0.628 | 0.444 | 0.434 | 0.405 | 0.358 |
| PARKINSON | 17,073 | 0.1732 | 0.3351 | 0.110 | 0.610 | 0.407 | 0.397 | 0.376 | 0.382 |
| EWMA | 17,073 | 0.1634 | 0.3205 | 0.047 | 0.612 | 0.441 | 0.431 | 0.394 | 0.343 |
| HAR | 17,073 | 0.1711 | 0.3269 | 0.044 | 0.584 | 0.414 | 0.404 | 0.419 | 0.352 |

**Window REST**

| Model | Holdout n | MSE | MAE | Bias | Corr | R² vs SEASONAL | R² vs PERSIST | Confirmation R² vs SEASONAL | Range MAPE |
|---|---|---|---|---|---|---|---|---|---|
| SEASONAL | 5,691 | 0.3092 | 0.4534 | 0.272 | 0.486 | 0.000 | 0.174 | 0.000 | 0.606 |
| PERSIST | 5,691 | 0.3742 | 0.4856 | 0.000588 | 0.385 | -0.210 | 0.000 | -0.237 | 0.551 |
| ATR | 5,691 | 0.2080 | 0.3685 | 0.163 | 0.635 | 0.327 | 0.444 | 0.282 | 0.448 |
| PARKINSON | 5,691 | 0.2256 | 0.3845 | 0.200 | 0.623 | 0.270 | 0.397 | 0.247 | 0.482 |
| EWMA | 5,691 | 0.2051 | 0.3650 | 0.129 | 0.616 | 0.337 | 0.452 | 0.276 | 0.431 |
| HAR | 5,691 | 0.2040 | 0.3639 | 0.136 | 0.624 | 0.340 | 0.455 | 0.320 | 0.433 |

**R² versus the seasonal baseline by calendar year (all periods; 2015-2020 includes the fitting data)**

| Window | Model | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | HAR | 0.32 | 0.31 | 0.49 | 0.43 | 0.28 | 0.73 | 0.46 | 0.46 | 0.50 | 0.42 | 0.46 | 0.46 |
| 15m | ATR | 0.27 | 0.28 | 0.45 | 0.38 | 0.26 | 0.71 | 0.44 | 0.43 | 0.48 | 0.44 | 0.47 | 0.47 |
| 30m | HAR | 0.28 | 0.29 | 0.49 | 0.42 | 0.27 | 0.72 | 0.45 | 0.46 | 0.51 | 0.40 | 0.45 | 0.42 |
| 30m | ATR | 0.24 | 0.25 | 0.44 | 0.38 | 0.25 | 0.70 | 0.43 | 0.43 | 0.49 | 0.44 | 0.47 | 0.43 |
| 60m | HAR | 0.28 | 0.24 | 0.48 | 0.40 | 0.26 | 0.72 | 0.42 | 0.45 | 0.51 | 0.34 | 0.41 | 0.39 |
| 60m | ATR | 0.23 | 0.21 | 0.43 | 0.36 | 0.23 | 0.70 | 0.41 | 0.43 | 0.48 | 0.41 | 0.46 | 0.41 |
| REST | HAR | 0.26 | 0.20 | 0.48 | 0.38 | 0.16 | 0.66 | 0.35 | 0.33 | 0.45 | 0.24 | 0.36 | 0.45 |
| REST | ATR | 0.23 | 0.14 | 0.42 | 0.34 | 0.15 | 0.64 | 0.31 | 0.29 | 0.40 | 0.26 | 0.35 | 0.38 |

**Holdout R² vs SEASONAL / bias by volatility regime**

| Window | Model | LOW | MID | HIGH |
|---|---|---|---|---|
| 15m | HAR | 0.496 / 0.006 | 0.457 / 0.020 | 0.386 / 0.023 |
| 15m | ATR | 0.483 / 0.056 | 0.463 / 0.037 | 0.412 / 0.032 |
| 15m | EWMA | 0.472 / 0.021 | 0.448 / -0.001 | 0.390 / -0.011 |
| 30m | HAR | 0.508 / 0.013 | 0.452 / 0.030 | 0.351 / 0.044 |
| 30m | ATR | 0.490 / 0.071 | 0.463 / 0.050 | 0.405 / 0.054 |
| 30m | EWMA | 0.485 / 0.036 | 0.451 / 0.012 | 0.392 / 0.013 |
| 60m | HAR | 0.507 / 0.025 | 0.412 / 0.046 | 0.273 / 0.072 |
| 60m | ATR | 0.488 / 0.093 | 0.445 / 0.070 | 0.375 / 0.081 |
| 60m | EWMA | 0.493 / 0.057 | 0.437 / 0.032 | 0.364 / 0.041 |
| REST | HAR | 0.475 / 0.089 | 0.331 / 0.175 | 0.119 / 0.180 |
| REST | ATR | 0.431 / 0.142 | 0.326 / 0.185 | 0.154 / 0.179 |
| REST | EWMA | 0.438 / 0.113 | 0.330 / 0.149 | 0.171 / 0.139 |

### 3.3 Which current measure best predicts the next 60m range? (each alone + seasonal profile)

| Measure | Discovery R² | Confirmation R² | Holdout R² | Holdout corr |
|---|---|---|---|---|
| ATR | 0.439 | 0.405 | 0.444 | 0.628 |
| EWMA_ABS_RETURN | 0.435 | 0.394 | 0.441 | 0.612 |
| PARKINSON_12 | 0.382 | 0.376 | 0.407 | 0.610 |
| GARMAN_KLASS_12 | 0.391 | 0.380 | 0.398 | 0.608 |
| MEAN_ABS_RETURN_12 | 0.343 | 0.328 | 0.385 | 0.574 |
| ROLLING_STD_12 | 0.327 | 0.307 | 0.367 | 0.562 |
| TRAILING_RANGE_12 | 0.288 | 0.297 | 0.341 | 0.553 |
| LAST_CANDLE_RANGE | 0.303 | 0.286 | 0.294 | 0.515 |
| MEAN_RANGE_20_SESSIONS | 0.329 | 0.222 | 0.170 | 0.308 |
| PREV_SESSION_RANGE | 0.316 | 0.232 | 0.146 | 0.348 |

### 3.4 Forecast hypotheses (Bonferroni family of the whole M3.4 run)

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| VF01 | HAR forecast beats the SEASONAL baseline for the next 15m range | positive | VALIDATED | 0.1519 | 0.1244 | 0.1259 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF02 | HAR forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1550 | 0.0886 | 0.0950 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF03 | ATR forecast beats the SEASONAL baseline for the next 15m range | positive | VALIDATED | 0.1405 | 0.1191 | 0.1267 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF04 | ATR forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1440 | 0.0834 | 0.0958 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF05 | EWMA forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1415 | 0.0791 | 0.0915 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF06 | PARKINSON forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1357 | 0.0806 | 0.0884 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF07 | HAR forecast beats the ATR baseline for the next 15m range | positive | REJECTED | 0.0104 | 0.0053 | -0.0008 | 19,512 | 0.822 | 1.000 | n/a | NOT_TRADE_LIKE |
| VF08 | HAR forecast beats the SEASONAL baseline for the next 30m range | positive | VALIDATED | 0.1482 | 0.1197 | 0.1265 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF09 | HAR forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1604 | 0.0852 | 0.0932 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF10 | ATR forecast beats the SEASONAL baseline for the next 30m range | positive | VALIDATED | 0.1372 | 0.1145 | 0.1295 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF11 | ATR forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1499 | 0.0800 | 0.0961 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF12 | EWMA forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1480 | 0.0767 | 0.0935 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF13 | PARKINSON forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1391 | 0.0770 | 0.0879 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF14 | HAR forecast beats the ATR baseline for the next 30m range | positive | REJECTED | 0.0098 | 0.0052 | -0.0029 | 18,699 | 0.989 | 1.000 | n/a | NOT_TRADE_LIKE |
| VF15 | HAR forecast beats the SEASONAL baseline for the next 60m range | positive | VALIDATED | 0.1466 | 0.1086 | 0.1211 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF16 | HAR forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1757 | 0.1203 | 0.1161 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF17 | ATR forecast beats the SEASONAL baseline for the next 60m range | positive | VALIDATED | 0.1339 | 0.1049 | 0.1297 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF18 | ATR forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1637 | 0.1167 | 0.1247 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF19 | EWMA forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1626 | 0.1138 | 0.1238 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF20 | PARKINSON forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1464 | 0.1092 | 0.1140 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF21 | HAR forecast beats the ATR baseline for the next 60m range | positive | REJECTED | 0.0116 | 0.0036 | -0.0086 | 17,073 | 1.000 | 1.000 | n/a | NOT_TRADE_LIKE |
| VF22 | HAR forecast beats the SEASONAL baseline for the next REST range | positive | VALIDATED | 0.1287 | 0.0766 | 0.1052 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF23 | HAR forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.1202 | 0.1332 | 0.1702 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF24 | ATR forecast beats the SEASONAL baseline for the next REST range | positive | VALIDATED | 0.1174 | 0.0676 | 0.1013 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF25 | ATR forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.1092 | 0.1242 | 0.1662 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF26 | EWMA forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.1026 | 0.1228 | 0.1690 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF27 | PARKINSON forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.0839 | 0.1159 | 0.1485 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF28 | HAR forecast beats the ATR baseline for the next REST range | positive | PROMISING | 0.0103 | 0.0090 | 0.0039 | 5,691 | 0.030 | 0.113 | n/a | NOT_TRADE_LIKE |

### 3.5 Expansion and contraction beyond the forecast

Residual = realised minus HAR-forecast log range of the next 60 minutes after the condition bar.

| Condition | n (all) | Disc. resid vs HAR | Conf. resid vs HAR | Holdout resid vs HAR | Holdout resid vs time-of-day |
|---|---|---|---|---|---|
| COMPRESSION | 5,594 | -0.034 | -0.066 | -0.172 | -0.583 |
| LARGE_CANDLE | 1,996 | 0.144 | 0.161 | 0.143 | 0.068 |
| FAILED_BREAKOUT | 556 | -0.009 | 0.054 | 0.069 | -0.014 |
| LEVEL_FIRST_TOUCH | 1,419 | 0.013 | 0.087 | 0.099 | -0.007 |
| MID_CROSS | 1,054 | 0.025 | 0.105 | 0.073 | -0.005 |
| OR30_BREAK | 2,579 | -0.038 | -0.042 | -0.009 | -0.064 |
| AFTER_EXTREME_SESSION | 2,688 | 0.012 | 0.020 | -0.140 | 0.144 |
| AFTER_NARROW_SESSION | 11,781 | 0.028 | 0.023 | -0.019 | -0.374 |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| VC01 | Volatility after range compression (trailing 12-bar range in the discovery bottom decile for its time of day) versus the HAR forecast | negative | VALIDATED | -0.0341 | -0.0659 | -0.1721 | 2,378 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VC02 | Volatility after a large candle (range >= 2.5 ATR) versus the HAR forecast | positive | VALIDATED | 0.1444 | 0.1609 | 0.1434 | 670 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VC03 | Volatility after a failed PDH/PDL breakout versus the HAR forecast | negative | REJECTED | -0.0087 | 0.0537 | 0.0694 | 159 | 0.989 | 1.000 | n/a | NOT_TRADE_LIKE |
| VC04 | Volatility after the first PDH/PDL touch versus the HAR forecast | positive | VALIDATED | 0.0132 | 0.0873 | 0.0995 | 429 | 2.12e-07 | 1.13e-06 | n/a | NOT_TRADE_LIKE |
| VC05 | Volatility after the first midpoint breakout versus the HAR forecast | positive | PROMISING | 0.0252 | 0.1047 | 0.0733 | 335 | 0.000499 | 0.002 | n/a | NOT_TRADE_LIKE |
| VC06 | Volatility after the first 30-minute opening-range break versus the HAR forecast | negative | REJECTED | -0.0375 | -0.0421 | -0.0086 | 775 | 0.277 | 0.587 | n/a | NOT_TRADE_LIKE |
| VC07 | Volatility after an EXTREME previous-session range versus the HAR forecast | positive | REJECTED | 0.0122 | 0.0196 | -0.1395 | 945 | 1.000 | 1.000 | n/a | NOT_TRADE_LIKE |
| VC08 | Volatility after a NARROW previous-session range versus the HAR forecast | positive | REJECTED | 0.0276 | 0.0227 | -0.0188 | 4,494 | 0.914 | 1.000 | n/a | NOT_TRADE_LIKE |

### 3.6 Risk applications (research evidence only; nothing live is changed)

- **Expected range (80% interval from discovery HAR residual quantiles [-0.481, 0.515])**: coverage discovery 0.800, confirmation 0.819, holdout 0.773; holdout by regime {'LOW': 0.814, 'MID': 0.77, 'HIGH': 0.709}.
- **Volatility warning (forecast in discovery top decile → realised top decile)**: DISCOVERY: precision 0.530, recall 0.530, base rate 0.100; CONFIRMATION: precision 0.382, recall 0.425, base rate 0.126; HOLDOUT: precision 0.401, recall 0.188, base rate 0.045.
- **Cost coverage / avoidance** — probability that the next 60-minute range is at least the 0.6% round-trip cost, by forecast quintile: DISCOVERY: Q1 0.011, Q2 0.026, Q3 0.052, Q4 0.116, Q5 0.424; CONFIRMATION: Q1 0.026, Q2 0.027, Q3 0.047, Q4 0.131, Q5 0.353; HOLDOUT: Q1 0.005, Q2 0.021, Q3 0.051, Q4 0.107, Q5 0.285.
- **Sizing** — holdout std of the 60-minute move by regime: raw {'LOW': 0.1797467819, 'MID': 0.2330787463, 'HIGH': 0.2718578185} (max/min 1.512); divided by the forecast range {'LOW': 0.6980758608, 'MID': 0.7107641533, 'HIGH': 0.7260892955} (max/min 1.040).
- **Adaptive stops** — fixed 0.25% stop vs 0.771 x forecast range (same discovery hit rate 0.258): holdout hit rate by regime fixed {'HIGH': 0.2317985045, 'LOW': 0.1509176587, 'MID': 0.2083015024} vs adaptive {'HIGH': 0.2264856356, 'LOW': 0.2447916667, 'MID': 0.2337662338}; year-to-year std fixed 0.073 vs adaptive 0.024.

## 4. Previous-session level methodology (levels.m34.v1)

- PDH / PDL = high / low of the previous complete regular session; PD_MID = (PDH + PDL) / 2 — an arithmetic midpoint, not VWAP, POC or any volume-weighted value (the data has no volume).
- Session eligibility (counts): ELIGIBLE 2694, INTERVENING_ABNORMAL 12, NO_PREVIOUS_SESSION 1, PREVIOUS_SPECIAL_WEEKEND 1, SPECIAL_WEEKEND_SESSION 1.
- Abnormal sessions that make the following session ineligible: 2015-01-19, 2015-03-13, 2015-03-16, 2015-09-07, 2015-12-22, 2017-02-21, 2019-09-23, 2021-02-24, 2024-03-02, 2024-05-18, 2024-11-01, 2025-02-01, 2025-10-21, 2026-01-22.
- Primary policy: normalisation unit u = ATR(14) of 5-minute bars at the previous session's final close; touch tolerance 0.1u; breakout close beyond 0.25u; acceptance = 2 further closes beyond; failure window 6 bars; touch-episode reset 1.0u; at-level opening band 0.1u.
- Definitions (decision at the deciding bar's close, entries at the next open): TOUCH, REJECTION, SWEEP, CROSS, BREAKOUT, ACCEPTANCE, FAILED_BREAKOUT, RETEST (HOLD/FAIL), RECLAIM — full text in `levels.py`.
- A wick through the level is a SWEEP/CROSS; only a CLOSE beyond the level by 0.25u is a BREAKOUT.
- Placebo control: the same scanner on placebo levels at [0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0] u from the open (both sides). exact distance within (side, previous-range class, volatility regime), falling back to coarser groups for session quantities; (side, distance bin, previous-range class, segment, volatility regime) cells, falling back to coarser cells for conditional quantities. All baselines are fitted on discovery sessions only.
- Normalisations (robustness): ATR: u = ATR(14) of 5-minute bars at the previous session's final close; PREV_RANGE: u = 0.1 x previous-session range (points); PCT: u = 0.10% of the session open; POINTS: u = 15 index points (fixed; robustness check only).
- Opening classes (counts): OPEN_ABOVE_PDH 786, OPEN_AT_MID 36, OPEN_AT_PDH 35, OPEN_AT_PDL 16, OPEN_BELOW_PDL 316, OPEN_BETWEEN_MID_AND_PDL 694, OPEN_BETWEEN_PDH_AND_MID 811, UNAVAILABLE 15.
- Previous-range classes (causal rank of the previous range among the 250 before it; cuts [0.2, 0.8, 0.95]): EXTREME 127, NARROW 559, NORMAL 1423, UNKNOWN 246, WIDE 339.
- Sweeps and liquidity-trap labels are price-action proxies only, not evidence of stop orders, liquidity pools or institutional activity.

## 5. PDH results

### PDH_FROM_BELOW

| Period | Sessions | Reached | First-touch bar (median) | Reject given touch | Sweep given touch | Breakout | Accept given breakout | Fail given breakout | Retest hold | Reclaim given fail | Close beyond | Bars to resolve |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | 945 | 0.379 | 9.0 | 0.483 | 0.115 | 0.328 | 0.777 | 0.361 | 0.600 | 0.741 | 0.206 | 1.0 |
| CONFIRMATION | 343 | 0.353 | 6.0 | 0.554 | 0.091 | 0.294 | 0.723 | 0.495 | 0.500 | 0.820 | 0.198 | 1.0 |
| HOLDOUT | 585 | 0.373 | 6.5 | 0.578 | 0.197 | 0.315 | 0.788 | 0.370 | 0.511 | 0.735 | 0.193 | 1.0 |
| ALL | 1,873 | 0.372 | 8.0 | 0.525 | 0.136 | 0.318 | 0.771 | 0.387 | 0.557 | 0.757 | 0.201 | 1.0 |

Observed versus placebo-level expectation:

| Quantity | Discovery | Confirmation | Holdout |
|---|---|---|---|
| REACH | 0.367 vs 0.358 (n 923) | 0.342 vs 0.329 (n 336) | 0.361 vs 0.335 (n 573) |
| CLOSE_BEYOND | 0.197 vs 0.192 (n 923) | 0.202 vs 0.178 (n 336) | 0.192 vs 0.180 (n 573) |
| REJECT_FIRST | 0.483 vs 0.532 (n 358) | 0.554 vs 0.520 (n 121) | 0.578 vs 0.531 (n 218) |
| SWEEP_FIRST | 0.115 vs 0.162 (n 358) | 0.091 vs 0.151 (n 121) | 0.197 vs 0.165 (n 218) |
| ACCEPT | 0.777 vs 0.706 (n 310) | 0.723 vs 0.719 (n 101) | 0.788 vs 0.718 (n 184) |
| FAIL | 0.361 vs 0.467 (n 310) | 0.495 vs 0.456 (n 101) | 0.370 vs 0.462 (n 184) |
| RETEST_HOLD | 0.600 vs 0.555 (n 160) | 0.500 vs 0.562 (n 48) | 0.511 vs 0.580 (n 92) |
| RECLAIM | 0.741 vs 0.771 (n 112) | 0.820 vs 0.779 (n 50) | 0.735 vs 0.779 (n 68) |

Next 12 bars after each event (oriented: positive = continuation through the level; MFE/MAE in units u):

| Event | n | MFE median | MAE median | Mean fwd return % (all) | Holdout mean % | Holdout share > 0 |
|---|---|---|---|---|---|---|
| FIRST_TOUCH | 692 | 1.56 | 1.32 | 0.0348 | 0.0167 | 0.537 |
| REJECTION_FIRST | 363 | 1.45 | 1.48 | 0.0077 | -0.0134 | 0.496 |
| SWEEP_FIRST | 94 | 1.74 | 1.67 | 0.0196 | -0.0377 | 0.535 |
| BREAKOUT | 593 | 1.47 | 1.13 | 0.0389 | 0.0343 | 0.610 |
| ACCEPTANCE | 452 | 1.27 | 1.00 | 0.0427 | 0.0429 | 0.549 |
| FAILED_BREAKOUT | 227 | 1.39 | 1.43 | -0.0040 | 0.0008 | 0.522 |
| RETEST_HOLD | 165 | 1.27 | 1.05 | 0.0134 | 0.0258 | 0.565 |
| RETEST_FAIL | 131 | 1.35 | 1.43 | -0.0284 | -0.0008 | 0.568 |
| RECLAIM | 174 | 1.24 | 1.08 | -0.0159 | 0.0517 | 0.620 |

- Rejection | first touch by approach_speed_6bar_atr tercile (discovery cut-offs [2.1, 3.12]): LOW 0.745 (n 149), MID 0.549 (n 113), HIGH 0.314 (n 105)
- Rejection | first touch by pre_test_12bar_range_atr tercile (discovery cut-offs [4.12, 5.15]): LOW 0.688 (n 125), MID 0.527 (n 93), HIGH 0.438 (n 96)
- First touches 697: closed beyond on the touch bar 232, wick beyond and closed back (sweep) 95, touched without trading beyond 212.

### PDH_FROM_ABOVE

| Period | Sessions | Reached | First-touch bar (median) | Reject given touch | Sweep given touch | Breakout | Accept given breakout | Fail given breakout | Retest hold | Reclaim given fail | Close beyond | Bars to resolve |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | 381 | 0.711 | 0.0 | 0.476 | 0.210 | 0.635 | 0.678 | 0.446 | 0.564 | 0.824 | 0.399 | 1.0 |
| CONFIRMATION | 190 | 0.616 | 3.0 | 0.530 | 0.214 | 0.558 | 0.594 | 0.547 | 0.488 | 0.810 | 0.347 | 1.0 |
| HOLDOUT | 215 | 0.702 | 0.0 | 0.570 | 0.318 | 0.623 | 0.701 | 0.478 | 0.606 | 0.797 | 0.363 | 1.0 |
| ALL | 786 | 0.686 | 0.0 | 0.514 | 0.241 | 0.613 | 0.666 | 0.477 | 0.562 | 0.813 | 0.377 | 1.0 |

Observed versus placebo-level expectation:

| Quantity | Discovery | Confirmation | Holdout |
|---|---|---|---|
| REACH | 0.703 vs 0.706 (n 370) | 0.601 vs 0.654 (n 183) | 0.695 vs 0.670 (n 210) |
| CLOSE_BEYOND | 0.392 vs 0.397 (n 370) | 0.339 vs 0.362 (n 183) | 0.357 vs 0.376 (n 210) |
| REJECT_FIRST | 0.476 vs 0.473 (n 271) | 0.530 vs 0.478 (n 117) | 0.570 vs 0.466 (n 151) |
| SWEEP_FIRST | 0.210 vs 0.233 (n 271) | 0.214 vs 0.223 (n 117) | 0.318 vs 0.231 (n 151) |
| ACCEPT | 0.678 vs 0.701 (n 242) | 0.594 vs 0.695 (n 106) | 0.701 vs 0.692 (n 134) |
| FAIL | 0.446 vs 0.458 (n 242) | 0.547 vs 0.477 (n 106) | 0.478 vs 0.476 (n 134) |
| RETEST_HOLD | 0.564 vs 0.577 (n 110) | 0.488 vs 0.574 (n 43) | 0.606 vs 0.583 (n 66) |
| RECLAIM | 0.824 vs 0.830 (n 108) | 0.810 vs 0.810 (n 58) | 0.797 vs 0.831 (n 64) |

Next 12 bars after each event (oriented: positive = continuation through the level; MFE/MAE in units u):

| Event | n | MFE median | MAE median | Mean fwd return % (all) | Holdout mean % | Holdout share > 0 |
|---|---|---|---|---|---|---|
| FIRST_TOUCH | 539 | 2.14 | 1.45 | 0.0346 | 0.0111 | 0.530 |
| REJECTION_FIRST | 277 | 1.92 | 1.39 | 0.0451 | 0.0390 | 0.570 |
| SWEEP_FIRST | 130 | 2.03 | 1.58 | 0.0374 | 0.0610 | 0.562 |
| BREAKOUT | 479 | 2.12 | 1.62 | 0.0149 | 0.0077 | 0.489 |
| ACCEPTANCE | 319 | 1.94 | 1.61 | 0.0143 | -0.0106 | 0.430 |
| FAILED_BREAKOUT | 228 | 1.81 | 1.12 | 0.0288 | 0.0099 | 0.484 |
| RETEST_HOLD | 123 | 1.59 | 1.18 | 0.0429 | 0.0054 | 0.400 |
| RETEST_FAIL | 95 | 1.50 | 1.31 | 0.0041 | -0.0126 | 0.462 |
| RECLAIM | 187 | 1.81 | 1.40 | 0.0111 | -0.0044 | 0.471 |

- Rejection | first touch by approach_speed_6bar_atr tercile (discovery cut-offs [2.09, 3.12]): LOW 0.783 (n 69), MID 0.509 (n 53), HIGH 0.340 (n 47)
- Rejection | first touch by pre_test_12bar_range_atr tercile (discovery cut-offs [3.84, 5.34]): LOW 0.717 (n 46), MID 0.571 (n 49), HIGH 0.391 (n 46)
- First touches 539: closed beyond on the touch bar 213, wick beyond and closed back (sweep) 130, touched without trading beyond 99.

Hypothesis results:

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LE01 | PDH approached from below: first touch | WITH the condition's direction (continuation) | REJECTED | 0.0646 | -0.0071 | 0.0193 | 194 | 0.148 | 0.388 | -0.5808 | NET_NEGATIVE_AFTER_COSTS |
| LE02 | PDH approached from below: rejection on the first touch (close back on the opening side) | WITH the condition's direction (continuation) | REJECTED | 0.0418 | -0.0279 | -0.0145 | 114 | 0.735 | 0.998 | -0.6145 | NET_NEGATIVE_AFTER_COSTS |
| LE03 | PDH approached from below: sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.1091 | 0.0041 | -0.0375 | 43 | 0.782 | 1.000 | -0.6374 | NET_NEGATIVE_AFTER_COSTS |
| LE04 | PDH approached from below: first breakout close (close beyond by >= 0.25u) | WITH the condition's direction (continuation) | PROMISING | 0.0492 | 0.0322 | 0.0338 | 161 | 0.046 | 0.153 | -0.5662 | NET_NEGATIVE_AFTER_COSTS |
| LE05 | PDH approached from below: acceptance (breakout + 2 more closes beyond) | WITH the condition's direction (continuation) | REJECTED | 0.0532 | 0.0212 | 0.0455 | 124 | 0.162 | 0.401 | -0.5546 | NET_NEGATIVE_AFTER_COSTS |
| LE06 | PDH approached from below: failed breakout (close back within 6 bars) | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0197 | -0.0321 | 0.0031 | 62 | 0.813 | 1.000 | -0.5969 | NET_NEGATIVE_AFTER_COSTS |
| LE07 | PDH approached from below: retest after acceptance that holds | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0029 | -0.0130 | 0.0266 | 46 | 0.231 | 0.526 | -0.5734 | NET_NEGATIVE_AFTER_COSTS |
| LE08 | PDH approached from below: retest after acceptance that fails | AGAINST the condition (reversal/fade) | REJECTED | 0.0425 | 0.0053 | -0.0084 | 37 | 0.951 | 1.000 | -0.6084 | NET_NEGATIVE_AFTER_COSTS |
| LE09 | PDH approached from below: reclaim after a failed breakout | AGAINST the condition (reversal/fade) | REJECTED | 0.0764 | -0.0363 | -0.0536 | 44 | 0.976 | 1.000 | -0.6537 | NET_NEGATIVE_AFTER_COSTS |
| LE10 | PDH approached from below: second touch episode | AGAINST the condition (reversal/fade) | REJECTED | 0.0382 | -0.0385 | -0.0195 | 58 | 0.881 | 1.000 | -0.6195 | NET_NEGATIVE_AFTER_COSTS |
| LE11 | PDH approached from below: third or later touch episode | AGAINST the condition (reversal/fade) | INSUFFICIENT_DATA | 0.0487 | -0.0391 | -0.0378 | 17 | 0.693 | 0.972 | -0.6378 | NET_NEGATIVE_AFTER_COSTS |
| LE23 | PDH approached from above (open above PDH): first touch | WITH the condition's direction (continuation) | REJECTED | 0.0348 | 0.0726 | 0.0074 | 147 | 0.345 | 0.646 | -0.5926 | NET_NEGATIVE_AFTER_COSTS |
| LE24 | PDH approached from above (open above PDH): rejection on the first touch (close back on the opening side) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0326 | 0.0819 | 0.0370 | 85 | 0.139 | 0.377 | -0.5630 | NET_NEGATIVE_AFTER_COSTS |
| LE25 | PDH approached from above (open above PDH): sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0283 | -0.0137 | 0.0596 | 48 | 0.235 | 0.526 | -0.5404 | NET_NEGATIVE_AFTER_COSTS |
| LE26 | PDH approached from above (open above PDH): first breakout close (close beyond by >= 0.25u) | WITH the condition's direction (continuation) | REJECTED | 0.0244 | -0.0017 | 0.0073 | 126 | 0.763 | 1.000 | -0.5927 | NET_NEGATIVE_AFTER_COSTS |
| LE27 | PDH approached from above (open above PDH): failed breakout (close back within 6 bars) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0310 | 0.0493 | 0.0104 | 61 | 0.696 | 0.972 | -0.5896 | NET_NEGATIVE_AFTER_COSTS |
| LP01 | PDH approached from below: probability the level is reached versus placebo levels | positive | REJECTED | 0.0090 | 0.0136 | 0.0258 | 573 | 0.050 | 0.162 | n/a | NOT_TRADE_LIKE |
| LP02 | PDH approached from below: probability the session closes beyond the level versus placebo levels | positive | REJECTED | 0.0047 | 0.0247 | 0.0122 | 573 | 0.195 | 0.454 | n/a | NOT_TRADE_LIKE |
| LP03 | PDH approached from below: rejection rate on the first touch versus placebo levels | negative | REJECTED | -0.0489 | 0.0340 | 0.0474 | 218 | 0.910 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP04 | PDH approached from below: sweep rate on the first touch versus placebo levels | negative | REJECTED | -0.0471 | -0.0604 | 0.0325 | 218 | 0.873 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP05 | PDH approached from below: acceptance rate after a breakout versus placebo levels | positive | PROMISING | 0.0710 | 0.0037 | 0.0701 | 184 | 0.009 | 0.038 | n/a | NOT_TRADE_LIKE |
| LP06 | PDH approached from below: failure rate after a breakout versus placebo levels | negative | EXPLORATORY | -0.1058 | 0.0392 | -0.0927 | 184 | 0.007 | 0.033 | n/a | NOT_TRADE_LIKE |
| LP07 | PDH approached from below: hold rate of retests after acceptance versus placebo levels | positive | INSUFFICIENT_DATA | 0.0451 | -0.0622 | -0.0690 | 92 | 0.911 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP08 | PDH approached from below: reclaim rate after a failed breakout versus placebo levels | negative | INSUFFICIENT_DATA | -0.0296 | 0.0409 | -0.0436 | 68 | 0.237 | 0.526 | n/a | NOT_TRADE_LIKE |
| LP23 | PDH approached from above (open above PDH): probability the level is reached versus placebo levels | negative | REJECTED | -0.0034 | -0.0527 | 0.0252 | 210 | 0.839 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP24 | PDH approached from above (open above PDH): rejection rate on the first touch versus placebo levels | positive | PROMISING | 0.0031 | 0.0518 | 0.1032 | 151 | 0.012 | 0.051 | n/a | NOT_TRADE_LIKE |
| LP25 | PDH approached from above (open above PDH): failure rate after a breakout versus placebo levels | negative | REJECTED | -0.0120 | 0.0700 | 0.0013 | 134 | 0.514 | 0.843 | n/a | NOT_TRADE_LIKE |
| LT01 | PDH approached from below: does rejection change with repeated touches beyond placebo levels' own touch-number pattern? | positive | REJECTED | 0.0346 | 0.0493 | -0.0418 | 322 | 0.805 | 1.000 | n/a | NOT_TRADE_LIKE |

## 6. PDL results (and PDH/PDL symmetry)

### PDL_FROM_ABOVE

| Period | Sessions | Reached | First-touch bar (median) | Reject given touch | Sweep given touch | Breakout | Accept given breakout | Fail given breakout | Retest hold | Reclaim given fail | Close beyond | Bars to resolve |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | 1,196 | 0.410 | 10.0 | 0.480 | 0.202 | 0.367 | 0.654 | 0.478 | 0.497 | 0.767 | 0.229 | 1.0 |
| CONFIRMATION | 471 | 0.340 | 8.0 | 0.444 | 0.181 | 0.312 | 0.660 | 0.558 | 0.583 | 0.707 | 0.176 | 1.0 |
| HOLDOUT | 695 | 0.373 | 8.0 | 0.456 | 0.181 | 0.329 | 0.694 | 0.493 | 0.477 | 0.779 | 0.204 | 1.0 |
| ALL | 2,362 | 0.385 | 9.0 | 0.466 | 0.193 | 0.345 | 0.666 | 0.497 | 0.509 | 0.758 | 0.211 | 1.0 |

Observed versus placebo-level expectation:

| Quantity | Discovery | Confirmation | Holdout |
|---|---|---|---|
| REACH | 0.407 vs 0.402 (n 1191) | 0.337 vs 0.356 (n 469) | 0.369 vs 0.390 (n 691) |
| CLOSE_BEYOND | 0.229 vs 0.219 (n 1191) | 0.173 vs 0.190 (n 469) | 0.201 vs 0.214 (n 691) |
| REJECT_FIRST | 0.480 vs 0.506 (n 490) | 0.444 vs 0.513 (n 160) | 0.456 vs 0.510 (n 259) |
| SWEEP_FIRST | 0.202 vs 0.204 (n 490) | 0.181 vs 0.206 (n 160) | 0.181 vs 0.209 (n 259) |
| ACCEPT | 0.654 vs 0.667 (n 439) | 0.660 vs 0.668 (n 147) | 0.694 vs 0.663 (n 229) |
| FAIL | 0.478 vs 0.500 (n 439) | 0.558 vs 0.506 (n 147) | 0.493 vs 0.499 (n 229) |
| RETEST_HOLD | 0.497 vs 0.577 (n 169) | 0.583 vs 0.573 (n 72) | 0.477 vs 0.580 (n 109) |
| RECLAIM | 0.767 vs 0.797 (n 210) | 0.707 vs 0.807 (n 82) | 0.779 vs 0.801 (n 113) |

Next 12 bars after each event (oriented: positive = continuation through the level; MFE/MAE in units u):

| Event | n | MFE median | MAE median | Mean fwd return % (all) | Holdout mean % | Holdout share > 0 |
|---|---|---|---|---|---|---|
| FIRST_TOUCH | 904 | 2.09 | 1.64 | 0.0209 | 0.0146 | 0.531 |
| REJECTION_FIRST | 422 | 2.02 | 1.64 | 0.0258 | -0.0043 | 0.508 |
| SWEEP_FIRST | 174 | 2.04 | 1.89 | 0.0160 | -0.0345 | 0.489 |
| BREAKOUT | 809 | 1.85 | 1.61 | -0.0052 | 0.0079 | 0.535 |
| ACCEPTANCE | 541 | 1.70 | 1.53 | -0.0118 | -0.0044 | 0.503 |
| FAILED_BREAKOUT | 401 | 1.58 | 1.64 | -0.0076 | 0.0150 | 0.509 |
| RETEST_HOLD | 176 | 1.31 | 1.68 | -0.0350 | -0.0040 | 0.519 |
| RETEST_FAIL | 169 | 1.57 | 1.52 | -0.0300 | 0.0208 | 0.561 |
| RECLAIM | 307 | 1.49 | 1.54 | -0.0076 | -0.0289 | 0.477 |

- Rejection | first touch by approach_speed_6bar_atr tercile (discovery cut-offs [2.28, 3.53]): LOW 0.634 (n 186), MID 0.418 (n 177), HIGH 0.315 (n 149)
- Rejection | first touch by pre_test_12bar_range_atr tercile (discovery cut-offs [4.4, 5.77]): LOW 0.562 (n 144), MID 0.447 (n 150), HIGH 0.421 (n 133)
- First touches 909: closed beyond on the touch bar 385, wick beyond and closed back (sweep) 175, touched without trading beyond 190.

### PDL_FROM_BELOW

| Period | Sessions | Reached | First-touch bar (median) | Reject given touch | Sweep given touch | Breakout | Accept given breakout | Fail given breakout | Retest hold | Reclaim given fail | Close beyond | Bars to resolve |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | 145 | 0.538 | 1.0 | 0.513 | 0.231 | 0.462 | 0.582 | 0.597 | 0.567 | 0.750 | 0.303 | 1.0 |
| CONFIRMATION | 64 | 0.609 | 5.0 | 0.667 | 0.385 | 0.531 | 0.794 | 0.500 | 0.450 | 0.765 | 0.266 | 2.0 |
| HOLDOUT | 107 | 0.701 | 0.0 | 0.493 | 0.227 | 0.654 | 0.729 | 0.443 | 0.541 | 0.774 | 0.364 | 1.0 |
| ALL | 316 | 0.608 | 1.0 | 0.536 | 0.260 | 0.541 | 0.684 | 0.515 | 0.529 | 0.761 | 0.316 | 1.0 |

Observed versus placebo-level expectation:

| Quantity | Discovery | Confirmation | Holdout |
|---|---|---|---|
| REACH | 0.535 vs 0.487 (n 142) | 0.597 vs 0.422 (n 62) | 0.683 vs 0.510 (n 101) |
| CLOSE_BEYOND | 0.310 vs 0.260 (n 142) | 0.258 vs 0.227 (n 62) | 0.356 vs 0.274 (n 101) |
| REJECT_FIRST | 0.513 vs 0.523 (n 78) | 0.667 vs 0.537 (n 39) | 0.493 vs 0.498 (n 75) |
| SWEEP_FIRST | 0.231 vs 0.193 (n 78) | 0.385 vs 0.162 (n 39) | 0.227 vs 0.195 (n 75) |
| ACCEPT | 0.582 vs 0.712 (n 67) | 0.794 vs 0.718 (n 34) | 0.729 vs 0.719 (n 70) |
| FAIL | 0.597 vs 0.460 (n 67) | 0.500 vs 0.464 (n 34) | 0.443 vs 0.457 (n 70) |
| RETEST_HOLD | 0.567 vs 0.559 (n 30) | 0.450 vs 0.572 (n 20) | 0.541 vs 0.589 (n 37) |
| RECLAIM | 0.750 vs 0.781 (n 40) | 0.765 vs 0.795 (n 17) | 0.774 vs 0.808 (n 31) |

Next 12 bars after each event (oriented: positive = continuation through the level; MFE/MAE in units u):

| Event | n | MFE median | MAE median | Mean fwd return % (all) | Holdout mean % | Holdout share > 0 |
|---|---|---|---|---|---|---|
| FIRST_TOUCH | 192 | 2.26 | 1.79 | 0.0291 | 0.0424 | 0.587 |
| REJECTION_FIRST | 103 | 2.23 | 1.61 | 0.0263 | 0.0675 | 0.649 |
| SWEEP_FIRST | 50 | 3.05 | 1.67 | 0.0910 | 0.1407 | 0.706 |
| BREAKOUT | 171 | 2.09 | 1.92 | -0.0195 | 0.0133 | 0.586 |
| ACCEPTANCE | 117 | 2.03 | 1.61 | 0.0125 | 0.0261 | 0.588 |
| FAILED_BREAKOUT | 87 | 1.81 | 1.61 | 0.0481 | 0.0545 | 0.677 |
| RETEST_HOLD | 45 | 1.24 | 1.81 | -0.0163 | -0.0412 | 0.526 |
| RETEST_FAIL | 40 | 1.64 | 1.62 | 0.0683 | 0.0929 | 0.647 |
| RECLAIM | 67 | 2.11 | 1.66 | 0.0344 | -0.0097 | 0.458 |

- Rejection | first touch by approach_speed_6bar_atr tercile (discovery cut-offs [2.13, 3.3]): LOW 0.812 (n 32), MID 0.348 (n 23), HIGH 0.429 (n 14)
- First touches 192: closed beyond on the touch bar 66, wick beyond and closed back (sweep) 50, touched without trading beyond 34.

Hypothesis results:

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LE12 | PDL approached from above: first touch | WITH the condition's direction (continuation) | REJECTED | 0.0267 | -0.0088 | 0.0148 | 235 | 0.185 | 0.444 | -0.5852 | NET_NEGATIVE_AFTER_COSTS |
| LE13 | PDL approached from above: rejection on the first touch (close back on the opening side) | WITH the condition's direction (continuation) | REJECTED | 0.0291 | 0.0186 | -0.0070 | 108 | 0.623 | 0.897 | -0.6070 | NET_NEGATIVE_AFTER_COSTS |
| LE14 | PDL approached from above: sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | REJECTED | 0.0269 | 0.0307 | -0.0439 | 42 | 0.903 | 1.000 | -0.6440 | NET_NEGATIVE_AFTER_COSTS |
| LE15 | PDL approached from above: first breakout close (close beyond by >= 0.25u) | AGAINST the condition (reversal/fade) | REJECTED | 0.0102 | 0.0282 | -0.0121 | 200 | 0.911 | 1.000 | -0.6121 | NET_NEGATIVE_AFTER_COSTS |
| LE16 | PDL approached from above: acceptance (breakout + 2 more closes beyond) | AGAINST the condition (reversal/fade) | REJECTED | 0.0315 | -0.0043 | -0.0014 | 143 | 0.748 | 0.998 | -0.6014 | NET_NEGATIVE_AFTER_COSTS |
| LE17 | PDL approached from above: failed breakout (close back within 6 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0045 | 0.0475 | -0.0150 | 97 | 0.746 | 0.998 | -0.6150 | NET_NEGATIVE_AFTER_COSTS |
| LE18 | PDL approached from above: retest after acceptance that holds | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0704 | 0.0280 | 0.0081 | 42 | 0.561 | 0.881 | -0.5919 | NET_NEGATIVE_AFTER_COSTS |
| LE19 | PDL approached from above: retest after acceptance that fails | AGAINST the condition (reversal/fade) | REJECTED | 0.0646 | 0.0254 | -0.0163 | 50 | 0.874 | 1.000 | -0.6163 | NET_NEGATIVE_AFTER_COSTS |
| LE20 | PDL approached from above: reclaim after a failed breakout | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0250 | -0.0234 | 0.0313 | 75 | 0.322 | 0.634 | -0.5687 | NET_NEGATIVE_AFTER_COSTS |
| LE21 | PDL approached from above: second touch episode | WITH the condition's direction (continuation) | EXPLORATORY | 0.0133 | 0.0159 | 0.0277 | 97 | 0.271 | 0.587 | -0.5723 | NET_NEGATIVE_AFTER_COSTS |
| LE22 | PDL approached from above: third or later touch episode | AGAINST the condition (reversal/fade) | INSUFFICIENT_DATA | 0.0175 | -0.0214 | -0.0081 | 31 | 0.577 | 0.881 | -0.6080 | NET_NEGATIVE_AFTER_COSTS |
| LE28 | PDL approached from below (open below PDL): first touch | WITH the condition's direction (continuation) | EXPLORATORY | 0.0457 | -0.0235 | 0.0428 | 75 | 0.110 | 0.324 | -0.5572 | NET_NEGATIVE_AFTER_COSTS |
| LE29 | PDL approached from below (open below PDL): rejection on the first touch (close back on the opening side) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0033 | 0.0014 | 0.0685 | 37 | 0.120 | 0.336 | -0.5316 | NET_NEGATIVE_AFTER_COSTS |
| LE30 | PDL approached from below (open below PDL): sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0632 | 0.0649 | 0.1410 | 17 | 0.072 | 0.225 | -0.4591 | NET_NEGATIVE_AFTER_COSTS |
| LE31 | PDL approached from below (open below PDL): first breakout close (close beyond by >= 0.25u) | AGAINST the condition (reversal/fade) | REJECTED | 0.0520 | 0.0092 | -0.0079 | 68 | 0.863 | 1.000 | -0.6079 | NET_NEGATIVE_AFTER_COSTS |
| LE32 | PDL approached from below (open below PDL): failed breakout (close back within 6 bars) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0930 | -0.0470 | 0.0561 | 31 | 0.170 | 0.414 | -0.5440 | NET_NEGATIVE_AFTER_COSTS |
| LP09 | PDL approached from above: probability the level is reached versus placebo levels | positive | REJECTED | 0.0048 | -0.0195 | -0.0213 | 691 | 0.919 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP10 | PDL approached from above: probability the session closes beyond the level versus placebo levels | positive | REJECTED | 0.0101 | -0.0172 | -0.0131 | 691 | 0.837 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP11 | PDL approached from above: rejection rate on the first touch versus placebo levels | negative | PROMISING | -0.0268 | -0.0690 | -0.0539 | 259 | 0.032 | 0.119 | n/a | NOT_TRADE_LIKE |
| LP12 | PDL approached from above: sweep rate on the first touch versus placebo levels | negative | EXPLORATORY | -0.0024 | -0.0252 | -0.0274 | 259 | 0.116 | 0.334 | n/a | NOT_TRADE_LIKE |
| LP13 | PDL approached from above: acceptance rate after a breakout versus placebo levels | negative | REJECTED | -0.0135 | -0.0077 | 0.0317 | 229 | 0.859 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP14 | PDL approached from above: failure rate after a breakout versus placebo levels | negative | EXPLORATORY | -0.0213 | 0.0519 | -0.0059 | 229 | 0.427 | 0.741 | n/a | NOT_TRADE_LIKE |
| LP15 | PDL approached from above: hold rate of retests after acceptance versus placebo levels | negative | INSUFFICIENT_DATA | -0.0795 | 0.0108 | -0.1032 | 109 | 0.012 | 0.051 | n/a | NOT_TRADE_LIKE |
| LP16 | PDL approached from above: reclaim rate after a failed breakout versus placebo levels | negative | INSUFFICIENT_DATA | -0.0305 | -0.0994 | -0.0224 | 113 | 0.296 | 0.615 | n/a | NOT_TRADE_LIKE |
| LP26 | PDL approached from below (open below PDL): probability the level is reached versus placebo levels | positive | INSUFFICIENT_DATA | 0.0485 | 0.1744 | 0.1733 | 101 | 9.97e-06 | 5.13e-05 | n/a | NOT_TRADE_LIKE |
| LP27 | PDL approached from below (open below PDL): rejection rate on the first touch versus placebo levels | negative | INSUFFICIENT_DATA | -0.0103 | 0.1295 | -0.0043 | 75 | 0.464 | 0.787 | n/a | NOT_TRADE_LIKE |
| LP28 | PDL approached from below (open below PDL): failure rate after a breakout versus placebo levels | positive | INSUFFICIENT_DATA | 0.1366 | 0.0358 | -0.0142 | 70 | 0.578 | 0.881 | n/a | NOT_TRADE_LIKE |
| LS01 | PDH versus PDL symmetry: placebo-adjusted probability the level is reached | positive | PROMISING | 0.0042 | 0.0330 | 0.0471 | 1,264 | 0.040 | 0.138 | n/a | NOT_TRADE_LIKE |
| LS02 | PDH versus PDL symmetry: placebo-adjusted rejection rate on the first touch | negative | REJECTED | -0.0220 | 0.1031 | 0.1013 | 477 | 0.985 | 1.000 | n/a | NOT_TRADE_LIKE |
| LS03 | PDH versus PDL symmetry: placebo-adjusted sweep rate on the first touch | negative | REJECTED | -0.0447 | -0.0353 | 0.0599 | 477 | 0.955 | 1.000 | n/a | NOT_TRADE_LIKE |
| LS04 | PDH versus PDL symmetry: placebo-adjusted acceptance rate after a breakout | positive | REJECTED | 0.0845 | 0.0114 | 0.0384 | 413 | 0.190 | 0.449 | n/a | NOT_TRADE_LIKE |
| LS05 | PDH versus PDL symmetry: placebo-adjusted failure rate after a breakout | negative | PROMISING | -0.0844 | -0.0128 | -0.0868 | 413 | 0.037 | 0.134 | n/a | NOT_TRADE_LIKE |
| LT02 | PDL approached from above: does rejection change with repeated touches beyond placebo levels' own touch-number pattern? | positive | REJECTED | 0.0253 | 0.0188 | 0.0163 | 419 | 0.330 | 0.634 | n/a | NOT_TRADE_LIKE |

## 7. Previous-range midpoint results

### MID

| Period | Sessions | Reached | First-touch bar (median) | Reject given touch | Sweep given touch | Breakout | Accept given breakout | Fail given breakout | Retest hold | Reclaim given fail | Close beyond | Bars to resolve |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | 1,327 | 0.519 | 3.0 | 0.483 | 0.197 | 0.444 | 0.679 | 0.487 | 0.548 | 0.794 | 0.286 | 1.0 |
| CONFIRMATION | 534 | 0.491 | 7.0 | 0.527 | 0.210 | 0.419 | 0.728 | 0.438 | 0.642 | 0.796 | 0.243 | 1.0 |
| HOLDOUT | 797 | 0.540 | 2.0 | 0.537 | 0.216 | 0.454 | 0.707 | 0.481 | 0.550 | 0.759 | 0.272 | 1.0 |
| ALL | 2,658 | 0.520 | 3.0 | 0.508 | 0.206 | 0.442 | 0.697 | 0.476 | 0.569 | 0.784 | 0.273 | 1.0 |

Observed versus placebo-level expectation:

| Quantity | Discovery | Confirmation | Holdout |
|---|---|---|---|
| REACH | 0.511 vs 0.520 (n 1302) | 0.478 vs 0.470 (n 521) | 0.533 vs 0.494 (n 786) |
| CLOSE_BEYOND | 0.281 vs 0.283 (n 1302) | 0.240 vs 0.255 (n 521) | 0.267 vs 0.273 (n 786) |
| REJECT_FIRST | 0.483 vs 0.511 (n 689) | 0.527 vs 0.504 (n 262) | 0.537 vs 0.501 (n 430) |
| SWEEP_FIRST | 0.197 vs 0.204 (n 689) | 0.210 vs 0.192 (n 262) | 0.216 vs 0.203 (n 430) |
| ACCEPT | 0.679 vs 0.698 (n 589) | 0.728 vs 0.692 (n 224) | 0.707 vs 0.702 (n 362) |
| FAIL | 0.487 vs 0.471 (n 589) | 0.438 vs 0.487 (n 224) | 0.481 vs 0.468 (n 362) |
| RETEST_HOLD | 0.548 vs 0.570 (n 279) | 0.642 vs 0.570 (n 123) | 0.550 vs 0.584 (n 189) |
| RECLAIM | 0.794 vs 0.799 (n 287) | 0.796 vs 0.806 (n 98) | 0.759 vs 0.792 (n 174) |

Next 12 bars after each event (oriented: positive = continuation through the level; MFE/MAE in units u):

| Event | n | MFE median | MAE median | Mean fwd return % (all) | Holdout mean % | Holdout share > 0 |
|---|---|---|---|---|---|---|
| FIRST_TOUCH | 1,377 | 1.78 | 1.67 | 0.0015 | -0.0020 | 0.500 |
| REJECTION_FIRST | 701 | 1.66 | 1.67 | -0.0029 | -0.0101 | 0.489 |
| SWEEP_FIRST | 284 | 2.11 | 1.90 | 0.0178 | 0.0214 | 0.538 |
| BREAKOUT | 1,167 | 1.73 | 1.51 | 0.0195 | 0.0026 | 0.468 |
| ACCEPTANCE | 815 | 1.62 | 1.46 | 0.0210 | -0.0025 | 0.488 |
| FAILED_BREAKOUT | 557 | 1.50 | 1.45 | 0.0022 | -0.0042 | 0.477 |
| RETEST_HOLD | 334 | 1.37 | 1.17 | 0.0068 | -0.0378 | 0.408 |
| RETEST_FAIL | 254 | 1.45 | 1.33 | 0.0422 | 0.0438 | 0.548 |
| RECLAIM | 432 | 1.58 | 1.40 | 0.0253 | -0.0030 | 0.492 |

- Rejection | first touch by approach_speed_6bar_atr tercile (discovery cut-offs [2.14, 3.3]): LOW 0.716 (n 229), MID 0.495 (n 206), HIGH 0.330 (n 188)
- Rejection | first touch by pre_test_12bar_range_atr tercile (discovery cut-offs [4.17, 5.52]): LOW 0.686 (n 172), MID 0.464 (n 181), HIGH 0.414 (n 152)
- First touches 1381: closed beyond on the touch bar 480, wick beyond and closed back (sweep) 284, touched without trading beyond 297.

Hypothesis results:

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LE33 | previous-range midpoint (either side): first touch | AGAINST the condition (reversal/fade) | REJECTED | 0.0085 | -0.0117 | 0.0058 | 404 | 0.364 | 0.663 | -0.5942 | NET_NEGATIVE_AFTER_COSTS |
| LE34 | previous-range midpoint (either side): rejection on the first touch (close back on the opening side) | AGAINST the condition (reversal/fade) | REJECTED | 0.0206 | -0.0298 | 0.0124 | 222 | 0.273 | 0.587 | -0.5875 | NET_NEGATIVE_AFTER_COSTS |
| LE35 | previous-range midpoint (either side): first breakout close (close beyond by >= 0.25u) | WITH the condition's direction (continuation) | REJECTED | 0.0141 | 0.0427 | -0.0009 | 335 | 0.905 | 1.000 | -0.6009 | NET_NEGATIVE_AFTER_COSTS |
| LE36 | previous-range midpoint (either side): acceptance (breakout + 2 more closes beyond) | WITH the condition's direction (continuation) | REJECTED | 0.0339 | 0.0278 | -0.0048 | 235 | 0.614 | 0.893 | -0.6048 | NET_NEGATIVE_AFTER_COSTS |
| LE37 | previous-range midpoint (either side): failed breakout (close back within 6 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0013 | -0.0201 | 0.0065 | 164 | 0.380 | 0.676 | -0.5935 | NET_NEGATIVE_AFTER_COSTS |
| LE38 | previous-range midpoint (either side): second touch episode | WITH the condition's direction (continuation) | REJECTED | 0.0230 | 0.0951 | 0.0195 | 160 | 0.594 | 0.881 | -0.5805 | NET_NEGATIVE_AFTER_COSTS |
| LP17 | previous-range midpoint (either side): probability the level is reached versus placebo levels | negative | REJECTED | -0.0091 | 0.0082 | 0.0388 | 786 | 0.993 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP18 | previous-range midpoint (either side): rejection rate on the first touch versus placebo levels | negative | REJECTED | -0.0273 | 0.0231 | 0.0357 | 430 | 0.958 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP19 | previous-range midpoint (either side): acceptance rate after a breakout versus placebo levels | negative | REJECTED | -0.0190 | 0.0361 | 0.0054 | 362 | 0.584 | 0.881 | n/a | NOT_TRADE_LIKE |
| LP20 | previous-range midpoint (either side): failure rate after a breakout versus placebo levels | positive | REJECTED | 0.0164 | -0.0494 | 0.0123 | 362 | 0.326 | 0.634 | n/a | NOT_TRADE_LIKE |
| LP21 | previous-range midpoint (either side): number of close-crossings versus placebo levels | negative | REJECTED | -0.0757 | 0.0084 | 0.1581 | 786 | 0.922 | 1.000 | n/a | NOT_TRADE_LIKE |
| LP22 | previous-range midpoint (either side): fraction of bars closing beyond the level versus placebo levels | negative | REJECTED | -0.0158 | -0.0144 | 0.0004 | 786 | 0.515 | 0.843 | n/a | NOT_TRADE_LIKE |
| LT03 | previous-range midpoint (either side): does rejection change with repeated touches beyond placebo levels' own touch-number pattern? | positive | REJECTED | 0.0292 | -0.0547 | -0.0144 | 678 | 0.702 | 0.972 | n/a | NOT_TRADE_LIKE |

## 8. Opening position relative to the previous range

Near-level tolerance band: 0.1 x u (ATR).

**ALL**

| Class | Sessions | Reach PDH | Reach MID | Reach PDL | Bars to PDH | Bars to MID | Bars to PDL | Close above PDH / PDH-MID / MID-PDL / below PDL | O-C return % | First-hour % | |Gap| median % | Range median % | Max up (u) | Max down (u) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OPEN_ABOVE_PDH | 786 | 0.686 | 0.308 | 0.154 | 0 | 22 | 45 | 0.62/0.22/0.07/0.09 | -0.0981 | -0.0525 | 0.411 | 0.833 | 3.2 | 4.9 |
| OPEN_AT_PDH | 35 | 1.000 | 0.543 | 0.229 | 0 | 5 | 18 | 0.20/0.43/0.26/0.11 | -0.2727 | -0.1410 | 0.171 | 0.851 | 2.6 | 5.7 |
| OPEN_BETWEEN_PDH_AND_MID | 811 | 0.640 | 0.723 | 0.326 | 2 | 0 | 28 | 0.33/0.28/0.21/0.18 | -0.0798 | -0.0490 | 0.194 | 0.890 | 3.5 | 4.8 |
| OPEN_AT_MID | 36 | 0.417 | 1.000 | 0.444 | 11 | 0 | 42 | 0.28/0.19/0.22/0.31 | -0.0120 | -0.0073 | 0.137 | 0.953 | 3.4 | 3.6 |
| OPEN_BETWEEN_MID_AND_PDL | 694 | 0.192 | 0.628 | 0.720 | 43 | 2 | 1 | 0.12/0.20/0.29/0.39 | -0.0654 | -0.0973 | 0.159 | 0.951 | 3.3 | 4.9 |
| OPEN_AT_PDL | 16 | 0.188 | 0.688 | 1.000 | 48 | 11 | 0 | 0.19/0.00/0.44/0.38 | 0.2412 | 0.0406 | 0.287 | 0.976 | 6.0 | 4.3 |
| OPEN_BELOW_PDL | 316 | 0.085 | 0.275 | 0.608 | 47 | 29 | 1 | 0.04/0.11/0.16/0.68 | 0.0378 | 0.0158 | 0.492 | 1.074 | 4.9 | 4.2 |

**HOLDOUT**

| Class | Sessions | Reach PDH | Reach MID | Reach PDL | Bars to PDH | Bars to MID | Bars to PDL | Close above PDH / PDH-MID / MID-PDL / below PDL | O-C return % | First-hour % | |Gap| median % | Range median % | Max up (u) | Max down (u) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OPEN_ABOVE_PDH | 215 | 0.702 | 0.274 | 0.121 | 0 | 18 | 38 | 0.64/0.21/0.09/0.07 | -0.0687 | -0.0770 | 0.371 | 0.689 | 3.0 | 5.2 |
| OPEN_AT_PDH | 6 | 1.000 | 0.167 | 0.167 | 0 | 50 | 50 | 0.17/0.67/0.00/0.17 | -0.1542 | -0.0870 | 0.209 | 0.787 | 3.0 | 3.6 |
| OPEN_BETWEEN_PDH_AND_MID | 256 | 0.633 | 0.734 | 0.336 | 2 | 0 | 20 | 0.32/0.31/0.19/0.18 | -0.0512 | -0.0493 | 0.135 | 0.785 | 3.6 | 5.1 |
| OPEN_AT_MID | 9 | 0.444 | 1.000 | 0.333 | 6 | 0 | 52 | 0.33/0.22/0.22/0.22 | 0.1071 | 0.0881 | 0.184 | 0.822 | 3.6 | 2.4 |
| OPEN_BETWEEN_MID_AND_PDL | 209 | 0.196 | 0.679 | 0.684 | 39 | 1 | 2 | 0.10/0.21/0.32/0.37 | -0.0397 | -0.0591 | 0.139 | 0.837 | 3.8 | 4.6 |
| OPEN_AT_PDL | 4 | 0.250 | 0.750 | 1.000 | 50 | 42 | 0 | 0.25/0.00/0.50/0.25 | 0.2509 | 0.1242 | 0.206 | 0.782 | 6.1 | 3.8 |
| OPEN_BELOW_PDL | 107 | 0.093 | 0.346 | 0.701 | 20 | 22 | 0 | 0.06/0.15/0.16/0.64 | 0.0995 | 0.0872 | 0.366 | 0.933 | 6.1 | 4.2 |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MO01 | OPEN_ABOVE_PDH: probability the session closes beyond the level for PDH versus placebo levels | negative | EXPLORATORY | -0.0052 | -0.0229 | -0.0189 | 210 | 0.299 | 0.615 | n/a | NOT_TRADE_LIKE |
| MO02 | OPEN_ABOVE_PDH: probability the level is reached for MID versus placebo levels | negative | EXPLORATORY | -0.0183 | -0.0183 | -0.0296 | 215 | 0.156 | 0.395 | n/a | NOT_TRADE_LIKE |
| MO03 | OPEN_BELOW_PDL: probability the session closes beyond the level for PDL versus placebo levels | positive | INSUFFICIENT_DATA | 0.0500 | 0.0312 | 0.0823 | 101 | 0.050 | 0.162 | n/a | NOT_TRADE_LIKE |
| MO04 | OPEN_BELOW_PDL: probability the level is reached for MID versus placebo levels | positive | INSUFFICIENT_DATA | 0.0846 | 0.0331 | 0.1588 | 107 | 0.000211 | 0.001 | n/a | NOT_TRADE_LIKE |
| MO05 | OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDH versus placebo levels | positive | PROMISING | 0.0424 | 0.0474 | 0.0471 | 244 | 0.040 | 0.138 | n/a | NOT_TRADE_LIKE |
| MO06 | OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for MID versus placebo levels | negative | REJECTED | -0.0165 | -0.0254 | 0.0038 | 248 | 0.558 | 0.881 | n/a | NOT_TRADE_LIKE |
| MO07 | OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDL versus placebo levels | negative | EXPLORATORY | -0.0260 | -0.0537 | -0.0137 | 256 | 0.314 | 0.634 | n/a | NOT_TRADE_LIKE |
| MO08 | OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for PDL versus placebo levels | positive | REJECTED | 0.0461 | -0.0021 | -0.0256 | 205 | 0.825 | 1.000 | n/a | NOT_TRADE_LIKE |
| MO09 | OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for MID versus placebo levels | negative | REJECTED | -0.0351 | 0.0291 | 0.0926 | 206 | 1.000 | 1.000 | n/a | NOT_TRADE_LIKE |
| MO10 | OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for PDH versus placebo levels | negative | EXPLORATORY | -0.0355 | -0.0120 | -0.0036 | 209 | 0.440 | 0.755 | n/a | NOT_TRADE_LIKE |
| MO11 | OPEN_ABOVE_PDH: session open-to-close return | negative | PROMISING | -0.1173 | -0.0929 | -0.0687 | 215 | 0.019 | 0.078 | n/a | NOT_TRADE_LIKE |
| MO12 | OPEN_BETWEEN_PDH_AND_MID: session open-to-close return | negative | EXPLORATORY | -0.1156 | -0.0252 | -0.0512 | 256 | 0.089 | 0.268 | n/a | NOT_TRADE_LIKE |
| MO13 | OPEN_BETWEEN_MID_AND_PDL: session open-to-close return | negative | EXPLORATORY | -0.0742 | -0.0832 | -0.0397 | 209 | 0.156 | 0.395 | n/a | NOT_TRADE_LIKE |
| MO14 | OPEN_BELOW_PDL: session open-to-close return | positive | INSUFFICIENT_DATA | 0.0250 | -0.0366 | 0.0995 | 107 | 0.089 | 0.268 | n/a | NOT_TRADE_LIKE |

## 9. False breakouts, sweeps and liquidity-trap proxies

Price-action proxies only. A SWEEP is a touch bar whose extreme trades beyond the level by >= 0.25u and closes back on the opening side; a FAILED_BREAKOUT is a close beyond by >= 0.25u followed by a close back within 6 bars.

| Approach | Sweep given touch (all) | Fail given breakout (all) | Holdout sweep | Placebo sweep | Holdout fail | Placebo fail | Fwd % after sweep (12 bars, continuation sign) | Fwd % after failed breakout |
|---|---|---|---|---|---|---|---|---|
| PDH_FROM_BELOW | 0.136 | 0.387 | 0.197 | 0.165 | 0.370 | 0.462 | 0.0196 | -0.0040 |
| PDH_FROM_ABOVE | 0.241 | 0.477 | 0.318 | 0.231 | 0.478 | 0.476 | 0.0374 | 0.0288 |
| PDL_FROM_ABOVE | 0.193 | 0.497 | 0.181 | 0.209 | 0.493 | 0.499 | 0.0160 | -0.0076 |
| PDL_FROM_BELOW | 0.260 | 0.515 | 0.227 | 0.195 | 0.443 | 0.457 | 0.0910 | 0.0481 |
| MID | 0.206 | 0.476 | 0.216 | 0.203 | 0.481 | 0.468 | 0.0178 | 0.0022 |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LE03 | PDH approached from below: sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.1091 | 0.0041 | -0.0375 | 43 | 0.782 | 1.000 | -0.6374 | NET_NEGATIVE_AFTER_COSTS |
| LE06 | PDH approached from below: failed breakout (close back within 6 bars) | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0197 | -0.0321 | 0.0031 | 62 | 0.813 | 1.000 | -0.5969 | NET_NEGATIVE_AFTER_COSTS |
| LE09 | PDH approached from below: reclaim after a failed breakout | AGAINST the condition (reversal/fade) | REJECTED | 0.0764 | -0.0363 | -0.0536 | 44 | 0.976 | 1.000 | -0.6537 | NET_NEGATIVE_AFTER_COSTS |
| LE14 | PDL approached from above: sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | REJECTED | 0.0269 | 0.0307 | -0.0439 | 42 | 0.903 | 1.000 | -0.6440 | NET_NEGATIVE_AFTER_COSTS |
| LE17 | PDL approached from above: failed breakout (close back within 6 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0045 | 0.0475 | -0.0150 | 97 | 0.746 | 0.998 | -0.6150 | NET_NEGATIVE_AFTER_COSTS |
| LE20 | PDL approached from above: reclaim after a failed breakout | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0250 | -0.0234 | 0.0313 | 75 | 0.322 | 0.634 | -0.5687 | NET_NEGATIVE_AFTER_COSTS |
| LE25 | PDH approached from above (open above PDH): sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0283 | -0.0137 | 0.0596 | 48 | 0.235 | 0.526 | -0.5404 | NET_NEGATIVE_AFTER_COSTS |
| LE27 | PDH approached from above (open above PDH): failed breakout (close back within 6 bars) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0310 | 0.0493 | 0.0104 | 61 | 0.696 | 0.972 | -0.5896 | NET_NEGATIVE_AFTER_COSTS |
| LE30 | PDL approached from below (open below PDL): sweep on the first touch (wick beyond by >= 0.25u, close back) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0632 | 0.0649 | 0.1410 | 17 | 0.072 | 0.225 | -0.4591 | NET_NEGATIVE_AFTER_COSTS |
| LE32 | PDL approached from below (open below PDL): failed breakout (close back within 6 bars) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0930 | -0.0470 | 0.0561 | 31 | 0.170 | 0.414 | -0.5440 | NET_NEGATIVE_AFTER_COSTS |
| LE37 | previous-range midpoint (either side): failed breakout (close back within 6 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0013 | -0.0201 | 0.0065 | 164 | 0.380 | 0.676 | -0.5935 | NET_NEGATIVE_AFTER_COSTS |
| MI03 | PDH from below or PDL from above: failed breakout (close back within 6 bars) within context 'vol_regime_HIGH' | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0395 | 0.0626 | 0.0377 | 43 | 0.380 | 0.676 | -0.5623 | NET_NEGATIVE_AFTER_COSTS |
| MI04 | PDH from below or PDL from above: sweep on the first touch (wick beyond by >= 0.25u, close back) within context 'after_opposite_level_visit' | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0106 | -0.1075 | -0.0280 | 10 | 0.629 | 0.897 | -0.6280 | NET_NEGATIVE_AFTER_COSTS |

## 10. Repeated touches and level memory

| Approach | Touch # | n | Rejection rate | Placebo expectation (same touch #) | 95% CI |
|---|---|---|---|---|---|
| PDH_FROM_BELOW | 1 | 697 | 0.525 | 0.529 | [0.488, 0.562] |
| PDH_FROM_BELOW | 2 | 227 | 0.555 | 0.595 | [0.49, 0.618] |
| PDH_FROM_BELOW | 3+ | 76 | 0.632 | 0.553 | [0.519, 0.731] |
| PDH_FROM_ABOVE | 1 | 539 | 0.514 | 0.472 | [0.472, 0.556] |
| PDH_FROM_ABOVE | 2 | 203 | 0.552 | 0.558 | [0.483, 0.619] |
| PDH_FROM_ABOVE | 3+ | 86 | 0.465 | 0.549 | [0.363, 0.57] |
| PDL_FROM_ABOVE | 1 | 909 | 0.466 | 0.508 | [0.434, 0.499] |
| PDL_FROM_ABOVE | 2 | 362 | 0.558 | 0.550 | [0.507, 0.608] |
| PDL_FROM_ABOVE | 3+ | 134 | 0.522 | 0.551 | [0.438, 0.605] |
| PDL_FROM_BELOW | 1 | 192 | 0.536 | 0.516 | [0.466, 0.606] |
| PDL_FROM_BELOW | 2 | 86 | 0.500 | 0.595 | [0.397, 0.603] |
| PDL_FROM_BELOW | 3+ | 33 | 0.606 | 0.561 | [0.437, 0.753] |
| MID | 1 | 1,381 | 0.508 | 0.506 | [0.482, 0.535] |
| MID | 2 | 534 | 0.541 | 0.571 | [0.499, 0.583] |
| MID | 3+ | 193 | 0.585 | 0.550 | [0.515, 0.653] |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LE10 | PDH approached from below: second touch episode | AGAINST the condition (reversal/fade) | REJECTED | 0.0382 | -0.0385 | -0.0195 | 58 | 0.881 | 1.000 | -0.6195 | NET_NEGATIVE_AFTER_COSTS |
| LE11 | PDH approached from below: third or later touch episode | AGAINST the condition (reversal/fade) | INSUFFICIENT_DATA | 0.0487 | -0.0391 | -0.0378 | 17 | 0.693 | 0.972 | -0.6378 | NET_NEGATIVE_AFTER_COSTS |
| LE21 | PDL approached from above: second touch episode | WITH the condition's direction (continuation) | EXPLORATORY | 0.0133 | 0.0159 | 0.0277 | 97 | 0.271 | 0.587 | -0.5723 | NET_NEGATIVE_AFTER_COSTS |
| LE22 | PDL approached from above: third or later touch episode | AGAINST the condition (reversal/fade) | INSUFFICIENT_DATA | 0.0175 | -0.0214 | -0.0081 | 31 | 0.577 | 0.881 | -0.6080 | NET_NEGATIVE_AFTER_COSTS |
| LE38 | previous-range midpoint (either side): second touch episode | WITH the condition's direction (continuation) | REJECTED | 0.0230 | 0.0951 | 0.0195 | 160 | 0.594 | 0.881 | -0.5805 | NET_NEGATIVE_AFTER_COSTS |
| LT01 | PDH approached from below: does rejection change with repeated touches beyond placebo levels' own touch-number pattern? | positive | REJECTED | 0.0346 | 0.0493 | -0.0418 | 322 | 0.805 | 1.000 | n/a | NOT_TRADE_LIKE |
| LT02 | PDL approached from above: does rejection change with repeated touches beyond placebo levels' own touch-number pattern? | positive | REJECTED | 0.0253 | 0.0188 | 0.0163 | 419 | 0.330 | 0.634 | n/a | NOT_TRADE_LIKE |
| LT03 | previous-range midpoint (either side): does rejection change with repeated touches beyond placebo levels' own touch-number pattern? | positive | REJECTED | 0.0292 | -0.0547 | -0.0144 | 678 | 0.702 | 0.972 | n/a | NOT_TRADE_LIKE |

## 11. Previous-session range classes

Cuts [0.2, 0.8, 0.95] of the causal rank among the previous 250 sessions.

| Class | Period | Sessions | log(range / 20-session mean) | PDH reach / reject / accept | PDL reach / reject / accept | MID reach / reject / accept |
|---|---|---|---|---|---|---|
| NARROW | ALL | 559 | -0.138 | 0.438 / 0.579 / 0.772 | 0.478 / 0.455 / 0.707 | 0.605 / 0.470 / 0.678 |
| NARROW | HOLDOUT | 212 | -0.160 | 0.456 / 0.642 / 0.830 | 0.483 / 0.437 / 0.731 | 0.627 / 0.527 / 0.734 |
| NORMAL | ALL | 1,423 | -0.092 | 0.389 / 0.505 / 0.773 | 0.370 / 0.464 / 0.656 | 0.519 / 0.521 / 0.708 |
| NORMAL | HOLDOUT | 463 | -0.069 | 0.398 / 0.537 / 0.775 | 0.359 / 0.438 / 0.680 | 0.519 / 0.532 / 0.688 |
| WIDE | ALL | 339 | -0.012 | 0.262 / 0.522 / 0.789 | 0.322 / 0.484 / 0.613 | 0.451 / 0.536 / 0.750 |
| WIDE | HOLDOUT | 86 | -0.055 | 0.176 / 0.500 / 0.667 | 0.320 / 0.542 / 0.632 | 0.523 / 0.622 / 0.788 |
| EXTREME | ALL | 127 | 0.084 | 0.214 / 0.667 / 0.812 | 0.239 / 0.462 / 0.667 | 0.370 / 0.447 / 0.694 |
| EXTREME | HOLDOUT | 45 | -0.018 | 0.152 / 1.000 / 1.000 | 0.103 / 1.000 / 0.750 | 0.378 / 0.471 / 0.583 |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MR01 | Previous-range rank predicts today's range relative to the 20-session mean | positive | PROMISING | 0.1496 | 0.3016 | 0.1693 | 806 | 0.000725 | 0.003 | n/a | NOT_TRADE_LIKE |
| MR02 | Previous-range rank changes the placebo-adjusted probability the level is reached at PDH from below or PDL from above | positive | REJECTED | 0.0075 | -0.0857 | -0.1230 | 1,264 | 1.000 | 1.000 | n/a | NOT_TRADE_LIKE |
| MR03 | Previous-range rank changes the placebo-adjusted rejection rate on the first touch at PDH from below or PDL from above | negative | REJECTED | -0.0687 | 0.0296 | -0.1025 | 477 | 0.121 | 0.336 | n/a | NOT_TRADE_LIKE |
| MR04 | Previous-range rank changes the placebo-adjusted probability the level is reached at previous-range midpoint (either side) | negative | REJECTED | -0.0698 | -0.0380 | -0.0578 | 786 | 0.141 | 0.377 | n/a | NOT_TRADE_LIKE |
| MR05 | Previous-range rank changes the placebo-adjusted acceptance rate after a breakout at PDH from below or PDL from above | negative | REJECTED | -0.0227 | 0.1609 | 0.0187 | 413 | 0.589 | 0.881 | n/a | NOT_TRADE_LIKE |

## 12. Interactions

Pre-specified interactions (6) plus the autonomous S8 scanner: 135 level-event x context cells screened on DISCOVERY data only (screen: n >= 60, |z| >= 3, lift >= 1.5 versus the event alone; top 8 promoted). 1 passed the screen; 1 promoted. Every cell is in the screening log.

Strongest discovery cells (n >= 60), whether promoted or not:

| Cell | n | Mean (oriented) % | z | Lift | Promoted |
|---|---|---|---|---|---|
| PDX_OUTSIDE:BREAKOUT/prev_range_NARROW/H12 | 63 | 0.0881 | 3.59 | 10.90 | yes |
| MID:BREAKOUT/fast_approach/H12 | 188 | 0.0805 | 2.60 | 5.57 | no |
| PDX_INSIDE:REJECTION_FIRST/open_inside_prev_range/H12 | 338 | 0.0400 | 2.33 | 1.14 | no |
| PDX_INSIDE:REJECTION_FIRST/prev_session_opposed/H12 | 158 | 0.0454 | 2.16 | 1.30 | no |
| PDX_INSIDE:REJECTION_FIRST/vol_regime_HIGH/H12 | 95 | 0.0963 | 2.01 | 2.75 | no |
| MID:BREAKOUT/or30_broken_same_dir/H12 | 261 | 0.0497 | 2.00 | 3.43 | no |
| PDX_INSIDE:REJECTION_FIRST/before_1130/H12 | 265 | 0.0386 | 1.92 | 1.10 | no |
| PDX_INSIDE:ACCEPTANCE/fast_approach/H12 | 195 | 0.0498 | 1.84 | 6.62 | no |
| PDX_INSIDE:BREAKOUT/prev_range_NARROW/H12 | 126 | 0.0319 | 1.71 | 2.14 | no |
| PDX_INSIDE:SWEEP_FIRST/open_inside_prev_range/H12 | 119 | 0.0605 | 1.70 | 1.20 | no |
| PDX_INSIDE:BREAKOUT/fast_approach/H12 | 260 | 0.0402 | 1.67 | 2.69 | no |
| MID:BREAKOUT/after_opposite_level_visit/H12 | 207 | 0.0430 | 1.63 | 2.97 | no |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S8-01 | PDH from above or PDL from below: first breakout close (close beyond by >= 0.25u) within context 'prev_range_NARROW' | WITH the condition's direction (continuation) | REJECTED | 0.0883 | 0.0459 | -0.0003 | 54 | 0.504 | 0.843 | -0.6003 | NET_NEGATIVE_AFTER_COSTS |
| MI01 | PDH from below or PDL from above: rejection on the first touch (close back on the opening side) within context 'prev_range_NARROW' | WITH the condition's direction (continuation) | REJECTED | 0.0433 | -0.0314 | -0.0069 | 74 | 0.600 | 0.881 | -0.6069 | NET_NEGATIVE_AFTER_COSTS |
| MI02 | PDH from below or PDL from above: first breakout close (close beyond by >= 0.25u) within context 'or30_broken_same_dir' | WITH the condition's direction (continuation) | REJECTED | 0.0108 | 0.0288 | 0.0077 | 217 | 0.342 | 0.646 | -0.5923 | NET_NEGATIVE_AFTER_COSTS |
| MI03 | PDH from below or PDL from above: failed breakout (close back within 6 bars) within context 'vol_regime_HIGH' | AGAINST the condition (reversal/fade) | EXPLORATORY | 0.0395 | 0.0626 | 0.0377 | 43 | 0.380 | 0.676 | -0.5623 | NET_NEGATIVE_AFTER_COSTS |
| MI04 | PDH from below or PDL from above: sweep on the first touch (wick beyond by >= 0.25u, close back) within context 'after_opposite_level_visit' | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0106 | -0.1075 | -0.0280 | 10 | 0.629 | 0.897 | -0.6280 | NET_NEGATIVE_AFTER_COSTS |
| MI05 | previous-range midpoint (either side): first breakout close (close beyond by >= 0.25u) within context 'after_1330' | WITH the condition's direction (continuation) | REJECTED | 0.0990 | 0.1042 | -0.0099 | 20 | 0.979 | 1.000 | -0.6100 | NET_NEGATIVE_AFTER_COSTS |
| MI06 | PDH from below or PDL from above: acceptance (breakout + 2 more closes beyond) within context 'fast_approach' | WITH the condition's direction (continuation) | REJECTED | 0.0497 | 0.0462 | 0.0395 | 123 | 0.359 | 0.663 | -0.5604 | NET_NEGATIVE_AFTER_COSTS |

## 13. Level-visit sequences

Visit = a bar trading within tau_touch x u of the level; '=' joins levels first visited in the same bar.

| Sequence | Sessions (all) | Sessions (holdout) |
|---|---|---|
| PDH | 529 | 161 |
| NONE | 394 | 107 |
| PDL | 354 | 99 |
| MID>PDL | 291 | 98 |
| MID>PDH | 236 | 77 |
| MID | 206 | 69 |
| PDH>MID | 196 | 51 |
| PDL>MID | 161 | 53 |
| PDH>MID>PDL | 154 | 33 |
| PDL>MID>PDH | 55 | 14 |
| MID>PDH>PDL | 28 | 6 |
| MID>PDL>PDH | 23 | 13 |
| PDH=MID>PDL | 21 | 10 |
| MID=PDL | 17 | 5 |
| PDH=MID | 16 | 3 |
| MID=PDL>PDH | 7 | 5 |

| Sequence | Sessions | O-C return % | Range ratio (median) | Completion bar (median) | Close above PDH / PDH-MID / MID-PDL / below PDL |
|---|---|---|---|---|---|
| PDH | 529 | 0.2004 | 0.746 | 0 | 0.68/0.32/0.00/0.00 |
| NONE | 394 | 0.0703 | 0.804 | - | 0.63/0.02/0.04/0.31 |
| PDL | 354 | -0.3930 | 0.985 | 0 | 0.00/0.00/0.27/0.73 |
| MID>PDL | 291 | -0.6357 | 1.054 | 25 | 0.00/0.08/0.33/0.60 |
| MID>PDH | 236 | 0.6069 | 0.950 | 36 | 0.64/0.28/0.08/0.00 |
| MID | 206 | -0.0151 | 0.749 | 1 | 0.00/0.53/0.47/0.00 |
| PDH>MID | 196 | -0.3343 | 0.859 | 38 | 0.18/0.54/0.28/0.00 |
| PDL>MID | 161 | 0.2892 | 1.000 | 33 | 0.00/0.39/0.42/0.19 |
| PDH>MID>PDL | 154 | -0.9883 | 1.370 | 45 | 0.08/0.10/0.25/0.56 |
| PDL>MID>PDH | 55 | 1.0323 | 1.339 | 56 | 0.55/0.33/0.07/0.05 |
| MID>PDH>PDL | 28 | -0.4724 | 1.117 | 46 | 0.07/0.14/0.25/0.54 |
| MID>PDL>PDH | 23 | 0.3054 | 1.077 | 58 | 0.52/0.39/0.04/0.04 |
| PDH=MID>PDL | 21 | -0.5957 | 1.071 | 10 | 0.00/0.14/0.29/0.57 |

Probability of reaching the next level versus a distance- and remaining-time-matched baseline:

| Sequence | Discovery | Confirmation | Holdout |
|---|---|---|---|
| PDH_THEN_MID | 0.479 vs 0.337 (n 188) | 0.403 vs 0.299 (n 77) | 0.393 vs 0.295 (n 84) |
| PDL_THEN_MID | 0.314 vs 0.264 (n 102) | 0.214 vs 0.238 (n 42) | 0.209 vs 0.243 (n 67) |
| MID_THEN_PDH | 0.248 vs 0.305 (n 133) | 0.286 vs 0.316 (n 42) | 0.338 vs 0.327 (n 80) |
| MID_THEN_PDL | 0.242 vs 0.257 (n 149) | 0.373 vs 0.296 (n 51) | 0.343 vs 0.267 (n 108) |

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MS01 | Level sequence PDH then MID: forward return at the MID visit | WITH the condition's direction (continuation) | EXPLORATORY | 0.0181 | 0.0306 | 0.0085 | 75 | 0.409 | 0.718 | -0.5915 | NET_NEGATIVE_AFTER_COSTS |
| MS02 | Level sequence PDH then MID: probability of then reaching PDL versus a distance- and time-matched baseline | positive | INSUFFICIENT_DATA | 0.1417 | 0.1031 | 0.0982 | 84 | 0.027 | 0.104 | n/a | NOT_TRADE_LIKE |
| MS03 | Level sequence PDL then MID: forward return at the MID visit | WITH the condition's direction (continuation) | REJECTED | 0.0034 | 0.0250 | -0.0966 | 52 | 0.987 | 1.000 | -0.6965 | NET_NEGATIVE_AFTER_COSTS |
| MS04 | Level sequence PDL then MID: probability of then reaching PDH versus a distance- and time-matched baseline | positive | INSUFFICIENT_DATA | 0.0497 | -0.0234 | -0.0344 | 67 | 0.737 | 0.998 | n/a | NOT_TRADE_LIKE |
| MS05 | Level sequence MID then PDH: forward return at the PDH visit | WITH the condition's direction (continuation) | EXPLORATORY | 0.0741 | 0.0264 | 0.0282 | 70 | 0.548 | 0.881 | -0.5719 | NET_NEGATIVE_AFTER_COSTS |
| MS06 | Level sequence MID then PDH: probability of then reaching MID versus a distance- and time-matched baseline | negative | INSUFFICIENT_DATA | -0.0568 | -0.0300 | 0.0106 | 80 | 0.578 | 0.881 | n/a | NOT_TRADE_LIKE |
| MS07 | Level sequence MID then PDL: forward return at the PDL visit | WITH the condition's direction (continuation) | EXPLORATORY | 0.0674 | 0.0451 | 0.0104 | 96 | 0.324 | 0.634 | -0.5895 | NET_NEGATIVE_AFTER_COSTS |
| MS08 | Level sequence MID then PDL: probability of then reaching MID versus a distance- and time-matched baseline | negative | INSUFFICIENT_DATA | -0.0154 | 0.0769 | 0.0756 | 108 | 0.938 | 1.000 | n/a | NOT_TRADE_LIKE |

## 14. Hypothesis catalogue

See `docs/research/M3_4_HYPOTHESIS_CATALOGUE.md` (every hypothesis with its definition, variables, measurement, parameters, sample sizes, statistics, checks, limitations and status).

## 15. Multiple-testing and overfitting audit

- Family: every testable hypothesis registered in the M3.4 run, m = 144; Bonferroni alpha/m = 0.000347 for VALIDATED. The S8 scanner screened 135 further cells on discovery data only (logged, never tested on later data unless promoted).
- Holdout nominal p <= 0.05: 43 of 144 (about 7.2 expected by chance if nothing were real); BH q <= 0.05: 33; BH q <= 0.10: 36.
- Directions were fixed on discovery data; confirmation and holdout were touched once per hypothesis; no threshold, tolerance or model was tuned on them. The holdout has been examined by the M3.2, M3.3 and M3.4 families, so only forward data is fully independent (currently BLOCKED).
- Placebo baselines, volatility models, seasonal profiles and quantile cut-offs are fitted on discovery only.
- Failed variants are recorded: every hypothesis's parameter-sensitivity variants (horizons, tolerances, normalisation) are in its result record, and rejected hypotheses stay in the catalogue.
- Status counts: {'VALIDATED': 27, 'PROMISING': 11, 'EXPLORATORY': 22, 'INSUFFICIENT_DATA': 21, 'REJECTED': 63}.

## 16. Cost-adjusted results (trade-like experiments)

Approved research cost model on a notional INR 10,000 index position: slippage 0.1% per side and max(INR 20, 0.01%) per order — a 0.60% round trip. Index research only, not options costs. Entry at the next bar's open; exit after the stated horizon; single position.

Economic verdicts: {'NET_NEGATIVE_AFTER_COSTS': 49}.

| ID | Event | Status | Holdout trades | Gross %/trade | Net %/trade | Win rate (net) | Profit factor | Max DD % | Trades/yr | MFE median % | MAE median % | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S8-01 | PDH from above or PDL from below: first breakout close (close beyond b | REJECTED | 54 | -0.0003 | -0.6003 | 0.000 | 0.00 | 32.42 | 16.3 | 0.141 | 0.124 | NET_NEGATIVE_AFTER_COSTS |
| LE01 | PDH approached from below: first touch | REJECTED | 194 | 0.0193 | -0.5808 | 0.010 | 0.00552 | 112.67 | 58.7 | 0.132 | 0.126 | NET_NEGATIVE_AFTER_COSTS |
| LE02 | PDH approached from below: rejection on the first touch (close back on | REJECTED | 114 | -0.0145 | -0.6145 | 0.000 | 0.00 | 70.06 | 34.5 | 0.109 | 0.150 | NET_NEGATIVE_AFTER_COSTS |
| LE03 | PDH approached from below: sweep on the first touch (wick beyond by >= | INSUFFICIENT_DATA | 43 | -0.0375 | -0.6374 | 0.000 | 0.00 | 27.41 | 13.0 | 0.119 | 0.186 | NET_NEGATIVE_AFTER_COSTS |
| LE04 | PDH approached from below: first breakout close (close beyond by >= 0. | PROMISING | 161 | 0.0338 | -0.5662 | 0.012 | 0.00682 | 91.16 | 48.7 | 0.126 | 0.084 | NET_NEGATIVE_AFTER_COSTS |
| LE05 | PDH approached from below: acceptance (breakout + 2 more closes beyond | REJECTED | 124 | 0.0455 | -0.5546 | 0.016 | 0.00498 | 68.77 | 37.5 | 0.150 | 0.097 | NET_NEGATIVE_AFTER_COSTS |
| LE06 | PDH approached from below: failed breakout (close back within 6 bars) | EXPLORATORY | 62 | 0.0031 | -0.5969 | 0.016 | 0.000524 | 37.01 | 18.8 | 0.125 | 0.108 | NET_NEGATIVE_AFTER_COSTS |
| LE07 | PDH approached from below: retest after acceptance that holds | INSUFFICIENT_DATA | 46 | 0.0266 | -0.5734 | 0.000 | 0.00 | 26.38 | 13.9 | 0.128 | 0.126 | NET_NEGATIVE_AFTER_COSTS |
| LE08 | PDH approached from below: retest after acceptance that fails | REJECTED | 37 | -0.0084 | -0.6084 | 0.000 | 0.00 | 22.51 | 11.2 | 0.104 | 0.118 | NET_NEGATIVE_AFTER_COSTS |
| LE09 | PDH approached from below: reclaim after a failed breakout | REJECTED | 44 | -0.0536 | -0.6537 | 0.000 | 0.00 | 28.76 | 13.3 | 0.077 | 0.105 | NET_NEGATIVE_AFTER_COSTS |
| LE10 | PDH approached from below: second touch episode | REJECTED | 58 | -0.0195 | -0.6195 | 0.034 | 0.00535 | 35.93 | 17.5 | 0.089 | 0.148 | NET_NEGATIVE_AFTER_COSTS |
| LE11 | PDH approached from below: third or later touch episode | INSUFFICIENT_DATA | 17 | -0.0378 | -0.6378 | 0.000 | 0.00 | 10.84 | 5.1 | 0.084 | 0.048 | NET_NEGATIVE_AFTER_COSTS |
| LE12 | PDL approached from above: first touch | REJECTED | 235 | 0.0148 | -0.5852 | 0.013 | 0.00424 | 137.52 | 71.1 | 0.158 | 0.151 | NET_NEGATIVE_AFTER_COSTS |
| LE13 | PDL approached from above: rejection on the first touch (close back on | REJECTED | 108 | -0.0070 | -0.6070 | 0.000 | 0.00 | 65.55 | 32.7 | 0.150 | 0.169 | NET_NEGATIVE_AFTER_COSTS |
| LE14 | PDL approached from above: sweep on the first touch (wick beyond by >= | REJECTED | 42 | -0.0439 | -0.6440 | 0.000 | 0.00 | 27.05 | 12.7 | 0.138 | 0.220 | NET_NEGATIVE_AFTER_COSTS |
| LE15 | PDL approached from above: first breakout close (close beyond by >= 0. | REJECTED | 200 | -0.0121 | -0.6121 | 0.015 | 0.00328 | 122.41 | 60.5 | 0.132 | 0.150 | NET_NEGATIVE_AFTER_COSTS |
| LE16 | PDL approached from above: acceptance (breakout + 2 more closes beyond | REJECTED | 143 | -0.0014 | -0.6014 | 0.035 | 0.01 | 86.00 | 43.3 | 0.136 | 0.142 | NET_NEGATIVE_AFTER_COSTS |
| LE17 | PDL approached from above: failed breakout (close back within 6 bars) | REJECTED | 97 | -0.0150 | -0.6150 | 0.000 | 0.00 | 59.65 | 29.4 | 0.124 | 0.158 | NET_NEGATIVE_AFTER_COSTS |
| LE18 | PDL approached from above: retest after acceptance that holds | EXPLORATORY | 42 | 0.0081 | -0.5919 | 0.000 | 0.00 | 24.86 | 12.7 | 0.121 | 0.111 | NET_NEGATIVE_AFTER_COSTS |
| LE19 | PDL approached from above: retest after acceptance that fails | REJECTED | 50 | -0.0163 | -0.6163 | 0.000 | 0.00 | 30.81 | 15.1 | 0.138 | 0.157 | NET_NEGATIVE_AFTER_COSTS |
| LE20 | PDL approached from above: reclaim after a failed breakout | EXPLORATORY | 75 | 0.0313 | -0.5687 | 0.027 | 0.02 | 42.65 | 22.7 | 0.127 | 0.122 | NET_NEGATIVE_AFTER_COSTS |
| LE21 | PDL approached from above: second touch episode | EXPLORATORY | 97 | 0.0277 | -0.5723 | 0.010 | 0.00587 | 55.51 | 29.4 | 0.158 | 0.121 | NET_NEGATIVE_AFTER_COSTS |
| LE22 | PDL approached from above: third or later touch episode | INSUFFICIENT_DATA | 31 | -0.0081 | -0.6080 | 0.032 | 0.00769 | 18.85 | 9.4 | 0.153 | 0.166 | NET_NEGATIVE_AFTER_COSTS |
| LE23 | PDH approached from above (open above PDH): first touch | REJECTED | 147 | 0.0074 | -0.5926 | 0.007 | 0.00136 | 87.11 | 44.5 | 0.167 | 0.112 | NET_NEGATIVE_AFTER_COSTS |
| LE24 | PDH approached from above (open above PDH): rejection on the first tou | EXPLORATORY | 85 | 0.0370 | -0.5630 | 0.012 | 0.00247 | 47.85 | 25.7 | 0.184 | 0.092 | NET_NEGATIVE_AFTER_COSTS |
| LE25 | PDH approached from above (open above PDH): sweep on the first touch ( | EXPLORATORY | 48 | 0.0596 | -0.5404 | 0.021 | 0.00454 | 25.94 | 14.5 | 0.196 | 0.102 | NET_NEGATIVE_AFTER_COSTS |
| LE26 | PDH approached from above (open above PDH): first breakout close (clos | REJECTED | 126 | 0.0073 | -0.5927 | 0.024 | 0.02 | 74.69 | 38.1 | 0.148 | 0.139 | NET_NEGATIVE_AFTER_COSTS |
| LE27 | PDH approached from above (open above PDH): failed breakout (close bac | EXPLORATORY | 61 | 0.0104 | -0.5896 | 0.016 | 0.000714 | 35.97 | 18.5 | 0.124 | 0.115 | NET_NEGATIVE_AFTER_COSTS |
| LE28 | PDL approached from below (open below PDL): first touch | EXPLORATORY | 75 | 0.0428 | -0.5572 | 0.040 | 0.01 | 41.79 | 22.7 | 0.255 | 0.167 | NET_NEGATIVE_AFTER_COSTS |
| LE29 | PDL approached from below (open below PDL): rejection on the first tou | EXPLORATORY | 37 | 0.0685 | -0.5316 | 0.081 | 0.02 | 19.67 | 11.2 | 0.258 | 0.135 | NET_NEGATIVE_AFTER_COSTS |
| LE30 | PDL approached from below (open below PDL): sweep on the first touch ( | INSUFFICIENT_DATA | 17 | 0.1410 | -0.4591 | 0.118 | 0.06 | 7.81 | 5.1 | 0.290 | 0.167 | NET_NEGATIVE_AFTER_COSTS |
| LE31 | PDL approached from below (open below PDL): first breakout close (clos | REJECTED | 68 | -0.0079 | -0.6079 | 0.059 | 0.01 | 41.34 | 20.6 | 0.182 | 0.208 | NET_NEGATIVE_AFTER_COSTS |
| LE32 | PDL approached from below (open below PDL): failed breakout (close bac | INSUFFICIENT_DATA | 31 | 0.0561 | -0.5440 | 0.032 | 0.00727 | 16.86 | 9.4 | 0.235 | 0.096 | NET_NEGATIVE_AFTER_COSTS |
| LE33 | previous-range midpoint (either side): first touch | REJECTED | 404 | 0.0058 | -0.5942 | 0.017 | 0.00502 | 240.04 | 122.2 | 0.149 | 0.149 | NET_NEGATIVE_AFTER_COSTS |
| LE34 | previous-range midpoint (either side): rejection on the first touch (c | REJECTED | 222 | 0.0124 | -0.5875 | 0.018 | 0.00838 | 130.43 | 67.2 | 0.153 | 0.153 | NET_NEGATIVE_AFTER_COSTS |
| LE35 | previous-range midpoint (either side): first breakout close (close bey | REJECTED | 335 | -0.0009 | -0.6009 | 0.021 | 0.00663 | 201.30 | 101.4 | 0.135 | 0.139 | NET_NEGATIVE_AFTER_COSTS |
| LE36 | previous-range midpoint (either side): acceptance (breakout + 2 more c | REJECTED | 235 | -0.0048 | -0.6048 | 0.021 | 0.00379 | 142.12 | 71.1 | 0.126 | 0.123 | NET_NEGATIVE_AFTER_COSTS |
| LE37 | previous-range midpoint (either side): failed breakout (close back wit | REJECTED | 164 | 0.0065 | -0.5935 | 0.012 | 0.00698 | 97.33 | 49.6 | 0.141 | 0.121 | NET_NEGATIVE_AFTER_COSTS |
| LE38 | previous-range midpoint (either side): second touch episode | REJECTED | 160 | 0.0195 | -0.5805 | 0.031 | 0.01 | 92.88 | 48.4 | 0.125 | 0.113 | NET_NEGATIVE_AFTER_COSTS |
| MI01 | PDH from below or PDL from above: rejection on the first touch (close  | REJECTED | 74 | -0.0069 | -0.6069 | 0.000 | 0.00 | 44.91 | 22.4 | 0.099 | 0.108 | NET_NEGATIVE_AFTER_COSTS |
| MI02 | PDH from below or PDL from above: first breakout close (close beyond b | REJECTED | 217 | 0.0077 | -0.5923 | 0.009 | 0.00484 | 128.53 | 65.7 | 0.122 | 0.107 | NET_NEGATIVE_AFTER_COSTS |
| MI03 | PDH from below or PDL from above: failed breakout (close back within 6 | EXPLORATORY | 43 | 0.0377 | -0.5623 | 0.023 | 0.000802 | 24.18 | 13.0 | 0.189 | 0.138 | NET_NEGATIVE_AFTER_COSTS |
| MI04 | PDH from below or PDL from above: sweep on the first touch (wick beyon | INSUFFICIENT_DATA | 10 | -0.0280 | -0.6280 | 0.000 | 0.00 | 6.28 | 3.0 | 0.178 | 0.133 | NET_NEGATIVE_AFTER_COSTS |
| MI05 | previous-range midpoint (either side): first breakout close (close bey | REJECTED | 20 | -0.0099 | -0.6100 | 0.000 | 0.00 | 12.20 | 6.1 | 0.070 | 0.145 | NET_NEGATIVE_AFTER_COSTS |
| MI06 | PDH from below or PDL from above: acceptance (breakout + 2 more closes | REJECTED | 123 | 0.0395 | -0.5604 | 0.041 | 0.01 | 68.93 | 37.2 | 0.154 | 0.097 | NET_NEGATIVE_AFTER_COSTS |
| MS01 | Level sequence PDH then MID: forward return at the MID visit | EXPLORATORY | 75 | 0.0085 | -0.5915 | 0.000 | 0.00 | 44.36 | 22.7 | 0.151 | 0.133 | NET_NEGATIVE_AFTER_COSTS |
| MS03 | Level sequence PDL then MID: forward return at the MID visit | REJECTED | 52 | -0.0966 | -0.6965 | 0.000 | 0.00 | 36.22 | 15.7 | 0.100 | 0.154 | NET_NEGATIVE_AFTER_COSTS |
| MS05 | Level sequence MID then PDH: forward return at the PDH visit | EXPLORATORY | 70 | 0.0282 | -0.5719 | 0.029 | 0.02 | 40.03 | 21.2 | 0.094 | 0.091 | NET_NEGATIVE_AFTER_COSTS |
| MS07 | Level sequence MID then PDL: forward return at the PDL visit | EXPLORATORY | 96 | 0.0104 | -0.5895 | 0.000 | 0.00 | 56.60 | 29.0 | 0.153 | 0.138 | NET_NEGATIVE_AFTER_COSTS |

## 17. Non-trade predictive value

Relations measured with predictive metrics only (no trade P&L): VALIDATED and PROMISING relations.

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LP05 | PDH approached from below: acceptance rate after a breakout versus placebo levels | positive | PROMISING | 0.0710 | 0.0037 | 0.0701 | 184 | 0.009 | 0.038 | n/a | NOT_TRADE_LIKE |
| LP11 | PDL approached from above: rejection rate on the first touch versus placebo levels | negative | PROMISING | -0.0268 | -0.0690 | -0.0539 | 259 | 0.032 | 0.119 | n/a | NOT_TRADE_LIKE |
| LP24 | PDH approached from above (open above PDH): rejection rate on the first touch versus placebo levels | positive | PROMISING | 0.0031 | 0.0518 | 0.1032 | 151 | 0.012 | 0.051 | n/a | NOT_TRADE_LIKE |
| LS01 | PDH versus PDL symmetry: placebo-adjusted probability the level is reached | positive | PROMISING | 0.0042 | 0.0330 | 0.0471 | 1,264 | 0.040 | 0.138 | n/a | NOT_TRADE_LIKE |
| LS05 | PDH versus PDL symmetry: placebo-adjusted failure rate after a breakout | negative | PROMISING | -0.0844 | -0.0128 | -0.0868 | 413 | 0.037 | 0.134 | n/a | NOT_TRADE_LIKE |
| MO05 | OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDH versus placebo levels | positive | PROMISING | 0.0424 | 0.0474 | 0.0471 | 244 | 0.040 | 0.138 | n/a | NOT_TRADE_LIKE |
| MO11 | OPEN_ABOVE_PDH: session open-to-close return | negative | PROMISING | -0.1173 | -0.0929 | -0.0687 | 215 | 0.019 | 0.078 | n/a | NOT_TRADE_LIKE |
| MR01 | Previous-range rank predicts today's range relative to the 20-session mean | positive | PROMISING | 0.1496 | 0.3016 | 0.1693 | 806 | 0.000725 | 0.003 | n/a | NOT_TRADE_LIKE |
| VC01 | Volatility after range compression (trailing 12-bar range in the discovery bottom decile for its time of day) versus the HAR forecast | negative | VALIDATED | -0.0341 | -0.0659 | -0.1721 | 2,378 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VC02 | Volatility after a large candle (range >= 2.5 ATR) versus the HAR forecast | positive | VALIDATED | 0.1444 | 0.1609 | 0.1434 | 670 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VC04 | Volatility after the first PDH/PDL touch versus the HAR forecast | positive | VALIDATED | 0.0132 | 0.0873 | 0.0995 | 429 | 2.12e-07 | 1.13e-06 | n/a | NOT_TRADE_LIKE |
| VC05 | Volatility after the first midpoint breakout versus the HAR forecast | positive | PROMISING | 0.0252 | 0.1047 | 0.0733 | 335 | 0.000499 | 0.002 | n/a | NOT_TRADE_LIKE |
| VF01 | HAR forecast beats the SEASONAL baseline for the next 15m range | positive | VALIDATED | 0.1519 | 0.1244 | 0.1259 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF02 | HAR forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1550 | 0.0886 | 0.0950 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF03 | ATR forecast beats the SEASONAL baseline for the next 15m range | positive | VALIDATED | 0.1405 | 0.1191 | 0.1267 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF04 | ATR forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1440 | 0.0834 | 0.0958 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF05 | EWMA forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1415 | 0.0791 | 0.0915 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF06 | PARKINSON forecast beats the PERSIST baseline for the next 15m range | positive | VALIDATED | 0.1357 | 0.0806 | 0.0884 | 19,512 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF08 | HAR forecast beats the SEASONAL baseline for the next 30m range | positive | VALIDATED | 0.1482 | 0.1197 | 0.1265 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF09 | HAR forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1604 | 0.0852 | 0.0932 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF10 | ATR forecast beats the SEASONAL baseline for the next 30m range | positive | VALIDATED | 0.1372 | 0.1145 | 0.1295 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF11 | ATR forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1499 | 0.0800 | 0.0961 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF12 | EWMA forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1480 | 0.0767 | 0.0935 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF13 | PARKINSON forecast beats the PERSIST baseline for the next 30m range | positive | VALIDATED | 0.1391 | 0.0770 | 0.0879 | 18,699 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF15 | HAR forecast beats the SEASONAL baseline for the next 60m range | positive | VALIDATED | 0.1466 | 0.1086 | 0.1211 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF16 | HAR forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1757 | 0.1203 | 0.1161 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF17 | ATR forecast beats the SEASONAL baseline for the next 60m range | positive | VALIDATED | 0.1339 | 0.1049 | 0.1297 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF18 | ATR forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1637 | 0.1167 | 0.1247 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF19 | EWMA forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1626 | 0.1138 | 0.1238 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF20 | PARKINSON forecast beats the PERSIST baseline for the next 60m range | positive | VALIDATED | 0.1464 | 0.1092 | 0.1140 | 17,073 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF22 | HAR forecast beats the SEASONAL baseline for the next REST range | positive | VALIDATED | 0.1287 | 0.0766 | 0.1052 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF23 | HAR forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.1202 | 0.1332 | 0.1702 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF24 | ATR forecast beats the SEASONAL baseline for the next REST range | positive | VALIDATED | 0.1174 | 0.0676 | 0.1013 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF25 | ATR forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.1092 | 0.1242 | 0.1662 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF26 | EWMA forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.1026 | 0.1228 | 0.1690 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF27 | PARKINSON forecast beats the PERSIST baseline for the next REST range | positive | VALIDATED | 0.0839 | 0.1159 | 0.1485 | 5,691 | 0.000 | 0.000 | n/a | NOT_TRADE_LIKE |
| VF28 | HAR forecast beats the ATR baseline for the next REST range | positive | PROMISING | 0.0103 | 0.0090 | 0.0039 | 5,691 | 0.030 | 0.113 | n/a | NOT_TRADE_LIKE |

## 17b. Normalisation robustness (holdout observed rate, difference versus placebo in brackets)

- ATR: u = ATR(14) of 5-minute bars at the previous session's final close
- PREV_RANGE: u = 0.1 x previous-session range (points)
- PCT: u = 0.10% of the session open
- POINTS: u = 15 index points (fixed; robustness check only)

| Normalisation | Approach | Reach | Reject given touch | Accept given breakout | Fail given breakout |
|---|---|---|---|---|---|
| ATR | PDH_FROM_BELOW | 0.361 (0.026) | 0.578 (0.047) | 0.788 (0.070) | 0.370 (-0.093) |
| ATR | PDL_FROM_ABOVE | 0.369 (-0.021) | 0.456 (-0.054) | 0.694 (0.032) | 0.493 (-0.006) |
| ATR | MID | 0.533 (0.039) | 0.537 (0.036) | 0.707 (0.005) | 0.481 (0.012) |
| PREV_RANGE | PDH_FROM_BELOW | 0.364 (0.006) | 0.577 (0.057) | 0.789 (0.071) | 0.373 (-0.094) |
| PREV_RANGE | PDL_FROM_ABOVE | 0.373 (-0.046) | 0.446 (-0.050) | 0.691 (0.022) | 0.487 (-0.017) |
| PREV_RANGE | MID | 0.528 (0.001) | 0.531 (0.035) | 0.697 (-0.007) | 0.485 (0.012) |
| PCT | PDH_FROM_BELOW | 0.358 (1.9e-05) | 0.601 (0.071) | 0.801 (0.076) | 0.348 (-0.096) |
| PCT | PDL_FROM_ABOVE | 0.366 (-0.055) | 0.486 (-0.041) | 0.726 (0.035) | 0.469 (-0.008) |
| PCT | MID | 0.532 (0.009) | 0.549 (0.044) | 0.720 (0.009) | 0.471 (0.012) |
| POINTS | PDH_FROM_BELOW | 0.365 (0.169) | 0.562 (-0.012) | 0.771 (0.024) | 0.394 (-0.011) |
| POINTS | PDL_FROM_ABOVE | 0.369 (0.164) | 0.448 (-0.119) | 0.674 (-0.023) | 0.500 (0.043) |
| POINTS | MID | 0.532 (0.219) | 0.520 (-0.037) | 0.696 (-0.031) | 0.493 (0.064) |

## 18. Reproducibility

- Results hash `9efd2ebbbd5cf621493f683a80de8d6079d0d8ce3f610961cdae4f0e5ead6945`; independent re-run hash `9efd2ebbbd5cf621493f683a80de8d6079d0d8ce3f610961cdae4f0e5ead6945` (match True).
- Frozen-family reproduction on the original holdout: 17/17 match the published M3.3 holdout n and effect.
- Versions: {"engine": "discovery_engine.m33.v1", "program": "program.m34.v1", "levels": "levels.m34.v1", "volatility": "volatility.m34.v1", "forward": "forward_validation.m34.v1", "primary_level_policy": "{\"accept_bars\": 2, \"fail_window\": 6, \"norm\": \"ATR\", \"open_band\": 0.1, \"reset_units\": 1.0, \"tau_break\": 0.25, \"tau_touch\": 0.1}"}.
- Re-running the script with the same dataset and code reproduces the same hash and does not republish.

## Limitations

- UNDERLYING_INDEX_RESEARCH: NIFTY 50 index candles with the approved research cost model on a notional INR 10,000 index position; not option prices, spreads, fills or options strategy returns.
- OHLC only; volume is zero throughout: no volume, order-flow, participant or institutional inference.
- NSE calendar verified only from 2024-01-01; earlier holidays/closures are derived from the data (unverified); no verified expiry or economic-event dates exist, so those effects were not tested.
- Thresholds are PROVISIONAL; PROMISING is not tradable and VALIDATED is historical evidence, not a signal.
- Discovery research never feeds the live engine: results live in a separate store the provider does not read.
- M3.4 reuses the M3.3 chronological split; the holdout period has now been examined by M3.2, M3.3 and M3.4 families. No parameter was tuned on it, but only genuinely new (forward) data is an independent test.
- PDH/PDL/midpoint come from the previous complete regular session; sessions after an abnormal (partial, missing-interval, short, special or weekend) session are excluded from level research.
- Sweeps / liquidity-trap labels are price-action proxies only: no order-book, stop-order or participant data.
- The midpoint is the arithmetic midpoint of the previous range; no volume exists, so it is not VWAP or POC.
- Volatility forecasts are research diagnostics; no live risk, stop, sizing or qualification setting uses them.
