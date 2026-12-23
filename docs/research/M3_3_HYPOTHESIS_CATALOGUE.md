# M3.3 Complete Hypothesis Catalogue

Discovery run `D-6e0a4a2c207e`. Every registered hypothesis, including failed and untestable ones, with its definition (as registered before evaluation), validation method, results, status and fingerprint. Effects are in the tested direction for events (mean return % per trade) and the robust slope / mean deviation for relations.

## Domain A: Price-action and behavioural footprints

### A01 — False breakout of the previous-day high/low (close back inside within 3 bars)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: false breakouts.
- Hypothesis: After: False breakout of the previous-day high/low (close back inside within 3 bars). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "lookback": 3}`; builder `false_breakout_prev_day`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 832, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0124458189, "n": 786, "purged": 0, "z_oriented": -1.43458942}`
- Results: discovery n=786, effect 0.01245, p=0.8733, gross 0.0124%, net -0.5876%; confirmation n=320, effect 0.03128, p=0.1202, gross 0.0313%, net -0.5687%; holdout n=475, effect -0.00492, p=0.7546, gross -0.0049%, net -0.6049%
- Checks: discovery_direction PASS (discovery effect 0.01244581894939083); confirmation_direction PASS (confirmation effect 0.0312817515323376); holdout_direction FAIL (holdout effect -0.00492025122314687); holdout_bonferroni FAIL (holdout p=0.7545596744571792 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.395 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (10/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.00492025122314687; holdout_bonferroni: holdout p=0.7545596744571792 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.395 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: False breakout of the previous-day high/low (close back inside within 3 bars). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 475 trades averaged -0.0049% gross and -0.6049% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.00492025122314687
- Fingerprint: `a589a686472a4c10465f172d3a2b1f0b124109f4992f4069fe7766bebc9c9aa2`; registered 2026-12-22T06:09:24.482025+00:00

### A02 — First close beyond the previous-day high/low (breakout)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: breakout continuation.
- Hypothesis: After: First close beyond the previous-day high/low (breakout). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `breakout_prev_day`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 968, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.01123546, "n": 833, "purged": 0, "z_oriented": -0.8522228523}`
- Results: discovery n=833, effect 0.01124, p=0.1970, gross 0.0112%, net -0.5888%; confirmation n=317, effect 0.00973, p=0.5000, gross 0.0097%, net -0.5903%; holdout n=511, effect -0.00274, p=0.8558, gross -0.0027%, net -0.6027%
- Checks: discovery_direction PASS (discovery effect 0.011235459979617552); confirmation_direction PASS (confirmation effect 0.009726927685242382); holdout_direction FAIL (holdout effect -0.0027379753789102046); holdout_bonferroni FAIL (holdout p=0.8558183866369473 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.244 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (8/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.0027379753789102046; holdout_bonferroni: holdout p=0.8558183866369473 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.244 vs minimum 0.5; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: First close beyond the previous-day high/low (breakout). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 511 trades averaged -0.0027% gross and -0.6027% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.0027379753789102046
- Fingerprint: `f51891b1bd49a837a9d2b7bdb3a2f544cc1edcf2ab373c6e584542410e0d8c82`; registered 2026-12-22T06:09:24.482025+00:00

### A03 — Breakout beyond the previous-day extreme on a large bar (range >= 2 ATR)

- Status: **EXPLORATORY**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: breakout exhaustion.
- Hypothesis: After: Breakout beyond the previous-day extreme on a large bar (range >= 2 ATR). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12, "min_range_atr": 2.0}`; builder `breakout_prev_day`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 193, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0618343982, "n": 157, "purged": 0, "z_oriented": 1.5585791784}`
- Results: discovery n=157, effect 0.06183, p=0.5319, gross 0.0618%, net -0.5382%; confirmation n=42, effect 0.00796, p=0.6780, gross 0.0080%, net -0.5921%; holdout n=86, effect 0.01243, p=0.3402, gross 0.0124%, net -0.5876%
- Checks: discovery_direction PASS (discovery effect 0.061834398190566325); confirmation_direction PASS (confirmation effect 0.007956037840265546); holdout_direction PASS (holdout effect 0.012427268456010002); holdout_bonferroni FAIL (holdout p=0.3402142819455804 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.201 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (7/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.3402142819455804 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.201 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Breakout beyond the previous-day extreme on a large bar (range >= 2 ATR). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 86 trades averaged +0.0124% gross and -0.5876% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status EXPLORATORY: holdout_bonferroni: holdout p=0.3402142819455804 vs alpha/m=0.00037 (m=135)
- Fingerprint: `dc654503406d457b1a784d56d4ef91536d49ac8b1ebff37db0a96997d94a749b`; registered 2026-12-22T06:09:24.482025+00:00

### A04 — Test and rejection of the previous-day high/low (wick >= 50% of the bar)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: rejection after testing previous highs and lows.
- Hypothesis: After: Test and rejection of the previous-day high/low (wick >= 50% of the bar). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `level_rejection_prev_day`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 517, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0182601768, "n": 496, "purged": 0, "z_oriented": 1.7543949913}`
- Results: discovery n=496, effect 0.01826, p=0.3266, gross 0.0183%, net -0.5817%; confirmation n=180, effect -0.00494, p=0.6990, gross -0.0049%, net -0.6049%; holdout n=274, effect -0.01999, p=0.9649, gross -0.0200%, net -0.6200%
- Checks: discovery_direction PASS (discovery effect 0.018260176833201223); confirmation_direction FAIL (confirmation effect -0.00493712792601211); holdout_direction FAIL (holdout effect -0.0199925392912357); holdout_bonferroni FAIL (holdout p=0.9649288815020785 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -1.095 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (7/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.00493712792601211; holdout_direction: holdout effect -0.0199925392912357; holdout_bonferroni: holdout p=0.9649288815020785 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -1.095 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Test and rejection of the previous-day high/low (wick >= 50% of the bar). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 274 trades averaged -0.0200% gross and -0.6200% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.00493712792601211
- Fingerprint: `7dd5ed95e56f2af4cccfc5e368cda555504280d28e5714e805540de45169ad3f`; registered 2026-12-22T06:09:24.482025+00:00

### A05 — Second re-test without a close beyond the session extreme

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: repeated rejection around the same price region.
- Hypothesis: After: Second re-test without a close beyond the session extreme. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "min_tests": 2}`; builder `repeated_rejection_session_extreme`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1935, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0068571313, "n": 1798, "purged": 0, "z_oriented": 1.2819608458}`
- Results: discovery n=1798, effect 0.00686, p=0.6559, gross 0.0069%, net -0.5931%; confirmation n=735, effect -0.00593, p=0.7725, gross -0.0059%, net -0.6059%; holdout n=1069, effect 0.00612, p=0.1175, gross 0.0061%, net -0.5939%
- Checks: discovery_direction PASS (discovery effect 0.006857131328870209); confirmation_direction FAIL (confirmation effect -0.005930913396990733); holdout_direction PASS (holdout effect 0.006121394220647072); holdout_bonferroni FAIL (holdout p=0.1174524052637643 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.893 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (7/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.005930913396990733; holdout_bonferroni: holdout p=0.1174524052637643 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/12 calendar years hold the direction
- Explanation: Second re-test without a close beyond the session extreme. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 1069 trades averaged +0.0061% gross and -0.5939% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.005930913396990733
- Fingerprint: `09df310b02e86eb43dd5fcf4b29c25ca8eebf7cc498051123ecdf7da204b4778`; registered 2026-12-22T06:09:24.482025+00:00

### A06 — Long-wick rejection bar (wick >= 60%, range >= 1.5 ATR)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: long-wick rejection behaviour.
- Hypothesis: After: Long-wick rejection bar (wick >= 60%, range >= 1.5 ATR). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: move away from the wick)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `long_wick`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 643, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0351820322, "n": 572, "purged": 0, "z_oriented": -2.7539878641}`
- Results: discovery n=572, effect 0.03518, p=0.0558, gross 0.0352%, net -0.5648%; confirmation n=251, effect 0.00871, p=0.8437, gross 0.0087%, net -0.5913%; holdout n=402, effect -0.01921, p=0.9978, gross -0.0192%, net -0.6192%
- Checks: discovery_direction PASS (discovery effect 0.03518203215320204); confirmation_direction PASS (confirmation effect 0.008713046513402592); holdout_direction FAIL (holdout effect -0.01921139312075509); holdout_bonferroni FAIL (holdout p=0.9977940596358796 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.546 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (6/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_down'] significantly opposite)
- Status reasons: holdout_direction: holdout effect -0.01921139312075509; holdout_bonferroni: holdout p=0.9977940596358796 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.546 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_down'] significantly opposite
- Explanation: Long-wick rejection bar (wick >= 60%, range >= 1.5 ATR). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 402 trades averaged -0.0192% gross and -0.6192% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.01921139312075509
- Fingerprint: `a2abcd2597db36356d47765b72e6efa1e610d2e1533debd77f5cc0ec93810dab`; registered 2026-12-22T06:09:24.482025+00:00

### A07 — Strong-body bar (body >= 80% of range, range >= 1.5 ATR)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: strong-body continuation.
- Hypothesis: After: Strong-body bar (body >= 80% of range, range >= 1.5 ATR). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `strong_body`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 3844, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0171916247, "n": 2742, "purged": 0, "z_oriented": 3.0547717306}`
- Results: discovery n=2742, effect 0.01719, p=0.4243, gross 0.0172%, net -0.5828%; confirmation n=1003, effect 0.00698, p=0.2637, gross 0.0070%, net -0.5930%; holdout n=1474, effect -0.00562, p=0.9961, gross -0.0056%, net -0.6056%
- Checks: discovery_direction PASS (discovery effect 0.01719162474486771); confirmation_direction PASS (confirmation effect 0.006975926896163492); holdout_direction FAIL (holdout effect -0.005619671460500655); holdout_bonferroni FAIL (holdout p=0.9960763398104792 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.327 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.005619671460500655; holdout_bonferroni: holdout p=0.9960763398104792 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.327 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Strong-body bar (body >= 80% of range, range >= 1.5 ATR). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 1474 trades averaged -0.0056% gross and -0.6056% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.005619671460500655
- Fingerprint: `9de90f3054d8e7b46f95c6065192aec4a63ce30c63aa07af588d982e9b81a354`; registered 2026-12-22T06:09:24.482025+00:00

### A08 — Momentum exhaustion (12-bar move >= 3 ATR, then a small body)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: momentum exhaustion.
- Hypothesis: After: Momentum exhaustion (12-bar move >= 3 ATR, then a small body). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `momentum_exhaustion`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 3515, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0034119051, "n": 2163, "purged": 0, "z_oriented": 0.3983969206}`
- Results: discovery n=2163, effect 0.00341, p=0.7194, gross 0.0034%, net -0.5966%; confirmation n=879, effect 0.02490, p=0.0009, gross 0.0249%, net -0.5751%; holdout n=1279, effect 0.00045, p=0.4620, gross 0.0004%, net -0.5995%
- Checks: discovery_direction PASS (discovery effect 0.003411905072183339); confirmation_direction PASS (confirmation effect 0.024903899480460682); holdout_direction PASS (holdout effect 0.0004496516636873801); holdout_bonferroni FAIL (holdout p=0.4620228047373523 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.132 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (8/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.4620228047373523 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.132 vs minimum 0.5; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Momentum exhaustion (12-bar move >= 3 ATR, then a small body). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 1279 trades averaged +0.0004% gross and -0.5995% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.4620228047373523 vs alpha/m=0.00037 (m=135)
- Fingerprint: `391418dd191c95855f0bcc7c8ceb2425cf557b814fff53121524dd94ea21f2f6`; registered 2026-12-22T06:09:24.482025+00:00

### A09 — Sharp reversal bar after an extended move (>= 3 ATR in 12 bars)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: sharp reversal after extended movement.
- Hypothesis: After: Sharp reversal bar after an extended move (>= 3 ATR in 12 bars). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation of the reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `sharp_reversal`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 890, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0010539198, "n": 727, "purged": 0, "z_oriented": -0.0905281562}`
- Results: discovery n=727, effect 0.00105, p=0.4639, gross 0.0011%, net -0.5989%; confirmation n=254, effect 0.02895, p=0.1430, gross 0.0289%, net -0.5710%; holdout n=299, effect -0.00484, p=0.6580, gross -0.0048%, net -0.6048%
- Checks: discovery_direction PASS (discovery effect 0.00105391976018224); confirmation_direction PASS (confirmation effect 0.028949762551500627); holdout_direction FAIL (holdout effect -0.004842550468144196); holdout_bonferroni FAIL (holdout p=0.6580186068916603 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -4.595 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.004842550468144196; holdout_bonferroni: holdout p=0.6580186068916603 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -4.595 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Sharp reversal bar after an extended move (>= 3 ATR in 12 bars). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 299 trades averaged -0.0048% gross and -0.6048% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.004842550468144196
- Fingerprint: `9541766a426940ca2b586ab8f5665467bf44ce7ca98315b2614d08545ec47338`; registered 2026-12-22T06:09:24.482025+00:00

### A10 — Consolidation after a strong move (2.5 ATR move, then 6 quiet bars)

- Status: **INSUFFICIENT_DATA**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: consolidation following a strong directional move.
- Hypothesis: After: Consolidation after a strong move (2.5 ATR move, then 6 quiet bars). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `consolidation_after_move`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 65, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0097895655, "n": 62, "purged": 0, "z_oriented": 0.2918956941}`
- Results: discovery n=62, effect 0.00979, p=0.3852, gross 0.0098%, net -0.5902%; confirmation n=18, effect -0.00794, p=0.5927, gross -0.0079%, net -0.6079%; holdout n=40, effect -0.00706, p=0.8659, gross -0.0071%, net -0.6071%
- Checks: -
- Status reasons: confirmation n=18 < 20 (PROVISIONAL minimum)
- Explanation: Consolidation after a strong move (2.5 ATR move, then 6 quiet bars). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 40 trades averaged -0.0071% gross and -0.6071% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status INSUFFICIENT_DATA: confirmation n=18 < 20 (PROVISIONAL minimum)
- Fingerprint: `7c2615e76d4aeeaa61b905ba03f99653e2ef12427d5a942ea8594442ef8117e0`; registered 2026-12-22T06:09:24.482025+00:00

### A11 — Failed reversal attempt inside a trend

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: failed reversal attempts.
- Hypothesis: After: Failed reversal attempt inside a trend. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: trend continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `failed_reversal`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 451, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0186290021, "n": 364, "purged": 0, "z_oriented": -1.0405962351}`
- Results: discovery n=364, effect 0.01863, p=0.1490, gross 0.0186%, net -0.5814%; confirmation n=151, effect 0.00858, p=0.3158, gross 0.0086%, net -0.5914%; holdout n=144, effect 0.00823, p=0.2788, gross 0.0082%, net -0.5918%
- Checks: discovery_direction PASS (discovery effect 0.018629002104998207); confirmation_direction PASS (confirmation effect 0.008582282318139529); holdout_direction PASS (holdout effect 0.008234031411940044); holdout_bonferroni FAIL (holdout p=0.27880085992196285 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.442 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years FAIL (7/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.27880085992196285 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.442 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Failed reversal attempt inside a trend. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 144 trades averaged +0.0082% gross and -0.5918% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.27880085992196285 vs alpha/m=0.00037 (m=135)
- Fingerprint: `14a0f6a94f763ca70dcf2c88d134e1391d3235df5b05d7adb0caaaf8b58355d8`; registered 2026-12-22T06:09:24.482025+00:00

### A12 — Compression (12-bar range <= 2 ATR) then an expansion bar

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: compression before expansion.
- Hypothesis: After: Compression (12-bar range <= 2 ATR) then an expansion bar. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `compression_expansion`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 160, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0363290951, "n": 154, "purged": 0, "z_oriented": 1.4504055376}`
- Results: discovery n=154, effect 0.03633, p=0.1877, gross 0.0363%, net -0.5637%; confirmation n=62, effect 0.02683, p=0.8736, gross 0.0268%, net -0.5731%; holdout n=104, effect -0.00263, p=0.9690, gross -0.0026%, net -0.6027%
- Checks: discovery_direction PASS (discovery effect 0.03632909512605345); confirmation_direction PASS (confirmation effect 0.02683022279678129); holdout_direction FAIL (holdout effect -0.0026271286543168185); holdout_bonferroni FAIL (holdout p=0.9690368100606863 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.072 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.0026271286543168185; holdout_bonferroni: holdout p=0.9690368100606863 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.072 vs minimum 0.5; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Compression (12-bar range <= 2 ATR) then an expansion bar. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 104 trades averaged -0.0026% gross and -0.6027% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.0026271286543168185
- Fingerprint: `6438634166a74a6c53fab51f16e72abddf0dea10b3626884c3f66f4be0c71128`; registered 2026-12-22T06:09:24.482025+00:00

### A13 — Expansion bar (>= 2 ATR) followed by an immediate retracement

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: expansion followed by immediate retracement.
- Hypothesis: After: Expansion bar (>= 2 ATR) followed by an immediate retracement. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `expansion_retracement`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 431, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0263828517, "n": 396, "purged": 0, "z_oriented": -1.1921088496}`
- Results: discovery n=396, effect 0.02638, p=0.8302, gross 0.0264%, net -0.5736%; confirmation n=139, effect -0.03658, p=0.9464, gross -0.0366%, net -0.6366%; holdout n=275, effect -0.00775, p=0.7297, gross -0.0077%, net -0.6077%
- Checks: discovery_direction PASS (discovery effect 0.026382851703226427); confirmation_direction FAIL (confirmation effect -0.036576603888323275); holdout_direction FAIL (holdout effect -0.007745476926475375); holdout_bonferroni FAIL (holdout p=0.7296831535399871 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.294 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.036576603888323275; holdout_direction: holdout effect -0.007745476926475375; holdout_bonferroni: holdout p=0.7296831535399871 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.294 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Expansion bar (>= 2 ATR) followed by an immediate retracement. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 275 trades averaged -0.0077% gross and -0.6077% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.036576603888323275
- Fingerprint: `fad50895ff9af93c0552e79f58cd48a94965159d5eb75389c520e05731051907`; registered 2026-12-22T06:09:24.482025+00:00

### A14 — Repeated failed attempts at new session extremes (>= 3 in 12 bars)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief A: repeated directional attempts that fail.
- Hypothesis: After: Repeated failed attempts at new session extremes (>= 3 in 12 bars). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `repeated_failed_attempts`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 528, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0065057331, "n": 491, "purged": 0, "z_oriented": -0.6456155354}`
- Results: discovery n=491, effect 0.00651, p=0.5716, gross 0.0065%, net -0.5935%; confirmation n=233, effect -0.00474, p=0.6378, gross -0.0047%, net -0.6047%; holdout n=341, effect -0.00522, p=0.9479, gross -0.0052%, net -0.6052%
- Checks: discovery_direction PASS (discovery effect 0.0065057330766333495); confirmation_direction FAIL (confirmation effect -0.0047414791641609); holdout_direction FAIL (holdout effect -0.005222411860748473); holdout_bonferroni FAIL (holdout p=0.9479445443695564 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.803 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.0047414791641609; holdout_direction: holdout effect -0.005222411860748473; holdout_bonferroni: holdout p=0.9479445443695564 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.803 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Repeated failed attempts at new session extremes (>= 3 in 12 bars). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 341 trades averaged -0.0052% gross and -0.6052% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.0047414791641609
- Fingerprint: `be4d89758b619d25ac30a8abf602e759bd52cdf94851c80669a8e996c67222a6`; registered 2026-12-22T06:09:24.482025+00:00

### A15 — Bullish versus bearish large-candle follow-through asymmetry

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief A: asymmetric bullish versus bearish behaviour.
- Hypothesis: Bullish versus bearish large-candle follow-through asymmetry: large candle is bullish (1) or bearish (0) predicts 6-bar return in the candle's direction (gross %) with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: large candle is bullish (1) or bearish (0), 6-bar return in the candle's direction (gross %); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: large candle is bullish (1) or bearish (0); outcome: 6-bar return in the candle's direction (gross %). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"horizon": 6}`; builder `large_candle_asymmetry`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0056515054, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0045086091, "n": 2843, "x_mean": 0.3728455856, "y_mean": 0.0272793019, "z": -0.245563012}`
- Results: discovery n=2843, effect -0.00451, p=0.4030; confirmation n=1014, effect 0.01496, p=0.7563; holdout n=1700, effect -0.01514, p=0.1432
- Checks: discovery_direction PASS (discovery effect 0.004508609133323926); confirmation_direction FAIL (confirmation effect -0.014959341454536697); holdout_direction PASS (holdout effect 0.015135273111020085); holdout_bonferroni FAIL (holdout p=0.143164934037399 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 3.357 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years FAIL (7/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.014959341454536697; holdout_bonferroni: holdout p=0.143164934037399 vs alpha/m=0.00037 (m=135); subperiod_years: 7/12 calendar years hold the direction
- Explanation: Bullish versus bearish large-candle follow-through asymmetry. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.01514 (correlation -0.032), z=-1.07, n=1700. Status REJECTED: confirmation_direction: confirmation effect -0.014959341454536697
- Fingerprint: `6fc004248722d394de4ee336ce7303c424cd7dbfe06021e3dde4391ebbc8c835`; registered 2026-12-22T06:09:24.482025+00:00

## Domain B: Volatility structure

### AUTO-S7-01 — Forward 12-bar range in the morning segment of LOW volatility regimes

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: AUTONOMOUS_DISCOVERY; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: S7 scan of 12 segment x regime cells: mean next-12-bar range 2.649 ATR versus the discovery average 3.6187 ATR (z=-22.37, n=2744).
- Hypothesis: Forward 12-bar range in the morning segment of LOW volatility regimes: the mean of next 12-bar range in ATR differs from 3.6187 in the direction seen in discovery. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The mean of next 12-bar range in ATR equals 3.6187.
- Variables: next 12-bar range in ATR; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).
- Parameters: `{"mu0": 3.6187, "segment": "MORNING", "vol_regime": "LOW"}`; builder `conditional_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.9699114225, "mean": 2.6487885775, "mu0": 3.6187, "n": 2744, "z": -22.3689163332}`
- Results: discovery n=2744, effect -0.96991, p=0.0000; confirmation n=1281, effect -0.79804, p=0.0000; holdout n=2688, effect -0.85145, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.9699114224670713); confirmation_direction PASS (confirmation effect 0.798044754523918); holdout_direction PASS (holdout effect 0.8514540828530279); holdout_bonferroni PASS (holdout p=1.8217780706326318e-105 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.878 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Forward 12-bar range in the morning segment of LOW volatility regimes. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.8515, z=-21.78, n=2688. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `ff2bb2907a426e63d80d42da486f19da398024cd75ae74af8203b571ed23527c`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S7-02 — Forward 12-bar range in the morning segment of MID volatility regimes

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: AUTONOMOUS_DISCOVERY; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: S7 scan of 12 segment x regime cells: mean next-12-bar range 2.660 ATR versus the discovery average 3.6187 ATR (z=-20.96, n=2135).
- Hypothesis: Forward 12-bar range in the morning segment of MID volatility regimes: the mean of next 12-bar range in ATR differs from 3.6187 in the direction seen in discovery. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The mean of next 12-bar range in ATR equals 3.6187.
- Variables: next 12-bar range in ATR; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).
- Parameters: `{"mu0": 3.6187, "segment": "MORNING", "vol_regime": "MID"}`; builder `conditional_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.9589201217, "mean": 2.6597798783, "mu0": 3.6187, "n": 2135, "z": -20.9589690986}`
- Results: discovery n=2135, effect -0.95892, p=0.0000; confirmation n=1603, effect -0.83981, p=0.0000; holdout n=1309, effect -0.70395, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.9589201216878886); confirmation_direction PASS (confirmation effect 0.8398079931398659); holdout_direction PASS (holdout effect 0.7039528727998641); holdout_bonferroni PASS (holdout p=6.202766083258964e-23 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.734 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/10 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Forward 12-bar range in the morning segment of MID volatility regimes. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.704, z=-9.79, n=1309. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `5f8520146fdb26d837e8e8aa00c422f42215331ff31ae5e6d10908c597e2d6a1`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S7-03 — Forward 12-bar range in the morning segment of HIGH volatility regimes

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: AUTONOMOUS_DISCOVERY; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: S7 scan of 12 segment x regime cells: mean next-12-bar range 2.737 ATR versus the discovery average 3.6187 ATR (z=-14.95, n=2709).
- Hypothesis: Forward 12-bar range in the morning segment of HIGH volatility regimes: the mean of next 12-bar range in ATR differs from 3.6187 in the direction seen in discovery. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The mean of next 12-bar range in ATR equals 3.6187.
- Variables: next 12-bar range in ATR; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).
- Parameters: `{"mu0": 3.6187, "segment": "MORNING", "vol_regime": "HIGH"}`; builder `conditional_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.8812416687, "mean": 2.7374583313, "mu0": 3.6187, "n": 2709, "z": -14.9464710363}`
- Results: discovery n=2709, effect -0.88124, p=0.0000; confirmation n=910, effect -0.91802, p=0.0000; holdout n=1694, effect -0.66901, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.8812416687157247); confirmation_direction PASS (confirmation effect 0.9180230709554205); holdout_direction PASS (holdout effect 0.6690110151193847); holdout_bonferroni PASS (holdout p=1.6423615785062088e-22 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.759 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (9/9 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Forward 12-bar range in the morning segment of HIGH volatility regimes. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.669, z=-9.69, n=1694. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `ead902a84585f0b75ebc25279f8afb74fe08baf3ea01cd55d72edc2ae702f6ae`; registered 2026-12-22T06:09:24.482025+00:00

### B01 — Intraday volatility clustering

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: volatility clustering.
- Hypothesis: Intraday volatility clustering: mean |return| of the last 12 bars / prior 20-session volatility predicts mean |return| of the next 12 bars / prior 20-session volatility with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: mean |return| of the last 12 bars / prior 20-session volatility, mean |return| of the next 12 bars / prior 20-session volatility; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: mean |return| of the last 12 bars / prior 20-session volatility; outcome: mean |return| of the next 12 bars / prior 20-session volatility. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"window": 12}`; builder `vol_clustering_intraday`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.4513625754, "direction_source": "DISCOVERY_PERIOD", "effect": 0.4089632401, "n": 6670, "x_mean": 0.7660578967, "y_mean": 0.7355655887, "z": 18.2624910737}`
- Results: discovery n=6670, effect 0.40896, p=0.0000; confirmation n=2710, effect 0.42082, p=0.0000; holdout n=4065, effect 0.48260, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.4089632401071763); confirmation_direction PASS (confirmation effect 0.42082272459688014); holdout_direction PASS (holdout effect 0.48259855680819563); holdout_bonferroni PASS (holdout p=1.1140178343614418e-19 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.180 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (12/12 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Intraday volatility clustering. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4826 (correlation +0.568), z=9.00, n=4065. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `c265dedfa566c9be3d11474107587d93ee91bf6a9e6ded96619d872ad21653e7`; registered 2026-12-22T06:09:24.482025+00:00

### B02 — Volatility persistence across sessions

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: persistence across sessions.
- Hypothesis: Volatility persistence across sessions: previous session range / trailing 20-session mean predicts session range / trailing 20-session mean with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: previous session range / trailing 20-session mean, session range / trailing 20-session mean; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: previous session range / trailing 20-session mean; outcome: session range / trailing 20-session mean. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `vol_persistence_sessions`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.2245257862, "direction_source": "DISCOVERY_PERIOD", "effect": 0.2244691098, "n": 1333, "x_mean": 1.0245784478, "y_mean": 1.0248979725, "z": 4.8477060019}`
- Results: discovery n=1333, effect 0.22447, p=6.25e-07; confirmation n=542, effect 0.24537, p=2.73e-08; holdout n=813, effect 0.20241, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.22446910977098983); confirmation_direction PASS (confirmation effect 0.24536534805642768); holdout_direction PASS (holdout effect 0.20241372601997407); holdout_bonferroni PASS (holdout p=6.214109531879299e-12 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.902 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Volatility persistence across sessions. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.2024 (correlation +0.203), z=6.78, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `0e14e1d145f61059c7907c53f6e4640c3501505f163f4f72e85addfdf43f61cd`; registered 2026-12-22T06:09:24.482025+00:00

### B03 — Range compression and the next 12 bars' range

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: range compression and expansion.
- Hypothesis: Range compression and the next 12 bars' range: 12-bar range in ATR predicts next 12-bar range in ATR with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: 12-bar range in ATR, next 12-bar range in ATR; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: 12-bar range in ATR; outcome: next 12-bar range in ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"window": 12}`; builder `compression_future_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0101612477, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0183363455, "n": 6769, "x_mean": 3.6386515717, "y_mean": 3.7789600517, "z": -0.9389946945}`
- Results: discovery n=6769, effect -0.01834, p=0.1739; confirmation n=2710, effect 0.07111, p=0.9920; holdout n=4065, effect -0.00244, p=0.4516
- Checks: discovery_direction PASS (discovery effect 0.018336345514441833); confirmation_direction FAIL (confirmation effect -0.07111466753518803); holdout_direction PASS (holdout effect 0.0024375616007886367); holdout_bonferroni FAIL (holdout p=0.45162105654830015 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.133 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (6/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.07111466753518803; holdout_bonferroni: holdout p=0.45162105654830015 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.133 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/12 calendar years hold the direction
- Explanation: Range compression and the next 12 bars' range. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.002438 (correlation -0.002), z=-0.12, n=4065. Status REJECTED: confirmation_direction: confirmation effect -0.07111466753518803
- Fingerprint: `6c57f6fd93d5ea95abaa7a8579d84de2b09b5a3d3bde94e6aadb25efb1517ff1`; registered 2026-12-22T06:09:24.482025+00:00

### B04 — Two consecutive large same-direction candles (>= 1.5 ATR)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief B: consecutive large-candle sequences.
- Hypothesis: After: Two consecutive large same-direction candles (>= 1.5 ATR). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `consecutive_large_candles`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1194, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0311728218, "n": 834, "purged": 0, "z_oriented": 2.5353410207}`
- Results: discovery n=834, effect 0.03117, p=0.2028, gross 0.0312%, net -0.5688%; confirmation n=265, effect 0.01742, p=0.4511, gross 0.0174%, net -0.5826%; holdout n=432, effect -0.00801, p=0.7599, gross -0.0080%, net -0.6080%
- Checks: discovery_direction PASS (discovery effect 0.031172821823237707); confirmation_direction PASS (confirmation effect 0.017416313777637617); holdout_direction FAIL (holdout effect -0.008007339167587044); holdout_bonferroni FAIL (holdout p=0.7599350236452351 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.257 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.008007339167587044; holdout_bonferroni: holdout p=0.7599350236452351 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.257 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Two consecutive large same-direction candles (>= 1.5 ATR). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 432 trades averaged -0.0080% gross and -0.6080% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.008007339167587044
- Fingerprint: `392a4151a633ba7e6dbb0c89544123633c328643dc37c7087a88911d0a8e89dc`; registered 2026-12-22T06:09:24.482025+00:00

### B05 — Large-candle frequency and subsequent range

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: large-candle frequency.
- Hypothesis: Large-candle frequency and subsequent range: number of >= 1.5 ATR bars in the last 6 predicts next 6-bar range in ATR with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: number of >= 1.5 ATR bars in the last 6, next 6-bar range in ATR; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: number of >= 1.5 ATR bars in the last 6; outcome: next 6-bar range in ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `large_candle_count_future_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.1849228086, "direction_source": "DISCOVERY_PERIOD", "effect": 0.3218370002, "n": 13539, "x_mean": 0.4895487111, "y_mean": 2.5948419911, "z": 19.6100397459}`
- Results: discovery n=13539, effect 0.32184, p=0.0000; confirmation n=5420, effect 0.33254, p=0.0000; holdout n=8130, effect 0.22040, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.3218370002038724); confirmation_direction PASS (confirmation effect 0.33253793989117786); holdout_direction PASS (holdout effect 0.22039999556776194); holdout_bonferroni PASS (holdout p=2.5338397537845483e-26 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.685 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (12/12 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Large-candle frequency and subsequent range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.2204 (correlation +0.133), z=10.55, n=8130. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `2ffcd728e04d9f2997a9f0574d3f1fd4a82ee6588aab54fc5358582af22eda5e`; registered 2026-12-22T06:09:24.482025+00:00

### B06 — Volatility after unusually quiet periods

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: volatility following quiet periods.
- Hypothesis: Volatility after unusually quiet periods: log(5-session / 60-session mean range) predicts log(session range / 60-session mean range) with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: log(5-session / 60-session mean range), log(session range / 60-session mean range); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: log(5-session / 60-session mean range); outcome: log(session range / 60-session mean range). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `vol_after_quiet`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.4774195451, "direction_source": "DISCOVERY_PERIOD", "effect": 0.701129438, "n": 1294, "x_mean": -0.0389491979, "y_mean": -0.0941544965, "z": 11.0197681184}`
- Results: discovery n=1294, effect 0.70113, p=0.0000; confirmation n=542, effect 0.55872, p=0.0000; holdout n=813, effect 0.47618, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.7011294379824065); confirmation_direction PASS (confirmation effect 0.5587213029653703); holdout_direction PASS (holdout effect 0.476179155649007); holdout_bonferroni PASS (holdout p=5.946912560253346e-13 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.679 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Volatility after unusually quiet periods. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4762 (correlation +0.281), z=7.11, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `681e0dafb638df2ffa3e231282365b1bca89ebff36af2401bb615e3ba1d57a8d`; registered 2026-12-22T06:09:24.482025+00:00

### B07 — Volatility after gap openings

- Status: **PROMISING**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: volatility after gap openings.
- Hypothesis: Volatility after gap openings: |opening gap| / trailing mean range predicts session range / trailing mean range with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: |opening gap| / trailing mean range, session range / trailing mean range; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: |opening gap| / trailing mean range; outcome: session range / trailing mean range. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `vol_after_gap`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.4327814647, "direction_source": "DISCOVERY_PERIOD", "effect": 0.6178743757, "n": 1334, "x_mean": 0.3520561961, "y_mean": 1.024537276, "z": 4.6857232851}`
- Results: discovery n=1334, effect 0.61787, p=1.39e-06; confirmation n=542, effect 0.13416, p=0.0254; holdout n=813, effect 0.19417, p=7.7e-07
- Checks: discovery_direction PASS (discovery effect 0.617874375662722); confirmation_direction PASS (confirmation effect 0.13416174497732042); holdout_direction PASS (holdout effect 0.19417363752610212); holdout_bonferroni PASS (holdout p=7.7024310584911e-07 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.314 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: holdout_retention: holdout/discovery effect 0.314 vs minimum 0.5
- Explanation: Volatility after gap openings. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.1942 (correlation +0.133), z=4.81, n=813. Status PROMISING: holdout_retention: holdout/discovery effect 0.314 vs minimum 0.5
- Fingerprint: `3f029220dfede666f22c34d9f3dd364fd3f4e76f2c3b7fb4509ae11496869740`; registered 2026-12-22T06:09:24.482025+00:00

### B08 — Opening volatility and session reversal

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: volatility before session reversals.
- Hypothesis: Opening volatility and session reversal: first-hour range / trailing mean range predicts rest of session reverses the first-hour direction (1/0) with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: first-hour range / trailing mean range, rest of session reverses the first-hour direction (1/0); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: first-hour range / trailing mean range; outcome: rest of session reverses the first-hour direction (1/0). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `opening_vol_reversal`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0586227205, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0955099893, "n": 1333, "x_mean": 0.5316822102, "y_mean": 0.4538634659, "z": -2.4170804189}`
- Results: discovery n=1333, effect -0.09551, p=0.0078; confirmation n=542, effect 0.10805, p=0.8598; holdout n=813, effect -0.06164, p=0.1622
- Checks: discovery_direction PASS (discovery effect 0.095509989252165); confirmation_direction FAIL (confirmation effect -0.10805002906029644); holdout_direction PASS (holdout effect 0.06163646809355647); holdout_bonferroni FAIL (holdout p=0.16217645355394492 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.645 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.10805002906029644; holdout_bonferroni: holdout p=0.16217645355394492 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction
- Explanation: Opening volatility and session reversal. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.06164 (correlation -0.031), z=-0.99, n=813. Status REJECTED: confirmation_direction: confirmation effect -0.10805002906029644
- Fingerprint: `c7d72c03f8f2b190791735605780436ab98c3f3d8a51380eb15440a490af0095`; registered 2026-12-22T06:09:24.482025+00:00

### B09 — Opening 30-minute volatility and later session range

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief B: opening volatility and later session behaviour.
- Hypothesis: Opening 30-minute volatility and later session range: log(normalised opening-30-minute range) predicts log(normalised range of the rest of the session) with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: log(normalised opening-30-minute range), log(normalised range of the rest of the session); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: log(normalised opening-30-minute range); outcome: log(normalised range of the rest of the session). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `opening_vol_rest_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.3356175312, "direction_source": "DISCOVERY_PERIOD", "effect": 0.3445431277, "n": 1334, "x_mean": -0.8966329772, "y_mean": -0.2211278874, "z": 8.1270602224}`
- Results: discovery n=1334, effect 0.34454, p=0.0000; confirmation n=542, effect 0.37812, p=0.0000; holdout n=813, effect 0.43950, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.3445431277345669); confirmation_direction PASS (confirmation effect 0.3781172998320373); holdout_direction PASS (holdout effect 0.4394955406261888); holdout_bonferroni PASS (holdout p=8.0289115769104e-20 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.276 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Opening 30-minute volatility and later session range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4395 (correlation +0.365), z=9.04, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `e9268d4e012facd1061df683723e5fd634615803b47ce07b25d4ce322c4ad5ee`; registered 2026-12-22T06:09:24.482025+00:00

### B10 — Very high-volatility bar (range >= 2.5 ATR)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief B: does high volatility predict continuation or reversal?
- Hypothesis: After: Very high-volatility bar (range >= 2.5 ATR). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `high_vol_bar`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1230, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0256747128, "n": 848, "purged": 0, "z_oriented": 1.3368689345}`
- Results: discovery n=848, effect 0.02567, p=0.0906, gross 0.0257%, net -0.5743%; confirmation n=313, effect 0.02160, p=0.1779, gross 0.0216%, net -0.5784%; holdout n=585, effect 0.00875, p=0.2359, gross 0.0088%, net -0.5912%
- Checks: discovery_direction PASS (discovery effect 0.025674712842320545); confirmation_direction PASS (confirmation effect 0.021603465609445992); holdout_direction PASS (holdout effect 0.008754106649213288); holdout_bonferroni FAIL (holdout p=0.23588525288729426 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.341 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.23588525288729426 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.341 vs minimum 0.5
- Explanation: Very high-volatility bar (range >= 2.5 ATR). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 585 trades averaged +0.0088% gross and -0.5912% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.23588525288729426 vs alpha/m=0.00037 (m=135)
- Fingerprint: `f51227dca6e94085969069ee6d2156be7ff69ff0f94cd6a68db23e1b90e37e0a`; registered 2026-12-22T06:09:24.482025+00:00

### B11 — ATR expansion (>= 30% in 12 bars) with a directional move

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief B: ATR expansion.
- Hypothesis: After: ATR expansion (>= 30% in 12 bars) with a directional move. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `atr_expansion_direction`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 917, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0301373414, "n": 413, "purged": 0, "z_oriented": 1.4776630506}`
- Results: discovery n=413, effect 0.03014, p=0.5000, gross 0.0301%, net -0.5699%; confirmation n=121, effect 0.07469, p=0.3581, gross 0.0747%, net -0.5252%; holdout n=162, effect 0.01891, p=0.5931, gross 0.0189%, net -0.5811%
- Checks: discovery_direction PASS (discovery effect 0.030137341354569695); confirmation_direction PASS (confirmation effect 0.07469425707093309); holdout_direction PASS (holdout effect 0.018908322736271167); holdout_bonferroni FAIL (holdout p=0.5931232939110481 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.627 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.5931232939110481 vs alpha/m=0.00037 (m=135)
- Explanation: ATR expansion (>= 30% in 12 bars) with a directional move. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 162 trades averaged +0.0189% gross and -0.5811% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.5931232939110481 vs alpha/m=0.00037 (m=135)
- Fingerprint: `208085610a872c46c9ad0a1d255cf9c095c3b51c7f5b644bb59e00c13d184f8d`; registered 2026-12-22T06:09:24.482025+00:00

## Domain C: Intraday seasonality and session structure

### AUTO-S1-01 — Time-slot drift: bar opening 11:00

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S1 scan of 68 bar slots: the 30-minute return after the 11:00 bar had mean -0.0153% (z=-3.62, n=1354) in discovery.
- Hypothesis: After: Time-slot drift: bar opening 11:00. Over 6 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: SHORT (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"bar": 21, "horizon": 6}`; builder `slot_drift`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1354, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0152540275, "n": 1354, "purged": 0, "z_oriented": -2.8352370061}`
- Results: discovery n=1354, effect 0.01525, p=0.0045, gross 0.0153%, net -0.5847%; confirmation n=542, effect 0.00263, p=0.9646, gross 0.0026%, net -0.5974%; holdout n=813, effect -0.00625, p=0.9792, gross -0.0062%, net -0.6063%
- Checks: discovery_direction PASS (discovery effect 0.015254027529241224); confirmation_direction PASS (confirmation effect 0.0026276957417935365); holdout_direction FAIL (holdout effect -0.006246421135467356); holdout_bonferroni FAIL (holdout p=0.9791907684918664 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.409 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout)
- Status reasons: holdout_direction: holdout effect -0.006246421135467356; holdout_bonferroni: holdout p=0.9791907684918664 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.409 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Time-slot drift: bar opening 11:00. Tested SHORT (discovery period). In the holdout (2022-10-03 to 2026-01-21) 813 trades averaged -0.0062% gross and -0.6063% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.006246421135467356
- Fingerprint: `f296d54af6e7ac47feb34ca05373ed2edc4cf0f354f054ae51ccccb13dbad8e6`; registered 2026-12-22T06:09:24.482025+00:00

### C01 — Opening 5-minute bar and the rest of the first hour

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: opening 5-minute behaviour.
- Hypothesis: Opening 5-minute bar and the rest of the first hour: first-bar return % predicts return to the end of the first hour % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: first-bar return %, return to the end of the first hour %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: first-bar return %; outcome: return to the end of the first hour %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"early_bars": 1, "to_bar": 11}`; builder `early_to_later_return`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.075357183, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0959758217, "n": 1354, "x_mean": -0.0552077405, "y_mean": -0.017387965, "z": -0.4849087423}`
- Results: discovery n=1354, effect -0.09598, p=0.3139; confirmation n=542, effect -0.10649, p=0.0938; holdout n=813, effect -0.00773, p=0.4356
- Checks: discovery_direction PASS (discovery effect 0.09597582171213818); confirmation_direction PASS (confirmation effect 0.1064916634330381); holdout_direction PASS (holdout effect 0.007733315184401516); holdout_bonferroni FAIL (holdout p=0.43556215521267727 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.081 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.43556215521267727 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.081 vs minimum 0.5; subperiod_years: 5/11 calendar years hold the direction
- Explanation: Opening 5-minute bar and the rest of the first hour. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.007733 (correlation -0.006), z=-0.16, n=813. Status REJECTED: holdout_bonferroni: holdout p=0.43556215521267727 vs alpha/m=0.00037 (m=135)
- Fingerprint: `c71dd58312cffa4066340a183585139baf56ad1d23db9d86a2c8e8c90289ef9c`; registered 2026-12-22T06:09:24.482025+00:00

### C02 — Opening 15 minutes and the rest of the session

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: opening 15-minute behaviour.
- Hypothesis: Opening 15 minutes and the rest of the session: first-15-minute return % predicts return from 09:30 to the close % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: first-15-minute return %, return from 09:30 to the close %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: first-15-minute return %; outcome: return from 09:30 to the close %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"early_bars": 3}`; builder `early_to_later_return`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0943281691, "direction_source": "DISCOVERY_PERIOD", "effect": -0.2484755968, "n": 1354, "x_mean": -0.0566663489, "y_mean": -0.0326245734, "z": -0.5743271448}`
- Results: discovery n=1354, effect -0.24848, p=0.2829; confirmation n=542, effect 0.00505, p=0.5165; holdout n=813, effect 0.06986, p=0.7488
- Checks: discovery_direction PASS (discovery effect 0.2484755967758883); confirmation_direction FAIL (confirmation effect -0.0050496335377795635); holdout_direction FAIL (holdout effect -0.06985991340549833); holdout_bonferroni FAIL (holdout p=0.7488406195219562 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.281 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.0050496335377795635; holdout_direction: holdout effect -0.06985991340549833; holdout_bonferroni: holdout p=0.7488406195219562 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.281 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction
- Explanation: Opening 15 minutes and the rest of the session. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.06986 (correlation +0.033), z=0.67, n=813. Status REJECTED: confirmation_direction: confirmation effect -0.0050496335377795635
- Fingerprint: `43dbe45f6d2a80c46e96011446d3c8eb635332ac5e98abfba34528862d750705`; registered 2026-12-22T06:09:24.482025+00:00

### C03 — Opening 30 minutes and the rest of the session

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: opening 30-minute behaviour.
- Hypothesis: Opening 30 minutes and the rest of the session: first-30-minute return % predicts return from 09:45 to the close % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: first-30-minute return %, return from 09:45 to the close %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: first-30-minute return %; outcome: return from 09:45 to the close %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"early_bars": 6}`; builder `early_to_later_return`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.1112985385, "direction_source": "DISCOVERY_PERIOD", "effect": -0.2453127005, "n": 1354, "x_mean": -0.0695916808, "y_mean": -0.019582977, "z": -0.7755032344}`
- Results: discovery n=1354, effect -0.24531, p=0.2190; confirmation n=542, effect 0.00155, p=0.5073; holdout n=813, effect 0.00737, p=0.5335
- Checks: discovery_direction PASS (discovery effect 0.2453127004832984); confirmation_direction FAIL (confirmation effect -0.001549311558134135); holdout_direction FAIL (holdout effect -0.0073704601188179985); holdout_bonferroni FAIL (holdout p=0.5335378332190223 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.030 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.001549311558134135; holdout_direction: holdout effect -0.0073704601188179985; holdout_bonferroni: holdout p=0.5335378332190223 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.030 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction
- Explanation: Opening 30 minutes and the rest of the session. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.00737 (correlation +0.004), z=0.08, n=813. Status REJECTED: confirmation_direction: confirmation effect -0.001549311558134135
- Fingerprint: `2ea883810ebf2967676f4ce12af730566a1cc9f9d1f734bac64f32b723ac4b06`; registered 2026-12-22T06:09:24.482025+00:00

### C04 — First hour and the rest of the session

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: first-hour directional bias.
- Hypothesis: First hour and the rest of the session: first-hour return % predicts return from 10:15 to the close % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: first-hour return %, return from 10:15 to the close %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: first-hour return %; outcome: return from 10:15 to the close %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"early_bars": 12}`; builder `early_to_later_return`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.1095603618, "direction_source": "DISCOVERY_PERIOD", "effect": -0.2048071308, "n": 1354, "x_mean": -0.0726739087, "y_mean": -0.0164578064, "z": -0.7182007573}`
- Results: discovery n=1354, effect -0.20481, p=0.2363; confirmation n=542, effect 0.11059, p=0.9355; holdout n=813, effect 0.04738, p=0.7372
- Checks: discovery_direction PASS (discovery effect 0.204807130823932); confirmation_direction FAIL (confirmation effect -0.11058777592084056); holdout_direction FAIL (holdout effect -0.04738354208882031); holdout_bonferroni FAIL (holdout p=0.7372243090687709 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.231 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (3/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.11058777592084056; holdout_direction: holdout effect -0.04738354208882031; holdout_bonferroni: holdout p=0.7372243090687709 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.231 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction
- Explanation: First hour and the rest of the session. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.04738 (correlation +0.031), z=0.63, n=813. Status REJECTED: confirmation_direction: confirmation effect -0.11058777592084056
- Fingerprint: `7e2ad514355d6fc91e911b8187b79d749d96cbcda9bd196ff948c5be5f81327e`; registered 2026-12-22T06:09:24.482025+00:00

### C05 — First-hour directional bias

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: first-hour bias.
- Hypothesis: First-hour directional bias: the mean of first-hour return % differs from 0 in a consistent direction. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: 0)
- Variables: first-hour return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: first-hour return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `first_hour_bias`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.0726739087, "mean": -0.0726739087, "mu0": 0.0, "n": 1354, "z": -5.6151682589}`
- Results: discovery n=1354, effect -0.07267, p=9.8e-09; confirmation n=542, effect -0.03168, p=0.0349; holdout n=813, effect -0.04089, p=0.0002
- Checks: discovery_direction PASS (discovery effect 0.07267390874514479); confirmation_direction PASS (confirmation effect 0.03168363611740527); holdout_direction PASS (holdout effect 0.04089079677646162); holdout_bonferroni PASS (holdout p=0.0001778862044347954 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.563 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: First-hour directional bias. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.04089, z=-3.57, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `c76cd7305eb7b909fbc39777190b549cb2275ce6a52c14a660a3b660588174a4`; registered 2026-12-22T06:09:24.482025+00:00

### C06 — First close beyond the 30-minute opening range

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief C: opening range breakouts.
- Hypothesis: After: First close beyond the 30-minute opening range. Over close from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75}`; builder `or_breakout`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1323, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0462017244, "n": 1322, "purged": 0, "z_oriented": 2.0095909281}`
- Results: discovery n=1322, effect 0.04620, p=0.0222, gross 0.0462%, net -0.5538%; confirmation n=539, effect 0.05277, p=0.0417, gross 0.0528%, net -0.5472%; holdout n=783, effect 0.01811, p=0.1497, gross 0.0181%, net -0.5819%
- Checks: discovery_direction PASS (discovery effect 0.046201724392943726); confirmation_direction PASS (confirmation effect 0.05277213708537432); holdout_direction PASS (holdout effect 0.018107520005067077); holdout_bonferroni FAIL (holdout p=0.14973482502805918 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.392 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.14973482502805918 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.392 vs minimum 0.5
- Explanation: First close beyond the 30-minute opening range. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 783 trades averaged +0.0181% gross and -0.5819% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.14973482502805918 vs alpha/m=0.00037 (m=135)
- Fingerprint: `0dbfad2853ca50cf0cce34ebece8983e360a94ecc8c7c43a195ab31d8a3b5260`; registered 2026-12-22T06:09:24.482025+00:00

### C07 — Opening-range breakout that closes back inside within 2 bars

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief C: opening range failures.
- Hypothesis: After: Opening-range breakout that closes back inside within 2 bars. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `or_breakout_failure`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 532, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0013186983, "n": 521, "purged": 0, "z_oriented": 0.1343356724}`
- Results: discovery n=521, effect 0.00132, p=0.6037, gross 0.0013%, net -0.5987%; confirmation n=208, effect -0.00900, p=0.6964, gross -0.0090%, net -0.6090%; holdout n=298, effect 0.02425, p=0.2257, gross 0.0243%, net -0.5757%
- Checks: discovery_direction PASS (discovery effect 0.001318698299946181); confirmation_direction FAIL (confirmation effect -0.009001311160163169); holdout_direction PASS (holdout effect 0.02425099137523303); holdout_bonferroni FAIL (holdout p=0.2257316875879678 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 18.390 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (7/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.009001311160163169; holdout_bonferroni: holdout p=0.2257316875879678 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction
- Explanation: Opening-range breakout that closes back inside within 2 bars. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 298 trades averaged +0.0243% gross and -0.5757% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.009001311160163169
- Fingerprint: `d53130a94120dd52f8ee6959ed11ef4ba6cfd81569aaaa7c09d269aa338c3fe8`; registered 2026-12-22T06:09:24.482025+00:00

### C08 — Morning direction and the rest of the session

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: morning continuation.
- Hypothesis: Morning direction and the rest of the session: 09:15-11:30 return % predicts 11:30-close return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: 09:15-11:30 return %, 11:30-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: 09:15-11:30 return %; outcome: 11:30-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"early_bars": 27}`; builder `early_to_later_return`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.1999530857, "direction_source": "DISCOVERY_PERIOD", "effect": 0.2291505069, "n": 1354, "x_mean": -0.0854628939, "y_mean": -0.004843978, "z": 2.3664079993}`
- Results: discovery n=1354, effect 0.22915, p=0.0090; confirmation n=542, effect 0.11720, p=0.0502; holdout n=813, effect 0.05831, p=0.1076
- Checks: discovery_direction PASS (discovery effect 0.22915050687742977); confirmation_direction PASS (confirmation effect 0.11719690442709413); holdout_direction PASS (holdout effect 0.058308481395416084); holdout_bonferroni FAIL (holdout p=0.10762452961866846 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.254 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (10/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.10762452961866846 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.254 vs minimum 0.5
- Explanation: Morning direction and the rest of the session. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.05831 (correlation +0.059), z=1.24, n=813. Status REJECTED: holdout_bonferroni: holdout p=0.10762452961866846 vs alpha/m=0.00037 (m=135)
- Fingerprint: `04d3f4edc37cfb2668bc1de3fb704a680c23cf0a515e49fe75dcbf48f6254bc2`; registered 2026-12-22T06:09:24.482025+00:00

### C09 — Midday compression and afternoon expansion

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: midday compression / afternoon expansion.
- Hypothesis: Midday compression and afternoon expansion: log(midday range / morning range) predicts log(afternoon range / morning range) with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: log(midday range / morning range), log(afternoon range / morning range); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: log(midday range / morning range); outcome: log(afternoon range / morning range). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `range_ratio_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.480386347, "direction_source": "DISCOVERY_PERIOD", "effect": 0.512115824, "n": 1354, "x_mean": -0.4088308069, "y_mean": -0.0600325084, "z": 21.0785848719}`
- Results: discovery n=1354, effect 0.51212, p=0.0000; confirmation n=542, effect 0.48079, p=0.0000; holdout n=813, effect 0.54362, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.5121158239818822); confirmation_direction PASS (confirmation effect 0.4807866372247439); holdout_direction PASS (holdout effect 0.5436162069765665); holdout_bonferroni PASS (holdout p=1.6677077535806234e-45 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.062 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Midday compression and afternoon expansion. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.5436 (correlation +0.478), z=14.11, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `44d7da262c9f8db3016ed70809f1b7baf3009e063ad23632d1b61c1065f4fec9`; registered 2026-12-22T06:09:24.482025+00:00

### C10 — Afternoon bars are wider than midday bars

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: afternoon expansion.
- Hypothesis: Afternoon bars are wider than midday bars: the mean of log(mean afternoon bar range / mean midday bar range) differs from 0 in a consistent direction. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: 0)
- Variables: log(mean afternoon bar range / mean midday bar range); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: log(mean afternoon bar range / mean midday bar range). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `afternoon_expansion`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": 0.2808570104, "mean": 0.2808570104, "mu0": 0.0, "n": 1354, "z": 32.9171549386}`
- Results: discovery n=1354, effect 0.28086, p=0.0000; confirmation n=542, effect 0.17925, p=0.0000; holdout n=813, effect 0.14412, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.28085701038755884); confirmation_direction PASS (confirmation effect 0.1792528920203456); holdout_direction PASS (holdout effect 0.14412067023227831); holdout_bonferroni PASS (holdout p=1.105394054774526e-43 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.513 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Afternoon bars are wider than midday bars. Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.1441, z=13.81, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `4d88e041b063692aba2a53fb2b5d0095b6f460ccf668219adc548bb376b201a8`; registered 2026-12-22T06:09:24.482025+00:00

### C11 — Last-hour behaviour after the session's direction to 14:30

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: last-hour reversals.
- Hypothesis: Last-hour behaviour after the session's direction to 14:30: 09:15-14:30 return % predicts 14:30-close return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: 09:15-14:30 return %, 14:30-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: 09:15-14:30 return %; outcome: 14:30-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"early_bars": 63}`; builder `early_to_later_return`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.1184473764, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0526450432, "n": 1354, "x_mean": -0.0695268134, "y_mean": -0.0204184334, "z": 2.2939207198}`
- Results: discovery n=1354, effect 0.05265, p=0.0109; confirmation n=542, effect 0.03529, p=0.0651; holdout n=813, effect -0.01365, p=0.8028
- Checks: discovery_direction PASS (discovery effect 0.05264504317096596); confirmation_direction PASS (confirmation effect 0.035287301063891136); holdout_direction FAIL (holdout effect -0.013653705342907559); holdout_bonferroni FAIL (holdout p=0.8027576872439998 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.259 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction)
- Status reasons: holdout_direction: holdout effect -0.013653705342907559; holdout_bonferroni: holdout p=0.8027576872439998 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.259 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction
- Explanation: Last-hour behaviour after the session's direction to 14:30. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.01365 (correlation -0.035), z=-0.85, n=813. Status REJECTED: holdout_direction: holdout effect -0.013653705342907559
- Fingerprint: `a59733ff02094b6de9feb6805e770ab5a7512bae4d296f1bdbcc5031a45c6a25`; registered 2026-12-22T06:09:24.482025+00:00

### C12 — Directional persistence between consecutive session segments

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: persistence across segments.
- Hypothesis: Directional persistence between consecutive session segments: segment return % predicts next segment return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: segment return %, next segment return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: segment return %; outcome: next segment return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `segment_persistence`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0037039733, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0036050471, "n": 4062, "x_mean": -0.0230902313, "y_mean": -0.0068412998, "z": -0.0943956764}`
- Results: discovery n=4062, effect -0.00361, p=0.4624; confirmation n=1626, effect 0.03578, p=0.8652; holdout n=2439, effect 0.02827, p=0.8311
- Checks: discovery_direction PASS (discovery effect 0.003605047118815083); confirmation_direction FAIL (confirmation effect -0.03577822073511242); holdout_direction FAIL (holdout effect -0.028265269834477816); holdout_bonferroni FAIL (holdout p=0.8310926291627603 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -7.840 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (3/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.03577822073511242; holdout_direction: holdout effect -0.028265269834477816; holdout_bonferroni: holdout p=0.8310926291627603 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -7.840 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/12 calendar years hold the direction
- Explanation: Directional persistence between consecutive session segments. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.02827 (correlation +0.030), z=0.96, n=2439. Status REJECTED: confirmation_direction: confirmation effect -0.03577822073511242
- Fingerprint: `ae4ab049b5e730c1e7f44bcbce6630aedad8a1a920e7485ee4a0fb2cf88e3ebc`; registered 2026-12-22T06:09:24.482025+00:00

### C13 — Session high or low formed in the opening 30 minutes, versus a random walk

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: intraday high and low formation times.
- Hypothesis: Session high or low formed in the opening 30 minutes, versus a random walk: the mean of session extreme in bars 1-6 (1/0) differs from volatility-matched random-walk probability in a consistent direction. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: more often than a random walk)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: volatility-matched random-walk probability)
- Variables: session extreme in bars 1-6 (1/0); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: session extreme in bars 1-6 (1/0). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"bars": 6}`; builder `extremes_in_opening`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": 0.1771075923, "mean": 0.6491875923, "mu0": 0.47208, "n": 1354, "z": 14.0583230476}`
- Results: discovery n=1354, effect 0.17711, p=0.0000; confirmation n=542, effect 0.13124, p=0.0000; holdout n=813, effect 0.17491, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.17710759231905465); confirmation_direction PASS (confirmation effect 0.13124103321033215); holdout_direction PASS (holdout effect 0.17490646986469865); holdout_bonferroni PASS (holdout p=8.63244289380105e-26 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.988 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Session high or low formed in the opening 30 minutes, versus a random walk. Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.1749, z=10.43, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `fdcd3101d1cc00ff8cd1cc97aa1ef6f749b24cd17b365e365f020593e8f19299`; registered 2026-12-22T06:09:24.482025+00:00

### C14 — Session range predicted by first-hour range

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: is session range predictable from early behaviour?
- Hypothesis: Session range predicted by first-hour range: log(normalised first-hour range) predicts log(normalised range of the rest of the session, 10:15-15:30) with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: log(normalised first-hour range), log(normalised range of the rest of the session, 10:15-15:30); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: log(normalised first-hour range); outcome: log(normalised range of the rest of the session, 10:15-15:30). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `early_range_session_range`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.3244509852, "direction_source": "DISCOVERY_PERIOD", "effect": 0.3398147655, "n": 1334, "x_mean": -0.7336428132, "y_mean": -0.2777008601, "z": 7.8234749119}`
- Results: discovery n=1334, effect 0.33981, p=0.0000; confirmation n=542, effect 0.38328, p=0.0000; holdout n=813, effect 0.52894, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.33981476551089274); confirmation_direction PASS (confirmation effect 0.3832840666384956); holdout_direction PASS (holdout effect 0.5289368750582817); holdout_bonferroni PASS (holdout p=1.9431567959088597e-26 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.557 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Session range predicted by first-hour range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.5289 (correlation +0.411), z=10.58, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `df35919db2a565f5130c7ad38a2b93bc90e882ea955d8fbb8d48961ec960037e`; registered 2026-12-22T06:09:24.482025+00:00

### C15 — Fraction of the first-hour move retraced by the close

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief C: is early movement commonly retraced?
- Hypothesis: Fraction of the first-hour move retraced by the close: |first-hour move| / trailing mean range predicts fraction of the first-hour move retraced by the close with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: |first-hour move| / trailing mean range, fraction of the first-hour move retraced by the close; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: |first-hour move| / trailing mean range; outcome: fraction of the first-hour move retraced by the close. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `early_move_retraced`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.020863649, "direction_source": "DISCOVERY_PERIOD", "effect": -0.1576968863, "n": 1333, "x_mean": 0.2868613091, "y_mean": -0.0994340157, "z": -0.8417802164}`
- Results: discovery n=1333, effect -0.15770, p=0.2000; confirmation n=542, effect -0.48013, p=0.0944; holdout n=813, effect -0.18892, p=0.2184
- Checks: discovery_direction PASS (discovery effect 0.15769688627810144); confirmation_direction PASS (confirmation effect 0.48012513911269883); holdout_direction PASS (holdout effect 0.18891514537321705); holdout_bonferroni FAIL (holdout p=0.21843635942840992 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.198 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.21843635942840992 vs alpha/m=0.00037 (m=135)
- Explanation: Fraction of the first-hour move retraced by the close. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.1889 (correlation -0.022), z=-0.78, n=813. Status REJECTED: holdout_bonferroni: holdout p=0.21843635942840992 vs alpha/m=0.00037 (m=135)
- Fingerprint: `425f65f7b3c33dbd5d12eefd30d59d3340a06a42e7d9465113a6460871cfd1de`; registered 2026-12-22T06:09:24.482025+00:00

## Domain D: Price memory and reference levels

### D01 — First touch of the previous-day high/low

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: first-touch behaviour at previous-day extremes.
- Hypothesis: After: First touch of the previous-day high/low. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `prev_day_first_touch`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 606, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0283923144, "n": 561, "purged": 0, "z_oriented": 2.5259588535}`
- Results: discovery n=561, effect 0.02839, p=0.2497, gross 0.0284%, net -0.5716%; confirmation n=187, effect 0.01016, p=0.2969, gross 0.0102%, net -0.5899%; holdout n=322, effect 0.01146, p=0.6517, gross 0.0115%, net -0.5885%
- Checks: discovery_direction PASS (discovery effect 0.028392314401896556); confirmation_direction PASS (confirmation effect 0.010157003483674848); holdout_direction PASS (holdout effect 0.011461484205918578); holdout_bonferroni FAIL (holdout p=0.6517349433950975 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.404 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.6517349433950975 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.404 vs minimum 0.5
- Explanation: First touch of the previous-day high/low. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 322 trades averaged +0.0115% gross and -0.5885% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.6517349433950975 vs alpha/m=0.00037 (m=135)
- Fingerprint: `e6590fec28b8b80b6c13ea9117ffa23d6b8459a48af273f7f42c50940885ac81`; registered 2026-12-22T06:09:24.482025+00:00

### D02 — First cross of the previous-day close

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: previous-day close.
- Hypothesis: After: First cross of the previous-day close. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "level": "PDC"}`; builder `level_cross`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 709, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0039306593, "n": 681, "purged": 0, "z_oriented": 0.3755769574}`
- Results: discovery n=681, effect 0.00393, p=0.9869, gross 0.0039%, net -0.5961%; confirmation n=268, effect -0.01751, p=0.9443, gross -0.0175%, net -0.6175%; holdout n=428, effect -0.01241, p=0.9547, gross -0.0124%, net -0.6124%
- Checks: discovery_direction PASS (discovery effect 0.003930659295979375); confirmation_direction FAIL (confirmation effect -0.01751078632313875); holdout_direction FAIL (holdout effect -0.01240957510460938); holdout_bonferroni FAIL (holdout p=0.9547154093356055 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -3.157 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.01751078632313875; holdout_direction: holdout effect -0.01240957510460938; holdout_bonferroni: holdout p=0.9547154093356055 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -3.157 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: First cross of the previous-day close. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 428 trades averaged -0.0124% gross and -0.6124% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.01751078632313875
- Fingerprint: `c4d4270ea90be38a4a34d20db011e02a42eb486025d51f69c42c35a41ea85189`; registered 2026-12-22T06:09:24.482025+00:00

### D03 — First cross of the previous-day range midpoint

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: previous-day midpoint.
- Hypothesis: After: First cross of the previous-day range midpoint. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "level": "PDMID"}`; builder `level_cross`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 558, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0299114095, "n": 531, "purged": 0, "z_oriented": 2.4166380538}`
- Results: discovery n=531, effect 0.02991, p=0.5346, gross 0.0299%, net -0.5701%; confirmation n=215, effect 0.01623, p=0.5000, gross 0.0162%, net -0.5838%; holdout n=338, effect 0.00586, p=0.8224, gross 0.0059%, net -0.5941%
- Checks: discovery_direction PASS (discovery effect 0.029911409514275324); confirmation_direction PASS (confirmation effect 0.016229546505920473); holdout_direction PASS (holdout effect 0.005858211252612155); holdout_bonferroni FAIL (holdout p=0.8224244744972428 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.196 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.8224244744972428 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.196 vs minimum 0.5; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: First cross of the previous-day range midpoint. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 338 trades averaged +0.0059% gross and -0.5941% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.8224244744972428 vs alpha/m=0.00037 (m=135)
- Fingerprint: `22152ba171d63568e71896b825586fa11b3215092539ae63d81404131962d2ea`; registered 2026-12-22T06:09:24.482025+00:00

### D04 — Re-cross of the session open after 09:45

- Status: **PROMISING**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: current-day opening price.
- Hypothesis: After: Re-cross of the session open after 09:45. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "level": "OPEN", "min_bar": 6}`; builder `level_cross`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 778, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0411627923, "n": 752, "purged": 0, "z_oriented": 3.492308732}`
- Results: discovery n=752, effect 0.04116, p=0.2797, gross 0.0412%, net -0.5588%; confirmation n=340, effect 0.01122, p=0.6068, gross 0.0112%, net -0.5888%; holdout n=465, effect 0.01603, p=0.0187, gross 0.0160%, net -0.5840%
- Checks: discovery_direction PASS (discovery effect 0.041162792314687474); confirmation_direction PASS (confirmation effect 0.011216766661231267); holdout_direction PASS (holdout effect 0.016026523377997235); holdout_bonferroni FAIL (holdout p=0.01871038642007438 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.389 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.01871038642007438 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.389 vs minimum 0.5
- Explanation: Re-cross of the session open after 09:45. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 465 trades averaged +0.0160% gross and -0.5840% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.01871038642007438 vs alpha/m=0.00037 (m=135)
- Fingerprint: `f902188d1fd29b6fcc34279eb7c0eca9583af7be8c43042b55f7753257387554`; registered 2026-12-22T06:09:24.482025+00:00

### D05 — Break and retest of the 30-minute opening range

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: break and retest behaviour.
- Hypothesis: After: Break and retest of the 30-minute opening range. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `or_retest`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1227, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0149498962, "n": 1180, "purged": 0, "z_oriented": 1.8504952484}`
- Results: discovery n=1180, effect 0.01495, p=0.3743, gross 0.0149%, net -0.5850%; confirmation n=501, effect -0.00982, p=0.9100, gross -0.0098%, net -0.6098%; holdout n=700, effect -0.00579, p=0.7701, gross -0.0058%, net -0.6058%
- Checks: discovery_direction PASS (discovery effect 0.014949896192610166); confirmation_direction FAIL (confirmation effect -0.009822871148922356); holdout_direction FAIL (holdout effect -0.005793939119831598); holdout_bonferroni FAIL (holdout p=0.7701310338633593 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.388 vs minimum 0.5); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (6/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.009822871148922356; holdout_direction: holdout effect -0.005793939119831598; holdout_bonferroni: holdout p=0.7701310338633593 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.388 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Break and retest of the 30-minute opening range. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 700 trades averaged -0.0058% gross and -0.6058% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.009822871148922356
- Fingerprint: `8300eb42f2fc1e2b2a14b325c001d89adc596a87ba4dda06d09591396322be6e`; registered 2026-12-22T06:09:24.482025+00:00

### D06 — Close beyond the latest confirmed intraday swing high/low

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: recent swing highs and lows.
- Hypothesis: After: Close beyond the latest confirmed intraday swing high/low. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `swing_break`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 7822, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0101657054, "n": 5426, "purged": 0, "z_oriented": 3.5888944707}`
- Results: discovery n=5426, effect 0.01017, p=0.9342, gross 0.0102%, net -0.5898%; confirmation n=2158, effect 0.00636, p=0.8172, gross 0.0064%, net -0.5936%; holdout n=3054, effect 0.00314, p=0.9991, gross 0.0031%, net -0.5969%
- Checks: discovery_direction PASS (discovery effect 0.01016570543409466); confirmation_direction PASS (confirmation effect 0.006355921718188049); holdout_direction PASS (holdout effect 0.0031432394318953263); holdout_bonferroni FAIL (holdout p=0.9990760206882902 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.309 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.9990760206882902 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.309 vs minimum 0.5
- Explanation: Close beyond the latest confirmed intraday swing high/low. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 3054 trades averaged +0.0031% gross and -0.5969% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.9990760206882902 vs alpha/m=0.00037 (m=135)
- Fingerprint: `28c45f372534a7ee17b945332fc6bf36ae45c4d06c5c870ff1e8953ef5ce3ae9`; registered 2026-12-22T06:09:24.482025+00:00

### D07 — Prior tests of the previous-day extreme before the break

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief D: does the number of prior tests change outcomes?
- Hypothesis: Prior tests of the previous-day extreme before the break: number of prior tests in the session predicts 6-bar return after the break, in the break direction with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: number of prior tests in the session, 6-bar return after the break, in the break direction; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: number of prior tests in the session; outcome: 6-bar return after the break, in the break direction. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `level_tests_before_break`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0314786977, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0015437377, "n": 907, "x_mean": 4.8335170893, "y_mean": 0.0032453027, "z": -1.3587005018}`
- Results: discovery n=907, effect -0.00154, p=0.0871; confirmation n=334, effect 0.00197, p=0.7660; holdout n=537, effect 0.00047, p=0.6560
- Checks: discovery_direction PASS (discovery effect 0.0015437377108442057); confirmation_direction FAIL (confirmation effect -0.0019651006916249045); holdout_direction FAIL (holdout effect -0.00047121911642924205); holdout_bonferroni FAIL (holdout p=0.6560042374237609 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.305 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (6/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.0019651006916249045; holdout_direction: holdout effect -0.00047121911642924205; holdout_bonferroni: holdout p=0.6560042374237609 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.305 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction
- Explanation: Prior tests of the previous-day extreme before the break. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.0004712 (correlation +0.014), z=0.40, n=537. Status REJECTED: confirmation_direction: confirmation effect -0.0019651006916249045
- Fingerprint: `f910b6eb26d78bf0cd48664ab60832692bf3b1b236b2b92538ed4f22613d6320`; registered 2026-12-22T06:09:24.482025+00:00

### D08 — Close through a round 100-point level

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief D: round-number price regions.
- Hypothesis: After: Close through a round 100-point level. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "step": 100}`; builder `round_number_cross`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5442, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0087311216, "n": 2511, "purged": 0, "z_oriented": 1.0155155704}`
- Results: discovery n=2511, effect 0.00873, p=0.8156, gross 0.0087%, net -0.5913%; confirmation n=1846, effect 0.00114, p=0.6538, gross 0.0011%, net -0.5989%; holdout n=2725, effect 0.00535, p=0.8358, gross 0.0053%, net -0.5947%
- Checks: discovery_direction PASS (discovery effect 0.008731121584945954); confirmation_direction PASS (confirmation effect 0.001138754567430747); holdout_direction PASS (holdout effect 0.005345287357702771); holdout_bonferroni FAIL (holdout p=0.8357552141455749 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.612 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (10/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.8357552141455749 vs alpha/m=0.00037 (m=135); parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Close through a round 100-point level. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 2725 trades averaged +0.0053% gross and -0.5947% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.8357552141455749 vs alpha/m=0.00037 (m=135)
- Fingerprint: `f57c49b4958201e56e7b96908d9c8f01ed24a4f26ce2e6619bc6d5e4c925bda2`; registered 2026-12-22T06:09:24.482025+00:00

### D09 — Rejection at round 100-point levels versus 50-point levels

- Status: **PROMISING**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief D: rejection probability at round numbers.
- Hypothesis: Rejection at round 100-point levels versus 50-point levels: level is a multiple of 100 (1) or of 50 only (0) predicts touch bar closes back on the original side (1/0) with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: more rejection at round levels)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: level is a multiple of 100 (1) or of 50 only (0), touch bar closes back on the original side (1/0); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: level is a multiple of 100 (1) or of 50 only (0); outcome: touch bar closes back on the original side (1/0). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `round_number_rejection`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0186467515, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0185147887, "n": 19230, "x_mean": 0.4991159646, "y_mean": 0.4406136245, "z": -2.5788640738}`
- Results: discovery n=19230, effect -0.01851, p=0.0050; confirmation n=14094, effect -0.01095, p=0.0827; holdout n=22533, effect -0.01745, p=0.0053
- Checks: discovery_direction PASS (discovery effect 0.018514788691442546); confirmation_direction PASS (confirmation effect 0.010952282036723309); holdout_direction PASS (holdout effect 0.0174500770094097); holdout_bonferroni FAIL (holdout p=0.005262259504422624 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.942 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (12/12 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.005262259504422624 vs alpha/m=0.00037 (m=135)
- Explanation: Rejection at round 100-point levels versus 50-point levels. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.01745 (correlation -0.017), z=-2.56, n=22533. Status PROMISING: holdout_bonferroni: holdout p=0.005262259504422624 vs alpha/m=0.00037 (m=135)
- Fingerprint: `dee08b6e2e1f924ee3e0df1b2d92eb4e3114c7545d04012f7cdbe3881c4a76c8`; registered 2026-12-22T06:09:24.482025+00:00

### D10 — Approach momentum at the previous-day extreme

- Status: **EXPLORATORY**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief D: approach with increasing or decreasing momentum.
- Hypothesis: Approach momentum at the previous-day extreme: 6-bar approach move in ATR (in the touch direction) predicts 6-bar return after the touch, same direction with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: 6-bar approach move in ATR (in the touch direction), 6-bar return after the touch, same direction; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: 6-bar approach move in ATR (in the touch direction); outcome: 6-bar return after the touch, same direction. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `touch_approach_momentum`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.1636373718, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0314503992, "n": 420, "x_mean": 2.8453189398, "y_mean": 0.0353540385, "z": 2.6260074369}`
- Results: discovery n=420, effect 0.03145, p=0.0043; confirmation n=139, effect -0.00466, p=0.6098; holdout n=233, effect 0.00617, p=0.2765
- Checks: discovery_direction PASS (discovery effect 0.03145039915442343); confirmation_direction FAIL (confirmation effect -0.004661491835984158); holdout_direction PASS (holdout effect 0.006171332840604475); holdout_bonferroni FAIL (holdout p=0.27650042730180113 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.196 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (7/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.004661491835984158; holdout_bonferroni: holdout p=0.27650042730180113 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.196 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction
- Explanation: Approach momentum at the previous-day extreme. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.006171 (correlation +0.043), z=0.59, n=233. Status EXPLORATORY: confirmation_direction: confirmation effect -0.004661491835984158
- Fingerprint: `8cac07474eec1adbf6aa5b8b9a0499c199116dc0ec72f7712860aee0834519ce`; registered 2026-12-22T06:09:24.482025+00:00

## Domain E: Candle sequences and market memory

### E01 — Lag-1 autocorrelation of 5-minute returns

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: lagged returns and autocorrelation.
- Hypothesis: Lag-1 autocorrelation of 5-minute returns: bar return % predicts next bar return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: bar return %, next bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: bar return %; outcome: next bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"lag": 1}`; builder `autocorr`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0051037056, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0050388707, "n": 98842, "x_mean": -0.0004654464, "y_mean": -0.0004901932, "z": -0.5800580155}`
- Results: discovery n=98842, effect -0.00504, p=0.2809; confirmation n=39566, effect 0.01860, p=0.9953; holdout n=59349, effect 0.00257, p=0.6225
- Checks: discovery_direction PASS (discovery effect 0.005038870706072552); confirmation_direction FAIL (confirmation effect -0.018595481608235452); holdout_direction FAIL (holdout effect -0.0025688704027076953); holdout_bonferroni FAIL (holdout p=0.62246165865126 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.510 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (5/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.018595481608235452; holdout_direction: holdout effect -0.0025688704027076953; holdout_bonferroni: holdout p=0.62246165865126 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.510 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/12 calendar years hold the direction
- Explanation: Lag-1 autocorrelation of 5-minute returns. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.002569 (correlation +0.003), z=0.31, n=59349. Status REJECTED: confirmation_direction: confirmation effect -0.018595481608235452
- Fingerprint: `d3dc61d9efa0caa6b22df146830b303d3fe3f6978cfbfbf7e672f141d4a2d7e9`; registered 2026-12-22T06:09:24.482025+00:00

### E02 — Lag-2 autocorrelation of 5-minute returns

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: autocorrelation at multiple lags.
- Hypothesis: Lag-2 autocorrelation of 5-minute returns: bar return % predicts return two bars later % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: bar return %, return two bars later %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: bar return %; outcome: return two bars later %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"lag": 2}`; builder `autocorr`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0240148156, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0234750945, "n": 97488, "x_mean": -0.0004695451, "y_mean": -0.0004679529, "z": 0.9374778048}`
- Results: discovery n=97488, effect 0.02348, p=0.1743; confirmation n=39024, effect -0.01906, p=0.9991; holdout n=58536, effect -0.00403, p=0.6987
- Checks: discovery_direction PASS (discovery effect 0.023475094540916033); confirmation_direction FAIL (confirmation effect -0.01905574763806333); holdout_direction FAIL (holdout effect -0.004030935194373089); holdout_bonferroni FAIL (holdout p=0.6987481156882582 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.172 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (4/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.01905574763806333; holdout_direction: holdout effect -0.004030935194373089; holdout_bonferroni: holdout p=0.6987481156882582 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.172 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/12 calendar years hold the direction
- Explanation: Lag-2 autocorrelation of 5-minute returns. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.004031 (correlation -0.004), z=-0.52, n=58536. Status REJECTED: confirmation_direction: confirmation effect -0.01905574763806333
- Fingerprint: `8831ebd1d7d7f30fa83226f8c04cafd8b9bd7fea00b6097e3eb3d3399dd94667`; registered 2026-12-22T06:09:24.482025+00:00

### E03 — 30-minute momentum/reversal (6-bar return vs next 6 bars)

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: previous five/ten/twenty-candle structure.
- Hypothesis: 30-minute momentum/reversal (6-bar return vs next 6 bars): last 6-bar return % predicts next 6-bar return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: last 6-bar return %, next 6-bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: last 6-bar return %; outcome: next 6-bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"k": 6}`; builder `multi_bar_memory`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0033959035, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0033551481, "n": 14894, "x_mean": -0.0024587867, "y_mean": -0.0016410328, "z": -0.1098979446}`
- Results: discovery n=14894, effect -0.00336, p=0.4562; confirmation n=5962, effect -0.01473, p=0.2164; holdout n=8943, effect -0.00378, p=0.4107
- Checks: discovery_direction PASS (discovery effect 0.0033551480682405617); confirmation_direction PASS (confirmation effect 0.014734622001951917); holdout_direction PASS (holdout effect 0.003777581349188846); holdout_bonferroni FAIL (holdout p=0.41073700442836647 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.126 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years FAIL (4/12 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.41073700442836647 vs alpha/m=0.00037 (m=135); subperiod_years: 4/12 calendar years hold the direction
- Explanation: 30-minute momentum/reversal (6-bar return vs next 6 bars). Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.003778 (correlation -0.004), z=-0.23, n=8943. Status REJECTED: holdout_bonferroni: holdout p=0.41073700442836647 vs alpha/m=0.00037 (m=135)
- Fingerprint: `d632dd36b46277b902da89d104649a6f6b25ac2126e0e8ebdc4b27938ec75a65`; registered 2026-12-22T06:09:24.482025+00:00

### E04 — Four consecutive same-colour candles

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief E: consecutive bullish and bearish candles.
- Hypothesis: After: Four consecutive same-colour candles. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "n": 4}`; builder `candle_streak`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5401, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.004243349, "n": 4523, "purged": 0, "z_oriented": 1.2762859132}`
- Results: discovery n=4523, effect 0.00424, p=0.9982, gross 0.0042%, net -0.5958%; confirmation n=1923, effect 0.00614, p=0.3921, gross 0.0061%, net -0.5939%; holdout n=2833, effect 0.00169, p=0.9528, gross 0.0017%, net -0.5983%
- Checks: discovery_direction PASS (discovery effect 0.004243348962306472); confirmation_direction PASS (confirmation effect 0.00613931856560918); holdout_direction PASS (holdout effect 0.0016910186871053694); holdout_bonferroni FAIL (holdout p=0.9528453972524957 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.399 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (7/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.9528453972524957 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.399 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/12 calendar years hold the direction
- Explanation: Four consecutive same-colour candles. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 2833 trades averaged +0.0017% gross and -0.5983% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.9528453972524957 vs alpha/m=0.00037 (m=135)
- Fingerprint: `d837304d1a277d0bfbf6dd8f0b219f6810a1f7a7c30e3ed2f24b2a61662f5cd5`; registered 2026-12-22T06:09:24.482025+00:00

### E05 — Six consecutive same-colour candles

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief E: reversal after consecutive same-direction candles.
- Hypothesis: After: Six consecutive same-colour candles. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "n": 6}`; builder `candle_streak`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1032, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0035916055, "n": 912, "purged": 0, "z_oriented": 0.5069646739}`
- Results: discovery n=912, effect 0.00359, p=0.7771, gross 0.0036%, net -0.5964%; confirmation n=401, effect 0.00704, p=0.2354, gross 0.0070%, net -0.5930%; holdout n=684, effect 0.00533, p=0.6904, gross 0.0053%, net -0.5947%
- Checks: discovery_direction PASS (discovery effect 0.003591605454417936); confirmation_direction PASS (confirmation effect 0.007043725720005186); holdout_direction PASS (holdout effect 0.005333572729090249); holdout_bonferroni FAIL (holdout p=0.6904131247875959 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.485 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years FAIL (7/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.6904131247875959 vs alpha/m=0.00037 (m=135); subperiod_years: 7/12 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Six consecutive same-colour candles. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 684 trades averaged +0.0053% gross and -0.5947% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.6904131247875959 vs alpha/m=0.00037 (m=135)
- Fingerprint: `ba8e1585f773a4ad96d403b6e1e0b0ef169e89653f693d22d705e496c4b01032`; registered 2026-12-22T06:09:24.482025+00:00

### E06 — Four alternating candles

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief E: alternating directional candles.
- Hypothesis: After: Four alternating candles. Over 3 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: unclear)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 3 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 3}`; builder `alternating_candles`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 12047, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0013972017, "n": 6836, "purged": 0, "z_oriented": -0.7299471444}`
- Results: discovery n=6836, effect 0.00140, p=0.7880, gross 0.0014%, net -0.5986%; confirmation n=2667, effect -0.00033, p=0.6291, gross -0.0003%, net -0.6003%; holdout n=4158, effect -0.00032, p=0.5730, gross -0.0003%, net -0.6003%
- Checks: discovery_direction PASS (discovery effect 0.0013972017467731546); confirmation_direction FAIL (confirmation effect -0.0003342937947243624); holdout_direction FAIL (holdout effect -0.0003161508147729536); holdout_bonferroni FAIL (holdout p=0.5730389491492198 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.226 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (7/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.0003342937947243624; holdout_direction: holdout effect -0.0003161508147729536; holdout_bonferroni: holdout p=0.5730389491492198 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.226 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Four alternating candles. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 4158 trades averaged -0.0003% gross and -0.6003% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.0003342937947243624
- Fingerprint: `fb0e7a3f4a5d7570fa9a798cd89e17d4a5556a83d76ccbd81f6f2d0627509403`; registered 2026-12-22T06:09:24.482025+00:00

### E07 — Three same-direction candles with expanding bodies

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief E: candle body expansion.
- Hypothesis: After: Three same-direction candles with expanding bodies. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `body_expansion`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 3790, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0063498894, "n": 2807, "purged": 0, "z_oriented": 1.4440342557}`
- Results: discovery n=2807, effect 0.00635, p=0.8178, gross 0.0063%, net -0.5936%; confirmation n=1103, effect 0.00380, p=0.8170, gross 0.0038%, net -0.5962%; holdout n=1704, effect 0.00126, p=0.9126, gross 0.0013%, net -0.5987%
- Checks: discovery_direction PASS (discovery effect 0.0063498894023469215); confirmation_direction PASS (confirmation effect 0.0037961693213377527); holdout_direction PASS (holdout effect 0.0012620388005063292); holdout_bonferroni FAIL (holdout p=0.912618691907362 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.199 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.912618691907362 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.199 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Three same-direction candles with expanding bodies. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 1704 trades averaged +0.0013% gross and -0.5987% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.912618691907362 vs alpha/m=0.00037 (m=135)
- Fingerprint: `af8540f069472debdd410b3191239465ed1be04cecaf366f83368a746570b506`; registered 2026-12-22T06:09:24.482025+00:00

### E08 — Wick asymmetry over the last 6 bars

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: wick asymmetry.
- Hypothesis: Wick asymmetry over the last 6 bars: (lower - upper wicks) / total range, last 6 bars predicts next 6-bar return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: (lower - upper wicks) / total range, last 6 bars, next 6-bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (lower - upper wicks) / total range, last 6 bars; outcome: next 6-bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `wick_asymmetry`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.001047194, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0017697262, "n": 14892, "x_mean": 0.0063061008, "y_mean": -0.0020122575, "z": 0.1156354561}`
- Results: discovery n=14892, effect 0.00177, p=0.4540; confirmation n=5962, effect -0.01763, p=0.8203; holdout n=8943, effect -0.02279, p=0.9663
- Checks: discovery_direction PASS (discovery effect 0.0017697261790683737); confirmation_direction FAIL (confirmation effect -0.01763335082478914); holdout_direction FAIL (holdout effect -0.02278809891154079); holdout_bonferroni FAIL (holdout p=0.9662571360703228 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -12.877 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (3/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.01763335082478914; holdout_direction: holdout effect -0.02278809891154079; holdout_bonferroni: holdout p=0.9662571360703228 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -12.877 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/12 calendar years hold the direction
- Explanation: Wick asymmetry over the last 6 bars. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.02279 (correlation -0.020), z=-1.83, n=8943. Status REJECTED: confirmation_direction: confirmation effect -0.01763335082478914
- Fingerprint: `944897647e528e21630f88b545da3f1f2c1997fc5b49a25058f46bb602657980`; registered 2026-12-22T06:09:24.482025+00:00

### E09 — Large candle (>= 2 ATR) followed by a small candle (<= 0.5 ATR)

- Status: **INSUFFICIENT_DATA**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief E: large candle followed by small candle.
- Hypothesis: After: Large candle (>= 2 ATR) followed by a small candle (<= 0.5 ATR). Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `large_then_small`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 21, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.6268141582, "n": 16, "purged": 0, "z_oriented": -0.8978190697}`
- Results: discovery n=16, effect 0.62681, p=0.8491, gross 0.6268%, net 0.0262%; confirmation n=4, effect -0.04368, p=0.9375, gross -0.0437%, net -0.6437%; holdout n=9, effect -0.08397, p=0.9102, gross -0.0840%, net -0.6841%
- Checks: -
- Status reasons: discovery n=16 < 30 (PROVISIONAL minimum); confirmation n=4 < 20 (PROVISIONAL minimum); holdout n=9 < 20 (PROVISIONAL minimum); only 1 evaluable walk-forward folds
- Explanation: Large candle (>= 2 ATR) followed by a small candle (<= 0.5 ATR). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 9 trades averaged -0.0840% gross and -0.6841% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status INSUFFICIENT_DATA: discovery n=16 < 30 (PROVISIONAL minimum)
- Fingerprint: `83c9b5ae654be423fbdcfa9d1c5f3ba531b44a9b259a17d85295e5b709583fe7`; registered 2026-12-22T06:09:24.482025+00:00

### E10 — Six small candles followed by a large directional candle

- Status: **INSUFFICIENT_DATA**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief E: small candles followed by a large candle.
- Hypothesis: After: Six small candles followed by a large directional candle. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `quiet_then_large`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 6, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -1.8810943707, "n": 6, "purged": 0, "z_oriented": -1.1105589417}`
- Results: discovery n=6, effect 1.88109, p=0.3438, gross 1.8811%, net 1.2797%; confirmation n=2, effect -0.08361, p=1.0000, gross -0.0836%, net -0.6837%; holdout n=2, effect -0.00100, p=0.7500, gross -0.0010%, net -0.6010%
- Checks: -
- Status reasons: discovery n=6 < 30 (PROVISIONAL minimum); confirmation n=2 < 20 (PROVISIONAL minimum); holdout n=2 < 20 (PROVISIONAL minimum); only 0 evaluable walk-forward folds
- Explanation: Six small candles followed by a large directional candle. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 2 trades averaged -0.0010% gross and -0.6010% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status INSUFFICIENT_DATA: discovery n=6 < 30 (PROVISIONAL minimum)
- Fingerprint: `bdbe70eba0409e9b9ab9416c1cdaea69bb5b6544001f9cd13b4c22bf1847c3cc`; registered 2026-12-22T06:09:24.482025+00:00

### E11 — Share of bullish candles in the last 20 bars

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: previous twenty-candle structure.
- Hypothesis: Share of bullish candles in the last 20 bars: fraction of bullish bars (last 20) predicts next 12-bar return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: fraction of bullish bars (last 20), next 12-bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: fraction of bullish bars (last 20); outcome: next 12-bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"k": 20}`; builder `up_fraction`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0313592312, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0885610369, "n": 5416, "x_mean": 0.5025110783, "y_mean": -0.0037018942, "z": 2.0706045199}`
- Results: discovery n=5416, effect 0.08856, p=0.0192; confirmation n=2168, effect 0.14414, p=0.0164; holdout n=3252, effect 0.03764, p=0.1376
- Checks: discovery_direction PASS (discovery effect 0.08856103686382982); confirmation_direction PASS (confirmation effect 0.1441351350287455); holdout_direction PASS (holdout effect 0.0376353283144162); holdout_bonferroni FAIL (holdout p=0.13760724613312553 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.425 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/12 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.13760724613312553 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.425 vs minimum 0.5
- Explanation: Share of bullish candles in the last 20 bars. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.03764 (correlation +0.020), z=1.09, n=3252. Status REJECTED: holdout_bonferroni: holdout p=0.13760724613312553 vs alpha/m=0.00037 (m=135)
- Fingerprint: `7c545015d535b5e4779b2e63055af18ba13e09946799295059f24f07873a805a`; registered 2026-12-22T06:09:24.482025+00:00

### E12 — Lag-1 autocorrelation in HIGH-volatility regimes

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: does memory differ by volatility regime?
- Hypothesis: Lag-1 autocorrelation in HIGH-volatility regimes: bar return % (HIGH regime) predicts next bar return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: bar return % (HIGH regime), next bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: bar return % (HIGH regime); outcome: next bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"lag": 1, "vol_regime": "HIGH"}`; builder `autocorr`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.006714228, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0066266821, "n": 28251, "x_mean": -9.17242e-05, "y_mean": 0.0001240193, "z": -0.4809772328}`
- Results: discovery n=28251, effect -0.00663, p=0.3153; confirmation n=9490, effect 0.02761, p=0.9900; holdout n=17666, effect 0.00265, p=0.5652
- Checks: discovery_direction PASS (discovery effect 0.006626682070818353); confirmation_direction FAIL (confirmation effect -0.02761013023541381); holdout_direction FAIL (holdout effect -0.0026513817038942775); holdout_bonferroni FAIL (holdout p=0.5652249200038165 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.400 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (4/9 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.02761013023541381; holdout_direction: holdout effect -0.0026513817038942775; holdout_bonferroni: holdout p=0.5652249200038165 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.400 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/9 calendar years hold the direction
- Explanation: Lag-1 autocorrelation in HIGH-volatility regimes. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.002651 (correlation +0.003), z=0.16, n=17666. Status REJECTED: confirmation_direction: confirmation effect -0.02761013023541381
- Fingerprint: `64f4fe3ef3e7f38b6ff2f909e3e7b3b603a6c796c5de7420aa9528bf290b94ee`; registered 2026-12-22T06:09:24.482025+00:00

### E13 — Lag-1 autocorrelation in LOW-volatility regimes

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: does memory differ by volatility regime?
- Hypothesis: Lag-1 autocorrelation in LOW-volatility regimes: bar return % (LOW regime) predicts next bar return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: bar return % (LOW regime), next bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: bar return % (LOW regime); outcome: next bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"lag": 1, "vol_regime": "LOW"}`; builder `autocorr`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0254662081, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0251687552, "n": 28616, "x_mean": -0.0003569591, "y_mean": -0.0006403759, "z": -2.6648240255}`
- Results: discovery n=28616, effect -0.02517, p=0.0039; confirmation n=13359, effect 0.00700, p=0.7584; holdout n=28032, effect 0.00498, p=0.7318
- Checks: discovery_direction PASS (discovery effect 0.025168755172014744); confirmation_direction FAIL (confirmation effect -0.00699881482313912); holdout_direction FAIL (holdout effect -0.0049834186476065195); holdout_bonferroni FAIL (holdout p=0.7318312767294753 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.198 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (6/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.00699881482313912; holdout_direction: holdout effect -0.0049834186476065195; holdout_bonferroni: holdout p=0.7318312767294753 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.198 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction
- Explanation: Lag-1 autocorrelation in LOW-volatility regimes. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.004983 (correlation +0.005), z=0.62, n=28032. Status REJECTED: confirmation_direction: confirmation effect -0.00699881482313912
- Fingerprint: `50b9abcd69785c88f5c172109091e3730a1485572916ab34e8013bbd36e2c362`; registered 2026-12-22T06:09:24.482025+00:00

### E14 — Lag-1 autocorrelation in the opening segment

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: does memory differ by time of day?
- Hypothesis: Lag-1 autocorrelation in the opening segment: bar return % (09:15-09:45) predicts next bar return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: bar return % (09:15-09:45), next bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: bar return % (09:15-09:45); outcome: next bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"lag": 1, "segment": "OPENING"}`; builder `autocorr`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0453448044, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0418254585, "n": 6770, "x_mean": -0.0028747273, "y_mean": -0.0031983456, "z": 1.3662308564}`
- Results: discovery n=6770, effect 0.04183, p=0.0859; confirmation n=2710, effect 0.07271, p=0.0002; holdout n=4065, effect -0.03961, p=0.9394
- Checks: discovery_direction PASS (discovery effect 0.04182545849224347); confirmation_direction PASS (confirmation effect 0.07270682007672957); holdout_direction FAIL (holdout effect -0.039609442416332276); holdout_bonferroni FAIL (holdout p=0.939414193947039 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.947 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (5/12 calendar years hold the direction)
- Status reasons: holdout_direction: holdout effect -0.039609442416332276; holdout_bonferroni: holdout p=0.939414193947039 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.947 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/12 calendar years hold the direction
- Explanation: Lag-1 autocorrelation in the opening segment. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.03961 (correlation -0.042), z=-1.55, n=4065. Status REJECTED: holdout_direction: holdout effect -0.039609442416332276
- Fingerprint: `da58be6202001f050d0e1941694db5288cc98ff5a36a22fcf6eac675da4548c0`; registered 2026-12-22T06:09:24.482025+00:00

### E15 — Lag-1 autocorrelation in the midday segment

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief E: does memory differ by time of day?
- Hypothesis: Lag-1 autocorrelation in the midday segment: bar return % (11:30-14:30) predicts next bar return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: bar return % (11:30-14:30), next bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: bar return % (11:30-14:30); outcome: next bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"lag": 1, "segment": "MIDDAY"}`; builder `autocorr`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0078733975, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0080071862, "n": 48744, "x_mean": 0.0004280655, "y_mean": 0.0003728461, "z": -0.6120151753}`
- Results: discovery n=48744, effect -0.00801, p=0.2703; confirmation n=19512, effect 0.00172, p=0.5509; holdout n=29268, effect 0.00396, p=0.6526
- Checks: discovery_direction PASS (discovery effect 0.008007186151611334); confirmation_direction FAIL (confirmation effect -0.0017204365893683973); holdout_direction FAIL (holdout effect -0.003964981538529444); holdout_bonferroni FAIL (holdout p=0.6525833626522883 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.495 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.0017204365893683973; holdout_direction: holdout effect -0.003964981538529444; holdout_bonferroni: holdout p=0.6525833626522883 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.495 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction
- Explanation: Lag-1 autocorrelation in the midday segment. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.003965 (correlation +0.004), z=0.39, n=29268. Status REJECTED: confirmation_direction: confirmation effect -0.0017204365893683973
- Fingerprint: `1dcf173b1a3fa02d2ecf6e79570d2bc565606556a54aba226bb3bc6614286420`; registered 2026-12-22T06:09:24.482025+00:00

## Domain F: Market regime discovery

### F01 — Causal volatility regime persistence

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief F: regime duration and persistence.
- Hypothesis: Causal volatility regime persistence: rank of prior 20-session volatility predicts rank of today's volatility in the prior 250 sessions with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: rank of prior 20-session volatility, rank of today's volatility in the prior 250 sessions; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: rank of prior 20-session volatility; outcome: rank of today's volatility in the prior 250 sessions. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `vol_regime_persistence`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.5588436941, "direction_source": "DISCOVERY_PERIOD", "effect": 0.5248140417, "n": 1084, "x_mean": 0.4851586716, "y_mean": 0.498800738, "z": 13.873228974}`
- Results: discovery n=1084, effect 0.52481, p=0.0000; confirmation n=542, effect 0.53915, p=0.0000; holdout n=813, effect 0.46982, p=0.0000
- Checks: discovery_direction PASS (discovery effect 0.5248140416658282); confirmation_direction PASS (confirmation effect 0.5391469446086782); holdout_direction PASS (holdout effect 0.4698191619406665); holdout_bonferroni PASS (holdout p=5.24069450919983e-31 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.895 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/10 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Causal volatility regime persistence. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.4698 (correlation +0.497), z=11.52, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `19eecca19108184a390e5c2c832131bab2906f91036b4ae4c9f70e7194af78dc`; registered 2026-12-22T06:09:24.482025+00:00

### F02 — Trend regime follow-through

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief F: trend strength and directional persistence.
- Hypothesis: Trend regime follow-through: signed 10-session efficiency ratio predicts next session close-to-close return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: signed 10-session efficiency ratio, next session close-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: signed 10-session efficiency ratio; outcome: next session close-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `trend_regime_followthrough`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0241007373, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0673380355, "n": 1343, "x_mean": 0.0802509318, "y_mean": 0.0234348868, "z": 0.6862762007}`
- Results: discovery n=1343, effect 0.06734, p=0.2463; confirmation n=542, effect -0.12560, p=0.8797; holdout n=813, effect -0.04492, p=0.7646
- Checks: discovery_direction PASS (discovery effect 0.06733803549955684); confirmation_direction FAIL (confirmation effect -0.12559885499850948); holdout_direction FAIL (holdout effect -0.04492004610489864); holdout_bonferroni FAIL (holdout p=0.7645733953367997 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.667 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (4/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.12559885499850948; holdout_direction: holdout effect -0.04492004610489864; holdout_bonferroni: holdout p=0.7645733953367997 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.667 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction
- Explanation: Trend regime follow-through. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.04492 (correlation -0.026), z=-0.72, n=813. Status REJECTED: confirmation_direction: confirmation effect -0.12559885499850948
- Fingerprint: `86ddd36d92ff4cc03b518c4110aa162bb92d163d7bc641aff89ec72fb016b957`; registered 2026-12-22T06:09:24.482025+00:00

### F03 — Transition into the HIGH volatility regime and large moves

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief F: do regime transitions precede significant movement?
- Hypothesis: Transition into the HIGH volatility regime and large moves: session is a new HIGH-regime entry (1/0) predicts |session return| / trailing mean |return| with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: session is a new HIGH-regime entry (1/0), |session return| / trailing mean |return|; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: session is a new HIGH-regime entry (1/0); outcome: |session return| / trailing mean |return|. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `vol_transition_move`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0999100577, "direction_source": "DISCOVERY_PERIOD", "effect": 0.751525532, "n": 1083, "x_mean": 0.0147737765, "y_mean": 1.0394146761, "z": 2.0508864799}`
- Results: discovery n=1083, effect 0.75153, p=0.0201; confirmation n=542, effect -0.52470, p=0.9999; holdout n=813, effect -0.55264, p=1.0000
- Checks: discovery_direction PASS (discovery effect 0.7515255319602345); confirmation_direction FAIL (confirmation effect -0.5246963448105308); holdout_direction FAIL (holdout effect -0.5526383078911249); holdout_bonferroni FAIL (holdout p=0.9999998941377166 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.735 vs minimum 0.5); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (4/9 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.5246963448105308; holdout_direction: holdout effect -0.5526383078911249; holdout_bonferroni: holdout p=0.9999998941377166 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.735 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 4/9 calendar years hold the direction
- Explanation: Transition into the HIGH volatility regime and large moves. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.5526 (correlation -0.074), z=-5.19, n=813. Status REJECTED: confirmation_direction: confirmation effect -0.5246963448105308
- Fingerprint: `194d7af0c3078d47864b3f374b18d45745e83b75bfef2a25f948df9acdbb2e6e`; registered 2026-12-22T06:09:24.482025+00:00

### F04 — Data-driven (k-means) regimes predict session range

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief F: alternative data-driven regime classification.
- Hypothesis: Data-driven (k-means) regimes predict session range: regime's discovery-period mean log range predicts log(normalised session range) with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: positive)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: regime's discovery-period mean log range, log(normalised session range); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: regime's discovery-period mean log range; outcome: log(normalised session range). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"k": 4, "target": "range"}`; builder `kmeans_regime_predictive`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.2709471477, "direction_source": "DISCOVERY_PERIOD", "effect": 1.0, "n": 1084, "x_mean": -0.0812673799, "y_mean": -0.0812673799, "z": 6.8507701193}`
- Results: discovery n=1084, effect 1.00000, p=0.0000; confirmation n=542, effect 0.89315, p=3.3e-09; holdout n=813, effect 0.81912, p=3.13e-06
- Checks: discovery_direction PASS (discovery effect 1.0000000000000007); confirmation_direction PASS (confirmation effect 0.8931476656734174); holdout_direction PASS (holdout effect 0.8191204808682003); holdout_bonferroni PASS (holdout p=3.126912244539992e-06 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.819 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/10 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Data-driven (k-means) regimes predict session range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.8191 (correlation +0.199), z=4.52, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `6d712eb5d426877689c35f38a1bdc3d9991198b48821489c738b370791a6acb2`; registered 2026-12-22T06:09:24.482025+00:00

### F05 — Data-driven (k-means) regimes predict session direction

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief F: do regimes carry directional information?
- Hypothesis: Data-driven (k-means) regimes predict session direction: regime's discovery-period mean open-to-close return predicts session open-to-close return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: regime's discovery-period mean open-to-close return, session open-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: regime's discovery-period mean open-to-close return; outcome: session open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"k": 4, "target": "direction"}`; builder `kmeans_regime_predictive`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0012780937, "direction_source": "DISCOVERY_PERIOD", "effect": 1.0, "n": 1084, "x_mean": -0.0738112968, "y_mean": -0.0738112968, "z": 0.0532504473}`
- Results: discovery n=1084, effect 1.00000, p=0.4788; confirmation n=542, effect -7.16666, p=0.6098; holdout n=813, effect 3.44723, p=0.4071
- Checks: discovery_direction PASS (discovery effect 1.0000000000000122); confirmation_direction FAIL (confirmation effect -7.166656087420685); holdout_direction PASS (holdout effect 3.4472308170817416); holdout_bonferroni FAIL (holdout p=0.4071062270151324 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 3.447 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (3/10 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -7.166656087420685; holdout_bonferroni: holdout p=0.4071062270151324 vs alpha/m=0.00037 (m=135); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 3/10 calendar years hold the direction
- Explanation: Data-driven (k-means) regimes predict session direction. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +3.447 (correlation +0.007), z=0.23, n=813. Status REJECTED: confirmation_direction: confirmation effect -7.166656087420685
- Fingerprint: `4ddbb2beb7d4bd7abc38a201a59ead5be3864e0c6b2ffdebe237b132ffdf53ba`; registered 2026-12-22T06:09:24.482025+00:00

### F06 — Intraday memory regime persistence

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief F: directional autocorrelation as a regime dimension.
- Hypothesis: Intraday memory regime persistence: mean within-session lag-1 autocorrelation (prior 20 sessions) predicts today's within-session autocorrelation with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: mean within-session lag-1 autocorrelation (prior 20 sessions), today's within-session autocorrelation; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: mean within-session lag-1 autocorrelation (prior 20 sessions); outcome: today's within-session autocorrelation. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `memory_regime_persistence`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0502687689, "direction_source": "DISCOVERY_PERIOD", "effect": 0.1968027663, "n": 1334, "x_mean": -0.0243535885, "y_mean": -0.0246438158, "z": 1.6285494638}`
- Results: discovery n=1334, effect 0.19680, p=0.0517; confirmation n=542, effect 0.22976, p=0.0740; holdout n=813, effect 0.00579, p=0.4847
- Checks: discovery_direction PASS (discovery effect 0.1968027662701672); confirmation_direction PASS (confirmation effect 0.22975568195497356); holdout_direction PASS (holdout effect 0.00579431549828019); holdout_bonferroni FAIL (holdout p=0.4846603774017702 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.029 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.4846603774017702 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.029 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction
- Explanation: Intraday memory regime persistence. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.005794 (correlation +0.001), z=0.04, n=813. Status REJECTED: holdout_bonferroni: holdout p=0.4846603774017702 vs alpha/m=0.00037 (m=135)
- Fingerprint: `9655882d356215735bc431bc45a029cc483e201c739de89dd6bd60891e84e6c5`; registered 2026-12-22T06:09:24.482025+00:00

## Domain G: Calendar and session effects

### AUTO-S2-01 — Monday opening segment return

- Status: **EXPLORATORY**; economic verdict: NOT_TRADE_LIKE; origin: AUTONOMOUS_DISCOVERY; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: S2 scan of 20 weekday x segment cells: Monday OPENING mean -0.0938% (z=-3.43, n=266) in discovery.
- Hypothesis: Monday opening segment return: the mean of opening segment return % on Mondays differs from 0 in the direction seen in discovery. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The mean of opening segment return % on Mondays equals 0.
- Variables: opening segment return % on Mondays; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).
- Parameters: `{"from_bar": 0, "quantity": "segment_return", "to_bar": 5, "weekday": 0}`; builder `subset_mean`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.0938366155, "mean": -0.0938366155, "mu0": 0.0, "n": 266, "z": -3.4333918345}`
- Results: discovery n=266, effect -0.09384, p=0.0003; confirmation n=110, effect -0.11836, p=0.0032; holdout n=162, effect -0.03614, p=0.1319
- Checks: discovery_direction PASS (discovery effect 0.09383661551526633); confirmation_direction PASS (confirmation effect 0.11835830337839); holdout_direction PASS (holdout effect 0.03613662619151056); holdout_bonferroni FAIL (holdout p=0.1319250467262578 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.385 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.1319250467262578 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.385 vs minimum 0.5
- Explanation: Monday opening segment return. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.03614, z=-1.12, n=162. Status EXPLORATORY: holdout_bonferroni: holdout p=0.1319250467262578 vs alpha/m=0.00037 (m=135)
- Fingerprint: `3c090f977d58fdec9e80482f360b3d125ee87ba3065d01ddd17e6f720456cc8d`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S2-02 — Tuesday opening segment return

- Status: **EXPLORATORY**; economic verdict: NOT_TRADE_LIKE; origin: AUTONOMOUS_DISCOVERY; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: S2 scan of 20 weekday x segment cells: Tuesday OPENING mean -0.0724% (z=-3.30, n=270) in discovery.
- Hypothesis: Tuesday opening segment return: the mean of opening segment return % on Tuesdays differs from 0 in the direction seen in discovery. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The mean of opening segment return % on Tuesdays equals 0.
- Variables: opening segment return % on Tuesdays; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).
- Parameters: `{"from_bar": 0, "quantity": "segment_return", "to_bar": 5, "weekday": 1}`; builder `subset_mean`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.0724365846, "mean": -0.0724365846, "mu0": 0.0, "n": 270, "z": -3.3011210395}`
- Results: discovery n=270, effect -0.07244, p=0.0005; confirmation n=110, effect 0.02904, p=0.8115; holdout n=165, effect -0.07501, p=0.0022
- Checks: discovery_direction PASS (discovery effect 0.07243658464553233); confirmation_direction FAIL (confirmation effect -0.02904061372112884); holdout_direction PASS (holdout effect 0.07500879316523684); holdout_bonferroni FAIL (holdout p=0.0022003797007312162 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.036 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.02904061372112884; holdout_bonferroni: holdout p=0.0022003797007312162 vs alpha/m=0.00037 (m=135)
- Explanation: Tuesday opening segment return. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.07501, z=-2.85, n=165. Status EXPLORATORY: confirmation_direction: confirmation effect -0.02904061372112884
- Fingerprint: `c2db02e2cb686ab5eb2e090f1558559e5c799a0dd8ba128b006ea0ef85de79f3`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S2-03 — Wednesday opening segment return

- Status: **EXPLORATORY**; economic verdict: NOT_TRADE_LIKE; origin: AUTONOMOUS_DISCOVERY; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: S2 scan of 20 weekday x segment cells: Wednesday OPENING mean -0.0643% (z=-3.00, n=277) in discovery.
- Hypothesis: Wednesday opening segment return: the mean of opening segment return % on Wednesdays differs from 0 in the direction seen in discovery. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The mean of opening segment return % on Wednesdays equals 0.
- Variables: opening segment return % on Wednesdays; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).
- Parameters: `{"from_bar": 0, "quantity": "segment_return", "to_bar": 5, "weekday": 2}`; builder `subset_mean`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.0642811736, "mean": -0.0642811736, "mu0": 0.0, "n": 277, "z": -3.0005539494}`
- Results: discovery n=277, effect -0.06428, p=0.0013; confirmation n=108, effect -0.03026, p=0.1650; holdout n=161, effect -0.00598, p=0.3822
- Checks: discovery_direction PASS (discovery effect 0.06428117356244392); confirmation_direction PASS (confirmation effect 0.030258681943338608); holdout_direction PASS (holdout effect 0.0059801422592181165); holdout_bonferroni FAIL (holdout p=0.3821649742500388 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.093 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.3821649742500388 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.093 vs minimum 0.5
- Explanation: Wednesday opening segment return. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.00598, z=-0.30, n=161. Status EXPLORATORY: holdout_bonferroni: holdout p=0.3821649742500388 vs alpha/m=0.00037 (m=135)
- Fingerprint: `c7a19dd37bba05a795637ea9d60a2e8aa24bb379de708d8e675c2cf48438be99`; registered 2026-12-22T06:09:24.482025+00:00

### G01 — Monday sessions have a different range

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: day-of-week effects.
- Hypothesis: Monday sessions have a different range: session is a Monday (1/0) predicts normalised session range with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: session is a Monday (1/0), normalised session range; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: session is a Monday (1/0); outcome: normalised session range. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "monday_range"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0339383046, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0496738969, "n": 1334, "x_mean": 0.1971514243, "y_mean": 1.024537276, "z": 1.4250597464}`
- Results: discovery n=1334, effect 0.04967, p=0.0771; confirmation n=542, effect 0.13925, p=0.0108; holdout n=813, effect -0.02877, p=0.7845
- Checks: discovery_direction PASS (discovery effect 0.04967389693686088); confirmation_direction PASS (confirmation effect 0.13924707354222557); holdout_direction FAIL (holdout effect -0.02877413231405589); holdout_bonferroni FAIL (holdout p=0.7845124455906429 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.579 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction)
- Status reasons: holdout_direction: holdout effect -0.02877413231405589; holdout_bonferroni: holdout p=0.7845124455906429 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.579 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction
- Explanation: Monday sessions have a different range. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect -0.02877 (correlation -0.022), z=-0.79, n=813. Status REJECTED: holdout_direction: holdout effect -0.02877413231405589
- Fingerprint: `84d7911d1a8422d089d362b9a3a236617fc278ddf4070a82a36b547774c8d590`; registered 2026-12-22T06:09:24.482025+00:00

### G02 — Gaps after weekends versus weekday gaps

- Status: **PROMISING**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: gap behaviour following closures.
- Hypothesis: Gaps after weekends versus weekday gaps: previous session >= 3 calendar days earlier (1/0) predicts |gap| / trailing mean range with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: previous session >= 3 calendar days earlier (1/0), |gap| / trailing mean range; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: previous session >= 3 calendar days earlier (1/0); outcome: |gap| / trailing mean range. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "weekend_gap"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.107115653, "direction_source": "DISCOVERY_PERIOD", "effect": 0.1063206975, "n": 1334, "x_mean": 0.2151424288, "y_mean": 0.3520561961, "z": 4.1170835404}`
- Results: discovery n=1334, effect 0.10632, p=1.92e-05; confirmation n=542, effect 0.10925, p=0.0018; holdout n=813, effect 0.10987, p=0.0061
- Checks: discovery_direction PASS (discovery effect 0.10632069745692252); confirmation_direction PASS (confirmation effect 0.109246228494284); holdout_direction PASS (holdout effect 0.10987168507545153); holdout_bonferroni FAIL (holdout p=0.006129496008515705 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 1.033 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.006129496008515705 vs alpha/m=0.00037 (m=135)
- Explanation: Gaps after weekends versus weekday gaps. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.1099 (correlation +0.126), z=2.50, n=813. Status PROMISING: holdout_bonferroni: holdout p=0.006129496008515705 vs alpha/m=0.00037 (m=135)
- Fingerprint: `661c0c146cb88ca360a2c30b5a43f731ad6f0239bf198368784eca2079782d61`; registered 2026-12-22T06:09:24.482025+00:00

### G03 — Turn-of-month sessions (last + first 3) return

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: month-end behaviour.
- Hypothesis: Turn-of-month sessions (last + first 3) return: turn-of-month session (1/0) predicts close-to-close return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: turn-of-month session (1/0), close-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: turn-of-month session (1/0); outcome: close-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "turn_of_month"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.0001950138, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0005516294, "n": 1353, "x_mean": 0.1966001478, "y_mean": 0.0287032665, "z": -0.007501019}`
- Results: discovery n=1353, effect -0.00055, p=0.4970; confirmation n=542, effect 0.25482, p=0.9838; holdout n=799, effect 0.03307, p=0.6820
- Checks: discovery_direction PASS (discovery effect 0.0005516294285329175); confirmation_direction FAIL (confirmation effect -0.2548161152770906); holdout_direction FAIL (holdout effect -0.03307300404179758); holdout_bonferroni FAIL (holdout p=0.6820490997881615 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -59.955 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (4/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.2548161152770906; holdout_direction: holdout effect -0.03307300404179758; holdout_bonferroni: holdout p=0.6820490997881615 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -59.955 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction
- Explanation: Turn-of-month sessions (last + first 3) return. Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.03307 (correlation +0.018), z=0.47, n=799. Status REJECTED: confirmation_direction: confirmation effect -0.2548161152770906
- Fingerprint: `fd9a5075e37791da117499a24fc6dad357f04213cedc78d300707b7c701b3ddd`; registered 2026-12-22T06:09:24.482025+00:00

### G04 — Quarter turn sessions return

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: beginning and end of quarters.
- Hypothesis: Quarter turn sessions return: quarter-turn session (1/0) predicts close-to-close return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: quarter-turn session (1/0), close-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: quarter-turn session (1/0); outcome: close-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "quarter_turn"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0321492836, "direction_source": "DISCOVERY_PERIOD", "effect": 0.1450394526, "n": 1353, "x_mean": 0.066518847, "y_mean": 0.0287032665, "z": 1.2138476416}`
- Results: discovery n=1353, effect 0.14504, p=0.1124; confirmation n=542, effect 0.35765, p=0.0094; holdout n=799, effect 0.01054, p=0.4668
- Checks: discovery_direction PASS (discovery effect 0.1450394526015832); confirmation_direction PASS (confirmation effect 0.3576498714151735); holdout_direction PASS (holdout effect 0.010544520832813977); holdout_bonferroni FAIL (holdout p=0.4668163324495229 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.073 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years FAIL (7/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.4668163324495229 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.073 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction
- Explanation: Quarter turn sessions return. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.01054 (correlation +0.004), z=0.08, n=799. Status REJECTED: holdout_bonferroni: holdout p=0.4668163324495229 vs alpha/m=0.00037 (m=135)
- Fingerprint: `3fc943bafeeb644dcfb3ed93b1bfd18184350d10adefb228bebeabd4d8352395`; registered 2026-12-22T06:09:24.482025+00:00

### G05 — Last session of the month (open-to-close)

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: month-end behaviour.
- Hypothesis: Last session of the month (open-to-close): last session of the month (1/0) predicts open-to-close return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: last session of the month (1/0), open-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: last session of the month (1/0); outcome: open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "month_last_session"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0327466815, "direction_source": "DISCOVERY_PERIOD", "effect": 0.1431621079, "n": 1354, "x_mean": 0.0487444609, "y_mean": -0.0895730748, "z": 1.5417122492}`
- Results: discovery n=1354, effect 0.14316, p=0.0616; confirmation n=542, effect -0.18722, p=0.7830; holdout n=799, effect 0.05723, p=0.2749
- Checks: discovery_direction PASS (discovery effect 0.1431621079115694); confirmation_direction FAIL (confirmation effect -0.18721712522353062); holdout_direction PASS (holdout effect 0.05723452437693627); holdout_bonferroni FAIL (holdout p=0.27494010561505067 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.400 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years FAIL (6/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.18721712522353062; holdout_bonferroni: holdout p=0.27494010561505067 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.400 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction
- Explanation: Last session of the month (open-to-close). Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.05723 (correlation +0.020), z=0.60, n=799. Status REJECTED: confirmation_direction: confirmation effect -0.18721712522353062
- Fingerprint: `749419ecbed23fc8cf1ad60291f3ebc8bc3f144ac92c14ae1303b319742ae214`; registered 2026-12-22T06:09:24.482025+00:00

### G06 — Gap size after closures longer than a weekend (data-derived)

- Status: **PROMISING**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: holiday-adjacent behaviour (closure dates derived from the data; unverified before 2024).
- Hypothesis: Gap size after closures longer than a weekend (data-derived): session follows a longer closure (1/0) predicts |gap| / trailing mean range with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: session follows a longer closure (1/0), |gap| / trailing mean range; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: session follows a longer closure (1/0); outcome: |gap| / trailing mean range. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "post_closure_gap"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0271345223, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0466130569, "n": 1334, "x_mean": 0.059970015, "y_mean": 0.3520561961, "z": 1.0500879369}`
- Results: discovery n=1334, effect 0.04661, p=0.1468; confirmation n=542, effect 0.23156, p=0.0082; holdout n=813, effect 0.16809, p=0.0082
- Checks: discovery_direction PASS (discovery effect 0.046613056860705146); confirmation_direction PASS (confirmation effect 0.23155768099502158); holdout_direction PASS (holdout effect 0.16809321018916912); holdout_bonferroni FAIL (holdout p=0.008230917311405314 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 3.606 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.008230917311405314 vs alpha/m=0.00037 (m=135)
- Explanation: Gap size after closures longer than a weekend (data-derived). Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.1681 (correlation +0.113), z=2.40, n=813. Status PROMISING: holdout_bonferroni: holdout p=0.008230917311405314 vs alpha/m=0.00037 (m=135)
- Fingerprint: `2d800e75240cb0f433756bad6cd374a169905014c87a95d155f065ff535bfaee`; registered 2026-12-22T06:09:24.482025+00:00

### G07 — Session before a longer closure (data-derived)

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: holiday-adjacent behaviour (unverified before 2024).
- Hypothesis: Session before a longer closure (data-derived): next session is after a longer closure predicts open-to-close return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: next session is after a longer closure, open-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: next session is after a longer closure; outcome: open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "pre_closure"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.009791276, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0386437707, "n": 1354, "x_mean": 0.0605612999, "y_mean": -0.0895730748, "z": -0.3117757641}`
- Results: discovery n=1354, effect -0.03864, p=0.3776; confirmation n=542, effect 0.16564, p=0.8183; holdout n=812, effect 0.03566, p=0.6667
- Checks: discovery_direction PASS (discovery effect 0.03864377065275569); confirmation_direction FAIL (confirmation effect -0.1656401783714754); holdout_direction FAIL (holdout effect -0.03565803310078484); holdout_bonferroni FAIL (holdout p=0.6666775857418659 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.923 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (4/11 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.1656401783714754; holdout_direction: holdout effect -0.03565803310078484; holdout_bonferroni: holdout p=0.6666775857418659 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.923 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction
- Explanation: Session before a longer closure (data-derived). Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect +0.03566 (correlation +0.014), z=0.43, n=812. Status REJECTED: confirmation_direction: confirmation effect -0.1656401783714754
- Fingerprint: `eb4a7036453da9085286999e98e0210ac20ac88cee4cb849fdebff141442c095`; registered 2026-12-22T06:09:24.482025+00:00

### G08 — Session after an unusually large move (top decile)

- Status: **INSUFFICIENT_DATA**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief G: first session after unusually large moves.
- Hypothesis: Session after an unusually large move (top decile): previous session return % (top-decile |moves| only) predicts session close-to-close return % with a consistent slope sign out of sample. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: previous session return % (top-decile |moves| only), session close-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: previous session return % (top-decile |moves| only); outcome: session close-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"kind": "post_large_move"}`; builder `calendar_relation`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": -0.128196771, "direction_source": "DISCOVERY_PERIOD", "effect": -0.0952965451, "n": 134, "x_mean": -0.033322904, "y_mean": -0.0251743398, "z": -1.3533686275}`
- Results: discovery n=134, effect -0.09530, p=0.0880; confirmation n=44, effect -0.11572, p=0.0578; holdout n=68, effect -0.11447, p=0.1735
- Checks: -
- Status reasons: confirmation n=44 < 100 (PROVISIONAL minimum); holdout n=68 < 100 (PROVISIONAL minimum)
- Explanation: Session after an unusually large move (top decile). Discovery fixed a negative slope. Holdout (2022-10-03 to 2026-01-21): effect -0.1145 (correlation -0.176), z=-0.94, n=68. Status INSUFFICIENT_DATA: confirmation n=44 < 100 (PROVISIONAL minimum)
- Fingerprint: `777904cbda77d74685dfeec04382d6c465469ab959146f506d9dee48d4a976ff`; registered 2026-12-22T06:09:24.482025+00:00

### G09 — Expiry-related calendar effects

- Status: **INSUFFICIENT_DATA**; economic verdict: NOT_TESTED; origin: PRE_SPECIFIED; kind: UNTESTABLE; claim: PREDICTIVE_RELATION
- Motivation: Brief G: verified expiry-related effects only.
- Hypothesis: Expiry-related calendar effects (not testable with the available data). Tested direction: - (source: -; prior expectation: -)
- Null hypothesis: Not evaluated.
- Variables: -; data requirements: Verified external data not available
- Measurement: Not evaluated.
- Parameters: `{}`; builder `-`
- Sample requirements: -; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{}`
- Checks: -
- Status reasons: No verified historical NIFTY expiry dates are available (the NSE calendar file has none and expiry weekdays changed over 2015-2026); expiry dates must not be invented.
- Explanation: Expiry-related calendar effects: not tested — No verified historical NIFTY expiry dates are available (the NSE calendar file has none and expiry weekdays changed over 2015-2026); expiry dates must not be invented.
- Fingerprint: `48ca688ef30dbdaf5a7b29cb9f8d65754c258c1dfa8cd953a49e3c83a6315b1c`; registered 2026-12-22T06:09:24.482025+00:00

### G10 — Special-session behaviour (Muhurat, budget Saturdays)

- Status: **INSUFFICIENT_DATA**; economic verdict: NOT_TESTED; origin: PRE_SPECIFIED; kind: UNTESTABLE; claim: PREDICTIVE_RELATION
- Motivation: Brief G: special-session behaviour.
- Hypothesis: Special-session behaviour (Muhurat, budget Saturdays) (not testable with the available data). Tested direction: - (source: -; prior expectation: -)
- Null hypothesis: Not evaluated.
- Variables: -; data requirements: Verified external data not available
- Measurement: Not evaluated.
- Parameters: `{}`; builder `-`
- Sample requirements: -; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{}`
- Checks: -
- Status reasons: Special sessions are excluded upstream by the quality checks (5 sessions); no clean sample.
- Explanation: Special-session behaviour (Muhurat, budget Saturdays): not tested — Special sessions are excluded upstream by the quality checks (5 sessions); no clean sample.
- Fingerprint: `61b3898d9af3ea2b631b1cae49f2fad5dae722c0d3d982df21f52783942a3383`; registered 2026-12-22T06:09:24.482025+00:00

### G11 — Economic-news / event-driven effects

- Status: **INSUFFICIENT_DATA**; economic verdict: NOT_TESTED; origin: PRE_SPECIFIED; kind: UNTESTABLE; claim: PREDICTIVE_RELATION
- Motivation: Brief G: event effects only with a verified external dataset.
- Hypothesis: Economic-news / event-driven effects (not testable with the available data). Tested direction: - (source: -; prior expectation: -)
- Null hypothesis: Not evaluated.
- Variables: -; data requirements: Verified external data not available
- Measurement: Not evaluated.
- Parameters: `{}`; builder `-`
- Sample requirements: -; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{}`
- Checks: -
- Status reasons: No verified external event dataset is available; event labels must not be invented.
- Explanation: Economic-news / event-driven effects: not tested — No verified external event dataset is available; event labels must not be invented.
- Fingerprint: `422c40164eb7fc4de819d8e7a8e44e250edbb8cda015cf4c83f0e0e9c099db12`; registered 2026-12-22T06:09:24.482025+00:00

## Domain H: Multi-condition interactions

### AUTO-S6-01 — or_breakout within context 'segment_MIDDAY' (6 bars)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S6 interaction scan (252 condition x context x horizon cells): or_breakout + segment_MIDDAY oriented mean +0.0599% (z=4.05, n=222) versus the condition alone +0.0067% (n=1309) in discovery.
- Hypothesis: After: or_breakout within context 'segment_MIDDAY' (6 bars). Over 6 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"base": "or_breakout", "context": "segment_MIDDAY", "horizon": 6}`; builder `condition_in_context`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 222, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0585026798, "n": 222, "purged": 0, "z_oriented": 3.9574775318}`
- Results: discovery n=222, effect 0.05850, p=0.0019, gross 0.0585%, net -0.5415%; confirmation n=64, effect 0.02737, p=0.3540, gross 0.0274%, net -0.5726%; holdout n=86, effect -0.00360, p=0.8341, gross -0.0036%, net -0.6036%
- Checks: discovery_direction PASS (discovery effect 0.05850267981095269); confirmation_direction PASS (confirmation effect 0.02736828181799742); holdout_direction FAIL (holdout effect -0.003603509107638044); holdout_bonferroni FAIL (holdout p=0.8340828227000422 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.062 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.003603509107638044; holdout_bonferroni: holdout p=0.8340828227000422 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.062 vs minimum 0.5
- Explanation: or_breakout within context 'segment_MIDDAY' (6 bars). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 86 trades averaged -0.0036% gross and -0.6036% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.003603509107638044
- Fingerprint: `26256b7786ff56d7f53b22369c8fde03c910aa1fe64613d0e7bea2ebba9fe374`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S6-02 — or_breakout within context 'segment_MIDDAY' (12 bars)

- Status: **EXPLORATORY**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S6 interaction scan (252 condition x context x horizon cells): or_breakout + segment_MIDDAY oriented mean +0.0746% (z=3.33, n=222) versus the condition alone +0.0012% (n=1287) in discovery.
- Hypothesis: After: or_breakout within context 'segment_MIDDAY' (12 bars). Over 12 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"base": "or_breakout", "context": "segment_MIDDAY", "horizon": 12}`; builder `condition_in_context`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 222, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0731962029, "n": 222, "purged": 0, "z_oriented": 3.2720526999}`
- Results: discovery n=222, effect 0.07320, p=0.0044, gross 0.0732%, net -0.5268%; confirmation n=64, effect 0.01890, p=0.3540, gross 0.0189%, net -0.5811%; holdout n=86, effect 0.00224, p=0.7050, gross 0.0022%, net -0.5978%
- Checks: discovery_direction PASS (discovery effect 0.07319620292828449); confirmation_direction PASS (confirmation effect 0.01889836466423475); holdout_direction PASS (holdout effect 0.002236859258083453); holdout_bonferroni FAIL (holdout p=0.7049821944257213 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.031 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.7049821944257213 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.031 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: or_breakout within context 'segment_MIDDAY' (12 bars). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 86 trades averaged +0.0022% gross and -0.5978% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status EXPLORATORY: holdout_bonferroni: holdout p=0.7049821944257213 vs alpha/m=0.00037 (m=135)
- Fingerprint: `21c1ef05aca79f5a4edf706188b9295bcb8e3456c3eb454e1dbbf11488d3fa51`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S6-03 — open_recross within context 'trend_opposed' (12 bars)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S6 interaction scan (252 condition x context x horizon cells): open_recross + trend_opposed oriented mean +0.0970% (z=3.15, n=201) versus the condition alone +0.0399% (n=726) in discovery.
- Hypothesis: After: open_recross within context 'trend_opposed' (12 bars). Over 12 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"base": "open_recross", "context": "trend_opposed", "horizon": 12}`; builder `condition_in_context`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 217, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0969103023, "n": 201, "purged": 0, "z_oriented": 3.1451822779}`
- Results: discovery n=201, effect 0.09691, p=0.0081, gross 0.0969%, net -0.5031%; confirmation n=94, effect 0.04610, p=0.0607, gross 0.0461%, net -0.5539%; holdout n=125, effect 0.04347, p=0.0535, gross 0.0435%, net -0.5565%
- Checks: discovery_direction PASS (discovery effect 0.09691030232994777); confirmation_direction PASS (confirmation effect 0.0460985387897714); holdout_direction PASS (holdout effect 0.043470988285051686); holdout_bonferroni FAIL (holdout p=0.053515705803006394 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.449 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.053515705803006394 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.449 vs minimum 0.5
- Explanation: open_recross within context 'trend_opposed' (12 bars). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 125 trades averaged +0.0435% gross and -0.5565% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.053515705803006394 vs alpha/m=0.00037 (m=135)
- Fingerprint: `8a57947c9de891a99bfc8f3b3faecef212a7570fbcf8b2167b19d9d42a7a7c47`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S6-04 — or_breakout within context 'trend_opposed' (6 bars)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S6 interaction scan (252 condition x context x horizon cells): or_breakout + trend_opposed oriented mean +0.0406% (z=3.02, n=361) versus the condition alone +0.0067% (n=1309) in discovery.
- Hypothesis: After: or_breakout within context 'trend_opposed' (6 bars). Over 6 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"base": "or_breakout", "context": "trend_opposed", "horizon": 6}`; builder `condition_in_context`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 364, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0399760667, "n": 361, "purged": 0, "z_oriented": 2.9755601908}`
- Results: discovery n=361, effect 0.03998, p=0.3369, gross 0.0400%, net -0.5600%; confirmation n=143, effect 0.00266, p=0.4336, gross 0.0027%, net -0.5973%; holdout n=197, effect 0.01060, p=0.3873, gross 0.0106%, net -0.5894%
- Checks: discovery_direction PASS (discovery effect 0.03997606665844861); confirmation_direction PASS (confirmation effect 0.002658544337561721); holdout_direction PASS (holdout effect 0.01059817644616001); holdout_bonferroni FAIL (holdout p=0.38731166608867423 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.265 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.38731166608867423 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.265 vs minimum 0.5
- Explanation: or_breakout within context 'trend_opposed' (6 bars). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 197 trades averaged +0.0106% gross and -0.5894% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.38731166608867423 vs alpha/m=0.00037 (m=135)
- Fingerprint: `935fce95d6ab4833e9744eaca2c27bcfdffc7e65c049a5395320fca00227279e`; registered 2026-12-22T06:09:24.482025+00:00

### H01 — Opening-range breakout after a quiet previous session

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: volatility contraction + opening range breakout.
- Hypothesis: After: Opening-range breakout after a quiet previous session. Over close from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "max_prev_range_norm": 0.8}`; builder `or_breakout`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 509, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0583476141, "n": 509, "purged": 0, "z_oriented": 2.1058056065}`
- Results: discovery n=509, effect 0.05835, p=0.0176, gross 0.0583%, net -0.5416%; confirmation n=207, effect 0.08146, p=0.0398, gross 0.0815%, net -0.5185%; holdout n=309, effect 0.03241, p=0.1058, gross 0.0324%, net -0.5676%
- Checks: discovery_direction PASS (discovery effect 0.05834761408367185); confirmation_direction PASS (confirmation effect 0.08146280317446736); holdout_direction PASS (holdout effect 0.032411818137392114); holdout_bonferroni FAIL (holdout p=0.1057677990202316 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.555 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (9/11 calendar years hold the direction); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.1057677990202316 vs alpha/m=0.00037 (m=135)
- Explanation: Opening-range breakout after a quiet previous session. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 309 trades averaged +0.0324% gross and -0.5676% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.1057677990202316 vs alpha/m=0.00037 (m=135)
- Fingerprint: `85665bf743a659280b323c69a1c21479e14f4ed2b97a554103d2a741fe523703`; registered 2026-12-22T06:09:24.482025+00:00

### H02 — Rejection at the previous-day extreme after a trending previous session

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: previous-day trend + current-day rejection.
- Hypothesis: After: Rejection at the previous-day extreme after a trending previous session. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "prev_ret_pct": 0.5}`; builder `rejection_after_prev_trend`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 170, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0086414607, "n": 165, "purged": 0, "z_oriented": 0.4041063059}`
- Results: discovery n=165, effect 0.00864, p=0.6797, gross 0.0086%, net -0.5914%; confirmation n=69, effect -0.01000, p=0.6848, gross -0.0100%, net -0.6100%; holdout n=67, effect -0.02535, p=0.8341, gross -0.0254%, net -0.6254%
- Checks: discovery_direction PASS (discovery effect 0.008641460746639905); confirmation_direction FAIL (confirmation effect -0.009999028436694856); holdout_direction FAIL (holdout effect -0.02535491506103837); holdout_bonferroni FAIL (holdout p=0.8340802419418823 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -2.934 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (5/11 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.009999028436694856; holdout_direction: holdout effect -0.02535491506103837; holdout_bonferroni: holdout p=0.8340802419418823 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -2.934 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Rejection at the previous-day extreme after a trending previous session. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 67 trades averaged -0.0254% gross and -0.6254% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.009999028436694856
- Fingerprint: `90c1d22df420ca64f2d8cdfe92c5304d78409c33d94dde8ac95feaddda09db54`; registered 2026-12-22T06:09:24.482025+00:00

### H03 — Large candle (>= 2 ATR) followed by a failed continuation bar

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: large directional candle + failed continuation.
- Hypothesis: After: Large candle (>= 2 ATR) followed by a failed continuation bar. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `large_failed_continuation`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1618, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0085281239, "n": 1360, "purged": 0, "z_oriented": 0.7077580088}`
- Results: discovery n=1360, effect 0.00853, p=0.2395, gross 0.0085%, net -0.5915%; confirmation n=457, effect 0.00097, p=0.8132, gross 0.0010%, net -0.5990%; holdout n=728, effect 0.00530, p=0.2643, gross 0.0053%, net -0.5947%
- Checks: discovery_direction PASS (discovery effect 0.008528123911463674); confirmation_direction PASS (confirmation effect 0.0009734046034050992); holdout_direction PASS (holdout effect 0.005299993477780401); holdout_bonferroni FAIL (holdout p=0.2643413111856528 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.621 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.2643413111856528 vs alpha/m=0.00037 (m=135)
- Explanation: Large candle (>= 2 ATR) followed by a failed continuation bar. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 728 trades averaged +0.0053% gross and -0.5947% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.2643413111856528 vs alpha/m=0.00037 (m=135)
- Fingerprint: `86218961450f39e606c3b7724632a112131320b9c572d4b664bb491719155b8e`; registered 2026-12-22T06:09:24.482025+00:00

### H04 — Strong-body bar in the opening segment of a HIGH-volatility regime

- Status: **PROMISING**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: high volatility + time of day.
- Hypothesis: After: Strong-body bar in the opening segment of a HIGH-volatility regime. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6, "segment": "OPENING", "vol_regime": "HIGH"}`; builder `strong_body`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 164, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0059180144, "n": 144, "purged": 0, "z_oriented": -0.1217555565}`
- Results: discovery n=144, effect 0.00592, p=0.6615, gross 0.0059%, net -0.5940%; confirmation n=54, effect 0.04124, p=0.9332, gross 0.0412%, net -0.5588%; holdout n=94, effect 0.08794, p=0.0048, gross 0.0879%, net -0.5120%
- Checks: discovery_direction PASS (discovery effect 0.005918014363542812); confirmation_direction PASS (confirmation effect 0.04123732465663443); holdout_direction PASS (holdout effect 0.08794452108874776); holdout_bonferroni FAIL (holdout p=0.004773905233038709 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 14.860 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years FAIL (5/8 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.004773905233038709 vs alpha/m=0.00037 (m=135); subperiod_years: 5/8 calendar years hold the direction
- Explanation: Strong-body bar in the opening segment of a HIGH-volatility regime. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 94 trades averaged +0.0879% gross and -0.5120% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.004773905233038709 vs alpha/m=0.00037 (m=135)
- Fingerprint: `e62217e52089a43c13e7d63f55bcf644626886cc3f5ea94ee5aef72599245e66`; registered 2026-12-22T06:09:24.482025+00:00

### H05 — Rejection at the previous-day extreme after a >= 2 ATR approach

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: price-level rejection + momentum exhaustion.
- Hypothesis: After: Rejection at the previous-day extreme after a >= 2 ATR approach. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 6}`; builder `rejection_with_exhaustion`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 126, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0295141998, "n": 114, "purged": 0, "z_oriented": 1.3666226074}`
- Results: discovery n=114, effect 0.02951, p=0.3534, gross 0.0295%, net -0.5704%; confirmation n=35, effect 0.01866, p=0.6321, gross 0.0187%, net -0.5813%; holdout n=48, effect -0.02811, p=0.8113, gross -0.0281%, net -0.6281%
- Checks: discovery_direction PASS (discovery effect 0.029514199848972925); confirmation_direction PASS (confirmation effect 0.018660048799889712); holdout_direction FAIL (holdout effect -0.028106067827737835); holdout_bonferroni FAIL (holdout p=0.8112589200934983 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.952 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.028106067827737835; holdout_bonferroni: holdout p=0.8112589200934983 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.952 vs minimum 0.5; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Rejection at the previous-day extreme after a >= 2 ATR approach. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 48 trades averaged -0.0281% gross and -0.6281% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.028106067827737835
- Fingerprint: `bd074a7bb80545668f33d7eec805d338b16b72634fef252d7e1bb908a117d52a`; registered 2026-12-22T06:09:24.482025+00:00

### H06 — Pullback-and-resume bar inside a 10-session trend regime

- Status: **PROMISING**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: trend regime + pullback structure.
- Hypothesis: After: Pullback-and-resume bar inside a 10-session trend regime. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12}`; builder `trend_regime_pullback`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 3983, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0143300194, "n": 1439, "purged": 0, "z_oriented": -1.4879925356}`
- Results: discovery n=1439, effect 0.01433, p=0.2721, gross 0.0143%, net -0.5857%; confirmation n=572, effect 0.01158, p=0.8705, gross 0.0116%, net -0.5884%; holdout n=809, effect 0.03010, p=0.0393, gross 0.0301%, net -0.5699%
- Checks: discovery_direction PASS (discovery effect 0.01433001938422579); confirmation_direction PASS (confirmation effect 0.011581912834497596); holdout_direction PASS (holdout effect 0.030102339196452357); holdout_bonferroni FAIL (holdout p=0.03934950018566182 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 2.101 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (10/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.03934950018566182 vs alpha/m=0.00037 (m=135)
- Explanation: Pullback-and-resume bar inside a 10-session trend regime. Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 809 trades averaged +0.0301% gross and -0.5699% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.03934950018566182 vs alpha/m=0.00037 (m=135)
- Fingerprint: `30b804e3f243d49d24a079e4727894fdfca05d3e20bcfd9fdfe19ba1229664fa`; registered 2026-12-22T06:09:24.482025+00:00

### H06C — Pullback-and-resume bar without the trend-regime filter (component of H06)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Component for the H06 comparison.
- Hypothesis: After: Pullback-and-resume bar without the trend-regime filter (component of H06). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12, "regime_filter": false}`; builder `trend_regime_pullback`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 15038, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0104150722, "n": 4485, "purged": 0, "z_oriented": -2.1466593847}`
- Results: discovery n=4485, effect 0.01042, p=0.4289, gross 0.0104%, net -0.5896%; confirmation n=1816, effect 0.00914, p=0.2481, gross 0.0091%, net -0.5909%; holdout n=2609, effect 0.00666, p=0.0705, gross 0.0067%, net -0.5933%
- Checks: discovery_direction PASS (discovery effect 0.010415072158286704); confirmation_direction PASS (confirmation effect 0.009139521330969062); holdout_direction PASS (holdout effect 0.0066635985351051145); holdout_bonferroni FAIL (holdout p=0.07050756675071765 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.640 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_bonferroni: holdout p=0.07050756675071765 vs alpha/m=0.00037 (m=135)
- Explanation: Pullback-and-resume bar without the trend-regime filter (component of H06). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 2609 trades averaged +0.0067% gross and -0.5933% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.07050756675071765 vs alpha/m=0.00037 (m=135)
- Fingerprint: `11273a8525080dc0653010645c84f588fde17abdcbd523f559c2897396c57804`; registered 2026-12-22T06:09:24.482025+00:00

### H07 — First-hour direction carried into the afternoon after midday compression

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: opening direction + midday compression.
- Hypothesis: After: First-hour direction carried into the afternoon after midday compression. Over close from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "max_mid_morning_ratio": 0.6}`; builder `opening_direction_afternoon`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 598, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0703580223, "n": 598, "purged": 0, "z_oriented": 3.2290189392}`
- Results: discovery n=598, effect 0.07036, p=0.0063, gross 0.0704%, net -0.5296%; confirmation n=219, effect 0.05352, p=0.0523, gross 0.0535%, net -0.5465%; holdout n=436, effect -0.02614, p=0.9765, gross -0.0261%, net -0.6262%
- Checks: discovery_direction PASS (discovery effect 0.07035802234437888); confirmation_direction PASS (confirmation effect 0.05351609799554601); holdout_direction FAIL (holdout effect -0.02614485400151628); holdout_bonferroni FAIL (holdout p=0.9764656040268369 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.372 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (8/11 calendar years hold the direction); direction_symmetry FAIL (['natural_down'] significantly opposite)
- Status reasons: holdout_direction: holdout effect -0.02614485400151628; holdout_bonferroni: holdout p=0.9764656040268369 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.372 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; direction_symmetry: ['natural_down'] significantly opposite
- Explanation: First-hour direction carried into the afternoon after midday compression. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 436 trades averaged -0.0261% gross and -0.6262% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.02614485400151628
- Fingerprint: `4e2127ff3513637cb50592f182cff5c132a42004a6f9b78dc88707af27836660`; registered 2026-12-22T06:09:24.482025+00:00

### H07C — First-hour direction carried into the afternoon (component of H07)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Component for the H07 comparison.
- Hypothesis: After: First-hour direction carried into the afternoon (component of H07). Over close from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: continuation)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75}`; builder `opening_direction_afternoon`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1353, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0305670057, "n": 1353, "purged": 0, "z_oriented": 2.2999918606}`
- Results: discovery n=1353, effect 0.03057, p=0.0107, gross 0.0306%, net -0.5694%; confirmation n=542, effect 0.05092, p=0.0469, gross 0.0509%, net -0.5491%; holdout n=813, effect -0.00518, p=0.6842, gross -0.0052%, net -0.6052%
- Checks: discovery_direction PASS (discovery effect 0.030567005704114174); confirmation_direction PASS (confirmation effect 0.0509192911819541); holdout_direction FAIL (holdout effect -0.005176632304909197); holdout_bonferroni FAIL (holdout p=0.6841956089074632 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.169 vs minimum 0.5); walk_forward PASS (3/4 post-discovery folds hold the direction); subperiod_years PASS (8/12 calendar years hold the direction); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: holdout_direction: holdout effect -0.005176632304909197; holdout_bonferroni: holdout p=0.6841956089074632 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.169 vs minimum 0.5
- Explanation: First-hour direction carried into the afternoon (component of H07). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 813 trades averaged -0.0052% gross and -0.6052% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_direction: holdout effect -0.005176632304909197
- Fingerprint: `712401496d0da5e9719ddc550fa0583a6620800ea543538557fdc80d7a8c9083`; registered 2026-12-22T06:09:24.482025+00:00

### H08 — Opening gap (>= 0.3%) after a wide previous session

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: prior-session range + current opening.
- Hypothesis: After: Opening gap (>= 0.3%) after a wide previous session. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: gap fade)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12, "min_gap_pct": 0.3, "min_prev_range_norm": 1.2}`; builder `gap_fade`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 178, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0465476073, "n": 178, "purged": 0, "z_oriented": 0.8323937331}`
- Results: discovery n=178, effect 0.04655, p=0.3540, gross 0.0465%, net -0.5534%; confirmation n=97, effect -0.00234, p=0.5223, gross -0.0023%, net -0.6024%; holdout n=107, effect -0.02455, p=0.7847, gross -0.0245%, net -0.6245%
- Checks: discovery_direction PASS (discovery effect 0.04654760730954594); confirmation_direction FAIL (confirmation effect -0.0023376278532061027); holdout_direction FAIL (holdout effect -0.024548355767687626); holdout_bonferroni FAIL (holdout p=0.7847180175278262 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.527 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years FAIL (4/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.0023376278532061027; holdout_direction: holdout effect -0.024548355767687626; holdout_bonferroni: holdout p=0.7847180175278262 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.527 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Opening gap (>= 0.3%) after a wide previous session. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 107 trades averaged -0.0245% gross and -0.6245% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.0023376278532061027
- Fingerprint: `13bfe8e0bbd99302a606e0af1d817c057e8e0e30fbc3020acfcb8c1570216df4`; registered 2026-12-22T06:09:24.482025+00:00

### H08C — Opening gap (>= 0.3%) (component of H08)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Component for the H08 comparison.
- Hypothesis: After: Opening gap (>= 0.3%) (component of H08). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: gap fade)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"horizon": 12, "min_gap_pct": 0.3}`; builder `gap_fade`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 595, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0005745425, "n": 595, "purged": 0, "z_oriented": 0.0266667687}`
- Results: discovery n=595, effect 0.00057, p=0.4894, gross 0.0006%, net -0.5994%; confirmation n=334, effect -0.01694, p=0.9144, gross -0.0169%, net -0.6170%; holdout n=307, effect -0.01694, p=0.8552, gross -0.0169%, net -0.6169%
- Checks: discovery_direction PASS (discovery effect 0.0005745424573242683); confirmation_direction FAIL (confirmation effect -0.01693811869102259); holdout_direction FAIL (holdout effect -0.016937502138837244); holdout_bonferroni FAIL (holdout p=0.8552248797341819 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -29.480 vs minimum 0.5); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (4/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.01693811869102259; holdout_direction: holdout effect -0.016937502138837244; holdout_bonferroni: holdout p=0.8552248797341819 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -29.480 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: Opening gap (>= 0.3%) (component of H08). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 307 trades averaged -0.0169% gross and -0.6169% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.01693811869102259
- Fingerprint: `7c072de6bd5e33da283c30ee703f0f09a6c0001a7ca16326b39fa864a29a7fd6`; registered 2026-12-22T06:09:24.482025+00:00

### H09 — Repeated session-extreme tests with declining bar ranges

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: Brief H: repeated level tests + declining momentum.
- Hypothesis: After: Repeated session-extreme tests with declining bar ranges. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period). Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: reversal)
- Null hypothesis: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"declining_ranges": true, "horizon": 6, "min_tests": 2}`; builder `repeated_rejection_session_extreme`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1391, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0143400582, "n": 1311, "purged": 0, "z_oriented": 2.6526974817}`
- Results: discovery n=1311, effect 0.01434, p=0.2193, gross 0.0143%, net -0.5857%; confirmation n=537, effect -0.00011, p=0.5049, gross -0.0001%, net -0.6001%; holdout n=863, effect -0.00660, p=0.8959, gross -0.0066%, net -0.6066%
- Checks: discovery_direction PASS (discovery effect 0.014340058231762438); confirmation_direction FAIL (confirmation effect -0.00011233791939283138); holdout_direction FAIL (holdout effect -0.006603967446363748); holdout_bonferroni FAIL (holdout p=0.8959180106911203 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect -0.461 vs minimum 0.5); walk_forward FAIL (1/4 post-discovery folds hold the direction); subperiod_years PASS (8/12 calendar years hold the direction); parameter_sensitivity FAIL (1/2 parameter variants hold the direction in the holdout); direction_symmetry PASS (no side contradicts the hypothesis)
- Status reasons: confirmation_direction: confirmation effect -0.00011233791939283138; holdout_direction: holdout effect -0.006603967446363748; holdout_bonferroni: holdout p=0.8959180106911203 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect -0.461 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout
- Explanation: Repeated session-extreme tests with declining bar ranges. Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 863 trades averaged -0.0066% gross and -0.6066% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: confirmation_direction: confirmation effect -0.00011233791939283138
- Fingerprint: `8b9bcbb2a05926e3cb45209ecf5e1cdce66b4c9d01d0fe641619946b393fb542`; registered 2026-12-22T06:09:24.482025+00:00

## Domain I: Statistical and mathematical discovery

### AUTO-S5-01 — move_atr_36 in its discovery top decile (>= 5.1462)

- Status: **PROMISING**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S5 scan of 24 feature-decile cells: move_atr_36 HIGH decile (threshold 5.1462, from discovery data) 30-minute return mean +0.0409% (z=4.78, n=4266).
- Hypothesis: After: move_atr_36 in its discovery top decile (>= 5.1462). Over 6 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: LONG (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"feature": "move_atr_36", "horizon": 6, "side": "HIGH", "threshold": 5.1462}`; builder `feature_extreme`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5111, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0288279974, "n": 1098, "purged": 0, "z_oriented": 3.6319149247}`
- Results: discovery n=1098, effect 0.02883, p=0.0001, gross 0.0288%, net -0.5712%; confirmation n=489, effect 0.02169, p=0.0142, gross 0.0217%, net -0.5783%; holdout n=739, effect 0.01590, p=0.0053, gross 0.0159%, net -0.5841%
- Checks: discovery_direction PASS (discovery effect 0.028827997397955926); confirmation_direction PASS (confirmation effect 0.021688017786790133); holdout_direction PASS (holdout effect 0.015898536992948162); holdout_bonferroni FAIL (holdout p=0.005273463593488105 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.551 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout)
- Status reasons: holdout_bonferroni: holdout p=0.005273463593488105 vs alpha/m=0.00037 (m=135)
- Explanation: move_atr_36 in its discovery top decile (>= 5.1462). Tested LONG (discovery period). In the holdout (2022-10-03 to 2026-01-21) 739 trades averaged +0.0159% gross and -0.5841% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status PROMISING: holdout_bonferroni: holdout p=0.005273463593488105 vs alpha/m=0.00037 (m=135)
- Fingerprint: `19acc6f9d0769ea26dcbe05bdcb5a44f7836e1baec03628064db78cfcede0348`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S5-02 — dist_open_atr in its discovery top decile (>= 5.8894)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S5 scan of 24 feature-decile cells: dist_open_atr HIGH decile (threshold 5.8894, from discovery data) 30-minute return mean +0.0219% (z=3.63, n=8782).
- Hypothesis: After: dist_open_atr in its discovery top decile (>= 5.8894). Over 6 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: LONG (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"feature": "dist_open_atr", "horizon": 6, "side": "HIGH", "threshold": 5.8894}`; builder `feature_extreme`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 9919, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0221151057, "n": 1755, "purged": 0, "z_oriented": 3.6657903657}`
- Results: discovery n=1755, effect 0.02212, p=0.0001, gross 0.0221%, net -0.5779%; confirmation n=695, effect 0.01271, p=0.0434, gross 0.0127%, net -0.5873%; holdout n=1099, effect 0.00692, p=0.1258, gross 0.0069%, net -0.5931%
- Checks: discovery_direction PASS (discovery effect 0.02211510568602847); confirmation_direction PASS (confirmation effect 0.012712713363553278); holdout_direction PASS (holdout effect 0.006919961691183582); holdout_bonferroni FAIL (holdout p=0.12583728886506718 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.313 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout)
- Status reasons: holdout_bonferroni: holdout p=0.12583728886506718 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.313 vs minimum 0.5
- Explanation: dist_open_atr in its discovery top decile (>= 5.8894). Tested LONG (discovery period). In the holdout (2022-10-03 to 2026-01-21) 1099 trades averaged +0.0069% gross and -0.5931% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.12583728886506718 vs alpha/m=0.00037 (m=135)
- Fingerprint: `f05be7711d3a2238a57aabac3828207a8990c8d9d8215b7adfd001c383f70936`; registered 2026-12-22T06:09:24.482025+00:00

### AUTO-S5-03 — move_atr_6 in its discovery top decile (>= 1.9531)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: AUTONOMOUS_DISCOVERY; kind: EVENT; claim: PREDICTIVE_DIRECTION
- Motivation: S5 scan of 24 feature-decile cells: move_atr_6 HIGH decile (threshold 1.9531, from discovery data) 30-minute return mean +0.0172% (z=3.34, n=7865).
- Hypothesis: After: move_atr_6 in its discovery top decile (>= 1.9531). Over 6 bars from the next bar's open, the forward return keeps the direction observed in the discovery period. Tested direction: LONG (source: DISCOVERY_PERIOD; prior expectation: none (data-generated))
- Null hypothesis: The forward return after the condition has zero mean and zero median.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position; gross and net (approved costs) returns.
- Parameters: `{"feature": "move_atr_6", "horizon": 6, "side": "HIGH", "threshold": 1.9531}`; builder `feature_extreme`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 9124, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0107063437, "n": 2922, "purged": 0, "z_oriented": 2.2157591626}`
- Results: discovery n=2922, effect 0.01071, p=0.1871, gross 0.0107%, net -0.5893%; confirmation n=1195, effect 0.00986, p=0.0399, gross 0.0099%, net -0.5901%; holdout n=1639, effect 0.00571, p=0.3107, gross 0.0057%, net -0.5943%
- Checks: discovery_direction PASS (discovery effect 0.010706343721229902); confirmation_direction PASS (confirmation effect 0.009862184685708073); holdout_direction PASS (holdout effect 0.005709850823806429); holdout_bonferroni FAIL (holdout p=0.3106543519035063 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.533 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (12/12 calendar years hold the direction); parameter_sensitivity PASS (2/2 parameter variants hold the direction in the holdout)
- Status reasons: holdout_bonferroni: holdout p=0.3106543519035063 vs alpha/m=0.00037 (m=135)
- Explanation: move_atr_6 in its discovery top decile (>= 1.9531). Tested LONG (discovery period). In the holdout (2022-10-03 to 2026-01-21) 1639 trades averaged +0.0057% gross and -0.5943% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: holdout_bonferroni: holdout p=0.3106543519035063 vs alpha/m=0.00037 (m=135)
- Fingerprint: `c9f67f3c547f3a2d305c9aaa6828c4992aac01eb6103b2185529cfa4ca686731`; registered 2026-12-22T06:09:24.482025+00:00

### I01 — Direction of extreme 5-minute moves (> 3 sigma)

- Status: **PROMISING**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief I: tail behaviour and up/down asymmetry.
- Hypothesis: Direction of extreme 5-minute moves (> 3 sigma): the mean of extreme bar is down (1/0) differs from 0.5 in a consistent direction. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: 0.5)
- Variables: extreme bar is down (1/0); data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: extreme bar is down (1/0). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"k_sigma": 3.0}`; builder `tail_direction`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": 0.07, "mean": 0.57, "mu0": 0.5, "n": 1800, "z": 5.4203439936}`
- Results: discovery n=1800, effect 0.07000, p=2.97e-08; confirmation n=687, effect 0.11572, p=0.0000; holdout n=1196, effect 0.04431, p=0.0010
- Checks: discovery_direction PASS (discovery effect 0.06999999999999995); confirmation_direction PASS (confirmation effect 0.11572052401746724); holdout_direction PASS (holdout effect 0.044314381270903036); holdout_bonferroni FAIL (holdout p=0.0010436284246545869 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.633 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/12 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.0010436284246545869 vs alpha/m=0.00037 (m=135)
- Explanation: Direction of extreme 5-minute moves (> 3 sigma). Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.04431, z=3.08, n=1196. Status PROMISING: holdout_bonferroni: holdout p=0.0010436284246545869 vs alpha/m=0.00037 (m=135)
- Fingerprint: `46890322abff50d2b37fac166882fb95d177a5e05b57bdb903848a9573972409`; registered 2026-12-22T06:09:24.482025+00:00

### I02 — Signed body size x range and the next 30 minutes

- Status: **REJECTED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief I: candle range, body size and subsequent return.
- Hypothesis: Signed body size x range and the next 30 minutes: signed body fraction x range in ATR predicts next 6-bar return % with a consistent slope sign out of sample. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The slope of the outcome on the predictor is zero (no relation).
- Variables: signed body fraction x range in ATR, next 6-bar return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: signed body fraction x range in ATR; outcome: next 6-bar return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `body_range_signal`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"corr": 0.0282493831, "direction_source": "DISCOVERY_PERIOD", "effect": 0.0104090373, "n": 14884, "x_mean": 0.000618234, "y_mean": -0.0020284324, "z": 3.0655152949}`
- Results: discovery n=14884, effect 0.01041, p=0.0011; confirmation n=5961, effect -0.00243, p=0.6870; holdout n=8943, effect 0.00085, p=0.3932
- Checks: discovery_direction PASS (discovery effect 0.010409037252906216); confirmation_direction FAIL (confirmation effect -0.002432830863673263); holdout_direction PASS (holdout effect 0.0008536543500512263); holdout_bonferroni FAIL (holdout p=0.39320166623746633 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.082 vs minimum 0.5); walk_forward FAIL (2/4 post-discovery folds hold the direction); subperiod_years PASS (9/12 calendar years hold the direction)
- Status reasons: confirmation_direction: confirmation effect -0.002432830863673263; holdout_bonferroni: holdout p=0.39320166623746633 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.082 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction
- Explanation: Signed body size x range and the next 30 minutes. Discovery fixed a positive slope. Holdout (2022-10-03 to 2026-01-21): effect +0.0008537 (correlation +0.003), z=0.27, n=8943. Status REJECTED: confirmation_direction: confirmation effect -0.002432830863673263
- Fingerprint: `56674d0fa4624292e5fed48b662f61cee67c9e1a47265d652cb14104758e0191`; registered 2026-12-22T06:09:24.482025+00:00

### I03 — Overnight (gap) return drift

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief I: where does the index drift accrue?
- Hypothesis: Overnight (gap) return drift: the mean of overnight gap return % differs from 0 in a consistent direction. Tested direction: positive (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: 0)
- Variables: overnight gap return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: overnight gap return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"component": "overnight"}`; builder `session_component_mean`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": 0.1189694615, "mean": 0.1189694615, "mu0": 0.0, "n": 1353, "z": 5.2855174582}`
- Results: discovery n=1353, effect 0.11897, p=6.27e-08; confirmation n=542, effect 0.14305, p=9.45e-08; holdout n=813, effect 0.08573, p=1.39e-08
- Checks: discovery_direction PASS (discovery effect 0.11896946148069505); confirmation_direction PASS (confirmation effect 0.14305041386994702); holdout_direction PASS (holdout effect 0.08573311285674366); holdout_bonferroni PASS (holdout p=1.3939134573644416e-08 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.721 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (11/11 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Overnight (gap) return drift. Discovery fixed a positive mean deviation. Holdout (2022-10-03 to 2026-01-21): effect +0.08573, z=5.55, n=813. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `8033f4de4c19c9d3d9d55b2e387b7e0421e808b10e111e4cf240eca00547f4e8`; registered 2026-12-22T06:09:24.482025+00:00

### I04 — Intraday (open-to-close) return drift

- Status: **PROMISING**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief I: where does the index drift accrue?
- Hypothesis: Intraday (open-to-close) return drift: the mean of open-to-close return % differs from 0 in a consistent direction. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: 0)
- Variables: open-to-close return %; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{"component": "intraday"}`; builder `session_component_mean`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.0895730748, "mean": -0.0895730748, "mu0": 0.0, "n": 1354, "z": -4.2087742298}`
- Results: discovery n=1354, effect -0.08957, p=1.28e-05; confirmation n=542, effect -0.05892, p=0.0411; holdout n=813, effect -0.03528, p=0.0335
- Checks: discovery_direction PASS (discovery effect 0.0895730747525832); confirmation_direction PASS (confirmation effect 0.05892166564829924); holdout_direction PASS (holdout effect 0.03527743264016783); holdout_bonferroni FAIL (holdout p=0.03352326072588578 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (holdout/discovery effect 0.394 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (10/11 calendar years hold the direction)
- Status reasons: holdout_bonferroni: holdout p=0.03352326072588578 vs alpha/m=0.00037 (m=135); holdout_retention: holdout/discovery effect 0.394 vs minimum 0.5
- Explanation: Intraday (open-to-close) return drift. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.03528, z=-1.83, n=813. Status PROMISING: holdout_bonferroni: holdout p=0.03352326072588578 vs alpha/m=0.00037 (m=135)
- Fingerprint: `950939519e0ca42b3f3108432c4e6741abf50a2ef93e9d4e4e6dab1ed1f4e379`; registered 2026-12-22T06:09:24.482025+00:00

### I05 — Upside versus downside excursion over 12 bars

- Status: **VALIDATED**; economic verdict: NOT_TRADE_LIKE; origin: PRE_SPECIFIED; kind: RELATION; claim: PREDICTIVE_RELATION
- Motivation: Brief I: asymmetry between upward and downward movements.
- Hypothesis: Upside versus downside excursion over 12 bars: the mean of (max up excursion - max down excursion) / ATR over the next 12 bars differs from 0 in a consistent direction. Tested direction: negative (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean of the measured quantity equals the stated null value. (null value: 0)
- Variables: (max up excursion - max down excursion) / ATR over the next 12 bars; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Predictor: (none: mean test); outcome: (max up excursion - max down excursion) / ATR over the next 12 bars. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- Parameters: `{}`; builder `excursion_asymmetry`
- Sample requirements: {'confirmation': 100, 'discovery': 100, 'holdout': 100}; sensitivity variants: 0
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"direction_source": "DISCOVERY_PERIOD", "effect": -0.1833675708, "mean": -0.1833675708, "mu0": 0.0, "n": 8122, "z": -5.135361928}`
- Results: discovery n=8122, effect -0.18337, p=1.41e-07; confirmation n=3252, effect -0.25183, p=5.19e-07; holdout n=4878, effect -0.16792, p=1.82e-05
- Checks: discovery_direction PASS (discovery effect 0.1833675707590082); confirmation_direction PASS (confirmation effect 0.25183097429289425); holdout_direction PASS (holdout effect 0.16791841584835884); holdout_bonferroni PASS (holdout p=1.818349965103683e-05 vs alpha/m=0.00037 (m=135)); holdout_retention PASS (holdout/discovery effect 0.916 vs minimum 0.5); walk_forward PASS (4/4 post-discovery folds hold the direction); subperiod_years PASS (12/12 calendar years hold the direction)
- Status reasons: all applicable checks passed (thresholds PROVISIONAL)
- Explanation: Upside versus downside excursion over 12 bars. Discovery fixed a negative mean deviation. Holdout (2022-10-03 to 2026-01-21): effect -0.1679, z=-4.13, n=4878. Status VALIDATED: all applicable checks passed (thresholds PROVISIONAL)
- Fingerprint: `c61723ee534776d36d7aba00d4fa7bd6002c24456469b6fc571cbde7aa34175b`; registered 2026-12-22T06:09:24.482025+00:00

## Domain J: Strategy and setup discovery

### J01 — Momentum continuation setup (12-bar move crosses 2.5 ATR)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: momentum continuation.
- Hypothesis: After: Momentum continuation setup (12-bar move crosses 2.5 ATR). Over stop 1.5 ATR / target 3.0 ATR / max 24 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.5 ATR / target 3.0 ATR / max 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 24, "move_atr": 2.5, "stop_atr": 1.5, "target_atr": 3.0}`; builder `momentum_continuation`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5989, "mean_net_pct_tested_direction": -0.5925763797, "mean_oriented_gross_pct": 0.0074234884, "n": 4131, "purged": 0, "z_oriented": 1.9875011399}`
- Results: discovery n=4131, effect -0.59258, p=1.0000, gross 0.0074%, net -0.5926%; confirmation n=1623, effect -0.57867, p=1.0000, gross 0.0213%, net -0.5787%; holdout n=2300, effect -0.59060, p=1.0000, gross 0.0094%, net -0.5906%
- Checks: discovery_direction FAIL (discovery effect -0.5925763796756919); confirmation_direction FAIL (confirmation effect -0.5786650570299963); holdout_direction FAIL (holdout effect -0.5906026636290655); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5925763796756919; confirmation_direction: confirmation effect -0.5786650570299963; holdout_direction: holdout effect -0.5906026636290655; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Momentum continuation setup (12-bar move crosses 2.5 ATR). Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 2300 trades averaged +0.0094% gross and -0.5906% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5925763796756919
- Fingerprint: `b5b2e489c6f9bdca221a21d5bc1a5007b876247451a57eb78f86a36ab7447b42`; registered 2026-12-22T06:09:24.482025+00:00

### J02 — Mean-reversion setup (price 2.5 ATR from its 20-bar mean, fade)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: mean reversion.
- Hypothesis: After: Mean-reversion setup (price 2.5 ATR from its 20-bar mean, fade). Over stop 1.5 ATR / target 1.5 ATR / max 12 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.5 ATR / target 1.5 ATR / max 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"dev_atr": 2.5, "exit": "BRACKET", "horizon": 12, "stop_atr": 1.5, "target_atr": 1.5}`; builder `mean_reversion_stretch`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 2996, "mean_net_pct_tested_direction": -0.6058111866, "mean_oriented_gross_pct": 0.0058101382, "n": 2497, "purged": 0, "z_oriented": -1.4161616703}`
- Results: discovery n=2497, effect -0.60581, p=1.0000, gross -0.0058%, net -0.6058%; confirmation n=928, effect -0.61815, p=1.0000, gross -0.0182%, net -0.6181%; holdout n=1206, effect -0.61049, p=1.0000, gross -0.0105%, net -0.6105%
- Checks: discovery_direction FAIL (discovery effect -0.6058111865505351); confirmation_direction FAIL (confirmation effect -0.6181469854273121); holdout_direction FAIL (holdout effect -0.6104850032936462); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.6058111865505351; confirmation_direction: confirmation effect -0.6181469854273121; holdout_direction: holdout effect -0.6104850032936462; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Mean-reversion setup (price 2.5 ATR from its 20-bar mean, fade). Tested AGAINST the condition (reversal/fade) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 1206 trades averaged -0.0105% gross and -0.6105% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.6058111865505351
- Fingerprint: `07878d45b480c6ccc0feec35b1b2460b54bae584e5a28b554e2f271d967e1922`; registered 2026-12-22T06:09:24.482025+00:00

### J03 — Failed-breakout reversal setup (fade A01)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: failed breakout reversal.
- Hypothesis: After: Failed-breakout reversal setup (fade A01). Over stop 1.0 ATR / target 2.0 ATR / max 24 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.0 ATR / target 2.0 ATR / max 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 24, "lookback": 3, "stop_atr": 1.0, "target_atr": 2.0}`; builder `false_breakout_prev_day`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 832, "mean_net_pct_tested_direction": -0.5976202234, "mean_oriented_gross_pct": -0.0023796765, "n": 832, "purged": 0, "z_oriented": 0.2967329833}`
- Results: discovery n=832, effect -0.59762, p=1.0000, gross 0.0024%, net -0.5976%; confirmation n=336, effect -0.57561, p=1.0000, gross 0.0244%, net -0.5756%; holdout n=504, effect -0.60174, p=1.0000, gross -0.0017%, net -0.6017%
- Checks: discovery_direction FAIL (discovery effect -0.5976202234070704); confirmation_direction FAIL (confirmation effect -0.5756105950670994); holdout_direction FAIL (holdout effect -0.6017440410728293); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5976202234070704; confirmation_direction: confirmation effect -0.5756105950670994; holdout_direction: holdout effect -0.6017440410728293; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Failed-breakout reversal setup (fade A01). Tested AGAINST the condition (reversal/fade) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 504 trades averaged -0.0017% gross and -0.6017% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5976202234070704
- Fingerprint: `5b585fd257857a2223c5388ea3cb6a79d00c01e898c11790d47e48d400c614ae`; registered 2026-12-22T06:09:24.482025+00:00

### J04 — Opening-range breakout setup (stop at the range midpoint, exit at the close)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: range breakout.
- Hypothesis: After: Opening-range breakout setup (stop at the range midpoint, exit at the close). Over stop 1.0 ATR / target None ATR / max 75 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.0 ATR / target None ATR / max 75 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 75, "stop_atr": 1.0, "stop_or_mid": true, "target_atr": null}`; builder `or_breakout`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1323, "mean_net_pct_tested_direction": -0.5421006807, "mean_oriented_gross_pct": 0.0579012077, "n": 1322, "purged": 0, "z_oriented": 3.8007192989}`
- Results: discovery n=1322, effect -0.54210, p=1.0000, gross 0.0579%, net -0.5421%; confirmation n=539, effect -0.56670, p=1.0000, gross 0.0333%, net -0.5667%; holdout n=783, effect -0.59013, p=1.0000, gross 0.0099%, net -0.5901%
- Checks: discovery_direction FAIL (discovery effect -0.5421006806875135); confirmation_direction FAIL (confirmation effect -0.5667025165550637); holdout_direction FAIL (holdout effect -0.5901303820107615); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5421006806875135; confirmation_direction: confirmation effect -0.5667025165550637; holdout_direction: holdout effect -0.5901303820107615; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Opening-range breakout setup (stop at the range midpoint, exit at the close). Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 783 trades averaged +0.0099% gross and -0.5901% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5421006806875135
- Fingerprint: `87fc57e7dbe4522c8e7392e0fcdab41bf407a9a68dfa432f9f62181a5fe7d823`; registered 2026-12-22T06:09:24.482025+00:00

### J05 — Breakout-and-retest setup (opening range)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: breakout and retest.
- Hypothesis: After: Breakout-and-retest setup (opening range). Over stop 1.0 ATR / target 2.0 ATR / max 36 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.0 ATR / target 2.0 ATR / max 36 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 36, "stop_atr": 1.0, "target_atr": 2.0}`; builder `or_retest`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1227, "mean_net_pct_tested_direction": -0.5833349504, "mean_oriented_gross_pct": 0.0166637384, "n": 1227, "purged": 0, "z_oriented": 2.7752667378}`
- Results: discovery n=1227, effect -0.58333, p=1.0000, gross 0.0167%, net -0.5833%; confirmation n=507, effect -0.60819, p=1.0000, gross -0.0082%, net -0.6082%; holdout n=720, effect -0.60433, p=1.0000, gross -0.0043%, net -0.6043%
- Checks: discovery_direction FAIL (discovery effect -0.583334950429878); confirmation_direction FAIL (confirmation effect -0.6081934496761694); holdout_direction FAIL (holdout effect -0.6043334180387308); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.583334950429878; confirmation_direction: confirmation effect -0.6081934496761694; holdout_direction: holdout effect -0.6043334180387308; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Breakout-and-retest setup (opening range). Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 720 trades averaged -0.0043% gross and -0.6043% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.583334950429878
- Fingerprint: `bf7b4ff65fa39cf7ed5c1cdda015dd7a43f1a4a0c7f355dfa571996788b45583`; registered 2026-12-22T06:09:24.482025+00:00

### J06 — Pullback continuation setup inside an intraday trend

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: pullback continuation.
- Hypothesis: After: Pullback continuation setup inside an intraday trend. Over stop 1.5 ATR / target 2.5 ATR / max 24 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.5 ATR / target 2.5 ATR / max 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 24, "stop_atr": 1.5, "target_atr": 2.5}`; builder `intraday_trend_pullback`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1775, "mean_net_pct_tested_direction": -0.5836754166, "mean_oriented_gross_pct": 0.0163317736, "n": 1417, "purged": 0, "z_oriented": 2.8806247912}`
- Results: discovery n=1417, effect -0.58368, p=1.0000, gross 0.0163%, net -0.5837%; confirmation n=545, effect -0.58996, p=1.0000, gross 0.0100%, net -0.5900%; holdout n=737, effect -0.58267, p=1.0000, gross 0.0173%, net -0.5827%
- Checks: discovery_direction FAIL (discovery effect -0.5836754166175766); confirmation_direction FAIL (confirmation effect -0.5899569021487704); holdout_direction FAIL (holdout effect -0.582672051397503); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5836754166175766; confirmation_direction: confirmation effect -0.5899569021487704; holdout_direction: holdout effect -0.582672051397503; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Pullback continuation setup inside an intraday trend. Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 737 trades averaged +0.0173% gross and -0.5827% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5836754166175766
- Fingerprint: `734f4e33e0ae8ae5b25ad068c5b6bfc80dbe831e62ed38ffe61ba7e01a15fed1`; registered 2026-12-22T06:09:24.482025+00:00

### J07 — Volatility-expansion setup (compression then expansion bar)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: volatility expansion.
- Hypothesis: After: Volatility-expansion setup (compression then expansion bar). Over stop 1.0 ATR / target 2.0 ATR / max 24 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.0 ATR / target 2.0 ATR / max 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 24, "stop_atr": 1.0, "target_atr": 2.0}`; builder `compression_expansion`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 160, "mean_net_pct_tested_direction": -0.5740484975, "mean_oriented_gross_pct": 0.02594674, "n": 157, "purged": 0, "z_oriented": 2.088947793}`
- Results: discovery n=157, effect -0.57405, p=1.0000, gross 0.0259%, net -0.5740%; confirmation n=63, effect -0.56505, p=1.0000, gross 0.0349%, net -0.5651%; holdout n=121, effect -0.60444, p=1.0000, gross -0.0044%, net -0.6044%
- Checks: discovery_direction FAIL (discovery effect -0.5740484975352329); confirmation_direction FAIL (confirmation effect -0.5650540611154768); holdout_direction FAIL (holdout effect -0.6044415792711152); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/11 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5740484975352329; confirmation_direction: confirmation effect -0.5650540611154768; holdout_direction: holdout effect -0.6044415792711152; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/11 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Volatility-expansion setup (compression then expansion bar). Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 121 trades averaged -0.0044% gross and -0.6044% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5740484975352329
- Fingerprint: `ff0365eacafa0ee0d15fb03b698582aca9ef9a5b91014cf9fa0f0977c0a5ca59`; registered 2026-12-22T06:09:24.482025+00:00

### J08 — Session-level directional setup (first hour >= 0.3%, hold to close)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: session-level directional setups.
- Hypothesis: After: Session-level directional setup (first hour >= 0.3%, hold to close). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "min_move_pct": 0.3}`; builder `first_hour_directional`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 523, "mean_net_pct_tested_direction": -0.5436085651, "mean_oriented_gross_pct": 0.0563972974, "n": 523, "purged": 0, "z_oriented": 1.0519684776}`
- Results: discovery n=523, effect -0.54361, p=1.0000, gross 0.0564%, net -0.5436%; confirmation n=225, effect -0.49614, p=1.0000, gross 0.1038%, net -0.4961%; holdout n=266, effect -0.61791, p=1.0000, gross -0.0179%, net -0.6179%
- Checks: discovery_direction FAIL (discovery effect -0.543608565059236); confirmation_direction FAIL (confirmation effect -0.4961399647532688); holdout_direction FAIL (holdout effect -0.61791291733014); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.543608565059236; confirmation_direction: confirmation effect -0.4961399647532688; holdout_direction: holdout effect -0.61791291733014; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Session-level directional setup (first hour >= 0.3%, hold to close). Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 266 trades averaged -0.0179% gross and -0.6179% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.543608565059236
- Fingerprint: `7f7cb054cc38da9754903d1a5c795b6abc8acc0e8f95ca21694cf88652f1e245`; registered 2026-12-22T06:09:24.482025+00:00

### J09 — Regime-conditioned momentum (J01 only when aligned with the 10-session trend)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: regime-conditioned setups.
- Hypothesis: After: Regime-conditioned momentum (J01 only when aligned with the 10-session trend). Over stop 1.5 ATR / target 3.0 ATR / max 24 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.5 ATR / target 3.0 ATR / max 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 24, "move_atr": 2.5, "regime_aligned": true, "stop_atr": 1.5, "target_atr": 3.0}`; builder `momentum_continuation`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 8
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1471, "mean_net_pct_tested_direction": -0.6134535646, "mean_oriented_gross_pct": -0.0134556794, "n": 1032, "purged": 0, "z_oriented": -1.4575190036}`
- Results: discovery n=1032, effect -0.61345, p=1.0000, gross -0.0135%, net -0.6135%; confirmation n=415, effect -0.59800, p=1.0000, gross 0.0020%, net -0.5980%; holdout n=562, effect -0.60714, p=1.0000, gross -0.0071%, net -0.6071%
- Checks: discovery_direction FAIL (discovery effect -0.6134535646331075); confirmation_direction FAIL (confirmation effect -0.5980040383021419); holdout_direction FAIL (holdout effect -0.6071404043648447); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/8 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.6134535646331075; confirmation_direction: confirmation effect -0.5980040383021419; holdout_direction: holdout effect -0.6071404043648447; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/8 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Regime-conditioned momentum (J01 only when aligned with the 10-session trend). Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 562 trades averaged -0.0071% gross and -0.6071% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.6134535646331075
- Fingerprint: `ef1fc6d0938fbed8ab00c072f699786b0430ec9421460bdfe3fff860bf2b901f`; registered 2026-12-22T06:09:24.482025+00:00

### J10 — Multi-condition setup: quiet previous session + opening-range breakout

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: multi-condition setups.
- Hypothesis: After: Multi-condition setup: quiet previous session + opening-range breakout. Over stop 1.0 ATR / target None ATR / max 75 bars from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit stop 1.0 ATR / target None ATR / max 75 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "BRACKET", "horizon": 75, "max_prev_range_norm": 0.8, "stop_atr": 1.0, "stop_or_mid": true, "target_atr": null}`; builder `or_breakout`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 509, "mean_net_pct_tested_direction": -0.5318484849, "mean_oriented_gross_pct": 0.0681459728, "n": 509, "purged": 0, "z_oriented": 3.2443208498}`
- Results: discovery n=509, effect -0.53185, p=1.0000, gross 0.0681%, net -0.5318%; confirmation n=207, effect -0.54781, p=1.0000, gross 0.0522%, net -0.5478%; holdout n=309, effect -0.58453, p=1.0000, gross 0.0154%, net -0.5845%
- Checks: discovery_direction FAIL (discovery effect -0.531848484875343); confirmation_direction FAIL (confirmation effect -0.5478146672931726); holdout_direction FAIL (holdout effect -0.5845292745316042); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/11 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.531848484875343; confirmation_direction: confirmation effect -0.5478146672931726; holdout_direction: holdout effect -0.5845292745316042; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Multi-condition setup: quiet previous session + opening-range breakout. Tested WITH the condition's direction (continuation) (pre declared). In the holdout (2022-10-03 to 2026-01-21) 309 trades averaged +0.0154% gross and -0.5845% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.531848484875343
- Fingerprint: `cc3fe707b6e6b66a65e110d10000dcec8e3c997581d76a15f326db0b7196a81d`; registered 2026-12-22T06:09:24.482025+00:00

### J11 — Overnight hold (buy at the last bar's open, sell at the next open)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J/I: longer holding horizons and where the drift accrues.
- Hypothesis: After: Overnight hold (buy at the last bar's open, sell at the next open). Over next open from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: LONG (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit next open; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"bar": 73, "exit": "NEXT_OPEN", "horizon": 1}`; builder `every_session_bar`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1354, "mean_net_pct_tested_direction": -0.4827239188, "mean_oriented_gross_pct": 0.1173934747, "n": 1353, "purged": 1, "z_oriented": 6.0449381001}`
- Results: discovery n=1353, effect -0.48272, p=1.0000, gross 0.1174%, net -0.4827%; confirmation n=541, effect -0.45491, p=1.0000, gross 0.1452%, net -0.4549%; holdout n=812, effect -0.52079, p=1.0000, gross 0.0793%, net -0.5208%
- Checks: discovery_direction FAIL (discovery effect -0.4827239187536876); confirmation_direction FAIL (confirmation effect -0.45491060858809923); holdout_direction FAIL (holdout effect -0.5207932771894772); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction)
- Status reasons: discovery_direction: discovery effect -0.4827239187536876; confirmation_direction: confirmation effect -0.45491060858809923; holdout_direction: holdout effect -0.5207932771894772; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction
- Explanation: Overnight hold (buy at the last bar's open, sell at the next open). Tested LONG (pre declared). In the holdout (2022-10-03 to 2026-01-21) 812 trades averaged +0.0793% gross and -0.5208% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.4827239187536876
- Fingerprint: `cf2aca8bc5337bb9a2978d8942944753c47dd13228f34b428d5d59d33727840c`; registered 2026-12-22T06:09:24.482025+00:00

### J12 — Intraday hold (buy at 09:20 open, sell at the close)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: session-level holding.
- Hypothesis: After: Intraday hold (buy at 09:20 open, sell at the close). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: LONG (source: PRE_DECLARED; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"bar": 0, "exit": "CLOSE", "horizon": 75}`; builder `every_session_bar`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1354, "mean_net_pct_tested_direction": -0.6335738044, "mean_oriented_gross_pct": -0.0336074118, "n": 1353, "purged": 0, "z_oriented": -1.3420283774}`
- Results: discovery n=1353, effect -0.63357, p=1.0000, gross -0.0336%, net -0.6336%; confirmation n=542, effect -0.63158, p=1.0000, gross -0.0316%, net -0.6316%; holdout n=813, effect -0.60642, p=1.0000, gross -0.0064%, net -0.6064%
- Checks: discovery_direction FAIL (discovery effect -0.6335738043988555); confirmation_direction FAIL (confirmation effect -0.6315774913796992); holdout_direction FAIL (holdout effect -0.6064192914621602); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction)
- Status reasons: discovery_direction: discovery effect -0.6335738043988555; confirmation_direction: confirmation effect -0.6315774913796992; holdout_direction: holdout effect -0.6064192914621602; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction
- Explanation: Intraday hold (buy at 09:20 open, sell at the close). Tested LONG (pre declared). In the holdout (2022-10-03 to 2026-01-21) 813 trades averaged -0.0064% gross and -0.6064% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.6335738043988555
- Fingerprint: `2eaf186ab41026763caca7e206575913074b0c019aa8751bd851a65610c7157b`; registered 2026-12-22T06:09:24.482025+00:00

### J13 — Multi-session hold in the 10-session trend direction (to the next close)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons.
- Hypothesis: After: Multi-session hold in the 10-session trend direction (to the next close). Over next close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit next close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "NEXT_CLOSE", "horizon": 75}`; builder `trend_regime_overnight`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: horizon neighbours
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 693, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0779564819, "n": 386, "purged": 1, "z_oriented": -1.242935102}`
- Results: discovery n=386, effect -0.52202, p=1.0000, gross 0.0780%, net -0.5220%; confirmation n=153, effect -0.55586, p=1.0000, gross 0.0444%, net -0.5559%; holdout n=234, effect -0.56694, p=1.0000, gross 0.0331%, net -0.5669%
- Checks: discovery_direction FAIL (discovery effect -0.5220192731330985); confirmation_direction FAIL (confirmation effect -0.5558582341636693); holdout_direction FAIL (holdout effect -0.5669392706847481); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/11 calendar years hold the direction); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5220192731330985; confirmation_direction: confirmation effect -0.5558582341636693; holdout_direction: holdout effect -0.5669392706847481; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/11 calendar years hold the direction; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: Multi-session hold in the 10-session trend direction (to the next close). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 234 trades averaged +0.0331% gross and -0.5669% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5220192731330985
- Fingerprint: `7f4de60d8dbf1d41ada47eec08feb3daa8576f4bf7c7beb5a7376d5cdb7cdb78`; registered 2026-12-22T06:09:24.482025+00:00

### J201 — M3.2 pattern 'trend_continuation' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'trend_continuation' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "trend_continuation"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 7482, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0129486051, "n": 1354, "purged": 0, "z_oriented": 0.5425755864}`
- Results: discovery n=1354, effect -0.58703, p=1.0000, gross 0.0129%, net -0.5870%; confirmation n=542, effect -0.56849, p=1.0000, gross 0.0315%, net -0.5685%; holdout n=813, effect -0.60363, p=1.0000, gross -0.0036%, net -0.6036%
- Checks: discovery_direction FAIL (discovery effect -0.5870301877450559); confirmation_direction FAIL (confirmation effect -0.5684868400930204); holdout_direction FAIL (holdout effect -0.6036313175225441); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5870301877450559; confirmation_direction: confirmation effect -0.5684868400930204; holdout_direction: holdout effect -0.6036313175225441; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'trend_continuation' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 813 trades averaged -0.0036% gross and -0.6036% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5870301877450559
- Fingerprint: `5c80685283577094f9f6c6664a105897d68ffefeba6991167139e0c0b06b035b`; registered 2026-12-22T06:09:24.482025+00:00

