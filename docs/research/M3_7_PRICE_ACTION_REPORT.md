# QORVEX M3.7 research report: continuous price-action intelligence

Research only. All buying / selling pressure is PRICE-ACTION-DERIVED from OHLC; it does not measure order flow or aggressive orders. Historical frequencies are descriptive measurements, not probabilities and not trading signals. The engine is NOT activated; real execution and order mutation remain disabled.

## 1. Run and provenance

- Run `D-0ac6cfbad531` (published True, duplicate of None); results hash `39763490a29428bed0bc69460b49bb26a7aaff017225e27586efe4566f9814c5`; independent re-run hash `39763490a29428bed0bc69460b49bb26a7aaff017225e27586efe4566f9814c5` (match True).
- Config fingerprint `6e7bdfacc60fc1b5d511802626dc1fa8000e90317c18c699aeab6dae301e8a61`; registry fingerprint `6db544bbbf3daf447128a9c4d834738cb88d4a663d65b1d918bef177a74ba74e`; m = 76; Bonferroni alpha/m = 0.000658.
- Dataset `NIFTY50_5M_HISTORICAL_CSV:v0001`; file SHA-256 `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362` (verified True); content hash `2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f`; 203,175 candles; 2,709 sessions.
- Periods: DISCOVERY 2015-01-09..2020-07-24 (1354 sessions); CONFIRMATION 2020-07-27..2022-09-30 (542 sessions); HOLDOUT 2022-10-03..2026-01-21 (813 sessions)
- Evidence pack `data\historical_intelligence\live_evidence\qorvex_price_action_evidence_v2.json` (NOT ACTIVATED); content hash `75f7d70d64e7fd1351a922ffb805c5761f1fba378188a0e9a2bb801a2ace0924`.
- Supersedes program.m37.v1 run D-4c7100c0e220 (results hash 8e0c84d5b3dedee5cba8e0759f7391b5e22be1472eaf74162ec3050c3f9ca4d0; pack qorvex_price_action_evidence_v1.json, hash 85510009bab0ef888bcb9c629f537747ae1dbea1fb300a6de391f13eb276edb6): per-session mean weighting artefact; retained unmodified in the append-only store, not to be used.
- Versions: {"engine": "discovery_engine.m33.v1", "program": "program.m37.v2", "core": "price_action.m37.v1"}.
- Status counts: {'PROMISING': 10, 'EXPLORATORY': 2, 'REJECTED': 64}.

## 2. Methodology and calibration

- Unit u: ATR(14) of 5-minute bars at the previous session's final close. Eligible sessions 2,694 of 2,709 ({"NO_PREVIOUS_SESSION": 1, "ELIGIBLE": 2694, "INTERVENING_ABNORMAL": 12, "SPECIAL_WEEKEND_SESSION": 1, "PREVIOUS_SPECIAL_WEEKEND": 1}).
- Horizons: 15m = 3 bars (15 minutes); 30m = 6 bars (30 minutes); 60m = 12 bars (60 minutes); 120m = 24 bars (120 minutes). Only bars with t + H <= 74 are scored (no overnight outcomes).
- Amplitude half-life 3.0 bars; net entry threshold 0.6768u (discovery q0.70 of |BUY - SELL|), exit threshold 0.3054u (q0.40); conviction cuts 0.5217u / 0.9166u.
- BUY amplitude discovery quantiles (u) p10/p25/p50/p75/p90/p95/p99: 0.510 / 0.675 / 0.926 / 1.287 / 1.795 / 2.261 / 3.825
- SELL amplitude discovery quantiles (u) p10/p25/p50/p75/p90/p95/p99: 0.471 / 0.636 / 0.897 / 1.296 / 1.902 / 2.489 / 4.382
- 3-class flat band (|move| below the discovery lower tercile, u): {"15m": 0.4161, "30m": 0.5724, "60m": 0.8035, "120m": 1.1594}.
- Baselines: **FIRST_CANDLE** direction of the session's first 5-minute candle; **LAST_CANDLE** direction of the latest completed candle; **MOMENTUM_6** sign of the close change over the last 6 candles (30 minutes); **OPENING_RANGE** close beyond the 30-minute opening range (zero inside it / before 09:45); **STRUCTURE** confirmed HH+HL (+1) / LH+LL (-1) swing structure (2/2 fractals, non-repainting).

## 3. Amplitude calibration (BUY and SELL measured independently)

- Discovery correlation of BUY vs SELL amplitude: 0.0534; share of bars with both >= 80th percentile 5.5%; both < 50th percentile 26.6%; BUY+SELL percentile sum ranges [0, 199] (the two are not complementary).

### BUY amplitude bands

| Period | Band | Bars | Share | Mean move over 30m in the BUY direction (u, drift-adj.) | Mean up excursion 30m (u) | Mean down excursion 30m (u) |
|---|---|---|---|---|---|---|
| DISCOVERY | LOW | 47,665 | 51.3% | -0.0296 | 1.055 | 1.195 |
| DISCOVERY | MODERATE | 27,464 | 29.5% | 0.0111 | 1.224 | 1.309 |
| DISCOVERY | HIGH | 13,303 | 14.3% | 0.0093 | 1.395 | 1.478 |
| DISCOVERY | EXTREME | 4,511 | 4.9% | 0.2174 | 1.883 | 1.783 |
| DISCOVERY | decile Spearman | - | - | 0.382 | - | - |
| CONFIRMATION | LOW | 15,307 | 41.0% | -0.0153 | 1.127 | 1.288 |
| CONFIRMATION | MODERATE | 12,332 | 33.0% | 0.0271 | 1.217 | 1.357 |
| CONFIRMATION | HIGH | 7,169 | 19.2% | 0.0104 | 1.366 | 1.550 |
| CONFIRMATION | EXTREME | 2,521 | 6.8% | 0.0581 | 1.681 | 1.868 |
| CONFIRMATION | decile Spearman | - | - | 0.624 | - | - |
| HOLDOUT | LOW | 23,529 | 42.3% | 0.0295 | 1.092 | 1.150 |
| HOLDOUT | MODERATE | 17,071 | 30.7% | 0.0065 | 1.254 | 1.366 |
| HOLDOUT | HIGH | 10,158 | 18.3% | 0.0716 | 1.581 | 1.625 |
| HOLDOUT | EXTREME | 4,856 | 8.7% | 0.0394 | 2.105 | 2.248 |
| HOLDOUT | decile Spearman | - | - | -0.030 | - | - |

### SELL amplitude bands

| Period | Band | Bars | Share | Mean move over 30m in the SELL direction (u, drift-adj.) | Mean up excursion 30m (u) | Mean down excursion 30m (u) |
|---|---|---|---|---|---|---|
| DISCOVERY | LOW | 47,481 | 51.1% | -0.0342 | 1.050 | 1.079 |
| DISCOVERY | MODERATE | 27,519 | 29.6% | 0.0186 | 1.216 | 1.336 |
| DISCOVERY | HIGH | 13,416 | 14.4% | 0.0521 | 1.442 | 1.675 |
| DISCOVERY | EXTREME | 4,527 | 4.9% | 0.0917 | 1.829 | 2.242 |
| DISCOVERY | decile Spearman | - | - | 0.964 | - | - |
| CONFIRMATION | LOW | 17,898 | 47.9% | -0.0649 | 1.069 | 1.137 |
| CONFIRMATION | MODERATE | 11,043 | 29.6% | 0.0511 | 1.224 | 1.429 |
| CONFIRMATION | HIGH | 6,238 | 16.7% | 0.0770 | 1.468 | 1.778 |
| CONFIRMATION | EXTREME | 2,150 | 5.8% | -0.0946 | 2.083 | 2.347 |
| CONFIRMATION | decile Spearman | - | - | 0.661 | - | - |
| HOLDOUT | LOW | 24,364 | 43.8% | -0.0328 | 1.042 | 1.103 |
| HOLDOUT | MODERATE | 16,700 | 30.0% | -0.0830 | 1.328 | 1.346 |
| HOLDOUT | HIGH | 10,368 | 18.6% | 0.0242 | 1.581 | 1.733 |
| HOLDOUT | EXTREME | 4,182 | 7.5% | 0.0502 | 2.252 | 2.508 |
| HOLDOUT | decile Spearman | - | - | -0.067 | - | - |

## 4. Engine vs baselines, bar level (HOLDOUT)

Accuracy = share of committed bars whose raw move had the committed sign (zero moves excluded). Edge = direction x drift-adjusted move averaged over all committed bars (pooled), with a session-clustered interval. Bar-level figures overlap heavily and are descriptive; inference is in section 7.

