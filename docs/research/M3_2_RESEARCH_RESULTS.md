# M3.2 Genuine Historical Research Results

Generated 2026-12-21T18:18:19+00:00 by `scripts/run_m3_2_genuine_research.py`.

**Result basis: UNDERLYING_INDEX_RESEARCH.** Outcomes are measured on NIFTY 50 index candles with the owner-approved cost model applied to a notional index position. They are not option prices, spreads, fills or realised NIFTY options strategy returns and do not establish executable options profitability.

## Run

- Research run: `R-67f9cff13bcf` (published: True; duplicate of: None)
- Dataset: `NIFTY50_5M_HISTORICAL_CSV:v0001`; file SHA-256 `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362`
- Clean candles: 203,175; sessions: 2,709 (2015-01-09 to 2026-01-21)
- Configuration fingerprint: `44286354bb65551afed48ce66b7a8d1a3c02b03ed71513d3726a9a769dd48d97`
- Results hash: `ef631001105de2f603c8be8cf19ba1f0fd99347436cd25d95f8f59b8c0286f3a`; reproducibility re-run hash: `ef631001105de2f603c8be8cf19ba1f0fd99347436cd25d95f8f59b8c0286f3a` (match: True)
- Versions: pipeline evidence_pipeline.v2, outcomes outcomes.v2, validation validation.v1, regime regime.v1, time of day tod.nse.v1, cost model owner-approved-costs.2026-12-21.v1
- Cells evaluated (multiple-testing m): 1,069; Bonferroni alpha/m = 4.68e-05
- Status counts: {'REJECTED': 557, 'EXPLORATORY': 512}

## Cost model

- Order value per trade: INR 10,000 — owner-approved risk_settings.max_exposure = INR 10,000 (risk profile risk-048a296946848830); read-only, used as the entry order value per trade
- Slippage 0.1% per side; transaction cost per order max(INR 20, 0.01% of order value); entry and exit charged separately
- Round-trip cost at a flat exit: 0.6% of entry value (descriptive comparison: 0.22% at INR 200,000, where the INR 20 minimum no longer binds — not an approved value)

## Validation status by pattern family

| Pattern | Version | Events | VALIDATED | REJECTED | EXPLORATORY |
|---|---|---|---|---|---|
| trend_continuation | 1 | 15,066 | 0 | 78 | 43 |
| trend_reversal | 1 | 9,588 | 0 | 76 | 44 |
| swing_breakout | 1 | 11,933 | 0 | 27 | 22 |
| swing_breakdown | 1 | 10,954 | 0 | 24 | 25 |
| range_expansion | 1 | 9,692 | 0 | 66 | 52 |
| range_contraction | 1 | 9,763 | 0 | 70 | 52 |
| volatility_shift_high | 1 | 3,902 | 0 | 37 | 77 |
| momentum_ignition | 1 | 18,242 | 0 | 71 | 47 |
| pullback_recovery | 1 | 7,262 | 0 | 50 | 70 |
| opening_segment_continuation | 1 | 2,706 | 0 | 28 | 80 |
| nifty_index_decision_v1.momentum_setup | 1 | 28,720 | 0 | 30 | 0 |

## Unconditional results (all regimes, all sessions)

Net = after the approved costs. IS = first 70% of sessions, OOS = last 30%. p = one-sided exact sign test on OOS net returns.

| Pattern | Dir | H | n | Status | IS n / net mean | OOS n / net mean | IS gross | OOS gross | S/F/N | p (OOS) |
|---|---|---|---|---|---|---|---|---|---|---|
| trend_continuation | LONG | 6 | 6,483 | REJECTED | 4521 / -0.6029 | 1962 / -0.6048 | -0.0029 | -0.0048 | 2666/2788/1029 | 1.000000 |
| trend_continuation | LONG | 12 | 5,212 | REJECTED | 3653 / -0.6030 | 1559 / -0.6071 | -0.0030 | -0.0071 | 2484/2520/208 | 1.000000 |
| trend_continuation | SHORT | 6 | 6,153 | REJECTED | 4321 / -0.5962 | 1832 / -0.6007 | 0.0038 | -0.0007 | 2732/2608/813 | 1.000000 |
| trend_continuation | SHORT | 12 | 4,922 | REJECTED | 3472 / -0.5914 | 1450 / -0.5996 | 0.0086 | 0.0004 | 2448/2324/150 | 1.000000 |
| trend_reversal | LONG | 6 | 4,427 | REJECTED | 3101 / -0.6083 | 1326 / -0.6047 | -0.0083 | -0.0047 | 1821/1944/662 | 1.000000 |
| trend_reversal | LONG | 12 | 4,010 | REJECTED | 2811 / -0.6108 | 1199 / -0.6063 | -0.0109 | -0.0063 | 1892/1978/140 | 1.000000 |
| trend_reversal | SHORT | 6 | 4,409 | REJECTED | 3094 / -0.5992 | 1315 / -0.6007 | 0.0008 | -0.0007 | 1925/1890/594 | 1.000000 |
| trend_reversal | SHORT | 12 | 3,934 | REJECTED | 2773 / -0.5951 | 1161 / -0.5986 | 0.0049 | 0.0014 | 1927/1884/123 | 1.000000 |
| swing_breakout | LONG | 6 | 8,851 | REJECTED | 6227 / -0.5977 | 2624 / -0.6052 | 0.0023 | -0.0052 | 3710/3820/1321 | 1.000000 |
| swing_breakout | LONG | 12 | 6,663 | REJECTED | 4704 / -0.6053 | 1959 / -0.6072 | -0.0053 | -0.0072 | 3091/3302/270 | 1.000000 |
| swing_breakdown | SHORT | 6 | 8,229 | REJECTED | 5813 / -0.5948 | 2416 / -0.5980 | 0.0052 | 0.0020 | 3760/3687/782 | 1.000000 |
| swing_breakdown | SHORT | 12 | 6,143 | REJECTED | 4328 / -0.5971 | 1815 / -0.5900 | 0.0029 | 0.0100 | 3037/2966/140 | 1.000000 |
| range_expansion | LONG | 6 | 3,888 | REJECTED | 2833 / -0.5831 | 1055 / -0.6007 | 0.0169 | -0.0007 | 1860/1724/304 | 1.000000 |
| range_expansion | LONG | 12 | 3,257 | REJECTED | 2370 / -0.5897 | 887 / -0.5927 | 0.0103 | 0.0074 | 1662/1550/45 | 1.000000 |
| range_expansion | SHORT | 6 | 4,397 | REJECTED | 3178 / -0.5803 | 1219 / -0.6017 | 0.0196 | -0.0017 | 2142/2007/248 | 1.000000 |
| range_expansion | SHORT | 12 | 3,650 | REJECTED | 2619 / -0.5770 | 1031 / -0.5928 | 0.0229 | 0.0072 | 1852/1747/51 | 1.000000 |
| range_contraction | LONG | 6 | 4,324 | REJECTED | 2956 / -0.6053 | 1368 / -0.5950 | -0.0053 | 0.0050 | 1681/1793/850 | 1.000000 |
| range_contraction | LONG | 12 | 3,642 | REJECTED | 2505 / -0.6062 | 1137 / -0.5912 | -0.0062 | 0.0088 | 1680/1761/201 | 1.000000 |
| range_contraction | SHORT | 6 | 3,513 | REJECTED | 2412 / -0.5874 | 1101 / -0.5990 | 0.0126 | 0.0009 | 1481/1344/688 | 1.000000 |
| range_contraction | SHORT | 12 | 2,961 | REJECTED | 2049 / -0.5898 | 912 / -0.5904 | 0.0102 | 0.0096 | 1455/1334/172 | 1.000000 |
| volatility_shift_high | LONG | 6 | 1,584 | REJECTED | 1111 / -0.6000 | 473 / -0.5973 | 0.0000 | 0.0027 | 736/693/155 | 1.000000 |
| volatility_shift_high | LONG | 12 | 1,364 | REJECTED | 952 / -0.6013 | 412 / -0.5998 | -0.0013 | 0.0002 | 688/643/33 | 1.000000 |
| volatility_shift_high | SHORT | 6 | 1,652 | REJECTED | 1191 / -0.5777 | 461 / -0.5864 | 0.0223 | 0.0136 | 798/748/106 | 1.000000 |
| volatility_shift_high | SHORT | 12 | 1,386 | REJECTED | 988 / -0.5807 | 398 / -0.5877 | 0.0193 | 0.0123 | 703/669/14 | 1.000000 |
| momentum_ignition | LONG | 6 | 6,660 | REJECTED | 4640 / -0.6072 | 2020 / -0.6040 | -0.0072 | -0.0040 | 2762/2948/950 | 1.000000 |
| momentum_ignition | LONG | 12 | 4,934 | REJECTED | 3441 / -0.6052 | 1493 / -0.6072 | -0.0052 | -0.0073 | 2300/2457/177 | 1.000000 |
| momentum_ignition | SHORT | 6 | 6,875 | REJECTED | 4736 / -0.5922 | 2139 / -0.5989 | 0.0078 | 0.0011 | 3026/2943/906 | 1.000000 |
| momentum_ignition | SHORT | 12 | 5,104 | REJECTED | 3525 / -0.5956 | 1579 / -0.6010 | 0.0044 | -0.0010 | 2507/2447/150 | 1.000000 |
| pullback_recovery | LONG | 6 | 3,263 | REJECTED | 2274 / -0.6045 | 989 / -0.5980 | -0.0045 | 0.0020 | 1362/1450/451 | 1.000000 |
| pullback_recovery | LONG | 12 | 2,769 | REJECTED | 1922 / -0.6038 | 847 / -0.5920 | -0.0038 | 0.0080 | 1318/1359/92 | 1.000000 |
| pullback_recovery | SHORT | 6 | 3,136 | REJECTED | 2215 / -0.6086 | 921 / -0.6099 | -0.0086 | -0.0099 | 1297/1361/478 | 1.000000 |
| pullback_recovery | SHORT | 12 | 2,650 | REJECTED | 1887 / -0.6049 | 763 / -0.6043 | -0.0049 | -0.0042 | 1277/1282/91 | 1.000000 |
| opening_segment_continuation | LONG | 6 | 1,193 | REJECTED | 830 / -0.6045 | 363 / -0.6161 | -0.0045 | -0.0161 | 464/468/261 | 1.000000 |
| opening_segment_continuation | LONG | 12 | 1,193 | REJECTED | 830 / -0.6112 | 363 / -0.6234 | -0.0112 | -0.0234 | 562/551/80 | 1.000000 |
| opening_segment_continuation | SHORT | 6 | 1,512 | REJECTED | 1063 / -0.6002 | 449 / -0.6050 | -0.0002 | -0.0050 | 658/592/262 | 1.000000 |
| opening_segment_continuation | SHORT | 12 | 1,512 | REJECTED | 1063 / -0.6064 | 449 / -0.6029 | -0.0064 | -0.0029 | 742/679/91 | 1.000000 |
| nifty_index_decision_v1.momentum_setup | LONG | 6 | 11,974 | REJECTED | 8509 / -0.6035 | 3465 / -0.6019 | -0.0035 | -0.0019 | 4941/5156/1877 | 1.000000 |
| nifty_index_decision_v1.momentum_setup | LONG | 12 | 8,365 | REJECTED | 5952 / -0.6105 | 2413 / -0.6011 | -0.0105 | -0.0011 | 3888/4166/311 | 1.000000 |
| nifty_index_decision_v1.momentum_setup | SHORT | 6 | 11,142 | REJECTED | 7904 / -0.5935 | 3238 / -0.6012 | 0.0065 | -0.0012 | 4982/4838/1322 | 1.000000 |
| nifty_index_decision_v1.momentum_setup | SHORT | 12 | 7,833 | REJECTED | 5519 / -0.5938 | 2314 / -0.6008 | 0.0062 | -0.0008 | 3811/3814/208 | 1.000000 |

## Pattern detail

### trend_continuation (1, TREND_CONTINUATION)

Confirmed swing structure (HH+HL / LH+LL) with the 12-bar rolling return agreeing in sign; onset bar.

**LONG / 6 bars — REJECTED** (n=6,483; evidence `EV-e6383a6e5be8410f` v1)

- Gross forward %: mean -0.0035, median 0.0014, p10 -0.1953, p25 -0.0862, p75 0.0843, p90 0.1835
- Net forward %: mean -0.6035, median -0.5986, p10 -0.7951, p25 -0.6861, p75 -0.5158, p90 -0.4166
- MFE %: mean 0.1180, median 0.0812, p10 0.0137, p25 0.0380, p75 0.1551, p90 0.2575
- MAE %: mean 0.1276, median 0.0869, p10 0.0117, p25 0.0368, p75 0.1694, p90 0.2911
- Exclusions: {'NO_ENTRY_BAR': 171, 'OVERLAPPING_WINDOW': 1277, 'TRUNCATED_WINDOW': 982}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.602877, 'negative': 4488, 'positive': 33, 'sample_count': 4521, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.604801, 'negative': 1954, 'positive': 8, 'sample_count': 1962, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.602877 (expected sign +1); out_of_sample_direction: OOS mean -0.604801 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=5,212; evidence `EV-45794615d52f47f7` v1)

- Gross forward %: mean -0.0042, median 0.0031, p10 -0.2814, p25 -0.1224, p75 0.1196, p90 0.2637
- Net forward %: mean -0.6042, median -0.5969, p10 -0.8811, p25 -0.7223, p75 -0.4805, p90 -0.3366
- MFE %: mean 0.1697, median 0.1185, p10 0.0221, p25 0.0551, p75 0.2165, p90 0.3640
- MAE %: mean 0.1869, median 0.1256, p10 0.0192, p25 0.0540, p75 0.2470, p90 0.4115
- Exclusions: {'NO_ENTRY_BAR': 171, 'OVERLAPPING_WINDOW': 2544, 'TRUNCATED_WINDOW': 2217}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.60299, 'negative': 3585, 'positive': 68, 'sample_count': 3653, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.607129, 'negative': 1548, 'positive': 11, 'sample_count': 1559, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.60299 (expected sign +1); out_of_sample_direction: OOS mean -0.607129 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=6,153; evidence `EV-303f849f49a34c15` v1)

- Gross forward %: mean 0.0025, median -0.0061, p10 -0.1945, p25 -0.0929, p75 0.0921, p90 0.2177
- Net forward %: mean -0.5975, median -0.6061, p10 -0.7947, p25 -0.6930, p75 -0.5078, p90 -0.3821
- MFE %: mean 0.1400, median 0.0933, p10 0.0114, p25 0.0383, p75 0.1848, p90 0.3160
- MAE %: mean 0.1291, median 0.0894, p10 0.0138, p25 0.0399, p75 0.1679, p90 0.2764
- Exclusions: {'NO_ENTRY_BAR': 171, 'OVERLAPPING_WINDOW': 1277, 'TRUNCATED_WINDOW': 982}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.596186, 'negative': 4278, 'positive': 43, 'sample_count': 4321, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.60074, 'negative': 1825, 'positive': 7, 'sample_count': 1832, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.596186 (expected sign +1); out_of_sample_direction: OOS mean -0.60074 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=4,922; evidence `EV-9c1dacaf31f24db2` v1)

