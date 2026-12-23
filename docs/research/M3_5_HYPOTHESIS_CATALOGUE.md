# QORVEX M3.5 hypothesis catalogue

Run `D-e09364de95ce`; m = 143; Bonferroni alpha/m = 0.000350. Every hypothesis was registered (definition + fingerprint) before any confirmation or holdout evaluation.

## Domain P: Post-crossing behaviour at PDH / PDL (breakouts, breakdowns and failures)

### PF01 — PDH failed breakout: 30m continuation frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.06723923371360548 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 30m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 6, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 360 / 146 / 213
- **Effects (discovery / confirmation / holdout)**: 0.0010 / 0.1001 / 0.0540
- **Holdout p / BH q**: 0.067 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `751bd686165818e29465833fb261f8a33a226c456e80cac3729f738d0129c9af`

### PF02 — PDH failed breakout: 30m reversal frequency versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.0014435357043434461; holdout_bonferroni: holdout p=0.4481453680289229 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 30m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 6, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 360 / 146 / 213
- **Effects (discovery / confirmation / holdout)**: -0.0055 / 0.0014 / -0.0046
- **Holdout p / BH q**: 0.448 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `8ec6f60799455ea47dbe71085c621ee5a2869782ebd8863d7631fff048cf14bc`

### PF03 — PDH failed breakout: 30m retest frequency versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.06197886473862948; holdout_bonferroni: holdout p=0.2039773670404934 vs alpha/m=0.00035 (m=143); subperiod_years: 5/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 30m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 6, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 360 / 146 / 213
- **Effects (discovery / confirmation / holdout)**: -0.0102 / 0.0620 / -0.0226
- **Holdout p / BH q**: 0.204 / 0.694
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `5500626c3aaebcf92cf1c54dbab71f119ab4b0dc7cf94dd8919ca3653dc9cbce`

### PF04 — PDH failed breakout: 30m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.04795578871995746; holdout_bonferroni: holdout p=0.6354896974599831 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.705 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 30m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 6, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 360 / 146 / 213
- **Effects (discovery / confirmation / holdout)**: 0.0680 / 0.2667 / -0.0480
- **Holdout p / BH q**: 0.635 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `65cd7431e389f86e5fbdb0694a7f2efc78c7079f825a6331d7f4eb6aed0d950b`

### PF05 — PDH failed breakout: 30m MFE minus MAE over the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.4822340480103204 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.058 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 30m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 6, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 360 / 146 / 213
- **Effects (discovery / confirmation / holdout)**: 0.1196 / 0.4590 / 0.0069
- **Holdout p / BH q**: 0.482 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2a6828772598f5a40a7a1fa136fd19edd20bdd6ccdfb7c25c9d9dfb8b61f08c0`

### PF06 — PDH failed breakout: 60m continuation frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.02082850528611038; holdout_bonferroni: holdout p=0.7039845014941515 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.652 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 316 / 134 / 196
- **Effects (discovery / confirmation / holdout)**: 0.0319 / 0.0022 / -0.0208
- **Holdout p / BH q**: 0.704 / 0.846
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `692e325460eb54520cdaa07003c4b40b1adb62860c1b3eca82c9ba4cc1f2af53`

### PF07 — PDH failed breakout: 60m reversal frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.004072393724257753; holdout_bonferroni: holdout p=0.5401854789845368 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.271 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 60m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 316 / 134 / 196
- **Effects (discovery / confirmation / holdout)**: -0.0150 / -0.0101 / 0.0041
- **Holdout p / BH q**: 0.540 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `57c8fa7e098e429caccc8eef3e0bf1e5b04ef9b7fb2202d85ffaa4a103552739`

### PF08 — PDH failed breakout: 60m retest frequency versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.052117994635542814; holdout_bonferroni: holdout p=0.32670281464743856 vs alpha/m=0.00035 (m=143); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 60m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 316 / 134 / 196
- **Effects (discovery / confirmation / holdout)**: -0.0058 / 0.0521 / -0.0117
- **Holdout p / BH q**: 0.327 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `63820c332614283c7177703b7909daf2aacba08cbbef6de46881127c0d92139d`

### PF09 — PDH failed breakout: 60m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.029355731402699908; holdout_bonferroni: holdout p=0.5572673540187898 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.132 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 316 / 134 / 196
- **Effects (discovery / confirmation / holdout)**: 0.2216 / 0.0790 / -0.0294
- **Holdout p / BH q**: 0.557 / 0.827
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a9f9574704fc08c4bb94b71f8e067a2fc3a0b9ad453c8d4f219caabf44fec52b`

### PF10 — PDH failed breakout: 60m MFE minus MAE over the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.37709213163794153 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.299 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 60m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 316 / 134 / 196
- **Effects (discovery / confirmation / holdout)**: 0.2335 / 0.4236 / 0.0699
- **Holdout p / BH q**: 0.377 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f727df0329632aa475d5f63d3bd03e262e99c00f9580751e16f9d3ab003d5d71`

### PF11 — PDH failed breakout: 120m continuation frequency versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.036631130811906026; holdout_bonferroni: holdout p=0.44391647938406836 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.334 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 120m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 24, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 256 / 118 / 163
- **Effects (discovery / confirmation / holdout)**: 0.0192 / -0.0366 / 0.0064
- **Holdout p / BH q**: 0.444 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `67741a08ebbf948989a93395d03e5c8527fbc4be531e3f7df2ceb4f274831b38`

### PF12 — PDH failed breakout: 120m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.029737459379658625; holdout_direction: holdout effect -0.004991397392257465; holdout_bonferroni: holdout p=0.5416678498163477 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.150 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 120m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 24, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 256 / 118 / 163
- **Effects (discovery / confirmation / holdout)**: -0.0333 / 0.0297 / 0.0050
- **Holdout p / BH q**: 0.542 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `85645cd8a7e343997c9809db8f97521827468680693c74e857256d157c302df5`

### PF13 — PDH failed breakout: 120m retest frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.012742611368190753; holdout_bonferroni: holdout p=0.6893362683959045 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -2.199 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 120m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 24, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 256 / 118 / 163
- **Effects (discovery / confirmation / holdout)**: 0.0058 / 0.0428 / -0.0127
- **Holdout p / BH q**: 0.689 / 0.838
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `17f90d9168a5f7abe930e7e503e86017d3a61e5cc7084c4c7abda6ac7a14ced6`

### PF14 — PDH failed breakout: 120m favourable net move at the horizon versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.09497127330968093; holdout_direction: holdout effect -0.11401196122956408; holdout_bonferroni: holdout p=0.6453397114725918 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.306 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 120m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 24, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 256 / 118 / 163
- **Effects (discovery / confirmation / holdout)**: 0.3731 / -0.0950 / -0.1140
- **Holdout p / BH q**: 0.645 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `309a7607ead278b8c8b096baa93a1371f37e624965518fb083fad9ba12ae6d34`

### PF15 — PDH failed breakout: 120m MFE minus MAE over the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.37099856493314776 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.286 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH failed breakout: 120m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 24, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 256 / 118 / 163
- **Effects (discovery / confirmation / holdout)**: 0.3947 / 0.4385 / 0.1129
- **Holdout p / BH q**: 0.371 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `bf728750bf251b422dcd61daab4e28a72e5c6e128c6f6ba8c8120ce7badd020b`

### PF16 — PDL failed breakdown: 30m continuation frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.10891568820664806 vs alpha/m=0.00035 (m=143); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 30m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 6, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 385 / 161 / 224
- **Effects (discovery / confirmation / holdout)**: 0.0235 / 0.0899 / 0.0376
- **Holdout p / BH q**: 0.109 / 0.537
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ebc820386f4b5bd2605fd9d0763229d652c6b9d2004a9927c2020351882bb585`

### PF17 — PDL failed breakdown: 30m reversal frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.000508955486016074; holdout_bonferroni: holdout p=0.5066987892654209 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.019 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 30m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 6, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 385 / 161 / 224
- **Effects (discovery / confirmation / holdout)**: -0.0266 / -0.0392 / 0.0005
- **Holdout p / BH q**: 0.507 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c307d62e65f94d75835a7863865ce32e5ec45c4b24e396285a8126f516dc86ba`

### PF18 — PDL failed breakdown: 30m retest frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.4629379081460783 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.115 vs minimum 0.5; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 30m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 6, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 385 / 161 / 224
- **Effects (discovery / confirmation / holdout)**: -0.0198 / -0.0095 / -0.0023
- **Holdout p / BH q**: 0.463 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `83a1a25365e27223cec960a02168c1614d93e9073ff02ade3d015f39019c30bc`

### PF19 — PDL failed breakdown: 30m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.14127801291854528 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 30m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 6, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 385 / 161 / 224
- **Effects (discovery / confirmation / holdout)**: 0.1320 / 0.2700 / 0.1593
- **Holdout p / BH q**: 0.141 / 0.594
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2f1571698aa984a8015f6f06bf8b0a68495f42dc34f9014947a77d3f1c4740d7`

