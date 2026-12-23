# M3.3 Broad Historical Market Behaviour Discovery — Generated Report

Generated 2026-12-22T06:32:34+00:00 by `scripts/run_m3_3_discovery_research.py`. Companion documents: `M3_3_HYPOTHESIS_CATALOGUE.md` (every hypothesis in full) and `M3_3_METHODOLOGY_AND_FINDINGS.md` (research design, interpretation and answers).

**Result basis: UNDERLYING_INDEX_RESEARCH.** NIFTY 50 index candles; the approved research cost model is applied to a notional INR 10,000 index position. Nothing here is an options price, an options return, a forecast or a trading signal. PROMISING is not tradable; VALIDATED is historical evidence only.

## Run and reproducibility

- Discovery run `D-6e0a4a2c207e` (published: False; duplicate of: D-6e0a4a2c207e)
- Dataset `NIFTY50_5M_HISTORICAL_CSV:v0001` — file SHA-256 `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362` (verified: True); content hash `2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f`; quality report `76bf4518817ce22be994951285d0970874cbdd6c09a701d7348f1dcbb4cea921`
- Frame: 203,175 clean candles in 2,709 complete sessions (2015-01-09 to 2026-01-21); frame content hash `d5f8e90f07b41123965dcf2ea666e7b7d3cccae8c3599f23d9b6ff1189970d42`
- Periods: DISCOVERY 2015-01-09 to 2020-07-24 (1354 sessions); CONFIRMATION 2020-07-27 to 2022-09-30 (542 sessions); HOLDOUT 2022-10-03 to 2026-01-21 (813 sessions)
- Configuration fingerprint `8747d4cb983cec7fb22a0372d603d36696227c5be244c61fad37b14e022a935c`; hypothesis registry fingerprint `ff6728531c30bdaff0ff1d567e392e7073ce555604b6ba8422f28b86dfbe06f7`
- Results hash `20603cd9a010d3b67217f9c70748f1435ff570a52d681d0047368da78252071d`; reproducibility re-run hash `20603cd9a010d3b67217f9c70748f1435ff570a52d681d0047368da78252071d` (match: True)
- Hypotheses registered: 138 (14 autonomous, 124 pre-specified); testable m = 135; Bonferroni alpha/m = 0.00037
- Status counts: {'VALIDATED': 17, 'PROMISING': 10, 'EXPLORATORY': 6, 'INSUFFICIENT_DATA': 7, 'REJECTED': 98}
- Cost model: owner-approved-costs.2026-12-21.v1; order value INR 10,000; slippage 0.1% per side; transaction max(INR 20, 0.01%) per order; round trip 0.6% at a flat exit (INR 60)

## 1. Broad historical market behaviour

| Period | Quantity | n | Mean % | Stdev % | Skew | Excess kurtosis | Share beyond 3 sd | Down share of > 3 sd |
|---|---|---|---|---|---|---|---|---|
| ALL | bar_return_pct | 200,466 | -0.00035 | 0.0851 | 2.579 | 223.24 | 0.0134 | 0.559 |
| ALL | gap_pct | 2,708 | 0.11381 | 0.6261 | -2.681 | 33.17 | 0.0162 | 0.636 |
| ALL | open_to_close_pct | 2,709 | -0.06715 | 0.8425 | 0.637 | 14.14 | 0.0122 | 0.636 |
| ALL | close_to_close_pct | 2,708 | 0.04624 | 1.0135 | -1.065 | 16.67 | 0.0137 | 0.595 |
| ALL | session_range_pct | 2,709 | 1.08748 | 0.7953 | 7.124 | 106.25 | 0.0133 | 0.000 |
| DISCOVERY | bar_return_pct | 100,196 | -0.00047 | 0.0935 | 3.964 | 301.43 | 0.0132 | 0.547 |
| DISCOVERY | gap_pct | 1,353 | 0.11897 | 0.7080 | -3.305 | 37.08 | 0.0207 | 0.679 |
| DISCOVERY | open_to_close_pct | 1,354 | -0.08957 | 0.9414 | 1.172 | 16.67 | 0.0133 | 0.611 |
| DISCOVERY | close_to_close_pct | 1,353 | 0.02870 | 1.1242 | -1.344 | 20.34 | 0.0140 | 0.579 |
| DISCOVERY | session_range_pct | 1,354 | 1.14325 | 0.9682 | 7.180 | 91.96 | 0.0155 | 0.000 |
| CONFIRMATION | bar_return_pct | 40,108 | -0.00043 | 0.0877 | -0.260 | 6.15 | 0.0141 | 0.608 |
| CONFIRMATION | gap_pct | 542 | 0.14305 | 0.6427 | -0.855 | 2.47 | 0.0166 | 0.778 |
| CONFIRMATION | open_to_close_pct | 542 | -0.05892 | 0.8652 | -0.377 | 2.08 | 0.0092 | 0.800 |
| CONFIRMATION | close_to_close_pct | 542 | 0.08405 | 1.0788 | -0.415 | 1.86 | 0.0092 | 0.800 |
| CONFIRMATION | session_range_pct | 542 | 1.22916 | 0.6006 | 1.781 | 5.44 | 0.0111 | 0.000 |
| HOLDOUT | bar_return_pct | 60,162 | -0.00010 | 0.0667 | 0.070 | 19.36 | 0.0154 | 0.526 |
| HOLDOUT | gap_pct | 813 | 0.08573 | 0.4415 | -1.273 | 27.99 | 0.0172 | 0.500 |
| HOLDOUT | open_to_close_pct | 813 | -0.03528 | 0.6231 | -0.604 | 5.69 | 0.0123 | 0.400 |
| HOLDOUT | close_to_close_pct | 813 | 0.05021 | 0.7352 | -0.377 | 5.64 | 0.0098 | 0.375 |
| HOLDOUT | session_range_pct | 813 | 0.90015 | 0.5026 | 4.868 | 56.19 | 0.0111 | 0.000 |

### Memory (within-session 5-minute returns)

| Period | rho(1) | rho(2) | rho(3) | rho(6) | rho(12) | VR(3) | VR(6) | VR(12) | |r| rho(1) | |r| rho(12) | |r| rho(48) | approx se(rho) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALL | 0.0014 | 0.0095 | 0.0139 | 0.0101 | 0.0003 | 1.008 | 1.041 | 1.067 | 0.300 | 0.237 | 0.194 | 0.0022 |
| DISCOVERY | -0.0051 | 0.0238 | 0.0150 | 0.0139 | -0.0079 | 1.009 | 1.060 | 1.101 | 0.329 | 0.268 | 0.234 | 0.0032 |
| CONFIRMATION | 0.0187 | -0.0193 | 0.0100 | -0.0003 | 0.0115 | 1.012 | 1.019 | 1.026 | 0.199 | 0.133 | 0.077 | 0.0050 |
| HOLDOUT | 0.0026 | -0.0041 | 0.0150 | 0.0095 | 0.0144 | 1.001 | 1.003 | 1.000 | 0.252 | 0.183 | 0.111 | 0.0041 |

### Where the session high and low form

Random-walk (constant volatility) probability that the high or low falls in the opening 30 minutes: 0.3599; the volatility-matched null is in hypothesis C13.

| Period | High in OPENING / MORNING / MIDDAY / CLOSING | Low in OPENING / MORNING / MIDDAY / CLOSING | Either extreme in opening 30 min | Either extreme in last 30 min |
|---|---|---|---|---|
| ALL | 0.349 / 0.153 / 0.198 / 0.299 | 0.301 / 0.171 / 0.251 / 0.278 | 0.639 | 0.406 |
| DISCOVERY | 0.366 / 0.133 / 0.190 / 0.311 | 0.292 / 0.136 / 0.259 / 0.312 | 0.649 | 0.431 |
| CONFIRMATION | 0.310 / 0.157 / 0.216 / 0.317 | 0.293 / 0.201 / 0.258 / 0.247 | 0.603 | 0.404 |
| HOLDOUT | 0.347 / 0.184 / 0.201 / 0.268 | 0.321 / 0.208 / 0.231 / 0.240 | 0.647 | 0.366 |

### Intraday profile (all sessions; selected bars)

| Bar open | Mean return % | Mean |return| % | Share positive | Mean range / ATR |
|---|---|---|---|---|
| 09:15 | -0.04153 | 0.1784 | 0.427 | 2.309 |
| 09:20 | 0.00169 | 0.0924 | 0.520 | 1.319 |
| 09:25 | -0.00308 | 0.0821 | 0.490 | 1.100 |
| 09:40 | 0.00276 | 0.0689 | 0.531 | 0.919 |
| 09:45 | -0.00003 | 0.0699 | 0.512 | 0.930 |
| 10:10 | 0.00129 | 0.0543 | 0.515 | 0.780 |
| 10:15 | -0.00060 | 0.0586 | 0.516 | 0.828 |
| 11:25 | -0.00079 | 0.0444 | 0.498 | 0.793 |
| 11:30 | -0.00063 | 0.0477 | 0.510 | 0.843 |
| 12:35 | 0.00162 | 0.0470 | 0.516 | 0.942 |
| 13:25 | -0.00014 | 0.0494 | 0.493 | 1.004 |
| 14:25 | 0.00258 | 0.0584 | 0.520 | 1.072 |
| 14:30 | -0.00121 | 0.0689 | 0.514 | 1.191 |
| 15:05 | 0.00282 | 0.0621 | 0.530 | 1.018 |
| 15:20 | 0.00121 | 0.0431 | 0.507 | 0.842 |
| 15:25 | -0.00214 | 0.0459 | 0.457 | 0.896 |

### Year by year (where the drift accrues)

| Year | Sessions | Mean session range % | Year return % | Sum of intraday (open-close) % | Sum of overnight gaps % |
|---|---|---|---|---|---|
| 2015 | 234 | 1.198 | -4.17 | -29.10 | 26.07 |
| 2016 | 246 | 1.098 | 2.97 | -20.95 | 25.25 |
| 2017 | 246 | 0.731 | 28.21 | -17.25 | 42.99 |
| 2018 | 245 | 0.983 | 3.13 | -20.34 | 24.48 |
| 2019 | 243 | 1.074 | 11.90 | -23.93 | 36.29 |
| 2020 | 250 | 1.805 | 14.46 | -18.36 | 37.25 |
| 2021 | 246 | 1.173 | 24.07 | -22.57 | 45.58 |
| 2022 | 247 | 1.199 | 4.20 | -2.76 | 8.59 |
| 2023 | 245 | 0.802 | 19.84 | -11.87 | 30.50 |
| 2024 | 246 | 1.023 | 8.93 | -12.43 | 21.93 |
| 2025 | 247 | 0.877 | 10.59 | 0.67 | 10.05 |
| 2026 | 14 | 0.919 | -3.84 | -3.00 | -0.77 |

### Opening gaps: share filled during the session

| Period | 0-0.25% | 0.25-0.5% | 0.5-1.0% | 1.0-99.0% | Share gap-up |
|---|---|---|---|---|---|
| ALL | 0.850 (n=1252) | 0.590 (n=841) | 0.382 (n=435) | 0.217 (n=180) | 0.675 |
| DISCOVERY | 0.824 (n=635) | 0.569 (n=427) | 0.410 (n=195) | 0.312 (n=96) | 0.703 |
| CONFIRMATION | 0.876 (n=177) | 0.660 (n=150) | 0.416 (n=154) | 0.131 (n=61) | 0.686 |
| HOLDOUT | 0.877 (n=440) | 0.583 (n=264) | 0.256 (n=86) | 0.043 (n=23) | 0.620 |

### Early-session range and the full session

| Period | corr log OR30 vs session range | corr log first hour vs session range | Median OR30 share of range | Median first-hour share of range | Close continues beyond 10:15 in first-hour direction |
|---|---|---|---|---|---|
| ALL | 0.629 | 0.679 | 0.470 | 0.558 | 0.529 |
| DISCOVERY | 0.664 | 0.701 | 0.461 | 0.538 | 0.544 |
| CONFIRMATION | 0.536 | 0.595 | 0.465 | 0.552 | 0.526 |
| HOLDOUT | 0.556 | 0.657 | 0.494 | 0.600 | 0.507 |

### Day of week

Weekdays/months from session dates; closures before 2024 are derived from the data and are unverified against an official NSE calendar.

| Period | Day | n | Mean close-close % | Mean open-close % | Mean gap % | Mean normalised range |
|---|---|---|---|---|---|---|
| DISCOVERY | Mon | 266 | -0.1185 | -0.1613 | 0.0403 | 1.064 |
| DISCOVERY | Tue | 270 | 0.0557 | -0.1183 | 0.1743 | 1.008 |
| DISCOVERY | Wed | 277 | 0.0592 | -0.0852 | 0.1472 | 1.010 |
| DISCOVERY | Thu | 273 | 0.0476 | -0.0843 | 0.1315 | 0.986 |
| DISCOVERY | Fri | 268 | 0.0972 | 0.0007 | 0.0994 | 1.056 |
| HOLDOUT | Mon | 162 | 0.1103 | 0.0167 | 0.0940 | 0.990 |
| HOLDOUT | Tue | 165 | -0.0077 | -0.1691 | 0.1617 | 0.981 |
| HOLDOUT | Wed | 161 | 0.0821 | 0.0112 | 0.0711 | 0.975 |
| HOLDOUT | Thu | 162 | 0.0308 | -0.0333 | 0.0645 | 1.058 |
| HOLDOUT | Fri | 162 | 0.0385 | 0.0040 | 0.0344 | 1.061 |

### Causal regimes (prior-session information only)

**Volatility regime** — run lengths: HIGH: mean 19.5, max 125 sessions (39 runs); MID: mean 8.9, max 66 sessions (81 runs); LOW: mean 22.3, max 151 sessions (43 runs)

Transition probabilities (LOW, MID, HIGH): [[0.9562, 0.0438, 0.0], [0.0596, 0.8877, 0.0527], [0.0, 0.0514, 0.9486]]

| Period | Regime | Sessions | Mean normalised range | Mean open-close % | Mean close-close % | Mean within-session rho(1) |
|---|---|---|---|---|---|---|
| DISCOVERY | LOW | 392 | 1.058 | -0.0780 | 0.0454 | -0.040 |
| DISCOVERY | MID | 305 | 1.018 | -0.0742 | 0.0503 | -0.011 |
| DISCOVERY | HIGH | 387 | 0.997 | -0.0692 | 0.0458 | -0.019 |
| HOLDOUT | LOW | 384 | 1.059 | -0.0416 | 0.0366 | -0.024 |
| HOLDOUT | MID | 187 | 0.966 | -0.0358 | 0.0428 | -0.033 |
| HOLDOUT | HIGH | 242 | 0.975 | -0.0248 | 0.0776 | -0.031 |

**Trend regime** — run lengths: TREND_UP: mean 5.1, max 27 sessions (176 runs); CHOPPY: mean 4.6, max 27 sessions (289 runs); TREND_DOWN: mean 4.2, max 22 sessions (114 runs)

Transition probabilities (TREND_UP, CHOPPY, TREND_DOWN): [[0.8044, 0.1956, 0.0], [0.1326, 0.7811, 0.0864], [0.0, 0.2369, 0.7631]]

| Period | Regime | Sessions | Mean normalised range | Mean open-close % | Mean close-close % | Mean within-session rho(1) |
|---|---|---|---|---|---|---|
| DISCOVERY | TREND_UP | 431 | 0.897 | -0.1161 | 0.0076 | -0.033 |
| DISCOVERY | CHOPPY | 650 | 0.998 | -0.0811 | 0.0883 | -0.022 |
| DISCOVERY | TREND_DOWN | 262 | 1.297 | -0.0784 | -0.1116 | -0.016 |
| HOLDOUT | TREND_UP | 271 | 0.954 | -0.0910 | 0.0146 | -0.037 |
| HOLDOUT | CHOPPY | 397 | 1.039 | -0.0347 | 0.0443 | -0.029 |
| HOLDOUT | TREND_DOWN | 145 | 1.051 | 0.0673 | 0.1329 | -0.012 |