| Model | Horizon | Coverage | Accuracy | 95% CI (session-clustered) | Precision up | Precision down | Balanced acc. (3-class) | False commitment | Edge u per committed bar | Edge 95% CI (session-clustered) |
|---|---|---|---|---|---|---|---|---|---|---|
| ENGINE | 15m | 43.9% | 50.1% | 49.2-50.9% | 50.8% | 49.3% | 36.7% | 35.9% | 0.0242 | -0.0061..0.0545 |
| ENGINE | 30m | 43.6% | 50.7% | 49.5-51.8% | 51.5% | 49.8% | 37.1% | 35.8% | 0.0418 | -0.0163..0.0999 |
| ENGINE | 60m | 44.0% | 51.1% | 49.7-52.6% | 52.0% | 50.2% | 37.0% | 35.2% | 0.0508 | -0.0493..0.1510 |
| ENGINE | 120m | 45.5% | 52.8% | 50.9-54.6% | 53.5% | 51.9% | 37.1% | 34.1% | 0.1321 | -0.0273..0.2916 |
| NET_AMPLITUDE_SIGN | 15m | 100.0% | 49.5% | 49.0-50.0% | 50.9% | 48.0% | 33.0% | 33.8% | 0.0087 | -0.0076..0.0250 |
| NET_AMPLITUDE_SIGN | 30m | 100.0% | 49.8% | 49.1-50.5% | 51.2% | 48.2% | 33.2% | 34.0% | 0.0098 | -0.0202..0.0399 |
| NET_AMPLITUDE_SIGN | 60m | 100.0% | 50.4% | 49.5-51.3% | 51.6% | 48.9% | 33.6% | 33.5% | 0.0151 | -0.0370..0.0671 |
| NET_AMPLITUDE_SIGN | 120m | 100.0% | 51.5% | 50.3-52.6% | 52.5% | 50.3% | 34.4% | 32.9% | 0.0791 | -0.0088..0.1670 |
| RAW_BAR_SIGN | 15m | 100.0% | 48.9% | 48.5-49.3% | 50.3% | 47.4% | 32.4% | 34.4% | -0.0078 | -0.0198..0.0041 |
| RAW_BAR_SIGN | 30m | 100.0% | 48.9% | 48.4-49.3% | 50.3% | 47.3% | 32.6% | 34.6% | -0.0123 | -0.0290..0.0044 |
| RAW_BAR_SIGN | 60m | 100.0% | 49.5% | 49.0-50.0% | 50.8% | 48.1% | 33.0% | 34.1% | -0.0063 | -0.0319..0.0192 |
| RAW_BAR_SIGN | 120m | 100.0% | 50.3% | 49.8-50.8% | 51.4% | 49.1% | 33.5% | 33.9% | 0.0135 | -0.0254..0.0524 |
| FIRST_CANDLE | 15m | 100.0% | 49.2% | 48.6-49.9% | 50.8% | 48.1% | 32.8% | 34.2% | -0.0133 | -0.0340..0.0073 |
| FIRST_CANDLE | 30m | 100.0% | 49.3% | 48.4-50.2% | 50.9% | 48.1% | 32.8% | 34.6% | -0.0300 | -0.0714..0.0113 |
| FIRST_CANDLE | 60m | 100.0% | 49.4% | 48.0-50.7% | 50.9% | 48.3% | 32.7% | 34.6% | -0.0488 | -0.1309..0.0333 |
| FIRST_CANDLE | 120m | 100.0% | 49.1% | 47.1-51.0% | 50.3% | 48.2% | 32.5% | 35.0% | -0.1001 | -0.2672..0.0670 |
| LAST_CANDLE | 15m | 99.8% | 49.1% | 48.7-49.5% | 50.5% | 47.6% | 32.6% | 34.3% | -0.0017 | -0.0130..0.0096 |
| LAST_CANDLE | 30m | 99.8% | 49.0% | 48.6-49.5% | 50.5% | 47.6% | 32.9% | 34.4% | -0.0023 | -0.0173..0.0127 |
| LAST_CANDLE | 60m | 99.8% | 49.5% | 49.1-49.9% | 50.9% | 48.1% | 33.1% | 34.0% | 0.0084 | -0.0148..0.0316 |
| LAST_CANDLE | 120m | 99.8% | 50.1% | 49.6-50.6% | 51.3% | 49.0% | 33.4% | 34.0% | 0.0126 | -0.0250..0.0502 |
| MOMENTUM_6 | 15m | 99.9% | 49.4% | 48.9-50.0% | 50.8% | 48.0% | 32.9% | 34.0% | 0.0146 | -0.0013..0.0305 |
| MOMENTUM_6 | 30m | 99.9% | 49.5% | 48.9-50.2% | 51.0% | 48.0% | 33.2% | 34.0% | 0.0192 | -0.0087..0.0471 |
| MOMENTUM_6 | 60m | 99.9% | 50.2% | 49.4-50.9% | 51.5% | 48.8% | 33.5% | 33.7% | 0.0240 | -0.0194..0.0675 |
| MOMENTUM_6 | 120m | 99.9% | 51.5% | 50.5-52.4% | 52.6% | 50.3% | 34.3% | 33.0% | 0.0726 | -0.0005..0.1458 |
| OPENING_RANGE | 15m | 51.9% | 51.3% | 50.4-52.1% | 53.2% | 49.3% | 33.3% | 32.1% | 0.0325 | 0.0087..0.0563 |
| OPENING_RANGE | 30m | 51.1% | 52.3% | 51.1-53.4% | 54.4% | 50.1% | 33.7% | 31.4% | 0.0654 | 0.0168..0.1139 |
| OPENING_RANGE | 60m | 49.6% | 53.4% | 51.8-55.1% | 55.6% | 51.2% | 34.1% | 30.5% | 0.1117 | 0.0099..0.2135 |
| OPENING_RANGE | 120m | 46.1% | 55.0% | 52.5-57.5% | 56.8% | 53.2% | 35.1% | 30.1% | 0.1868 | -0.0276..0.4011 |
| STRUCTURE | 15m | 46.3% | 49.9% | 49.1-50.8% | 51.7% | 48.0% | 31.9% | 32.4% | -0.0073 | -0.0338..0.0191 |
| STRUCTURE | 30m | 45.6% | 50.5% | 49.4-51.7% | 52.1% | 48.9% | 31.9% | 32.3% | -0.0091 | -0.0611..0.0429 |
| STRUCTURE | 60m | 43.9% | 50.6% | 49.1-52.1% | 52.0% | 49.0% | 32.3% | 32.2% | -0.0054 | -0.0978..0.0871 |
| STRUCTURE | 120m | 39.7% | 52.0% | 50.0-53.9% | 53.6% | 50.1% | 33.1% | 31.2% | 0.1407 | -0.0229..0.3042 |

## 5. Engine vs baselines, bar level (CONFIRMATION)

Accuracy = share of committed bars whose raw move had the committed sign (zero moves excluded). Edge = direction x drift-adjusted move averaged over all committed bars (pooled), with a session-clustered interval. Bar-level figures overlap heavily and are descriptive; inference is in section 7.

| Model | Horizon | Coverage | Accuracy | 95% CI (session-clustered) | Precision up | Precision down | Balanced acc. (3-class) | False commitment | Edge u per committed bar | Edge 95% CI (session-clustered) |
|---|---|---|---|---|---|---|---|---|---|---|
| ENGINE | 15m | 44.9% | 50.6% | 49.6-51.7% | 52.6% | 48.0% | 35.8% | 35.3% | 0.0298 | -0.0030..0.0626 |
| ENGINE | 30m | 44.6% | 50.7% | 49.4-52.1% | 53.0% | 47.7% | 35.3% | 35.2% | 0.0401 | -0.0196..0.0998 |
| ENGINE | 60m | 44.5% | 51.9% | 50.2-53.7% | 53.7% | 49.5% | 36.0% | 34.3% | 0.1015 | -0.0017..0.2047 |
| ENGINE | 120m | 44.8% | 52.0% | 49.8-54.3% | 54.4% | 48.8% | 35.6% | 33.4% | 0.1698 | -0.0273..0.3669 |
| NET_AMPLITUDE_SIGN | 15m | 100.0% | 50.5% | 49.8-51.1% | 52.1% | 48.3% | 33.6% | 33.8% | 0.0262 | 0.0083..0.0441 |
| NET_AMPLITUDE_SIGN | 30m | 100.0% | 50.7% | 49.8-51.5% | 52.7% | 48.1% | 33.9% | 34.1% | 0.0397 | 0.0064..0.0730 |
| NET_AMPLITUDE_SIGN | 60m | 100.0% | 51.1% | 50.0-52.2% | 53.1% | 48.5% | 34.2% | 33.6% | 0.0696 | 0.0128..0.1263 |
| NET_AMPLITUDE_SIGN | 120m | 100.0% | 51.9% | 50.5-53.3% | 54.5% | 48.6% | 34.7% | 32.7% | 0.1088 | 0.0015..0.2161 |
| RAW_BAR_SIGN | 15m | 99.9% | 49.8% | 49.3-50.3% | 51.6% | 47.7% | 33.1% | 34.3% | 0.0052 | -0.0076..0.0180 |
| RAW_BAR_SIGN | 30m | 99.9% | 50.1% | 49.7-50.6% | 52.4% | 47.7% | 33.4% | 34.7% | 0.0150 | -0.0038..0.0337 |
| RAW_BAR_SIGN | 60m | 99.9% | 50.3% | 49.7-50.8% | 52.6% | 47.7% | 33.6% | 34.4% | 0.0287 | 0.0011..0.0562 |
| RAW_BAR_SIGN | 120m | 99.9% | 50.4% | 49.8-51.1% | 53.4% | 47.2% | 33.9% | 33.6% | 0.0529 | 0.0023..0.1034 |
| FIRST_CANDLE | 15m | 100.0% | 50.5% | 49.7-51.4% | 52.6% | 48.7% | 33.8% | 33.8% | 0.0104 | -0.0138..0.0346 |
| FIRST_CANDLE | 30m | 100.0% | 50.7% | 49.5-51.8% | 53.1% | 48.3% | 33.9% | 34.3% | 0.0196 | -0.0290..0.0683 |
| FIRST_CANDLE | 60m | 100.0% | 50.6% | 48.9-52.2% | 53.1% | 48.2% | 33.9% | 34.2% | 0.0237 | -0.0735..0.1209 |
| FIRST_CANDLE | 120m | 100.0% | 49.6% | 47.3-52.0% | 52.8% | 46.6% | 33.4% | 34.2% | -0.0167 | -0.2141..0.1806 |
| LAST_CANDLE | 15m | 99.8% | 49.4% | 48.9-49.9% | 51.3% | 47.3% | 32.8% | 34.8% | -0.0026 | -0.0150..0.0098 |
| LAST_CANDLE | 30m | 99.8% | 49.9% | 49.4-50.4% | 52.2% | 47.4% | 33.1% | 35.0% | 0.0075 | -0.0109..0.0259 |
| LAST_CANDLE | 60m | 99.8% | 49.9% | 49.4-50.5% | 52.3% | 47.4% | 33.4% | 34.7% | 0.0271 | 0.0006..0.0537 |
| LAST_CANDLE | 120m | 99.8% | 50.1% | 49.5-50.7% | 53.1% | 46.9% | 33.7% | 33.9% | 0.0396 | -0.0068..0.0859 |
| MOMENTUM_6 | 15m | 99.9% | 50.0% | 49.3-50.7% | 51.9% | 48.0% | 33.3% | 34.2% | 0.0224 | 0.0031..0.0417 |
| MOMENTUM_6 | 30m | 99.9% | 50.0% | 49.2-50.9% | 52.3% | 47.5% | 33.5% | 34.6% | 0.0382 | 0.0046..0.0718 |
| MOMENTUM_6 | 60m | 99.9% | 50.2% | 49.2-51.2% | 52.5% | 47.7% | 33.6% | 34.4% | 0.0547 | -0.0002..0.1096 |
| MOMENTUM_6 | 120m | 99.9% | 50.8% | 49.7-52.0% | 53.8% | 47.6% | 34.1% | 33.4% | 0.0777 | -0.0179..0.1733 |
| OPENING_RANGE | 15m | 51.4% | 51.2% | 50.1-52.3% | 53.6% | 48.6% | 33.5% | 32.9% | 0.0454 | 0.0136..0.0773 |
| OPENING_RANGE | 30m | 50.5% | 51.3% | 49.8-52.8% | 54.2% | 48.1% | 33.7% | 33.4% | 0.0876 | 0.0226..0.1526 |
| OPENING_RANGE | 60m | 48.7% | 52.8% | 50.6-55.0% | 56.4% | 48.8% | 34.3% | 32.3% | 0.1645 | 0.0316..0.2975 |
| OPENING_RANGE | 120m | 44.9% | 54.1% | 50.8-57.3% | 58.9% | 48.9% | 35.2% | 31.1% | 0.2617 | -0.0168..0.5402 |
| STRUCTURE | 15m | 47.8% | 50.5% | 49.4-51.5% | 52.3% | 48.4% | 32.9% | 33.8% | 0.0083 | -0.0226..0.0391 |
| STRUCTURE | 30m | 47.1% | 49.4% | 47.9-50.9% | 52.3% | 46.2% | 33.1% | 35.1% | 0.0130 | -0.0493..0.0752 |
| STRUCTURE | 60m | 45.4% | 49.9% | 48.0-51.8% | 52.9% | 46.5% | 33.5% | 34.8% | 0.0227 | -0.0925..0.1380 |
| STRUCTURE | 120m | 40.8% | 50.5% | 48.2-52.8% | 54.2% | 46.4% | 33.4% | 33.2% | 0.0950 | -0.1060..0.2961 |