### J202 — M3.2 pattern 'trend_reversal' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'trend_reversal' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "trend_reversal"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 4747, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0378599063, "n": 1336, "purged": 0, "z_oriented": 1.6196878931}`
- Results: discovery n=1336, effect -0.56213, p=1.0000, gross 0.0379%, net -0.5621%; confirmation n=536, effect -0.57009, p=1.0000, gross 0.0299%, net -0.5701%; holdout n=801, effect -0.59284, p=1.0000, gross 0.0072%, net -0.5928%
- Checks: discovery_direction FAIL (discovery effect -0.5621336147160279); confirmation_direction FAIL (confirmation effect -0.5700868375571856); holdout_direction FAIL (holdout effect -0.5928385272864928); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5621336147160279; confirmation_direction: confirmation effect -0.5700868375571856; holdout_direction: holdout effect -0.5928385272864928; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'trend_reversal' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 801 trades averaged +0.0072% gross and -0.5928% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5621336147160279
- Fingerprint: `f129373b722bd5c58d77500de9ac8ad4e587e3467daef894bc8fda0b8d34c9dd`; registered 2026-12-22T06:09:24.482025+00:00

### J203 — M3.2 pattern 'swing_breakout' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'swing_breakout' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "swing_breakout"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5904, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0208760749, "n": 1335, "purged": 0, "z_oriented": -0.9833042803}`
- Results: discovery n=1335, effect -0.57910, p=1.0000, gross 0.0209%, net -0.5791%; confirmation n=537, effect -0.56182, p=1.0000, gross 0.0381%, net -0.5618%; holdout n=804, effect -0.58613, p=1.0000, gross 0.0139%, net -0.5861%
- Checks: discovery_direction FAIL (discovery effect -0.5791030490317366); confirmation_direction FAIL (confirmation effect -0.5618174363591709); holdout_direction FAIL (holdout effect -0.5861341292529929); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout)
- Status reasons: discovery_direction: discovery effect -0.5791030490317366; confirmation_direction: confirmation effect -0.5618174363591709; holdout_direction: holdout effect -0.5861341292529929; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: M3.2 pattern 'swing_breakout' held to the session close (longer horizon). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 804 trades averaged +0.0139% gross and -0.5861% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5791030490317366
- Fingerprint: `2b82324148715801326a98e7b2ab4bba990bf23450d172704fd607a4de714fae`; registered 2026-12-22T06:09:24.482025+00:00