### PF20 — PDL failed breakdown: 30m MFE minus MAE over the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.06960153949747318 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 30m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 6, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 385 / 161 / 224
- **Effects (discovery / confirmation / holdout)**: 0.1466 / 0.3604 / 0.2632
- **Holdout p / BH q**: 0.070 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `80fbb2c374acb7f6a88285bfd887a6b5953b473a042e7831705dab3c49189e48`

### PF21 — PDL failed breakdown: 60m continuation frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.14864152835143205 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 12, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 349 / 146 / 204
- **Effects (discovery / confirmation / holdout)**: 0.0399 / 0.0462 / 0.0381
- **Holdout p / BH q**: 0.149 / 0.607
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `fab4e6907ea42495226e0193a69f53748d162989fe5a58c5d96d43212220fc15`

### PF22 — PDL failed breakdown: 60m reversal frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.25820143343903723 vs alpha/m=0.00035 (m=143); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 60m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 12, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 349 / 146 / 204
- **Effects (discovery / confirmation / holdout)**: -0.0483 / -0.0193 / -0.0254
- **Holdout p / BH q**: 0.258 / 0.754
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7da8c64e1753a59f6f4a055f191054dd949625eb8fc388b3c76f4f6c39d2c885`

### PF23 — PDL failed breakdown: 60m retest frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.4936045338185919 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.023 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 60m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 12, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 349 / 146 / 204
- **Effects (discovery / confirmation / holdout)**: -0.0173 / -0.0152 / -0.0004
- **Holdout p / BH q**: 0.494 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `86bd6220d5ffb9ce2bf100601605ca69f72bdd9448815b174ea23130f981ad9b`

### PF24 — PDL failed breakdown: 60m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.32244988275440445 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.488 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 12, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 349 / 146 / 204
- **Effects (discovery / confirmation / holdout)**: 0.2035 / 0.0552 / 0.0994
- **Holdout p / BH q**: 0.322 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `4f45740978a2d4b8d27e0663c26f56a6b5a4fe31cc6166f8b2a9cb732fb8476c`

### PF25 — PDL failed breakdown: 60m MFE minus MAE over the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.09253868091875952 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 60m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 12, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 349 / 146 / 204
- **Effects (discovery / confirmation / holdout)**: 0.2557 / 0.1959 / 0.3010
- **Holdout p / BH q**: 0.093 / 0.490
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `bff2976f3732751252857fdd88161326e98653771a239343cc14af58fca3cdce`

### PF26 — PDL failed breakdown: 120m continuation frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.12761139104459443 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 120m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 24, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 286 / 115 / 167
- **Effects (discovery / confirmation / holdout)**: 0.0689 / 0.0631 / 0.0513
- **Holdout p / BH q**: 0.128 / 0.594
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `3d317b4dca15c971f1f0fef8e54c5b96e72fe70b29f3f15b67894bb6a68d0629`

### PF27 — PDL failed breakdown: 120m reversal frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.46805237074581013 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.072 vs minimum 0.5; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 120m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 24, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 286 / 115 / 167
- **Effects (discovery / confirmation / holdout)**: -0.0527 / -0.0408 / -0.0038
- **Holdout p / BH q**: 0.468 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `78e42a47791c5b854d7fb8ee6d098de8bfe0009ea8f47cfd730ce2e24063f32c`

### PF28 — PDL failed breakdown: 120m retest frequency versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.3639820348161307 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.318 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 120m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 24, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 286 / 115 / 167
- **Effects (discovery / confirmation / holdout)**: -0.0250 / -0.0342 / -0.0080
- **Holdout p / BH q**: 0.364 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `eb92207e9cf1dedb8cde9b1d16a14bfed607e2978f02e52a16a6b69ef07e1df3`

### PF29 — PDL failed breakdown: 120m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.19441412112582104 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 120m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 24, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 286 / 115 / 167
- **Effects (discovery / confirmation / holdout)**: 0.5822 / 0.7229 / 0.2977
- **Holdout p / BH q**: 0.194 / 0.678
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c49400e1d5dd6e228fde900ca68053d4d0662dffb18f7bf66ba743d38f11ea73`

### PF30 — PDL failed breakdown: 120m MFE minus MAE over the horizon versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.02205190422759792 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL failed breakdown: 120m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 24, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 286 / 115 / 167
- **Effects (discovery / confirmation / holdout)**: 0.6318 / 0.6666 / 0.7490
- **Holdout p / BH q**: 0.022 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ac6a571654fd87a3d921e9d96ff8f98ea411250d86b7269945fbaee39dac1abb`

### PK01 — PDH close-confirmed breakout: 30m continuation frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2313687854897892 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 30m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 6, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 780 / 300 / 442
- **Effects (discovery / confirmation / holdout)**: 0.0050 / 0.0091 / 0.0178
- **Holdout p / BH q**: 0.231 / 0.720
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7de5b52814a495cce11fd25918085deb4bfdf79e0801962aa611682548b4bc0c`

### PK02 — PDH close-confirmed breakout: 30m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.021788174882462857; holdout_direction: holdout effect -0.01760474857447443; holdout_bonferroni: holdout p=0.7550734807244978 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -4.454 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 30m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 6, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 780 / 300 / 442
- **Effects (discovery / confirmation / holdout)**: -0.0040 / 0.0218 / 0.0176
- **Holdout p / BH q**: 0.755 / 0.870
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e975c762788bd320eba8aa561a35a79471d63a128efa05956600cc2ce567761c`

### PK03 — PDH close-confirmed breakout: 30m retest frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.38744793658039206 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 30m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 6, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 780 / 300 / 442
- **Effects (discovery / confirmation / holdout)**: 0.0039 / 0.0329 / 0.0065
- **Holdout p / BH q**: 0.387 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `224367a650f1d4ebd297e9f58a0f193c44c6651189567c72b2bce5f1fda75045`

### PK04 — PDH close-confirmed breakout: 30m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.24262559087990565 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 30m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 6, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 780 / 300 / 442
- **Effects (discovery / confirmation / holdout)**: -0.0870 / -0.1134 / -0.0746
- **Holdout p / BH q**: 0.243 / 0.723
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `0ee40ec3df721b40c21f63b1d6c5c247ec15517983824aa359f9705d38a91e62`

### PK05 — PDH close-confirmed breakout: 30m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.09742740221707774 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 30m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 6, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 780 / 300 / 442
- **Effects (discovery / confirmation / holdout)**: -0.1077 / -0.2804 / -0.1499
- **Holdout p / BH q**: 0.097 / 0.498
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d0d7d7968464f88b1bb385e55627299d19420b01655856e64fc7942450d93e36`

### PK06 — PDH close-confirmed breakout: 60m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.01014602969713936; holdout_direction: holdout effect -0.009211213254308969; holdout_bonferroni: holdout p=0.6301011296713057 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.477 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 12, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 708 / 282 / 411
- **Effects (discovery / confirmation / holdout)**: -0.0193 / 0.0101 / 0.0092
- **Holdout p / BH q**: 0.630 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f4c08633b631977e0f16b228ff3046dcdbc9f48203bacc8883bc13b4474a819e`

### PK07 — PDH close-confirmed breakout: 60m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.023995522603694336; holdout_direction: holdout effect -0.004327727825735544; holdout_bonferroni: holdout p=0.5670382490078516 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.539 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 60m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 12, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 708 / 282 / 411
- **Effects (discovery / confirmation / holdout)**: 0.0080 / -0.0240 / -0.0043
- **Holdout p / BH q**: 0.567 / 0.827
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `55ba6f4f4b3dc77a9ed587e790c8c65c5b43b0fed4b66b0e90e3c6bdc284c344`

### PK08 — PDH close-confirmed breakout: 60m retest frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.0016207639448649932; holdout_bonferroni: holdout p=0.5284506607079303 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.142 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 60m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 12, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 708 / 282 / 411
- **Effects (discovery / confirmation / holdout)**: 0.0114 / 0.0437 / -0.0016
- **Holdout p / BH q**: 0.528 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f2b50652e570911eb0fbe1b033d09eb796a49d41b0d0e0361bc6fee69b62ed21`