**Data-driven k-means regimes (k=4)** fitted on sessions 0..1353 (discovery only) using vol_rank, trend_er, memory_prior, prev_range_norm, prev_abs_return_norm; centroids (standardised): [[-1.04, 0.43, -0.73, -0.17, -0.17], [0.14, -0.55, 0.11, 1.65, 1.85], [0.59, -1.07, 0.32, 0.04, -0.07], [0.66, 0.58, 0.53, -0.43, -0.42]].

| Period | Cluster | Sessions | Mean normalised range | Mean open-close % |
|---|---|---|---|---|
| DISCOVERY | 0 | 372 | 1.016 | -0.0722 |
| DISCOVERY | 1 | 118 | 1.269 | -0.0739 |
| DISCOVERY | 2 | 265 | 1.127 | -0.0750 |
| DISCOVERY | 3 | 329 | 0.865 | -0.0747 |
| HOLDOUT | 0 | 334 | 1.032 | -0.0293 |
| HOLDOUT | 1 | 86 | 1.266 | -0.0240 |
| HOLDOUT | 2 | 226 | 0.998 | -0.0195 |
| HOLDOUT | 3 | 167 | 0.865 | -0.0744 |

## 2. Research-domain coverage

| Domain | Name | Hypotheses | Autonomous | Statuses |
|---|---|---|---|---|
| A | Price-action and behavioural footprints | 15 | 0 | EXPLORATORY 1, INSUFFICIENT_DATA 1, REJECTED 13 |
| B | Volatility structure | 14 | 3 | PROMISING 1, REJECTED 5, VALIDATED 8 |
| C | Intraday seasonality and session structure | 16 | 1 | REJECTED 11, VALIDATED 5 |
| D | Price memory and reference levels | 10 | 0 | EXPLORATORY 1, PROMISING 2, REJECTED 7 |
| E | Candle sequences and market memory | 15 | 0 | INSUFFICIENT_DATA 2, REJECTED 13 |
| F | Market regime discovery | 6 | 0 | REJECTED 4, VALIDATED 2 |
| G | Calendar and session effects | 14 | 3 | EXPLORATORY 3, INSUFFICIENT_DATA 4, PROMISING 2, REJECTED 5 |
| H | Multi-condition interactions | 16 | 4 | EXPLORATORY 1, PROMISING 2, REJECTED 13 |
| I | Statistical and mathematical discovery | 8 | 3 | PROMISING 3, REJECTED 3, VALIDATED 2 |
| J | Strategy and setup discovery | 24 | 0 | REJECTED 24 |

## 3. Ranked research discoveries (VALIDATED and PROMISING)

Ordering rule (transparent, no combined score): status tier (VALIDATED, PROMISING, EXPLORATORY, INSUFFICIENT_DATA, REJECTED), then holdout p-value. Every ranking dimension is shown separately.

| Rank | ID | Hypothesis | Status | Claim | Holdout p | Holdout z | BH q | Retention | n (D/C/H) | Holdout net % | Walk-forward | Years | Max DD % | Sensitivity | Regime-dependent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | AUTO-S7-01 | Forward 12-bar range in the morning segment of LOW volatility regimes | VALIDATED | PREDICTIVE_RELATION | 0.0000 | -21.78 | 0.0000 | 0.88 | 2744/1281/2688 | - | 4/4 | 11/11 | - | 0/0 | no |
| 2 | AUTO-S7-02 | Forward 12-bar range in the morning segment of MID volatility regimes | VALIDATED | PREDICTIVE_RELATION | 0.0000 | -9.79 | 0.0000 | 0.73 | 2135/1603/1309 | - | 4/4 | 10/10 | - | 0/0 | no |
| 3 | AUTO-S7-03 | Forward 12-bar range in the morning segment of HIGH volatility regimes | VALIDATED | PREDICTIVE_RELATION | 0.0000 | -9.69 | 0.0000 | 0.76 | 2709/910/1694 | - | 4/4 | 9/9 | - | 0/0 | no |
| 4 | B01 | Intraday volatility clustering | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 9.00 | 0.0000 | 1.18 | 6670/2710/4065 | - | 4/4 | 12/12 | - | 0/0 | no |
| 5 | B02 | Volatility persistence across sessions | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 6.78 | 1e-10 | 0.90 | 1333/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 6 | B05 | Large-candle frequency and subsequent range | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 10.55 | 0.0000 | 0.68 | 13539/5420/8130 | - | 4/4 | 12/12 | - | 0/0 | no |
| 7 | B06 | Volatility after unusually quiet periods | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 7.11 | 0.0000 | 0.68 | 1294/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 8 | B09 | Opening 30-minute volatility and later session range | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 9.04 | 0.0000 | 1.28 | 1334/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 9 | C09 | Midday compression and afternoon expansion | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 14.11 | 0.0000 | 1.06 | 1354/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 10 | C10 | Afternoon bars are wider than midday bars | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 13.81 | 0.0000 | 0.51 | 1354/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 11 | C13 | Session high or low formed in the opening 30 minutes, versus a random walk | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 10.43 | 0.0000 | 0.99 | 1354/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 12 | C14 | Session range predicted by first-hour range | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 10.58 | 0.0000 | 1.56 | 1334/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 13 | F01 | Causal volatility regime persistence | VALIDATED | PREDICTIVE_RELATION | 0.0000 | 11.52 | 0.0000 | 0.90 | 1084/542/813 | - | 4/4 | 10/10 | - | 0/0 | no |
| 14 | I03 | Overnight (gap) return drift | VALIDATED | PREDICTIVE_RELATION | 1.39e-08 | 5.55 | 1.34e-07 | 0.72 | 1353/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 15 | F04 | Data-driven (k-means) regimes predict session range | VALIDATED | PREDICTIVE_RELATION | 3.13e-06 | 4.52 | 2.64e-05 | 0.82 | 1084/542/813 | - | 4/4 | 10/10 | - | 0/0 | no |
| 16 | I05 | Upside versus downside excursion over 12 bars | VALIDATED | PREDICTIVE_RELATION | 1.82e-05 | -4.13 | 0.0001 | 0.92 | 8122/3252/4878 | - | 4/4 | 12/12 | - | 0/0 | no |
| 17 | C05 | First-hour directional bias | VALIDATED | PREDICTIVE_RELATION | 0.0002 | -3.57 | 0.0013 | 0.56 | 1354/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 18 | B07 | Volatility after gap openings | PROMISING | PREDICTIVE_RELATION | 7.7e-07 | 4.81 | 6.93e-06 | 0.31 | 1334/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 19 | I01 | Direction of extreme 5-minute moves (> 3 sigma) | PROMISING | PREDICTIVE_RELATION | 0.0010 | 3.08 | 0.0074 | 0.63 | 1800/687/1196 | - | 4/4 | 11/12 | - | 0/0 | no |
| 20 | H04 | Strong-body bar in the opening segment of a HIGH-volatility regime | PROMISING | PREDICTIVE_DIRECTION | 0.0048 | 2.60 | 0.0307 | 14.86 | 144/54/94 | -0.5120 | 4/4 | 5/8 | 48.13 | 2/2 | no |
| 21 | D09 | Rejection at round 100-point levels versus 50-point levels | PROMISING | PREDICTIVE_RELATION | 0.0053 | -2.56 | 0.0310 | 0.94 | 19230/14094/22533 | - | 4/4 | 12/12 | - | 0/0 | yes |
| 22 | AUTO-S5-01 | move_atr_36 in its discovery top decile (>= 5.1462) | PROMISING | PREDICTIVE_DIRECTION | 0.0053 | 2.56 | 0.0310 | 0.55 | 1098/489/739 | -0.5841 | 4/4 | 11/11 | 431.66 | 2/2 | no |
| 23 | G02 | Gaps after weekends versus weekday gaps | PROMISING | PREDICTIVE_RELATION | 0.0061 | 2.50 | 0.0345 | 1.03 | 1334/542/813 | - | 4/4 | 11/11 | - | 0/0 | no |
| 24 | G06 | Gap size after closures longer than a weekend (data-derived) | PROMISING | PREDICTIVE_RELATION | 0.0082 | 2.40 | 0.0444 | 3.61 | 1334/542/813 | - | 4/4 | 10/11 | - | 0/0 | no |
| 25 | D04 | Re-cross of the session open after 09:45 | PROMISING | PREDICTIVE_DIRECTION | 0.0187 | 2.08 | 0.0972 | 0.39 | 752/340/465 | -0.5840 | 4/4 | 10/11 | 271.54 | 2/2 | yes |
| 26 | I04 | Intraday (open-to-close) return drift | PROMISING | PREDICTIVE_RELATION | 0.0335 | -1.83 | 0.1676 | 0.39 | 1354/542/813 | - | 4/4 | 10/11 | - | 0/0 | no |
| 27 | H06 | Pullback-and-resume bar inside a 10-session trend regime | PROMISING | PREDICTIVE_DIRECTION | 0.0393 | 4.20 | 0.1897 | 2.10 | 1439/572/809 | -0.5699 | 3/4 | 10/12 | 461.05 | 2/2 | no |

### Explanations

- **AUTO-S7-01** — Forward 12-bar range in the morning segment of LOW volatility regimes. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.8515, z=-21.78, n=2688. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **AUTO-S7-02** — Forward 12-bar range in the morning segment of MID volatility regimes. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.704, z=-9.79, n=1309. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **AUTO-S7-03** — Forward 12-bar range in the morning segment of HIGH volatility regimes. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.669, z=-9.69, n=1694. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **B01** — Intraday volatility clustering. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4826 (correlation +0.568), z=9.00, n=4065. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **B02** — Volatility persistence across sessions. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.2024 (correlation +0.203), z=6.78, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **B05** — Large-candle frequency and subsequent range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.2204 (correlation +0.133), z=10.55, n=8130. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **B06** — Volatility after unusually quiet periods. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4762 (correlation +0.281), z=7.11, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **B09** — Opening 30-minute volatility and later session range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4395 (correlation +0.365), z=9.04, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **C09** — Midday compression and afternoon expansion. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.5436 (correlation +0.478), z=14.11, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **C10** — Afternoon bars are wider than midday bars. Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.1441, z=13.81, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **C13** — Session high or low formed in the opening 30 minutes, versus a random walk. Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.1749, z=10.43, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **C14** — Session range predicted by first-hour range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.5289 (correlation +0.411), z=10.58, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **F01** — Causal volatility regime persistence. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4698 (correlation +0.497), z=11.52, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **I03** — Overnight (gap) return drift. Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.08573, z=5.55, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **F04** — Data-driven (k-means) regimes predict session range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.8191 (correlation +0.199), z=4.52, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **I05** — Upside versus downside excursion over 12 bars. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.1679, z=-4.13, n=4878. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **C05** — First-hour directional bias. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.04089, z=-3.57, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- **B07** — Volatility after gap openings. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.1942 (correlation +0.133), z=4.81, n=813. Status PROMISING: holdout_retention: holdout/discovery effect 0.314 vs minimum 0.5
- **I01** — Direction of extreme 5-minute moves (> 3 sigma). Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.04431, z=3.08, n=1196. Status PROMISING: holdout_bonferroni: holdout p=0.0010436284246545869 vs alpha/m=0.00037 (m=135)
- **H04** — Strong-body bar in the opening segment of a HIGH-volatility regime. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 94 trades averaged +0.0879% gross and -0.5120% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.004773905233038709 vs alpha/m=0.00037 (m=135)
- **D09** — Rejection at round 100-point levels versus 50-point levels. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.01745 (correlation -0.017), z=-2.56, n=22533. Status PROMISING: holdout_bonferroni: holdout p=0.005262259504422624 vs alpha/m=0.00037 (m=135)
- **AUTO-S5-01** — move_atr_36 in its discovery top decile (>= 5.1462). Tested LONG (discovery period). In the holdout (2022-10-03 to 2026-01-21) 739 trades averaged +0.0159% gross and -0.5841% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.005273463593488105 vs alpha/m=0.00037 (m=135)
- **G02** — Gaps after weekends versus weekday gaps. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.1099 (correlation +0.126), z=2.50, n=813. Status PROMISING: holdout_bonferroni: holdout p=0.006129496008515705 vs alpha/m=0.00037 (m=135)
- **G06** — Gap size after closures longer than a weekend (data-derived). Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.1681 (correlation +0.113), z=2.40, n=813. Status PROMISING: holdout_bonferroni: holdout p=0.008230917311405314 vs alpha/m=0.00037 (m=135)
- **D04** — Re-cross of the session open after 09:45. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 465 trades averaged +0.0160% gross and -0.5840% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.01871038642007438 vs alpha/m=0.00037 (m=135)
- **I04** — Intraday (open-to-close) return drift. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.03528, z=-1.83, n=813. Status PROMISING: holdout_bonferroni: holdout p=0.03352326072588578 vs alpha/m=0.00037 (m=135)
- **H06** — Pullback-and-resume bar inside a 10-session trend regime. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 809 trades averaged +0.0301% gross and -0.5699% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.03934950018566182 vs alpha/m=0.00037 (m=135)

