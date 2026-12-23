# QORVEX M3.5 research report: PDH / PDL post-crossing behaviour and live volatility evidence

Research only. Historical conditional frequencies below are descriptive; they are not calibrated probabilities and not trading signals. Real execution and order mutation remain disabled.

## 1. Run and provenance

- Run `D-e09364de95ce` (published True, duplicate of None); results hash `0c9a0c16656a9efbe2ba333ddcb4d21244b6033cff8bdbc741db7f90da31e337`; independent re-run hash `0c9a0c16656a9efbe2ba333ddcb4d21244b6033cff8bdbc741db7f90da31e337` (match True).
- Config fingerprint `338b29fd7c3267948a09e79c0d54a62374912e6bbc93445f1da26d64338aae61`; registry fingerprint `e90c41dd7aac2cd5f985bc58e43815f7b9e97924d4210829480a510436b5c73d`; m = 143; Bonferroni alpha/m = 0.000350.
- Dataset `NIFTY50_5M_HISTORICAL_CSV:v0001`; file SHA-256 `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362` (verified True); content hash `2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f`; 203,175 candles; 2,709 sessions.
- Periods: DISCOVERY 2015-01-09..2020-07-24 (1354 sessions); CONFIRMATION 2020-07-27..2022-09-30 (542 sessions); HOLDOUT 2022-10-03..2026-01-21 (813 sessions)
- Live evidence pack `data\historical_intelligence\live_evidence\qorvex_live_evidence_v1.json`; content hash `82ea6d0430a75ed0741de3626a25c9a938af1c4bb67dc12eb385ed8fc6f89c79`.
- M3.4 volatility coefficients identical to run `D-24e29d610df0`: True.
- Status counts: {'PROMISING': 10, 'EXPLORATORY': 27, 'INSUFFICIENT_DATA': 7, 'REJECTED': 99}.

## 2. Methodology

Event definitions (src/live_intelligence/core.py, shared verbatim by research and live analysis):

```
Deterministic definitions shared by M3.5 research and live QORVEX analysis (core.m35.v1).

The M3.5 research program and the live service both call these functions, so a live event, feature
or outcome is computed by exactly the code that produced the historical evidence. Pure numpy; no
I/O, no UI, no broker or database access.

Previous-session level crossing events (u = ATR(14) of 5-minute bars at the previous session's final
close; prices are "oriented": o = +1 for PDH, -1 for PDL, so every rule reads as a level above price):
  armed            the session starts armed when the open is at or below L (oriented); it re-arms
                   after a close at or below L - reset_units*u
  CROSS            first bar, while armed, whose oriented high exceeds L + pen_units*u
                   (PDH_UPWARD_CROSS / PDL_DOWNWARD_CROSS); disarms; crossing number k counts episodes
  confirmation     on the crossing bar: CLOSE (close >= L + close_units*u), MARGINAL (close beyond L
                   but short of that), WICK (close back at or below L)
  CLOSE_BREAK      first close >= L + close_units*u within the episode (PDH_CLOSE_BREAKOUT /
                   PDL_CLOSE_BREAKDOWN); may be the crossing bar itself
  FAILED           after CLOSE_BREAK, a close back at or below L (oriented) within fail_window bars
                   (PDH_FAILED_BREAKOUT / PDL_FAILED_BREAKDOWN); its own origin, measured separately
Each event is decided at the close of its bar using bars <= that bar only. The origin of every
outcome is the event bar's close; horizons are counted in completed 5-minute bars after it and never
extend past the session's last bar (otherwise the outcome is INCOMPLETE).
```

- Policy: `{"pen_units": 0.05, "close_units": 0.25, "accept_bars": 2, "fail_window": 6, "reset_units": 0.25, "retest_units": 0.1, "continuation_units": 0.5}`.
- Horizons 6 / 12 / 24 completed 5-minute bars (30 / 60 / 120 minutes) after the event bar's close; an outcome whose horizon passes 15:25 is INCOMPLETE and excluded (never extended into the next session).
- Outcome classes: CONTINUATION (favourable net move >= 0.5u and the horizon close still beyond the level), REVERSAL (horizon close back across the level), otherwise CONSOLIDATION. Failed events use the inside direction as favourable.
- Placebo control: the same scanner on levels at open +/- z*u, z in [0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0], discovery sessions only; expectation cells ['side', 'distance bin', 'SEGMENT', 'VOL_REGIME', 'APPROACH', 'CROSSING_NUMBER', 'PREV_RANGE'] with fallback to coarser cells (min 30 observations).
- Conditions and their frozen discovery cut-offs:

  - **OPEN_POSITION**: INSIDE: session opened at or inside the level (oriented); OUTSIDE: opened beyond it and re-armed after a close back by reset_units*u
  - **GAP**: oriented open-vs-previous-close gap: TOWARD >= +0.25%, AGAINST <= -0.25%
  - **PREV_DIRECTION**: previous session closed in the crossing direction (ALIGNED) or against it (OPPOSED)
  - **PREV_RANGE**: previous-session range in units u, discovery terciles NARROW / NORMAL / WIDE
  - **VOL_REGIME**: log ATR% at the event bar versus discovery terciles for the same time-of-day slot
  - **VOL_TREND**: ATR / ATR 12 bars earlier: <= 0.83 CONTRACTING, >= 1.2 EXPANDING
  - **COMPRESSION**: trailing 12-bar log range minus its discovery time-of-day mean in the discovery bottom decile (the M3.4 VC01 definition)
  - **SEGMENT**: time-of-day segment of the event bar (tod.nse.v1)
  - **APPROACH**: oriented close-to-close move over the 6 bars before the event (units u), discovery terciles of real crossing events
  - **CANDLE**: oriented body of the event bar: STRONG >= 1.0u, AGAINST < 0
  - **CONSECUTIVE**: RUN3: at least 3 consecutive bars (ending at the event bar) closing in the crossing direction
  - **CROSSING_NUMBER**: FIRST crossing episode of the session or REPEATED
  - **EARLY_RANGE**: first-30-minute range in units u, discovery terciles (BEFORE_0945 if the event is earlier)
  - **OPPOSITE_VISITED**: the opposite previous-session level was traded earlier in the session
  - **CONFIRMATION**: crossing bar close: CLOSE / MARGINAL / WICK (other families: the family kind)

## 3. Event counts

| Family | All | Discovery | Confirmation | Holdout | Sessions | Confirmation type | Crossing number | Incomplete by horizon |
|---|---|---|---|---|---|---|---|---|
| PDH_UPWARD_CROSS | 3,028 | 1,536 | 598 | 894 | 1,081 | {"CLOSE": 1070, "MARGINAL": 684, "WICK": 1274} | {"FIRST": 1081, "REPEATED": 1947} | {"6": 227, "12": 455, "24": 910} |
| PDH_CLOSE_BREAKOUT | 1,659 | 850 | 325 | 484 | 950 | {"CLOSE": 1659} | {"FIRST": 624, "REPEATED": 1035} | {"6": 137, "12": 258, "24": 514} |
| PDH_FAILED_BREAKOUT | 771 | 390 | 156 | 225 | 506 | {"FAILED": 771} | {"FIRST": 279, "REPEATED": 492} | {"6": 52, "12": 125, "24": 234} |
| PDL_DOWNWARD_CROSS | 2,916 | 1,521 | 531 | 864 | 1,048 | {"CLOSE": 1211, "MARGINAL": 545, "WICK": 1160} | {"FIRST": 1048, "REPEATED": 1868} | {"6": 216, "12": 425, "24": 875} |
| PDL_CLOSE_BREAKDOWN | 1,682 | 851 | 324 | 507 | 950 | {"CLOSE": 1682} | {"FIRST": 630, "REPEATED": 1052} | {"6": 137, "12": 268, "24": 523} |
| PDL_FAILED_BREAKDOWN | 838 | 416 | 171 | 251 | 549 | {"FAILED": 838} | {"FIRST": 317, "REPEATED": 521} | {"6": 68, "12": 139, "24": 270} |

Eligible sessions: 2,694; placebo events (discovery): {"PDH_UPWARD_CROSS": 20693, "PDH_CLOSE_BREAKOUT": 11730, "PDH_FAILED_BREAKOUT": 5532, "PDL_DOWNWARD_CROSS": 28444, "PDL_CLOSE_BREAKDOWN": 16156, "PDL_FAILED_BREAKDOWN": 7738}.

## 4. Live volatility forecast evidence (M3.4 ATR model, frozen)

The live forecast uses the M3.4 ATR model unchanged (coefficients fitted on discovery sessions and verified identical to the published M3.4 run). Uncertainty bands come from discovery residual quantiles within the time-of-day ATR% tercile of the forecast bar; coverage below is measured out of sample.

| Window | beta (const, log ATR%, seasonal) | Holdout R2 vs seasonal | Holdout bias (log, forecast - realised) | Holdout MAE (log) | 80% band coverage ALL | LOW | NORMAL | HIGH | Abs move / range (median) |
|---|---|---|---|---|---|---|---|---|---|
| 15m | 0.2196, 0.8508, 0.7281 | 0.457 | 0.044 | 0.308 | 80.9% | 81.6% | 81.6% | 78.7% | 0.435 |
| 30m | 1.0313, 0.8336, 0.8508 | 0.459 | 0.061 | 0.311 | 80.9% | 81.4% | 82.3% | 79.0% | 0.420 |
| 60m | 2.4921, 0.8178, 1.1017 | 0.444 | 0.084 | 0.322 | 79.7% | 80.7% | 80.6% | 78.0% | 0.415 |
| REST | -1.0414, 0.7952, 0.4286 | 0.327 | 0.163 | 0.368 | 73.4% | 76.5% | 72.2% | 69.5% | 0.457 |

Regime classification check (holdout, 60-minute window): realised minus seasonal log range by level, and realised minus ATR-forecast log range by trend.

| Level | Holdout n | Realised - seasonal (log) |
|---|---|---|
| LOW | 4,036 | -0.474 |
| NORMAL | 10,563 | -0.136 |
| ELEVATED | 1,632 | 0.345 |
| UNUSUAL | 842 | -0.382 |

| Trend | Holdout n | Realised - ATR forecast (log) |
|---|---|---|
| CONTRACTING | 3,682 | -0.073 |
| STABLE | 10,328 | -0.084 |
| EXPANDING | 3,063 | -0.100 |

| Condition (M3.4) | Pre-holdout n | Pre-holdout mean residual (log) | Holdout n | Holdout mean residual (log) |
|---|---|---|---|---|
| COMPRESSION | 9,681 | -0.035 | 6,943 | -0.162 |
| LARGE_CANDLE | 1,343 | 0.073 | 670 | 0.030 |
| LEVEL_FIRST_TOUCH | 1,002 | -0.043 | 429 | -0.015 |

## 5. PDH events: path behaviour (all periods, 2015-2026)

### PDH_UPWARD_CROSS