### PK09 — PDH close-confirmed breakout: 60m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.012520396856906342; holdout_bonferroni: holdout p=0.5317338403787738 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.112 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 12, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 708 / 282 / 411
- **Effects (discovery / confirmation / holdout)**: -0.1115 / -0.0273 / 0.0125
- **Holdout p / BH q**: 0.532 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d16924fe0fd8d333922a289211ca9f24e50b555fb4050e641acc3cadaae345b2`

### PK10 — PDH close-confirmed breakout: 60m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.19114386389183538 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 60m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 12, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 708 / 282 / 411
- **Effects (discovery / confirmation / holdout)**: -0.1889 / -0.3576 / -0.1562
- **Holdout p / BH q**: 0.191 / 0.678
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `347ecd15a0f9aeaa18f67ddf37d677046803323ec03a98829d3119fe6ef09c65`

### PK11 — PDH close-confirmed breakout: 120m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0667774767626773; holdout_direction: holdout effect -0.03188069637102482; holdout_bonferroni: holdout p=0.8337500358081211 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -2.923 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 120m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 24, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 572 / 231 / 342
- **Effects (discovery / confirmation / holdout)**: -0.0109 / 0.0668 / 0.0319
- **Holdout p / BH q**: 0.834 / 0.910
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `48acc32fd62b10d427080ae62a9cf2d71ce9c954d8a620020d05945619d3db5f`

### PK12 — PDH close-confirmed breakout: 120m reversal frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2855067072949028 vs alpha/m=0.00035 (m=143); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 120m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 24, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 572 / 231 / 342
- **Effects (discovery / confirmation / holdout)**: -0.0195 / -0.0343 / -0.0184
- **Holdout p / BH q**: 0.286 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `88a697845314b29e55f90805ab2606ab2cc02f8511cd83df573f721c266a9821`

### PK13 — PDH close-confirmed breakout: 120m retest frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.006125959030883641; holdout_bonferroni: holdout p=0.3940323803217274 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 120m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 24, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 572 / 231 / 342
- **Effects (discovery / confirmation / holdout)**: -0.0117 / 0.0061 / -0.0059
- **Holdout p / BH q**: 0.394 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `45093c5c2108c205fcf4cf757179bab064d570d3b6b17721181818487cd3f927`

### PK14 — PDH close-confirmed breakout: 120m favourable net move at the horizon versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.13860590391874866; holdout_direction: holdout effect -0.08277742694940471; holdout_bonferroni: holdout p=0.63569493811067 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.360 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 120m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 24, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 572 / 231 / 342
- **Effects (discovery / confirmation / holdout)**: -0.2301 / 0.1386 / 0.0828
- **Holdout p / BH q**: 0.636 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `3ac3bb84326b8f1e49c34902f78e584c68d96f66bd46cad0c532a5627e9fdaa1`

### PK15 — PDH close-confirmed breakout: 120m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.3317117533255949 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.491 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH close-confirmed breakout: 120m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 24, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 572 / 231 / 342
- **Effects (discovery / confirmation / holdout)**: -0.2359 / -0.2354 / -0.1159
- **Holdout p / BH q**: 0.332 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `6cb986a742bf35d61da05326548c37a8266c1e0676ca6651f6c1e6045ed31c03`

### PK16 — PDL close-confirmed breakdown: 30m continuation frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.39494629643113366 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 30m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 6, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 781 / 301 / 463
- **Effects (discovery / confirmation / holdout)**: 0.0118 / 0.0145 / 0.0061
- **Holdout p / BH q**: 0.395 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `296448ad716a3058185845b75626ef82cbae6f65f1981eb0082952cd39d2c62d`

### PK17 — PDL close-confirmed breakdown: 30m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.04795473609374034; holdout_direction: holdout effect -0.004476752083660628; holdout_bonferroni: holdout p=0.578216385787966 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.032 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 30m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 6, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 781 / 301 / 463
- **Effects (discovery / confirmation / holdout)**: -0.0043 / 0.0480 / 0.0045
- **Holdout p / BH q**: 0.578 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `cefb40cec1aef63dac50e320e68ddba71d26e2db0cf3acb6a36ec141780f1b8c`

### PK18 — PDL close-confirmed breakdown: 30m retest frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.017342632707388145; holdout_bonferroni: holdout p=0.4127180752442805 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.194 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 30m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 6, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 781 / 301 / 463
- **Effects (discovery / confirmation / holdout)**: -0.0248 / 0.0173 / -0.0048
- **Holdout p / BH q**: 0.413 / 0.814
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b6ea5dc7a93282ad4f8d1d424ab0c284fd9411e09e647c64c7d692a049b68031`

### PK19 — PDL close-confirmed breakdown: 30m favourable net move at the horizon versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.27686588148974395; holdout_direction: holdout effect -0.13007625564542075; holdout_bonferroni: holdout p=0.8678002207549633 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -8.239 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 30m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 6, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 781 / 301 / 463
- **Effects (discovery / confirmation / holdout)**: 0.0158 / -0.2769 / -0.1301
- **Holdout p / BH q**: 0.868 / 0.919
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e596704df6bd531059449be30068683e2e3cee2eb338e45e1183168ee6c6d963`

### PK20 — PDL close-confirmed breakdown: 30m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.21889158510776136; holdout_direction: holdout effect -0.12294083826052637; holdout_bonferroni: holdout p=0.8001668381028726 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -11.287 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 30m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 6, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 781 / 301 / 463
- **Effects (discovery / confirmation / holdout)**: 0.0109 / -0.2189 / -0.1229
- **Holdout p / BH q**: 0.800 / 0.894
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a2baeee29d9b0ae2a5a3f38b91c87c17544786c3bdbbbc246217ede22e4cda51`

### PK21 — PDL close-confirmed breakdown: 60m continuation frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.23146502709864905 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 12, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 706 / 277 / 431
- **Effects (discovery / confirmation / holdout)**: 0.0087 / 0.0122 / 0.0202
- **Holdout p / BH q**: 0.231 / 0.720
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `0704c6cee0a33233c9c6cb4a2d2b140a452768b6e305ee07a88c50182e46c749`

### PK22 — PDL close-confirmed breakdown: 60m reversal frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.014876936531180199; holdout_bonferroni: holdout p=0.7266087583517207 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.946 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 60m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 12, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 706 / 277 / 431
- **Effects (discovery / confirmation / holdout)**: 0.0157 / 0.0423 / -0.0149
- **Holdout p / BH q**: 0.727 / 0.859
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `91cd300166d96771399e434bc9ebc6f8d59a854b6bd850a9edc8e408a54b4b90`

### PK23 — PDL close-confirmed breakdown: 60m retest frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.007207730748221458; holdout_bonferroni: holdout p=0.0641824758162811 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 60m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 12, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 706 / 277 / 431
- **Effects (discovery / confirmation / holdout)**: -0.0209 / 0.0072 / -0.0319
- **Holdout p / BH q**: 0.064 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b4e6c67b8d62c1bfcf2bf825059495627386551d28b63a3ab913385e387141db`

### PK24 — PDL close-confirmed breakdown: 60m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.304432198191799 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 12, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 706 / 277 / 431
- **Effects (discovery / confirmation / holdout)**: -0.1139 / -0.0350 / -0.0870
- **Holdout p / BH q**: 0.304 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `1ac456dd61841f2663224a5aeedc8a1202fb4f74e68a2bd3b64ddb2dec45a6b6`

### PK25 — PDL close-confirmed breakdown: 60m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.134484743824971 vs alpha/m=0.00035 (m=143); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 60m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 12, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 706 / 277 / 431
- **Effects (discovery / confirmation / holdout)**: -0.1160 / -0.0827 / -0.2145
- **Holdout p / BH q**: 0.134 / 0.594
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ff31f88e54f12d1e5926f42ff5c5facac70282571d58236762d2c0d828941ee6`

### PK26 — PDL close-confirmed breakdown: 120m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0036098183759647813; holdout_direction: holdout effect -0.031022944554350666; holdout_bonferroni: holdout p=0.8522061962288698 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.650 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 120m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 24, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 575 / 222 / 362
- **Effects (discovery / confirmation / holdout)**: -0.0188 / 0.0036 / 0.0310
- **Holdout p / BH q**: 0.852 / 0.917
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f1ffdeda7055c744d97b478ad2b20d6bf6dbb4289e2ca475417bc4949b5f9b8a`

### PK27 — PDL close-confirmed breakdown: 120m reversal frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.014877934028246453; holdout_bonferroni: holdout p=0.6835191620376531 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.363 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 120m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 24, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 575 / 222 / 362
- **Effects (discovery / confirmation / holdout)**: 0.0410 / 0.0377 / -0.0149
- **Holdout p / BH q**: 0.684 / 0.838
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2301190c2aec50cdd93a0d2069d0f0bed370e9f09f368892a004b9af4e018fc6`

### PK28 — PDL close-confirmed breakdown: 120m retest frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.012089404234438422; holdout_bonferroni: holdout p=0.05104290911036172 vs alpha/m=0.00035 (m=143); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 120m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 24, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 575 / 222 / 362
- **Effects (discovery / confirmation / holdout)**: -0.0091 / 0.0121 / -0.0344
- **Holdout p / BH q**: 0.051 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `853a782ffac9d1bf4e011393b0313cca98d9439f813dad52679d36697d283d1e`