- Gross forward %: mean 0.0062, median -0.0050, p10 -0.2691, p25 -0.1302, p75 0.1326, p90 0.3145
- Net forward %: mean -0.5938, median -0.6050, p10 -0.8694, p25 -0.7303, p75 -0.4673, p90 -0.2852
- MFE %: mean 0.2013, median 0.1368, p10 0.0186, p25 0.0564, p75 0.2614, p90 0.4545
- MAE %: mean 0.1804, median 0.1264, p10 0.0211, p25 0.0571, p75 0.2332, p90 0.3839
- Exclusions: {'NO_ENTRY_BAR': 171, 'OVERLAPPING_WINDOW': 2544, 'TRUNCATED_WINDOW': 2217}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.591372, 'negative': 3360, 'positive': 112, 'sample_count': 3472, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.599634, 'negative': 1432, 'positive': 18, 'sample_count': 1450, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.591372 (expected sign +1); out_of_sample_direction: OOS mean -0.599634 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=76, net mean -0.5735, OOS net mean -0.5131, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=205, net mean -0.5945, OOS net mean -0.5899, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=486, net mean -0.6163, OOS net mean -0.6206, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=8, net mean -0.3235, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=24, net mean -0.6447, OOS net mean -0.5274, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=9, net mean -0.6205, OOS net mean -0.6198, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=184, net mean -0.5962, OOS net mean -0.5940, REJECTED
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=217, net mean -0.6046, OOS net mean -0.5742, REJECTED
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=21, net mean -0.5840, OOS net mean -0.0345, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=LOW: n=2, net mean -0.6741, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=32, net mean -0.6622, OOS net mean -0.7085, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=254, net mean -0.5982, OOS net mean -0.6632, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=710, net mean -0.6024, OOS net mean -0.5976, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=1122, net mean -0.6056, OOS net mean -0.5927, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=37, net mean -0.5799, OOS net mean -0.6071, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=379, net mean -0.6038, OOS net mean -0.6089, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=335, net mean -0.6111, OOS net mean -0.6229, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=14, net mean -0.7605, OOS net mean -0.8585, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=109, net mean -0.6066, OOS net mean -0.5904, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=161, net mean -0.6045, OOS net mean -0.6380, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=7, net mean -0.7586, OOS net mean -, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=196, net mean -0.6129, OOS net mean -0.6033, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=176, net mean -0.6019, OOS net mean -0.6308, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=19, net mean -0.5656, OOS net mean -0.5232, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=1292, net mean -0.5982, OOS net mean -0.6055, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=408, net mean -0.5996, OOS net mean -0.6010, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=66, net mean -0.5060, OOS net mean -0.4881, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=132, net mean -0.6017, OOS net mean -0.5910, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=366, net mean -0.6269, OOS net mean -0.6074, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=8, net mean -0.2847, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=15, net mean -0.7798, OOS net mean -0.7267, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.5431, OOS net mean -0.6510, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=126, net mean -0.5919, OOS net mean -0.5999, REJECTED
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=152, net mean -0.5909, OOS net mean -0.5078, REJECTED
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=19, net mean -0.3933, OOS net mean -0.0470, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=31, net mean -0.5925, OOS net mean -0.6642, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=242, net mean -0.5968, OOS net mean -0.7236, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=576, net mean -0.6111, OOS net mean -0.6177, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=959, net mean -0.5986, OOS net mean -0.5800, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=37, net mean -0.6712, OOS net mean -0.6424, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=302, net mean -0.6036, OOS net mean -0.6120, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=277, net mean -0.6163, OOS net mean -0.6326, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=12, net mean -0.6591, OOS net mean -0.9131, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=88, net mean -0.5823, OOS net mean -0.5650, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=142, net mean -0.5902, OOS net mean -0.6656, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=5, net mean -0.6888, OOS net mean -, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=148, net mean -0.5981, OOS net mean -0.6180, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=141, net mean -0.6199, OOS net mean -0.6428, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=17, net mean -0.6187, OOS net mean -0.4835, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=1007, net mean -0.6024, OOS net mean -0.6071, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=336, net mean -0.6268, OOS net mean -0.5948, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=194, net mean -0.6900, OOS net mean -0.7006, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=631, net mean -0.5923, OOS net mean -0.5973, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1278, net mean -0.5923, OOS net mean -0.5901, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=20, net mean -0.4295, OOS net mean -0.4647, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=2, net mean -0.5536, OOS net mean -0.6051, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=41, net mean -0.5690, OOS net mean -0.6243, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=16, net mean -0.7290, OOS net mean -0.6776, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=294, net mean -0.5863, OOS net mean -0.5795, REJECTED
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=380, net mean -0.6036, OOS net mean -0.6147, REJECTED
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=13, net mean -0.4755, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=25, net mean -0.6773, OOS net mean -0.7076, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=87, net mean -0.5544, OOS net mean -0.6236, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=204, net mean -0.6045, OOS net mean -0.6246, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=509, net mean -0.6127, OOS net mean -0.5929, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=16, net mean -0.4174, OOS net mean -0.3968, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=163, net mean -0.6078, OOS net mean -0.6055, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=227, net mean -0.5863, OOS net mean -0.6309, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=7, net mean -0.5943, OOS net mean -0.4143, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=135, net mean -0.5944, OOS net mean -0.5999, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=173, net mean -0.5842, OOS net mean -0.5992, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=11, net mean -0.6279, OOS net mean -0.4970, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=82, net mean -0.5960, OOS net mean -0.5859, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=203, net mean -0.5943, OOS net mean -0.5603, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=10, net mean -0.5902, OOS net mean -0.7597, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=1007, net mean -0.5958, OOS net mean -0.6037, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=425, net mean -0.5944, OOS net mean -0.5977, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=178, net mean -0.6961, OOS net mean -0.6899, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=495, net mean -0.5804, OOS net mean -0.5686, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1030, net mean -0.5806, OOS net mean -0.6064, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=19, net mean -0.4561, OOS net mean -0.4692, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=2, net mean -0.5554, OOS net mean -0.6379, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=34, net mean -0.5354, OOS net mean -0.6728, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=13, net mean -0.8501, OOS net mean -0.7351, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=250, net mean -0.5988, OOS net mean -0.5852, REJECTED
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=309, net mean -0.6077, OOS net mean -0.6293, REJECTED
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.4855, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=19, net mean -0.6715, OOS net mean -0.6826, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=73, net mean -0.5101, OOS net mean -0.5299, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=142, net mean -0.5731, OOS net mean -0.5771, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=372, net mean -0.6218, OOS net mean -0.6155, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=12, net mean -0.4528, OOS net mean -0.3030, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=118, net mean -0.6057, OOS net mean -0.6119, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=179, net mean -0.5625, OOS net mean -0.6230, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=7, net mean -0.5810, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=105, net mean -0.5887, OOS net mean -0.6209, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=138, net mean -0.5985, OOS net mean -0.5767, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=10, net mean -0.6391, OOS net mean -0.5837, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=65, net mean -0.5859, OOS net mean -0.5592, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=169, net mean -0.5896, OOS net mean -0.5721, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=9, net mean -0.5781, OOS net mean -0.6997, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=826, net mean -0.5947, OOS net mean -0.6020, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=337, net mean -0.6005, OOS net mean -0.5974, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=533, net mean -0.6006, OOS net mean -0.5768, REJECTED
- LONG H6 MIDDAY: n=3465, net mean -0.5989, OOS net mean -0.6057, REJECTED
- LONG H6 MORNING: n=1843, net mean -0.6128, OOS net mean -0.6018, REJECTED
- LONG H6 OPENING: n=642, net mean -0.6032, OOS net mean -0.6345, REJECTED
- LONG H12 MIDDAY: n=2968, net mean -0.6001, OOS net mean -0.5995, REJECTED
- LONG H12 MORNING: n=1602, net mean -0.6118, OOS net mean -0.6059, REJECTED
- LONG H12 OPENING: n=642, net mean -0.6043, OOS net mean -0.6471, REJECTED
- SHORT H6 CLOSING: n=588, net mean -0.6055, OOS net mean -0.6088, REJECTED
- SHORT H6 MIDDAY: n=3221, net mean -0.5958, OOS net mean -0.6057, REJECTED
- SHORT H6 MORNING: n=1881, net mean -0.6011, OOS net mean -0.5902, REJECTED
- SHORT H6 OPENING: n=463, net mean -0.5849, OOS net mean -0.5992, REJECTED
- SHORT H12 MIDDAY: n=2812, net mean -0.5950, OOS net mean -0.6079, REJECTED
- SHORT H12 MORNING: n=1647, net mean -0.5960, OOS net mean -0.5787, REJECTED
- SHORT H12 OPENING: n=463, net mean -0.5790, OOS net mean -0.6245, REJECTED

### trend_reversal (1, TREND_REVERSAL)

Confirmed structure flips between UPTREND and DOWNTREND; direction of the new structure.

**LONG / 6 bars — REJECTED** (n=4,427; evidence `EV-b33a1ace67bf4344` v1)

- Gross forward %: mean -0.0072, median 0.0011, p10 -0.2081, p25 -0.0900, p75 0.0875, p90 0.1856
- Net forward %: mean -0.6072, median -0.5989, p10 -0.8079, p25 -0.6899, p75 -0.5126, p90 -0.4146
- MFE %: mean 0.1203, median 0.0829, p10 0.0140, p25 0.0379, p75 0.1598, p90 0.2631
- MAE %: mean 0.1338, median 0.0899, p10 0.0123, p25 0.0390, p75 0.1754, p90 0.3104
- Exclusions: {'NO_ENTRY_BAR': 111, 'TRUNCATED_WINDOW': 641}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.60828, 'negative': 3079, 'positive': 22, 'sample_count': 3101, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.604658, 'negative': 1319, 'positive': 7, 'sample_count': 1326, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.60828 (expected sign +1); out_of_sample_direction: OOS mean -0.604658 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=4,010; evidence `EV-14a844945de64471` v1)

- Gross forward %: mean -0.0095, median -0.0014, p10 -0.2956, p25 -0.1287, p75 0.1202, p90 0.2644
- Net forward %: mean -0.6095, median -0.6014, p10 -0.8953, p25 -0.7286, p75 -0.4799, p90 -0.3359
- MFE %: mean 0.1728, median 0.1201, p10 0.0213, p25 0.0546, p75 0.2182, p90 0.3660
- MAE %: mean 0.1953, median 0.1311, p10 0.0202, p25 0.0577, p75 0.2515, p90 0.4261
- Exclusions: {'NO_ENTRY_BAR': 111, 'OVERLAPPING_WINDOW': 94, 'TRUNCATED_WINDOW': 1439}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.61084, 'negative': 2753, 'positive': 58, 'sample_count': 2811, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.606333, 'negative': 1189, 'positive': 10, 'sample_count': 1199, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.61084 (expected sign +1); out_of_sample_direction: OOS mean -0.606333 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=4,409; evidence `EV-df1768b490ef40b2` v1)

- Gross forward %: mean 0.0004, median -0.0058, p10 -0.1948, p25 -0.0929, p75 0.0895, p90 0.2122
- Net forward %: mean -0.5996, median -0.6058, p10 -0.7950, p25 -0.6930, p75 -0.5104, p90 -0.3876
- MFE %: mean 0.1364, median 0.0894, p10 0.0113, p25 0.0360, p75 0.1817, p90 0.3126
- MAE %: mean 0.1261, median 0.0873, p10 0.0144, p25 0.0396, p75 0.1645, p90 0.2704
- Exclusions: {'NO_ENTRY_BAR': 111, 'TRUNCATED_WINDOW': 641}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.599151, 'negative': 3061, 'positive': 33, 'sample_count': 3094, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.600746, 'negative': 1311, 'positive': 4, 'sample_count': 1315, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.599151 (expected sign +1); out_of_sample_direction: OOS mean -0.600746 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=3,934; evidence `EV-c8dd68f06d704d2e` v1)