| Horizon | n | Incomplete | Continuation | Reversal | Consolidation | Retest | Retest hold | Crossed back | Reached MID | Reached opposite | Ext +25% range | MFE / MAE med % | MFE / MAE med u | Gross mean % | Net mean % (after INR 60) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30m | 2,801 | 227 | 36.0% | 47.6% | 16.4% | 87.9% | 35.3% | 70.7% | 4.9% | 0.7% | 18.2% | 0.087 / 0.095 | 0.99 / 1.07 | -0.0041 | -0.6041 |
| 60m | 2,573 | 455 | 39.9% | 47.8% | 12.4% | 90.8% | 37.1% | 77.2% | 9.6% | 2.2% | 27.8% | 0.117 / 0.132 | 1.33 / 1.46 | -0.0068 | -0.6068 |
| 120m | 2,118 | 910 | 43.2% | 48.3% | 8.5% | 92.0% | 37.3% | 82.3% | 17.9% | 5.1% | 39.2% | 0.163 / 0.184 | 1.85 / 2.07 | -0.0195 | -0.6195 |

### PDH_CLOSE_BREAKOUT

| Horizon | n | Incomplete | Continuation | Reversal | Consolidation | Retest | Retest hold | Crossed back | Reached MID | Reached opposite | Ext +25% range | MFE / MAE med % | MFE / MAE med u | Gross mean % | Net mean % (after INR 60) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30m | 1,522 | 137 | 38.2% | 31.9% | 29.8% | 69.3% | 40.5% | 47.9% | 1.6% | 0.1% | 29.5% | 0.090 / 0.089 | 1.01 / 1.00 | 0.0018 | -0.5982 |
| 60m | 1,401 | 258 | 41.0% | 35.9% | 23.1% | 76.9% | 45.3% | 58.8% | 5.6% | 1.1% | 39.8% | 0.119 / 0.121 | 1.32 / 1.34 | 0.0029 | -0.5971 |
| 120m | 1,145 | 514 | 45.5% | 37.4% | 17.1% | 80.9% | 47.6% | 68.2% | 12.8% | 3.1% | 52.2% | 0.164 / 0.167 | 1.81 / 1.89 | -0.0009 | -0.6009 |

### PDH_FAILED_BREAKOUT

| Horizon | n | Incomplete | Continuation | Reversal | Consolidation | Retest | Retest hold | Crossed back | Reached MID | Reached opposite | Ext +25% range | MFE / MAE med % | MFE / MAE med u | Gross mean % | Net mean % (after INR 60) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30m | 719 | 52 | 36.9% | 40.1% | 23.1% | 83.4% | 49.4% | 57.9% | 6.3% | 0.6% | 8.1% | 0.101 / 0.087 | 1.10 / 1.00 | 0.0167 | -0.5833 |
| 60m | 646 | 125 | 40.1% | 41.3% | 18.6% | 88.4% | 52.8% | 68.0% | 13.0% | 2.5% | 14.7% | 0.138 / 0.123 | 1.62 / 1.41 | 0.0254 | -0.5746 |
| 120m | 537 | 234 | 40.8% | 43.8% | 15.5% | 91.6% | 55.7% | 77.7% | 22.9% | 5.6% | 26.4% | 0.199 / 0.161 | 2.22 / 1.78 | 0.0277 | -0.5723 |

## 6. PDL events: path behaviour (all periods, 2015-2026)

### PDL_DOWNWARD_CROSS

| Horizon | n | Incomplete | Continuation | Reversal | Consolidation | Retest | Retest hold | Crossed back | Reached MID | Reached opposite | Ext +25% range | MFE / MAE med % | MFE / MAE med u | Gross mean % | Net mean % (after INR 60) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30m | 2,700 | 216 | 36.9% | 49.1% | 14.0% | 86.4% | 34.3% | 71.1% | 5.0% | 0.6% | 30.2% | 0.118 / 0.114 | 1.27 / 1.21 | 0.0011 | -0.5989 |
| 60m | 2,491 | 425 | 40.5% | 48.3% | 11.3% | 88.8% | 35.4% | 77.3% | 9.9% | 1.5% | 40.6% | 0.162 / 0.158 | 1.76 / 1.71 | -0.0047 | -0.6047 |
| 120m | 2,041 | 875 | 42.8% | 49.6% | 7.6% | 90.4% | 35.5% | 81.7% | 18.8% | 3.8% | 50.2% | 0.214 / 0.215 | 2.26 / 2.30 | -0.0231 | -0.6231 |

### PDL_CLOSE_BREAKDOWN

| Horizon | n | Incomplete | Continuation | Reversal | Consolidation | Retest | Retest hold | Crossed back | Reached MID | Reached opposite | Ext +25% range | MFE / MAE med % | MFE / MAE med u | Gross mean % | Net mean % (after INR 60) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30m | 1,545 | 137 | 39.0% | 34.1% | 26.9% | 67.9% | 33.9% | 51.4% | 2.8% | 0.3% | 43.3% | 0.122 / 0.109 | 1.31 / 1.13 | -0.0020 | -0.6020 |
| 60m | 1,414 | 268 | 42.4% | 37.1% | 20.5% | 74.0% | 37.8% | 61.4% | 6.0% | 0.8% | 53.4% | 0.165 / 0.153 | 1.82 / 1.60 | -0.0084 | -0.6084 |
| 120m | 1,159 | 523 | 45.7% | 39.9% | 14.4% | 78.8% | 39.6% | 68.8% | 13.8% | 2.7% | 62.7% | 0.217 / 0.201 | 2.32 / 2.23 | -0.0191 | -0.6191 |

### PDL_FAILED_BREAKDOWN

| Horizon | n | Incomplete | Continuation | Reversal | Consolidation | Retest | Retest hold | Crossed back | Reached MID | Reached opposite | Ext +25% range | MFE / MAE med % | MFE / MAE med u | Gross mean % | Net mean % (after INR 60) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30m | 770 | 68 | 39.2% | 39.5% | 21.3% | 81.4% | 43.4% | 60.0% | 8.4% | 1.2% | 15.5% | 0.103 / 0.110 | 1.15 / 1.18 | 0.0136 | -0.5864 |
| 60m | 699 | 139 | 42.2% | 40.3% | 17.5% | 85.8% | 45.9% | 68.1% | 12.2% | 2.0% | 27.6% | 0.155 / 0.154 | 1.64 / 1.61 | 0.0095 | -0.5905 |
| 120m | 568 | 270 | 45.8% | 44.4% | 9.9% | 89.4% | 47.4% | 75.2% | 24.5% | 5.3% | 38.4% | 0.215 / 0.200 | 2.35 / 2.27 | 0.0333 | -0.5667 |

## 7. Placebo comparison

Observed versus the expectation for arbitrary levels at the same normalised distance, side, time of day, volatility regime, approach speed, crossing number and previous range (cells fitted on discovery placebo events).