### PK29 — PDL close-confirmed breakdown: 120m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.035966054016589845; holdout_bonferroni: holdout p=0.5486158186938549 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.091 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 120m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 24, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 575 / 222 / 362
- **Effects (discovery / confirmation / holdout)**: -0.3945 / -0.2905 / 0.0360
- **Holdout p / BH q**: 0.549 / 0.826
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2952781a7c35e2d5cc0f0658fbe10d054780b75b41da7cba3f7767435bf6b15b`

### PK30 — PDL close-confirmed breakdown: 120m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.3096149672698175 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.361 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL close-confirmed breakdown: 120m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 24, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 575 / 222 / 362
- **Effects (discovery / confirmation / holdout)**: -0.4339 / -0.3362 / -0.1565
- **Holdout p / BH q**: 0.310 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `52d38992b3a10046eca444d971ccfd8a6357eab1a41e91d287a799d72e43fb29`

### PS01 — PDH versus PDL crossing: placebo-adjusted 30m continuation frequency

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.033378156178618654; holdout_bonferroni: holdout p=0.3705279121886061 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/12 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL crossing: placebo-adjusted 30m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 6, "kind": "CROSS", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,833 / 1,051 / 1,617
- **Effects (discovery / confirmation / holdout)**: 0.0036 / -0.0334 / 0.0090
- **Holdout p / BH q**: 0.371 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f54d6332a960aa441cba6939e6f091e6a73e90949efd2f0bd61344fa4d18c6e6`

### PS02 — PDH versus PDL crossing: placebo-adjusted 60m continuation frequency

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.018887557949509817; holdout_bonferroni: holdout p=0.4153211256289329 vs alpha/m=0.00035 (m=143); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/12 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL crossing: placebo-adjusted 60m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 12, "kind": "CROSS", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,573 / 985 / 1,506
- **Effects (discovery / confirmation / holdout)**: 0.0045 / -0.0189 / 0.0068
- **Holdout p / BH q**: 0.415 / 0.814
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `56e54b67dcc04393f20ccd809e1769441af28a6a96a89ab0bfbbe0912e1ec621`

### PS03 — PDH versus PDL crossing: placebo-adjusted 120m continuation frequency

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.32800794366502295 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL crossing: placebo-adjusted 120m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 24, "kind": "CROSS", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,091 / 798 / 1,270
- **Effects (discovery / confirmation / holdout)**: 0.0234 / 0.0577 / 0.0173
- **Holdout p / BH q**: 0.328 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7b077bf3bc5c61a2c4ec5e3a1e5c0c02aa415b06534db889bab9c431684e906f`

### PS04 — PDH versus PDL crossing: placebo-adjusted 30m favourable net move at the horizon

- **Status**: REJECTED (holdout_direction: holdout effect -0.06250309672199483; holdout_bonferroni: holdout p=0.6508173675911064 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.696 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL crossing: placebo-adjusted 30m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 6, "kind": "CROSS", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,833 / 1,051 / 1,617
- **Effects (discovery / confirmation / holdout)**: -0.0898 / -0.0716 / 0.0625
- **Holdout p / BH q**: 0.651 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d86749bf8ba53a21692c7fee08a9791cc8cd51f19b6328d22abbbd379b2334bc`

### PS05 — PDH versus PDL crossing: placebo-adjusted 60m favourable net move at the horizon

- **Status**: REJECTED (holdout_direction: holdout effect -0.1326300983371728; holdout_bonferroni: holdout p=0.7184518198062257 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -5.571 vs minimum 0.5; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL crossing: placebo-adjusted 60m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 12, "kind": "CROSS", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,573 / 985 / 1,506
- **Effects (discovery / confirmation / holdout)**: -0.0238 / -0.2235 / 0.1326
- **Holdout p / BH q**: 0.718 / 0.856
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `11640ef62224ce929259320ecd7e1fa1da7e45e07713b08cdc9c8c346fc3a259`

### PS06 — PDH versus PDL crossing: placebo-adjusted 120m favourable net move at the horizon

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4671226638694164 vs alpha/m=0.00035 (m=143); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/12 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL crossing: placebo-adjusted 120m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 24, "kind": "CROSS", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,091 / 798 / 1,270
- **Effects (discovery / confirmation / holdout)**: 0.0512 / 0.2153 / 0.0292
- **Holdout p / BH q**: 0.467 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e3cf884761670f1d54b3a93d72158b80eac8034adabc3018c0d55fb519cfaddb`

### PS07 — PDH versus PDL close-confirmed breakout: placebo-adjusted 30m continuation frequency

- **Status**: REJECTED (holdout_direction: holdout effect -0.01165378732093778; holdout_bonferroni: holdout p=0.6381025528157557 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.710 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL close-confirmed breakout: placebo-adjusted 30m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 6, "kind": "CLOSE_BREAK", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,561 / 601 / 905
- **Effects (discovery / confirmation / holdout)**: -0.0068 / -0.0054 / 0.0117
- **Holdout p / BH q**: 0.638 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `cc86081f85f26060fff09df89ff285285ef558a30d82bc91090d5f5aa6caf35b`

### PS08 — PDH versus PDL close-confirmed breakout: placebo-adjusted 60m continuation frequency

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.3863595485335618 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.392 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL close-confirmed breakout: placebo-adjusted 60m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 12, "kind": "CLOSE_BREAK", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,414 / 559 / 842
- **Effects (discovery / confirmation / holdout)**: -0.0280 / -0.0020 / -0.0110
- **Holdout p / BH q**: 0.386 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `0cf55a2f30865ab2674bb4c7266098c853b1affd33cdd75dbbab3f0426ad2c4d`

### PS09 — PDH versus PDL close-confirmed breakout: placebo-adjusted 120m continuation frequency

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.49215621726611003 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.109 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL close-confirmed breakout: placebo-adjusted 120m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 24, "kind": "CLOSE_BREAK", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,147 / 453 / 704
- **Effects (discovery / confirmation / holdout)**: 0.0079 / 0.0632 / 0.0009
- **Holdout p / BH q**: 0.492 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `4c1efa964eb8185c092003ae819af3e6061f7ae6f1082e43191e4bb518630c98`

### PS10 — PDH versus PDL close-confirmed breakout: placebo-adjusted 30m favourable net move at the horizon

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.16343110484486398; holdout_direction: holdout effect -0.05547255176607306; holdout_bonferroni: holdout p=0.6391999700807283 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.539 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL close-confirmed breakout: placebo-adjusted 30m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 6, "kind": "CLOSE_BREAK", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,561 / 601 / 905
- **Effects (discovery / confirmation / holdout)**: -0.1028 / 0.1634 / 0.0555
- **Holdout p / BH q**: 0.639 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c45909c1eab2edaa115c4aa40ea1ef707cc6b452fae05f2d14e6b3d9b1ce0a43`

### PS11 — PDH versus PDL close-confirmed breakout: placebo-adjusted 60m favourable net move at the horizon

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.32683529102168846 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL close-confirmed breakout: placebo-adjusted 60m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 12, "kind": "CLOSE_BREAK", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,414 / 559 / 842
- **Effects (discovery / confirmation / holdout)**: 0.0024 / 0.0077 / 0.0995
- **Holdout p / BH q**: 0.327 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b44cd701ac80928c15daef8317231f8b4efb7b2ae6675bf191a1d47e0e668e33`

### PS12 — PDH versus PDL close-confirmed breakout: placebo-adjusted 120m favourable net move at the horizon

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.44936661303483855 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.285 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL close-confirmed breakout: placebo-adjusted 120m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 24, "kind": "CLOSE_BREAK", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,147 / 453 / 704
- **Effects (discovery / confirmation / holdout)**: 0.1644 / 0.4291 / 0.0468
- **Holdout p / BH q**: 0.449 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `46e6e5ffe32a403ca9a0ea09b4c3644c1f85a4c5e15d2b32b2c9bf0640123c99`

### PS13 — PDH versus PDL failed breakout: placebo-adjusted 30m continuation frequency

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.010139038500339793; holdout_direction: holdout effect -0.016420029695195036; holdout_bonferroni: holdout p=0.638633949082388 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.731 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL failed breakout: placebo-adjusted 30m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 6, "kind": "FAILED", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 745 / 307 / 437
- **Effects (discovery / confirmation / holdout)**: -0.0225 / 0.0101 / 0.0164
- **Holdout p / BH q**: 0.639 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b266198e8d64af1628a34ab03753e9c8c7864be1365a478b3aa4c6fd1e2b7656`

### PS14 — PDH versus PDL failed breakout: placebo-adjusted 60m continuation frequency

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.1370785392603039 vs alpha/m=0.00035 (m=143); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL failed breakout: placebo-adjusted 60m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 12, "kind": "FAILED", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 665 / 280 / 400
- **Effects (discovery / confirmation / holdout)**: -0.0079 / -0.0440 / -0.0590
- **Holdout p / BH q**: 0.137 / 0.594
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7241da6b79bb442384483e7ca344024654e35cffcb0db585bcd569af41704ae5`

### PS15 — PDH versus PDL failed breakout: placebo-adjusted 120m continuation frequency

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.24104141830913323 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL failed breakout: placebo-adjusted 120m continuation frequency: level is PDH (1) or PDL (0) predicts placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 24, "kind": "FAILED", "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 542 / 233 / 330
- **Effects (discovery / confirmation / holdout)**: -0.0497 / -0.0997 / -0.0449
- **Holdout p / BH q**: 0.241 / 0.723
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2f7409f956ebb0a93c7db000c37839fb0ee007e021aaa357fb5e01d61908d02b`

### PS16 — PDH versus PDL failed breakout: placebo-adjusted 30m favourable net move at the horizon

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.13759417020689074 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL failed breakout: placebo-adjusted 30m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 6, "kind": "FAILED", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 745 / 307 / 437
- **Effects (discovery / confirmation / holdout)**: -0.0640 / -0.0032 / -0.2073
- **Holdout p / BH q**: 0.138 / 0.594
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7a097c69bf5e20c788f6854b0b6d755ba06c7835548b80e827da54e0cdca0508`

### PS17 — PDH versus PDL failed breakout: placebo-adjusted 60m favourable net move at the horizon

- **Status**: REJECTED (holdout_direction: holdout effect -0.1287402704369657; holdout_bonferroni: holdout p=0.6703029845373293 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -7.103 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL failed breakout: placebo-adjusted 60m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 12, "kind": "FAILED", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 665 / 280 / 400
- **Effects (discovery / confirmation / holdout)**: 0.0181 / 0.0238 / -0.1287
- **Holdout p / BH q**: 0.670 / 0.838
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7fefc5b11a3b44973a7b2a4d5722dc54fdfde2cbe9bb0483e6c11be20f03e3a8`

### PS18 — PDH versus PDL failed breakout: placebo-adjusted 120m favourable net move at the horizon

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.18413722950589823 vs alpha/m=0.00035 (m=143); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?
- **Statement**: PDH versus PDL failed breakout: placebo-adjusted 120m favourable net move at the horizon: level is PDH (1) or PDL (0) predicts placebo-adjusted favourable net move at the horizon (units u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted favourable net move at the horizon (units u). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"horizon": 24, "kind": "FAILED", "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 542 / 233 / 330
- **Effects (discovery / confirmation / holdout)**: -0.2090 / -0.8179 / -0.4117
- **Holdout p / BH q**: 0.184 / 0.678
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `889b4af7da0d382b085f71d7950057fb39303ca05d900006bae3508cd8c7b533`

### PT01 — PDH upward cross: 30m favourable return after costs

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.004445195693647161; holdout_direction: holdout effect -0.0016948287569865986; holdout_bonferroni: holdout p=0.5998589324393805 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.818 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/12 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH upward cross: 30m favourable return after costs. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 6}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,041 / 409 / 589
- **Effects (discovery / confirmation / holdout)**: 0.0021 / -0.0044 / -0.0017
- **Holdout p / BH q**: 0.600 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `e15c559a9c42e0e5fd18438b315e691c0cf50ba3dd9927a0d62682ba267fdc65`

### PT02 — PDH upward cross: 60m favourable return after costs

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.014470172848866827; holdout_direction: holdout effect -0.0011276032250226338; holdout_bonferroni: holdout p=0.539693781000656 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.126 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH upward cross: 60m favourable return after costs. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 800 / 314 / 451
- **Effects (discovery / confirmation / holdout)**: 0.0089 / -0.0145 / -0.0011
- **Holdout p / BH q**: 0.540 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `97ef562dd65417f6331ca1de54c318957799f4ec97bb3f99a37bf6188ff142ce`

### PT03 — PDH upward cross: 120m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.026486555859440597; holdout_bonferroni: holdout p=0.9671272259562139 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -2.136 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH upward cross: 120m favourable return after costs. Over 24 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 24}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 555 / 207 / 322
- **Effects (discovery / confirmation / holdout)**: 0.0124 / 0.0138 / -0.0265
- **Holdout p / BH q**: 0.967 / 0.995
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `28dbddfad864627906e4895469de5b7a17fe98f6bc057a389191b9034ae0e4ff`

### PT04 — PDH close-confirmed breakout: 30m favourable return after costs

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.23043873259689077 vs alpha/m=0.00035 (m=143); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH close-confirmed breakout: 30m favourable return after costs. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 6}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 733 / 283 / 407
- **Effects (discovery / confirmation / holdout)**: 0.0056 / 0.0035 / 0.0060
- **Holdout p / BH q**: 0.230 / 0.720
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `03167e7793233b5ddb98f7a3bb8d2286200073dc6fa3a2ccc71befe6468b39d9`