### J204 — M3.2 pattern 'swing_breakdown' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'swing_breakdown' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "swing_breakdown"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5554, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0167453904, "n": 1334, "purged": 0, "z_oriented": 0.7239580861}`
- Results: discovery n=1334, effect -0.58324, p=1.0000, gross 0.0167%, net -0.5832%; confirmation n=535, effect -0.60168, p=1.0000, gross -0.0017%, net -0.6017%; holdout n=795, effect -0.59600, p=1.0000, gross 0.0040%, net -0.5960%
- Checks: discovery_direction FAIL (discovery effect -0.5832378642449948); confirmation_direction FAIL (confirmation effect -0.6016776108787693); holdout_direction FAIL (holdout effect -0.5959978948145531); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout)
- Status reasons: discovery_direction: discovery effect -0.5832378642449948; confirmation_direction: confirmation effect -0.6016776108787693; holdout_direction: holdout effect -0.5959978948145531; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout
- Explanation: M3.2 pattern 'swing_breakdown' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 795 trades averaged +0.0040% gross and -0.5960% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5832378642449948
- Fingerprint: `ce912d9ed4d67ad9a2f68933c00647d9f932e40a2e3266d9d00eddeef141051c`; registered 2026-12-22T06:09:24.482025+00:00

### J205 — M3.2 pattern 'range_expansion' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'range_expansion' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "range_expansion"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 5065, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0040293044, "n": 1354, "purged": 0, "z_oriented": 0.1646505625}`
- Results: discovery n=1354, effect -0.59594, p=1.0000, gross 0.0040%, net -0.5959%; confirmation n=542, effect -0.59631, p=1.0000, gross 0.0037%, net -0.5963%; holdout n=811, effect -0.60783, p=1.0000, gross -0.0078%, net -0.6078%
- Checks: discovery_direction FAIL (discovery effect -0.5959421631400803); confirmation_direction FAIL (confirmation effect -0.5963085674382284); holdout_direction FAIL (holdout effect -0.6078330888366374); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5959421631400803; confirmation_direction: confirmation effect -0.5963085674382284; holdout_direction: holdout effect -0.6078330888366374; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'range_expansion' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 811 trades averaged -0.0078% gross and -0.6078% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5959421631400803
- Fingerprint: `ba75f2764bed8e85422d6f08a941410c94cedef172e61bd223ac4fe87e3d3431`; registered 2026-12-22T06:09:24.482025+00:00