## 6. Engine vs baselines, bar level (DISCOVERY)

Accuracy = share of committed bars whose raw move had the committed sign (zero moves excluded). Edge = direction x drift-adjusted move averaged over all committed bars (pooled), with a session-clustered interval. Bar-level figures overlap heavily and are descriptive; inference is in section 7.

| Model | Horizon | Coverage | Accuracy | 95% CI (session-clustered) | Precision up | Precision down | Balanced acc. (3-class) | False commitment | Edge u per committed bar | Edge 95% CI (session-clustered) |
|---|---|---|---|---|---|---|---|---|---|---|
| ENGINE | 15m | 38.1% | 49.6% | 48.9-50.3% | 50.4% | 48.9% | 36.1% | 35.6% | 0.0706 | 0.0474..0.0937 |
| ENGINE | 30m | 37.5% | 50.0% | 49.1-50.9% | 51.3% | 48.8% | 35.9% | 34.8% | 0.1068 | 0.0644..0.1493 |
| ENGINE | 60m | 36.9% | 50.7% | 49.5-51.8% | 50.9% | 50.4% | 35.5% | 34.0% | 0.1102 | 0.0401..0.1802 |
| ENGINE | 120m | 37.0% | 51.9% | 50.4-53.4% | 51.3% | 52.5% | 34.9% | 32.5% | 0.1646 | 0.0524..0.2767 |
| NET_AMPLITUDE_SIGN | 15m | 100.0% | 49.2% | 48.8-49.6% | 50.0% | 48.5% | 33.1% | 33.5% | 0.0308 | 0.0191..0.0425 |
| NET_AMPLITUDE_SIGN | 30m | 100.0% | 49.6% | 49.0-50.1% | 50.5% | 48.6% | 33.4% | 33.3% | 0.0496 | 0.0285..0.0708 |
| NET_AMPLITUDE_SIGN | 60m | 100.0% | 50.3% | 49.6-50.9% | 50.7% | 49.8% | 33.9% | 32.8% | 0.0561 | 0.0202..0.0919 |
| NET_AMPLITUDE_SIGN | 120m | 100.0% | 50.7% | 49.9-51.6% | 50.6% | 50.8% | 34.1% | 32.6% | 0.0808 | 0.0204..0.1413 |
| RAW_BAR_SIGN | 15m | 99.9% | 48.9% | 48.6-49.2% | 49.7% | 48.2% | 32.7% | 34.0% | 0.0009 | -0.0070..0.0088 |
| RAW_BAR_SIGN | 30m | 99.9% | 49.2% | 48.9-49.5% | 50.1% | 48.2% | 32.9% | 33.7% | 0.0127 | 0.0012..0.0243 |
| RAW_BAR_SIGN | 60m | 99.9% | 49.6% | 49.3-50.0% | 50.1% | 49.2% | 33.1% | 33.5% | 0.0137 | -0.0022..0.0297 |
| RAW_BAR_SIGN | 120m | 99.9% | 50.0% | 49.6-50.4% | 49.9% | 50.1% | 33.2% | 33.4% | 0.0218 | -0.0035..0.0472 |
| FIRST_CANDLE | 15m | 99.9% | 50.7% | 50.2-51.3% | 51.8% | 50.0% | 34.2% | 32.6% | 0.0202 | 0.0051..0.0354 |
| FIRST_CANDLE | 30m | 99.9% | 51.3% | 50.5-52.0% | 52.7% | 50.3% | 34.4% | 32.3% | 0.0341 | 0.0038..0.0644 |
| FIRST_CANDLE | 60m | 99.9% | 51.9% | 50.9-52.9% | 52.9% | 51.2% | 35.0% | 31.6% | 0.0578 | -0.0016..0.1173 |
| FIRST_CANDLE | 120m | 99.9% | 52.4% | 51.0-53.9% | 52.9% | 52.1% | 35.3% | 31.3% | 0.0914 | -0.0269..0.2097 |
| LAST_CANDLE | 15m | 99.6% | 48.5% | 48.2-48.8% | 49.3% | 47.8% | 32.4% | 34.4% | -0.0083 | -0.0159..-0.0007 |
| LAST_CANDLE | 30m | 99.6% | 48.9% | 48.6-49.2% | 49.8% | 47.9% | 32.7% | 34.0% | 0.0026 | -0.0083..0.0135 |
| LAST_CANDLE | 60m | 99.6% | 49.5% | 49.1-49.8% | 49.9% | 49.0% | 33.0% | 33.7% | 0.0025 | -0.0125..0.0175 |
| LAST_CANDLE | 120m | 99.6% | 49.8% | 49.4-50.2% | 49.7% | 49.9% | 33.1% | 33.5% | 0.0042 | -0.0190..0.0274 |
| MOMENTUM_6 | 15m | 99.8% | 49.1% | 48.7-49.5% | 49.8% | 48.4% | 33.1% | 33.6% | 0.0289 | 0.0178..0.0400 |
| MOMENTUM_6 | 30m | 99.8% | 49.2% | 48.8-49.8% | 50.2% | 48.3% | 33.2% | 33.5% | 0.0360 | 0.0158..0.0562 |
| MOMENTUM_6 | 60m | 99.8% | 49.9% | 49.2-50.4% | 50.3% | 49.4% | 33.5% | 33.2% | 0.0258 | -0.0073..0.0588 |
| MOMENTUM_6 | 120m | 99.8% | 50.4% | 49.7-51.1% | 50.3% | 50.4% | 33.7% | 33.0% | 0.0445 | -0.0055..0.0944 |
| OPENING_RANGE | 15m | 48.9% | 51.2% | 50.5-51.9% | 53.2% | 49.4% | 34.4% | 32.5% | 0.0470 | 0.0271..0.0668 |
| OPENING_RANGE | 30m | 47.9% | 51.7% | 50.7-52.7% | 54.0% | 49.7% | 34.6% | 32.0% | 0.0860 | 0.0456..0.1264 |
| OPENING_RANGE | 60m | 45.9% | 52.3% | 51.0-53.7% | 54.9% | 50.1% | 34.7% | 31.3% | 0.1332 | 0.0528..0.2136 |
| OPENING_RANGE | 120m | 41.8% | 52.7% | 50.7-54.8% | 55.3% | 50.5% | 34.7% | 31.1% | 0.2107 | 0.0472..0.3742 |
| STRUCTURE | 15m | 46.4% | 50.2% | 49.6-50.9% | 51.7% | 48.7% | 33.2% | 33.0% | 0.0040 | -0.0157..0.0238 |
| STRUCTURE | 30m | 45.6% | 49.8% | 48.9-50.7% | 52.0% | 47.5% | 33.3% | 33.4% | 0.0078 | -0.0307..0.0462 |
| STRUCTURE | 60m | 43.8% | 49.9% | 48.8-51.1% | 51.9% | 47.9% | 33.9% | 33.8% | 0.0285 | -0.0394..0.0964 |
| STRUCTURE | 120m | 39.2% | 49.7% | 48.2-51.2% | 51.5% | 47.9% | 34.4% | 34.5% | 0.0673 | -0.0518..0.1864 |

## 7. Hypothesis results

### Domain T: Price-action-derived buying / selling pressure components and candle events

#### PROMISING

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| TF32 | Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 120m | PROMISING | 4.1223 | 5.5479 | 4.0340 | 806 | 0.029 | 0.295 |