- Gross forward %: mean 0.0039, median -0.0078, p10 -0.2658, p25 -0.1276, p75 0.1274, p90 0.3144
- Net forward %: mean -0.5961, median -0.6078, p10 -0.8661, p25 -0.7278, p75 -0.4724, p90 -0.2853
- MFE %: mean 0.1952, median 0.1315, p10 0.0172, p25 0.0538, p75 0.2559, p90 0.4499
- MAE %: mean 0.1755, median 0.1217, p10 0.0213, p25 0.0556, p75 0.2255, p90 0.3695
- Exclusions: {'NO_ENTRY_BAR': 111, 'OVERLAPPING_WINDOW': 94, 'TRUNCATED_WINDOW': 1439}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.595086, 'negative': 2691, 'positive': 82, 'sample_count': 2773, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.598609, 'negative': 1147, 'positive': 14, 'sample_count': 1161, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.595086 (expected sign +1); out_of_sample_direction: OOS mean -0.598609 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=57, net mean -0.5252, OOS net mean -0.5186, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=120, net mean -0.5906, OOS net mean -0.5976, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=359, net mean -0.6150, OOS net mean -0.6015, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.3548, OOS net mean -0.5570, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=9, net mean -0.6373, OOS net mean -0.3996, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=6, net mean -0.6511, OOS net mean -0.6513, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=78, net mean -0.6127, OOS net mean -0.5990, REJECTED
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=117, net mean -0.6048, OOS net mean -0.5351, REJECTED
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=16, net mean -0.5487, OOS net mean -0.2953, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=33, net mean -0.6061, OOS net mean -0.5430, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=162, net mean -0.6073, OOS net mean -0.6758, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=428, net mean -0.6035, OOS net mean -0.6037, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=787, net mean -0.6094, OOS net mean -0.5950, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=27, net mean -0.5577, OOS net mean -0.5664, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=262, net mean -0.6124, OOS net mean -0.6218, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=293, net mean -0.6260, OOS net mean -0.6377, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=15, net mean -0.6544, OOS net mean -0.8849, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=95, net mean -0.6057, OOS net mean -0.5807, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=163, net mean -0.6335, OOS net mean -0.6477, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=2, net mean -0.7893, OOS net mean -, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=100, net mean -0.6298, OOS net mean -0.6391, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=98, net mean -0.6210, OOS net mean -0.6056, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=13, net mean -0.5521, OOS net mean -0.5232, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=881, net mean -0.5979, OOS net mean -0.5998, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=303, net mean -0.6049, OOS net mean -0.6021, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=52, net mean -0.3694, OOS net mean -0.5140, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=109, net mean -0.6012, OOS net mean -0.6158, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=323, net mean -0.6182, OOS net mean -0.5975, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.4471, OOS net mean -0.6285, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=8, net mean -0.8209, OOS net mean -0.5068, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=6, net mean -0.6343, OOS net mean -0.5745, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=66, net mean -0.5975, OOS net mean -0.5581, REJECTED
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=101, net mean -0.6106, OOS net mean -0.5067, REJECTED
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=15, net mean -0.5697, OOS net mean -0.0470, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=31, net mean -0.5480, OOS net mean -0.4517, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=156, net mean -0.5893, OOS net mean -0.7434, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=393, net mean -0.6156, OOS net mean -0.6165, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=712, net mean -0.6091, OOS net mean -0.5849, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=27, net mean -0.7086, OOS net mean -0.6012, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=236, net mean -0.6017, OOS net mean -0.6190, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=258, net mean -0.6400, OOS net mean -0.6477, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=15, net mean -0.5644, OOS net mean -0.9429, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=89, net mean -0.5992, OOS net mean -0.5768, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=147, net mean -0.6000, OOS net mean -0.6549, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=2, net mean -0.8821, OOS net mean -, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=86, net mean -0.6294, OOS net mean -0.6482, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=91, net mean -0.6304, OOS net mean -0.5738, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=13, net mean -0.5982, OOS net mean -0.4835, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=798, net mean -0.6016, OOS net mean -0.6046, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=273, net mean -0.6463, OOS net mean -0.6015, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=122, net mean -0.7254, OOS net mean -0.5761, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=399, net mean -0.5937, OOS net mean -0.6015, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=840, net mean -0.5910, OOS net mean -0.5909, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=19, net mean -0.3988, OOS net mean -0.4845, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=2, net mean -0.5536, OOS net mean -0.6051, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=38, net mean -0.5762, OOS net mean -0.5601, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=11, net mean -0.7673, OOS net mean -0.5756, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=231, net mean -0.5982, OOS net mean -0.5957, REJECTED
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=313, net mean -0.5990, OOS net mean -0.6051, REJECTED
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=9, net mean -0.6434, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=15, net mean -0.6447, OOS net mean -0.7615, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=68, net mean -0.6203, OOS net mean -0.5177, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=143, net mean -0.5918, OOS net mean -0.6111, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=342, net mean -0.6135, OOS net mean -0.5989, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=10, net mean -0.5134, OOS net mean -1.2104, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=82, net mean -0.6146, OOS net mean -0.6117, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=117, net mean -0.5909, OOS net mean -0.6458, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=4, net mean -0.5133, OOS net mean -0.4143, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=78, net mean -0.5749, OOS net mean -0.5946, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=113, net mean -0.5699, OOS net mean -0.5805, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.5327, OOS net mean -0.4498, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=95, net mean -0.6042, OOS net mean -0.6078, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=188, net mean -0.6003, OOS net mean -0.5998, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=7, net mean -0.6219, OOS net mean -0.8497, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=827, net mean -0.5954, OOS net mean -0.6055, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=327, net mean -0.6036, OOS net mean -0.6041, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=111, net mean -0.7651, OOS net mean -0.6101, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=355, net mean -0.5765, OOS net mean -0.5750, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=750, net mean -0.5809, OOS net mean -0.5962, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=17, net mean -0.3368, OOS net mean -0.4336, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=2, net mean -0.5554, OOS net mean -0.6379, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=34, net mean -0.5679, OOS net mean -0.5537, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=9, net mean -0.9050, OOS net mean -0.6681, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=212, net mean -0.6068, OOS net mean -0.6189, REJECTED
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=268, net mean -0.5974, OOS net mean -0.6138, REJECTED
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=9, net mean -0.7540, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=13, net mean -0.6962, OOS net mean -0.8497, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=64, net mean -0.5903, OOS net mean -0.3687, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=128, net mean -0.5692, OOS net mean -0.5918, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=303, net mean -0.6105, OOS net mean -0.6034, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.6019, OOS net mean -1.4027, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=77, net mean -0.6289, OOS net mean -0.6148, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=108, net mean -0.5755, OOS net mean -0.6576, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.4917, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=69, net mean -0.5815, OOS net mean -0.6301, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=101, net mean -0.5784, OOS net mean -0.5622, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.5345, OOS net mean -0.4898, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=86, net mean -0.5871, OOS net mean -0.5787, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=166, net mean -0.5878, OOS net mean -0.5786, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=7, net mean -0.5889, OOS net mean -0.7415, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=743, net mean -0.5931, OOS net mean -0.5991, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=282, net mean -0.6109, OOS net mean -0.6181, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=367, net mean -0.6155, OOS net mean -0.5823, REJECTED
- LONG H6 MIDDAY: n=2437, net mean -0.6045, OOS net mean -0.6117, REJECTED
- LONG H6 MORNING: n=1214, net mean -0.6147, OOS net mean -0.5990, REJECTED
- LONG H6 OPENING: n=409, net mean -0.5935, OOS net mean -0.6020, REJECTED
- LONG H12 MIDDAY: n=2401, net mean -0.6132, OOS net mean -0.6061, REJECTED
- LONG H12 MORNING: n=1200, net mean -0.6101, OOS net mean -0.6028, REJECTED
- LONG H12 OPENING: n=409, net mean -0.5860, OOS net mean -0.6186, REJECTED
- SHORT H6 CLOSING: n=431, net mean -0.6073, OOS net mean -0.6184, REJECTED
- SHORT H6 MIDDAY: n=2334, net mean -0.5950, OOS net mean -0.6039, REJECTED
- SHORT H6 MORNING: n=1359, net mean -0.6072, OOS net mean -0.5954, REJECTED
- SHORT H6 OPENING: n=285, net mean -0.5896, OOS net mean -0.5689, REJECTED
- SHORT H12 MIDDAY: n=2299, net mean -0.5937, OOS net mean -0.6078, REJECTED
- SHORT H12 MORNING: n=1350, net mean -0.6015, OOS net mean -0.5866, REJECTED
- SHORT H12 OPENING: n=285, net mean -0.5905, OOS net mean -0.5813, REJECTED

### swing_breakout (1, BREAKOUT)

Close crosses above the latest confirmed swing high (known at t-1).

**LONG / 6 bars — REJECTED** (n=8,851; evidence `EV-2868f843027e459a` v1)

- Gross forward %: mean 0.0001, median -0.0009, p10 -0.1989, p25 -0.0887, p75 0.0884, p90 0.1942
- Net forward %: mean -0.5999, median -0.6009, p10 -0.7987, p25 -0.6886, p75 -0.5117, p90 -0.4060
- MFE %: mean 0.1276, median 0.0876, p10 0.0142, p25 0.0390, p75 0.1641, p90 0.2760
- MAE %: mean 0.1307, median 0.0905, p10 0.0142, p25 0.0421, p75 0.1690, p90 0.2898
- Exclusions: {'NO_ENTRY_BAR': 75, 'OVERLAPPING_WINDOW': 2187, 'TRUNCATED_WINDOW': 820}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.597684, 'negative': 6180, 'positive': 47, 'sample_count': 6227, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.605225, 'negative': 2618, 'positive': 6, 'sample_count': 2624, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.597684 (expected sign +1); out_of_sample_direction: OOS mean -0.605225 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=6,663; evidence `EV-f0dfd39ff8db47d7` v1)

- Gross forward %: mean -0.0059, median -0.0030, p10 -0.2965, p25 -0.1359, p75 0.1213, p90 0.2758
- Net forward %: mean -0.6059, median -0.6030, p10 -0.8962, p25 -0.7357, p75 -0.4788, p90 -0.3245
- MFE %: mean 0.1756, median 0.1201, p10 0.0202, p25 0.0537, p75 0.2267, p90 0.3820
- MAE %: mean 0.1930, median 0.1334, p10 0.0229, p25 0.0607, p75 0.2565, p90 0.4270
- Exclusions: {'NO_ENTRY_BAR': 75, 'OVERLAPPING_WINDOW': 3504, 'TRUNCATED_WINDOW': 1691}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.605303, 'negative': 4603, 'positive': 101, 'sample_count': 4704, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.607168, 'negative': 1938, 'positive': 21, 'sample_count': 1959, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.605303 (expected sign +1); out_of_sample_direction: OOS mean -0.607168 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=1, net mean 0.1434, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=2, net mean -0.6360, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=5, net mean -0.5455, OOS net mean -0.5760, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=20, net mean -0.6217, OOS net mean -0.6488, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=30, net mean -0.5794, OOS net mean -0.5946, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=1, net mean -0.5715, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=16, net mean -0.5840, OOS net mean -0.4998, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=693, net mean -0.5638, OOS net mean -0.6193, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=2250, net mean -0.6056, OOS net mean -0.6105, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=3483, net mean -0.5986, OOS net mean -0.5939, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=4, net mean -0.6719, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=234, net mean -0.6040, OOS net mean -0.6081, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=102, net mean -0.5769, OOS net mean -0.5939, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=3, net mean -0.8609, OOS net mean -, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=32, net mean -0.7188, OOS net mean -0.5757, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=742, net mean -0.6080, OOS net mean -0.6087, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=581, net mean -0.6109, OOS net mean -0.6269, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.7504, OOS net mean -0.8986, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=541, net mean -0.6017, OOS net mean -0.6068, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=109, net mean -0.6116, OOS net mean -0.5866, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=1, net mean -1.5070, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=2, net mean -0.6560, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=4, net mean -0.6235, OOS net mean -0.6542, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=20, net mean -0.5658, OOS net mean -0.3853, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=25, net mean -0.5853, OOS net mean -0.5889, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=1, net mean -0.5233, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=9, net mean -0.6190, OOS net mean -0.3642, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=567, net mean -0.5375, OOS net mean -0.6018, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=1678, net mean -0.6084, OOS net mean -0.6069, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=2620, net mean -0.6122, OOS net mean -0.6080, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.9123, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=164, net mean -0.6259, OOS net mean -0.6342, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=83, net mean -0.5627, OOS net mean -0.5478, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=1, net mean -1.6179, OOS net mean -, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=31, net mean -0.7808, OOS net mean -0.6343, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=522, net mean -0.6123, OOS net mean -0.6112, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=446, net mean -0.6206, OOS net mean -0.6176, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -1.2712, OOS net mean -1.2712, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=404, net mean -0.6031, OOS net mean -0.5975, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=81, net mean -0.6255, OOS net mean -0.5927, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=700, net mean -0.5774, OOS net mean -0.5716, REJECTED
- LONG H6 MIDDAY: n=4704, net mean -0.5979, OOS net mean -0.6041, REJECTED
- LONG H6 MORNING: n=2213, net mean -0.6006, OOS net mean -0.6022, REJECTED
- LONG H6 OPENING: n=1234, net mean -0.6190, OOS net mean -0.6337, REJECTED
- LONG H12 MIDDAY: n=3699, net mean -0.5986, OOS net mean -0.6002, REJECTED
- LONG H12 MORNING: n=1730, net mean -0.6099, OOS net mean -0.6022, REJECTED
- LONG H12 OPENING: n=1234, net mean -0.6219, OOS net mean -0.6347, REJECTED

### swing_breakdown (1, BREAKDOWN)

Close crosses below the latest confirmed swing low (known at t-1).

**SHORT / 6 bars — REJECTED** (n=8,229; evidence `EV-6dd46ba29d9f42d7` v1)

- Gross forward %: mean 0.0043, median -0.0127, p10 -0.2099, p25 -0.1015, p75 0.0960, p90 0.2355
- Net forward %: mean -0.5957, median -0.6127, p10 -0.8101, p25 -0.7016, p75 -0.5039, p90 -0.3643
- MFE %: mean 0.1562, median 0.1019, p10 0.0138, p25 0.0427, p75 0.2009, p90 0.3491
- MAE %: mean 0.1371, median 0.1007, p10 0.0157, p25 0.0490, p75 0.1779, p90 0.2917
- Exclusions: {'NO_ENTRY_BAR': 79, 'OVERLAPPING_WINDOW': 1933, 'TRUNCATED_WINDOW': 713}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.594755, 'negative': 5719, 'positive': 94, 'sample_count': 5813, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.598005, 'negative': 2405, 'positive': 11, 'sample_count': 2416, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.594755 (expected sign +1); out_of_sample_direction: OOS mean -0.598005 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=6,143; evidence `EV-a16268be4b544c14` v1)

- Gross forward %: mean 0.0050, median -0.0120, p10 -0.2998, p25 -0.1408, p75 0.1373, p90 0.3151
- Net forward %: mean -0.5950, median -0.6120, p10 -0.9001, p25 -0.7409, p75 -0.4625, p90 -0.2846
- MFE %: mean 0.2148, median 0.1408, p10 0.0225, p25 0.0609, p75 0.2793, p90 0.4805
- MAE %: mean 0.1898, median 0.1352, p10 0.0257, p25 0.0665, p75 0.2465, p90 0.4174
- Exclusions: {'NO_ENTRY_BAR': 79, 'OVERLAPPING_WINDOW': 3103, 'TRUNCATED_WINDOW': 1629}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.597081, 'negative': 4172, 'positive': 156, 'sample_count': 4328, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.589964, 'negative': 1789, 'positive': 26, 'sample_count': 1815, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.597081 (expected sign +1); out_of_sample_direction: OOS mean -0.589964 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=544, net mean -0.5861, OOS net mean -0.5745, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=2040, net mean -0.5967, OOS net mean -0.5943, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=3628, net mean -0.5919, OOS net mean -0.6005, REJECTED
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -0.7784, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=128, net mean -0.6240, OOS net mean -0.6289, REJECTED
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=58, net mean -0.5735, OOS net mean -0.5405, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=15, net mean -0.7635, OOS net mean -0.7301, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=32, net mean -0.5767, OOS net mean -0.5969, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=4, net mean -0.7697, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=5, net mean -0.6348, OOS net mean -0.4601, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.1717, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=1, net mean -0.5218, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=11, net mean -0.6479, OOS net mean -0.6723, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=30, net mean -0.5798, OOS net mean -0.4343, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=640, net mean -0.6058, OOS net mean -0.6062, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=582, net mean -0.6018, OOS net mean -0.5863, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=1, net mean -0.5219, OOS net mean -0.5219, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=2, net mean -0.4936, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.6374, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=419, net mean -0.6032, OOS net mean -0.6134, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=84, net mean -0.5921, OOS net mean -0.5791, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=445, net mean -0.5981, OOS net mean -0.5549, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=1569, net mean -0.5956, OOS net mean -0.5865, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=2580, net mean -0.5910, OOS net mean -0.5923, REJECTED
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -0.8628, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=99, net mean -0.6063, OOS net mean -0.5948, REJECTED
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=40, net mean -0.5122, OOS net mean -0.6122, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=12, net mean -0.8828, OOS net mean -0.8404, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=29, net mean -0.5874, OOS net mean -0.6270, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.6211, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=2, net mean -0.4055, OOS net mean -0.4197, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -0.7597, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=1, net mean -0.6969, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=5, net mean -0.7670, OOS net mean -0.8101, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=22, net mean -0.5992, OOS net mean -0.5529, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=504, net mean -0.6046, OOS net mean -0.6015, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=450, net mean -0.6058, OOS net mean -0.5774, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.5236, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=325, net mean -0.5877, OOS net mean -0.6044, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=53, net mean -0.5675, OOS net mean -0.5651, EXPLORATORY

By time of day (net mean, n, status):

- SHORT H6 CLOSING: n=741, net mean -0.5854, OOS net mean -0.6181, REJECTED
- SHORT H6 MIDDAY: n=4301, net mean -0.5949, OOS net mean -0.5954, REJECTED
- SHORT H6 MORNING: n=2274, net mean -0.5911, OOS net mean -0.5945, REJECTED
- SHORT H6 OPENING: n=913, net mean -0.6193, OOS net mean -0.6027, REJECTED
- SHORT H12 MIDDAY: n=3428, net mean -0.5943, OOS net mean -0.5926, REJECTED
- SHORT H12 MORNING: n=1802, net mean -0.5901, OOS net mean -0.5860, REJECTED
- SHORT H12 OPENING: n=913, net mean -0.6073, OOS net mean -0.5880, REJECTED

### range_expansion (1, RANGE_EXPANSION)

ATR(5)/ATR(20) state turns EXPANDING; direction of the onset bar's body.

**LONG / 6 bars — REJECTED** (n=3,888; evidence `EV-2135e8fd9c3f42c0` v1)