### J206 — M3.2 pattern 'range_contraction' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'range_contraction' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "range_contraction"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 4534, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0004276955, "n": 1353, "purged": 0, "z_oriented": -0.0181074342}`
- Results: discovery n=1353, effect -0.59954, p=1.0000, gross 0.0004%, net -0.5995%; confirmation n=542, effect -0.59699, p=1.0000, gross 0.0030%, net -0.5970%; holdout n=813, effect -0.62537, p=1.0000, gross -0.0254%, net -0.6254%
- Checks: discovery_direction FAIL (discovery effect -0.5995444919923162); confirmation_direction FAIL (confirmation effect -0.5969916702733552); holdout_direction FAIL (holdout effect -0.6253686142453491); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5995444919923162; confirmation_direction: confirmation effect -0.5969916702733552; holdout_direction: holdout effect -0.6253686142453491; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'range_contraction' held to the session close (longer horizon). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 813 trades averaged -0.0254% gross and -0.6254% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5995444919923162
- Fingerprint: `f2ae2dff70269a2df6074cfa1dad5f49a52b24080211238767076a36ba4ff2e8`; registered 2026-12-22T06:09:24.482025+00:00

### J207 — M3.2 pattern 'volatility_shift_high' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'volatility_shift_high' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "volatility_shift_high"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1984, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0183235279, "n": 1067, "purged": 0, "z_oriented": 0.7845862493}`
- Results: discovery n=1067, effect -0.58163, p=1.0000, gross 0.0183%, net -0.5816%; confirmation n=415, effect -0.56191, p=1.0000, gross 0.0381%, net -0.5619%; holdout n=605, effect -0.60623, p=1.0000, gross -0.0062%, net -0.6062%
- Checks: discovery_direction FAIL (discovery effect -0.581632730597103); confirmation_direction FAIL (confirmation effect -0.5619138633946497); holdout_direction FAIL (holdout effect -0.6062258861114517); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.581632730597103; confirmation_direction: confirmation effect -0.5619138633946497; holdout_direction: holdout effect -0.6062258861114517; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'volatility_shift_high' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 605 trades averaged -0.0062% gross and -0.6062% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.581632730597103
- Fingerprint: `47b4a20a6c40346bb0a19efdb4cd2f644f4cec473f3abdf781ff666fdcdc5d1c`; registered 2026-12-22T06:09:24.482025+00:00