### PT05 — PDH close-confirmed breakout: 60m favourable return after costs

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0022490387477144764; holdout_bonferroni: holdout p=0.22327358551822618 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH close-confirmed breakout: 60m favourable return after costs. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 600 / 235 / 346
- **Effects (discovery / confirmation / holdout)**: 0.0153 / -0.0022 / 0.0092
- **Holdout p / BH q**: 0.223 / 0.720
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `da1b3ed37c2cad2aeaeafccb476a59c89e2da480bc39624bfe0797bfe42e4fc8`

### PT06 — PDH close-confirmed breakout: 120m favourable return after costs

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.08408671215301244 vs alpha/m=0.00035 (m=143); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH close-confirmed breakout: 120m favourable return after costs. Over 24 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_CLOSE_BREAKOUT", "horizon": 24}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 438 / 170 / 255
- **Effects (discovery / confirmation / holdout)**: 0.0098 / 0.0109 / 0.0289
- **Holdout p / BH q**: 0.084 / 0.462
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `4dec0b4148a28992a52c69d9cebe537630ebb462db08232185df1dc6ba4740eb`

### PT07 — PDH failed breakout: 30m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.0033571945606950264; holdout_bonferroni: holdout p=0.6914057688270998 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.175 vs minimum 0.5; parameter_sensitivity: 1/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH failed breakout: 30m favourable return after costs. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 6}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 338 / 137 / 196
- **Effects (discovery / confirmation / holdout)**: 0.0192 / 0.0258 / -0.0034
- **Holdout p / BH q**: 0.691 / 0.838
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `be75030e7197e15b94b1be70d37cef24213338431e78614479ee3b792443f27c`

### PT08 — PDH failed breakout: 60m favourable return after costs

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.7601924155958737 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.325 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH failed breakout: 60m favourable return after costs. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 274 / 117 / 162
- **Effects (discovery / confirmation / holdout)**: 0.0252 / 0.0266 / 0.0082
- **Holdout p / BH q**: 0.760 / 0.870
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `63b0d1d11ad652063052393a40a1daf5c5582335fa2956716bfd6d57166924b8`

### PT09 — PDH failed breakout: 120m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.0017475640640063526; holdout_bonferroni: holdout p=0.7886044329270597 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.050 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDH failed breakout: 120m favourable return after costs. Over 24 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 24}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 203 / 94 / 126
- **Effects (discovery / confirmation / holdout)**: 0.0350 / 0.0096 / -0.0017
- **Holdout p / BH q**: 0.789 / 0.888
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `ed2f30c84215dd8f56d7c5a331e6ad90e2a8882b6b0fe8642216f5edd936e325`

### PT10 — PDL downward cross: 30m favourable return after costs

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0059573329903335115; holdout_direction: holdout effect -0.008256914648199509; holdout_bonferroni: holdout p=0.8877712664072147 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.711 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/12 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL downward cross: 30m favourable return after costs. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 6}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,005 / 353 / 571
- **Effects (discovery / confirmation / holdout)**: 0.0116 / -0.0060 / -0.0083
- **Holdout p / BH q**: 0.888 / 0.927
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `a47e2296d7e6cfa72bd74567085aadc2a6ba9ccb85126e828fc97fa526a46eac`

### PT11 — PDL downward cross: 60m favourable return after costs

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4811622639577428 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.240 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/12 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL downward cross: 60m favourable return after costs. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 768 / 271 / 448
- **Effects (discovery / confirmation / holdout)**: 0.0070 / 0.0073 / 0.0017
- **Holdout p / BH q**: 0.481 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `ded07671ca05c91949550f1fa39a3430616bcec08047762a4b231ad3f7667723`

### PT12 — PDL downward cross: 120m favourable return after costs

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0036815125626073818; holdout_direction: holdout effect -0.015821769028188996; holdout_bonferroni: holdout p=0.9846925772760142 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.868 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL downward cross: 120m favourable return after costs. Over 24 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 24}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 533 / 193 / 326
- **Effects (discovery / confirmation / holdout)**: 0.0085 / -0.0037 / -0.0158
- **Holdout p / BH q**: 0.985 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d5fc3f33d9eb192ed1688b2f402331318d4adb58b619f551230ce0d6640d8b78`

### PT13 — PDL close-confirmed breakdown: 30m favourable return after costs

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.02827492171849593; holdout_direction: holdout effect -0.0009525911437117506; holdout_bonferroni: holdout p=0.5386733610130947 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.112 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/12 calendar years hold the direction; parameter_sensitivity: 1/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL close-confirmed breakdown: 30m favourable return after costs. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 6}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 724 / 279 / 412
- **Effects (discovery / confirmation / holdout)**: 0.0085 / -0.0283 / -0.0010
- **Holdout p / BH q**: 0.539 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d71d63ca8580c75950f7b1ec6c1e60510e13bcdb29abc4c9045f177ca228b09d`

### PT14 — PDL close-confirmed breakdown: 60m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.003858952914916597; holdout_bonferroni: holdout p=0.8217147536544321 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.361 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/12 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL close-confirmed breakdown: 60m favourable return after costs. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 12}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 586 / 225 / 340
- **Effects (discovery / confirmation / holdout)**: 0.0107 / 0.0116 / -0.0039
- **Holdout p / BH q**: 0.822 / 0.904
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `6d94e326b519fbbaab225b5d7dad8fa9138bf8e59d88b89d54c24b0c2aaacabc`