- Gross forward %: mean 0.0121, median 0.0112, p10 -0.2220, p25 -0.0936, p75 0.1157, p90 0.2329
- Net forward %: mean -0.5879, median -0.5888, p10 -0.8218, p25 -0.6935, p75 -0.4844, p90 -0.3673
- MFE %: mean 0.1522, median 0.1067, p10 0.0181, p25 0.0503, p75 0.2001, p90 0.3200
- MAE %: mean 0.1445, median 0.0974, p10 0.0129, p25 0.0428, p75 0.1937, p90 0.3225
- Exclusions: {'NO_ENTRY_BAR': 24, 'OVERLAPPING_WINDOW': 553, 'TRUNCATED_WINDOW': 830}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.58314, 'negative': 2795, 'positive': 38, 'sample_count': 2833, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.60071, 'negative': 1050, 'positive': 5, 'sample_count': 1055, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.58314 (expected sign +1); out_of_sample_direction: OOS mean -0.60071 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=3,257; evidence `EV-25725a30cc1842f7` v1)

- Gross forward %: mean 0.0095, median 0.0156, p10 -0.3140, p25 -0.1355, p75 0.1534, p90 0.3207
- Net forward %: mean -0.5905, median -0.5844, p10 -0.9137, p25 -0.7354, p75 -0.4468, p90 -0.2797
- MFE %: mean 0.2076, median 0.1477, p10 0.0276, p25 0.0722, p75 0.2695, p90 0.4321
- MAE %: mean 0.2066, median 0.1435, p10 0.0189, p25 0.0586, p75 0.2817, p90 0.4609
- Exclusions: {'NO_ENTRY_BAR': 24, 'OVERLAPPING_WINDOW': 944, 'TRUNCATED_WINDOW': 1817}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.58971, 'negative': 2308, 'positive': 62, 'sample_count': 2370, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.592656, 'negative': 873, 'positive': 14, 'sample_count': 887, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.58971 (expected sign +1); out_of_sample_direction: OOS mean -0.592656 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=4,397; evidence `EV-8922e548726d453e` v1)

- Gross forward %: mean 0.0137, median -0.0018, p10 -0.2276, p25 -0.1082, p75 0.1239, p90 0.2755
- Net forward %: mean -0.5863, median -0.6018, p10 -0.8278, p25 -0.7083, p75 -0.4760, p90 -0.3243
- MFE %: mean 0.1814, median 0.1226, p10 0.0161, p25 0.0507, p75 0.2415, p90 0.4016
- MAE %: mean 0.1489, median 0.1092, p10 0.0168, p25 0.0519, p75 0.1957, p90 0.3168
- Exclusions: {'NO_ENTRY_BAR': 24, 'OVERLAPPING_WINDOW': 553, 'TRUNCATED_WINDOW': 830}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.580337, 'negative': 3111, 'positive': 67, 'sample_count': 3178, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.601689, 'negative': 1211, 'positive': 8, 'sample_count': 1219, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.580337 (expected sign +1); out_of_sample_direction: OOS mean -0.601689 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=3,650; evidence `EV-508d240b44984ca6` v1)

- Gross forward %: mean 0.0185, median -0.0014, p10 -0.3100, p25 -0.1430, p75 0.1651, p90 0.3771
- Net forward %: mean -0.5815, median -0.6014, p10 -0.9103, p25 -0.7431, p75 -0.4348, p90 -0.2225
- MFE %: mean 0.2456, median 0.1714, p10 0.0253, p25 0.0742, p75 0.3253, p90 0.5408
- MAE %: mean 0.2027, median 0.1440, p10 0.0269, p25 0.0687, p75 0.2694, p90 0.4460
- Exclusions: {'NO_ENTRY_BAR': 24, 'OVERLAPPING_WINDOW': 944, 'TRUNCATED_WINDOW': 1817}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.577048, 'negative': 2499, 'positive': 120, 'sample_count': 2619, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.592791, 'negative': 1011, 'positive': 20, 'sample_count': 1031, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.577048 (expected sign +1); out_of_sample_direction: OOS mean -0.592791 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=120, net mean -0.5494, OOS net mean -0.5392, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=265, net mean -0.6008, OOS net mean -0.6089, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=639, net mean -0.5840, OOS net mean -0.5919, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=20, net mean -0.7177, OOS net mean -0.6696, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=50, net mean -0.5446, OOS net mean -0.5354, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.4475, OOS net mean -0.6955, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=116, net mean -0.5923, OOS net mean -0.6148, REJECTED
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=174, net mean -0.5969, OOS net mean -0.6051, REJECTED
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.5257, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=5, net mean -0.6224, OOS net mean -0.8210, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=367, net mean -0.5634, OOS net mean -0.6026, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=460, net mean -0.5952, OOS net mean -0.6123, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=994, net mean -0.5873, OOS net mean -0.5925, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.4703, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=20, net mean -0.5994, OOS net mean -0.6194, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=13, net mean -0.6297, OOS net mean -0.4755, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=2, net mean -0.5446, OOS net mean -, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=9, net mean -0.5939, OOS net mean -0.6152, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=19, net mean -0.6217, OOS net mean -0.6039, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=15, net mean -0.5644, OOS net mean -0.7375, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=88, net mean -0.6136, OOS net mean -0.5991, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=187, net mean -0.5948, OOS net mean -0.6108, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.6238, OOS net mean -0.7348, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=193, net mean -0.5909, OOS net mean -0.5883, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=116, net mean -0.6183, OOS net mean -0.6648, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=114, net mean -0.5597, OOS net mean -0.5659, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=224, net mean -0.6355, OOS net mean -0.6279, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=517, net mean -0.5711, OOS net mean -0.5835, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=17, net mean -0.7569, OOS net mean -0.5092, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=41, net mean -0.5320, OOS net mean -0.4013, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.2416, OOS net mean -0.6258, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=102, net mean -0.6012, OOS net mean -0.6166, REJECTED
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=142, net mean -0.6095, OOS net mean -0.6004, REJECTED
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.3918, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=4, net mean -0.5813, OOS net mean -0.7219, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=352, net mean -0.5635, OOS net mean -0.5500, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=383, net mean -0.5934, OOS net mean -0.6010, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=824, net mean -0.5946, OOS net mean -0.5916, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -0.7092, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=15, net mean -0.6484, OOS net mean -0.6796, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=13, net mean -0.7400, OOS net mean -0.3819, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=1, net mean -0.4460, OOS net mean -, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=9, net mean -0.6063, OOS net mean -0.6492, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=16, net mean -0.6832, OOS net mean -0.6084, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=14, net mean -0.6219, OOS net mean -0.7420, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=71, net mean -0.5844, OOS net mean -0.5677, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=149, net mean -0.6078, OOS net mean -0.5964, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.7175, OOS net mean -0.7528, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=153, net mean -0.5858, OOS net mean -0.5932, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=81, net mean -0.6038, OOS net mean -0.6635, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=268, net mean -0.5911, OOS net mean -0.6565, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=637, net mean -0.5958, OOS net mean -0.5848, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1416, net mean -0.5709, OOS net mean -0.6021, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.5126, OOS net mean -0.5119, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=8, net mean -0.4735, OOS net mean -0.7090, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=4, net mean -1.2127, OOS net mean -0.6659, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=14, net mean -0.6136, OOS net mean -0.6453, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=30, net mean -0.6361, OOS net mean -0.6640, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=21, net mean -0.3474, OOS net mean -0.5238, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=54, net mean -0.6085, OOS net mean -0.5797, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=191, net mean -0.5900, OOS net mean -0.6205, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=201, net mean -0.6179, OOS net mean -0.6052, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=589, net mean -0.5953, OOS net mean -0.6103, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=6, net mean -0.6104, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=99, net mean -0.5853, OOS net mean -0.5886, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=153, net mean -0.5883, OOS net mean -0.6012, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.5371, OOS net mean -0.3893, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=106, net mean -0.5851, OOS net mean -0.5978, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=213, net mean -0.6071, OOS net mean -0.5900, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.3630, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=9, net mean -0.5600, OOS net mean -0.5942, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=47, net mean -0.5668, OOS net mean -0.5631, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.6045, OOS net mean -0.5985, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=191, net mean -0.5905, OOS net mean -0.6094, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=108, net mean -0.5967, OOS net mean -0.5999, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=239, net mean -0.5559, OOS net mean -0.5783, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=524, net mean -0.5994, OOS net mean -0.5877, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1120, net mean -0.5530, OOS net mean -0.5827, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.6643, OOS net mean -1.1189, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=8, net mean -0.4977, OOS net mean -0.7975, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=4, net mean -1.9611, OOS net mean -0.7431, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=13, net mean -0.5845, OOS net mean -0.5757, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=25, net mean -0.6390, OOS net mean -0.7458, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=15, net mean -0.6453, OOS net mean -0.4453, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=47, net mean -0.6335, OOS net mean -0.5074, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=187, net mean -0.6083, OOS net mean -0.6252, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=158, net mean -0.6275, OOS net mean -0.6023, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=511, net mean -0.5902, OOS net mean -0.6085, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.3056, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=81, net mean -0.5609, OOS net mean -0.5765, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=115, net mean -0.6163, OOS net mean -0.6258, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.4569, OOS net mean -0.3978, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=92, net mean -0.6073, OOS net mean -0.5980, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=169, net mean -0.5892, OOS net mean -0.5509, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.3770, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=8, net mean -0.6240, OOS net mean -0.7021, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=46, net mean -0.5334, OOS net mean -0.5309, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.4160, OOS net mean -0.0062, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=165, net mean -0.5757, OOS net mean -0.6087, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=86, net mean -0.6205, OOS net mean -0.6529, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=415, net mean -0.5866, OOS net mean -0.6041, REJECTED
- LONG H6 MIDDAY: n=2138, net mean -0.5874, OOS net mean -0.5982, REJECTED
- LONG H6 MORNING: n=243, net mean -0.5548, OOS net mean -0.5921, REJECTED
- LONG H6 OPENING: n=1092, net mean -0.5968, OOS net mean -0.6059, REJECTED
- LONG H12 MIDDAY: n=1948, net mean -0.5903, OOS net mean -0.5840, REJECTED
- LONG H12 MORNING: n=217, net mean -0.5421, OOS net mean -0.5599, REJECTED
- LONG H12 OPENING: n=1092, net mean -0.6004, OOS net mean -0.6141, REJECTED
- SHORT H6 CLOSING: n=466, net mean -0.5685, OOS net mean -0.5931, REJECTED
- SHORT H6 MIDDAY: n=2303, net mean -0.5906, OOS net mean -0.6032, REJECTED
- SHORT H6 MORNING: n=279, net mean -0.5845, OOS net mean -0.6431, REJECTED
- SHORT H6 OPENING: n=1349, net mean -0.5854, OOS net mean -0.5915, REJECTED
- SHORT H12 MIDDAY: n=2061, net mean -0.5841, OOS net mean -0.5943, REJECTED
- SHORT H12 MORNING: n=240, net mean -0.5433, OOS net mean -0.5994, REJECTED
- SHORT H12 OPENING: n=1349, net mean -0.5843, OOS net mean -0.5893, REJECTED

### range_contraction (1, RANGE_CONTRACTION)

ATR(5)/ATR(20) state turns CONTRACTING; direction of the 12-bar rolling return.

**LONG / 6 bars — REJECTED** (n=4,324; evidence `EV-76f0fd9f50414cba` v1)

- Gross forward %: mean -0.0020, median 0.0025, p10 -0.1859, p25 -0.0836, p75 0.0834, p90 0.1707
- Net forward %: mean -0.6020, median -0.5975, p10 -0.7857, p25 -0.6835, p75 -0.5167, p90 -0.4295
- MFE %: mean 0.1124, median 0.0809, p10 0.0134, p25 0.0366, p75 0.1490, p90 0.2372
- MAE %: mean 0.1235, median 0.0862, p10 0.0113, p25 0.0370, p75 0.1623, p90 0.2786
- Exclusions: {'NO_ENTRY_BAR': 504, 'OVERLAPPING_WINDOW': 977, 'TRUNCATED_WINDOW': 445}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.605289, 'negative': 2943, 'positive': 13, 'sample_count': 2956, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.595002, 'negative': 1362, 'positive': 6, 'sample_count': 1368, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.605289 (expected sign +1); out_of_sample_direction: OOS mean -0.595002 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=3,642; evidence `EV-ee46b829526f4f30` v1)

- Gross forward %: mean -0.0015, median 0.0054, p10 -0.2596, p25 -0.1158, p75 0.1173, p90 0.2570
- Net forward %: mean -0.6015, median -0.5946, p10 -0.8594, p25 -0.7157, p75 -0.4828, p90 -0.3432
- MFE %: mean 0.1586, median 0.1155, p10 0.0192, p25 0.0517, p75 0.2098, p90 0.3433
- MAE %: mean 0.1743, median 0.1208, p10 0.0178, p25 0.0547, p75 0.2321, p90 0.3843
- Exclusions: {'NO_ENTRY_BAR': 504, 'OVERLAPPING_WINDOW': 1777, 'TRUNCATED_WINDOW': 879}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.606228, 'negative': 2474, 'positive': 31, 'sample_count': 2505, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.591172, 'negative': 1124, 'positive': 13, 'sample_count': 1137, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.606228 (expected sign +1); out_of_sample_direction: OOS mean -0.591172 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=3,513; evidence `EV-9e1bd67433614330` v1)

- Gross forward %: mean 0.0089, median 0.0013, p10 -0.1852, p25 -0.0832, p75 0.0873, p90 0.2052
- Net forward %: mean -0.5911, median -0.5987, p10 -0.7854, p25 -0.6833, p75 -0.5126, p90 -0.3946
- MFE %: mean 0.1333, median 0.0879, p10 0.0127, p25 0.0382, p75 0.1740, p90 0.2972
- MAE %: mean 0.1194, median 0.0836, p10 0.0113, p25 0.0368, p75 0.1601, p90 0.2572
- Exclusions: {'NO_ENTRY_BAR': 504, 'OVERLAPPING_WINDOW': 977, 'TRUNCATED_WINDOW': 445}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.587407, 'negative': 2385, 'positive': 27, 'sample_count': 2412, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.59905, 'negative': 1098, 'positive': 3, 'sample_count': 1101, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.587407 (expected sign +1); out_of_sample_direction: OOS mean -0.59905 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=2,961; evidence `EV-8c8c6306087c476a` v1)