#### REJECTED

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| TE01 | Event REJECTION -> move over 15m | REJECTED | -0.1946 | -0.1059 | -0.1511 | 806 | 0.851 | 0.996 |
| TE02 | Event REJECTION -> move over 30m | REJECTED | -0.2980 | -0.1448 | -0.2278 | 806 | 0.858 | 0.996 |
| TE03 | Event REJECTION -> move over 60m | REJECTED | -0.4316 | -0.4850 | -0.3503 | 806 | 0.863 | 0.996 |
| TE04 | Event REJECTION -> move over 120m | REJECTED | -0.7570 | -0.7637 | -1.1176 | 806 | 0.986 | 0.998 |
| TE05 | Event WEAKENING -> move over 15m | REJECTED | -0.5226 | -0.6599 | -0.2554 | 806 | 0.910 | 0.996 |
| TE06 | Event WEAKENING -> move over 30m | REJECTED | -0.6206 | -0.6591 | -0.3023 | 806 | 0.813 | 0.996 |
| TE07 | Event WEAKENING -> move over 60m | REJECTED | -0.4275 | -1.5096 | -0.3946 | 806 | 0.790 | 0.996 |
| TE08 | Event WEAKENING -> move over 120m | REJECTED | -0.7217 | -1.4537 | -1.0390 | 806 | 0.944 | 0.996 |
| TF01 | Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 15m | REJECTED | -0.5088 | -0.2251 | -0.1296 | 806 | 0.638 | 0.996 |
| TF02 | Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 30m | REJECTED | 0.2575 | 0.5517 | 0.0119 | 806 | 0.490 | 0.996 |
| TF03 | Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 60m | REJECTED | 0.0166 | 1.9145 | 0.6973 | 806 | 0.155 | 0.492 |
| TF04 | Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 120m | REJECTED | 0.2850 | 2.0111 | 0.5862 | 806 | 0.270 | 0.660 |
| TF05 | Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 15m | REJECTED | 0.1186 | 0.0663 | -0.5521 | 806 | 0.917 | 0.996 |
| TF06 | Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 30m | REJECTED | 0.7236 | 0.5468 | -0.4640 | 806 | 0.800 | 0.996 |
| TF07 | Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 60m | REJECTED | 0.3222 | 1.1182 | -0.6330 | 806 | 0.794 | 0.996 |
| TF08 | Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 120m | REJECTED | 0.7492 | 2.3492 | 0.1854 | 806 | 0.427 | 0.954 |
| TF09 | Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 15m | REJECTED | 0.3346 | -0.3677 | -1.1887 | 806 | 0.998 | 0.998 |
| TF10 | Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 30m | REJECTED | 0.5596 | -1.1798 | -1.2850 | 806 | 0.987 | 0.998 |
| TF11 | Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 60m | REJECTED | 0.3913 | -2.0934 | -0.9905 | 806 | 0.888 | 0.996 |
| TF12 | Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 120m | REJECTED | 1.1674 | -1.4236 | -0.6041 | 806 | 0.680 | 0.996 |
| TF13 | Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 15m | REJECTED | 0.2619 | 0.1108 | -0.1992 | 806 | 0.811 | 0.996 |
| TF14 | Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 30m | REJECTED | -0.0329 | -0.3514 | -0.3819 | 806 | 0.898 | 0.996 |
| TF15 | Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 60m | REJECTED | 0.0594 | -0.5828 | -0.0231 | 806 | 0.522 | 0.996 |
| TF16 | Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 120m | REJECTED | 0.0655 | -0.9800 | -0.3513 | 806 | 0.741 | 0.996 |
| TF17 | Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 15m | REJECTED | -0.0452 | -0.3607 | -0.0773 | 806 | 0.672 | 0.996 |
| TF18 | Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 30m | REJECTED | 0.2625 | -0.1990 | -0.0512 | 806 | 0.583 | 0.996 |
| TF19 | Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 60m | REJECTED | 0.0636 | 0.3237 | -0.1141 | 806 | 0.617 | 0.996 |
| TF20 | Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 120m | REJECTED | 0.1806 | 0.9948 | 0.0250 | 806 | 0.483 | 0.996 |
| TF21 | Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 15m | REJECTED | -0.7529 | -0.1064 | -0.0305 | 806 | 0.535 | 0.996 |
| TF22 | Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 30m | REJECTED | -0.0101 | 0.9947 | 0.3456 | 806 | 0.227 | 0.617 |
| TF23 | Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 60m | REJECTED | -0.3737 | 2.2442 | 0.8330 | 806 | 0.099 | 0.419 |
| TF24 | Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 120m | REJECTED | -0.1190 | 2.8806 | 1.0582 | 806 | 0.134 | 0.484 |
| TF25 | Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 15m | REJECTED | 0.0632 | 0.3755 | -0.5630 | 806 | 0.915 | 0.996 |
| TF26 | Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 30m | REJECTED | 0.8770 | 1.0326 | -0.8472 | 806 | 0.935 | 0.996 |
| TF27 | Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 60m | REJECTED | 0.8632 | 1.8055 | -0.3997 | 806 | 0.691 | 0.996 |
| TF28 | Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 120m | REJECTED | 1.1116 | 2.6948 | 0.6884 | 806 | 0.243 | 0.635 |
| TF29 | Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 15m | REJECTED | 2.2160 | 1.8886 | 0.6263 | 806 | 0.126 | 0.479 |
| TF30 | Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 30m | REJECTED | 3.4249 | 2.7384 | 0.6789 | 806 | 0.251 | 0.635 |
| TF31 | Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 60m | REJECTED | 3.5327 | 4.3817 | 0.9488 | 806 | 0.278 | 0.660 |

### Domain U: Persistent narrative state engine, transitions and baseline comparisons

#### PROMISING

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| UB01 | Engine state beats baseline FIRST_CANDLE over 15m | PROMISING | 0.0067 | 0.0030 | 0.0240 | 806 | 0.033 | 0.295 |
| UB05 | Engine state beats baseline LAST_CANDLE over 15m | PROMISING | 0.0352 | 0.0160 | 0.0124 | 806 | 0.032 | 0.295 |
| UB06 | Engine state beats baseline LAST_CANDLE over 30m | PROMISING | 0.0375 | 0.0104 | 0.0205 | 806 | 0.038 | 0.295 |
| UB08 | Engine state beats baseline LAST_CANDLE over 120m | PROMISING | 0.0566 | 0.0366 | 0.0475 | 806 | 0.041 | 0.295 |
| UB17 | Engine state beats baseline STRUCTURE over 15m | PROMISING | 0.0250 | 0.0095 | 0.0140 | 806 | 0.034 | 0.295 |
| UE01 | Engine narrative state direction: drift-adjusted move over 15m | PROMISING | 1.9358 | 0.9652 | 0.7651 | 806 | 0.047 | 0.295 |
| UE04 | Engine narrative state direction: drift-adjusted move over 120m | PROMISING | 3.1031 | 3.8820 | 3.0682 | 806 | 0.045 | 0.295 |
| UE08 | Engine narrative state direction: hit excess over 120m | PROMISING | 0.3596 | 0.5055 | 0.6293 | 806 | 0.000814 | 0.062 |
| UE09 | Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 15m | PROMISING | 0.4687 | 0.2071 | 0.3115 | 806 | 0.022 | 0.295 |

#### EXPLORATORY

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| UB02 | Engine state beats baseline FIRST_CANDLE over 30m | EXPLORATORY | 0.0059 | -0.0017 | 0.0483 | 806 | 0.033 | 0.295 |
| UB04 | Engine state beats baseline FIRST_CANDLE over 120m | EXPLORATORY | -0.0305 | 0.0928 | 0.1603 | 806 | 0.043 | 0.295 |

#### REJECTED

| ID | Hypothesis | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q |
|---|---|---|---|---|---|---|---|---|
| UB03 | Engine state beats baseline FIRST_CANDLE over 60m | REJECTED | -0.0172 | 0.0215 | 0.0712 | 806 | 0.078 | 0.370 |
| UB07 | Engine state beats baseline LAST_CANDLE over 60m | REJECTED | 0.0381 | 0.0181 | 0.0140 | 806 | 0.216 | 0.607 |
| UB09 | Engine state beats baseline MOMENTUM_6 over 15m | REJECTED | -0.0019 | -0.0090 | -0.0039 | 806 | 0.722 | 0.996 |
| UB10 | Engine state beats baseline MOMENTUM_6 over 30m | REJECTED | 0.0041 | -0.0203 | -0.0010 | 806 | 0.537 | 0.996 |
| UB11 | Engine state beats baseline MOMENTUM_6 over 60m | REJECTED | 0.0149 | -0.0094 | -0.0017 | 806 | 0.540 | 0.996 |
| UB12 | Engine state beats baseline MOMENTUM_6 over 120m | REJECTED | 0.0165 | -0.0015 | -0.0124 | 806 | 0.691 | 0.996 |
| UB13 | Engine state beats baseline OPENING_RANGE over 15m | REJECTED | 0.0039 | -0.0099 | -0.0062 | 806 | 0.811 | 0.996 |
| UB14 | Engine state beats baseline OPENING_RANGE over 30m | REJECTED | -0.0012 | -0.0263 | -0.0152 | 806 | 0.859 | 0.996 |
| UB15 | Engine state beats baseline OPENING_RANGE over 60m | REJECTED | -0.0205 | -0.0349 | -0.0331 | 806 | 0.899 | 0.996 |
| UB16 | Engine state beats baseline OPENING_RANGE over 120m | REJECTED | -0.0273 | -0.0414 | -0.0260 | 806 | 0.740 | 0.996 |
| UB18 | Engine state beats baseline STRUCTURE over 30m | REJECTED | 0.0365 | 0.0118 | 0.0224 | 806 | 0.057 | 0.312 |
| UB19 | Engine state beats baseline STRUCTURE over 60m | REJECTED | 0.0281 | 0.0349 | 0.0247 | 806 | 0.155 | 0.492 |
| UB20 | Engine state beats baseline STRUCTURE over 120m | REJECTED | 0.0345 | 0.0373 | 0.0043 | 806 | 0.452 | 0.982 |
| UE02 | Engine narrative state direction: drift-adjusted move over 30m | REJECTED | 2.7615 | 1.2352 | 1.2589 | 806 | 0.070 | 0.355 |
| UE03 | Engine narrative state direction: drift-adjusted move over 60m | REJECTED | 2.5594 | 2.8477 | 1.4093 | 806 | 0.151 | 0.492 |
| UE05 | Engine narrative state direction: hit excess over 15m | REJECTED | -0.1059 | 0.2015 | 0.0404 | 806 | 0.388 | 0.893 |
| UE06 | Engine narrative state direction: hit excess over 30m | REJECTED | -0.0051 | 0.2070 | 0.2015 | 806 | 0.118 | 0.472 |
| UE07 | Engine narrative state direction: hit excess over 60m | REJECTED | 0.1538 | 0.5409 | 0.3166 | 806 | 0.053 | 0.309 |
| UE10 | Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 30m | REJECTED | 0.6183 | 0.2702 | 0.2562 | 806 | 0.087 | 0.388 |
| UE11 | Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 60m | REJECTED | 0.4556 | 0.4798 | 0.2356 | 806 | 0.168 | 0.510 |
| UE12 | Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 120m | REJECTED | 0.4709 | 0.2734 | 0.2814 | 806 | 0.184 | 0.537 |
| UE13 | Engine move to TRANSITIONING: move against the previous state over 15m | REJECTED | -0.2595 | 0.0917 | -0.2413 | 806 | 0.964 | 0.998 |
| UE14 | Engine move to TRANSITIONING: move against the previous state over 30m | REJECTED | -0.2487 | -0.0761 | -0.2169 | 806 | 0.874 | 0.996 |
| UE15 | Engine move to TRANSITIONING: move against the previous state over 60m | REJECTED | -0.1702 | -0.2578 | -0.2636 | 806 | 0.863 | 0.996 |
| UE16 | Engine move to TRANSITIONING: move against the previous state over 120m | REJECTED | -0.3353 | -0.5887 | -0.3397 | 806 | 0.883 | 0.996 |