### J208 — M3.2 pattern 'momentum_ignition' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'momentum_ignition' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "momentum_ignition"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 9052, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0303116509, "n": 1354, "purged": 0, "z_oriented": 1.3753553139}`
- Results: discovery n=1354, effect -0.56966, p=1.0000, gross 0.0303%, net -0.5697%; confirmation n=541, effect -0.59827, p=1.0000, gross 0.0017%, net -0.5983%; holdout n=812, effect -0.61332, p=1.0000, gross -0.0133%, net -0.6133%
- Checks: discovery_direction FAIL (discovery effect -0.5696597186576687); confirmation_direction FAIL (confirmation effect -0.5982737418350098); holdout_direction FAIL (holdout effect -0.6133170121466224); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5696597186576687; confirmation_direction: confirmation effect -0.5982737418350098; holdout_direction: holdout effect -0.6133170121466224; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'momentum_ignition' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 812 trades averaged -0.0133% gross and -0.6133% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5696597186576687
- Fingerprint: `3cb3ec10996300c2fc4be360c86b4785153b19de83978dfbeefc5fae59ed7e18`; registered 2026-12-22T06:09:24.482025+00:00

### J209 — M3.2 pattern 'pullback_recovery' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'pullback_recovery' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "pullback_recovery"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 3526, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0302677694, "n": 1297, "purged": 0, "z_oriented": -1.536960889}`
- Results: discovery n=1297, effect -0.56973, p=1.0000, gross 0.0303%, net -0.5697%; confirmation n=522, effect -0.59745, p=1.0000, gross 0.0025%, net -0.5975%; holdout n=780, effect -0.60607, p=1.0000, gross -0.0061%, net -0.6061%
- Checks: discovery_direction FAIL (discovery effect -0.5697279660215528); confirmation_direction FAIL (confirmation effect -0.597454236570015); holdout_direction FAIL (holdout effect -0.6060724047720245); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5697279660215528; confirmation_direction: confirmation effect -0.597454236570015; holdout_direction: holdout effect -0.6060724047720245; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'pullback_recovery' held to the session close (longer horizon). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 780 trades averaged -0.0061% gross and -0.6061% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5697279660215528
- Fingerprint: `f78a69ddd249f6ee58024ab9c56e2ca5f10c5a1ebef57ec19b020e44a5ffba82`; registered 2026-12-22T06:09:24.482025+00:00