### PT15 — PDL close-confirmed breakdown: 120m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.019029070777126556; holdout_bonferroni: holdout p=0.9865919347165775 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.842 vs minimum 0.5; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL close-confirmed breakdown: 120m favourable return after costs. Over 24 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_CLOSE_BREAKDOWN", "horizon": 24}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 438 / 167 / 265
- **Effects (discovery / confirmation / holdout)**: 0.0226 / 0.0389 / -0.0190
- **Holdout p / BH q**: 0.987 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d1734be267df779eb814da675ae632bc6d1db496f925502ef05396dd951311b2`

### PT16 — PDL failed breakdown: 30m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.0002637541589377154; holdout_bonferroni: holdout p=0.96009847653131 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.032 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL failed breakdown: 30m favourable return after costs. Over 6 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 6 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 6}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 355 / 147 / 204
- **Effects (discovery / confirmation / holdout)**: 0.0082 / 0.0321 / -0.0003
- **Holdout p / BH q**: 0.960 / 0.995
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `c11f88ed5388e162b76f5ce84e1413f70c78971fba70efb4b13e79969b006cee`

### PT17 — PDL failed breakdown: 60m favourable return after costs

- **Status**: REJECTED (holdout_direction: holdout effect -0.006653395088104364; holdout_bonferroni: holdout p=0.8592607791470882 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.643 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL failed breakdown: 60m favourable return after costs. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 12}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 296 / 122 / 169
- **Effects (discovery / confirmation / holdout)**: 0.0040 / 0.0061 / -0.0067
- **Holdout p / BH q**: 0.859 / 0.917
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `9068a5a268efc305fecc67b5cf66d6a36bf85512d7377490e874d6ac9c401842`

### PT18 — PDL failed breakdown: 120m favourable return after costs

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.6375728165141205 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.358 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.5: is the post-event move large enough to matter after the approved costs?
- **Statement**: After: PDL failed breakdown: 120m favourable return after costs. Over 24 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 24 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Parameters**: `{"family": "PDL_FAILED_BREAKDOWN", "horizon": 24}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 220 / 91 / 129
- **Effects (discovery / confirmation / holdout)**: 0.0272 / 0.0262 / 0.0098
- **Holdout p / BH q**: 0.638 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `876e5d27a97b4127cae26518db19648fc69debb713ae7015718a75622a188771`

### PX01 — PDH upward cross: 30m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0045992670253727375; holdout_direction: holdout effect -7.887423299268698e-05; holdout_bonferroni: holdout p=0.5016391617423744 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.017 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 30m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 6, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,415 / 559 / 827
- **Effects (discovery / confirmation / holdout)**: 0.0047 / -0.0046 / -7.89e-05
- **Holdout p / BH q**: 0.502 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7e562383a3f53b4347ec0b12aa5e813c84a57aca44d7d4e5fe6d838491e57c19`

### PX02 — PDH upward cross: 30m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.01657222794495299; holdout_direction: holdout effect -0.022285106030123472; holdout_bonferroni: holdout p=0.8552762933875255 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -4.326 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 30m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 6, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,415 / 559 / 827
- **Effects (discovery / confirmation / holdout)**: -0.0052 / 0.0166 / 0.0223
- **Holdout p / BH q**: 0.855 / 0.917
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a2e5c15a6362e86bf0c6faf456dd5867cd2898545ffc85a4528c708a3cecd9ba`

### PX03 — PDH upward cross: 30m retest frequency versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.04228018726172662 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 30m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 6, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,415 / 559 / 827
- **Effects (discovery / confirmation / holdout)**: -0.0147 / -0.0025 / -0.0201
- **Holdout p / BH q**: 0.042 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `5bc7a709cabf55aeb759fba9b58a44564c75127f910c850b1d0e2417e20f2a2d`

### PX04 — PDH upward cross: 30m favourable net move at the horizon versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.039863272219091694 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 30m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 6, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,415 / 559 / 827
- **Effects (discovery / confirmation / holdout)**: -0.0666 / -0.0912 / -0.2018
- **Holdout p / BH q**: 0.040 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e2a2eafeca6e1cc975085db5b244f533d1c159d54fd1315162ffa4cc3436d50e`

### PX05 — PDH upward cross: 30m MFE minus MAE over the horizon versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.007348210212998175 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 30m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 6, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,415 / 559 / 827
- **Effects (discovery / confirmation / holdout)**: -0.1036 / -0.3111 / -0.2870
- **Holdout p / BH q**: 0.007 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d77e333e1180100f4c0860249f6451071c1ccc2644af308676a70e00419c2133`

### PX06 — PDH upward cross: 60m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0006990287130105277; holdout_direction: holdout effect -0.006116462670945827; holdout_bonferroni: holdout p=0.6065786823390715 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.824 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,286 / 525 / 762
- **Effects (discovery / confirmation / holdout)**: -0.0074 / 0.0007 / 0.0061
- **Holdout p / BH q**: 0.607 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `75c9c69a1b39aebd2314db3d8f70fcdd539a27f0b7b604593b737852914202d3`

### PX07 — PDH upward cross: 60m reversal frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.006457121076416586; holdout_bonferroni: holdout p=0.6063026893067255 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.464 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 60m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,286 / 525 / 762
- **Effects (discovery / confirmation / holdout)**: -0.0044 / -0.0111 / 0.0065
- **Holdout p / BH q**: 0.606 / 0.831
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `48c3e90b1596fa36c9397108057d8a958ede672c151cf967941ed0bcc473e6f2`

### PX08 — PDH upward cross: 60m retest frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.007993991714926919; holdout_bonferroni: holdout p=0.07982290156161834 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 60m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,286 / 525 / 762
- **Effects (discovery / confirmation / holdout)**: -0.0094 / 0.0080 / -0.0157
- **Holdout p / BH q**: 0.080 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2b5d87bd7dfa8524cc4287131725063f67e756379857c28b93834854d9d7f49b`

### PX09 — PDH upward cross: 60m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.17425844105692714 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,286 / 525 / 762
- **Effects (discovery / confirmation / holdout)**: -0.1532 / -0.1093 / -0.1405
- **Holdout p / BH q**: 0.174 / 0.678
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `cd474269debe343af1095599d73971f289200575e5785159eb062f6dea802838`

### PX10 — PDH upward cross: 60m MFE minus MAE over the horizon versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.035187279463568824 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 60m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,286 / 525 / 762
- **Effects (discovery / confirmation / holdout)**: -0.1970 / -0.4148 / -0.3192
- **Holdout p / BH q**: 0.035 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b8dc17ad66e6758a80664cb105c756dedcb1d905e1c633de7d2d0aa4fb71ba8c`

### PX11 — PDH upward cross: 120m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.05677684979683077; holdout_direction: holdout effect -0.018611953079673536; holdout_bonferroni: holdout p=0.7434676001688922 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.271 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 120m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 24, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,036 / 435 / 647
- **Effects (discovery / confirmation / holdout)**: -0.0146 / 0.0568 / 0.0186
- **Holdout p / BH q**: 0.743 / 0.865
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `40b87b6832a56b6d5fe64843d6df09baed258f728310bb82611f62c8b2953379`

### PX12 — PDH upward cross: 120m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.048364504005263036; holdout_direction: holdout effect -0.012293284148793276; holdout_bonferroni: holdout p=0.6654489181784266 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.123 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 120m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 24, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,036 / 435 / 647
- **Effects (discovery / confirmation / holdout)**: 0.0109 / -0.0484 / -0.0123
- **Holdout p / BH q**: 0.665 / 0.838
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `11f5605c32db7e15371d3cd9b99f76aabcdbe6a10532ebaeac44e204dee652db`

### PX13 — PDH upward cross: 120m retest frequency versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.03965181835215687 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 120m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 24, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,036 / 435 / 647
- **Effects (discovery / confirmation / holdout)**: -0.0183 / -0.0048 / -0.0195
- **Holdout p / BH q**: 0.040 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `db6f541df780b3748aefb2a1524d4c65d400b72de9d41843bcaca6913584ccb5`

### PX14 — PDH upward cross: 120m favourable net move at the horizon versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.023012953535626133; holdout_bonferroni: holdout p=0.18150319492411657 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 120m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 24, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,036 / 435 / 647
- **Effects (discovery / confirmation / holdout)**: -0.3936 / 0.0230 / -0.2040
- **Holdout p / BH q**: 0.182 / 0.678
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `aaab02c2ecef85549b17c9d2e061d4a51f1daa6809b88c1e2ef30cf91a67bf6a`

### PX15 — PDH upward cross: 120m MFE minus MAE over the horizon versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.032859593080871365 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDH upward cross: 120m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 24, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,036 / 435 / 647
- **Effects (discovery / confirmation / holdout)**: -0.3923 / -0.3503 / -0.4754
- **Holdout p / BH q**: 0.033 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `40d4fa84771335fcafb305ede51def5ec2a538db361d282d5a9d3f93f1cd5f8e`