## Domain A: Price-action and behavioural footprints

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| A01 | False breakout of the previous-day high/low (close back inside within 3 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0124 | 0.0313 | -0.0049 | 475 | 0.7546 | -0.6049 | NET_NEGATIVE_AFTER_COSTS |
| A02 | First close beyond the previous-day high/low (breakout) | AGAINST the condition (reversal/fade) | REJECTED | 0.0112 | 0.0097 | -0.0027 | 511 | 0.8558 | -0.6027 | NET_NEGATIVE_AFTER_COSTS |
| A03 | Breakout beyond the previous-day extreme on a large bar (range >= 2 ATR) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0618 | 0.0080 | 0.0124 | 86 | 0.3402 | -0.5876 | NET_NEGATIVE_AFTER_COSTS |
| A04 | Test and rejection of the previous-day high/low (wick >= 50% of the bar) | WITH the condition's direction (continuation) | REJECTED | 0.0183 | -0.0049 | -0.0200 | 274 | 0.9649 | -0.6200 | NET_NEGATIVE_AFTER_COSTS |
| A05 | Second re-test without a close beyond the session extreme | WITH the condition's direction (continuation) | REJECTED | 0.0069 | -0.0059 | 0.0061 | 1,069 | 0.1175 | -0.5939 | NET_NEGATIVE_AFTER_COSTS |
| A06 | Long-wick rejection bar (wick >= 60%, range >= 1.5 ATR) | AGAINST the condition (reversal/fade) | REJECTED | 0.0352 | 0.0087 | -0.0192 | 402 | 0.9978 | -0.6192 | NET_NEGATIVE_AFTER_COSTS |
| A07 | Strong-body bar (body >= 80% of range, range >= 1.5 ATR) | WITH the condition's direction (continuation) | REJECTED | 0.0172 | 0.0070 | -0.0056 | 1,474 | 0.9961 | -0.6056 | NET_NEGATIVE_AFTER_COSTS |
| A08 | Momentum exhaustion (12-bar move >= 3 ATR, then a small body) | WITH the condition's direction (continuation) | REJECTED | 0.0034 | 0.0249 | 0.0004 | 1,279 | 0.4620 | -0.5995 | NET_NEGATIVE_AFTER_COSTS |
| A09 | Sharp reversal bar after an extended move (>= 3 ATR in 12 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0011 | 0.0289 | -0.0048 | 299 | 0.6580 | -0.6048 | NET_NEGATIVE_AFTER_COSTS |
| A10 | Consolidation after a strong move (2.5 ATR move, then 6 quiet bars) | WITH the condition's direction (continuation) | INSUFFICIENT_DATA | 0.0098 | -0.0079 | -0.0071 | 40 | 0.8659 | -0.6071 | NET_NEGATIVE_AFTER_COSTS |
| A11 | Failed reversal attempt inside a trend | AGAINST the condition (reversal/fade) | REJECTED | 0.0186 | 0.0086 | 0.0082 | 144 | 0.2788 | -0.5918 | NET_NEGATIVE_AFTER_COSTS |
| A12 | Compression (12-bar range <= 2 ATR) then an expansion bar | WITH the condition's direction (continuation) | REJECTED | 0.0363 | 0.0268 | -0.0026 | 104 | 0.9690 | -0.6027 | NET_NEGATIVE_AFTER_COSTS |
| A13 | Expansion bar (>= 2 ATR) followed by an immediate retracement | AGAINST the condition (reversal/fade) | REJECTED | 0.0264 | -0.0366 | -0.0077 | 275 | 0.7297 | -0.6077 | NET_NEGATIVE_AFTER_COSTS |
| A14 | Repeated failed attempts at new session extremes (>= 3 in 12 bars) | AGAINST the condition (reversal/fade) | REJECTED | 0.0065 | -0.0047 | -0.0052 | 341 | 0.9479 | -0.6052 | NET_NEGATIVE_AFTER_COSTS |
| A15 | Bullish versus bearish large-candle follow-through asymmetry | negative | REJECTED | -0.0045 | 0.0150 | -0.0151 | 1,700 | 0.1432 | n/a | NOT_TRADE_LIKE |

## Domain B: Volatility structure

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S7-01 | Forward 12-bar range in the morning segment of LOW volatility regimes | negative | VALIDATED | -0.9699 | -0.7980 | -0.8515 | 2,688 | 0.0000 | n/a | NOT_TRADE_LIKE |
| AUTO-S7-02 | Forward 12-bar range in the morning segment of MID volatility regimes | negative | VALIDATED | -0.9589 | -0.8398 | -0.7040 | 1,309 | 0.0000 | n/a | NOT_TRADE_LIKE |
| AUTO-S7-03 | Forward 12-bar range in the morning segment of HIGH volatility regimes | negative | VALIDATED | -0.8812 | -0.9180 | -0.6690 | 1,694 | 0.0000 | n/a | NOT_TRADE_LIKE |
| B01 | Intraday volatility clustering | positive | VALIDATED | 0.4090 | 0.4208 | 0.4826 | 4,065 | 0.0000 | n/a | NOT_TRADE_LIKE |
| B02 | Volatility persistence across sessions | positive | VALIDATED | 0.2245 | 0.2454 | 0.2024 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| B03 | Range compression and the next 12 bars' range | negative | REJECTED | -0.0183 | 0.0711 | -0.0024 | 4,065 | 0.4516 | n/a | NOT_TRADE_LIKE |
| B04 | Two consecutive large same-direction candles (>= 1.5 ATR) | WITH the condition's direction (continuation) | REJECTED | 0.0312 | 0.0174 | -0.0080 | 432 | 0.7599 | -0.6080 | NET_NEGATIVE_AFTER_COSTS |
| B05 | Large-candle frequency and subsequent range | positive | VALIDATED | 0.3218 | 0.3325 | 0.2204 | 8,130 | 0.0000 | n/a | NOT_TRADE_LIKE |
| B06 | Volatility after unusually quiet periods | positive | VALIDATED | 0.7011 | 0.5587 | 0.4762 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| B07 | Volatility after gap openings | positive | PROMISING | 0.6179 | 0.1342 | 0.1942 | 813 | 7.7e-07 | n/a | NOT_TRADE_LIKE |
| B08 | Opening volatility and session reversal | negative | REJECTED | -0.0955 | 0.1081 | -0.0616 | 813 | 0.1622 | n/a | NOT_TRADE_LIKE |
| B09 | Opening 30-minute volatility and later session range | positive | VALIDATED | 0.3445 | 0.3781 | 0.4395 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| B10 | Very high-volatility bar (range >= 2.5 ATR) | WITH the condition's direction (continuation) | REJECTED | 0.0257 | 0.0216 | 0.0088 | 585 | 0.2359 | -0.5912 | NET_NEGATIVE_AFTER_COSTS |
| B11 | ATR expansion (>= 30% in 12 bars) with a directional move | WITH the condition's direction (continuation) | REJECTED | 0.0301 | 0.0747 | 0.0189 | 162 | 0.5931 | -0.5811 | NET_NEGATIVE_AFTER_COSTS |

## Domain C: Intraday seasonality and session structure

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S1-01 | Time-slot drift: bar opening 11:00 | SHORT | REJECTED | 0.0153 | 0.0026 | -0.0062 | 813 | 0.9792 | -0.6063 | NET_NEGATIVE_AFTER_COSTS |
| C01 | Opening 5-minute bar and the rest of the first hour | negative | REJECTED | -0.0960 | -0.1065 | -0.0077 | 813 | 0.4356 | n/a | NOT_TRADE_LIKE |
| C02 | Opening 15 minutes and the rest of the session | negative | REJECTED | -0.2485 | 0.0050 | 0.0699 | 813 | 0.7488 | n/a | NOT_TRADE_LIKE |
| C03 | Opening 30 minutes and the rest of the session | negative | REJECTED | -0.2453 | 0.0015 | 0.0074 | 813 | 0.5335 | n/a | NOT_TRADE_LIKE |
| C04 | First hour and the rest of the session | negative | REJECTED | -0.2048 | 0.1106 | 0.0474 | 813 | 0.7372 | n/a | NOT_TRADE_LIKE |
| C05 | First-hour directional bias | negative | VALIDATED | -0.0727 | -0.0317 | -0.0409 | 813 | 0.0002 | n/a | NOT_TRADE_LIKE |
| C06 | First close beyond the 30-minute opening range | WITH the condition's direction (continuation) | REJECTED | 0.0462 | 0.0528 | 0.0181 | 783 | 0.1497 | -0.5819 | NET_NEGATIVE_AFTER_COSTS |
| C07 | Opening-range breakout that closes back inside within 2 bars | WITH the condition's direction (continuation) | REJECTED | 0.0013 | -0.0090 | 0.0243 | 298 | 0.2257 | -0.5757 | NET_NEGATIVE_AFTER_COSTS |
| C08 | Morning direction and the rest of the session | positive | REJECTED | 0.2292 | 0.1172 | 0.0583 | 813 | 0.1076 | n/a | NOT_TRADE_LIKE |
| C09 | Midday compression and afternoon expansion | positive | VALIDATED | 0.5121 | 0.4808 | 0.5436 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| C10 | Afternoon bars are wider than midday bars | positive | VALIDATED | 0.2809 | 0.1793 | 0.1441 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| C11 | Last-hour behaviour after the session's direction to 14:30 | positive | REJECTED | 0.0526 | 0.0353 | -0.0137 | 813 | 0.8028 | n/a | NOT_TRADE_LIKE |
| C12 | Directional persistence between consecutive session segments | negative | REJECTED | -0.0036 | 0.0358 | 0.0283 | 2,439 | 0.8311 | n/a | NOT_TRADE_LIKE |
| C13 | Session high or low formed in the opening 30 minutes, versus a random walk | positive | VALIDATED | 0.1771 | 0.1312 | 0.1749 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| C14 | Session range predicted by first-hour range | positive | VALIDATED | 0.3398 | 0.3833 | 0.5289 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| C15 | Fraction of the first-hour move retraced by the close | negative | REJECTED | -0.1577 | -0.4801 | -0.1889 | 813 | 0.2184 | n/a | NOT_TRADE_LIKE |

## Domain D: Price memory and reference levels

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| D01 | First touch of the previous-day high/low | WITH the condition's direction (continuation) | REJECTED | 0.0284 | 0.0102 | 0.0115 | 322 | 0.6517 | -0.5885 | NET_NEGATIVE_AFTER_COSTS |
| D02 | First cross of the previous-day close | WITH the condition's direction (continuation) | REJECTED | 0.0039 | -0.0175 | -0.0124 | 428 | 0.9547 | -0.6124 | NET_NEGATIVE_AFTER_COSTS |
| D03 | First cross of the previous-day range midpoint | WITH the condition's direction (continuation) | REJECTED | 0.0299 | 0.0162 | 0.0059 | 338 | 0.8224 | -0.5941 | NET_NEGATIVE_AFTER_COSTS |
| D04 | Re-cross of the session open after 09:45 | WITH the condition's direction (continuation) | PROMISING | 0.0412 | 0.0112 | 0.0160 | 465 | 0.0187 | -0.5840 | NET_NEGATIVE_AFTER_COSTS |
| D05 | Break and retest of the 30-minute opening range | WITH the condition's direction (continuation) | REJECTED | 0.0149 | -0.0098 | -0.0058 | 700 | 0.7701 | -0.6058 | NET_NEGATIVE_AFTER_COSTS |
| D06 | Close beyond the latest confirmed intraday swing high/low | WITH the condition's direction (continuation) | REJECTED | 0.0102 | 0.0064 | 0.0031 | 3,054 | 0.9991 | -0.5969 | NET_NEGATIVE_AFTER_COSTS |
| D07 | Prior tests of the previous-day extreme before the break | negative | REJECTED | -0.0015 | 0.0020 | 0.0005 | 537 | 0.6560 | n/a | NOT_TRADE_LIKE |
| D08 | Close through a round 100-point level | WITH the condition's direction (continuation) | REJECTED | 0.0087 | 0.0011 | 0.0053 | 2,725 | 0.8358 | -0.5947 | NET_NEGATIVE_AFTER_COSTS |
| D09 | Rejection at round 100-point levels versus 50-point levels | negative | PROMISING | -0.0185 | -0.0110 | -0.0175 | 22,533 | 0.0053 | n/a | NOT_TRADE_LIKE |
| D10 | Approach momentum at the previous-day extreme | positive | EXPLORATORY | 0.0315 | -0.0047 | 0.0062 | 233 | 0.2765 | n/a | NOT_TRADE_LIKE |

## Domain E: Candle sequences and market memory

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| E01 | Lag-1 autocorrelation of 5-minute returns | negative | REJECTED | -0.0050 | 0.0186 | 0.0026 | 59,349 | 0.6225 | n/a | NOT_TRADE_LIKE |
| E02 | Lag-2 autocorrelation of 5-minute returns | positive | REJECTED | 0.0235 | -0.0191 | -0.0040 | 58,536 | 0.6987 | n/a | NOT_TRADE_LIKE |
| E03 | 30-minute momentum/reversal (6-bar return vs next 6 bars) | negative | REJECTED | -0.0034 | -0.0147 | -0.0038 | 8,943 | 0.4107 | n/a | NOT_TRADE_LIKE |
| E04 | Four consecutive same-colour candles | WITH the condition's direction (continuation) | REJECTED | 0.0042 | 0.0061 | 0.0017 | 2,833 | 0.9528 | -0.5983 | NET_NEGATIVE_AFTER_COSTS |
| E05 | Six consecutive same-colour candles | WITH the condition's direction (continuation) | REJECTED | 0.0036 | 0.0070 | 0.0053 | 684 | 0.6904 | -0.5947 | NET_NEGATIVE_AFTER_COSTS |
| E06 | Four alternating candles | AGAINST the condition (reversal/fade) | REJECTED | 0.0014 | -0.0003 | -0.0003 | 4,158 | 0.5730 | -0.6003 | NET_NEGATIVE_AFTER_COSTS |
| E07 | Three same-direction candles with expanding bodies | WITH the condition's direction (continuation) | REJECTED | 0.0063 | 0.0038 | 0.0013 | 1,704 | 0.9126 | -0.5987 | NET_NEGATIVE_AFTER_COSTS |
| E08 | Wick asymmetry over the last 6 bars | positive | REJECTED | 0.0018 | -0.0176 | -0.0228 | 8,943 | 0.9663 | n/a | NOT_TRADE_LIKE |
| E09 | Large candle (>= 2 ATR) followed by a small candle (<= 0.5 ATR) | AGAINST the condition (reversal/fade) | INSUFFICIENT_DATA | 0.6268 | -0.0437 | -0.0840 | 9 | 0.9102 | -0.6841 | NET_NEGATIVE_AFTER_COSTS |
| E10 | Six small candles followed by a large directional candle | AGAINST the condition (reversal/fade) | INSUFFICIENT_DATA | 1.8811 | -0.0836 | -0.0010 | 2 | 0.7500 | -0.6010 | NET_NEGATIVE_AFTER_COSTS |
| E11 | Share of bullish candles in the last 20 bars | positive | REJECTED | 0.0886 | 0.1441 | 0.0376 | 3,252 | 0.1376 | n/a | NOT_TRADE_LIKE |
| E12 | Lag-1 autocorrelation in HIGH-volatility regimes | negative | REJECTED | -0.0066 | 0.0276 | 0.0027 | 17,666 | 0.5652 | n/a | NOT_TRADE_LIKE |
| E13 | Lag-1 autocorrelation in LOW-volatility regimes | negative | REJECTED | -0.0252 | 0.0070 | 0.0050 | 28,032 | 0.7318 | n/a | NOT_TRADE_LIKE |
| E14 | Lag-1 autocorrelation in the opening segment | positive | REJECTED | 0.0418 | 0.0727 | -0.0396 | 4,065 | 0.9394 | n/a | NOT_TRADE_LIKE |
| E15 | Lag-1 autocorrelation in the midday segment | negative | REJECTED | -0.0080 | 0.0017 | 0.0040 | 29,268 | 0.6526 | n/a | NOT_TRADE_LIKE |

## Domain F: Market regime discovery

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| F01 | Causal volatility regime persistence | positive | VALIDATED | 0.5248 | 0.5391 | 0.4698 | 813 | 0.0000 | n/a | NOT_TRADE_LIKE |
| F02 | Trend regime follow-through | positive | REJECTED | 0.0673 | -0.1256 | -0.0449 | 813 | 0.7646 | n/a | NOT_TRADE_LIKE |
| F03 | Transition into the HIGH volatility regime and large moves | positive | REJECTED | 0.7515 | -0.5247 | -0.5526 | 813 | 1.0000 | n/a | NOT_TRADE_LIKE |
| F04 | Data-driven (k-means) regimes predict session range | positive | VALIDATED | 1.0000 | 0.8931 | 0.8191 | 813 | 3.13e-06 | n/a | NOT_TRADE_LIKE |
| F05 | Data-driven (k-means) regimes predict session direction | positive | REJECTED | 1.0000 | -7.1667 | 3.4472 | 813 | 0.4071 | n/a | NOT_TRADE_LIKE |
| F06 | Intraday memory regime persistence | positive | REJECTED | 0.1968 | 0.2298 | 0.0058 | 813 | 0.4847 | n/a | NOT_TRADE_LIKE |

## Domain G: Calendar and session effects

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S2-01 | Monday opening segment return | negative | EXPLORATORY | -0.0938 | -0.1184 | -0.0361 | 162 | 0.1319 | n/a | NOT_TRADE_LIKE |
| AUTO-S2-02 | Tuesday opening segment return | negative | EXPLORATORY | -0.0724 | 0.0290 | -0.0750 | 165 | 0.0022 | n/a | NOT_TRADE_LIKE |
| AUTO-S2-03 | Wednesday opening segment return | negative | EXPLORATORY | -0.0643 | -0.0303 | -0.0060 | 161 | 0.3822 | n/a | NOT_TRADE_LIKE |
| G01 | Monday sessions have a different range | positive | REJECTED | 0.0497 | 0.1392 | -0.0288 | 813 | 0.7845 | n/a | NOT_TRADE_LIKE |
| G02 | Gaps after weekends versus weekday gaps | positive | PROMISING | 0.1063 | 0.1092 | 0.1099 | 813 | 0.0061 | n/a | NOT_TRADE_LIKE |
| G03 | Turn-of-month sessions (last + first 3) return | negative | REJECTED | -0.0006 | 0.2548 | 0.0331 | 799 | 0.6820 | n/a | NOT_TRADE_LIKE |
| G04 | Quarter turn sessions return | positive | REJECTED | 0.1450 | 0.3576 | 0.0105 | 799 | 0.4668 | n/a | NOT_TRADE_LIKE |
| G05 | Last session of the month (open-to-close) | positive | REJECTED | 0.1432 | -0.1872 | 0.0572 | 799 | 0.2749 | n/a | NOT_TRADE_LIKE |
| G06 | Gap size after closures longer than a weekend (data-derived) | positive | PROMISING | 0.0466 | 0.2316 | 0.1681 | 813 | 0.0082 | n/a | NOT_TRADE_LIKE |
| G07 | Session before a longer closure (data-derived) | negative | REJECTED | -0.0386 | 0.1656 | 0.0357 | 812 | 0.6667 | n/a | NOT_TRADE_LIKE |
| G08 | Session after an unusually large move (top decile) | negative | INSUFFICIENT_DATA | -0.0953 | -0.1157 | -0.1145 | 68 | 0.1735 | n/a | NOT_TRADE_LIKE |
| G09 | Expiry-related calendar effects | - | INSUFFICIENT_DATA | - | - | - | - | - | n/a | NOT_TESTED |
| G10 | Special-session behaviour (Muhurat, budget Saturdays) | - | INSUFFICIENT_DATA | - | - | - | - | - | n/a | NOT_TESTED |
| G11 | Economic-news / event-driven effects | - | INSUFFICIENT_DATA | - | - | - | - | - | n/a | NOT_TESTED |

## Domain H: Multi-condition interactions

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S6-01 | or_breakout within context 'segment_MIDDAY' (6 bars) | WITH the condition's direction (continuation) | REJECTED | 0.0585 | 0.0274 | -0.0036 | 86 | 0.8341 | -0.6036 | NET_NEGATIVE_AFTER_COSTS |
| AUTO-S6-02 | or_breakout within context 'segment_MIDDAY' (12 bars) | WITH the condition's direction (continuation) | EXPLORATORY | 0.0732 | 0.0189 | 0.0022 | 86 | 0.7050 | -0.5978 | NET_NEGATIVE_AFTER_COSTS |
| AUTO-S6-03 | open_recross within context 'trend_opposed' (12 bars) | WITH the condition's direction (continuation) | REJECTED | 0.0969 | 0.0461 | 0.0435 | 125 | 0.0535 | -0.5565 | NET_NEGATIVE_AFTER_COSTS |
| AUTO-S6-04 | or_breakout within context 'trend_opposed' (6 bars) | WITH the condition's direction (continuation) | REJECTED | 0.0400 | 0.0027 | 0.0106 | 197 | 0.3873 | -0.5894 | NET_NEGATIVE_AFTER_COSTS |
| H01 | Opening-range breakout after a quiet previous session | WITH the condition's direction (continuation) | REJECTED | 0.0583 | 0.0815 | 0.0324 | 309 | 0.1058 | -0.5676 | NET_NEGATIVE_AFTER_COSTS |
| H02 | Rejection at the previous-day extreme after a trending previous session | WITH the condition's direction (continuation) | REJECTED | 0.0086 | -0.0100 | -0.0254 | 67 | 0.8341 | -0.6254 | NET_NEGATIVE_AFTER_COSTS |
| H03 | Large candle (>= 2 ATR) followed by a failed continuation bar | WITH the condition's direction (continuation) | REJECTED | 0.0085 | 0.0010 | 0.0053 | 728 | 0.2643 | -0.5947 | NET_NEGATIVE_AFTER_COSTS |
| H04 | Strong-body bar in the opening segment of a HIGH-volatility regime | AGAINST the condition (reversal/fade) | PROMISING | 0.0059 | 0.0412 | 0.0879 | 94 | 0.0048 | -0.5120 | NET_NEGATIVE_AFTER_COSTS |
| H05 | Rejection at the previous-day extreme after a >= 2 ATR approach | WITH the condition's direction (continuation) | REJECTED | 0.0295 | 0.0187 | -0.0281 | 48 | 0.8113 | -0.6281 | NET_NEGATIVE_AFTER_COSTS |
| H06 | Pullback-and-resume bar inside a 10-session trend regime | AGAINST the condition (reversal/fade) | PROMISING | 0.0143 | 0.0116 | 0.0301 | 809 | 0.0393 | -0.5699 | NET_NEGATIVE_AFTER_COSTS |
| H06C | Pullback-and-resume bar without the trend-regime filter (component of H06) | AGAINST the condition (reversal/fade) | REJECTED | 0.0104 | 0.0091 | 0.0067 | 2,609 | 0.0705 | -0.5933 | NET_NEGATIVE_AFTER_COSTS |
| H07 | First-hour direction carried into the afternoon after midday compression | WITH the condition's direction (continuation) | REJECTED | 0.0704 | 0.0535 | -0.0261 | 436 | 0.9765 | -0.6262 | NET_NEGATIVE_AFTER_COSTS |
| H07C | First-hour direction carried into the afternoon (component of H07) | WITH the condition's direction (continuation) | REJECTED | 0.0306 | 0.0509 | -0.0052 | 813 | 0.6842 | -0.6052 | NET_NEGATIVE_AFTER_COSTS |
| H08 | Opening gap (>= 0.3%) after a wide previous session | WITH the condition's direction (continuation) | REJECTED | 0.0465 | -0.0023 | -0.0245 | 107 | 0.7847 | -0.6245 | NET_NEGATIVE_AFTER_COSTS |
| H08C | Opening gap (>= 0.3%) (component of H08) | WITH the condition's direction (continuation) | REJECTED | 0.0006 | -0.0169 | -0.0169 | 307 | 0.8552 | -0.6169 | NET_NEGATIVE_AFTER_COSTS |
| H09 | Repeated session-extreme tests with declining bar ranges | WITH the condition's direction (continuation) | REJECTED | 0.0143 | -0.0001 | -0.0066 | 863 | 0.8959 | -0.6066 | NET_NEGATIVE_AFTER_COSTS |

## Domain I: Statistical and mathematical discovery

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S5-01 | move_atr_36 in its discovery top decile (>= 5.1462) | LONG | PROMISING | 0.0288 | 0.0217 | 0.0159 | 739 | 0.0053 | -0.5841 | NET_NEGATIVE_AFTER_COSTS |
| AUTO-S5-02 | dist_open_atr in its discovery top decile (>= 5.8894) | LONG | REJECTED | 0.0221 | 0.0127 | 0.0069 | 1,099 | 0.1258 | -0.5931 | NET_NEGATIVE_AFTER_COSTS |
| AUTO-S5-03 | move_atr_6 in its discovery top decile (>= 1.9531) | LONG | REJECTED | 0.0107 | 0.0099 | 0.0057 | 1,639 | 0.3107 | -0.5943 | NET_NEGATIVE_AFTER_COSTS |
| I01 | Direction of extreme 5-minute moves (> 3 sigma) | positive | PROMISING | 0.0700 | 0.1157 | 0.0443 | 1,196 | 0.0010 | n/a | NOT_TRADE_LIKE |
| I02 | Signed body size x range and the next 30 minutes | positive | REJECTED | 0.0104 | -0.0024 | 0.0009 | 8,943 | 0.3932 | n/a | NOT_TRADE_LIKE |
| I03 | Overnight (gap) return drift | positive | VALIDATED | 0.1190 | 0.1431 | 0.0857 | 813 | 1.39e-08 | n/a | NOT_TRADE_LIKE |
| I04 | Intraday (open-to-close) return drift | negative | PROMISING | -0.0896 | -0.0589 | -0.0353 | 813 | 0.0335 | n/a | NOT_TRADE_LIKE |
| I05 | Upside versus downside excursion over 12 bars | negative | VALIDATED | -0.1834 | -0.2518 | -0.1679 | 4,878 | 1.82e-05 | n/a | NOT_TRADE_LIKE |

## Domain J: Strategy and setup discovery

| ID | Hypothesis | Tested direction | Status | Discovery effect | Confirmation effect | Holdout effect | Holdout n | Holdout p | Holdout net % / trade | Economic verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| J01 | Momentum continuation setup (12-bar move crosses 2.5 ATR) | WITH the condition's direction (continuation) | REJECTED | -0.5926 | -0.5787 | -0.5906 | 2,300 | 1.0000 | -0.5906 | NET_NEGATIVE_AFTER_COSTS |
| J02 | Mean-reversion setup (price 2.5 ATR from its 20-bar mean, fade) | AGAINST the condition (reversal/fade) | REJECTED | -0.6058 | -0.6181 | -0.6105 | 1,206 | 1.0000 | -0.6105 | NET_NEGATIVE_AFTER_COSTS |
| J03 | Failed-breakout reversal setup (fade A01) | AGAINST the condition (reversal/fade) | REJECTED | -0.5976 | -0.5756 | -0.6017 | 504 | 1.0000 | -0.6017 | NET_NEGATIVE_AFTER_COSTS |
| J04 | Opening-range breakout setup (stop at the range midpoint, exit at the close) | WITH the condition's direction (continuation) | REJECTED | -0.5421 | -0.5667 | -0.5901 | 783 | 1.0000 | -0.5901 | NET_NEGATIVE_AFTER_COSTS |
| J05 | Breakout-and-retest setup (opening range) | WITH the condition's direction (continuation) | REJECTED | -0.5833 | -0.6082 | -0.6043 | 720 | 1.0000 | -0.6043 | NET_NEGATIVE_AFTER_COSTS |
| J06 | Pullback continuation setup inside an intraday trend | WITH the condition's direction (continuation) | REJECTED | -0.5837 | -0.5900 | -0.5827 | 737 | 1.0000 | -0.5827 | NET_NEGATIVE_AFTER_COSTS |
| J07 | Volatility-expansion setup (compression then expansion bar) | WITH the condition's direction (continuation) | REJECTED | -0.5740 | -0.5651 | -0.6044 | 121 | 1.0000 | -0.6044 | NET_NEGATIVE_AFTER_COSTS |
| J08 | Session-level directional setup (first hour >= 0.3%, hold to close) | WITH the condition's direction (continuation) | REJECTED | -0.5436 | -0.4961 | -0.6179 | 266 | 1.0000 | -0.6179 | NET_NEGATIVE_AFTER_COSTS |
| J09 | Regime-conditioned momentum (J01 only when aligned with the 10-session trend) | WITH the condition's direction (continuation) | REJECTED | -0.6135 | -0.5980 | -0.6071 | 562 | 1.0000 | -0.6071 | NET_NEGATIVE_AFTER_COSTS |
| J10 | Multi-condition setup: quiet previous session + opening-range breakout | WITH the condition's direction (continuation) | REJECTED | -0.5318 | -0.5478 | -0.5845 | 309 | 1.0000 | -0.5845 | NET_NEGATIVE_AFTER_COSTS |
| J11 | Overnight hold (buy at the last bar's open, sell at the next open) | LONG | REJECTED | -0.4827 | -0.4549 | -0.5208 | 812 | 1.0000 | -0.5208 | NET_NEGATIVE_AFTER_COSTS |
| J12 | Intraday hold (buy at 09:20 open, sell at the close) | LONG | REJECTED | -0.6336 | -0.6316 | -0.6064 | 813 | 1.0000 | -0.6064 | NET_NEGATIVE_AFTER_COSTS |
| J13 | Multi-session hold in the 10-session trend direction (to the next close) | AGAINST the condition (reversal/fade) | REJECTED | -0.5220 | -0.5559 | -0.5669 | 234 | 1.0000 | -0.5669 | NET_NEGATIVE_AFTER_COSTS |
| J201 | M3.2 pattern 'trend_continuation' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5870 | -0.5685 | -0.6036 | 813 | 1.0000 | -0.6036 | NET_NEGATIVE_AFTER_COSTS |
| J202 | M3.2 pattern 'trend_reversal' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5621 | -0.5701 | -0.5928 | 801 | 1.0000 | -0.5928 | NET_NEGATIVE_AFTER_COSTS |
| J203 | M3.2 pattern 'swing_breakout' held to the session close (longer horizon) | AGAINST the condition (reversal/fade) | REJECTED | -0.5791 | -0.5618 | -0.5861 | 804 | 1.0000 | -0.5861 | NET_NEGATIVE_AFTER_COSTS |
| J204 | M3.2 pattern 'swing_breakdown' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5832 | -0.6017 | -0.5960 | 795 | 1.0000 | -0.5960 | NET_NEGATIVE_AFTER_COSTS |
| J205 | M3.2 pattern 'range_expansion' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5959 | -0.5963 | -0.6078 | 811 | 1.0000 | -0.6078 | NET_NEGATIVE_AFTER_COSTS |
| J206 | M3.2 pattern 'range_contraction' held to the session close (longer horizon) | AGAINST the condition (reversal/fade) | REJECTED | -0.5995 | -0.5970 | -0.6254 | 813 | 1.0000 | -0.6254 | NET_NEGATIVE_AFTER_COSTS |
| J207 | M3.2 pattern 'volatility_shift_high' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5816 | -0.5619 | -0.6062 | 605 | 1.0000 | -0.6062 | NET_NEGATIVE_AFTER_COSTS |
| J208 | M3.2 pattern 'momentum_ignition' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5697 | -0.5983 | -0.6133 | 812 | 1.0000 | -0.6133 | NET_NEGATIVE_AFTER_COSTS |
| J209 | M3.2 pattern 'pullback_recovery' held to the session close (longer horizon) | AGAINST the condition (reversal/fade) | REJECTED | -0.5697 | -0.5975 | -0.6061 | 780 | 1.0000 | -0.6061 | NET_NEGATIVE_AFTER_COSTS |
| J210 | M3.2 pattern 'opening_segment_continuation' held to the session close (longer horizon) | WITH the condition's direction (continuation) | REJECTED | -0.5925 | -0.5431 | -0.5961 | 812 | 1.0000 | -0.5961 | NET_NEGATIVE_AFTER_COSTS |
| J211 | M3.2 pattern 'nifty_index_decision_v1.momentum_setup' held to the session close (longer horizon) | AGAINST the condition (reversal/fade) | REJECTED | -0.5924 | -0.5689 | -0.5834 | 813 | 1.0000 | -0.5834 | NET_NEGATIVE_AFTER_COSTS |

## Multi-condition interaction comparisons (holdout)

Combination effect versus each component (same metric, same tested direction where marked).

| ID | Combination | Status | Combination effect | Components | Outperforms |
|---|---|---|---|---|---|
| H04 | Strong-body bar in the opening segment of a HIGH-volatility regime | PROMISING | 0.0879 | A07: -0.0056 (n=1474, different direction) | - |
| H06 | Pullback-and-resume bar inside a 10-session trend regime | PROMISING | 0.0301 | H06C: 0.0067 (n=2609) | yes |
| AUTO-S6-02 | or_breakout within context 'segment_MIDDAY' (12 bars) | EXPLORATORY | 0.0022 | or_breakout alone (same horizon and direction): -0.0018 (n=775) | yes |
| AUTO-S6-03 | open_recross within context 'trend_opposed' (12 bars) | REJECTED | 0.0435 | open_recross alone (same horizon and direction): 0.0127 (n=455) | yes |
| H01 | Opening-range breakout after a quiet previous session | REJECTED | 0.0324 | C06: 0.0181 (n=783) | yes |
| H03 | Large candle (>= 2 ATR) followed by a failed continuation bar | REJECTED | 0.0053 | A13: -0.0077 (n=275, different direction); E09: -0.0840 (n=9, different direction) | - |
| AUTO-S6-04 | or_breakout within context 'trend_opposed' (6 bars) | REJECTED | 0.0106 | or_breakout alone (same horizon and direction): -0.0029 (n=779) | yes |
| H08 | Opening gap (>= 0.3%) after a wide previous session | REJECTED | -0.0245 | H08C: -0.0169 (n=307) | no |
| H05 | Rejection at the previous-day extreme after a >= 2 ATR approach | REJECTED | -0.0281 | A04: -0.0200 (n=274); A08: 0.0004 (n=1279) | no |
| H02 | Rejection at the previous-day extreme after a trending previous session | REJECTED | -0.0254 | A04: -0.0200 (n=274) | no |
| AUTO-S6-01 | or_breakout within context 'segment_MIDDAY' (6 bars) | REJECTED | -0.0036 | or_breakout alone (same horizon and direction): -0.0029 (n=779) | no |
| H09 | Repeated session-extreme tests with declining bar ranges | REJECTED | -0.0066 | A05: 0.0061 (n=1069) | no |
| H07 | First-hour direction carried into the afternoon after midday compression | REJECTED | -0.0261 | H07C: -0.0052 (n=813) | no |
| J09 | Regime-conditioned momentum (J01 only when aligned with the 10-session trend) | REJECTED | -0.6071 | J01: -0.5906 (n=2300) | no |
| J10 | Multi-condition setup: quiet previous session + opening-range breakout | REJECTED | -0.5845 | J04: -0.5901 (n=783) | yes |

## Strategy and setup discovery (domain J): economics after costs

| ID | Period | Trades | Gross mean % | Net mean % | Win rate (net) | Profit factor | Total net % (notional) | Max drawdown % | Max consecutive losses | Trades / year | Median MFE % | Median MAE % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| J01 | DISCOVERY | 4131 | 0.0074 | -0.5926 | 0.014 | 0.00889 | -2447.9 | 2447.9 | 1414 | 751 | 0.129 | 0.121 |
| J01 | HOLDOUT | 2300 | 0.0094 | -0.5906 | 0.003 | 0.00113 | -1358.4 | 1358.4 | 1112 | 696 | 0.114 | 0.110 |
| J02 | DISCOVERY | 2497 | -0.0058 | -0.6058 | 0.008 | 0.00553 | -1512.7 | 1512.7 | 1772 | 454 | 0.097 | 0.116 |
| J02 | HOLDOUT | 1206 | -0.0105 | -0.6105 | 0.002 | 0.00125 | -736.2 | 736.2 | 652 | 365 | 0.087 | 0.100 |
| J03 | DISCOVERY | 832 | 0.0024 | -0.5976 | 0.011 | 0.00868 | -497.2 | 497.2 | 334 | 151 | 0.106 | 0.111 |
| J03 | HOLDOUT | 504 | -0.0017 | -0.6017 | 0.000 | 0.00 | -303.3 | 303.3 | 504 | 153 | 0.094 | 0.100 |
| J04 | DISCOVERY | 1322 | 0.0579 | -0.5421 | 0.127 | 0.11 | -716.7 | 716.7 | 55 | 240 | 0.234 | 0.198 |
| J04 | HOLDOUT | 783 | 0.0099 | -0.5901 | 0.064 | 0.04 | -462.1 | 462.1 | 143 | 237 | 0.200 | 0.193 |
| J05 | DISCOVERY | 1227 | 0.0167 | -0.5833 | 0.012 | 0.00809 | -715.8 | 715.8 | 697 | 223 | 0.109 | 0.101 |
| J05 | HOLDOUT | 720 | -0.0043 | -0.6043 | 0.000 | 0.00 | -435.1 | 435.1 | 720 | 218 | 0.094 | 0.101 |
| J06 | DISCOVERY | 1417 | 0.0163 | -0.5837 | 0.013 | 0.00939 | -827.1 | 827.1 | 500 | 257 | 0.116 | 0.112 |
| J06 | HOLDOUT | 737 | 0.0173 | -0.5827 | 0.004 | 0.00277 | -429.4 | 429.4 | 399 | 223 | 0.117 | 0.095 |
| J07 | DISCOVERY | 157 | 0.0259 | -0.5740 | 0.006 | 0.00386 | -90.1 | 90.1 | 149 | 29 | 0.123 | 0.073 |
| J07 | HOLDOUT | 121 | -0.0044 | -0.6044 | 0.000 | 0.00 | -73.1 | 73.1 | 121 | 37 | 0.056 | 0.068 |
| J08 | DISCOVERY | 523 | 0.0564 | -0.5436 | 0.228 | 0.19 | -284.3 | 284.3 | 48 | 95 | 0.407 | 0.291 |
| J08 | HOLDOUT | 266 | -0.0179 | -0.6179 | 0.094 | 0.06 | -164.4 | 165.1 | 48 | 80 | 0.305 | 0.338 |
| J09 | DISCOVERY | 1032 | -0.0135 | -0.6135 | 0.017 | 0.00714 | -633.1 | 633.1 | 512 | 187 | 0.115 | 0.124 |
| J09 | HOLDOUT | 562 | -0.0071 | -0.6071 | 0.002 | 0.000113 | -341.2 | 341.2 | 292 | 170 | 0.101 | 0.108 |
| J10 | DISCOVERY | 509 | 0.0681 | -0.5318 | 0.110 | 0.09 | -270.7 | 270.7 | 112 | 92 | 0.236 | 0.174 |
| J10 | HOLDOUT | 309 | 0.0154 | -0.5845 | 0.065 | 0.03 | -180.6 | 180.7 | 51 | 93 | 0.198 | 0.165 |
| J11 | DISCOVERY | 1353 | 0.1174 | -0.4827 | 0.104 | 0.10 | -653.1 | 653.4 | 81 | 246 | 0.166 | 0.053 |
| J11 | HOLDOUT | 812 | 0.0793 | -0.5208 | 0.063 | 0.04 | -422.9 | 423.9 | 75 | 246 | 0.105 | 0.051 |
| J12 | DISCOVERY | 1353 | -0.0336 | -0.6336 | 0.167 | 0.13 | -857.2 | 857.3 | 39 | 246 | 0.320 | 0.419 |
| J12 | HOLDOUT | 813 | -0.0064 | -0.6064 | 0.138 | 0.07 | -493.0 | 493.0 | 32 | 246 | 0.302 | 0.331 |
| J13 | DISCOVERY | 386 | 0.0780 | -0.5220 | 0.267 | 0.27 | -201.5 | 202.8 | 12 | 70 | 0.488 | 0.384 |
| J13 | HOLDOUT | 234 | 0.0331 | -0.5669 | 0.158 | 0.12 | -132.7 | 132.7 | 26 | 71 | 0.418 | 0.342 |
| J201 | DISCOVERY | 1354 | 0.0129 | -0.5870 | 0.157 | 0.12 | -794.8 | 794.8 | 56 | 246 | 0.354 | 0.307 |
| J201 | HOLDOUT | 813 | -0.0036 | -0.6036 | 0.091 | 0.05 | -490.8 | 491.3 | 52 | 246 | 0.268 | 0.261 |
| J202 | DISCOVERY | 1336 | 0.0379 | -0.5621 | 0.141 | 0.14 | -751.0 | 751.0 | 42 | 243 | 0.298 | 0.302 |
| J202 | HOLDOUT | 801 | 0.0072 | -0.5928 | 0.081 | 0.05 | -474.9 | 475.4 | 81 | 242 | 0.246 | 0.237 |
| J203 | DISCOVERY | 1335 | 0.0209 | -0.5791 | 0.149 | 0.11 | -773.1 | 773.1 | 47 | 243 | 0.364 | 0.282 |
| J203 | HOLDOUT | 804 | 0.0139 | -0.5861 | 0.098 | 0.06 | -471.3 | 471.5 | 52 | 243 | 0.285 | 0.241 |
| J204 | DISCOVERY | 1334 | 0.0167 | -0.5832 | 0.150 | 0.12 | -778.0 | 778.0 | 44 | 242 | 0.325 | 0.285 |
| J204 | HOLDOUT | 795 | 0.0040 | -0.5960 | 0.101 | 0.06 | -473.8 | 474.1 | 51 | 241 | 0.268 | 0.242 |
| J205 | DISCOVERY | 1354 | 0.0040 | -0.5959 | 0.168 | 0.13 | -806.9 | 806.9 | 64 | 246 | 0.377 | 0.323 |
| J205 | HOLDOUT | 811 | -0.0078 | -0.6078 | 0.118 | 0.06 | -493.0 | 493.8 | 47 | 245 | 0.297 | 0.299 |
| J206 | DISCOVERY | 1353 | 0.0004 | -0.5995 | 0.138 | 0.13 | -811.2 | 811.2 | 79 | 246 | 0.316 | 0.349 |
| J206 | HOLDOUT | 813 | -0.0254 | -0.6254 | 0.091 | 0.04 | -508.4 | 508.4 | 51 | 246 | 0.260 | 0.266 |
| J207 | DISCOVERY | 1067 | 0.0183 | -0.5816 | 0.144 | 0.12 | -620.6 | 620.6 | 44 | 194 | 0.316 | 0.281 |
| J207 | HOLDOUT | 605 | -0.0062 | -0.6062 | 0.119 | 0.06 | -366.8 | 367.7 | 52 | 183 | 0.277 | 0.292 |
| J208 | DISCOVERY | 1354 | 0.0303 | -0.5697 | 0.157 | 0.14 | -771.3 | 771.3 | 68 | 246 | 0.317 | 0.340 |
| J208 | HOLDOUT | 812 | -0.0133 | -0.6133 | 0.110 | 0.05 | -498.0 | 498.0 | 35 | 246 | 0.256 | 0.294 |
| J209 | DISCOVERY | 1297 | 0.0303 | -0.5697 | 0.135 | 0.13 | -738.9 | 738.9 | 60 | 236 | 0.272 | 0.316 |
| J209 | HOLDOUT | 780 | -0.0061 | -0.6061 | 0.087 | 0.05 | -472.7 | 473.3 | 98 | 236 | 0.216 | 0.232 |
| J210 | DISCOVERY | 1351 | 0.0075 | -0.5925 | 0.164 | 0.12 | -800.5 | 800.5 | 51 | 245 | 0.359 | 0.324 |
| J210 | HOLDOUT | 812 | 0.0039 | -0.5961 | 0.118 | 0.05 | -484.0 | 484.1 | 84 | 246 | 0.298 | 0.288 |
| J211 | DISCOVERY | 1354 | 0.0076 | -0.5924 | 0.154 | 0.15 | -802.1 | 802.1 | 35 | 246 | 0.350 | 0.354 |
| J211 | HOLDOUT | 813 | 0.0166 | -0.5834 | 0.132 | 0.08 | -474.3 | 474.4 | 34 | 246 | 0.315 | 0.294 |

Parameter sensitivity (holdout mean of the claim metric for each pre-declared variant):

- J01: {'stop_atr': 1.005, 'target_atr': 2.01} -> -0.5958 (n=2726); {'stop_atr': 1.005} -> -0.5923 (n=2523); {'stop_atr': 1.005, 'target_atr': 4.5} -> -0.5913 (n=2397); {'target_atr': 2.01} -> -0.5951 (n=2526); {'target_atr': 4.5} -> -0.5888 (n=2155); {'stop_atr': 2.25, 'target_atr': 2.01} -> -0.5932 (n=2351); {'stop_atr': 2.25} -> -0.5900 (n=2118); {'stop_atr': 2.25, 'target_atr': 4.5} -> -0.5881 (n=1974)
- J02: {'stop_atr': 1.005, 'target_atr': 1.005} -> -0.6064 (n=1327); {'stop_atr': 1.005} -> -0.6052 (n=1293); {'stop_atr': 1.005, 'target_atr': 2.25} -> -0.6064 (n=1280); {'target_atr': 1.005} -> -0.6098 (n=1258); {'target_atr': 2.25} -> -0.6104 (n=1186); {'stop_atr': 2.25, 'target_atr': 1.005} -> -0.6127 (n=1188); {'stop_atr': 2.25} -> -0.6140 (n=1128); {'stop_atr': 2.25, 'target_atr': 2.25} -> -0.6141 (n=1102)
- J03: {'stop_atr': 0.67, 'target_atr': 1.34} -> -0.6033 (n=505); {'stop_atr': 0.67} -> -0.6039 (n=505); {'stop_atr': 0.67, 'target_atr': 3.0} -> -0.6004 (n=505); {'target_atr': 1.34} -> -0.5991 (n=504); {'target_atr': 3.0} -> -0.5990 (n=504); {'stop_atr': 1.5, 'target_atr': 1.34} -> -0.5982 (n=504); {'stop_atr': 1.5} -> -0.5978 (n=504); {'stop_atr': 1.5, 'target_atr': 3.0} -> -0.5930 (n=504)
- J04: {'stop_or_mid': False} -> -0.6026 (n=783); {'stop_or_mid': False, 'stop_atr': 2.0} -> -0.5957 (n=783)
- J05: {'stop_atr': 0.67, 'target_atr': 1.34} -> -0.6018 (n=720); {'stop_atr': 0.67} -> -0.6048 (n=720); {'stop_atr': 0.67, 'target_atr': 3.0} -> -0.5998 (n=720); {'target_atr': 1.34} -> -0.5998 (n=720); {'target_atr': 3.0} -> -0.5988 (n=720); {'stop_atr': 1.5, 'target_atr': 1.34} -> -0.6029 (n=720); {'stop_atr': 1.5} -> -0.6063 (n=720); {'stop_atr': 1.5, 'target_atr': 3.0} -> -0.6006 (n=720)
- J06: {'stop_atr': 1.005, 'target_atr': 1.675} -> -0.5884 (n=814); {'stop_atr': 1.005} -> -0.5903 (n=783); {'stop_atr': 1.005, 'target_atr': 3.75} -> -0.5883 (n=751); {'target_atr': 1.675} -> -0.5843 (n=773); {'target_atr': 3.75} -> -0.5795 (n=701); {'stop_atr': 2.25, 'target_atr': 1.675} -> -0.5834 (n=728); {'stop_atr': 2.25} -> -0.5836 (n=683); {'stop_atr': 2.25, 'target_atr': 3.75} -> -0.5767 (n=645)
- J07: {'stop_atr': 0.67, 'target_atr': 1.34} -> -0.6036 (n=122); {'stop_atr': 0.67} -> -0.6030 (n=121); {'stop_atr': 0.67, 'target_atr': 3.0} -> -0.5979 (n=121); {'target_atr': 1.34} -> -0.6057 (n=122); {'target_atr': 3.0} -> -0.5969 (n=121); {'stop_atr': 1.5, 'target_atr': 1.34} -> -0.6118 (n=121); {'stop_atr': 1.5} -> -0.6092 (n=119); {'stop_atr': 1.5, 'target_atr': 3.0} -> -0.5987 (n=117)
- J08: {'min_move_pct': 0.2} -> -0.6000 (n=413); {'min_move_pct': 0.5} -> -0.6143 (n=105)
- J09: {'stop_atr': 1.005, 'target_atr': 2.01} -> -0.5999 (n=649); {'stop_atr': 1.005} -> -0.6009 (n=608); {'stop_atr': 1.005, 'target_atr': 4.5} -> -0.6037 (n=584); {'target_atr': 2.01} -> -0.6028 (n=606); {'target_atr': 4.5} -> -0.6088 (n=537); {'stop_atr': 2.25, 'target_atr': 2.01} -> -0.6074 (n=584); {'stop_atr': 2.25} -> -0.6126 (n=537); {'stop_atr': 2.25, 'target_atr': 4.5} -> -0.6152 (n=512)
- J10: {'max_prev_range_norm': 0.7} -> -0.6003 (n=231); {'max_prev_range_norm': 0.9} -> -0.5856 (n=392)
- J201: {'exit': 'TIME', 'horizon': 24} -> -0.6045 (n=1432); {'exit': 'TIME', 'horizon': 48} -> -0.6141 (n=764)
- J202: {'exit': 'TIME', 'horizon': 24} -> -0.6009 (n=1119); {'exit': 'TIME', 'horizon': 48} -> -0.5974 (n=632)
- J203: {'exit': 'TIME', 'horizon': 24} -> -0.5839 (n=1219); {'exit': 'TIME', 'horizon': 48} -> -0.5716 (n=667)
- J204: {'exit': 'TIME', 'horizon': 24} -> -0.5934 (n=1145); {'exit': 'TIME', 'horizon': 48} -> -0.5656 (n=616)
- J205: {'exit': 'TIME', 'horizon': 24} -> -0.5921 (n=1245); {'exit': 'TIME', 'horizon': 48} -> -0.5951 (n=738)
- J206: {'exit': 'TIME', 'horizon': 24} -> -0.6192 (n=1195); {'exit': 'TIME', 'horizon': 48} -> -0.6288 (n=798)
- J207: {'exit': 'TIME', 'horizon': 24} -> -0.6066 (n=622); {'exit': 'TIME', 'horizon': 48} -> -0.5963 (n=513)
- J208: {'exit': 'TIME', 'horizon': 24} -> -0.6189 (n=1443); {'exit': 'TIME', 'horizon': 48} -> -0.6138 (n=770)
- J209: {'exit': 'TIME', 'horizon': 24} -> -0.6099 (n=1007); {'exit': 'TIME', 'horizon': 48} -> -0.5874 (n=558)
- J210: {'exit': 'TIME', 'horizon': 24} -> -0.6017 (n=812); {'exit': 'TIME', 'horizon': 48} -> -0.5990 (n=812)
- J211: {'exit': 'TIME', 'horizon': 24} -> -0.5984 (n=1657); {'exit': 'TIME', 'horizon': 48} -> -0.5846 (n=812)

## Cost-adjusted performance

- Trade-like hypotheses with holdout trades: 76. Positive holdout gross mean: 38. Positive holdout net mean after the INR 60 (0.60%) round trip: 0.
- Largest holdout gross means per trade: H04 0.0879%; J11 0.0793%; AUTO-S6-03 0.0435%; J13 0.0331%; H01 0.0324%; H06 0.0301%; C07 0.0243%; B11 0.0189%
- Break-even: a trade must gain about 0.60% gross on INR 10,000 before it earns anything; the median favourable excursion of most setups is 0.1-0.4%.

## Out-of-sample and walk-forward results (VALIDATED and PROMISING)

| ID | Status | Fold 1 | Fold 2 | Fold 3 | Fold 4 |
|---|---|---|---|---|---|
| AUTO-S7-01 | VALIDATED | -0.8187 (n=966) | -0.9610 (n=833) | -0.8293 (n=966) | -0.7629 (n=1204) |
| AUTO-S7-02 | VALIDATED | -0.7964 (n=1204) | -0.9626 (n=826) | -0.6900 (n=441) | -0.4749 (n=441) |
| AUTO-S7-03 | VALIDATED | -0.7404 (n=196) | -0.9668 (n=714) | -0.7138 (n=966) | -0.6096 (n=728) |
| B01 | VALIDATED | 0.4509 (n=1690) | 0.3908 (n=1695) | 0.5292 (n=1695) | 0.4448 (n=1695) |
| B02 | VALIDATED | 0.2314 (n=338) | 0.2607 (n=339) | 0.2334 (n=339) | 0.1233 (n=339) |
| B05 | VALIDATED | 0.3237 (n=3380) | 0.3396 (n=3390) | 0.2417 (n=3390) | 0.1740 (n=3390) |
| B06 | VALIDATED | 0.5746 (n=338) | 0.5254 (n=339) | 0.5210 (n=339) | 0.3679 (n=339) |
| B09 | VALIDATED | 0.3841 (n=338) | 0.3503 (n=339) | 0.5125 (n=339) | 0.4368 (n=339) |
| C09 | VALIDATED | 0.5115 (n=338) | 0.4882 (n=339) | 0.4561 (n=339) | 0.5804 (n=339) |
| C10 | VALIDATED | 0.1789 (n=338) | 0.1891 (n=339) | 0.1663 (n=339) | 0.0985 (n=339) |
| C13 | VALIDATED | 0.1078 (n=338) | 0.2034 (n=339) | 0.1444 (n=339) | 0.1739 (n=339) |
| C14 | VALIDATED | 0.3933 (n=338) | 0.3567 (n=339) | 0.6575 (n=339) | 0.5033 (n=339) |
| F01 | VALIDATED | 0.5258 (n=338) | 0.5647 (n=339) | 0.5214 (n=339) | 0.3870 (n=339) |
| I03 | VALIDATED | 0.2166 (n=338) | 0.0633 (n=339) | 0.1203 (n=339) | 0.0348 (n=339) |
| F04 | VALIDATED | 0.6793 (n=338) | 1.1045 (n=339) | 0.8958 (n=339) | 0.4900 (n=339) |
| I05 | VALIDATED | -0.3090 (n=2028) | -0.1653 (n=2034) | -0.1447 (n=2034) | -0.1872 (n=2034) |
| C05 | VALIDATED | -0.0383 (n=338) | -0.0455 (n=339) | -0.0342 (n=339) | -0.0308 (n=339) |
| B07 | PROMISING | 0.1181 (n=338) | 0.1264 (n=339) | 0.2363 (n=339) | 0.2016 (n=339) |
| I01 | PROMISING | 0.1345 (n=446) | 0.0386 (n=414) | 0.0714 (n=497) | 0.0399 (n=526) |
| H04 | PROMISING | 0.2212 (n=10) | 0.0003 (n=44) | 0.1206 (n=41) | 0.0627 (n=53) |
| D09 | PROMISING | -0.0107 (n=8139) | -0.0093 (n=9059) | -0.0224 (n=8847) | -0.0166 (n=10582) |
| AUTO-S5-01 | PROMISING | 0.0297 (n=273) | 0.0060 (n=297) | 0.0161 (n=346) | 0.0221 (n=312) |
| G02 | PROMISING | 0.1270 (n=338) | 0.0483 (n=339) | 0.0848 (n=339) | 0.1775 (n=339) |
| G06 | PROMISING | 0.2380 (n=338) | 0.1405 (n=339) | 0.0974 (n=339) | 0.2768 (n=339) |
| D04 | PROMISING | 0.0138 (n=219) | 0.0159 (n=185) | 0.0117 (n=217) | 0.0150 (n=184) |
| I04 | PROMISING | -0.0847 (n=338) | -0.0504 (n=339) | -0.0126 (n=339) | -0.0314 (n=339) |
| H06 | PROMISING | 0.0316 (n=335) | -0.0026 (n=378) | 0.0228 (n=311) | 0.0400 (n=357) |

Folds (post-discovery, anchored): 1: 2020-07-27 to 2021-12-07; 2: 2021-12-08 to 2023-04-21; 3: 2023-04-24 to 2024-09-05; 4: 2024-09-06 to 2026-01-21

## Multiple-testing and overfitting audit

| Scanner | Candidates screened (discovery only) | Promoted to hypotheses |
|---|---|---|
| S1 | 68 | 1 |
| S2 | 20 | 3 |
| S3 | 12 | 0 |
| S4 | 24 | 0 |
| S5 | 24 | 3 |
| S6 | 252 | 4 |
| S7 | 12 | 3 |

- Testable hypotheses m = 135; Bonferroni alpha/m = 0.00037; screened candidates (discovery data only, never confirmation/holdout) = 412.
- Holdout p-values: 28 of 135 below 0.05 (about 7 expected if every null were true); 18 pass Bonferroni; 13 have BH q <= 0.05 (reported only).
- Direction agreement: the discovery-fixed direction held in the holdout for 62 of 135 hypotheses (about half expected without information).
- Holdout/discovery effect retention: median 0.25 across 111 hypotheses with a positive discovery effect (shrinkage indicates selection effects).
- Autonomous hypotheses: 14 promoted; statuses {'VALIDATED': 3, 'PROMISING': 1, 'EXPLORATORY': 4, 'REJECTED': 6}.
- Thresholds and minimums were fixed before evaluation (discovery_validation.v1, PROVISIONAL) and were not changed after seeing results. M3.2 thresholds and records were not modified.
- Holdout reuse: the holdout equals the M3.2 out-of-sample period, which M3.2 used once for its 11 pattern families (all REJECTED or EXPLORATORY). M3.3 hypotheses were fixed on discovery data; no M3.3 parameter was tuned on holdout results.

## Failed, rejected and untestable hypotheses

| ID | Hypothesis | Status | Main reasons |
|---|---|---|---|
| A01 | False breakout of the previous-day high/low (close back inside within 3 bars) | REJECTED | holdout_direction: holdout effect -0.00492025122314687; holdout_bonferroni: holdout p=0.7545596744571792 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.395 vs minimum 0.5 |
| A02 | First close beyond the previous-day high/low (breakout) | REJECTED | holdout_direction: holdout effect -0.0027379753789102046; holdout_bonferroni: holdout p=0.8558183866369473 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.244 vs minimum 0.5 |
| A03 | Breakout beyond the previous-day extreme on a large bar (range >= 2 ATR) | EXPLORATORY | holdout_bonferroni: holdout p=0.3402142819455804 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.201 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction |
| A04 | Test and rejection of the previous-day high/low (wick >= 50% of the bar) | REJECTED | confirmation_direction: confirmation effect -0.00493712792601211; holdout_direction: holdout effect -0.0199925392912357; holdout_bonferroni: holdout p=0.9649288815020785 vs alpha/m=0.00037 (m=135) |
| A05 | Second re-test without a close beyond the session extreme | REJECTED | confirmation_direction: confirmation effect -0.005930913396990733; holdout_bonferroni: holdout p=0.1174524052637643 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction |
| A06 | Long-wick rejection bar (wick >= 60%, range >= 1.5 ATR) | REJECTED | holdout_direction: holdout effect -0.01921139312075509; holdout_bonferroni: holdout p=0.9977940596358796 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.546 vs minimum 0.5 |
| A07 | Strong-body bar (body >= 80% of range, range >= 1.5 ATR) | REJECTED | holdout_direction: holdout effect -0.005619671460500655; holdout_bonferroni: holdout p=0.9960763398104792 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.327 vs minimum 0.5 |
| A08 | Momentum exhaustion (12-bar move >= 3 ATR, then a small body) | REJECTED | holdout_bonferroni: holdout p=0.4620228047373523 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.132 vs minimum 0.5; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout |
| A09 | Sharp reversal bar after an extended move (>= 3 ATR in 12 bars) | REJECTED | holdout_direction: holdout effect -0.004842550468144196; holdout_bonferroni: holdout p=0.6580186068916603 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -4.595 vs minimum 0.5 |
| A10 | Consolidation after a strong move (2.5 ATR move, then 6 quiet bars) | INSUFFICIENT_DATA | confirmation n=18 < 20 (PROVISIONAL minimum) |
| A11 | Failed reversal attempt inside a trend | REJECTED | holdout_bonferroni: holdout p=0.27880085992196285 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.442 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction |
| A12 | Compression (12-bar range <= 2 ATR) then an expansion bar | REJECTED | holdout_direction: holdout effect -0.0026271286543168185; holdout_bonferroni: holdout p=0.9690368100606863 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.072 vs minimum 0.5 |
| A13 | Expansion bar (>= 2 ATR) followed by an immediate retracement | REJECTED | confirmation_direction: confirmation effect -0.036576603888323275; holdout_direction: holdout effect -0.007745476926475375; holdout_bonferroni: holdout p=0.7296831535399871 vs alpha/m=0.00037 (m=135) |
| A14 | Repeated failed attempts at new session extremes (>= 3 in 12 bars) | REJECTED | confirmation_direction: confirmation effect -0.0047414791641609; holdout_direction: holdout effect -0.005222411860748473; holdout_bonferroni: holdout p=0.9479445443695564 vs alpha/m=0.00037 (m=135) |
| A15 | Bullish versus bearish large-candle follow-through asymmetry | REJECTED | confirmation_direction: confirmation effect -0.014959341454536697; holdout_bonferroni: holdout p=0.143164934037399 vs alpha/m=0.00037 (m=135); subperiod_years: 7/12 calendar years hold the direction |
| AUTO-S1-01 | Time-slot drift: bar opening 11:00 | REJECTED | holdout_direction: holdout effect -0.006246421135467356; holdout_bonferroni: holdout p=0.9791907684918664 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.409 vs minimum 0.5 |
| AUTO-S2-01 | Monday opening segment return | EXPLORATORY | holdout_bonferroni: holdout p=0.1319250467262578 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.385 vs minimum 0.5 |
| AUTO-S2-02 | Tuesday opening segment return | EXPLORATORY | confirmation_direction: confirmation effect -0.02904061372112884; holdout_bonferroni: holdout p=0.0022003797007312162 vs alpha/m=0.00037 (m=135) |
| AUTO-S2-03 | Wednesday opening segment return | EXPLORATORY | holdout_bonferroni: holdout p=0.3821649742500388 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.093 vs minimum 0.5 |
| AUTO-S5-02 | dist_open_atr in its discovery top decile (>= 5.8894) | REJECTED | holdout_bonferroni: holdout p=0.12583728886506718 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.313 vs minimum 0.5 |
| AUTO-S5-03 | move_atr_6 in its discovery top decile (>= 1.9531) | REJECTED | holdout_bonferroni: holdout p=0.3106543519035063 vs alpha/m=0.00037 (m=135) |
| AUTO-S6-01 | or_breakout within context 'segment_MIDDAY' (6 bars) | REJECTED | holdout_direction: holdout effect -0.003603509107638044; holdout_bonferroni: holdout p=0.8340828227000422 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.062 vs minimum 0.5 |
| AUTO-S6-02 | or_breakout within context 'segment_MIDDAY' (12 bars) | EXPLORATORY | holdout_bonferroni: holdout p=0.7049821944257213 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.031 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction |
| AUTO-S6-03 | open_recross within context 'trend_opposed' (12 bars) | REJECTED | holdout_bonferroni: holdout p=0.053515705803006394 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.449 vs minimum 0.5 |
| AUTO-S6-04 | or_breakout within context 'trend_opposed' (6 bars) | REJECTED | holdout_bonferroni: holdout p=0.38731166608867423 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.265 vs minimum 0.5 |
| B03 | Range compression and the next 12 bars' range | REJECTED | confirmation_direction: confirmation effect -0.07111466753518803; holdout_bonferroni: holdout p=0.45162105654830015 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.133 vs minimum 0.5 |
| B04 | Two consecutive large same-direction candles (>= 1.5 ATR) | REJECTED | holdout_direction: holdout effect -0.008007339167587044; holdout_bonferroni: holdout p=0.7599350236452351 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.257 vs minimum 0.5 |
| B08 | Opening volatility and session reversal | REJECTED | confirmation_direction: confirmation effect -0.10805002906029644; holdout_bonferroni: holdout p=0.16217645355394492 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction |
| B10 | Very high-volatility bar (range >= 2.5 ATR) | REJECTED | holdout_bonferroni: holdout p=0.23588525288729426 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.341 vs minimum 0.5 |
| B11 | ATR expansion (>= 30% in 12 bars) with a directional move | REJECTED | holdout_bonferroni: holdout p=0.5931232939110481 vs alpha/m=0.00037 (m=135) |
| C01 | Opening 5-minute bar and the rest of the first hour | REJECTED | holdout_bonferroni: holdout p=0.43556215521267727 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.081 vs minimum 0.5; subperiod_years: 5/11 calendar years hold the direction |
| C02 | Opening 15 minutes and the rest of the session | REJECTED | confirmation_direction: confirmation effect -0.0050496335377795635; holdout_direction: holdout effect -0.06985991340549833; holdout_bonferroni: holdout p=0.7488406195219562 vs alpha/m=0.00037 (m=135) |
| C03 | Opening 30 minutes and the rest of the session | REJECTED | confirmation_direction: confirmation effect -0.001549311558134135; holdout_direction: holdout effect -0.0073704601188179985; holdout_bonferroni: holdout p=0.5335378332190223 vs alpha/m=0.00037 (m=135) |
| C04 | First hour and the rest of the session | REJECTED | confirmation_direction: confirmation effect -0.11058777592084056; holdout_direction: holdout effect -0.04738354208882031; holdout_bonferroni: holdout p=0.7372243090687709 vs alpha/m=0.00037 (m=135) |
| C06 | First close beyond the 30-minute opening range | REJECTED | holdout_bonferroni: holdout p=0.14973482502805918 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.392 vs minimum 0.5 |
| C07 | Opening-range breakout that closes back inside within 2 bars | REJECTED | confirmation_direction: confirmation effect -0.009001311160163169; holdout_bonferroni: holdout p=0.2257316875879678 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction |
| C08 | Morning direction and the rest of the session | REJECTED | holdout_bonferroni: holdout p=0.10762452961866846 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.254 vs minimum 0.5 |
| C11 | Last-hour behaviour after the session's direction to 14:30 | REJECTED | holdout_direction: holdout effect -0.013653705342907559; holdout_bonferroni: holdout p=0.8027576872439998 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.259 vs minimum 0.5 |
| C12 | Directional persistence between consecutive session segments | REJECTED | confirmation_direction: confirmation effect -0.03577822073511242; holdout_direction: holdout effect -0.028265269834477816; holdout_bonferroni: holdout p=0.8310926291627603 vs alpha/m=0.00037 (m=135) |
| C15 | Fraction of the first-hour move retraced by the close | REJECTED | holdout_bonferroni: holdout p=0.21843635942840992 vs alpha/m=0.00037 (m=135) |
| D01 | First touch of the previous-day high/low | REJECTED | holdout_bonferroni: holdout p=0.6517349433950975 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.404 vs minimum 0.5 |
| D02 | First cross of the previous-day close | REJECTED | confirmation_direction: confirmation effect -0.01751078632313875; holdout_direction: holdout effect -0.01240957510460938; holdout_bonferroni: holdout p=0.9547154093356055 vs alpha/m=0.00037 (m=135) |
| D03 | First cross of the previous-day range midpoint | REJECTED | holdout_bonferroni: holdout p=0.8224244744972428 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.196 vs minimum 0.5; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout |
| D05 | Break and retest of the 30-minute opening range | REJECTED | confirmation_direction: confirmation effect -0.009822871148922356; holdout_direction: holdout effect -0.005793939119831598; holdout_bonferroni: holdout p=0.7701310338633593 vs alpha/m=0.00037 (m=135) |
| D06 | Close beyond the latest confirmed intraday swing high/low | REJECTED | holdout_bonferroni: holdout p=0.9990760206882902 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.309 vs minimum 0.5 |
| D07 | Prior tests of the previous-day extreme before the break | REJECTED | confirmation_direction: confirmation effect -0.0019651006916249045; holdout_direction: holdout effect -0.00047121911642924205; holdout_bonferroni: holdout p=0.6560042374237609 vs alpha/m=0.00037 (m=135) |
| D08 | Close through a round 100-point level | REJECTED | holdout_bonferroni: holdout p=0.8357552141455749 vs alpha/m=0.00037 (m=135); parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout |
| D10 | Approach momentum at the previous-day extreme | EXPLORATORY | confirmation_direction: confirmation effect -0.004661491835984158; holdout_bonferroni: holdout p=0.27650042730180113 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.196 vs minimum 0.5 |
| E01 | Lag-1 autocorrelation of 5-minute returns | REJECTED | confirmation_direction: confirmation effect -0.018595481608235452; holdout_direction: holdout effect -0.0025688704027076953; holdout_bonferroni: holdout p=0.62246165865126 vs alpha/m=0.00037 (m=135) |
| E02 | Lag-2 autocorrelation of 5-minute returns | REJECTED | confirmation_direction: confirmation effect -0.01905574763806333; holdout_direction: holdout effect -0.004030935194373089; holdout_bonferroni: holdout p=0.6987481156882582 vs alpha/m=0.00037 (m=135) |
| E03 | 30-minute momentum/reversal (6-bar return vs next 6 bars) | REJECTED | holdout_bonferroni: holdout p=0.41073700442836647 vs alpha/m=0.00037 (m=135); subperiod_years: 4/12 calendar years hold the direction |
| E04 | Four consecutive same-colour candles | REJECTED | holdout_bonferroni: holdout p=0.9528453972524957 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.399 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction |
| E05 | Six consecutive same-colour candles | REJECTED | holdout_bonferroni: holdout p=0.6904131247875959 vs alpha/m=0.00037 (m=135); subperiod_years: 7/12 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout |
| E06 | Four alternating candles | REJECTED | confirmation_direction: confirmation effect -0.0003342937947243624; holdout_direction: holdout effect -0.0003161508147729536; holdout_bonferroni: holdout p=0.5730389491492198 vs alpha/m=0.00037 (m=135) |
| E07 | Three same-direction candles with expanding bodies | REJECTED | holdout_bonferroni: holdout p=0.912618691907362 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.199 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction |
| E08 | Wick asymmetry over the last 6 bars | REJECTED | confirmation_direction: confirmation effect -0.01763335082478914; holdout_direction: holdout effect -0.02278809891154079; holdout_bonferroni: holdout p=0.9662571360703228 vs alpha/m=0.00037 (m=135) |
| E09 | Large candle (>= 2 ATR) followed by a small candle (<= 0.5 ATR) | INSUFFICIENT_DATA | discovery n=16 < 30 (PROVISIONAL minimum); confirmation n=4 < 20 (PROVISIONAL minimum); holdout n=9 < 20 (PROVISIONAL minimum) |
| E10 | Six small candles followed by a large directional candle | INSUFFICIENT_DATA | discovery n=6 < 30 (PROVISIONAL minimum); confirmation n=2 < 20 (PROVISIONAL minimum); holdout n=2 < 20 (PROVISIONAL minimum) |
| E11 | Share of bullish candles in the last 20 bars | REJECTED | holdout_bonferroni: holdout p=0.13760724613312553 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.425 vs minimum 0.5 |
| E12 | Lag-1 autocorrelation in HIGH-volatility regimes | REJECTED | confirmation_direction: confirmation effect -0.02761013023541381; holdout_direction: holdout effect -0.0026513817038942775; holdout_bonferroni: holdout p=0.5652249200038165 vs alpha/m=0.00037 (m=135) |
| E13 | Lag-1 autocorrelation in LOW-volatility regimes | REJECTED | confirmation_direction: confirmation effect -0.00699881482313912; holdout_direction: holdout effect -0.0049834186476065195; holdout_bonferroni: holdout p=0.7318312767294753 vs alpha/m=0.00037 (m=135) |
| E14 | Lag-1 autocorrelation in the opening segment | REJECTED | holdout_direction: holdout effect -0.039609442416332276; holdout_bonferroni: holdout p=0.939414193947039 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.947 vs minimum 0.5 |
| E15 | Lag-1 autocorrelation in the midday segment | REJECTED | confirmation_direction: confirmation effect -0.0017204365893683973; holdout_direction: holdout effect -0.003964981538529444; holdout_bonferroni: holdout p=0.6525833626522883 vs alpha/m=0.00037 (m=135) |
| F02 | Trend regime follow-through | REJECTED | confirmation_direction: confirmation effect -0.12559885499850948; holdout_direction: holdout effect -0.04492004610489864; holdout_bonferroni: holdout p=0.7645733953367997 vs alpha/m=0.00037 (m=135) |
| F03 | Transition into the HIGH volatility regime and large moves | REJECTED | confirmation_direction: confirmation effect -0.5246963448105308; holdout_direction: holdout effect -0.5526383078911249; holdout_bonferroni: holdout p=0.9999998941377166 vs alpha/m=0.00037 (m=135) |
| F05 | Data-driven (k-means) regimes predict session direction | REJECTED | confirmation_direction: confirmation effect -7.166656087420685; holdout_bonferroni: holdout p=0.4071062270151324 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction |
| F06 | Intraday memory regime persistence | REJECTED | holdout_bonferroni: holdout p=0.4846603774017702 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.029 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction |
| G01 | Monday sessions have a different range | REJECTED | holdout_direction: holdout effect -0.02877413231405589; holdout_bonferroni: holdout p=0.7845124455906429 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.579 vs minimum 0.5 |
| G03 | Turn-of-month sessions (last + first 3) return | REJECTED | confirmation_direction: confirmation effect -0.2548161152770906; holdout_direction: holdout effect -0.03307300404179758; holdout_bonferroni: holdout p=0.6820490997881615 vs alpha/m=0.00037 (m=135) |
| G04 | Quarter turn sessions return | REJECTED | holdout_bonferroni: holdout p=0.4668163324495229 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.073 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction |
| G05 | Last session of the month (open-to-close) | REJECTED | confirmation_direction: confirmation effect -0.18721712522353062; holdout_bonferroni: holdout p=0.27494010561505067 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.400 vs minimum 0.5 |
| G07 | Session before a longer closure (data-derived) | REJECTED | confirmation_direction: confirmation effect -0.1656401783714754; holdout_direction: holdout effect -0.03565803310078484; holdout_bonferroni: holdout p=0.6666775857418659 vs alpha/m=0.00037 (m=135) |
| G08 | Session after an unusually large move (top decile) | INSUFFICIENT_DATA | confirmation n=44 < 100 (PROVISIONAL minimum); holdout n=68 < 100 (PROVISIONAL minimum) |
| G09 | Expiry-related calendar effects | INSUFFICIENT_DATA | No verified historical NIFTY expiry dates are available (the NSE calendar file has none and expiry weekdays changed over 2015-2026); expiry dates must not be invented. |
| G10 | Special-session behaviour (Muhurat, budget Saturdays) | INSUFFICIENT_DATA | Special sessions are excluded upstream by the quality checks (5 sessions); no clean sample. |
| G11 | Economic-news / event-driven effects | INSUFFICIENT_DATA | No verified external event dataset is available; event labels must not be invented. |
| H01 | Opening-range breakout after a quiet previous session | REJECTED | holdout_bonferroni: holdout p=0.1057677990202316 vs alpha/m=0.00037 (m=135) |
| H02 | Rejection at the previous-day extreme after a trending previous session | REJECTED | confirmation_direction: confirmation effect -0.009999028436694856; holdout_direction: holdout effect -0.02535491506103837; holdout_bonferroni: holdout p=0.8340802419418823 vs alpha/m=0.00037 (m=135) |
| H03 | Large candle (>= 2 ATR) followed by a failed continuation bar | REJECTED | holdout_bonferroni: holdout p=0.2643413111856528 vs alpha/m=0.00037 (m=135) |
| H05 | Rejection at the previous-day extreme after a >= 2 ATR approach | REJECTED | holdout_direction: holdout effect -0.028106067827737835; holdout_bonferroni: holdout p=0.8112589200934983 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.952 vs minimum 0.5 |
| H06C | Pullback-and-resume bar without the trend-regime filter (component of H06) | REJECTED | holdout_bonferroni: holdout p=0.07050756675071765 vs alpha/m=0.00037 (m=135) |
| H07 | First-hour direction carried into the afternoon after midday compression | REJECTED | holdout_direction: holdout effect -0.02614485400151628; holdout_bonferroni: holdout p=0.9764656040268369 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.372 vs minimum 0.5 |
| H07C | First-hour direction carried into the afternoon (component of H07) | REJECTED | holdout_direction: holdout effect -0.005176632304909197; holdout_bonferroni: holdout p=0.6841956089074632 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.169 vs minimum 0.5 |
| H08 | Opening gap (>= 0.3%) after a wide previous session | REJECTED | confirmation_direction: confirmation effect -0.0023376278532061027; holdout_direction: holdout effect -0.024548355767687626; holdout_bonferroni: holdout p=0.7847180175278262 vs alpha/m=0.00037 (m=135) |
| H08C | Opening gap (>= 0.3%) (component of H08) | REJECTED | confirmation_direction: confirmation effect -0.01693811869102259; holdout_direction: holdout effect -0.016937502138837244; holdout_bonferroni: holdout p=0.8552248797341819 vs alpha/m=0.00037 (m=135) |
| H09 | Repeated session-extreme tests with declining bar ranges | REJECTED | confirmation_direction: confirmation effect -0.00011233791939283138; holdout_direction: holdout effect -0.006603967446363748; holdout_bonferroni: holdout p=0.8959180106911203 vs alpha/m=0.00037 (m=135) |
| I02 | Signed body size x range and the next 30 minutes | REJECTED | confirmation_direction: confirmation effect -0.002432830863673263; holdout_bonferroni: holdout p=0.39320166623746633 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.082 vs minimum 0.5 |
| J01 | Momentum continuation setup (12-bar move crosses 2.5 ATR) | REJECTED | discovery_direction: discovery effect -0.5925763796756919; confirmation_direction: confirmation effect -0.5786650570299963; holdout_direction: holdout effect -0.5906026636290655 |
| J02 | Mean-reversion setup (price 2.5 ATR from its 20-bar mean, fade) | REJECTED | discovery_direction: discovery effect -0.6058111865505351; confirmation_direction: confirmation effect -0.6181469854273121; holdout_direction: holdout effect -0.6104850032936462 |
| J03 | Failed-breakout reversal setup (fade A01) | REJECTED | discovery_direction: discovery effect -0.5976202234070704; confirmation_direction: confirmation effect -0.5756105950670994; holdout_direction: holdout effect -0.6017440410728293 |
| J04 | Opening-range breakout setup (stop at the range midpoint, exit at the close) | REJECTED | discovery_direction: discovery effect -0.5421006806875135; confirmation_direction: confirmation effect -0.5667025165550637; holdout_direction: holdout effect -0.5901303820107615 |
| J05 | Breakout-and-retest setup (opening range) | REJECTED | discovery_direction: discovery effect -0.583334950429878; confirmation_direction: confirmation effect -0.6081934496761694; holdout_direction: holdout effect -0.6043334180387308 |
| J06 | Pullback continuation setup inside an intraday trend | REJECTED | discovery_direction: discovery effect -0.5836754166175766; confirmation_direction: confirmation effect -0.5899569021487704; holdout_direction: holdout effect -0.582672051397503 |
| J07 | Volatility-expansion setup (compression then expansion bar) | REJECTED | discovery_direction: discovery effect -0.5740484975352329; confirmation_direction: confirmation effect -0.5650540611154768; holdout_direction: holdout effect -0.6044415792711152 |
| J08 | Session-level directional setup (first hour >= 0.3%, hold to close) | REJECTED | discovery_direction: discovery effect -0.543608565059236; confirmation_direction: confirmation effect -0.4961399647532688; holdout_direction: holdout effect -0.61791291733014 |
| J09 | Regime-conditioned momentum (J01 only when aligned with the 10-session trend) | REJECTED | discovery_direction: discovery effect -0.6134535646331075; confirmation_direction: confirmation effect -0.5980040383021419; holdout_direction: holdout effect -0.6071404043648447 |
| J10 | Multi-condition setup: quiet previous session + opening-range breakout | REJECTED | discovery_direction: discovery effect -0.531848484875343; confirmation_direction: confirmation effect -0.5478146672931726; holdout_direction: holdout effect -0.5845292745316042 |
| J11 | Overnight hold (buy at the last bar's open, sell at the next open) | REJECTED | discovery_direction: discovery effect -0.4827239187536876; confirmation_direction: confirmation effect -0.45491060858809923; holdout_direction: holdout effect -0.5207932771894772 |
| J12 | Intraday hold (buy at 09:20 open, sell at the close) | REJECTED | discovery_direction: discovery effect -0.6335738043988555; confirmation_direction: confirmation effect -0.6315774913796992; holdout_direction: holdout effect -0.6064192914621602 |
| J13 | Multi-session hold in the 10-session trend direction (to the next close) | REJECTED | discovery_direction: discovery effect -0.5220192731330985; confirmation_direction: confirmation effect -0.5558582341636693; holdout_direction: holdout effect -0.5669392706847481 |
| J201 | M3.2 pattern 'trend_continuation' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5870301877450559; confirmation_direction: confirmation effect -0.5684868400930204; holdout_direction: holdout effect -0.6036313175225441 |
| J202 | M3.2 pattern 'trend_reversal' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5621336147160279; confirmation_direction: confirmation effect -0.5700868375571856; holdout_direction: holdout effect -0.5928385272864928 |
| J203 | M3.2 pattern 'swing_breakout' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5791030490317366; confirmation_direction: confirmation effect -0.5618174363591709; holdout_direction: holdout effect -0.5861341292529929 |
| J204 | M3.2 pattern 'swing_breakdown' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5832378642449948; confirmation_direction: confirmation effect -0.6016776108787693; holdout_direction: holdout effect -0.5959978948145531 |
| J205 | M3.2 pattern 'range_expansion' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5959421631400803; confirmation_direction: confirmation effect -0.5963085674382284; holdout_direction: holdout effect -0.6078330888366374 |
| J206 | M3.2 pattern 'range_contraction' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5995444919923162; confirmation_direction: confirmation effect -0.5969916702733552; holdout_direction: holdout effect -0.6253686142453491 |
| J207 | M3.2 pattern 'volatility_shift_high' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.581632730597103; confirmation_direction: confirmation effect -0.5619138633946497; holdout_direction: holdout effect -0.6062258861114517 |
| J208 | M3.2 pattern 'momentum_ignition' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5696597186576687; confirmation_direction: confirmation effect -0.5982737418350098; holdout_direction: holdout effect -0.6133170121466224 |
| J209 | M3.2 pattern 'pullback_recovery' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5697279660215528; confirmation_direction: confirmation effect -0.597454236570015; holdout_direction: holdout effect -0.6060724047720245 |
| J210 | M3.2 pattern 'opening_segment_continuation' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.5924987343678761; confirmation_direction: confirmation effect -0.5431264049138769; holdout_direction: holdout effect -0.5960840221666909 |
| J211 | M3.2 pattern 'nifty_index_decision_v1.momentum_setup' held to the session close (longer horizon) | REJECTED | discovery_direction: discovery effect -0.59240172893592; confirmation_direction: confirmation effect -0.5689357595969233; holdout_direction: holdout effect -0.5833960718973275 |

## Regime and time-of-day behaviour (holdout) for VALIDATED and PROMISING

| ID | By volatility regime | By time of day (events) |
|---|---|---|
| AUTO-S7-01 | LOW -0.8515 (n=2688) / MID - (n=0) / HIGH - (n=0) | n/a |
| AUTO-S7-02 | LOW - (n=0) / MID -0.7040 (n=1309) / HIGH - (n=0) | n/a |
| AUTO-S7-03 | LOW - (n=0) / MID - (n=0) / HIGH -0.6690 (n=1694) | n/a |
| B01 | LOW 0.3618 (n=1920) / MID 0.5162 (n=935) / HIGH 0.5760 (n=1210) | n/a |
| B02 | LOW 0.2542 (n=384) / MID 0.2214 (n=187) / HIGH 0.1588 (n=242) | n/a |
| B05 | LOW 0.2363 (n=3840) / MID 0.2393 (n=1870) / HIGH 0.1812 (n=2420) | n/a |
| B06 | LOW 0.5572 (n=384) / MID 0.4837 (n=187) / HIGH 0.4427 (n=242) | n/a |
| B09 | LOW 0.3789 (n=384) / MID 0.3991 (n=187) / HIGH 0.5025 (n=242) | n/a |
| C09 | LOW 0.4937 (n=384) / MID 0.6422 (n=187) / HIGH 0.5139 (n=242) | n/a |
| C10 | LOW 0.1878 (n=384) / MID 0.1068 (n=187) / HIGH 0.1036 (n=242) | n/a |
| C13 | LOW 0.1685 (n=384) / MID 0.2124 (n=187) / HIGH 0.1560 (n=242) | n/a |
| C14 | LOW 0.4038 (n=384) / MID 0.4709 (n=187) / HIGH 0.6780 (n=242) | n/a |
| F01 | LOW 0.5716 (n=384) / MID 0.8799 (n=187) / HIGH 0.2924 (n=242) | n/a |
| I03 | LOW 0.0783 (n=384) / MID 0.0793 (n=187) / HIGH 0.1026 (n=242) | n/a |
| F04 | LOW 1.2084 (n=384) / MID 0.8515 (n=187) / HIGH 0.5478 (n=242) | n/a |
| I05 | LOW -0.1569 (n=2304) / MID -0.0918 (n=1122) / HIGH -0.2442 (n=1452) | n/a |
| C05 | LOW -0.0357 (n=384) / MID -0.0474 (n=187) / HIGH -0.0441 (n=242) | n/a |
| B07 | LOW 0.1481 (n=384) / MID 0.2716 (n=187) / HIGH 0.1535 (n=242) | n/a |
| I01 | LOW 0.0505 (n=574) / MID 0.0326 (n=276) / HIGH 0.0434 (n=346) | n/a |
| H04 | LOW - (n=0) / MID - (n=0) / HIGH 0.0879 (n=94) | OPENING 0.0879 (n=94) / MORNING - (n=0) / MIDDAY - (n=0) / CLOSING - (n=0) |
| D09 | LOW -0.0135 (n=8927) / MID 0.0070 (n=5334) / HIGH -0.0373 (n=8272) | n/a |
| AUTO-S5-01 | LOW 0.0149 (n=341) / MID 0.0155 (n=155) / HIGH 0.0176 (n=243) | OPENING - (n=0) / MORNING - (n=0) / MIDDAY 0.0151 (n=644) / CLOSING 0.0216 (n=95) |
| G02 | LOW 0.0397 (n=384) / MID 0.1857 (n=187) / HIGH 0.1591 (n=242) | n/a |
| G06 | LOW 0.2511 (n=384) / MID 0.0509 (n=187) / HIGH 0.1566 (n=242) | n/a |
| D04 | LOW 0.0327 (n=218) / MID -0.0116 (n=103) / HIGH 0.0106 (n=144) | OPENING - (n=0) / MORNING 0.0135 (n=351) / MIDDAY 0.0224 (n=104) / CLOSING 0.0389 (n=10) |
| I04 | LOW -0.0416 (n=384) / MID -0.0358 (n=187) / HIGH -0.0248 (n=242) | n/a |
| H06 | LOW 0.0242 (n=410) / MID 0.0287 (n=178) / HIGH 0.0422 (n=221) | OPENING - (n=0) / MORNING 0.0417 (n=324) / MIDDAY 0.0223 (n=485) / CLOSING - (n=0) |

## Comparison with M3.2

M3.2 cells re-measured with the M3.3 measurement service (same detectors, entry, horizon, per-direction non-overlap and costs). Identical figures confirm the shared methodology; the longer-horizon results are hypotheses J201-J211.

| Pattern | Dir | H | M3.2 n | M3.3 n | M3.2 net mean | M3.3 net mean | M3.2 OOS n | M3.3 holdout n | M3.2 OOS net | M3.3 holdout net | M3.2 status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| trend_continuation | LONG | 6 | 6483 | 6483 | -0.6035 | -0.6035 | 1962 | 1962 | -0.6048 | -0.6048 | REJECTED |
| trend_continuation | LONG | 12 | 5212 | 5212 | -0.6042 | -0.6042 | 1559 | 1559 | -0.6071 | -0.6071 | REJECTED |
| trend_continuation | SHORT | 6 | 6153 | 6153 | -0.5975 | -0.5975 | 1832 | 1832 | -0.6007 | -0.6007 | REJECTED |
| trend_continuation | SHORT | 12 | 4922 | 4922 | -0.5938 | -0.5938 | 1450 | 1450 | -0.5996 | -0.5996 | REJECTED |
| trend_reversal | LONG | 6 | 4427 | 4427 | -0.6072 | -0.6072 | 1326 | 1326 | -0.6047 | -0.6047 | REJECTED |
| trend_reversal | LONG | 12 | 4010 | 4010 | -0.6095 | -0.6095 | 1199 | 1199 | -0.6063 | -0.6063 | REJECTED |
| trend_reversal | SHORT | 6 | 4409 | 4409 | -0.5996 | -0.5996 | 1315 | 1315 | -0.6007 | -0.6007 | REJECTED |
| trend_reversal | SHORT | 12 | 3934 | 3934 | -0.5961 | -0.5961 | 1161 | 1161 | -0.5986 | -0.5986 | REJECTED |
| swing_breakout | LONG | 6 | 8851 | 8851 | -0.5999 | -0.5999 | 2624 | 2624 | -0.6052 | -0.6052 | REJECTED |
| swing_breakout | LONG | 12 | 6663 | 6663 | -0.6059 | -0.6059 | 1959 | 1959 | -0.6072 | -0.6072 | REJECTED |
| swing_breakdown | SHORT | 6 | 8229 | 8229 | -0.5957 | -0.5957 | 2416 | 2416 | -0.5980 | -0.5980 | REJECTED |
| swing_breakdown | SHORT | 12 | 6143 | 6143 | -0.5950 | -0.5950 | 1815 | 1815 | -0.5900 | -0.5900 | REJECTED |
| range_expansion | LONG | 6 | 3888 | 3888 | -0.5879 | -0.5879 | 1055 | 1055 | -0.6007 | -0.6007 | REJECTED |
| range_expansion | LONG | 12 | 3257 | 3257 | -0.5905 | -0.5905 | 887 | 887 | -0.5927 | -0.5927 | REJECTED |
| range_expansion | SHORT | 6 | 4397 | 4397 | -0.5863 | -0.5863 | 1219 | 1219 | -0.6017 | -0.6017 | REJECTED |
| range_expansion | SHORT | 12 | 3650 | 3650 | -0.5815 | -0.5815 | 1031 | 1031 | -0.5928 | -0.5928 | REJECTED |
| range_contraction | LONG | 6 | 4324 | 4324 | -0.6020 | -0.6020 | 1368 | 1368 | -0.5950 | -0.5950 | REJECTED |
| range_contraction | LONG | 12 | 3642 | 3642 | -0.6015 | -0.6015 | 1137 | 1137 | -0.5912 | -0.5912 | REJECTED |
| range_contraction | SHORT | 6 | 3513 | 3513 | -0.5911 | -0.5911 | 1101 | 1101 | -0.5990 | -0.5990 | REJECTED |
| range_contraction | SHORT | 12 | 2961 | 2961 | -0.5900 | -0.5900 | 912 | 912 | -0.5904 | -0.5904 | REJECTED |
| volatility_shift_high | LONG | 6 | 1584 | 1584 | -0.5992 | -0.5992 | 473 | 473 | -0.5973 | -0.5973 | REJECTED |
| volatility_shift_high | LONG | 12 | 1364 | 1364 | -0.6009 | -0.6009 | 412 | 412 | -0.5998 | -0.5998 | REJECTED |
| volatility_shift_high | SHORT | 6 | 1652 | 1652 | -0.5801 | -0.5801 | 461 | 461 | -0.5864 | -0.5864 | REJECTED |
| volatility_shift_high | SHORT | 12 | 1386 | 1386 | -0.5827 | -0.5827 | 398 | 398 | -0.5877 | -0.5877 | REJECTED |
| momentum_ignition | LONG | 6 | 6660 | 6660 | -0.6062 | -0.6062 | 2020 | 2020 | -0.6040 | -0.6040 | REJECTED |
| momentum_ignition | LONG | 12 | 4934 | 4934 | -0.6058 | -0.6058 | 1493 | 1493 | -0.6072 | -0.6072 | REJECTED |
| momentum_ignition | SHORT | 6 | 6875 | 6875 | -0.5943 | -0.5943 | 2139 | 2139 | -0.5989 | -0.5989 | REJECTED |
| momentum_ignition | SHORT | 12 | 5104 | 5104 | -0.5973 | -0.5973 | 1579 | 1579 | -0.6010 | -0.6010 | REJECTED |
| pullback_recovery | LONG | 6 | 3263 | 3263 | -0.6026 | -0.6026 | 989 | 989 | -0.5980 | -0.5980 | REJECTED |
| pullback_recovery | LONG | 12 | 2769 | 2769 | -0.6002 | -0.6002 | 847 | 847 | -0.5920 | -0.5920 | REJECTED |
| pullback_recovery | SHORT | 6 | 3136 | 3136 | -0.6090 | -0.6090 | 921 | 921 | -0.6099 | -0.6099 | REJECTED |
| pullback_recovery | SHORT | 12 | 2650 | 2650 | -0.6047 | -0.6047 | 763 | 763 | -0.6043 | -0.6043 | REJECTED |
| opening_segment_continuation | LONG | 6 | 1193 | 1193 | -0.6080 | -0.6080 | 363 | 363 | -0.6161 | -0.6161 | REJECTED |
| opening_segment_continuation | LONG | 12 | 1193 | 1193 | -0.6149 | -0.6149 | 363 | 363 | -0.6234 | -0.6234 | REJECTED |
| opening_segment_continuation | SHORT | 6 | 1512 | 1512 | -0.6016 | -0.6016 | 449 | 449 | -0.6050 | -0.6050 | REJECTED |
| opening_segment_continuation | SHORT | 12 | 1512 | 1512 | -0.6054 | -0.6054 | 449 | 449 | -0.6029 | -0.6029 | REJECTED |
| nifty_index_decision_v1.momentum_setup | LONG | 6 | 11974 | 11974 | -0.6030 | -0.6030 | 3465 | 3465 | -0.6019 | -0.6019 | REJECTED |
| nifty_index_decision_v1.momentum_setup | LONG | 12 | 8365 | 8365 | -0.6078 | -0.6078 | 2413 | 2413 | -0.6011 | -0.6011 | REJECTED |
| nifty_index_decision_v1.momentum_setup | SHORT | 6 | 11142 | 11142 | -0.5957 | -0.5957 | 3238 | 3238 | -0.6012 | -0.6012 | REJECTED |
| nifty_index_decision_v1.momentum_setup | SHORT | 12 | 7833 | 7833 | -0.5958 | -0.5958 | 2314 | 2314 | -0.6008 | -0.6008 | REJECTED |

| ID | Pattern held to close | Status | Holdout trades | Holdout gross % | Holdout net % | Sensitivity (24 / 48 bars) |
|---|---|---|---|---|---|---|
| J201 | trend_continuation | REJECTED | 813 | -0.0036 | -0.6036 | -0.6045 / -0.6141 |
| J202 | trend_reversal | REJECTED | 801 | 0.0072 | -0.5928 | -0.6009 / -0.5974 |
| J203 | swing_breakout | REJECTED | 804 | 0.0139 | -0.5861 | -0.5839 / -0.5716 |
| J204 | swing_breakdown | REJECTED | 795 | 0.0040 | -0.5960 | -0.5934 / -0.5656 |
| J205 | range_expansion | REJECTED | 811 | -0.0078 | -0.6078 | -0.5921 / -0.5951 |
| J206 | range_contraction | REJECTED | 813 | -0.0254 | -0.6254 | -0.6192 / -0.6288 |
| J207 | volatility_shift_high | REJECTED | 605 | -0.0062 | -0.6062 | -0.6066 / -0.5963 |
| J208 | momentum_ignition | REJECTED | 812 | -0.0133 | -0.6133 | -0.6189 / -0.6138 |
| J209 | pullback_recovery | REJECTED | 780 | -0.0061 | -0.6061 | -0.6099 / -0.5874 |
| J210 | opening_segment_continuation | REJECTED | 812 | 0.0039 | -0.5961 | -0.6017 / -0.5990 |
| J211 | nifty_index_decision_v1.momentum_setup | REJECTED | 813 | 0.0166 | -0.5834 | -0.5984 / -0.5846 |

## Limitations

- UNDERLYING_INDEX_RESEARCH: NIFTY 50 index candles with the approved research cost model on a notional INR 10,000 index position; not option prices, spreads, fills or options strategy returns.
- OHLC only; volume is zero throughout: no volume, order-flow, participant or institutional inference.
- NSE calendar verified only from 2024-01-01; earlier holidays/closures are derived from the data (unverified); no verified expiry or economic-event dates exist, so those effects were not tested.
- Thresholds are PROVISIONAL; PROMISING is not tradable and VALIDATED is historical evidence, not a signal.
- Discovery research never feeds the live engine: results live in a separate store the provider does not read.

Machine-readable results: `data/historical_intelligence/reports/m3_3_discovery_results.json`; discovery store `data/historical_intelligence/historical_discovery.sqlite`.