| Family | Horizon | Metric | Period | n | Observed | Placebo expected | Difference |
|---|---|---|---|---|---|---|---|
| PDH_UPWARD_CROSS | 30m | CONTINUATION | DISCOVERY | 1,415 | 0.3675 | 0.3628 | 0.0047 |
| PDH_UPWARD_CROSS | 30m | CONTINUATION | HOLDOUT | 827 | 0.3579 | 0.3580 | -7.89e-05 |
| PDH_UPWARD_CROSS | 30m | REVERSAL | DISCOVERY | 1,415 | 0.4594 | 0.4645 | -0.0052 |
| PDH_UPWARD_CROSS | 30m | REVERSAL | HOLDOUT | 827 | 0.4933 | 0.4711 | 0.0223 |
| PDH_UPWARD_CROSS | 30m | NET_UNITS | DISCOVERY | 1,415 | -0.0216 | 0.0450 | -0.0666 |
| PDH_UPWARD_CROSS | 30m | NET_UNITS | HOLDOUT | 827 | -0.1766 | 0.0252 | -0.2018 |
| PDH_UPWARD_CROSS | 60m | CONTINUATION | DISCOVERY | 1,286 | 0.3950 | 0.4024 | -0.0074 |
| PDH_UPWARD_CROSS | 60m | CONTINUATION | HOLDOUT | 762 | 0.4081 | 0.4020 | 0.0061 |
| PDH_UPWARD_CROSS | 60m | REVERSAL | DISCOVERY | 1,286 | 0.4728 | 0.4772 | -0.0044 |
| PDH_UPWARD_CROSS | 60m | REVERSAL | HOLDOUT | 762 | 0.4856 | 0.4791 | 0.0065 |
| PDH_UPWARD_CROSS | 60m | NET_UNITS | DISCOVERY | 1,286 | -0.1538 | -0.0007 | -0.1532 |
| PDH_UPWARD_CROSS | 60m | NET_UNITS | HOLDOUT | 762 | -0.1441 | -0.0036 | -0.1405 |
| PDH_UPWARD_CROSS | 120m | CONTINUATION | DISCOVERY | 1,036 | 0.4112 | 0.4258 | -0.0146 |
| PDH_UPWARD_CROSS | 120m | CONTINUATION | HOLDOUT | 647 | 0.4389 | 0.4203 | 0.0186 |
| PDH_UPWARD_CROSS | 120m | REVERSAL | DISCOVERY | 1,036 | 0.5000 | 0.4891 | 0.0109 |
| PDH_UPWARD_CROSS | 120m | REVERSAL | HOLDOUT | 647 | 0.4807 | 0.4930 | -0.0123 |
| PDH_UPWARD_CROSS | 120m | NET_UNITS | DISCOVERY | 1,036 | -0.4168 | -0.0232 | -0.3936 |
| PDH_UPWARD_CROSS | 120m | NET_UNITS | HOLDOUT | 647 | -0.2606 | -0.0566 | -0.2040 |
| PDH_CLOSE_BREAKOUT | 30m | CONTINUATION | DISCOVERY | 780 | 0.3833 | 0.3784 | 0.0050 |
| PDH_CLOSE_BREAKOUT | 30m | CONTINUATION | HOLDOUT | 442 | 0.3846 | 0.3668 | 0.0178 |
| PDH_CLOSE_BREAKOUT | 30m | REVERSAL | DISCOVERY | 780 | 0.3090 | 0.3129 | -0.0040 |
| PDH_CLOSE_BREAKOUT | 30m | REVERSAL | HOLDOUT | 442 | 0.3258 | 0.3082 | 0.0176 |
| PDH_CLOSE_BREAKOUT | 30m | NET_UNITS | DISCOVERY | 780 | 0.0199 | 0.1069 | -0.0870 |
| PDH_CLOSE_BREAKOUT | 30m | NET_UNITS | HOLDOUT | 442 | 0.0125 | 0.0871 | -0.0746 |
| PDH_CLOSE_BREAKOUT | 60m | CONTINUATION | DISCOVERY | 708 | 0.3969 | 0.4162 | -0.0193 |
| PDH_CLOSE_BREAKOUT | 60m | CONTINUATION | HOLDOUT | 411 | 0.4258 | 0.4166 | 0.0092 |
| PDH_CLOSE_BREAKOUT | 60m | REVERSAL | DISCOVERY | 708 | 0.3672 | 0.3592 | 0.0080 |
| PDH_CLOSE_BREAKOUT | 60m | REVERSAL | HOLDOUT | 411 | 0.3577 | 0.3620 | -0.0043 |
| PDH_CLOSE_BREAKOUT | 60m | NET_UNITS | DISCOVERY | 708 | -0.0755 | 0.0360 | -0.1115 |
| PDH_CLOSE_BREAKOUT | 60m | NET_UNITS | HOLDOUT | 411 | 0.0341 | 0.0216 | 0.0125 |
| PDH_CLOSE_BREAKOUT | 120m | CONTINUATION | DISCOVERY | 572 | 0.4283 | 0.4392 | -0.0109 |
| PDH_CLOSE_BREAKOUT | 120m | CONTINUATION | HOLDOUT | 342 | 0.4678 | 0.4360 | 0.0319 |
| PDH_CLOSE_BREAKOUT | 120m | REVERSAL | DISCOVERY | 572 | 0.3759 | 0.3954 | -0.0195 |
| PDH_CLOSE_BREAKOUT | 120m | REVERSAL | HOLDOUT | 342 | 0.3830 | 0.4014 | -0.0184 |
| PDH_CLOSE_BREAKOUT | 120m | NET_UNITS | DISCOVERY | 572 | -0.2480 | -0.0179 | -0.2301 |
| PDH_CLOSE_BREAKOUT | 120m | NET_UNITS | HOLDOUT | 342 | 0.0201 | -0.0626 | 0.0828 |
| PDH_FAILED_BREAKOUT | 30m | CONTINUATION | DISCOVERY | 360 | 0.3361 | 0.3351 | 0.0010 |
| PDH_FAILED_BREAKOUT | 30m | CONTINUATION | HOLDOUT | 213 | 0.3897 | 0.3357 | 0.0540 |
| PDH_FAILED_BREAKOUT | 30m | REVERSAL | DISCOVERY | 360 | 0.4056 | 0.4111 | -0.0055 |
| PDH_FAILED_BREAKOUT | 30m | REVERSAL | HOLDOUT | 213 | 0.3944 | 0.3990 | -0.0046 |
| PDH_FAILED_BREAKOUT | 30m | NET_UNITS | DISCOVERY | 360 | 0.1284 | 0.0603 | 0.0680 |
| PDH_FAILED_BREAKOUT | 30m | NET_UNITS | HOLDOUT | 213 | 0.0135 | 0.0615 | -0.0480 |
| PDH_FAILED_BREAKOUT | 60m | CONTINUATION | DISCOVERY | 316 | 0.4241 | 0.3921 | 0.0319 |
| PDH_FAILED_BREAKOUT | 60m | CONTINUATION | HOLDOUT | 196 | 0.3776 | 0.3984 | -0.0208 |
| PDH_FAILED_BREAKOUT | 60m | REVERSAL | DISCOVERY | 316 | 0.4019 | 0.4169 | -0.0150 |
| PDH_FAILED_BREAKOUT | 60m | REVERSAL | HOLDOUT | 196 | 0.4286 | 0.4245 | 0.0041 |
| PDH_FAILED_BREAKOUT | 60m | NET_UNITS | DISCOVERY | 316 | 0.3586 | 0.1370 | 0.2216 |
| PDH_FAILED_BREAKOUT | 60m | NET_UNITS | HOLDOUT | 196 | 0.1171 | 0.1464 | -0.0294 |
| PDH_FAILED_BREAKOUT | 120m | CONTINUATION | DISCOVERY | 256 | 0.4297 | 0.4105 | 0.0192 |
| PDH_FAILED_BREAKOUT | 120m | CONTINUATION | HOLDOUT | 163 | 0.4172 | 0.4108 | 0.0064 |
| PDH_FAILED_BREAKOUT | 120m | REVERSAL | DISCOVERY | 256 | 0.4062 | 0.4396 | -0.0333 |
| PDH_FAILED_BREAKOUT | 120m | REVERSAL | HOLDOUT | 163 | 0.4417 | 0.4367 | 0.0050 |
| PDH_FAILED_BREAKOUT | 120m | NET_UNITS | DISCOVERY | 256 | 0.5744 | 0.2013 | 0.3731 |
| PDH_FAILED_BREAKOUT | 120m | NET_UNITS | HOLDOUT | 163 | 0.1181 | 0.2321 | -0.1140 |
| PDL_DOWNWARD_CROSS | 30m | CONTINUATION | DISCOVERY | 1,418 | 0.3724 | 0.3713 | 0.0010 |
| PDL_DOWNWARD_CROSS | 30m | CONTINUATION | HOLDOUT | 790 | 0.3519 | 0.3609 | -0.0090 |
| PDL_DOWNWARD_CROSS | 30m | REVERSAL | DISCOVERY | 1,418 | 0.4817 | 0.4696 | 0.0120 |
| PDL_DOWNWARD_CROSS | 30m | REVERSAL | HOLDOUT | 790 | 0.5089 | 0.4775 | 0.0313 |
| PDL_DOWNWARD_CROSS | 30m | NET_UNITS | DISCOVERY | 1,418 | 0.1482 | 0.1249 | 0.0233 |
| PDL_DOWNWARD_CROSS | 30m | NET_UNITS | HOLDOUT | 790 | -0.1771 | 0.0872 | -0.2643 |
| PDL_DOWNWARD_CROSS | 60m | CONTINUATION | DISCOVERY | 1,287 | 0.3970 | 0.4089 | -0.0119 |
| PDL_DOWNWARD_CROSS | 60m | CONTINUATION | HOLDOUT | 744 | 0.4019 | 0.4026 | -0.0007 |
| PDL_DOWNWARD_CROSS | 60m | REVERSAL | DISCOVERY | 1,287 | 0.4957 | 0.4698 | 0.0259 |
| PDL_DOWNWARD_CROSS | 60m | REVERSAL | HOLDOUT | 744 | 0.4798 | 0.4713 | 0.0085 |
| PDL_DOWNWARD_CROSS | 60m | NET_UNITS | DISCOVERY | 1,287 | 0.0178 | 0.1471 | -0.1294 |
| PDL_DOWNWARD_CROSS | 60m | NET_UNITS | HOLDOUT | 744 | -0.1539 | 0.1192 | -0.2731 |
| PDL_DOWNWARD_CROSS | 120m | CONTINUATION | DISCOVERY | 1,055 | 0.4095 | 0.4475 | -0.0380 |
| PDL_DOWNWARD_CROSS | 120m | CONTINUATION | HOLDOUT | 623 | 0.4478 | 0.4465 | 0.0013 |
| PDL_DOWNWARD_CROSS | 120m | REVERSAL | DISCOVERY | 1,055 | 0.5147 | 0.4609 | 0.0538 |
| PDL_DOWNWARD_CROSS | 120m | REVERSAL | HOLDOUT | 623 | 0.4719 | 0.4590 | 0.0129 |
| PDL_DOWNWARD_CROSS | 120m | NET_UNITS | DISCOVERY | 1,055 | -0.1866 | 0.2582 | -0.4448 |
| PDL_DOWNWARD_CROSS | 120m | NET_UNITS | HOLDOUT | 623 | 0.0046 | 0.2378 | -0.2332 |
| PDL_CLOSE_BREAKDOWN | 30m | CONTINUATION | DISCOVERY | 781 | 0.3918 | 0.3800 | 0.0118 |
| PDL_CLOSE_BREAKDOWN | 30m | CONTINUATION | HOLDOUT | 463 | 0.3844 | 0.3783 | 0.0061 |
| PDL_CLOSE_BREAKDOWN | 30m | REVERSAL | DISCOVERY | 781 | 0.3278 | 0.3321 | -0.0043 |
| PDL_CLOSE_BREAKDOWN | 30m | REVERSAL | HOLDOUT | 463 | 0.3369 | 0.3325 | 0.0045 |
| PDL_CLOSE_BREAKDOWN | 30m | NET_UNITS | DISCOVERY | 781 | 0.1397 | 0.1239 | 0.0158 |
| PDL_CLOSE_BREAKDOWN | 30m | NET_UNITS | HOLDOUT | 463 | -0.0384 | 0.0916 | -0.1301 |
| PDL_CLOSE_BREAKDOWN | 60m | CONTINUATION | DISCOVERY | 706 | 0.4150 | 0.4063 | 0.0087 |
| PDL_CLOSE_BREAKDOWN | 60m | CONTINUATION | HOLDOUT | 431 | 0.4339 | 0.4137 | 0.0202 |
| PDL_CLOSE_BREAKDOWN | 60m | REVERSAL | DISCOVERY | 706 | 0.3810 | 0.3653 | 0.0157 |
| PDL_CLOSE_BREAKDOWN | 60m | REVERSAL | HOLDOUT | 431 | 0.3387 | 0.3536 | -0.0149 |
| PDL_CLOSE_BREAKDOWN | 60m | NET_UNITS | DISCOVERY | 706 | -0.0092 | 0.1046 | -0.1139 |
| PDL_CLOSE_BREAKDOWN | 60m | NET_UNITS | HOLDOUT | 431 | 0.0059 | 0.0930 | -0.0870 |
| PDL_CLOSE_BREAKDOWN | 120m | CONTINUATION | DISCOVERY | 575 | 0.4365 | 0.4553 | -0.0188 |
| PDL_CLOSE_BREAKDOWN | 120m | CONTINUATION | HOLDOUT | 362 | 0.4917 | 0.4607 | 0.0310 |
| PDL_CLOSE_BREAKDOWN | 120m | REVERSAL | DISCOVERY | 575 | 0.4174 | 0.3764 | 0.0410 |
| PDL_CLOSE_BREAKDOWN | 120m | REVERSAL | HOLDOUT | 362 | 0.3564 | 0.3712 | -0.0149 |
| PDL_CLOSE_BREAKDOWN | 120m | NET_UNITS | DISCOVERY | 575 | -0.1422 | 0.2523 | -0.3945 |
| PDL_CLOSE_BREAKDOWN | 120m | NET_UNITS | HOLDOUT | 362 | 0.2596 | 0.2237 | 0.0360 |
| PDL_FAILED_BREAKDOWN | 30m | CONTINUATION | DISCOVERY | 385 | 0.3766 | 0.3531 | 0.0235 |
| PDL_FAILED_BREAKDOWN | 30m | CONTINUATION | HOLDOUT | 224 | 0.3839 | 0.3463 | 0.0376 |
| PDL_FAILED_BREAKDOWN | 30m | REVERSAL | DISCOVERY | 385 | 0.3896 | 0.4163 | -0.0266 |
| PDL_FAILED_BREAKDOWN | 30m | REVERSAL | HOLDOUT | 224 | 0.4241 | 0.4236 | 0.0005 |
| PDL_FAILED_BREAKDOWN | 30m | NET_UNITS | DISCOVERY | 385 | 0.0373 | -0.0947 | 0.1320 |
| PDL_FAILED_BREAKDOWN | 30m | NET_UNITS | HOLDOUT | 224 | 0.0919 | -0.0674 | 0.1593 |
| PDL_FAILED_BREAKDOWN | 60m | CONTINUATION | DISCOVERY | 349 | 0.4269 | 0.3870 | 0.0399 |
| PDL_FAILED_BREAKDOWN | 60m | CONTINUATION | HOLDOUT | 204 | 0.4118 | 0.3736 | 0.0381 |
| PDL_FAILED_BREAKDOWN | 60m | REVERSAL | DISCOVERY | 349 | 0.3897 | 0.4380 | -0.0483 |
| PDL_FAILED_BREAKDOWN | 60m | REVERSAL | HOLDOUT | 204 | 0.4167 | 0.4420 | -0.0254 |
| PDL_FAILED_BREAKDOWN | 60m | NET_UNITS | DISCOVERY | 349 | 0.0916 | -0.1119 | 0.2035 |
| PDL_FAILED_BREAKDOWN | 60m | NET_UNITS | HOLDOUT | 204 | -0.0027 | -0.1021 | 0.0994 |
| PDL_FAILED_BREAKDOWN | 120m | CONTINUATION | DISCOVERY | 286 | 0.4685 | 0.3996 | 0.0689 |
| PDL_FAILED_BREAKDOWN | 120m | CONTINUATION | HOLDOUT | 167 | 0.4311 | 0.3798 | 0.0513 |
| PDL_FAILED_BREAKDOWN | 120m | REVERSAL | DISCOVERY | 286 | 0.4266 | 0.4793 | -0.0527 |
| PDL_FAILED_BREAKDOWN | 120m | REVERSAL | HOLDOUT | 167 | 0.4850 | 0.4888 | -0.0038 |
| PDL_FAILED_BREAKDOWN | 120m | NET_UNITS | DISCOVERY | 286 | 0.3150 | -0.2672 | 0.5822 |
| PDL_FAILED_BREAKDOWN | 120m | NET_UNITS | HOLDOUT | 167 | -0.1136 | -0.4113 | 0.2977 |