### J210 — M3.2 pattern 'opening_segment_continuation' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'opening_segment_continuation' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: WITH the condition's direction (continuation) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "opening_segment_continuation"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 1352, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": 0.0074813542, "n": 1351, "purged": 0, "z_oriented": 0.3040293385}`
- Results: discovery n=1351, effect -0.59250, p=1.0000, gross 0.0075%, net -0.5925%; confirmation n=542, effect -0.54313, p=1.0000, gross 0.0568%, net -0.5431%; holdout n=812, effect -0.59608, p=1.0000, gross 0.0039%, net -0.5961%
- Checks: discovery_direction FAIL (discovery effect -0.5924987343678761); confirmation_direction FAIL (confirmation effect -0.5431264049138769); holdout_direction FAIL (holdout effect -0.5960840221666909); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.5924987343678761; confirmation_direction: confirmation effect -0.5431264049138769; holdout_direction: holdout effect -0.5960840221666909; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'opening_segment_continuation' held to the session close (longer horizon). Tested WITH the condition's direction (continuation) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 812 trades averaged +0.0039% gross and -0.5961% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.5924987343678761
- Fingerprint: `69a7a8746d6915b4e34917911ac704710a3580f3a90e1a1b8f9ca802efd5346d`; registered 2026-12-22T06:09:24.482025+00:00