## 8. Transitions, false changes and remaining excursion

| Period | Sessions | State occupancy | Entries / session | Transitions / session | Direction flips / session | Entry exited within 3 bars | Mean state duration (bars) | 15m adverse / MFE / MAE | 30m adverse / MFE / MAE | 60m adverse / MFE / MAE | 120m adverse / MFE / MAE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | 1,347 | {"NEUTRAL": 0.3043, "BULLISH": 0.1933, "BEARISH": 0.1914, "TRANSITIONING": 0.311} | 6.33 | 5.90 | 2.59 | 49.8% | 4.56 | 50.5% / 1.11 / 0.98 | 50.3% / 1.55 / 1.37 | 50.2% / 2.10 / 1.91 | 49.2% / 2.76 / 2.58 |
| CONFIRMATION | 541 | {"NEUTRAL": 0.2234, "BULLISH": 0.2572, "BEARISH": 0.1942, "TRANSITIONING": 0.3251} | 6.94 | 6.47 | 2.92 | 48.0% | 4.88 | 49.9% / 1.11 / 1.04 | 50.1% / 1.56 / 1.46 | 48.7% / 2.15 / 2.01 | 48.5% / 2.84 / 2.78 |
| HOLDOUT | 806 | {"NEUTRAL": 0.2467, "BULLISH": 0.2321, "BEARISH": 0.208, "TRANSITIONING": 0.3133} | 6.94 | 6.50 | 2.93 | 48.7% | 4.76 | 50.1% / 1.18 / 1.13 | 50.3% / 1.65 / 1.59 | 50.1% / 2.26 / 2.21 | 48.8% / 3.07 / 3.01 |

## 9. Weakening before transitions

| Period | Directional bars | Weakening share | Transition within 6 bars | weakening | Transition within 6 bars | otherwise |
|---|---|---|---|---|
| DISCOVERY | 38,864 | 23.8% | 74.4% | 70.4% |
| CONFIRMATION | 18,317 | 24.4% | 71.7% | 67.6% |
| HOLDOUT | 26,600 | 25.2% | 74.0% | 68.7% |

## 10. Candle events (oriented mean drift-adjusted move per session, u)

| Event | Orientation | Period | Events | Per session | 15m | 30m | 60m | 120m |
|---|---|---|---|---|---|---|---|---|
| UP_EXTENSION | +1 = expects up | DISCOVERY | 4,659 | 3.46 | 0.0465 | 0.1323 | 0.1603 | 0.2193 |
| UP_EXTENSION | +1 = expects up | CONFIRMATION | 2,319 | 4.29 | 0.0245 | 0.0798 | 0.0914 | 0.3113 |
| UP_EXTENSION | +1 = expects up | HOLDOUT | 2,896 | 3.59 | 0.0358 | 0.0629 | 0.0962 | 0.2097 |
| DOWN_EXTENSION | +1 = expects up | DISCOVERY | 4,718 | 3.50 | -0.0589 | -0.0465 | -0.1332 | -0.1320 |
| DOWN_EXTENSION | +1 = expects up | CONFIRMATION | 1,969 | 3.64 | -0.1307 | -0.1505 | -0.0027 | 0.0156 |
| DOWN_EXTENSION | +1 = expects up | HOLDOUT | 2,743 | 3.40 | -0.0605 | -0.0802 | -0.1371 | -0.1995 |
| REJECTED_ADVANCE | +1 = expects up | DISCOVERY | 4,028 | 2.99 | -0.0458 | -0.0820 | -0.1257 | -0.2670 |
| REJECTED_ADVANCE | +1 = expects up | CONFIRMATION | 2,032 | 3.76 | -0.0559 | -0.1181 | -0.1678 | -0.3356 |
| REJECTED_ADVANCE | +1 = expects up | HOLDOUT | 2,917 | 3.62 | -0.0431 | -0.0728 | -0.1040 | -0.3150 |
| REJECTED_DECLINE | +1 = expects up | DISCOVERY | 3,993 | 2.96 | -0.0220 | -0.0263 | -0.0466 | -0.1000 |
| REJECTED_DECLINE | +1 = expects up | CONFIRMATION | 1,609 | 2.97 | 0.0329 | 0.0931 | 0.0177 | 0.0523 |
| REJECTED_DECLINE | +1 = expects up | HOLDOUT | 2,662 | 3.30 | -0.0002 | 0.0053 | -0.0072 | -0.1028 |
| RECOVERY_UP | +1 = expects up | DISCOVERY | 20,535 | 15.24 | 0.0153 | -0.0108 | -0.0132 | -0.0044 |
| RECOVERY_UP | +1 = expects up | CONFIRMATION | 8,847 | 16.35 | 0.0052 | -0.0092 | -0.0152 | -0.0337 |
| RECOVERY_UP | +1 = expects up | HOLDOUT | 14,001 | 17.37 | 0.0097 | 0.0155 | 0.0328 | 0.0637 |
| RECOVERY_DOWN | +1 = expects up | DISCOVERY | 21,217 | 15.75 | 0.0055 | 0.0112 | 0.0299 | 0.0179 |
| RECOVERY_DOWN | +1 = expects up | CONFIRMATION | 8,991 | 16.62 | 0.0059 | -0.0031 | -0.0196 | -0.0529 |
| RECOVERY_DOWN | +1 = expects up | HOLDOUT | 14,306 | 17.75 | -0.0154 | -0.0323 | -0.0264 | -0.0798 |
| WEAKENING | against the state | DISCOVERY | 9,235 | 6.86 | -0.0833 | -0.1025 | -0.0768 | -0.1510 |
| WEAKENING | against the state | CONFIRMATION | 4,471 | 8.26 | -0.0860 | -0.0886 | -0.2234 | -0.2506 |
| WEAKENING | against the state | HOLDOUT | 6,713 | 8.33 | -0.0330 | -0.0401 | -0.0560 | -0.1693 |
| STRENGTHENING | with the state | DISCOVERY | 2,934 | 2.18 | 0.0299 | 0.1165 | 0.1901 | 0.3003 |
| STRENGTHENING | with the state | CONFIRMATION | 1,487 | 2.75 | -0.0538 | 0.0504 | 0.0099 | 0.3352 |
| STRENGTHENING | with the state | HOLDOUT | 2,016 | 2.50 | 0.0124 | 0.0895 | 0.0784 | 0.1339 |
| INDECISION | magnitude only | DISCOVERY | 8,838 | 6.56 | 0.667 vs 0.917 | 0.988 vs 1.290 | 1.476 vs 1.798 | 2.288 vs 2.503 |
| INDECISION | magnitude only | CONFIRMATION | 2,574 | 4.76 | 0.675 vs 0.958 | 0.984 vs 1.359 | 1.451 vs 1.896 | 2.321 vs 2.671 |
| INDECISION | magnitude only | HOLDOUT | 4,620 | 5.73 | 0.606 vs 0.998 | 0.856 vs 1.413 | 1.230 vs 1.973 | 1.827 vs 2.772 |

INDECISION rows show mean |move| after indecision vs other bars (magnitude only).

## 11. Components alone, combined and leave-one-out (30m, edge u per session)

| Component | DISCOVERY | CONFIRMATION | HOLDOUT |
|---|---|---|---|
| PROGRESS | 0.0037 (cov 99.6%); LOO 0.0163 | 0.0080 (cov 99.8%); LOO 0.0141 | 0.0002 (cov 99.8%); LOO -0.0118 |
| CLOSE_LOCATION | 0.0105 (cov 99.7%); LOO 0.0095 | 0.0079 (cov 99.8%); LOO 0.0147 | -0.0067 (cov 99.9%); LOO -0.0092 |
| WICK_REJECTION | 0.0082 (cov 98.6%); LOO 0.0058 | -0.0173 (cov 99.0%); LOO 0.0085 | -0.0188 (cov 99.3%); LOO -0.0078 |
| RECOVERY | -0.0012 (cov 38.6%); LOO 0.0124 | -0.0125 (cov 40.6%); LOO 0.0105 | -0.0128 (cov 43.0%); LOO -0.0098 |
| EXTENSION | 0.0415 (cov 9.3%); LOO 0.0127 | -0.0273 (cov 10.6%); LOO 0.0141 | -0.0079 (cov 9.3%); LOO -0.0121 |
| DEFENCE | -0.0002 (cov 72.4%); LOO 0.0104 | 0.0206 (cov 70.3%); LOO 0.0047 | 0.0073 (cov 69.1%); LOO -0.0092 |
| ALL_COMBINED | 0.0127 (cov 99.9%) | 0.0150 (cov 100.0%) | -0.0122 (cov 100.0%) |

## 11b. Session-weighting artefact (why program.m37.v1 was superseded)

v1 averaged direction x outcome over each session's commitments, then over sessions. The number of commitments depends on later bars of the same session, so that weighting manufactures effects on a pure random walk (synthetic proof in the tests). v2 tests the per-session SUM; pooled = per commitment.