## 8. PDH versus PDL

| Kind | Horizon | Metric | PDH n | PDH observed | PDH placebo-adj. | PDL n | PDL observed | PDL placebo-adj. |
|---|---|---|---|---|---|---|---|---|
| CROSS | 30m | CONTINUATION | 2,801 | 0.3599 | 0.0014 | 2,700 | 0.3693 | 0.0031 |
| CROSS | 30m | REVERSAL | 2,801 | 0.4759 | 0.0073 | 2,700 | 0.4911 | 0.0184 |
| CROSS | 30m | RETEST | 2,801 | 0.8790 | -0.0139 | 2,700 | 0.8637 | -0.0127 |
| CROSS | 30m | NET_UNITS | 2,801 | -0.0825 | -0.1114 | 2,700 | 0.0335 | -0.0687 |
| CROSS | 30m | EXCURSION_UNITS | 2,801 | -0.2169 | -0.1992 | 2,700 | 0.1853 | -0.0694 |
| CROSS | 60m | CONTINUATION | 2,573 | 0.3988 | -0.0018 | 2,491 | 0.4047 | -0.0027 |
| CROSS | 60m | REVERSAL | 2,573 | 0.4777 | -0.0026 | 2,491 | 0.4825 | 0.0137 |
| CROSS | 60m | RETEST | 2,573 | 0.9079 | -0.0077 | 2,491 | 0.8876 | -0.0156 |
| CROSS | 60m | NET_UNITS | 2,573 | -0.1457 | -0.1405 | 2,491 | -0.0019 | -0.1273 |
| CROSS | 60m | EXCURSION_UNITS | 2,573 | -0.3829 | -0.2776 | 2,491 | 0.1662 | -0.1866 |
| CROSS | 120m | CONTINUATION | 2,118 | 0.4325 | 0.0102 | 2,041 | 0.4277 | -0.0194 |
| CROSS | 120m | REVERSAL | 2,118 | 0.4830 | -0.0083 | 2,041 | 0.4958 | 0.0362 |
| CROSS | 120m | RETEST | 2,118 | 0.9202 | -0.0159 | 2,041 | 0.9040 | -0.0128 |
| CROSS | 120m | NET_UNITS | 2,118 | -0.2914 | -0.2501 | 2,041 | -0.0947 | -0.3353 |
| CROSS | 120m | EXCURSION_UNITS | 2,118 | -0.6402 | -0.4090 | 2,041 | 0.0007 | -0.4681 |
| CLOSE_BREAK | 30m | CONTINUATION | 1,522 | 0.3824 | 0.0095 | 1,545 | 0.3903 | 0.0106 |
| CLOSE_BREAK | 30m | REVERSAL | 1,522 | 0.3193 | 0.0074 | 1,545 | 0.3411 | 0.0085 |
| CLOSE_BREAK | 30m | RETEST | 1,522 | 0.6932 | 0.0104 | 1,545 | 0.6790 | -0.0106 |
| CLOSE_BREAK | 30m | NET_UNITS | 1,522 | 0.0062 | -0.0886 | 1,545 | 0.0234 | -0.0849 |
| CLOSE_BREAK | 30m | EXCURSION_UNITS | 1,522 | -0.0940 | -0.1540 | 1,545 | 0.2333 | -0.0740 |
| CLOSE_BREAK | 60m | CONTINUATION | 1,401 | 0.4097 | -0.0050 | 1,414 | 0.4243 | 0.0129 |
| CLOSE_BREAK | 60m | REVERSAL | 1,401 | 0.3590 | -0.0020 | 1,414 | 0.3706 | 0.0116 |
| CLOSE_BREAK | 60m | RETEST | 1,401 | 0.7695 | 0.0141 | 1,414 | 0.7397 | -0.0187 |
| CLOSE_BREAK | 60m | NET_UNITS | 1,401 | -0.0217 | -0.0581 | 1,414 | 0.0078 | -0.0902 |
| CLOSE_BREAK | 60m | EXCURSION_UNITS | 1,401 | -0.2304 | -0.2133 | 1,414 | 0.2364 | -0.1395 |
| CLOSE_BREAK | 120m | CONTINUATION | 1,145 | 0.4550 | 0.0175 | 1,159 | 0.4573 | 0.0011 |
| CLOSE_BREAK | 120m | REVERSAL | 1,145 | 0.3738 | -0.0222 | 1,159 | 0.3986 | 0.0229 |
| CLOSE_BREAK | 120m | RETEST | 1,145 | 0.8087 | -0.0064 | 1,159 | 0.7877 | -0.0130 |
| CLOSE_BREAK | 120m | NET_UNITS | 1,145 | -0.0795 | -0.0622 | 1,159 | -0.0148 | -0.2401 |
| CLOSE_BREAK | 120m | EXCURSION_UNITS | 1,145 | -0.3962 | -0.1999 | 1,159 | 0.1146 | -0.3285 |
| FAILED | 30m | CONTINUATION | 719 | 0.3686 | 0.0368 | 770 | 0.3922 | 0.0415 |
| FAILED | 30m | REVERSAL | 719 | 0.4006 | -0.0038 | 770 | 0.3948 | -0.0214 |
| FAILED | 30m | RETEST | 719 | 0.8345 | 0.0008 | 770 | 0.8143 | -0.0126 |
| FAILED | 30m | NET_UNITS | 719 | 0.1137 | 0.0740 | 770 | 0.0973 | 0.1688 |
| FAILED | 30m | EXCURSION_UNITS | 719 | 0.3067 | 0.1551 | 770 | 0.0747 | 0.2252 |
| FAILED | 60m | CONTINUATION | 646 | 0.4009 | 0.0098 | 699 | 0.4220 | 0.0407 |
| FAILED | 60m | REVERSAL | 646 | 0.4133 | -0.0082 | 699 | 0.4034 | -0.0356 |
| FAILED | 60m | RETEST | 646 | 0.8839 | 0.0044 | 699 | 0.8584 | -0.0119 |
| FAILED | 60m | NET_UNITS | 646 | 0.2276 | 0.1159 | 699 | 0.0371 | 0.1421 |
| FAILED | 60m | EXCURSION_UNITS | 646 | 0.5092 | 0.2233 | 699 | 0.0152 | 0.2565 |
| FAILED | 120m | CONTINUATION | 537 | 0.4078 | 0.0030 | 568 | 0.4577 | 0.0626 |
| FAILED | 120m | REVERSAL | 537 | 0.4376 | -0.0078 | 568 | 0.4437 | -0.0359 |
| FAILED | 120m | RETEST | 537 | 0.9162 | 0.0083 | 568 | 0.8944 | -0.0219 |
| FAILED | 120m | NET_UNITS | 537 | 0.2811 | 0.1224 | 568 | 0.2070 | 0.5270 |
| FAILED | 120m | EXCURSION_UNITS | 537 | 0.7357 | 0.3188 | 568 | 0.2254 | 0.6733 |

## 9. Hypothesis results: post-crossing behaviour (domain P)

### VALIDATED

(none)

### PROMISING

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) |
|---|---|---|---|---|---|---|---|---|---|---|
| PF30 | PDL failed breakdown: 120m MFE minus MAE over the horizon versus placebo | positive | PROMISING | 0.6318 | 0.6666 | 0.7490 | 167 | 0.022 | 0.457 | n/a |
| PX03 | PDH upward cross: 30m retest frequency versus placebo | negative | PROMISING | -0.0147 | -0.0025 | -0.0201 | 827 | 0.042 | 0.457 | n/a |
| PX04 | PDH upward cross: 30m favourable net move at the horizon versus placebo | negative | PROMISING | -0.0666 | -0.0912 | -0.2018 | 827 | 0.040 | 0.457 | n/a |
| PX05 | PDH upward cross: 30m MFE minus MAE over the horizon versus placebo | negative | PROMISING | -0.1036 | -0.3111 | -0.2870 | 827 | 0.007 | 0.457 | n/a |
| PX10 | PDH upward cross: 60m MFE minus MAE over the horizon versus placebo | negative | PROMISING | -0.1970 | -0.4148 | -0.3192 | 762 | 0.035 | 0.457 | n/a |
| PX13 | PDH upward cross: 120m retest frequency versus placebo | negative | PROMISING | -0.0183 | -0.0048 | -0.0195 | 647 | 0.040 | 0.457 | n/a |
| PX15 | PDH upward cross: 120m MFE minus MAE over the horizon versus placebo | negative | PROMISING | -0.3923 | -0.3503 | -0.4754 | 647 | 0.033 | 0.457 | n/a |
| PX28 | PDL downward cross: 120m retest frequency versus placebo | negative | PROMISING | -0.0097 | -0.0086 | -0.0206 | 623 | 0.042 | 0.457 | n/a |
| PX30 | PDL downward cross: 120m MFE minus MAE over the horizon versus placebo | negative | PROMISING | -0.4989 | -0.0934 | -0.6341 | 623 | 0.012 | 0.457 | n/a |