- Gross forward %: mean 0.0100, median -0.0012, p10 -0.2433, p25 -0.1089, p75 0.1244, p90 0.2776
- Net forward %: mean -0.5900, median -0.6012, p10 -0.8435, p25 -0.7090, p75 -0.4755, p90 -0.3222
- MFE %: mean 0.1891, median 0.1273, p10 0.0208, p25 0.0563, p75 0.2497, p90 0.4232
- MAE %: mean 0.1674, median 0.1172, p10 0.0178, p25 0.0525, p75 0.2134, p90 0.3460
- Exclusions: {'NO_ENTRY_BAR': 504, 'OVERLAPPING_WINDOW': 1777, 'TRUNCATED_WINDOW': 879}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.589833, 'negative': 2002, 'positive': 47, 'sample_count': 2049, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.590403, 'negative': 903, 'positive': 9, 'sample_count': 912, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.589833 (expected sign +1); out_of_sample_direction: OOS mean -0.590403 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=39, net mean -0.6591, OOS net mean -0.8114, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=90, net mean -0.5968, OOS net mean -0.6003, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=216, net mean -0.5952, OOS net mean -0.5751, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.4093, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=1, net mean -0.8762, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=24, net mean -0.5580, OOS net mean -0.5725, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=14, net mean -0.5703, OOS net mean -0.7376, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=62, net mean -0.5988, OOS net mean -0.5989, REJECTED
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=92, net mean -0.6003, OOS net mean -0.4870, REJECTED
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=61, net mean -0.5574, OOS net mean -0.5942, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=LOW: n=2, net mean -0.4585, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=44, net mean -0.5845, OOS net mean -0.5261, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=214, net mean -0.5833, OOS net mean -0.5884, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=503, net mean -0.5981, OOS net mean -0.5981, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=853, net mean -0.6050, OOS net mean -0.5956, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=89, net mean -0.5870, OOS net mean -0.5745, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=245, net mean -0.6040, OOS net mean -0.6103, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=294, net mean -0.5901, OOS net mean -0.5891, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.6450, OOS net mean -0.6972, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=68, net mean -0.6361, OOS net mean -0.6605, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=141, net mean -0.6201, OOS net mean -0.5874, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=14, net mean -0.6913, OOS net mean -0.7653, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=112, net mean -0.6004, OOS net mean -0.5794, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=128, net mean -0.5984, OOS net mean -0.5700, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=17, net mean -0.6531, OOS net mean -0.5257, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=713, net mean -0.6066, OOS net mean -0.6046, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=274, net mean -0.6146, OOS net mean -0.5742, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=37, net mean -0.5835, OOS net mean -0.7485, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=68, net mean -0.6069, OOS net mean -0.5935, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=188, net mean -0.6094, OOS net mean -0.6100, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=3, net mean 0.4421, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=1, net mean -0.9347, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=18, net mean -0.5648, OOS net mean -0.5434, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=13, net mean -0.5992, OOS net mean -0.8644, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=49, net mean -0.5921, OOS net mean -0.5723, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=82, net mean -0.6033, OOS net mean -0.5262, REJECTED
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=61, net mean -0.5947, OOS net mean -0.6627, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=LOW: n=1, net mean -0.7221, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=39, net mean -0.5533, OOS net mean -0.4947, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=207, net mean -0.5976, OOS net mean -0.6496, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=408, net mean -0.5909, OOS net mean -0.5923, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=729, net mean -0.5967, OOS net mean -0.5620, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=89, net mean -0.6036, OOS net mean -0.6352, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=203, net mean -0.5899, OOS net mean -0.5902, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=252, net mean -0.6017, OOS net mean -0.5959, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.7779, OOS net mean -0.7136, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=53, net mean -0.6646, OOS net mean -0.7074, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=111, net mean -0.5920, OOS net mean -0.6285, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=13, net mean -0.7688, OOS net mean -0.7798, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=82, net mean -0.5850, OOS net mean -0.5292, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=108, net mean -0.6271, OOS net mean -0.5908, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=16, net mean -0.6662, OOS net mean -0.7448, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=559, net mean -0.6066, OOS net mean -0.6113, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=241, net mean -0.6178, OOS net mean -0.5490, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=89, net mean -0.5205, OOS net mean -0.6599, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=249, net mean -0.6003, OOS net mean -0.6054, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=536, net mean -0.6008, OOS net mean -0.6033, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=39, net mean -0.5553, OOS net mean -0.4967, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=36, net mean -0.6014, OOS net mean -0.6021, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=24, net mean -0.5716, OOS net mean -0.7238, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=172, net mean -0.5936, OOS net mean -0.5952, REJECTED
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=209, net mean -0.5836, OOS net mean -0.5766, REJECTED
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=10, net mean -0.4617, OOS net mean -0.5749, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=12, net mean -0.5966, OOS net mean -0.6694, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=59, net mean -0.5703, OOS net mean -0.4667, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=109, net mean -0.6046, OOS net mean -0.5695, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=381, net mean -0.5905, OOS net mean -0.6071, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=15, net mean -0.6788, OOS net mean -0.4275, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=81, net mean -0.6091, OOS net mean -0.6088, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=152, net mean -0.5753, OOS net mean -0.6213, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.2655, OOS net mean -0.2523, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=59, net mean -0.6137, OOS net mean -0.6067, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=140, net mean -0.5922, OOS net mean -0.5869, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=12, net mean -0.5935, OOS net mean -0.7261, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=65, net mean -0.5734, OOS net mean -0.5658, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=201, net mean -0.5948, OOS net mean -0.6096, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=10, net mean -0.7024, OOS net mean -0.3944, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=569, net mean -0.5988, OOS net mean -0.5938, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=273, net mean -0.5879, OOS net mean -0.6376, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=83, net mean -0.6553, OOS net mean -0.6910, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=193, net mean -0.5847, OOS net mean -0.5727, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=455, net mean -0.5926, OOS net mean -0.6154, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=38, net mean -0.5288, OOS net mean -0.3552, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=27, net mean -0.5866, OOS net mean -0.6605, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=24, net mean -0.5686, OOS net mean -0.5928, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=139, net mean -0.5753, OOS net mean -0.5604, REJECTED
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=179, net mean -0.5990, OOS net mean -0.5906, REJECTED
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=8, net mean -0.7222, OOS net mean -0.7226, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=10, net mean -0.6337, OOS net mean -0.7524, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=52, net mean -0.5142, OOS net mean -0.1633, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=84, net mean -0.6035, OOS net mean -0.5635, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=327, net mean -0.6083, OOS net mean -0.6497, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=15, net mean -0.7301, OOS net mean -0.6989, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=65, net mean -0.6244, OOS net mean -0.6587, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=136, net mean -0.5530, OOS net mean -0.5750, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.2817, OOS net mean -0.1983, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=47, net mean -0.6215, OOS net mean -0.6435, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=116, net mean -0.5809, OOS net mean -0.5501, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=11, net mean -0.5584, OOS net mean -0.7233, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=55, net mean -0.5516, OOS net mean -0.5775, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=174, net mean -0.5910, OOS net mean -0.6212, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=10, net mean -0.7202, OOS net mean -0.2100, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=468, net mean -0.5953, OOS net mean -0.5803, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=234, net mean -0.5699, OOS net mean -0.6033, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=232, net mean -0.5971, OOS net mean -0.5597, REJECTED
- LONG H6 MIDDAY: n=1806, net mean -0.6016, OOS net mean -0.5984, REJECTED
- LONG H6 MORNING: n=2051, net mean -0.6057, OOS net mean -0.5962, REJECTED
- LONG H6 OPENING: n=235, net mean -0.5788, OOS net mean -0.5816, REJECTED
- LONG H12 MIDDAY: n=1587, net mean -0.5978, OOS net mean -0.5875, REJECTED
- LONG H12 MORNING: n=1820, net mean -0.6075, OOS net mean -0.5957, REJECTED
- LONG H12 OPENING: n=235, net mean -0.5802, OOS net mean -0.5806, REJECTED
- SHORT H6 CLOSING: n=162, net mean -0.6128, OOS net mean -0.6497, REJECTED
- SHORT H6 MIDDAY: n=1425, net mean -0.5938, OOS net mean -0.5950, REJECTED
- SHORT H6 MORNING: n=1864, net mean -0.5876, OOS net mean -0.5972, REJECTED
- SHORT H6 OPENING: n=62, net mean -0.5743, OOS net mean -0.7353, EXPLORATORY
- SHORT H12 MIDDAY: n=1242, net mean -0.5884, OOS net mean -0.5832, REJECTED
- SHORT H12 MORNING: n=1657, net mean -0.5856, OOS net mean -0.5962, REJECTED
- SHORT H12 OPENING: n=62, net mean -0.7404, OOS net mean -0.6449, EXPLORATORY

### volatility_shift_high (1, VOLATILITY)

Trailing ATR% percentile regime moves into HIGH; direction of the 12-bar rolling return.

**LONG / 6 bars — REJECTED** (n=1,584; evidence `EV-7392a550d82a4804` v1)

- Gross forward %: mean 0.0008, median 0.0116, p10 -0.2433, p25 -0.1085, p75 0.1316, p90 0.2462
- Net forward %: mean -0.5992, median -0.5884, p10 -0.8431, p25 -0.7083, p75 -0.4686, p90 -0.3541
- MFE %: mean 0.1612, median 0.1234, p10 0.0244, p25 0.0607, p75 0.2236, p90 0.3301
- MAE %: mean 0.1652, median 0.1120, p10 0.0112, p25 0.0484, p75 0.2214, p90 0.3643
- Exclusions: {'NO_ENTRY_BAR': 29, 'OVERLAPPING_WINDOW': 274, 'TRUNCATED_WINDOW': 363}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.599973, 'negative': 1102, 'positive': 9, 'sample_count': 1111, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.597293, 'negative': 470, 'positive': 3, 'sample_count': 473, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.599973 (expected sign +1); out_of_sample_direction: OOS mean -0.597293 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=1,364; evidence `EV-dd382c5369f34d6b` v1)

- Gross forward %: mean -0.0009, median 0.0090, p10 -0.3430, p25 -0.1533, p75 0.1789, p90 0.3314
- Net forward %: mean -0.6009, median -0.5910, p10 -0.9427, p25 -0.7532, p75 -0.4213, p90 -0.2690
- MFE %: mean 0.2087, median 0.1632, p10 0.0297, p25 0.0769, p75 0.2832, p90 0.4445
- MAE %: mean 0.2254, median 0.1617, p10 0.0192, p25 0.0673, p75 0.3038, p90 0.4944
- Exclusions: {'NO_ENTRY_BAR': 29, 'OVERLAPPING_WINDOW': 357, 'TRUNCATED_WINDOW': 766}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.60134, 'negative': 931, 'positive': 21, 'sample_count': 952, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.599769, 'negative': 404, 'positive': 8, 'sample_count': 412, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.60134 (expected sign +1); out_of_sample_direction: OOS mean -0.599769 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=1,652; evidence `EV-cbcc8b900fe449f3` v1)

- Gross forward %: mean 0.0199, median 0.0110, p10 -0.2565, p25 -0.1156, p75 0.1438, p90 0.2957
- Net forward %: mean -0.5801, median -0.5890, p10 -0.8568, p25 -0.7157, p75 -0.4560, p90 -0.3041
- MFE %: mean 0.2039, median 0.1384, p10 0.0213, p25 0.0647, p75 0.2724, p90 0.4317
- MAE %: mean 0.1658, median 0.1172, p10 0.0163, p25 0.0563, p75 0.2164, p90 0.3533
- Exclusions: {'NO_ENTRY_BAR': 29, 'OVERLAPPING_WINDOW': 274, 'TRUNCATED_WINDOW': 363}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.577699, 'negative': 1162, 'positive': 29, 'sample_count': 1191, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.586396, 'negative': 460, 'positive': 1, 'sample_count': 461, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.577699 (expected sign +1); out_of_sample_direction: OOS mean -0.586396 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=1,386; evidence `EV-7e4e20ba9258418b` v1)

- Gross forward %: mean 0.0173, median -0.0001, p10 -0.3474, p25 -0.1675, p75 0.1991, p90 0.4083
- Net forward %: mean -0.5827, median -0.6001, p10 -0.9478, p25 -0.7677, p75 -0.4007, p90 -0.1913
- MFE %: mean 0.2733, median 0.1896, p10 0.0314, p25 0.0858, p75 0.3631, p90 0.5731
- MAE %: mean 0.2248, median 0.1580, p10 0.0256, p25 0.0727, p75 0.2962, p90 0.4836
- Exclusions: {'NO_ENTRY_BAR': 29, 'OVERLAPPING_WINDOW': 357, 'TRUNCATED_WINDOW': 766}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.580694, 'negative': 938, 'positive': 50, 'sample_count': 988, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.587705, 'negative': 391, 'positive': 7, 'sample_count': 398, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.580694 (expected sign +1); out_of_sample_direction: OOS mean -0.587705 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=7, net mean -0.6654, OOS net mean -0.6487, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=13, net mean -0.6448, OOS net mean -0.6367, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=79, net mean -0.5871, OOS net mean -0.6307, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.8995, OOS net mean -0.2036, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=15, net mean -0.6045, OOS net mean -0.5008, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.3359, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=5, net mean -0.6288, OOS net mean -0.7166, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=38, net mean -0.6024, OOS net mean -0.5190, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.6425, OOS net mean -0.7334, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=18, net mean -0.6530, OOS net mean -0.7316, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=335, net mean -0.5737, OOS net mean -0.5743, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=99, net mean -0.6260, OOS net mean -0.6209, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=684, net mean -0.6075, OOS net mean -0.6110, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=6, net mean -0.5295, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=14, net mean -0.5501, OOS net mean -0.5385, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=56, net mean -0.5955, OOS net mean -0.6062, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=2, net mean -0.7393, OOS net mean -, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=5, net mean -0.5501, OOS net mean -0.5251, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=37, net mean -0.5420, OOS net mean -0.4867, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.6737, OOS net mean -0.4974, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=11, net mean -0.6473, OOS net mean -0.6595, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=69, net mean -0.6185, OOS net mean -0.6276, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -0.5414, OOS net mean -0.5414, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=30, net mean -0.5936, OOS net mean -0.5694, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=43, net mean -0.5836, OOS net mean -0.5229, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=4, net mean -0.9274, OOS net mean -0.8011, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=9, net mean -0.6987, OOS net mean -0.7106, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=58, net mean -0.5919, OOS net mean -0.6330, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=2, net mean 0.1407, OOS net mean 0.1407, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=15, net mean -0.5819, OOS net mean -0.4235, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.6054, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.7748, OOS net mean -0.8626, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=30, net mean -0.5678, OOS net mean -0.4229, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=1, net mean -0.2552, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=13, net mean -0.6249, OOS net mean -0.5464, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=328, net mean -0.5737, OOS net mean -0.5815, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=81, net mean -0.5981, OOS net mean -0.6328, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=589, net mean -0.6193, OOS net mean -0.6262, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.8087, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=11, net mean -0.5323, OOS net mean -0.5460, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=42, net mean -0.5986, OOS net mean -0.5451, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=4, net mean -0.5906, OOS net mean -0.5896, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=27, net mean -0.5124, OOS net mean -0.4329, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.6770, OOS net mean -0.3019, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=10, net mean -0.7103, OOS net mean -0.7278, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=64, net mean -0.6179, OOS net mean -0.6462, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=25, net mean -0.6061, OOS net mean -0.5874, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=31, net mean -0.5345, OOS net mean -0.4914, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=218, net mean -0.6091, OOS net mean -0.5644, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=142, net mean -0.5739, OOS net mean -0.5515, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=839, net mean -0.5774, OOS net mean -0.5994, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.4927, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=20, net mean -0.5334, OOS net mean -0.6415, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.4492, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=11, net mean -0.5297, OOS net mean -0.4969, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=58, net mean -0.5844, OOS net mean -0.5891, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=6, net mean -0.7021, OOS net mean -0.5707, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=10, net mean -0.6782, OOS net mean -0.7448, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.3509, OOS net mean -0.6532, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=6, net mean -0.5232, OOS net mean -0.5320, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=54, net mean -0.6437, OOS net mean -0.7004, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.6002, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.4812, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=28, net mean -0.5732, OOS net mean -0.5558, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=9, net mean -0.6863, OOS net mean -0.2163, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=20, net mean -0.5911, OOS net mean -0.5947, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=74, net mean -0.5862, OOS net mean -0.5871, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=4, net mean -0.7720, OOS net mean -0.7266, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=6, net mean -0.5440, OOS net mean -0.5307, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=44, net mean -0.5328, OOS net mean -0.4927, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=26, net mean -0.5423, OOS net mean -0.5733, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=49, net mean -0.5390, OOS net mean -0.6124, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=211, net mean -0.6351, OOS net mean -0.5249, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=125, net mean -0.5708, OOS net mean -0.5626, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=695, net mean -0.5764, OOS net mean -0.6053, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=8, net mean -0.5312, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=17, net mean -0.5525, OOS net mean -0.7374, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.3839, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=8, net mean -0.5672, OOS net mean -0.5858, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=44, net mean -0.5593, OOS net mean -0.5705, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=5, net mean -0.7705, OOS net mean -0.7009, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=10, net mean -0.7448, OOS net mean -0.8185, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=8, net mean -0.4169, OOS net mean -0.7100, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=6, net mean -0.5830, OOS net mean -0.4654, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=40, net mean -0.6248, OOS net mean -0.6983, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean 1.7113, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=3, net mean -0.6287, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=24, net mean -0.5642, OOS net mean -0.4751, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=8, net mean -0.7724, OOS net mean -0.2458, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=15, net mean -0.5763, OOS net mean -0.5837, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=58, net mean -0.6056, OOS net mean -0.6068, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=4, net mean -0.8546, OOS net mean -0.6985, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=6, net mean -0.5608, OOS net mean -0.5046, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=34, net mean -0.5511, OOS net mean -0.5359, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=20, net mean -0.5103, OOS net mean -0.4342, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=33, net mean -0.4616, OOS net mean -0.6732, EXPLORATORY

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=150, net mean -0.5946, OOS net mean -0.5508, REJECTED
- LONG H6 MIDDAY: n=341, net mean -0.5965, OOS net mean -0.5815, REJECTED
- LONG H6 MORNING: n=197, net mean -0.6111, OOS net mean -0.6139, REJECTED
- LONG H6 OPENING: n=896, net mean -0.5983, OOS net mean -0.6046, REJECTED
- LONG H12 MIDDAY: n=316, net mean -0.5879, OOS net mean -0.5834, REJECTED
- LONG H12 MORNING: n=152, net mean -0.6198, OOS net mean -0.6008, REJECTED
- LONG H12 OPENING: n=896, net mean -0.6022, OOS net mean -0.6050, REJECTED
- SHORT H6 CLOSING: n=202, net mean -0.5682, OOS net mean -0.5408, REJECTED
- SHORT H6 MIDDAY: n=599, net mean -0.5742, OOS net mean -0.5848, REJECTED
- SHORT H6 MORNING: n=238, net mean -0.5802, OOS net mean -0.6112, REJECTED
- SHORT H6 OPENING: n=613, net mean -0.5899, OOS net mean -0.5859, REJECTED
- SHORT H12 MIDDAY: n=555, net mean -0.5800, OOS net mean -0.5750, REJECTED
- SHORT H12 MORNING: n=218, net mean -0.5804, OOS net mean -0.5972, REJECTED
- SHORT H12 OPENING: n=613, net mean -0.5860, OOS net mean -0.5925, REJECTED