| Series | Horizon | Period | v1 mean of session means (biased) | v2 mean session sum (u) | Pooled per commitment (u) |
|---|---|---|---|---|---|
| EXTENSION | 30m | DISCOVERY | -0.2020 | 0.2625 | 0.0415 |
| EXTENSION | 30m | CONFIRMATION | -0.3135 | -0.1990 | -0.0273 |
| EXTENSION | 30m | HOLDOUT | -0.3058 | -0.0512 | -0.0079 |
| EXTENSION | 120m | DISCOVERY | -0.4916 | 0.1806 | 0.0376 |
| EXTENSION | 120m | CONFIRMATION | -0.4977 | 0.9948 | 0.1730 |
| EXTENSION | 120m | HOLDOUT | -0.6254 | 0.0250 | 0.0047 |
| REJECTION | 30m | DISCOVERY | 0.0581 | -0.2980 | -0.0545 |
| REJECTION | 30m | CONFIRMATION | 0.1204 | -0.1448 | -0.0233 |
| REJECTION | 30m | HOLDOUT | 0.1293 | -0.2278 | -0.0351 |
| REJECTION | 120m | DISCOVERY | 0.0787 | -0.7570 | -0.1820 |
| REJECTION | 120m | CONFIRMATION | 0.1900 | -0.7637 | -0.1560 |
| REJECTION | 120m | HOLDOUT | 0.2833 | -1.1176 | -0.2122 |
| ENGINE_ENTRY | 30m | DISCOVERY | 0.1688 | 0.6183 | 0.1062 |
| ENGINE_ENTRY | 30m | CONFIRMATION | 0.1104 | 0.2702 | 0.0422 |
| ENGINE_ENTRY | 30m | HOLDOUT | 0.0871 | 0.2562 | 0.0398 |
| ENGINE_ENTRY | 120m | DISCOVERY | 0.2099 | 0.4709 | 0.1105 |
| ENGINE_ENTRY | 120m | CONFIRMATION | 0.1892 | 0.2734 | 0.0566 |
| ENGINE_ENTRY | 120m | HOLDOUT | 0.1931 | 0.2814 | 0.0568 |
| ENGINE_STATE | 30m | DISCOVERY | 0.0037 | 2.7615 | 0.1068 |
| ENGINE_STATE | 30m | CONFIRMATION | -0.0482 | 1.2352 | 0.0401 |
| ENGINE_STATE | 30m | HOLDOUT | -0.0433 | 1.2589 | 0.0418 |
| ENGINE_STATE | 120m | DISCOVERY | -0.0278 | 3.1031 | 0.1646 |
| ENGINE_STATE | 120m | CONFIRMATION | 0.0071 | 3.8820 | 0.1698 |
| ENGINE_STATE | 120m | HOLDOUT | 0.0053 | 3.0682 | 0.1321 |

## 11b. Session-weighting artefact (why program.m37.v1 was superseded)

v1 averaged direction x outcome over each session's commitments, then over sessions. The number of commitments depends on later bars of the same session, so that weighting manufactures effects on a pure random walk (synthetic proof in the tests). v2 tests the per-session SUM; pooled = per commitment.

| Series | Horizon | Period | v1 mean of session means (biased) | v2 mean session sum (u) | Pooled per commitment (u) |
|---|---|---|---|---|---|
| EXTENSION | 30m | DISCOVERY | -0.2020 | 0.2625 | 0.0415 |
| EXTENSION | 30m | CONFIRMATION | -0.3135 | -0.1990 | -0.0273 |
| EXTENSION | 30m | HOLDOUT | -0.3058 | -0.0512 | -0.0079 |
| EXTENSION | 120m | DISCOVERY | -0.4916 | 0.1806 | 0.0376 |
| EXTENSION | 120m | CONFIRMATION | -0.4977 | 0.9948 | 0.1730 |
| EXTENSION | 120m | HOLDOUT | -0.6254 | 0.0250 | 0.0047 |
| REJECTION | 30m | DISCOVERY | 0.0581 | -0.2980 | -0.0545 |
| REJECTION | 30m | CONFIRMATION | 0.1204 | -0.1448 | -0.0233 |
| REJECTION | 30m | HOLDOUT | 0.1293 | -0.2278 | -0.0351 |
| REJECTION | 120m | DISCOVERY | 0.0787 | -0.7570 | -0.1820 |
| REJECTION | 120m | CONFIRMATION | 0.1900 | -0.7637 | -0.1560 |
| REJECTION | 120m | HOLDOUT | 0.2833 | -1.1176 | -0.2122 |
| ENGINE_ENTRY | 30m | DISCOVERY | 0.1688 | 0.6183 | 0.1062 |
| ENGINE_ENTRY | 30m | CONFIRMATION | 0.1104 | 0.2702 | 0.0422 |
| ENGINE_ENTRY | 30m | HOLDOUT | 0.0871 | 0.2562 | 0.0398 |
| ENGINE_ENTRY | 120m | DISCOVERY | 0.2099 | 0.4709 | 0.1105 |
| ENGINE_ENTRY | 120m | CONFIRMATION | 0.1892 | 0.2734 | 0.0566 |
| ENGINE_ENTRY | 120m | HOLDOUT | 0.1931 | 0.2814 | 0.0568 |
| ENGINE_STATE | 30m | DISCOVERY | 0.0037 | 2.7615 | 0.1068 |
| ENGINE_STATE | 30m | CONFIRMATION | -0.0482 | 1.2352 | 0.0401 |
| ENGINE_STATE | 30m | HOLDOUT | -0.0433 | 1.2589 | 0.0418 |
| ENGINE_STATE | 120m | DISCOVERY | -0.0278 | 3.1031 | 0.1646 |
| ENGINE_STATE | 120m | CONFIRMATION | 0.0071 | 3.8820 | 0.1698 |
| ENGINE_STATE | 120m | HOLDOUT | 0.0053 | 3.0682 | 0.1321 |

## 12. Lag between pressure change and price

k = 0 is the same bar (contemporaneous, by construction strongly positive); k >= 1 is the first future bar. A pressure change that led price would show positive k >= 1 correlations.

| Period | Series | k=0 | k=1 | k=2 | k=3 | k=4 | k=5 | k=6 | k=7 | k=8 | k=9 | k=10 | k=11 | k=12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DISCOVERY | net change | 0.715 | -0.008 | -0.020 | 0.027 | -0.0009 | 0.005 | 0.012 | -0.002 | 0.006 | 0.004 | -0.004 | 0.005 | -0.006 |
| DISCOVERY | net level | 0.556 | 0.011 | 0.017 | 0.033 | 0.013 | 0.014 | 0.010 | 0.0006 | 0.002 | -0.003 | -0.006 | -0.003 | -0.007 |
| CONFIRMATION | net change | 0.727 | 0.017 | -0.036 | 0.011 | 0.0001 | 0.005 | -0.001 | -0.004 | -0.005 | -0.0005 | -0.0004 | 0.002 | 0.004 |
| CONFIRMATION | net level | 0.537 | 0.000 | -0.013 | 0.014 | 0.006 | 0.006 | 0.002 | 0.003 | 0.006 | 0.010 | 0.010 | 0.011 | 0.009 |
| HOLDOUT | net change | 0.723 | 0.010 | -0.006 | 0.015 | -0.009 | 0.0007 | -0.011 | 0.009 | 0.012 | -0.007 | -0.015 | 0.000 | 0.003 |
| HOLDOUT | net level | 0.531 | 0.002 | -0.005 | -0.0008 | -0.012 | -0.005 | -0.006 | 0.003 | -0.005 | -0.014 | -0.009 | 0.003 | 0.003 |

## 13. Conviction (bar-level accuracy / edge by conviction tercile)

| Horizon | Period | WEAK bars: acc (CI) / edge | MODERATE bars: acc (CI) / edge | STRONG bars: acc (CI) / edge |
|---|---|---|---|---|
| 15m | DISCOVERY | 5,097: 50.7% (49.1-52.3%) / 0.0555 | 13,807: 49.4% (48.4-50.4%) / 0.0605 | 19,960: 49.5% (48.6-50.5%) / 0.0813 |
| 15m | CONFIRMATION | 2,139: 50.3% (47.8-52.7%) / -0.0057 | 6,419: 50.7% (49.2-52.3%) / 0.0427 | 9,759: 50.7% (49.4-52.0%) / 0.0292 |
| 15m | HOLDOUT | 3,124: 51.6% (49.6-53.6%) / 0.0447 | 8,908: 49.4% (48.1-50.6%) / 0.0022 | 14,568: 50.2% (49.1-51.3%) / 0.0333 |
| 30m | DISCOVERY | 5,097: 50.2% (48.5-52.0%) / 0.0795 | 13,807: 49.9% (48.7-51.0%) / 0.0775 | 19,960: 50.1% (48.9-51.2%) / 0.1347 |
| 30m | CONFIRMATION | 2,139: 49.5% (46.8-52.1%) / -0.0139 | 6,419: 50.2% (48.4-52.0%) / 0.0665 | 9,759: 51.4% (49.7-53.1%) / 0.0346 |
| 30m | HOLDOUT | 3,124: 51.2% (48.9-53.4%) / 0.0751 | 8,908: 49.7% (48.2-51.2%) / 0.0168 | 14,568: 51.1% (49.8-52.5%) / 0.0501 |
| 60m | DISCOVERY | 5,097: 51.1% (49.1-53.0%) / 0.0970 | 13,807: 50.0% (48.6-51.4%) / 0.0804 | 19,960: 51.0% (49.6-52.4%) / 0.1348 |
| 60m | CONFIRMATION | 2,139: 49.9% (46.9-52.9%) / -0.0191 | 6,419: 51.8% (49.7-53.9%) / 0.1406 | 9,759: 52.4% (50.3-54.5%) / 0.1022 |
| 60m | HOLDOUT | 3,124: 52.1% (49.6-54.6%) / 0.1654 | 8,908: 50.0% (48.2-51.8%) / 0.0552 | 14,568: 51.6% (49.9-53.3%) / 0.0241 |
| 120m | DISCOVERY | 5,097: 52.2% (49.9-54.5%) / 0.1852 | 13,807: 51.5% (49.8-53.2%) / 0.1443 | 19,960: 52.1% (50.4-53.8%) / 0.1729 |
| 120m | CONFIRMATION | 2,139: 51.4% (47.9-54.9%) / -0.0343 | 6,419: 52.1% (49.5-54.7%) / 0.1998 | 9,759: 52.1% (49.5-54.8%) / 0.1939 |
| 120m | HOLDOUT | 3,124: 53.6% (50.8-56.4%) / 0.3038 | 8,908: 53.3% (51.1-55.5%) / 0.2285 | 14,568: 52.3% (50.1-54.4%) / 0.0441 |