### EXPLORATORY

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) |
|---|---|---|---|---|---|---|---|---|---|---|
| PF01 | PDH failed breakout: 30m continuation frequency versus placebo | positive | EXPLORATORY | 0.0010 | 0.1001 | 0.0540 | 213 | 0.067 | 0.457 | n/a |
| PF02 | PDH failed breakout: 30m reversal frequency versus placebo | negative | EXPLORATORY | -0.0055 | 0.0014 | -0.0046 | 213 | 0.448 | 0.824 | n/a |
| PF03 | PDH failed breakout: 30m retest frequency versus placebo | negative | EXPLORATORY | -0.0102 | 0.0620 | -0.0226 | 213 | 0.204 | 0.694 | n/a |
| PF05 | PDH failed breakout: 30m MFE minus MAE over the horizon versus placebo | positive | EXPLORATORY | 0.1196 | 0.4590 | 0.0069 | 213 | 0.482 | 0.824 | n/a |
| PF08 | PDH failed breakout: 60m retest frequency versus placebo | negative | EXPLORATORY | -0.0058 | 0.0521 | -0.0117 | 196 | 0.327 | 0.778 | n/a |
| PF10 | PDH failed breakout: 60m MFE minus MAE over the horizon versus placebo | positive | EXPLORATORY | 0.2335 | 0.4236 | 0.0699 | 196 | 0.377 | 0.795 | n/a |
| PF11 | PDH failed breakout: 120m continuation frequency versus placebo | positive | EXPLORATORY | 0.0192 | -0.0366 | 0.0064 | 163 | 0.444 | 0.824 | n/a |
| PF15 | PDH failed breakout: 120m MFE minus MAE over the horizon versus placebo | positive | EXPLORATORY | 0.3947 | 0.4385 | 0.1129 | 163 | 0.371 | 0.795 | n/a |
| PF16 | PDL failed breakdown: 30m continuation frequency versus placebo | positive | EXPLORATORY | 0.0235 | 0.0899 | 0.0376 | 224 | 0.109 | 0.537 | n/a |
| PF18 | PDL failed breakdown: 30m retest frequency versus placebo | negative | EXPLORATORY | -0.0198 | -0.0095 | -0.0023 | 224 | 0.463 | 0.824 | n/a |
| PF19 | PDL failed breakdown: 30m favourable net move at the horizon versus placebo | positive | EXPLORATORY | 0.1320 | 0.2700 | 0.1593 | 224 | 0.141 | 0.594 | n/a |
| PF20 | PDL failed breakdown: 30m MFE minus MAE over the horizon versus placebo | positive | EXPLORATORY | 0.1466 | 0.3604 | 0.2632 | 224 | 0.070 | 0.457 | n/a |
| PF21 | PDL failed breakdown: 60m continuation frequency versus placebo | positive | EXPLORATORY | 0.0399 | 0.0462 | 0.0381 | 204 | 0.149 | 0.607 | n/a |
| PF22 | PDL failed breakdown: 60m reversal frequency versus placebo | negative | EXPLORATORY | -0.0483 | -0.0193 | -0.0254 | 204 | 0.258 | 0.754 | n/a |
| PF23 | PDL failed breakdown: 60m retest frequency versus placebo | negative | EXPLORATORY | -0.0173 | -0.0152 | -0.0004 | 204 | 0.494 | 0.824 | n/a |
| PF24 | PDL failed breakdown: 60m favourable net move at the horizon versus placebo | positive | EXPLORATORY | 0.2035 | 0.0552 | 0.0994 | 204 | 0.322 | 0.778 | n/a |
| PF25 | PDL failed breakdown: 60m MFE minus MAE over the horizon versus placebo | positive | EXPLORATORY | 0.2557 | 0.1959 | 0.3010 | 204 | 0.093 | 0.490 | n/a |
| PF26 | PDL failed breakdown: 120m continuation frequency versus placebo | positive | EXPLORATORY | 0.0689 | 0.0631 | 0.0513 | 167 | 0.128 | 0.594 | n/a |
| PF27 | PDL failed breakdown: 120m reversal frequency versus placebo | negative | EXPLORATORY | -0.0527 | -0.0408 | -0.0038 | 167 | 0.468 | 0.824 | n/a |
| PF28 | PDL failed breakdown: 120m retest frequency versus placebo | negative | EXPLORATORY | -0.0250 | -0.0342 | -0.0080 | 167 | 0.364 | 0.795 | n/a |
| PF29 | PDL failed breakdown: 120m favourable net move at the horizon versus placebo | positive | EXPLORATORY | 0.5822 | 0.7229 | 0.2977 | 167 | 0.194 | 0.678 | n/a |
| PX24 | PDL downward cross: 60m favourable net move at the horizon versus placebo | negative | EXPLORATORY | -0.1294 | 0.1142 | -0.2731 | 744 | 0.050 | 0.457 | n/a |
| PX25 | PDL downward cross: 60m MFE minus MAE over the horizon versus placebo | negative | EXPLORATORY | -0.1296 | 0.1760 | -0.5094 | 744 | 0.002 | 0.240 | n/a |

### INSUFFICIENT_DATA

(none)