### momentum_ignition (1, MOMENTUM)

12-bar rolling return changes sign with acceleration in the same direction.

**LONG / 6 bars — REJECTED** (n=6,660; evidence `EV-32e71408b5be45a7` v1)

- Gross forward %: mean -0.0062, median -0.0013, p10 -0.2098, p25 -0.0943, p75 0.0883, p90 0.1928
- Net forward %: mean -0.6062, median -0.6013, p10 -0.8096, p25 -0.6942, p75 -0.5118, p90 -0.4074
- MFE %: mean 0.1254, median 0.0859, p10 0.0126, p25 0.0383, p75 0.1656, p90 0.2705
- MAE %: mean 0.1356, median 0.0919, p10 0.0133, p25 0.0392, p75 0.1798, p90 0.3019
- Exclusions: {'NO_ENTRY_BAR': 204, 'OVERLAPPING_WINDOW': 3274, 'TRUNCATED_WINDOW': 1229}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.607215, 'negative': 4605, 'positive': 35, 'sample_count': 4640, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.603959, 'negative': 2014, 'positive': 6, 'sample_count': 2020, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.607215 (expected sign +1); out_of_sample_direction: OOS mean -0.603959 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=4,934; evidence `EV-01b3a31389be41d4` v1)

- Gross forward %: mean -0.0058, median 0.0009, p10 -0.2914, p25 -0.1328, p75 0.1261, p90 0.2740
- Net forward %: mean -0.6058, median -0.5991, p10 -0.8911, p25 -0.7327, p75 -0.4740, p90 -0.3263
- MFE %: mean 0.1771, median 0.1227, p10 0.0194, p25 0.0561, p75 0.2275, p90 0.3858
- MAE %: mean 0.1950, median 0.1334, p10 0.0207, p25 0.0579, p75 0.2594, p90 0.4318
- Exclusions: {'NO_ENTRY_BAR': 204, 'OVERLAPPING_WINDOW': 5297, 'TRUNCATED_WINDOW': 2703}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.605191, 'negative': 3381, 'positive': 60, 'sample_count': 3441, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.607245, 'negative': 1475, 'positive': 18, 'sample_count': 1493, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.605191 (expected sign +1); out_of_sample_direction: OOS mean -0.607245 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=6,875; evidence `EV-2ee04a1d1f2d4ce9` v1)

- Gross forward %: mean 0.0057, median -0.0070, p10 -0.1850, p25 -0.0914, p75 0.0870, p90 0.2154
- Net forward %: mean -0.5943, median -0.6070, p10 -0.7852, p25 -0.6915, p75 -0.5129, p90 -0.3844
- MFE %: mean 0.1380, median 0.0881, p10 0.0115, p25 0.0360, p75 0.1808, p90 0.3166
- MAE %: mean 0.1202, median 0.0868, p10 0.0129, p25 0.0399, p75 0.1554, p90 0.2635
- Exclusions: {'NO_ENTRY_BAR': 204, 'OVERLAPPING_WINDOW': 3274, 'TRUNCATED_WINDOW': 1229}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.592223, 'negative': 4675, 'positive': 61, 'sample_count': 4736, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.598931, 'negative': 2128, 'positive': 11, 'sample_count': 2139, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.592223 (expected sign +1); out_of_sample_direction: OOS mean -0.598931 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=5,104; evidence `EV-d499ad83699040aa` v1)

- Gross forward %: mean 0.0027, median -0.0123, p10 -0.2715, p25 -0.1279, p75 0.1226, p90 0.2990
- Net forward %: mean -0.5973, median -0.6123, p10 -0.8718, p25 -0.7281, p75 -0.4773, p90 -0.3007
- MFE %: mean 0.1955, median 0.1278, p10 0.0183, p25 0.0526, p75 0.2556, p90 0.4385
- MAE %: mean 0.1740, median 0.1233, p10 0.0201, p25 0.0569, p75 0.2221, p90 0.3667
- Exclusions: {'NO_ENTRY_BAR': 204, 'OVERLAPPING_WINDOW': 5297, 'TRUNCATED_WINDOW': 2703}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.595622, 'negative': 3418, 'positive': 107, 'sample_count': 3525, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.601001, 'negative': 1561, 'positive': 18, 'sample_count': 1579, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.595622 (expected sign +1); out_of_sample_direction: OOS mean -0.601001 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=75, net mean -0.6354, OOS net mean -0.5506, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=255, net mean -0.6104, OOS net mean -0.6081, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=557, net mean -0.6207, OOS net mean -0.6205, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=31, net mean -0.6142, OOS net mean -0.5050, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=1, net mean -0.7110, OOS net mean -, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=61, net mean -0.5872, OOS net mean -0.5816, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=15, net mean -0.7618, OOS net mean -0.5848, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=248, net mean -0.6053, OOS net mean -0.6183, REJECTED
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=297, net mean -0.5641, OOS net mean -0.5423, REJECTED
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=2, net mean -0.5552, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=15, net mean -0.6172, OOS net mean -0.5253, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=332, net mean -0.6030, OOS net mean -0.6575, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=728, net mean -0.6010, OOS net mean -0.6022, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=1559, net mean -0.6152, OOS net mean -0.6054, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.3956, OOS net mean -0.2123, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=139, net mean -0.6073, OOS net mean -0.6036, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=117, net mean -0.6109, OOS net mean -0.6245, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=5, net mean -0.5198, OOS net mean -0.7288, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=54, net mean -0.5758, OOS net mean -0.5686, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=80, net mean -0.6119, OOS net mean -0.5685, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=24, net mean -0.6729, OOS net mean -0.7497, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=311, net mean -0.5981, OOS net mean -0.5934, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=356, net mean -0.6087, OOS net mean -0.6292, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=3, net mean -0.6462, OOS net mean -0.6881, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=1054, net mean -0.6004, OOS net mean -0.6031, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=333, net mean -0.6045, OOS net mean -0.5942, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=47, net mean -0.5719, OOS net mean -0.5462, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=145, net mean -0.5852, OOS net mean -0.5814, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=341, net mean -0.6246, OOS net mean -0.6360, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=24, net mean -0.5058, OOS net mean -0.2308, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=40, net mean -0.5813, OOS net mean -0.3780, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=10, net mean -0.6998, OOS net mean -0.4749, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=158, net mean -0.6023, OOS net mean -0.6324, REJECTED
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=203, net mean -0.5785, OOS net mean -0.6010, REJECTED
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.5448, OOS net mean -0.7214, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=12, net mean -0.6467, OOS net mean -0.5514, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=301, net mean -0.5750, OOS net mean -0.6281, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=579, net mean -0.5993, OOS net mean -0.6045, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=1274, net mean -0.6166, OOS net mean -0.6010, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=7, net mean -0.5677, OOS net mean -0.5821, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=111, net mean -0.6448, OOS net mean -0.6585, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=97, net mean -0.6117, OOS net mean -0.6737, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=4, net mean -0.4426, OOS net mean -, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=40, net mean -0.5739, OOS net mean -0.5559, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=49, net mean -0.6226, OOS net mean -0.4880, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=22, net mean -0.7018, OOS net mean -0.8591, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=229, net mean -0.5986, OOS net mean -0.5824, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=264, net mean -0.6316, OOS net mean -0.6783, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.6534, OOS net mean -0.7528, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=753, net mean -0.5986, OOS net mean -0.6122, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=219, net mean -0.6069, OOS net mean -0.5818, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=204, net mean -0.6046, OOS net mean -0.6088, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=924, net mean -0.5957, OOS net mean -0.6020, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1469, net mean -0.5893, OOS net mean -0.5913, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=3, net mean 0.3526, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=9, net mean -0.6232, OOS net mean -0.6452, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -1.5055, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=138, net mean -0.6041, OOS net mean -0.5580, REJECTED
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=117, net mean -0.5872, OOS net mean -0.5811, REJECTED
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=23, net mean -0.5215, OOS net mean -0.7162, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=55, net mean -0.6280, OOS net mean -0.6303, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=64, net mean -0.5512, OOS net mean -0.7366, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=298, net mean -0.6056, OOS net mean -0.6043, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=525, net mean -0.5987, OOS net mean -0.5877, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.6559, OOS net mean -0.2579, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=295, net mean -0.6076, OOS net mean -0.6133, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=251, net mean -0.5620, OOS net mean -0.6211, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=12, net mean -0.6942, OOS net mean -0.8707, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=377, net mean -0.5971, OOS net mean -0.5926, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=393, net mean -0.5965, OOS net mean -0.6049, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=2, net mean -0.4453, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=62, net mean -0.6013, OOS net mean -0.5682, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=92, net mean -0.5857, OOS net mean -0.5895, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.6379, OOS net mean -0.7397, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=1242, net mean -0.5924, OOS net mean -0.5964, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=306, net mean -0.6124, OOS net mean -0.6062, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=188, net mean -0.6102, OOS net mean -0.5799, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=741, net mean -0.5929, OOS net mean -0.6218, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1246, net mean -0.6020, OOS net mean -0.5915, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=2, net mean 0.1458, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=8, net mean -0.4720, OOS net mean -0.4735, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean 0.2178, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=114, net mean -0.6218, OOS net mean -0.5615, REJECTED
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=90, net mean -0.5467, OOS net mean -0.5855, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=20, net mean -0.6273, OOS net mean -0.6943, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=45, net mean -0.6160, OOS net mean -0.6531, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=41, net mean -0.6296, OOS net mean -0.8776, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=166, net mean -0.6072, OOS net mean -0.6075, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=302, net mean -0.5997, OOS net mean -0.5999, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.8678, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=180, net mean -0.5959, OOS net mean -0.6018, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=148, net mean -0.5729, OOS net mean -0.5934, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.6421, OOS net mean -0.5567, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=297, net mean -0.5903, OOS net mean -0.5897, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=292, net mean -0.6210, OOS net mean -0.6310, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=42, net mean -0.6074, OOS net mean -0.5530, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=68, net mean -0.5721, OOS net mean -0.6306, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.5596, OOS net mean -0.7660, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=875, net mean -0.5854, OOS net mean -0.5863, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=217, net mean -0.6154, OOS net mean -0.6264, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=580, net mean -0.6018, OOS net mean -0.5817, REJECTED
- LONG H6 MIDDAY: n=3498, net mean -0.6015, OOS net mean -0.6005, REJECTED
- LONG H6 MORNING: n=1807, net mean -0.6046, OOS net mean -0.6030, REJECTED
- LONG H6 OPENING: n=775, net mean -0.6347, OOS net mean -0.6375, REJECTED
- LONG H12 MIDDAY: n=2768, net mean -0.5966, OOS net mean -0.5917, REJECTED
- LONG H12 MORNING: n=1391, net mean -0.6071, OOS net mean -0.6149, REJECTED
- LONG H12 OPENING: n=775, net mean -0.6363, OOS net mean -0.6455, REJECTED
- SHORT H6 CLOSING: n=578, net mean -0.5828, OOS net mean -0.6167, REJECTED
- SHORT H6 MIDDAY: n=3513, net mean -0.5972, OOS net mean -0.5978, REJECTED
- SHORT H6 MORNING: n=2181, net mean -0.5906, OOS net mean -0.5981, REJECTED
- SHORT H6 OPENING: n=603, net mean -0.6021, OOS net mean -0.5924, REJECTED
- SHORT H12 MIDDAY: n=2795, net mean -0.6016, OOS net mean -0.6035, REJECTED
- SHORT H12 MORNING: n=1706, net mean -0.5881, OOS net mean -0.6012, REJECTED
- SHORT H12 OPENING: n=603, net mean -0.6030, OOS net mean -0.5904, REJECTED

### pullback_recovery (1, PULLBACK_RECOVERY)

Within a confirmed trend, >= 3 consecutive counter-trend closes followed by a with-trend close.

**LONG / 6 bars — REJECTED** (n=3,263; evidence `EV-c988a5f07c36475c` v1)

- Gross forward %: mean -0.0026, median 0.0039, p10 -0.2075, p25 -0.0910, p75 0.0914, p90 0.1888
- Net forward %: mean -0.6026, median -0.5961, p10 -0.8073, p25 -0.6909, p75 -0.5087, p90 -0.4114
- MFE %: mean 0.1198, median 0.0859, p10 0.0139, p25 0.0414, p75 0.1572, p90 0.2547
- MAE %: mean 0.1347, median 0.0902, p10 0.0110, p25 0.0356, p75 0.1813, p90 0.3036
- Exclusions: {'NO_ENTRY_BAR': 98, 'OVERLAPPING_WINDOW': 297, 'TRUNCATED_WINDOW': 468}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.604534, 'negative': 2265, 'positive': 9, 'sample_count': 2274, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.598044, 'negative': 985, 'positive': 4, 'sample_count': 989, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.604534 (expected sign +1); out_of_sample_direction: OOS mean -0.598044 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=2,769; evidence `EV-b7aff5106e674a7a` v1)