## 14. Years and volatility regimes (engine, 30m)

- Years: 2015: acc 50.5% / edge 0.1548 / cov 35.0%; 2016: acc 50.8% / edge 0.1795 / cov 37.2%; 2017: acc 49.7% / edge 0.0822 / cov 35.8%; 2018: acc 49.4% / edge 0.0279 / cov 38.0%; 2019: acc 48.5% / edge 0.0625 / cov 37.9%; 2020: acc 50.9% / edge 0.1404 / cov 40.5%; 2021: acc 50.4% / edge 0.0104 / cov 45.8%; 2022: acc 52.1% / edge 0.0434 / cov 46.3%; 2023: acc 51.3% / edge 0.0351 / cov 43.3%; 2024: acc 49.7% / edge 0.0278 / cov 41.3%; 2025: acc 50.3% / edge 0.0511 / cov 46.1%

| Period | Regime | Sessions | Accuracy | Edge u |
|---|---|---|---|---|
| DISCOVERY | LOW | 449 | 50.7% | 0.1171 |
| DISCOVERY | MID | 449 | 49.4% | 0.1164 |
| DISCOVERY | HIGH | 449 | 49.9% | 0.0851 |
| CONFIRMATION | LOW | 103 | 48.9% | -0.0716 |
| CONFIRMATION | MID | 177 | 52.3% | 0.1351 |
| CONFIRMATION | HIGH | 261 | 50.4% | 0.0210 |
| HOLDOUT | LOW | 477 | 50.8% | 0.0751 |
| HOLDOUT | MID | 227 | 50.8% | -0.0118 |
| HOLDOUT | HIGH | 102 | 49.5% | -0.0289 |

## 15. Engine sensitivity (descriptive)

| Variant | Horizon | DISC cov / acc / edge | CONF cov / acc / edge | HOLD cov / acc / edge |
|---|---|---|---|---|
| half_life=2.0,entry_q=0.7 | 15m | 37.2% / 49.3% / 0.0665 | 43.8% / 50.6% / 0.0371 | 42.8% / 49.7% / 0.0236 |
| half_life=2.0,entry_q=0.7 | 30m | 36.5% / 49.8% / 0.1062 | 43.5% / 50.9% / 0.0493 | 42.4% / 50.3% / 0.0397 |
| half_life=2.0,entry_q=0.7 | 60m | 35.8% / 50.3% / 0.1039 | 43.3% / 52.0% / 0.0955 | 42.6% / 50.7% / 0.0441 |
| half_life=2.0,entry_q=0.7 | 120m | 35.4% / 51.3% / 0.1497 | 43.2% / 52.2% / 0.1759 | 43.7% / 52.5% / 0.1252 |
| half_life=5.0,entry_q=0.7 | 15m | 38.4% / 50.0% / 0.0670 | 45.2% / 51.3% / 0.0394 | 44.6% / 50.5% / 0.0224 |
| half_life=5.0,entry_q=0.7 | 30m | 37.9% / 50.5% / 0.1025 | 45.1% / 51.2% / 0.0544 | 44.5% / 51.2% / 0.0344 |
| half_life=5.0,entry_q=0.7 | 60m | 37.6% / 51.2% / 0.1073 | 45.0% / 52.2% / 0.1165 | 45.2% / 51.7% / 0.0469 |
| half_life=5.0,entry_q=0.7 | 120m | 38.5% / 52.5% / 0.1731 | 46.1% / 52.4% / 0.1869 | 47.6% / 53.2% / 0.1561 |
| half_life=3.0,entry_q=0.6 | 15m | 45.1% / 49.5% / 0.0632 | 51.9% / 50.6% / 0.0289 | 50.7% / 49.8% / 0.0179 |
| half_life=3.0,entry_q=0.6 | 30m | 44.5% / 49.9% / 0.0969 | 51.5% / 50.8% / 0.0421 | 50.5% / 50.3% / 0.0328 |
| half_life=3.0,entry_q=0.6 | 60m | 43.9% / 50.7% / 0.1038 | 51.4% / 51.8% / 0.0982 | 50.7% / 51.1% / 0.0511 |
| half_life=3.0,entry_q=0.6 | 120m | 43.7% / 51.5% / 0.1548 | 51.8% / 52.1% / 0.1424 | 52.1% / 52.6% / 0.1284 |
| half_life=3.0,entry_q=0.8 | 15m | 29.3% / 50.0% / 0.0859 | 35.3% / 50.9% / 0.0269 | 34.6% / 50.6% / 0.0353 |
| half_life=3.0,entry_q=0.8 | 30m | 28.7% / 50.4% / 0.1283 | 35.1% / 50.8% / 0.0217 | 34.4% / 51.3% / 0.0535 |
| half_life=3.0,entry_q=0.8 | 60m | 28.2% / 51.4% / 0.1397 | 35.1% / 52.0% / 0.0965 | 34.9% / 51.6% / 0.0503 |
| half_life=3.0,entry_q=0.8 | 120m | 28.6% / 52.7% / 0.1955 | 35.8% / 52.3% / 0.1865 | 36.9% / 52.8% / 0.1292 |

## 16. Example narratives (first, middle and last eligible holdout session; fixed rule)

### 2022-10-03

- **09:45** BEARISH (STRONG); BUY 0.8613u (p44), SELL 3.6247u (p98). At 09:25 an advance to a new session high was rejected and closed back below it. At 09:25 sellers reversed a break of the previous candle's high. At 09:30 the bullish interpretation lost credibility and moved to TRANSITIONING. At 09:35 sellers established downward control (net pressure reached the entry threshold). At 09:45 a decline to a new session low was rejected and closed back above it. At 09:45 buyers recovered a break of the previous candle's low. The 09:45 candle added: a decline to a new session low was rejected and closed back above it; buyers recovered a break of the previous candle's low. Current interpretation: BEARISH (STRONG conviction, price-action-derived). BUY amplitude 0.86u (44th percentile of history, LOW), SELL amplitude 3.62u (98th percentile of history, EXTREME). Invalidation: a 5-minute close above 17061.85 (highest price since the interpretation began), net pressure above -0.31u, or buying evidence outweighing selling for 3 consecutive candles.
- **10:15** BEARISH (WEAK); BUY 1.2929u (p75), SELL 1.7527u (p87). At 09:35 sellers established downward control (net pressure reached the entry threshold). At 09:45 a decline to a new session low was rejected and closed back above it. At 09:45 buyers recovered a break of the previous candle's low. At 09:50 the dominant side's pressure weakened for consecutive candles. At 10:15 buyers recovered a break of the previous candle's low. At 10:15 the dominant side's pressure weakened for consecutive candles. The 10:15 candle added: buyers recovered a break of the previous candle's low; the dominant side's pressure weakened for consecutive candles. Current interpretation: BEARISH (WEAK conviction, price-action-derived). BUY amplitude 1.29u (75th percentile of history, MODERATE), SELL amplitude 1.75u (87th percentile of history, HIGH). Invalidation: a 5-minute close above 17061.85 (highest price since the interpretation began), net pressure above -0.31u, or buying evidence outweighing selling for 3 consecutive candles.
- **11:15** NEUTRAL (-); BUY 0.9489u (p52), SELL 0.6398u (p25). At 10:45 neither side kept an advantage; the interpretation returned to NEUTRAL. At 10:50 sellers reversed a break of the previous candle's high. At 10:55 buyers recovered a break of the previous candle's low. At 11:00 sellers reversed a break of the previous candle's high. At 11:05 a decline to a new session low was rejected and closed back above it. At 11:10 sellers reversed a break of the previous candle's high. The 11:15 candle did not change the interpretation. Current interpretation: NEUTRAL; no side has a sustained price-action advantage. BUY amplitude 0.95u (52th percentile of history, MODERATE), SELL amplitude 0.64u (25th percentile of history, LOW). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.
- **13:15** TRANSITIONING (-); BUY 0.8659u (p44), SELL 0.9669u (p55). At 12:35 sellers reversed a break of the previous candle's high. At 12:45 buyers recovered a break of the previous candle's low. At 12:50 buyers established upward control (net pressure reached the entry threshold). At 13:00 the dominant side's pressure weakened for consecutive candles. At 13:05 the bullish interpretation lost credibility and moved to TRANSITIONING. At 13:05 buyers recovered a break of the previous candle's low. The 13:15 candle did not change the interpretation. Current interpretation: TRANSITIONING from BULLISH; sellers hold the slight edge but confirmation is still developing. BUY amplitude 0.87u (44th percentile of history, LOW), SELL amplitude 0.97u (55th percentile of history, MODERATE). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.
- **15:30** TRANSITIONING (-); BUY 0.6225u (p19), SELL 1.0684u (p62). At 15:05 sellers reversed a break of the previous candle's high. At 15:05 the dominant side's pressure weakened for consecutive candles. At 15:10 the bearish interpretation lost credibility and moved to TRANSITIONING. At 15:10 sellers reversed a break of the previous candle's high. At 15:15 sellers reversed a break of the previous candle's high. At 15:20 buyers recovered a break of the previous candle's low. The 15:30 candle did not change the interpretation. Current interpretation: TRANSITIONING from BEARISH; sellers hold the slight edge but confirmation is still developing. BUY amplitude 0.62u (19th percentile of history, LOW), SELL amplitude 1.07u (62th percentile of history, MODERATE). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.

### 2024-05-31