### REJECTED

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) |
|---|---|---|---|---|---|---|---|---|---|---|
| PF04 | PDH failed breakout: 30m favourable net move at the horizon versus placebo | positive | REJECTED | 0.0680 | 0.2667 | -0.0480 | 213 | 0.635 | 0.831 | n/a |
| PF06 | PDH failed breakout: 60m continuation frequency versus placebo | positive | REJECTED | 0.0319 | 0.0022 | -0.0208 | 196 | 0.704 | 0.846 | n/a |
| PF07 | PDH failed breakout: 60m reversal frequency versus placebo | negative | REJECTED | -0.0150 | -0.0101 | 0.0041 | 196 | 0.540 | 0.824 | n/a |
| PF09 | PDH failed breakout: 60m favourable net move at the horizon versus placebo | positive | REJECTED | 0.2216 | 0.0790 | -0.0294 | 196 | 0.557 | 0.827 | n/a |
| PF12 | PDH failed breakout: 120m reversal frequency versus placebo | negative | REJECTED | -0.0333 | 0.0297 | 0.0050 | 163 | 0.542 | 0.824 | n/a |
| PF13 | PDH failed breakout: 120m retest frequency versus placebo | positive | REJECTED | 0.0058 | 0.0428 | -0.0127 | 163 | 0.689 | 0.838 | n/a |
| PF14 | PDH failed breakout: 120m favourable net move at the horizon versus placebo | positive | REJECTED | 0.3731 | -0.0950 | -0.1140 | 163 | 0.645 | 0.831 | n/a |
| PF17 | PDL failed breakdown: 30m reversal frequency versus placebo | negative | REJECTED | -0.0266 | -0.0392 | 0.0005 | 224 | 0.507 | 0.824 | n/a |
| PK01 | PDH close-confirmed breakout: 30m continuation frequency versus placebo | positive | REJECTED | 0.0050 | 0.0091 | 0.0178 | 442 | 0.231 | 0.720 | n/a |
| PK02 | PDH close-confirmed breakout: 30m reversal frequency versus placebo | negative | REJECTED | -0.0040 | 0.0218 | 0.0176 | 442 | 0.755 | 0.870 | n/a |
| PK03 | PDH close-confirmed breakout: 30m retest frequency versus placebo | positive | REJECTED | 0.0039 | 0.0329 | 0.0065 | 442 | 0.387 | 0.795 | n/a |
| PK04 | PDH close-confirmed breakout: 30m favourable net move at the horizon versus placebo | negative | REJECTED | -0.0870 | -0.1134 | -0.0746 | 442 | 0.243 | 0.723 | n/a |
| PK05 | PDH close-confirmed breakout: 30m MFE minus MAE over the horizon versus placebo | negative | REJECTED | -0.1077 | -0.2804 | -0.1499 | 442 | 0.097 | 0.498 | n/a |
| PK06 | PDH close-confirmed breakout: 60m continuation frequency versus placebo | negative | REJECTED | -0.0193 | 0.0101 | 0.0092 | 411 | 0.630 | 0.831 | n/a |
| PK07 | PDH close-confirmed breakout: 60m reversal frequency versus placebo | positive | REJECTED | 0.0080 | -0.0240 | -0.0043 | 411 | 0.567 | 0.827 | n/a |
| PK08 | PDH close-confirmed breakout: 60m retest frequency versus placebo | positive | REJECTED | 0.0114 | 0.0437 | -0.0016 | 411 | 0.528 | 0.824 | n/a |
| PK09 | PDH close-confirmed breakout: 60m favourable net move at the horizon versus placebo | negative | REJECTED | -0.1115 | -0.0273 | 0.0125 | 411 | 0.532 | 0.824 | n/a |
| PK10 | PDH close-confirmed breakout: 60m MFE minus MAE over the horizon versus placebo | negative | REJECTED | -0.1889 | -0.3576 | -0.1562 | 411 | 0.191 | 0.678 | n/a |
| PK11 | PDH close-confirmed breakout: 120m continuation frequency versus placebo | negative | REJECTED | -0.0109 | 0.0668 | 0.0319 | 342 | 0.834 | 0.910 | n/a |
| PK12 | PDH close-confirmed breakout: 120m reversal frequency versus placebo | negative | REJECTED | -0.0195 | -0.0343 | -0.0184 | 342 | 0.286 | 0.778 | n/a |
| PK13 | PDH close-confirmed breakout: 120m retest frequency versus placebo | negative | REJECTED | -0.0117 | 0.0061 | -0.0059 | 342 | 0.394 | 0.795 | n/a |
| PK14 | PDH close-confirmed breakout: 120m favourable net move at the horizon versus placebo | negative | REJECTED | -0.2301 | 0.1386 | 0.0828 | 342 | 0.636 | 0.831 | n/a |
| PK15 | PDH close-confirmed breakout: 120m MFE minus MAE over the horizon versus placebo | negative | REJECTED | -0.2359 | -0.2354 | -0.1159 | 342 | 0.332 | 0.778 | n/a |
| PK16 | PDL close-confirmed breakdown: 30m continuation frequency versus placebo | positive | REJECTED | 0.0118 | 0.0145 | 0.0061 | 463 | 0.395 | 0.795 | n/a |
| PK17 | PDL close-confirmed breakdown: 30m reversal frequency versus placebo | negative | REJECTED | -0.0043 | 0.0480 | 0.0045 | 463 | 0.578 | 0.831 | n/a |
| PK18 | PDL close-confirmed breakdown: 30m retest frequency versus placebo | negative | REJECTED | -0.0248 | 0.0173 | -0.0048 | 463 | 0.413 | 0.814 | n/a |
| PK19 | PDL close-confirmed breakdown: 30m favourable net move at the horizon versus placebo | positive | REJECTED | 0.0158 | -0.2769 | -0.1301 | 463 | 0.868 | 0.919 | n/a |
| PK20 | PDL close-confirmed breakdown: 30m MFE minus MAE over the horizon versus placebo | positive | REJECTED | 0.0109 | -0.2189 | -0.1229 | 463 | 0.800 | 0.894 | n/a |
| PK21 | PDL close-confirmed breakdown: 60m continuation frequency versus placebo | positive | REJECTED | 0.0087 | 0.0122 | 0.0202 | 431 | 0.231 | 0.720 | n/a |
| PK22 | PDL close-confirmed breakdown: 60m reversal frequency versus placebo | positive | REJECTED | 0.0157 | 0.0423 | -0.0149 | 431 | 0.727 | 0.859 | n/a |
| PK23 | PDL close-confirmed breakdown: 60m retest frequency versus placebo | negative | REJECTED | -0.0209 | 0.0072 | -0.0319 | 431 | 0.064 | 0.457 | n/a |
| PK24 | PDL close-confirmed breakdown: 60m favourable net move at the horizon versus placebo | negative | REJECTED | -0.1139 | -0.0350 | -0.0870 | 431 | 0.304 | 0.778 | n/a |
| PK25 | PDL close-confirmed breakdown: 60m MFE minus MAE over the horizon versus placebo | negative | REJECTED | -0.1160 | -0.0827 | -0.2145 | 431 | 0.134 | 0.594 | n/a |
| PK26 | PDL close-confirmed breakdown: 120m continuation frequency versus placebo | negative | REJECTED | -0.0188 | 0.0036 | 0.0310 | 362 | 0.852 | 0.917 | n/a |
| PK27 | PDL close-confirmed breakdown: 120m reversal frequency versus placebo | positive | REJECTED | 0.0410 | 0.0377 | -0.0149 | 362 | 0.684 | 0.838 | n/a |
| PK28 | PDL close-confirmed breakdown: 120m retest frequency versus placebo | negative | REJECTED | -0.0091 | 0.0121 | -0.0344 | 362 | 0.051 | 0.457 | n/a |
| PK29 | PDL close-confirmed breakdown: 120m favourable net move at the horizon versus placebo | negative | REJECTED | -0.3945 | -0.2905 | 0.0360 | 362 | 0.549 | 0.826 | n/a |
| PK30 | PDL close-confirmed breakdown: 120m MFE minus MAE over the horizon versus placebo | negative | REJECTED | -0.4339 | -0.3362 | -0.1565 | 362 | 0.310 | 0.778 | n/a |
| PS01 | PDH versus PDL crossing: placebo-adjusted 30m continuation frequency | positive | REJECTED | 0.0036 | -0.0334 | 0.0090 | 1,617 | 0.371 | 0.795 | n/a |
| PS02 | PDH versus PDL crossing: placebo-adjusted 60m continuation frequency | positive | REJECTED | 0.0045 | -0.0189 | 0.0068 | 1,506 | 0.415 | 0.814 | n/a |
| PS03 | PDH versus PDL crossing: placebo-adjusted 120m continuation frequency | positive | REJECTED | 0.0234 | 0.0577 | 0.0173 | 1,270 | 0.328 | 0.778 | n/a |
| PS04 | PDH versus PDL crossing: placebo-adjusted 30m favourable net move at the horizon | negative | REJECTED | -0.0898 | -0.0716 | 0.0625 | 1,617 | 0.651 | 0.831 | n/a |
| PS05 | PDH versus PDL crossing: placebo-adjusted 60m favourable net move at the horizon | negative | REJECTED | -0.0238 | -0.2235 | 0.1326 | 1,506 | 0.718 | 0.856 | n/a |
| PS06 | PDH versus PDL crossing: placebo-adjusted 120m favourable net move at the horizon | positive | REJECTED | 0.0512 | 0.2153 | 0.0292 | 1,270 | 0.467 | 0.824 | n/a |
| PS07 | PDH versus PDL close-confirmed breakout: placebo-adjusted 30m continuation frequency | negative | REJECTED | -0.0068 | -0.0054 | 0.0117 | 905 | 0.638 | 0.831 | n/a |
| PS08 | PDH versus PDL close-confirmed breakout: placebo-adjusted 60m continuation frequency | negative | REJECTED | -0.0280 | -0.0020 | -0.0110 | 842 | 0.386 | 0.795 | n/a |
| PS09 | PDH versus PDL close-confirmed breakout: placebo-adjusted 120m continuation frequency | positive | REJECTED | 0.0079 | 0.0632 | 0.0009 | 704 | 0.492 | 0.824 | n/a |
| PS10 | PDH versus PDL close-confirmed breakout: placebo-adjusted 30m favourable net move at the horizon | negative | REJECTED | -0.1028 | 0.1634 | 0.0555 | 905 | 0.639 | 0.831 | n/a |
| PS11 | PDH versus PDL close-confirmed breakout: placebo-adjusted 60m favourable net move at the horizon | positive | REJECTED | 0.0024 | 0.0077 | 0.0995 | 842 | 0.327 | 0.778 | n/a |
| PS12 | PDH versus PDL close-confirmed breakout: placebo-adjusted 120m favourable net move at the horizon | positive | REJECTED | 0.1644 | 0.4291 | 0.0468 | 704 | 0.449 | 0.824 | n/a |
| PS13 | PDH versus PDL failed breakout: placebo-adjusted 30m continuation frequency | negative | REJECTED | -0.0225 | 0.0101 | 0.0164 | 437 | 0.639 | 0.831 | n/a |
| PS14 | PDH versus PDL failed breakout: placebo-adjusted 60m continuation frequency | negative | REJECTED | -0.0079 | -0.0440 | -0.0590 | 400 | 0.137 | 0.594 | n/a |
| PS15 | PDH versus PDL failed breakout: placebo-adjusted 120m continuation frequency | negative | REJECTED | -0.0497 | -0.0997 | -0.0449 | 330 | 0.241 | 0.723 | n/a |
| PS16 | PDH versus PDL failed breakout: placebo-adjusted 30m favourable net move at the horizon | negative | REJECTED | -0.0640 | -0.0032 | -0.2073 | 437 | 0.138 | 0.594 | n/a |
| PS17 | PDH versus PDL failed breakout: placebo-adjusted 60m favourable net move at the horizon | positive | REJECTED | 0.0181 | 0.0238 | -0.1287 | 400 | 0.670 | 0.838 | n/a |
| PS18 | PDH versus PDL failed breakout: placebo-adjusted 120m favourable net move at the horizon | negative | REJECTED | -0.2090 | -0.8179 | -0.4117 | 330 | 0.184 | 0.678 | n/a |
| PT01 | PDH upward cross: 30m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0021 | -0.0044 | -0.0017 | 589 | 0.600 | 0.831 | -0.6017 |
| PT02 | PDH upward cross: 60m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0089 | -0.0145 | -0.0011 | 451 | 0.540 | 0.824 | -0.6011 |
| PT03 | PDH upward cross: 120m favourable return after costs | AGAINST the condition (reversal/fade) | REJECTED | 0.0124 | 0.0138 | -0.0265 | 322 | 0.967 | 0.995 | -0.6265 |
| PT04 | PDH close-confirmed breakout: 30m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0056 | 0.0035 | 0.0060 | 407 | 0.230 | 0.720 | -0.5940 |
| PT05 | PDH close-confirmed breakout: 60m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0153 | -0.0022 | 0.0092 | 346 | 0.223 | 0.720 | -0.5908 |
| PT06 | PDH close-confirmed breakout: 120m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0098 | 0.0109 | 0.0289 | 255 | 0.084 | 0.462 | -0.5711 |
| PT07 | PDH failed breakout: 30m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0192 | 0.0258 | -0.0034 | 196 | 0.691 | 0.838 | -0.6034 |
| PT08 | PDH failed breakout: 60m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0252 | 0.0266 | 0.0082 | 162 | 0.760 | 0.870 | -0.5918 |
| PT09 | PDH failed breakout: 120m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0350 | 0.0096 | -0.0017 | 126 | 0.789 | 0.888 | -0.6017 |
| PT10 | PDL downward cross: 30m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0116 | -0.0060 | -0.0083 | 571 | 0.888 | 0.927 | -0.6083 |
| PT11 | PDL downward cross: 60m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0070 | 0.0073 | 0.0017 | 448 | 0.481 | 0.824 | -0.5983 |
| PT12 | PDL downward cross: 120m favourable return after costs | AGAINST the condition (reversal/fade) | REJECTED | 0.0085 | -0.0037 | -0.0158 | 326 | 0.985 | 0.996 | -0.6158 |
| PT13 | PDL close-confirmed breakdown: 30m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0085 | -0.0283 | -0.0010 | 412 | 0.539 | 0.824 | -0.6010 |
| PT14 | PDL close-confirmed breakdown: 60m favourable return after costs | AGAINST the condition (reversal/fade) | REJECTED | 0.0107 | 0.0116 | -0.0039 | 340 | 0.822 | 0.904 | -0.6039 |
| PT15 | PDL close-confirmed breakdown: 120m favourable return after costs | AGAINST the condition (reversal/fade) | REJECTED | 0.0226 | 0.0389 | -0.0190 | 265 | 0.987 | 0.996 | -0.6190 |
| PT16 | PDL failed breakdown: 30m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0082 | 0.0321 | -0.0003 | 204 | 0.960 | 0.995 | -0.6003 |
| PT17 | PDL failed breakdown: 60m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0040 | 0.0061 | -0.0067 | 169 | 0.859 | 0.917 | -0.6066 |
| PT18 | PDL failed breakdown: 120m favourable return after costs | WITH the condition's direction (continuation) | REJECTED | 0.0272 | 0.0262 | 0.0098 | 129 | 0.638 | 0.831 | -0.5902 |
| PX01 | PDH upward cross: 30m continuation frequency versus placebo | positive | REJECTED | 0.0047 | -0.0046 | -7.89e-05 | 827 | 0.502 | 0.824 | n/a |
| PX02 | PDH upward cross: 30m reversal frequency versus placebo | negative | REJECTED | -0.0052 | 0.0166 | 0.0223 | 827 | 0.855 | 0.917 | n/a |
| PX06 | PDH upward cross: 60m continuation frequency versus placebo | negative | REJECTED | -0.0074 | 0.0007 | 0.0061 | 762 | 0.607 | 0.831 | n/a |
| PX07 | PDH upward cross: 60m reversal frequency versus placebo | negative | REJECTED | -0.0044 | -0.0111 | 0.0065 | 762 | 0.606 | 0.831 | n/a |
| PX08 | PDH upward cross: 60m retest frequency versus placebo | negative | REJECTED | -0.0094 | 0.0080 | -0.0157 | 762 | 0.080 | 0.457 | n/a |
| PX09 | PDH upward cross: 60m favourable net move at the horizon versus placebo | negative | REJECTED | -0.1532 | -0.1093 | -0.1405 | 762 | 0.174 | 0.678 | n/a |
| PX11 | PDH upward cross: 120m continuation frequency versus placebo | negative | REJECTED | -0.0146 | 0.0568 | 0.0186 | 647 | 0.743 | 0.865 | n/a |
| PX12 | PDH upward cross: 120m reversal frequency versus placebo | positive | REJECTED | 0.0109 | -0.0484 | -0.0123 | 647 | 0.665 | 0.838 | n/a |
| PX14 | PDH upward cross: 120m favourable net move at the horizon versus placebo | negative | REJECTED | -0.3936 | 0.0230 | -0.2040 | 647 | 0.182 | 0.678 | n/a |
| PX16 | PDL downward cross: 30m continuation frequency versus placebo | positive | REJECTED | 0.0010 | 0.0288 | -0.0090 | 790 | 0.682 | 0.838 | n/a |
| PX17 | PDL downward cross: 30m reversal frequency versus placebo | positive | REJECTED | 0.0120 | 0.0162 | 0.0313 | 790 | 0.071 | 0.457 | n/a |
| PX18 | PDL downward cross: 30m retest frequency versus placebo | negative | REJECTED | -0.0159 | -0.0124 | -0.0071 | 790 | 0.270 | 0.773 | n/a |
| PX19 | PDL downward cross: 30m favourable net move at the horizon versus placebo | positive | REJECTED | 0.0233 | -0.0196 | -0.2643 | 790 | 0.995 | 0.996 | n/a |
| PX20 | PDL downward cross: 30m MFE minus MAE over the horizon versus placebo | positive | REJECTED | 0.0206 | 0.0684 | -0.3169 | 790 | 0.996 | 0.996 | n/a |
| PX21 | PDL downward cross: 60m continuation frequency versus placebo | negative | REJECTED | -0.0119 | 0.0196 | -0.0007 | 744 | 0.488 | 0.824 | n/a |
| PX22 | PDL downward cross: 60m reversal frequency versus placebo | positive | REJECTED | 0.0259 | -0.0122 | 0.0085 | 744 | 0.363 | 0.795 | n/a |
| PX23 | PDL downward cross: 60m retest frequency versus placebo | negative | REJECTED | -0.0154 | -0.0141 | -0.0168 | 744 | 0.065 | 0.457 | n/a |
| PX26 | PDL downward cross: 120m continuation frequency versus placebo | negative | REJECTED | -0.0380 | -0.0009 | 0.0013 | 623 | 0.519 | 0.824 | n/a |
| PX27 | PDL downward cross: 120m reversal frequency versus placebo | positive | REJECTED | 0.0538 | 0.0251 | 0.0129 | 623 | 0.331 | 0.778 | n/a |
| PX29 | PDL downward cross: 120m favourable net move at the horizon versus placebo | negative | REJECTED | -0.4448 | -0.1923 | -0.2332 | 623 | 0.188 | 0.678 | n/a |