### PX16 — PDL downward cross: 30m continuation frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.00903840938487121; holdout_bonferroni: holdout p=0.6816269144059901 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -8.653 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 30m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 6, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,418 / 492 / 790
- **Effects (discovery / confirmation / holdout)**: 0.0010 / 0.0288 / -0.0090
- **Holdout p / BH q**: 0.682 / 0.838
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `6e9ca2c278055771d6d5d61e71aaf1b060eccc771f1abd34f5e36b9c5f36002e`

### PX17 — PDL downward cross: 30m reversal frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.07103344541264185 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 30m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 6, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,418 / 492 / 790
- **Effects (discovery / confirmation / holdout)**: 0.0120 / 0.0162 / 0.0313
- **Holdout p / BH q**: 0.071 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d8ca34a32cd9f8b512a8fb3b032c5834f9957d993969b05756bd63aae27a9f2a`

### PX18 — PDL downward cross: 30m retest frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2703379124299726 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.444 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 30m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 6, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,418 / 492 / 790
- **Effects (discovery / confirmation / holdout)**: -0.0159 / -0.0124 / -0.0071
- **Holdout p / BH q**: 0.270 / 0.773
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c7333667b7dbd327be94646ff9780e25961a85f7f8710839facfc2e3af7ba441`

### PX19 — PDL downward cross: 30m favourable net move at the horizon versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.019564101916205976; holdout_direction: holdout effect -0.2642625022131112; holdout_bonferroni: holdout p=0.9952373075117724 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -11.355 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 30m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 6, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,418 / 492 / 790
- **Effects (discovery / confirmation / holdout)**: 0.0233 / -0.0196 / -0.2643
- **Holdout p / BH q**: 0.995 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `474df9c742053f46c7cd47a0ea36da175b22929ae27ab405ed1fab6d657a7451`

### PX20 — PDL downward cross: 30m MFE minus MAE over the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.31687996357021325; holdout_bonferroni: holdout p=0.995863705877819 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -15.348 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 30m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 6, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,418 / 492 / 790
- **Effects (discovery / confirmation / holdout)**: 0.0206 / 0.0684 / -0.3169
- **Holdout p / BH q**: 0.996 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `68d339cfa7d350126ba4407dd361b6fc091ca9de0ac43a7fa4a4b2919249a62a`

### PX21 — PDL downward cross: 60m continuation frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.01958658666252035; holdout_bonferroni: holdout p=0.4882149393036841 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.058 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,287 / 460 / 744
- **Effects (discovery / confirmation / holdout)**: -0.0119 / 0.0196 / -0.0007
- **Holdout p / BH q**: 0.488 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `1db093d5e618c5978e094b0cdb8e65c78bd0b8777d6506abb20d8e591e908533`

### PX22 — PDL downward cross: 60m reversal frequency versus placebo

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.012205543118548823; holdout_bonferroni: holdout p=0.36284414950181976 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.328 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 60m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,287 / 460 / 744
- **Effects (discovery / confirmation / holdout)**: 0.0259 / -0.0122 / 0.0085
- **Holdout p / BH q**: 0.363 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2a305554d1dcd37c6c3029c0ca70fcff78b7dad09e0730d2d0b189323dfe1cb6`

### PX23 — PDL downward cross: 60m retest frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.06509639905738407 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 60m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,287 / 460 / 744
- **Effects (discovery / confirmation / holdout)**: -0.0154 / -0.0141 / -0.0168
- **Holdout p / BH q**: 0.065 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b16f12117bf66b9576616d190585365cf37de27559503330e55287ca57238d16`

### PX24 — PDL downward cross: 60m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.11422525190331126; holdout_bonferroni: holdout p=0.04954316757711043 vs alpha/m=0.00035 (m=143); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,287 / 460 / 744
- **Effects (discovery / confirmation / holdout)**: -0.1294 / 0.1142 / -0.2731
- **Holdout p / BH q**: 0.050 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `32a4e946b1bca6b5d78eae80ca14818d9ab144be678903f383a61cc8afaa1886`

### PX25 — PDL downward cross: 60m MFE minus MAE over the horizon versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.17599549477044008; holdout_bonferroni: holdout p=0.001679046213960788 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 60m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,287 / 460 / 744
- **Effects (discovery / confirmation / holdout)**: -0.1296 / 0.1760 / -0.5094
- **Holdout p / BH q**: 0.002 / 0.240
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `65cde25e16d3d6ca402ddbce91a77baeabb00ff5bb7f82d5ce51ac1b61784fb8`

### PX26 — PDL downward cross: 120m continuation frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.0013162452677191682; holdout_bonferroni: holdout p=0.5194287644820569 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.035 vs minimum 0.5; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 120m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 24, "metric": "CONTINUATION"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,055 / 363 / 623
- **Effects (discovery / confirmation / holdout)**: -0.0380 / -0.0009 / 0.0013
- **Holdout p / BH q**: 0.519 / 0.824
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `535b8ee52a98abab6effddef1a888c0f9d78a0539823426c2185b5fded7e1377`

### PX27 — PDL downward cross: 120m reversal frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.33055371428423996 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.240 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 120m reversal frequency versus placebo: the mean of reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reversal frequency (horizon close back across the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 24, "metric": "REVERSAL"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,055 / 363 / 623
- **Effects (discovery / confirmation / holdout)**: 0.0538 / 0.0251 / 0.0129
- **Holdout p / BH q**: 0.331 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `09245d93ec29c720c2fa327f7660b954f9933829427eeea57a7e000786bec830`

### PX28 — PDL downward cross: 120m retest frequency versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.041954885987926495 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 120m retest frequency versus placebo: the mean of retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: retest frequency (price returns within 0.10u of the level) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 24, "metric": "RETEST"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,055 / 363 / 623
- **Effects (discovery / confirmation / holdout)**: -0.0097 / -0.0086 / -0.0206
- **Holdout p / BH q**: 0.042 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `0b0f7e151dce21aba8c27fca0af004b0e5c7abe74dccd90a5ae2379edc16bb17`

### PX29 — PDL downward cross: 120m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.18757923561525203 vs alpha/m=0.00035 (m=143); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 120m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 24, "metric": "NET_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,055 / 363 / 623
- **Effects (discovery / confirmation / holdout)**: -0.4448 / -0.1923 / -0.2332
- **Holdout p / BH q**: 0.188 / 0.678
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e340617229842cc0cd2fc2a6edf764e39794d8874a8f2b621647014d89a602b9`

### PX30 — PDL downward cross: 120m MFE minus MAE over the horizon versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.012379564872722761 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream B: does price behave differently after crossing the previous-session level than after crossing an arbitrary level at the same distance, time, volatility and speed?
- **Statement**: PDL downward cross: 120m MFE minus MAE over the horizon versus placebo: the mean of MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: MFE minus MAE over the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 24, "metric": "EXCURSION_UNITS"}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,055 / 363 / 623
- **Effects (discovery / confirmation / holdout)**: -0.4989 / -0.0934 / -0.6341
- **Holdout p / BH q**: 0.012 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `743f8371a0de405fa9ffa403471b4b4861c4305630ec24dbc18c0afbe2443b96`

## Domain Q: Conditional PDH / PDL crossing scenarios

### AUTO-S9-01 — PDL downward cross given GAP=AGAINST and SEGMENT=MORNING: 60m favourable net move at the horizon versus placebo

- **Status**: INSUFFICIENT_DATA (discovery n=91 < 100 (PROVISIONAL minimum); confirmation n=33 < 100 (PROVISIONAL minimum); holdout n=34 < 100 (PROVISIONAL minimum); only 0 evaluable walk-forward folds)
- **Origin / kind / claim**: AUTONOMOUS_DISCOVERY / RELATION / PREDICTIVE_RELATION
- **Motivation**: S9 scenario screen (7484 family x metric x scenario cells, discovery only): placebo-adjusted mean -0.9267 (z=-3.63, n=91).
- **Statement**: PDL downward cross given GAP=AGAINST and SEGMENT=MORNING: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"GAP": "AGAINST", "SEGMENT": "MORNING"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 91 / 33 / 34
- **Effects (discovery / confirmation / holdout)**: -0.9267 / -0.6813 / -1.3601
- **Holdout p / BH q**: 0.015 / 0.457
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ef1c225ba64d4bae2a40a9b3ab81963b9ce484fdb85307ab160658d9d145faa3`

### Q01 — PDH crossed after a narrow previous session: 60m continuation frequency versus placebo

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.006862854658410384; holdout_bonferroni: holdout p=0.35820195672836275 vs alpha/m=0.00035 (m=143); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after a narrow previous session: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"PREV_RANGE": "NARROW"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 454 / 157 / 192
- **Effects (discovery / confirmation / holdout)**: 0.0124 / -0.0069 / 0.0160
- **Holdout p / BH q**: 0.358 / 0.795
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `92e566a7ef73dcc34099b35e3a81bc35cc5a85c1be22df2ac47c3316d5f236fc`