### J211 — M3.2 pattern 'nifty_index_decision_v1.momentum_setup' held to the session close (longer horizon)

- Status: **REJECTED**; economic verdict: NET_NEGATIVE_AFTER_COSTS; origin: PRE_SPECIFIED; kind: EVENT; claim: ECONOMIC_NET
- Motivation: Brief J: longer holding horizons as one experiment family; directly comparable to the M3.2 6/12-bar results.
- Hypothesis: After: M3.2 pattern 'nifty_index_decision_v1.momentum_setup' held to the session close (longer horizon). Over close from the next bar's open, the net return per trade after the approved costs is positive. Tested direction: AGAINST the condition (reversal/fade) (source: DISCOVERY_PERIOD; prior expectation: -)
- Null hypothesis: The mean net return per trade after the approved costs is zero or negative.
- Variables: condition at bar close, forward return; data requirements: NIFTY 50 5-minute OHLC (clean sessions)
- Measurement: Decision at the bar close; entry at the next bar's open; exit close; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- Parameters: `{"exit": "CLOSE", "horizon": 75, "pattern_id": "nifty_index_decision_v1.momentum_setup"}`; builder `m32_pattern`
- Sample requirements: {'confirmation': 20, 'discovery': 30, 'holdout': 20}; sensitivity variants: 2
- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)
- Discovery statistics: `{"candidates": 14285, "mean_net_pct_tested_direction": null, "mean_oriented_gross_pct": -0.0075645586, "n": 1354, "purged": 0, "z_oriented": -0.3074533712}`
- Results: discovery n=1354, effect -0.59240, p=1.0000, gross 0.0076%, net -0.5924%; confirmation n=542, effect -0.56894, p=1.0000, gross 0.0310%, net -0.5689%; holdout n=813, effect -0.58340, p=1.0000, gross 0.0166%, net -0.5834%
- Checks: discovery_direction FAIL (discovery effect -0.59240172893592); confirmation_direction FAIL (confirmation effect -0.5689357595969233); holdout_direction FAIL (holdout effect -0.5833960718973275); holdout_bonferroni FAIL (holdout p=1.0 vs alpha/m=0.00037 (m=135)); holdout_retention FAIL (discovery effect not in the hypothesised direction); walk_forward FAIL (0/4 post-discovery folds hold the direction); subperiod_years FAIL (0/12 calendar years hold the direction); parameter_sensitivity FAIL (0/2 parameter variants hold the direction in the holdout); direction_symmetry FAIL (['natural_up', 'natural_down'] significantly opposite)
- Status reasons: discovery_direction: discovery effect -0.59240172893592; confirmation_direction: confirmation effect -0.5689357595969233; holdout_direction: holdout effect -0.5833960718973275; holdout_bonferroni: holdout p=1.0 vs alpha/m=0.00037 (m=135); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/12 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up', 'natural_down'] significantly opposite
- Explanation: M3.2 pattern 'nifty_index_decision_v1.momentum_setup' held to the session close (longer horizon). Tested AGAINST the condition (reversal/fade) (discovery period). In the holdout (2022-10-03 to 2026-01-21) 813 trades averaged +0.0166% gross and -0.5834% net per trade after the approved 0.60% round-trip cost (net negative after costs). Status REJECTED: discovery_direction: discovery effect -0.59240172893592
- Fingerprint: `df261fac27540d378acc21a6ca218db5051921c55121efa6f38828f18cef061a`; registered 2026-12-22T06:09:24.482025+00:00