- Gross forward %: mean -0.0002, median 0.0055, p10 -0.2830, p25 -0.1296, p75 0.1297, p90 0.2606
- Net forward %: mean -0.6002, median -0.5945, p10 -0.8827, p25 -0.7295, p75 -0.4705, p90 -0.3396
- MFE %: mean 0.1725, median 0.1215, p10 0.0222, p25 0.0590, p75 0.2214, p90 0.3639
- MAE %: mean 0.1880, median 0.1307, p10 0.0155, p25 0.0500, p75 0.2524, p90 0.4229
- Exclusions: {'NO_ENTRY_BAR': 98, 'OVERLAPPING_WINDOW': 681, 'TRUNCATED_WINDOW': 1064}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.603778, 'negative': 1887, 'positive': 35, 'sample_count': 1922, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.591997, 'negative': 836, 'positive': 11, 'sample_count': 847, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.603778 (expected sign +1); out_of_sample_direction: OOS mean -0.591997 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=3,136; evidence `EV-16c64152de474db0` v1)

- Gross forward %: mean -0.0090, median -0.0090, p10 -0.2114, p25 -0.0984, p75 0.0812, p90 0.2044
- Net forward %: mean -0.6090, median -0.6091, p10 -0.8116, p25 -0.6985, p75 -0.5187, p90 -0.3954
- MFE %: mean 0.1304, median 0.0865, p10 0.0137, p25 0.0413, p75 0.1686, p90 0.2928
- MAE %: mean 0.1347, median 0.0909, p10 0.0147, p25 0.0418, p75 0.1755, p90 0.2958
- Exclusions: {'NO_ENTRY_BAR': 98, 'OVERLAPPING_WINDOW': 297, 'TRUNCATED_WINDOW': 468}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.608599, 'negative': 2202, 'positive': 13, 'sample_count': 2215, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.609949, 'negative': 918, 'positive': 3, 'sample_count': 921, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.608599 (expected sign +1); out_of_sample_direction: OOS mean -0.609949 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=2,650; evidence `EV-ffc15182cb1e4a14` v1)

- Gross forward %: mean -0.0047, median -0.0036, p10 -0.2831, p25 -0.1294, p75 0.1253, p90 0.2792
- Net forward %: mean -0.6047, median -0.6037, p10 -0.8834, p25 -0.7295, p75 -0.4746, p90 -0.3205
- MFE %: mean 0.1896, median 0.1290, p10 0.0231, p25 0.0590, p75 0.2454, p90 0.4134
- MAE %: mean 0.1866, median 0.1264, p10 0.0208, p25 0.0583, p75 0.2450, p90 0.3960
- Exclusions: {'NO_ENTRY_BAR': 98, 'OVERLAPPING_WINDOW': 681, 'TRUNCATED_WINDOW': 1064}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.604873, 'negative': 1830, 'positive': 57, 'sample_count': 1887, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.604252, 'negative': 758, 'positive': 5, 'sample_count': 763, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.604873 (expected sign +1); out_of_sample_direction: OOS mean -0.604252 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=136, net mean -0.5757, OOS net mean -0.6093, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=643, net mean -0.6085, OOS net mean -0.6258, REJECTED
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=1095, net mean -0.6159, OOS net mean -0.5980, REJECTED
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=6, net mean -0.7170, OOS net mean -0.6586, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=2, net mean -0.5260, OOS net mean -0.5586, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=14, net mean -0.5211, OOS net mean -0.7009, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=6, net mean -0.7934, OOS net mean -0.6130, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=227, net mean -0.5890, OOS net mean -0.5749, REJECTED
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=182, net mean -0.5909, OOS net mean -0.5620, REJECTED
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=7, net mean -0.6779, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=4, net mean -0.5689, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=39, net mean -0.5904, OOS net mean -0.6258, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=24, net mean -0.6113, OOS net mean -0.5857, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=85, net mean -0.5991, OOS net mean -0.5810, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.7002, OOS net mean -, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=5, net mean -0.5290, OOS net mean -0.5231, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=19, net mean -0.5572, OOS net mean -0.5703, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=6, net mean -0.4604, OOS net mean -0.1580, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=33, net mean -0.6506, OOS net mean -0.6619, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=31, net mean -0.5856, OOS net mean -0.5558, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=4, net mean -0.0516, OOS net mean -0.6386, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=41, net mean -0.5642, OOS net mean -0.5804, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=84, net mean -0.5619, OOS net mean -0.5680, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.5095, OOS net mean -0.6761, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=438, net mean -0.5991, OOS net mean -0.5917, REJECTED
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=116, net mean -0.6005, OOS net mean -0.5580, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=119, net mean -0.6002, OOS net mean -0.6170, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=546, net mean -0.6114, OOS net mean -0.6224, REJECTED
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=904, net mean -0.6116, OOS net mean -0.5848, REJECTED
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=6, net mean -0.9043, OOS net mean -0.3784, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=LOW: n=1, net mean -0.5492, OOS net mean -, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=12, net mean -0.5355, OOS net mean -0.7125, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.7084, OOS net mean -0.7009, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=189, net mean -0.5935, OOS net mean -0.5991, REJECTED
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=148, net mean -0.5857, OOS net mean -0.5135, REJECTED
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=7, net mean -0.7128, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=4, net mean -0.6141, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=39, net mean -0.5703, OOS net mean -0.6817, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=23, net mean -0.6245, OOS net mean -0.6015, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=75, net mean -0.6022, OOS net mean -0.6162, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.6583, OOS net mean -, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=5, net mean -0.4732, OOS net mean -0.4710, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=18, net mean -0.4945, OOS net mean -0.5871, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=6, net mean -0.4620, OOS net mean 0.1412, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=26, net mean -0.6279, OOS net mean -0.6348, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=25, net mean -0.6114, OOS net mean -0.6216, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=3, net mean 0.7198, OOS net mean -0.6900, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=35, net mean -0.5215, OOS net mean -0.5446, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=74, net mean -0.5356, OOS net mean -0.5761, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=8, net mean -0.6027, OOS net mean -0.6020, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=383, net mean -0.6022, OOS net mean -0.5899, REJECTED
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=100, net mean -0.5763, OOS net mean -0.5286, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=33, net mean -0.5814, OOS net mean -0.5229, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=16, net mean -0.5802, OOS net mean -0.5687, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=81, net mean -0.6014, OOS net mean -0.6069, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=15, net mean -0.5629, OOS net mean -0.4490, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=2, net mean -0.7411, OOS net mean -0.6206, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -1.2734, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=3, net mean -0.6343, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=20, net mean -0.5993, OOS net mean -0.6552, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=11, net mean -0.8440, OOS net mean -0.9839, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=12, net mean -0.7034, OOS net mean -0.7108, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=173, net mean -0.6549, OOS net mean -0.7025, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=598, net mean -0.6048, OOS net mean -0.6082, REJECTED
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=1127, net mean -0.6134, OOS net mean -0.6219, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=11, net mean -0.6170, OOS net mean -0.5356, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=214, net mean -0.5888, OOS net mean -0.5781, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=207, net mean -0.6000, OOS net mean -0.6046, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=9, net mean -0.8139, OOS net mean -1.1720, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=25, net mean -0.5983, OOS net mean -0.5975, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=82, net mean -0.5799, OOS net mean -0.5770, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.5692, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=10, net mean -0.6470, OOS net mean -0.6005, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=51, net mean -0.6092, OOS net mean -0.6700, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=5, net mean -0.5595, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=306, net mean -0.5921, OOS net mean -0.6024, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=121, net mean -0.6072, OOS net mean -0.5915, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=32, net mean -0.6606, OOS net mean -0.4996, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=14, net mean -0.5681, OOS net mean -0.6174, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=64, net mean -0.6110, OOS net mean -0.6799, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=13, net mean -0.4809, OOS net mean -0.3441, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=1, net mean -0.9760, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=1, net mean -1.6532, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=3, net mean -0.5573, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=17, net mean -0.6150, OOS net mean -0.6349, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=8, net mean -0.7553, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=11, net mean -0.6034, OOS net mean -0.6156, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=157, net mean -0.7014, OOS net mean -0.7244, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=513, net mean -0.6031, OOS net mean -0.5900, REJECTED
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=934, net mean -0.6013, OOS net mean -0.6285, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=9, net mean -0.5928, OOS net mean -0.4114, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=185, net mean -0.5774, OOS net mean -0.5592, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=173, net mean -0.5950, OOS net mean -0.6116, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=6, net mean -0.5501, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=21, net mean -0.5533, OOS net mean -0.4349, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=68, net mean -0.5915, OOS net mean -0.5482, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=3, net mean -0.3598, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=8, net mean -0.6215, OOS net mean -0.6234, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=38, net mean -0.5822, OOS net mean -0.7004, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=4, net mean -0.4639, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=262, net mean -0.5971, OOS net mean -0.6066, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=105, net mean -0.5971, OOS net mean -0.6020, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=305, net mean -0.6028, OOS net mean -0.5872, REJECTED
- LONG H6 MIDDAY: n=1702, net mean -0.6035, OOS net mean -0.5969, REJECTED
- LONG H6 MORNING: n=939, net mean -0.6036, OOS net mean -0.5935, REJECTED
- LONG H6 OPENING: n=317, net mean -0.5946, OOS net mean -0.6228, REJECTED
- LONG H12 MIDDAY: n=1588, net mean -0.5997, OOS net mean -0.5908, REJECTED
- LONG H12 MORNING: n=864, net mean -0.6016, OOS net mean -0.5807, REJECTED
- LONG H12 OPENING: n=317, net mean -0.5989, OOS net mean -0.6231, REJECTED
- SHORT H6 CLOSING: n=263, net mean -0.6254, OOS net mean -0.6430, REJECTED
- SHORT H6 MIDDAY: n=1688, net mean -0.6108, OOS net mean -0.6074, REJECTED
- SHORT H6 MORNING: n=897, net mean -0.6027, OOS net mean -0.6076, REJECTED
- SHORT H6 OPENING: n=288, net mean -0.6030, OOS net mean -0.5983, REJECTED
- SHORT H12 MIDDAY: n=1538, net mean -0.6060, OOS net mean -0.6030, REJECTED
- SHORT H12 MORNING: n=824, net mean -0.6023, OOS net mean -0.6066, REJECTED
- SHORT H12 OPENING: n=288, net mean -0.6045, OOS net mean -0.6041, REJECTED

### opening_segment_continuation (1, TIME_OF_DAY)

At the close of the last OPENING-segment bar, direction of close versus the session open.

**LONG / 6 bars — REJECTED** (n=1,193; evidence `EV-e0dfeebc2bf946c8` v1)

- Gross forward %: mean -0.0081, median 0.0064, p10 -0.2339, p25 -0.1111, p75 0.1021, p90 0.2010
- Net forward %: mean -0.6080, median -0.5936, p10 -0.8336, p25 -0.7110, p75 -0.4981, p90 -0.3992
- MFE %: mean 0.1348, median 0.1018, p10 0.0147, p25 0.0433, p75 0.1857, p90 0.2904
- MAE %: mean 0.1476, median 0.1065, p10 0.0108, p25 0.0446, p75 0.2068, p90 0.3410
- Exclusions: {'NO_ATR_AT_SETUP': 1}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.604542, 'negative': 826, 'positive': 4, 'sample_count': 830, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.616068, 'negative': 363, 'positive': 0, 'sample_count': 363, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.604542 (expected sign +1); out_of_sample_direction: OOS mean -0.616068 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=1,193; evidence `EV-b48b13c848f44db9` v1)

- Gross forward %: mean -0.0149, median 0.0027, p10 -0.3296, p25 -0.1511, p75 0.1392, p90 0.2640
- Net forward %: mean -0.6149, median -0.5973, p10 -0.9292, p25 -0.7510, p75 -0.4610, p90 -0.3363
- MFE %: mean 0.1839, median 0.1371, p10 0.0225, p25 0.0623, p75 0.2484, p90 0.3709
- MAE %: mean 0.2082, median 0.1482, p10 0.0179, p25 0.0621, p75 0.2886, p90 0.4668
- Exclusions: {'NO_ATR_AT_SETUP': 1}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.611214, 'negative': 814, 'positive': 16, 'sample_count': 830, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.623384, 'negative': 363, 'positive': 0, 'sample_count': 363, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.611214 (expected sign +1); out_of_sample_direction: OOS mean -0.623384 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=1,512; evidence `EV-a3577026e7d94a1e` v1)

- Gross forward %: mean -0.0016, median -0.0028, p10 -0.2312, p25 -0.1144, p75 0.1178, p90 0.2384
- Net forward %: mean -0.6016, median -0.6028, p10 -0.8314, p25 -0.7145, p75 -0.4821, p90 -0.3613
- MFE %: mean 0.1604, median 0.1226, p10 0.0133, p25 0.0532, p75 0.2237, p90 0.3416
- MAE %: mean 0.1510, median 0.1073, p10 0.0130, p25 0.0500, p75 0.1969, p90 0.3234
- Exclusions: {'NO_ATR_AT_SETUP': 1}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.600167, 'negative': 1052, 'positive': 11, 'sample_count': 1063, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.605029, 'negative': 448, 'positive': 1, 'sample_count': 449, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.600167 (expected sign +1); out_of_sample_direction: OOS mean -0.605029 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=1,512; evidence `EV-a05bfa59f4454533` v1)