## 10. Conditional scenarios (domain Q) and the S9 screen

S9 screen (discovery only): 7,484 cells tested, 2,810 below the minimum n, 1 passed the |z| / lift screen, 1 promoted (top-k); the screening log keeps 203 entries with |z| >= 2.

| ID | Hypothesis | Tested direction | Status | Disc. effect | Conf. effect | Holdout effect | Holdout n | Holdout p | BH q | Net/trade (holdout) |
|---|---|---|---|---|---|---|---|---|---|---|
| AUTO-S9-01 | PDL downward cross given GAP=AGAINST and SEGMENT=MORNING: 60m favourable net move at the horizon versus placebo | negative | INSUFFICIENT_DATA | -0.9267 | -0.6813 | -1.3601 | 34 | 0.015 | 0.457 | n/a |
| Q01 | PDH crossed after a narrow previous session: 60m continuation frequency versus placebo | positive | EXPLORATORY | 0.0124 | -0.0069 | 0.0160 | 192 | 0.358 | 0.795 | n/a |
| Q02 | PDH crossed after a narrow previous session: 60m favourable net move at the horizon versus placebo | negative | EXPLORATORY | -0.1402 | -0.1108 | -0.4054 | 192 | 0.075 | 0.457 | n/a |
| Q03 | PDH crossed during high volatility: 60m continuation frequency versus placebo | negative | PROMISING | -0.0269 | -0.0063 | -0.0856 | 169 | 0.019 | 0.457 | n/a |
| Q04 | PDH crossed during high volatility: 60m favourable net move at the horizon versus placebo | negative | EXPLORATORY | -0.1705 | -0.1810 | -0.5240 | 169 | 0.079 | 0.457 | n/a |
| Q05 | PDH crossed after opening below PDH: 60m continuation frequency versus placebo | positive | REJECTED | 0.0139 | 0.0047 | 0.0151 | 469 | 0.291 | 0.778 | n/a |
| Q06 | PDH crossed after opening below PDH: 60m favourable net move at the horizon versus placebo | positive | REJECTED | 0.0201 | 0.0220 | -0.0288 | 469 | 0.562 | 0.827 | n/a |
| Q07 | PDH crossed after compression: 60m continuation frequency versus placebo | positive | INSUFFICIENT_DATA | 0.0959 | 0.0673 | -0.0502 | 73 | 0.771 | 0.875 | n/a |
| Q08 | PDH crossed after compression: 60m favourable net move at the horizon versus placebo | positive | INSUFFICIENT_DATA | 0.1438 | -0.2107 | -0.3054 | 73 | 0.812 | 0.900 | n/a |
| Q09 | PDH crossed after a wide first 30 minutes: 60m continuation frequency versus placebo | positive | REJECTED | 0.0154 | 0.0098 | -0.0431 | 260 | 0.884 | 0.927 | n/a |
| Q10 | PDH crossed after a wide first 30 minutes: 60m favourable net move at the horizon versus placebo | negative | EXPLORATORY | -0.2804 | -0.1628 | -0.4789 | 260 | 0.052 | 0.457 | n/a |
| Q11 | PDL crossed after an upward gap: 60m continuation frequency versus placebo | negative | INSUFFICIENT_DATA | -0.0579 | -0.0233 | -0.0972 | 97 | 0.070 | 0.457 | n/a |
| Q12 | PDL crossed after an upward gap: 60m favourable net move at the horizon versus placebo | negative | INSUFFICIENT_DATA | -0.1338 | 0.1669 | -0.8516 | 97 | 0.030 | 0.457 | n/a |
| Q13 | PDL crossed during volatility expansion: 60m continuation frequency versus placebo | positive | REJECTED | 0.0501 | 0.0144 | 0.0203 | 301 | 0.291 | 0.778 | n/a |
| Q14 | PDL crossed during volatility expansion: 60m favourable net move at the horizon versus placebo | positive | REJECTED | 0.2703 | 0.3081 | -0.1924 | 301 | 0.744 | 0.865 | n/a |
| Q15 | Failed PDH breakout after repeated tests: 60m continuation frequency versus placebo | positive | INSUFFICIENT_DATA | 0.0636 | 0.0001 | -0.0151 | 125 | 0.627 | 0.831 | n/a |
| Q16 | Failed PDH breakout after repeated tests: 60m favourable net move at the horizon versus placebo | positive | INSUFFICIENT_DATA | 0.3685 | 0.0909 | 0.0192 | 125 | 0.465 | 0.824 | n/a |

## 11. Stability (placebo-adjusted, 60 minutes)

- PDH_UPWARD_CROSS CONTINUATION: 2015: 0.000802 (n=219); 2016: -0.073 (n=208); 2017: 0.059 (n=245); 2018: -0.006 (n=233); 2019: -0.021 (n=251); 2020: -0.027 (n=252); 2021: 0.027 (n=265); 2022: -0.040 (n=182); 2023: 0.093 (n=234); 2024: -0.037 (n=258); 2025: 0.003 (n=209); 2026: -0.183 (n=17)
- PDH_UPWARD_CROSS NET_UNITS: 2015: -0.007 (n=219); 2016: -0.392 (n=208); 2017: 0.011 (n=245); 2018: -0.295 (n=233); 2019: -0.168 (n=251); 2020: -0.049 (n=252); 2021: -0.029 (n=265); 2022: -0.361 (n=182); 2023: 0.200 (n=234); 2024: -0.286 (n=258); 2025: -0.171 (n=209); 2026: -1.290 (n=17)
- PDH_CLOSE_BREAKOUT CONTINUATION: 2015: -0.020 (n=129); 2016: -0.054 (n=114); 2017: 0.034 (n=128); 2018: -0.022 (n=127); 2019: -0.008 (n=140); 2020: -0.083 (n=137); 2021: 0.067 (n=144); 2022: -0.028 (n=98); 2023: 0.106 (n=131); 2024: -0.086 (n=135); 2025: 0.038 (n=114); 2026: -0.198 (n=4)
- PDH_CLOSE_BREAKOUT NET_UNITS: 2015: -0.018 (n=129); 2016: -0.571 (n=114); 2017: 0.163 (n=128); 2018: -0.127 (n=127); 2019: 0.033 (n=140); 2020: -0.346 (n=137); 2021: 0.213 (n=144); 2022: -0.218 (n=98); 2023: 0.373 (n=131); 2024: -0.474 (n=135); 2025: 0.292 (n=114); 2026: -0.839 (n=4)
- PDH_FAILED_BREAKOUT CONTINUATION: 2015: -0.034 (n=54); 2016: 0.098 (n=53); 2017: 0.021 (n=59); 2018: 0.072 (n=62); 2019: -0.010 (n=57); 2020: 0.102 (n=62); 2021: -0.053 (n=70); 2022: 0.047 (n=49); 2023: -0.103 (n=60); 2024: 0.014 (n=66); 2025: -0.048 (n=53); 2026: 0.776 (n=1)
- PDH_FAILED_BREAKOUT NET_UNITS: 2015: 0.250 (n=54); 2016: 0.989 (n=53); 2017: -0.343 (n=59); 2018: 0.143 (n=62); 2019: -0.023 (n=57); 2020: 0.621 (n=62); 2021: -0.347 (n=70); 2022: 0.580 (n=49); 2023: -0.457 (n=60); 2024: 0.420 (n=66); 2025: -0.462 (n=53); 2026: 3.229 (n=1)
- PDL_DOWNWARD_CROSS CONTINUATION: 2015: -0.008 (n=220); 2016: -0.030 (n=258); 2017: -0.058 (n=219); 2018: 0.040 (n=237); 2019: -0.002 (n=266); 2020: -0.043 (n=163); 2021: 0.048 (n=210); 2022: -0.003 (n=222); 2023: 0.012 (n=181); 2024: -0.040 (n=251); 2025: 0.023 (n=243); 2026: 0.289 (n=21)
- PDL_DOWNWARD_CROSS NET_UNITS: 2015: -0.106 (n=220); 2016: -0.232 (n=258); 2017: -0.322 (n=219); 2018: -0.079 (n=237); 2019: 0.021 (n=266); 2020: 0.330 (n=163); 2021: 0.182 (n=210); 2022: -0.335 (n=222); 2023: 0.024 (n=181); 2024: -0.783 (n=251); 2025: -0.002 (n=243); 2026: 1.188 (n=21)
- PDL_CLOSE_BREAKDOWN CONTINUATION: 2015: -0.000801 (n=121); 2016: 0.025 (n=128); 2017: -0.052 (n=119); 2018: 0.071 (n=137); 2019: -0.004 (n=144); 2020: -0.019 (n=104); 2021: 0.054 (n=129); 2022: -0.013 (n=127); 2023: -0.000101 (n=109); 2024: -0.061 (n=136); 2025: 0.104 (n=145); 2026: 0.137 (n=15)
- PDL_CLOSE_BREAKDOWN NET_UNITS: 2015: -0.033 (n=121); 2016: 0.026 (n=128); 2017: -0.179 (n=119); 2018: -0.194 (n=137); 2019: -0.221 (n=144); 2020: 0.293 (n=104); 2021: 0.122 (n=129); 2022: -0.391 (n=127); 2023: -0.006 (n=109); 2024: -0.766 (n=136); 2025: 0.339 (n=145); 2026: 0.784 (n=15)
- PDL_FAILED_BREAKDOWN CONTINUATION: 2015: 0.016 (n=60); 2016: 0.095 (n=54); 2017: -0.018 (n=58); 2018: -0.005 (n=73); 2019: 0.060 (n=74); 2020: 0.122 (n=55); 2021: 0.036 (n=63); 2022: 0.004 (n=72); 2023: 0.099 (n=45); 2024: 0.118 (n=71); 2025: -0.012 (n=65); 2026: -0.216 (n=9)
- PDL_FAILED_BREAKDOWN NET_UNITS: 2015: 0.087 (n=60); 2016: -0.126 (n=54); 2017: 0.814 (n=58); 2018: 0.011 (n=73); 2019: 0.147 (n=74); 2020: 0.381 (n=55); 2021: -0.437 (n=63); 2022: 0.209 (n=72); 2023: 0.119 (n=45); 2024: 0.541 (n=71); 2025: -0.084 (n=65); 2026: -0.523 (n=9)

## 12. Frequency calibration on the holdout

CONSISTENT when the pre-holdout frequency lies inside the holdout Wilson 95% interval (holdout n >= 30); frequencies are not presented as calibrated probabilities.