### Q02 — PDH crossed after a narrow previous session: 60m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.07530985420055628 vs alpha/m=0.00035 (m=143); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after a narrow previous session: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"PREV_RANGE": "NARROW"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 454 / 157 / 192
- **Effects (discovery / confirmation / holdout)**: -0.1402 / -0.1108 / -0.4054
- **Holdout p / BH q**: 0.075 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `6a78435cf64475590440ab63739e54cc929606584db5b4a10b5b0855dc77514d`

### Q03 — PDH crossed during high volatility: 60m continuation frequency versus placebo

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.018768516580883503 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed during high volatility: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"VOL_REGIME": "HIGH"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 394 / 261 / 169
- **Effects (discovery / confirmation / holdout)**: -0.0269 / -0.0063 / -0.0856
- **Holdout p / BH q**: 0.019 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `3cafe6bc1d0f46ad70d1b803a1cd785971bdc5f4cd5d8fa4ec8211bbc2e51337`

### Q04 — PDH crossed during high volatility: 60m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.07928244549553634 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed during high volatility: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"VOL_REGIME": "HIGH"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 394 / 261 / 169
- **Effects (discovery / confirmation / holdout)**: -0.1705 / -0.1810 / -0.5240
- **Holdout p / BH q**: 0.079 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `26689c94ec95f9827d21bff8be34600d90ae21d6bbb5214b36fa14f849e461d9`

### Q05 — PDH crossed after opening below PDH: 60m continuation frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.29075007077934545 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after opening below PDH: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"OPEN_POSITION": "INSIDE"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 765 / 290 / 469
- **Effects (discovery / confirmation / holdout)**: 0.0139 / 0.0047 / 0.0151
- **Holdout p / BH q**: 0.291 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `6696f74e090f43ea510c3779303ab2658b1a95ab9b384c3334e7f94b469d894e`

### Q06 — PDH crossed after opening below PDH: 60m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.028848092191043822; holdout_bonferroni: holdout p=0.561546230824196 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -1.438 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after opening below PDH: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"OPEN_POSITION": "INSIDE"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 765 / 290 / 469
- **Effects (discovery / confirmation / holdout)**: 0.0201 / 0.0220 / -0.0288
- **Holdout p / BH q**: 0.562 / 0.827
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `364e15e4b030e2bbe86f4698808f63e53a4853aa9cd8cb6377390e561d8eb515`

### Q07 — PDH crossed after compression: 60m continuation frequency versus placebo

- **Status**: INSUFFICIENT_DATA (confirmation n=14 < 100 (PROVISIONAL minimum); holdout n=73 < 100 (PROVISIONAL minimum); only 1 evaluable walk-forward folds)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after compression: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"COMPRESSION": "YES"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 121 / 14 / 73
- **Effects (discovery / confirmation / holdout)**: 0.0959 / 0.0673 / -0.0502
- **Holdout p / BH q**: 0.771 / 0.875
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e5bd211dd45d5765b385e9b17b797fe8b5e0e93eb615ece2a2e76166f2969a24`

### Q08 — PDH crossed after compression: 60m favourable net move at the horizon versus placebo

- **Status**: INSUFFICIENT_DATA (confirmation n=14 < 100 (PROVISIONAL minimum); holdout n=73 < 100 (PROVISIONAL minimum); only 1 evaluable walk-forward folds)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after compression: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"COMPRESSION": "YES"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 121 / 14 / 73
- **Effects (discovery / confirmation / holdout)**: 0.1438 / -0.2107 / -0.3054
- **Holdout p / BH q**: 0.812 / 0.900
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7788b63869baca7dcf99f19e16c287bb1a4e677f19a687db39f7ecbd792d6f56`

### Q09 — PDH crossed after a wide first 30 minutes: 60m continuation frequency versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.043108158055366726; holdout_bonferroni: holdout p=0.8835436270106114 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -2.802 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after a wide first 30 minutes: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"EARLY_RANGE": "WIDE"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 330 / 158 / 260
- **Effects (discovery / confirmation / holdout)**: 0.0154 / 0.0098 / -0.0431
- **Holdout p / BH q**: 0.884 / 0.927
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `4ee5765e3eceb602b609b07d1663b3a3e4813b54df21da2fcd1371fdda2a5c81`

### Q10 — PDH crossed after a wide first 30 minutes: 60m favourable net move at the horizon versus placebo

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.05204675878187079 vs alpha/m=0.00035 (m=143))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDH crossed after a wide first 30 minutes: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_UPWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"EARLY_RANGE": "WIDE"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 330 / 158 / 260
- **Effects (discovery / confirmation / holdout)**: -0.2804 / -0.1628 / -0.4789
- **Holdout p / BH q**: 0.052 / 0.457
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e1d5d16a2c70ee8418c630243f77699098c3e6a730f7b9e8ff53fa4295c7e3ba`

### Q11 — PDL crossed after an upward gap: 60m continuation frequency versus placebo

- **Status**: INSUFFICIENT_DATA (holdout n=97 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDL crossed after an upward gap: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"GAP": "AGAINST"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 288 / 129 / 97
- **Effects (discovery / confirmation / holdout)**: -0.0579 / -0.0233 / -0.0972
- **Holdout p / BH q**: 0.070 / 0.457
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `bdc56580ecea50a482d67066619c2fb430b9c4b74e79a32a412f03ecaafdb955`

### Q12 — PDL crossed after an upward gap: 60m favourable net move at the horizon versus placebo

- **Status**: INSUFFICIENT_DATA (holdout n=97 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDL crossed after an upward gap: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"GAP": "AGAINST"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 288 / 129 / 97
- **Effects (discovery / confirmation / holdout)**: -0.1338 / 0.1669 / -0.8516
- **Holdout p / BH q**: 0.030 / 0.457
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ecbdcc599c6cf32ac1e600d5381b007bf7cb756653d4af9eec2de684a2152f06`

### Q13 — PDL crossed during volatility expansion: 60m continuation frequency versus placebo

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2909181494194561 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect 0.406 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDL crossed during volatility expansion: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "CONTINUATION", "where": {"VOL_TREND": "EXPANDING"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 484 / 177 / 301
- **Effects (discovery / confirmation / holdout)**: 0.0501 / 0.0144 / 0.0203
- **Holdout p / BH q**: 0.291 / 0.778
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `4e3947131ba66c6af3a886d3a492583da90a8d7bf078159952ccab39db245f78`

### Q14 — PDL crossed during volatility expansion: 60m favourable net move at the horizon versus placebo

- **Status**: REJECTED (holdout_direction: holdout effect -0.19237163008362415; holdout_bonferroni: holdout p=0.744423240850804 vs alpha/m=0.00035 (m=143); holdout_retention: holdout/discovery effect -0.712 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: PDL crossed during volatility expansion: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDL_DOWNWARD_CROSS", "horizon": 12, "metric": "NET_UNITS", "where": {"VOL_TREND": "EXPANDING"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 484 / 177 / 301
- **Effects (discovery / confirmation / holdout)**: 0.2703 / 0.3081 / -0.1924
- **Holdout p / BH q**: 0.744 / 0.865
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f4a693d039ab744c8a0167e4cea6ff7409567e0dd78129da8dc5edca44440956`

### Q15 — Failed PDH breakout after repeated tests: 60m continuation frequency versus placebo

- **Status**: INSUFFICIENT_DATA (confirmation n=76 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: Failed PDH breakout after repeated tests: 60m continuation frequency versus placebo: the mean of continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: continuation frequency (net favourable move >= 0.5u without closing back across the level at the horizon) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "CONTINUATION", "where": {"CROSSING_NUMBER": "REPEATED"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 189 / 76 / 125
- **Effects (discovery / confirmation / holdout)**: 0.0636 / 0.0001 / -0.0151
- **Holdout p / BH q**: 0.627 / 0.831
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `5668a94c48387e41e3ad5f88dc8854ddc0db824133f9d6327776044dd5c4356b`

### Q16 — Failed PDH breakout after repeated tests: 60m favourable net move at the horizon versus placebo

- **Status**: INSUFFICIENT_DATA (confirmation n=76 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.5 Workstream C (pre-specified in the brief): does this scenario change post-crossing behaviour beyond matched placebo levels?
- **Statement**: Failed PDH breakout after repeated tests: 60m favourable net move at the horizon versus placebo: the mean of favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class) differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: favourable net move at the horizon (units u) minus the placebo-level expectation (discovery placebo cells: side, distance bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Parameters**: `{"family": "PDH_FAILED_BREAKOUT", "horizon": 12, "metric": "NET_UNITS", "where": {"CROSSING_NUMBER": "REPEATED"}}`; sensitivity variants: `[{"close_units": 0.15}, {"close_units": 0.5}, {"pen_units": 0.1}, {"reset_units": 0.5}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 189 / 76 / 125
- **Effects (discovery / confirmation / holdout)**: 0.3685 / 0.0909 / 0.0192
- **Holdout p / BH q**: 0.465 / 0.824
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `719b7a5fe5ade4ab14b34dcac25fdf882c28af48e4e55a0878f01fc7a6774ece`