- Gross forward %: mean -0.0054, median 0.0066, p10 -0.3078, p25 -0.1479, p75 0.1608, p90 0.2975
- Net forward %: mean -0.6054, median -0.5934, p10 -0.9081, p25 -0.7480, p75 -0.4390, p90 -0.3022
- MFE %: mean 0.2132, median 0.1627, p10 0.0193, p25 0.0702, p75 0.2908, p90 0.4617
- MAE %: mean 0.2029, median 0.1383, p10 0.0200, p25 0.0608, p75 0.2559, p90 0.4322
- Exclusions: {'NO_ATR_AT_SETUP': 1}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.606409, 'negative': 1038, 'positive': 25, 'sample_count': 1063, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.602882, 'negative': 441, 'positive': 8, 'sample_count': 449, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.606409 (expected sign +1); out_of_sample_direction: OOS mean -0.602882 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=18, net mean -0.6016, OOS net mean -0.6693, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=34, net mean -0.5980, OOS net mean -0.5848, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=80, net mean -0.6479, OOS net mean -0.7236, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=26, net mean -0.5473, OOS net mean -0.5618, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=15, net mean -0.5662, OOS net mean -0.5339, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.6524, OOS net mean -0.7213, EXPLORATORY
- LONG H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=23, net mean -0.5938, OOS net mean -0.6340, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=47, net mean -0.6107, OOS net mean -0.6507, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=19, net mean -0.6288, OOS net mean -0.6730, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=242, net mean -0.5814, OOS net mean -0.6016, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=33, net mean -0.5868, OOS net mean -0.5833, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=390, net mean -0.6181, OOS net mean -0.6147, REJECTED
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=71, net mean -0.6315, OOS net mean -0.6007, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.7389, OOS net mean -0.8504, EXPLORATORY
- LONG H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=85, net mean -0.6078, OOS net mean -0.6118, REJECTED
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.5498, OOS net mean -0.5931, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=1, net mean -0.6548, OOS net mean -0.6548, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=20, net mean -0.6388, OOS net mean -0.6451, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.6257, OOS net mean -0.5373, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=4, net mean -0.6542, OOS net mean -0.6674, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=35, net mean -0.5990, OOS net mean -0.6412, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.7864, OOS net mean -, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=11, net mean -0.6055, OOS net mean -0.5663, EXPLORATORY
- LONG H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=17, net mean -0.5683, OOS net mean -0.5351, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=18, net mean -0.5062, OOS net mean -0.7620, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=34, net mean -0.5987, OOS net mean -0.6244, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=80, net mean -0.6572, OOS net mean -0.7207, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=26, net mean -0.5664, OOS net mean -0.5891, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=15, net mean -0.6685, OOS net mean -0.5904, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.6545, OOS net mean -0.7875, EXPLORATORY
- LONG H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=23, net mean -0.5894, OOS net mean -0.6122, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=47, net mean -0.6423, OOS net mean -0.7293, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=19, net mean -0.6272, OOS net mean -0.7046, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=242, net mean -0.5819, OOS net mean -0.6228, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=33, net mean -0.5679, OOS net mean -0.5456, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=390, net mean -0.6203, OOS net mean -0.6153, REJECTED
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=71, net mean -0.6668, OOS net mean -0.6318, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.7012, OOS net mean -0.7389, EXPLORATORY
- LONG H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=85, net mean -0.6241, OOS net mean -0.5842, REJECTED
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=3, net mean -0.4264, OOS net mean -0.6962, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=1, net mean -0.5832, OOS net mean -0.5832, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=20, net mean -0.6557, OOS net mean -0.6445, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=9, net mean -0.6040, OOS net mean -0.5345, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=4, net mean -0.5985, OOS net mean -0.6553, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=35, net mean -0.6192, OOS net mean -0.6327, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.9734, OOS net mean -, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=11, net mean -0.7467, OOS net mean -0.7212, EXPLORATORY
- LONG H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=17, net mean -0.5403, OOS net mean -0.5246, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=187, net mean -0.6150, OOS net mean -0.5959, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=39, net mean -0.6091, OOS net mean -0.6095, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=430, net mean -0.6032, OOS net mean -0.5927, REJECTED
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=40, net mean -0.5386, OOS net mean -0.4633, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=26, net mean -0.6380, OOS net mean -0.6717, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=37, net mean -0.6296, OOS net mean -0.6257, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=8, net mean -0.6284, OOS net mean -0.6507, EXPLORATORY
- SHORT H6 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=91, net mean -0.5872, OOS net mean -0.5986, REJECTED
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=113, net mean -0.6436, OOS net mean -0.7115, REJECTED
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=LOW: n=1, net mean -0.4232, OOS net mean -, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=56, net mean -0.6017, OOS net mean -0.6270, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=37, net mean -0.6221, OOS net mean -0.6000, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=12, net mean -0.5964, OOS net mean -0.6073, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=88, net mean -0.5762, OOS net mean -0.6215, REJECTED
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=32, net mean -0.5563, OOS net mean -0.4805, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.6713, OOS net mean -0.7098, EXPLORATORY
- SHORT H6 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=82, net mean -0.5756, OOS net mean -0.5740, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=28, net mean -0.6186, OOS net mean -0.6777, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=4, net mean -0.6553, OOS net mean -0.6839, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=94, net mean -0.6045, OOS net mean -0.5914, REJECTED
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=4, net mean -0.3595, OOS net mean -0.6684, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=3, net mean -0.5859, OOS net mean -0.6390, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=39, net mean -0.6047, OOS net mean -0.6126, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.5717, OOS net mean -, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=15, net mean -0.6027, OOS net mean -0.6109, EXPLORATORY
- SHORT H6 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=40, net mean -0.5624, OOS net mean -0.5753, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=187, net mean -0.6504, OOS net mean -0.5769, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=39, net mean -0.5945, OOS net mean -0.6091, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=430, net mean -0.6025, OOS net mean -0.6046, REJECTED
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=HIGH: n=40, net mean -0.4907, OOS net mean -0.5301, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=BULLISH|volatility=NORMAL: n=26, net mean -0.6320, OOS net mean -0.6462, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=HIGH: n=37, net mean -0.6238, OOS net mean -0.6230, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=LOW: n=8, net mean -0.6295, OOS net mean -0.6496, EXPLORATORY
- SHORT H12 trend=BEARISH|momentum=NEUTRAL|volatility=NORMAL: n=91, net mean -0.5838, OOS net mean -0.6240, REJECTED
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=HIGH: n=113, net mean -0.6595, OOS net mean -0.6870, REJECTED
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=LOW: n=1, net mean -0.5636, OOS net mean -, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BEARISH|volatility=NORMAL: n=56, net mean -0.5847, OOS net mean -0.6245, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=37, net mean -0.6461, OOS net mean -0.5838, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=12, net mean -0.5774, OOS net mean -0.5458, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=88, net mean -0.5657, OOS net mean -0.6154, REJECTED
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=HIGH: n=32, net mean -0.6242, OOS net mean -0.4794, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=LOW: n=4, net mean -0.7328, OOS net mean -0.7041, EXPLORATORY
- SHORT H12 trend=BULLISH|momentum=NEUTRAL|volatility=NORMAL: n=82, net mean -0.5620, OOS net mean -0.5847, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=HIGH: n=28, net mean -0.6100, OOS net mean -0.5572, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=LOW: n=4, net mean -0.6214, OOS net mean -0.6642, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BEARISH|volatility=NORMAL: n=94, net mean -0.6130, OOS net mean -0.5706, REJECTED
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=HIGH: n=4, net mean -0.3755, OOS net mean -0.9051, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=LOW: n=3, net mean -0.5869, OOS net mean -0.7069, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=BULLISH|volatility=NORMAL: n=39, net mean -0.6095, OOS net mean -0.5757, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=HIGH: n=2, net mean -0.6894, OOS net mean -, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=LOW: n=15, net mean -0.5717, OOS net mean -0.5014, EXPLORATORY
- SHORT H12 trend=NEUTRAL|momentum=NEUTRAL|volatility=NORMAL: n=40, net mean -0.5628, OOS net mean -0.5961, EXPLORATORY

By time of day (net mean, n, status):

- LONG H6 OPENING: n=1193, net mean -0.6080, OOS net mean -0.6161, REJECTED
- LONG H12 OPENING: n=1193, net mean -0.6149, OOS net mean -0.6234, REJECTED
- SHORT H6 OPENING: n=1512, net mean -0.6016, OOS net mean -0.6050, REJECTED
- SHORT H12 OPENING: n=1512, net mean -0.6054, OOS net mean -0.6029, REJECTED

### nifty_index_decision_v1.momentum_setup (1, STRATEGY_SETUP)

Onset of the NIFTY decision engine's directional momentum setup on the shared underlying assessment: bias BULLISH (BEARISH) with trend and momentum both BULLISH (BEARISH).

**LONG / 6 bars — REJECTED** (n=11,974; evidence `EV-6bbb4cd148df4c22` v1)

- Gross forward %: mean -0.0030, median -0.0012, p10 -0.2077, p25 -0.0913, p75 0.0890, p90 0.1943
- Net forward %: mean -0.6030, median -0.6012, p10 -0.8075, p25 -0.6912, p75 -0.5111, p90 -0.4058
- MFE %: mean 0.1280, median 0.0890, p10 0.0136, p25 0.0387, p75 0.1672, p90 0.2776
- MAE %: mean 0.1344, median 0.0917, p10 0.0139, p25 0.0433, p75 0.1739, p90 0.2990
- Exclusions: {'NO_ENTRY_BAR': 329, 'OVERLAPPING_WINDOW': 3375, 'TRUNCATED_WINDOW': 1900}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.603476, 'negative': 8431, 'positive': 78, 'sample_count': 8509, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.601946, 'negative': 3454, 'positive': 11, 'sample_count': 3465, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.603476 (expected sign +1); out_of_sample_direction: OOS mean -0.601946 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**LONG / 12 bars — REJECTED** (n=8,365; evidence `EV-36a31b5d4fcc4a93` v1)

- Gross forward %: mean -0.0078, median -0.0031, p10 -0.2973, p25 -0.1386, p75 0.1250, p90 0.2724
- Net forward %: mean -0.6078, median -0.6031, p10 -0.8970, p25 -0.7384, p75 -0.4752, p90 -0.3279
- MFE %: mean 0.1777, median 0.1224, p10 0.0207, p25 0.0557, p75 0.2326, p90 0.3841
- MAE %: mean 0.1968, median 0.1337, p10 0.0231, p25 0.0622, p75 0.2579, p90 0.4311
- Exclusions: {'NO_ENTRY_BAR': 329, 'OVERLAPPING_WINDOW': 7976, 'TRUNCATED_WINDOW': 4217}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.610499, 'negative': 5820, 'positive': 132, 'sample_count': 5952, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.601142, 'negative': 2386, 'positive': 27, 'sample_count': 2413, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.610499 (expected sign +1); out_of_sample_direction: OOS mean -0.601142 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 6 bars — REJECTED** (n=11,142; evidence `EV-cf9411467d2b461e` v1)

- Gross forward %: mean 0.0043, median -0.0091, p10 -0.2040, p25 -0.1000, p75 0.0967, p90 0.2296
- Net forward %: mean -0.5957, median -0.6091, p10 -0.8042, p25 -0.7001, p75 -0.5032, p90 -0.3702
- MFE %: mean 0.1502, median 0.0990, p10 0.0123, p25 0.0401, p75 0.1988, p90 0.3387
- MAE %: mean 0.1332, median 0.0964, p10 0.0155, p25 0.0468, p75 0.1717, p90 0.2812
- Exclusions: {'NO_ENTRY_BAR': 329, 'OVERLAPPING_WINDOW': 3375, 'TRUNCATED_WINDOW': 1900}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.593466, 'negative': 7780, 'positive': 124, 'sample_count': 7904, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.601206, 'negative': 3224, 'positive': 14, 'sample_count': 3238, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.593466 (expected sign +1); out_of_sample_direction: OOS mean -0.601206 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

**SHORT / 12 bars — REJECTED** (n=7,833; evidence `EV-985a595e8b2f4077` v1)

- Gross forward %: mean 0.0042, median -0.0112, p10 -0.2905, p25 -0.1380, p75 0.1364, p90 0.3073
- Net forward %: mean -0.5958, median -0.6113, p10 -0.8908, p25 -0.7382, p75 -0.4634, p90 -0.2924
- MFE %: mean 0.2083, median 0.1398, p10 0.0187, p25 0.0579, p75 0.2766, p90 0.4539
- MAE %: mean 0.1848, median 0.1316, p10 0.0232, p25 0.0641, p75 0.2408, p90 0.3966
- Exclusions: {'NO_ENTRY_BAR': 329, 'OVERLAPPING_WINDOW': 7976, 'TRUNCATED_WINDOW': 4217}
- IS net: {'first_session': '2015-01-09', 'last_session': '2022-09-30', 'mean': -0.593764, 'negative': 5334, 'positive': 185, 'sample_count': 5519, 'session_count': 1896}
- OOS net: {'first_session': '2022-10-03', 'last_session': '2026-01-21', 'mean': -0.600773, 'negative': 2287, 'positive': 27, 'sample_count': 2314, 'session_count': 813}
- Reasons: in_sample_direction: IS mean -0.593764 (expected sign +1); out_of_sample_direction: OOS mean -0.600773 (expected sign +1); oos_sign_test_bonferroni: one-sided sign test p=1 vs alpha/m=4.67727e-05 (m=1069); walk_forward_consistency: 0/4 evaluable folds hold the expected sign (minimum fraction 0.75)

By regime (net mean, n, status):

- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=1093, net mean -0.5909, OOS net mean -0.6011, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=4505, net mean -0.6049, OOS net mean -0.6055, REJECTED
- LONG H6 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=6376, net mean -0.6038, OOS net mean -0.5983, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=HIGH: n=865, net mean -0.5801, OOS net mean -0.5919, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=LOW: n=3074, net mean -0.6061, OOS net mean -0.6022, REJECTED
- LONG H12 trend=BULLISH|momentum=BULLISH|volatility=NORMAL: n=4426, net mean -0.6144, OOS net mean -0.6014, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=892, net mean -0.5888, OOS net mean -0.5881, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=4098, net mean -0.5984, OOS net mean -0.5999, REJECTED
- SHORT H6 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=6152, net mean -0.5949, OOS net mean -0.6041, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=HIGH: n=716, net mean -0.5997, OOS net mean -0.5870, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=LOW: n=2902, net mean -0.5994, OOS net mean -0.5950, REJECTED
- SHORT H12 trend=BEARISH|momentum=BEARISH|volatility=NORMAL: n=4215, net mean -0.5927, OOS net mean -0.6082, REJECTED

By time of day (net mean, n, status):

- LONG H6 CLOSING: n=999, net mean -0.5987, OOS net mean -0.5977, REJECTED
- LONG H6 MIDDAY: n=6105, net mean -0.5997, OOS net mean -0.6016, REJECTED
- LONG H6 MORNING: n=3552, net mean -0.6015, OOS net mean -0.5995, REJECTED
- LONG H6 OPENING: n=1318, net mean -0.6260, OOS net mean -0.6131, REJECTED
- LONG H12 MIDDAY: n=4494, net mean -0.6047, OOS net mean -0.6015, REJECTED
- LONG H12 MORNING: n=2553, net mean -0.6030, OOS net mean -0.5916, REJECTED
- LONG H12 OPENING: n=1318, net mean -0.6279, OOS net mean -0.6183, REJECTED
- SHORT H6 CLOSING: n=1000, net mean -0.5872, OOS net mean -0.6018, REJECTED
- SHORT H6 MIDDAY: n=5591, net mean -0.5961, OOS net mean -0.5988, REJECTED
- SHORT H6 MORNING: n=3507, net mean -0.5924, OOS net mean -0.6004, REJECTED
- SHORT H6 OPENING: n=1044, net mean -0.6131, OOS net mean -0.6143, REJECTED
- SHORT H12 MIDDAY: n=4196, net mean -0.5991, OOS net mean -0.5995, REJECTED
- SHORT H12 MORNING: n=2593, net mean -0.5859, OOS net mean -0.6022, REJECTED
- SHORT H12 OPENING: n=1044, net mean -0.6071, OOS net mean -0.6023, REJECTED

## Cells with a positive out-of-sample mean net return

- volatility_shift_high LONG H12 regime=trend=BEARISH|momentum=BULLISH|volatility=HIGH tod=ALL: OOS n=2, OOS net mean 0.1407 — EXPLORATORY
- pullback_recovery LONG H12 regime=trend=NEUTRAL|momentum=BEARISH|volatility=HIGH tod=ALL: OOS n=2, OOS net mean 0.1412 — EXPLORATORY

## Provider compatibility (read-only check)

- engine-setup LONG MORNING lookup: status=UNAVAILABLE label=UNAVAILABLE validated=False; UNAVAILABLE: no validated evidence for this setup and context

Full machine-readable results: `data/historical_intelligence/reports/m3_2_research_results.json`.