- **09:45** BULLISH (STRONG); BUY 1.4815u (p82), SELL 0.4084u (p5). At 09:30 sellers reversed a break of the previous candle's high. At 09:35 an advance to a new session high was rejected and closed back below it. At 09:35 buyers recovered a break of the previous candle's low. At 09:35 sellers reversed a break of the previous candle's high. At 09:35 the dominant side's pressure weakened for consecutive candles. At 09:45 buyers recovered a break of the previous candle's low. The 09:45 candle added: buyers recovered a break of the previous candle's low; the dominant side's pressure weakened for consecutive candles. Current interpretation: BULLISH (STRONG conviction, price-action-derived). BUY amplitude 1.48u (82th percentile of history, HIGH), SELL amplitude 0.41u (5th percentile of history, LOW). Invalidation: a 5-minute close below 22557.70 (lowest price since the interpretation began), net pressure below 0.31u, or selling evidence outweighing buying for 3 consecutive candles.
- **10:15** BEARISH (STRONG); BUY 0.4685u (p7), SELL 1.6663u (p86). At 09:35 buyers recovered a break of the previous candle's low. At 09:35 sellers reversed a break of the previous candle's high. At 09:35 the dominant side's pressure weakened for consecutive candles. At 09:45 buyers recovered a break of the previous candle's low. At 09:55 the bullish interpretation lost credibility and moved to TRANSITIONING. At 10:05 sellers established downward control (net pressure reached the entry threshold). The 10:15 candle added: the dominant side's pressure strengthened for consecutive candles. Current interpretation: BEARISH (STRONG conviction, price-action-derived). BUY amplitude 0.47u (7th percentile of history, LOW), SELL amplitude 1.67u (86th percentile of history, HIGH). Invalidation: a 5-minute close above 22578.35 (highest price since the interpretation began), net pressure above -0.31u, or buying evidence outweighing selling for 3 consecutive candles.
- **11:15** TRANSITIONING (-); BUY 0.7363u (p31), SELL 0.7889u (p40). At 10:55 buyers recovered a break of the previous candle's low. At 11:05 a decline to a new session low was rejected and closed back above it. At 11:05 buyers recovered a break of the previous candle's low. At 11:10 sellers reversed a break of the previous candle's high. At 11:10 the dominant side's pressure weakened for consecutive candles. At 11:15 the bearish interpretation lost credibility and moved to TRANSITIONING. State changed from BEARISH to TRANSITIONING on the 11:15 candle. Current interpretation: TRANSITIONING from BEARISH; sellers hold the slight edge but confirmation is still developing. BUY amplitude 0.74u (31th percentile of history, LOW), SELL amplitude 0.79u (40th percentile of history, LOW). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.
- **13:15** BULLISH (MODERATE); BUY 0.9408u (p51), SELL 0.3244u (p2). At 12:45 sellers reversed a break of the previous candle's high. At 12:50 buyers recovered a break of the previous candle's low. At 12:50 sellers reversed a break of the previous candle's high. At 13:00 buyers established upward control (net pressure reached the entry threshold). At 13:05 buyers recovered a break of the previous candle's low. At 13:10 buyers recovered a break of the previous candle's low. The 13:15 candle did not change the interpretation. Current interpretation: BULLISH (MODERATE conviction, price-action-derived). BUY amplitude 0.94u (51th percentile of history, MODERATE), SELL amplitude 0.32u (2th percentile of history, LOW). Invalidation: a 5-minute close below 22525.80 (lowest price since the interpretation began), net pressure below 0.31u, or selling evidence outweighing buying for 3 consecutive candles.
- **15:30** BULLISH (MODERATE); BUY 1.7313u (p88), SELL 0.921u (p52). At 14:55 the bearish interpretation lost credibility and moved to TRANSITIONING. At 14:55 a decline to a new session low was rejected and closed back above it. At 14:55 buyers recovered a break of the previous candle's low. At 15:05 sellers reversed a break of the previous candle's high. At 15:20 buyers established upward control (net pressure reached the entry threshold). At 15:30 buyers recovered a break of the previous candle's low. The 15:30 candle added: buyers recovered a break of the previous candle's low. Current interpretation: BULLISH (MODERATE conviction, price-action-derived). BUY amplitude 1.73u (88th percentile of history, HIGH), SELL amplitude 0.92u (52th percentile of history, MODERATE). Invalidation: a 5-minute close below 22513.85 (lowest price since the interpretation began), net pressure below 0.31u, or selling evidence outweighing buying for 3 consecutive candles.

### 2026-01-21

- **09:45** BEARISH (STRONG); BUY 1.7605u (p89), SELL 2.806u (p96). At 09:35 buyers regained control and the bullish interpretation was restored. At 09:35 buyers recovered a break of the previous candle's low. At 09:40 the bullish interpretation lost credibility and moved to TRANSITIONING. At 09:40 sellers reversed a break of the previous candle's high. At 09:45 sellers established downward control (net pressure reached the entry threshold). At 09:45 buyers recovered a break of the previous candle's low. State changed from TRANSITIONING to BEARISH on the 09:45 candle. Current interpretation: BEARISH (STRONG conviction, price-action-derived). BUY amplitude 1.76u (89th percentile of history, HIGH), SELL amplitude 2.81u (96th percentile of history, EXTREME). Invalidation: a 5-minute close above 25223.75 (highest price since the interpretation began), net pressure above -0.31u, or buying evidence outweighing selling for 3 consecutive candles.
- **10:15** BEARISH (STRONG); BUY 0.8268u (p40), SELL 1.9624u (p90). At 09:55 the dominant side's pressure weakened for consecutive candles. At 10:05 buyers recovered a break of the previous candle's low. At 10:10 sellers reversed a break of the previous candle's high. At 10:10 the dominant side's pressure weakened for consecutive candles. At 10:15 buyers recovered a break of the previous candle's low. At 10:15 sellers reversed a break of the previous candle's high. The 10:15 candle added: buyers recovered a break of the previous candle's low; sellers reversed a break of the previous candle's high; the dominant side's pressure weakened for consecutive candles. Current interpretation: BEARISH (STRONG conviction, price-action-derived). BUY amplitude 0.83u (40th percentile of history, LOW), SELL amplitude 1.96u (90th percentile of history, HIGH). Invalidation: a 5-minute close above 25223.75 (highest price since the interpretation began), net pressure above -0.31u, or buying evidence outweighing selling for 3 consecutive candles.
- **11:15** TRANSITIONING (-); BUY 2.2774u (p95), SELL 1.6717u (p86). At 11:00 a decline to a new session low was rejected and closed back above it. At 11:00 buyers recovered a break of the previous candle's low. At 11:05 sellers reversed a break of the previous candle's high. At 11:05 the dominant side's pressure weakened for consecutive candles. At 11:10 the bearish interpretation lost credibility and moved to TRANSITIONING. At 11:10 buyers recovered a break of the previous candle's low. The 11:15 candle did not change the interpretation. Current interpretation: TRANSITIONING from BEARISH; buyers hold the slight edge but confirmation is still developing. BUY amplitude 2.28u (95th percentile of history, EXTREME), SELL amplitude 1.67u (86th percentile of history, HIGH). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.
- **13:15** TRANSITIONING (-); BUY 1.5239u (p83), SELL 1.2673u (p73). At 12:55 an advance to a new session high was rejected and closed back below it. At 12:55 sellers reversed a break of the previous candle's high. At 13:00 buyers recovered a break of the previous candle's low. At 13:00 the dominant side's pressure weakened for consecutive candles. At 13:05 an advance to a new session high was rejected and closed back below it. At 13:15 the bullish interpretation lost credibility and moved to TRANSITIONING. State changed from BULLISH to TRANSITIONING on the 13:15 candle. Current interpretation: TRANSITIONING from BULLISH; buyers hold the slight edge but confirmation is still developing. BUY amplitude 1.52u (83th percentile of history, HIGH), SELL amplitude 1.27u (73th percentile of history, MODERATE). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.
- **15:30** TRANSITIONING (-); BUY 1.1529u (p67), SELL 0.533u (p15). At 14:55 sellers reversed a break of the previous candle's high. At 15:05 buyers established upward control (net pressure reached the entry threshold). At 15:05 buyers recovered a break of the previous candle's low. At 15:10 sellers reversed a break of the previous candle's high. At 15:15 the bullish interpretation lost credibility and moved to TRANSITIONING. At 15:25 buyers recovered a break of the previous candle's low. The 15:30 candle did not change the interpretation. Current interpretation: TRANSITIONING from BULLISH; buyers hold the slight edge but confirmation is still developing. BUY amplitude 1.15u (67th percentile of history, MODERATE), SELL amplitude 0.53u (15th percentile of history, LOW). Invalidation: a directional interpretation needs net pressure beyond +/-0.68u with the dominant side at or above its historical median.

## 17. Replay, determinism and look-ahead checks

- Research arrays vs a fresh live-core replay of every eligible holdout session: {"sessions": 806, "state_sequence_mismatches": 0}.
- Unit recomputed from 14 prior sessions only: max |u_history - u_research| = 0.000e+00; state mismatches with the history unit: 0.
- Future-perturbation check (40 holdout sessions x 7 cut bars; every bar after the cut replaced): violations 0.
- Determinism (two independent engine passes): {'pass_hash': '2bdc3de4486ad9f0eba960c91956bf109bae2688df62b822abbbd8ec7ce65886', 'independent_pass_hash': '2bdc3de4486ad9f0eba960c91956bf109bae2688df62b822abbbd8ec7ce65886', 'match': True}.

## 18. Limitations

- OHLC only: the 'buying' and 'selling' pressure here is PRICE-ACTION-DERIVED. OHLC does not reveal aggressive orders, order flow, depth or who initiated trades; volume is zero in this dataset.
- Genuine 5-minute candles only; no 1-minute candles were reconstructed. Inside a bar the order of high and low is unknown, so intrabar sequencing (e.g. which wick formed first) cannot be used.
- Component weights (equal), the 3-bar half-life and the 0.70 / 0.40 threshold quantiles were fixed a priori; they were not optimised, so better-performing settings may exist (and would need fresh data to validate).
- Amplitude percentiles locate a value inside the DISCOVERY distribution; they are not probabilities and their outcome relevance is measured, not assumed. Conviction is a tercile of |net amplitude|, not a probability.
- M3.7 reuses the registered chronological split; the holdout has been examined by M3.2-M3.6 families on other questions. No M3.7 parameter was tuned on confirmation or holdout data; only forward data is fully independent.
- Bar-level outcomes within a session overlap heavily; inference uses one mean per session, and bar-level accuracies / balanced accuracies are descriptive with session-clustered confidence intervals.
- States, swings and amplitudes reset at every session open; overnight information is not used.