| Family | Horizon | Quantity | n pre-holdout | n holdout | Pre-holdout freq | Holdout freq | Holdout 95% CI | Status |
|---|---|---|---|---|---|---|---|---|
| PDH_UPWARD_CROSS | 30m | CONTINUATION | 1,974 | 827 | 36.1% | 35.8% | 32.6%-39.1% | CONSISTENT |
| PDH_UPWARD_CROSS | 30m | REVERSAL | 1,974 | 827 | 46.9% | 49.3% | 45.9%-52.7% | CONSISTENT |
| PDH_UPWARD_CROSS | 30m | RETEST | 1,974 | 827 | 88.1% | 87.3% | 84.9%-89.4% | CONSISTENT |
| PDH_UPWARD_CROSS | 30m | CROSSED_BACK | 1,974 | 827 | 70.4% | 71.2% | 68.0%-74.2% | CONSISTENT |
| PDH_UPWARD_CROSS | 60m | CONTINUATION | 1,811 | 762 | 39.5% | 40.8% | 37.4%-44.3% | CONSISTENT |
| PDH_UPWARD_CROSS | 60m | REVERSAL | 1,811 | 762 | 47.4% | 48.6% | 45.0%-52.1% | CONSISTENT |
| PDH_UPWARD_CROSS | 60m | RETEST | 1,811 | 762 | 91.1% | 90.0% | 87.7%-92.0% | CONSISTENT |
| PDH_UPWARD_CROSS | 60m | CROSSED_BACK | 1,811 | 762 | 77.3% | 77.2% | 74.1%-80.0% | CONSISTENT |
| PDH_UPWARD_CROSS | 120m | CONTINUATION | 1,471 | 647 | 43.0% | 43.9% | 40.1%-47.7% | CONSISTENT |
| PDH_UPWARD_CROSS | 120m | REVERSAL | 1,471 | 647 | 48.4% | 48.1% | 44.2%-51.9% | CONSISTENT |
| PDH_UPWARD_CROSS | 120m | RETEST | 1,471 | 647 | 92.3% | 91.5% | 89.1%-93.4% | CONSISTENT |
| PDH_UPWARD_CROSS | 120m | CROSSED_BACK | 1,471 | 647 | 82.2% | 82.5% | 79.4%-85.3% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 30m | CONTINUATION | 1,080 | 442 | 38.1% | 38.5% | 34.0%-43.1% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 30m | REVERSAL | 1,080 | 442 | 31.7% | 32.6% | 28.4%-37.1% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 30m | RETEST | 1,080 | 442 | 69.4% | 69.2% | 64.8%-73.4% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 30m | CROSSED_BACK | 1,080 | 442 | 47.7% | 48.4% | 43.8%-53.1% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 60m | CONTINUATION | 990 | 411 | 40.3% | 42.6% | 37.9%-47.4% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 60m | REVERSAL | 990 | 411 | 36.0% | 35.8% | 31.3%-40.5% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 60m | RETEST | 990 | 411 | 77.5% | 75.7% | 71.3%-79.6% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 60m | CROSSED_BACK | 990 | 411 | 59.1% | 58.2% | 53.3%-62.8% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 120m | CONTINUATION | 803 | 342 | 45.0% | 46.8% | 41.6%-52.1% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 120m | REVERSAL | 803 | 342 | 37.0% | 38.3% | 33.3%-43.6% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 120m | RETEST | 803 | 342 | 80.9% | 80.7% | 76.2%-84.5% | CONSISTENT |
| PDH_CLOSE_BREAKOUT | 120m | CROSSED_BACK | 803 | 342 | 68.5% | 67.5% | 62.4%-72.3% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 30m | CONTINUATION | 506 | 213 | 36.0% | 39.0% | 32.7%-45.7% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 30m | REVERSAL | 506 | 213 | 40.3% | 39.4% | 33.1%-46.1% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 30m | RETEST | 506 | 213 | 84.4% | 81.2% | 75.4%-85.9% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 30m | CROSSED_BACK | 506 | 213 | 57.3% | 59.2% | 52.4%-65.5% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 60m | CONTINUATION | 450 | 196 | 41.1% | 37.8% | 31.3%-44.7% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 60m | REVERSAL | 450 | 196 | 40.7% | 42.9% | 36.1%-49.9% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 60m | RETEST | 450 | 196 | 89.1% | 86.7% | 81.3%-90.8% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 60m | CROSSED_BACK | 450 | 196 | 67.6% | 68.9% | 62.1%-74.9% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 120m | CONTINUATION | 374 | 163 | 40.4% | 41.7% | 34.4%-49.4% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 120m | REVERSAL | 374 | 163 | 43.6% | 44.2% | 36.8%-51.8% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 120m | RETEST | 374 | 163 | 92.5% | 89.6% | 83.9%-93.4% | CONSISTENT |
| PDH_FAILED_BREAKOUT | 120m | CROSSED_BACK | 374 | 163 | 77.3% | 78.5% | 71.6%-84.1% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 30m | CONTINUATION | 1,910 | 790 | 37.6% | 35.2% | 31.9%-38.6% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 30m | REVERSAL | 1,910 | 790 | 48.4% | 50.9% | 47.4%-54.4% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 30m | RETEST | 1,910 | 790 | 86.3% | 86.6% | 84.0%-88.8% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 30m | CROSSED_BACK | 1,910 | 790 | 71.4% | 70.5% | 67.2%-73.6% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 60m | CONTINUATION | 1,747 | 744 | 40.6% | 40.2% | 36.7%-43.8% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 60m | REVERSAL | 1,747 | 744 | 48.4% | 48.0% | 44.4%-51.6% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 60m | RETEST | 1,747 | 744 | 89.0% | 88.3% | 85.8%-90.4% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 60m | CROSSED_BACK | 1,747 | 744 | 77.7% | 76.3% | 73.2%-79.3% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 120m | CONTINUATION | 1,418 | 623 | 41.9% | 44.8% | 40.9%-48.7% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 120m | REVERSAL | 1,418 | 623 | 50.6% | 47.2% | 43.3%-51.1% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 120m | RETEST | 1,418 | 623 | 90.9% | 89.2% | 86.6%-91.4% | CONSISTENT |
| PDL_DOWNWARD_CROSS | 120m | CROSSED_BACK | 1,418 | 623 | 82.8% | 79.3% | 75.9%-82.3% | INCONSISTENT |
| PDL_CLOSE_BREAKDOWN | 30m | CONTINUATION | 1,082 | 463 | 39.3% | 38.4% | 34.1%-43.0% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 30m | REVERSAL | 1,082 | 463 | 34.3% | 33.7% | 29.5%-38.1% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 30m | RETEST | 1,082 | 463 | 67.7% | 68.3% | 63.9%-72.3% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 30m | CROSSED_BACK | 1,082 | 463 | 51.8% | 50.5% | 46.0%-55.1% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 60m | CONTINUATION | 983 | 431 | 42.0% | 43.4% | 38.8%-48.1% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 60m | REVERSAL | 983 | 431 | 38.5% | 33.9% | 29.6%-38.5% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 60m | RETEST | 983 | 431 | 74.7% | 72.4% | 68.0%-76.4% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 60m | CROSSED_BACK | 983 | 431 | 62.2% | 59.6% | 54.9%-64.2% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 120m | CONTINUATION | 797 | 362 | 44.2% | 49.2% | 44.1%-54.3% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 120m | REVERSAL | 797 | 362 | 41.8% | 35.6% | 30.9%-40.7% | INCONSISTENT |
| PDL_CLOSE_BREAKDOWN | 120m | RETEST | 797 | 362 | 80.1% | 76.0% | 71.3%-80.1% | CONSISTENT |
| PDL_CLOSE_BREAKDOWN | 120m | CROSSED_BACK | 797 | 362 | 70.8% | 64.4% | 59.3%-69.1% | INCONSISTENT |
| PDL_FAILED_BREAKDOWN | 30m | CONTINUATION | 546 | 224 | 39.6% | 38.4% | 32.3%-44.9% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 30m | REVERSAL | 546 | 224 | 38.3% | 42.4% | 36.1%-49.0% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 30m | RETEST | 546 | 224 | 81.0% | 82.6% | 77.1%-87.0% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 30m | CROSSED_BACK | 546 | 224 | 59.5% | 61.2% | 54.6%-67.3% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 60m | CONTINUATION | 495 | 204 | 42.6% | 41.2% | 34.6%-48.0% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 60m | REVERSAL | 495 | 204 | 39.8% | 41.7% | 35.1%-48.5% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 60m | RETEST | 495 | 204 | 85.5% | 86.8% | 81.4%-90.7% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 60m | CROSSED_BACK | 495 | 204 | 67.3% | 70.1% | 63.5%-76.0% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 120m | CONTINUATION | 401 | 167 | 46.9% | 43.1% | 35.8%-50.7% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 120m | REVERSAL | 401 | 167 | 42.6% | 48.5% | 41.0%-56.0% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 120m | RETEST | 401 | 167 | 88.8% | 91.0% | 85.7%-94.5% | CONSISTENT |
| PDL_FAILED_BREAKDOWN | 120m | CROSSED_BACK | 401 | 167 | 74.8% | 76.0% | 69.0%-81.9% | CONSISTENT |

## 13. Live service historical replay (parity)

- Sessions replayed bar by bar: 30 (last holdout sessions, source HISTORICAL_REPLAY, temporary store).
- Events: live 146 vs research 146; mismatching sessions 0; condition mismatches 0.
- Forecast parity (60m log forecast, live vs research ATR model): max |difference| 8.15e-11 over 1890 bars.
- Replay store counts: {"forecast_records": 8340, "forecast_outcomes": 8340, "event_records": 146, "event_forecasts": 438, "event_outcomes": 438}.
- Replay performance (illustrative, in-sample holdout replay, not forward validation): {"window": {"15m": {"n": 2160, "coverage_80": 0.8393518518518519, "coverage_50": 0.5254629629629629, "mean_error_log": -0.05673883291220563}, "30m": {"n": 2070, "coverage_80": 0.8497584541062801, "coverage_50": 0.5434782608695652, "mean_error_log": -0.0703864334118675}, "60m": {"n": 1890, "coverage_80": 0.855026455026455, "coverage_50": 0.5671957671957671, "mean_error_log": -0.08984374301208321}, "REST": {"n": 2220, "coverage_80": 0.6927927927927928, "coverage_50": 0.4099099099099099, "mean_error_log": -0.3261318548455576}}, "regime_level": {"ELEVATED": {"n": 267, "coverage_80": 0.6591760299625468, "coverage_50": 0.37453183520599254, "mean_error_log": -0.049118708964212374}, "LOW": {"n": 3145, "coverage_80": 0.8171701112877583, "coverage_50": 0.5179650238473767, "mean_error_log": -0.16815124065166978}, "NORMAL": {"n": 3960, "coverage_80": 0.8063131313131313, "coverage_50": 0.515404040404

## 14. Limitations

- M3.5 reuses the M3.3 chronological split; the holdout has now been examined by M3.2-M3.5 families. No parameter was tuned on it, but only genuinely new (forward) data is an independent test; forward validation is deferred.
- Crossing events use 5-minute OHLC bars: the order of high and low inside a bar is unknown, so a bar that both crosses and closes back is labelled WICK; no tick data, order book or volume (volume is zero) exists.
- Placebo levels are placed at fixed normalised distances from the open on DISCOVERY sessions; levels further than 20u or beyond the open on the far side fall back to the nearest distance bin.
- Historical conditional frequencies are descriptive; they are not presented as calibrated probabilities unless the holdout calibration check supports them, and they are never trading signals.
- Costs are the approved underlying-index research assumption (INR 10,000 order), not options costs.
