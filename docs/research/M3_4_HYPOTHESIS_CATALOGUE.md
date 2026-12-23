# QORVEX M3.4 hypothesis catalogue

Run `D-24e29d610df0`; m = 144; Bonferroni alpha/m = 0.000347. Every hypothesis was registered (definition + fingerprint) before any confirmation or holdout evaluation. Discovery period 2015-01-09 to 2020-07-24; validation periods 2020-07-27 to 2026-01-21.

## Domain L: Previous-session levels (PDH / PDL / midpoint)

### LE01 — PDH approached from below: first touch

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0070887193155146425; holdout_bonferroni: holdout p=0.14828804158476708 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.298 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: first touch. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "FIRST_TOUCH", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 312 / 109 / 194
- **Effects (discovery / confirmation / holdout)**: 0.0646 / -0.0071 / 0.0193
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.148; BH q 0.388
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d0046ba59340efb387ac6b814e940f8aa2daeac4622b55f7dbe6032602836f2c`

### LE02 — PDH approached from below: rejection on the first touch (close back on the opening side)

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0278970279553086; holdout_direction: holdout effect -0.014533417434834656; holdout_bonferroni: holdout p=0.73455953067656 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.347 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: rejection on the first touch (close back on the opening side). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "REJECTION_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 150 / 61 / 114
- **Effects (discovery / confirmation / holdout)**: 0.0418 / -0.0279 / -0.0145
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.735; BH q 0.998
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `1aaaff3e748e2603f23a83fff4d90e57e1b89866581f0f88a29f55d03902f7d4`

### LE03 — PDH approached from below: sweep on the first touch (wick beyond by >= 0.25u, close back)

- **Status**: INSUFFICIENT_DATA (confirmation n=10 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: sweep on the first touch (wick beyond by >= 0.25u, close back). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "SWEEP_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 36 / 10 / 43
- **Effects (discovery / confirmation / holdout)**: 0.1091 / 0.0041 / -0.0375
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.782; BH q 1.000
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d9134ad088c060f871e01dbb7589e58513c8c5b970c3400a8db8089ea1fc2070`

### LE04 — PDH approached from below: first breakout close (close beyond by >= 0.25u)

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.0457183916903376 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: first breakout close (close beyond by >= 0.25u). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 264 / 87 / 161
- **Effects (discovery / confirmation / holdout)**: 0.0492 / 0.0322 / 0.0338
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.046; BH q 0.153
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `307f3905eed9a17c26ec2666252a1581d64039751355bc01b8cfb53510782221`

### LE05 — PDH approached from below: acceptance (breakout + 2 more closes beyond)

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.16162382359249194 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: acceptance (breakout + 2 more closes beyond). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "ACCEPTANCE", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 201 / 61 / 124
- **Effects (discovery / confirmation / holdout)**: 0.0532 / 0.0212 / 0.0455
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.162; BH q 0.401
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `fb82467c90ef117dd73190de848651149a28cdb22d8fd8e393bffa75be4dc4e4`

### LE06 — PDH approached from below: failed breakout (close back within 6 bars)

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.032140588571991396; holdout_bonferroni: holdout p=0.8129241437976026 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.159 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 3/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: failed breakout (close back within 6 bars). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 97 / 45 / 62
- **Effects (discovery / confirmation / holdout)**: 0.0197 / -0.0321 / 0.0031
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.813; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `04d28500ac23e890750b84729617b35d29c2b322f189981e361300c0886f2de8`

### LE07 — PDH approached from below: retest after acceptance that holds

- **Status**: INSUFFICIENT_DATA (confirmation n=18 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: retest after acceptance that holds. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "RETEST_HOLD", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 81 / 18 / 46
- **Effects (discovery / confirmation / holdout)**: 0.0029 / -0.0130 / 0.0266
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.231; BH q 0.526
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `e3e95909b00566c231ab05b9e37725082932ecef6de02ae4bca04614dbd5e2a7`

### LE08 — PDH approached from below: retest after acceptance that fails

- **Status**: REJECTED (holdout_direction: holdout effect -0.008418238851047175; holdout_bonferroni: holdout p=0.9505641252035275 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.198 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 3/5 calendar years hold the direction; parameter_sensitivity: 2/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: retest after acceptance that fails. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "RETEST_FAIL", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 56 / 20 / 37
- **Effects (discovery / confirmation / holdout)**: 0.0425 / 0.0053 / -0.0084
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.951; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `8dd240499460849bd466fcbb0acffd8b5732f88cac9eaa2c205f3e28daacc9bc`

### LE09 — PDH approached from below: reclaim after a failed breakout

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.03628606094631475; holdout_direction: holdout effect -0.05362872456558027; holdout_bonferroni: holdout p=0.9756166170477627 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.702 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: reclaim after a failed breakout. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "RECLAIM", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 71 / 37 / 44
- **Effects (discovery / confirmation / holdout)**: 0.0764 / -0.0363 / -0.0536
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.976; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `9a2f1e175a0f98f4026c119a5aa6eacbe6c46287b34e8cd7983ea10e3f517772`

### LE10 — PDH approached from below: second touch episode

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.03851468813492742; holdout_direction: holdout effect -0.019477975640704744; holdout_bonferroni: holdout p=0.8814764426186402 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.511 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: second touch episode. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "TOUCH_2", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 81 / 40 / 58
- **Effects (discovery / confirmation / holdout)**: 0.0382 / -0.0385 / -0.0195
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.881; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `1ab1df925324525fe0e5f3575892feec0d8b3e9b638030253510ebe4606eb5b9`

### LE11 — PDH approached from below: third or later touch episode

- **Status**: INSUFFICIENT_DATA (discovery n=24 < 30 (PROVISIONAL minimum); confirmation n=7 < 20 (PROVISIONAL minimum); holdout n=17 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from below: third or later touch episode. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "event": "TOUCH_3P", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 24 / 7 / 17
- **Effects (discovery / confirmation / holdout)**: 0.0487 / -0.0391 / -0.0378
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.693; BH q 0.972
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `82f98fe68f2c0fab6c85c57644236c932a562ad3806a46438afbdd319b53dc1a`

### LE12 — PDL approached from above: first touch

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.008803250023179051; holdout_bonferroni: holdout p=0.18488899892423724 vs alpha/m=0.000347 (m=144); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: first touch. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "FIRST_TOUCH", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 429 / 152 / 235
- **Effects (discovery / confirmation / holdout)**: 0.0267 / -0.0088 / 0.0148
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.185; BH q 0.444
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `11980c86f825a73fc2cef5e90b19754709aa0b86e19f7c9fb9cb942c89eb0d34`

### LE13 — PDL approached from above: rejection on the first touch (close back on the opening side)

- **Status**: REJECTED (holdout_direction: holdout effect -0.0069679606693480904; holdout_bonferroni: holdout p=0.6232743868832529 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.239 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: rejection on the first touch (close back on the opening side). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "REJECTION_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 212 / 68 / 108
- **Effects (discovery / confirmation / holdout)**: 0.0291 / 0.0186 / -0.0070
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.623; BH q 0.897
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `abe7acf9bd01ebda6131756606fe76545aec4acc3482de0c622e9873f5d7f174`

### LE14 — PDL approached from above: sweep on the first touch (wick beyond by >= 0.25u, close back)

- **Status**: REJECTED (holdout_direction: holdout effect -0.04392356035847861; holdout_bonferroni: holdout p=0.9034735610618367 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -1.633 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/10 calendar years hold the direction; parameter_sensitivity: 0/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: sweep on the first touch (wick beyond by >= 0.25u, close back). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "SWEEP_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 94 / 28 / 42
- **Effects (discovery / confirmation / holdout)**: 0.0269 / 0.0307 / -0.0439
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.903; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `101795b744a66aa9ba73967f1c1d8f87d23755e3c649ca5ae283967246eb048a`

### LE15 — PDL approached from above: first breakout close (close beyond by >= 0.25u)

- **Status**: REJECTED (holdout_direction: holdout effect -0.012082435855517493; holdout_bonferroni: holdout p=0.9105179802333744 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -1.183 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: first breakout close (close beyond by >= 0.25u). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 375 / 140 / 200
- **Effects (discovery / confirmation / holdout)**: 0.0102 / 0.0282 / -0.0121
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.911; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `62b24903ed0a39ca234f44e377d3b1a6fc64094c40e8141c886789a4b340829f`

### LE16 — PDL approached from above: acceptance (breakout + 2 more closes beyond)

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.004334254408393141; holdout_direction: holdout effect -0.0013894753652110338; holdout_bonferroni: holdout p=0.74818025513511 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.044 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: acceptance (breakout + 2 more closes beyond). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "ACCEPTANCE", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 241 / 93 / 143
- **Effects (discovery / confirmation / holdout)**: 0.0315 / -0.0043 / -0.0014
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.748; BH q 0.998
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `42ae448d9584a88d3111838d5df3fe0c2df04487cd51b43ba8b0cd8d9215ff40`

### LE17 — PDL approached from above: failed breakout (close back within 6 bars)

- **Status**: REJECTED (holdout_direction: holdout effect -0.014998718660067053; holdout_bonferroni: holdout p=0.7457940015766723 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -3.330 vs minimum 0.5; parameter_sensitivity: 0/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: failed breakout (close back within 6 bars). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 186 / 74 / 97
- **Effects (discovery / confirmation / holdout)**: 0.0045 / 0.0475 / -0.0150
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.746; BH q 0.998
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `6abc44b114801f32dad06cd3dc752a60e6f913c3074182e52584108631d6409c`

### LE18 — PDL approached from above: retest after acceptance that holds

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.5611928356238423 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.115 vs minimum 0.5; parameter_sensitivity: 2/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: retest after acceptance that holds. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "RETEST_HOLD", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 72 / 38 / 42
- **Effects (discovery / confirmation / holdout)**: 0.0704 / 0.0280 / 0.0081
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.561; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `a4cf2246bfdaae498ae2c89cfcf31d5a6d85870bdc7340b52edbed4f313f993f`

### LE19 — PDL approached from above: retest after acceptance that fails

- **Status**: REJECTED (holdout_direction: holdout effect -0.016281786581006763; holdout_bonferroni: holdout p=0.8735651349161984 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.252 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/9 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: retest after acceptance that fails. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "RETEST_FAIL", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 74 / 27 / 50
- **Effects (discovery / confirmation / holdout)**: 0.0646 / 0.0254 / -0.0163
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.874; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `eb7b42ebdf5062eca42533e873a68c5bfde7192a7c33bb7ca67b85ac57d58a6f`

### LE20 — PDL approached from above: reclaim after a failed breakout

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.023397281827355735; holdout_bonferroni: holdout p=0.322231956947113 vs alpha/m=0.000347 (m=144); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: reclaim after a failed breakout. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "RECLAIM", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 143 / 51 / 75
- **Effects (discovery / confirmation / holdout)**: 0.0250 / -0.0234 / 0.0313
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.322; BH q 0.634
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `65a847804df2bd84f38b2934d83a0cedf639b1e0f91e65413eb669ab3f946d3f`

### LE21 — PDL approached from above: second touch episode

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.2713050790229373 vs alpha/m=0.000347 (m=144); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: second touch episode. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "TOUCH_2", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 154 / 49 / 97
- **Effects (discovery / confirmation / holdout)**: 0.0133 / 0.0159 / 0.0277
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.271; BH q 0.587
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `1f5e33a07a2e2876cde87c0f1188921e340f21c1d7182151be60c204a8005394`

### LE22 — PDL approached from above: third or later touch episode

- **Status**: INSUFFICIENT_DATA (confirmation n=13 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from above: third or later touch episode. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "event": "TOUCH_3P", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 46 / 13 / 31
- **Effects (discovery / confirmation / holdout)**: 0.0175 / -0.0214 / -0.0081
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.577; BH q 0.881
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d3ccf51caf280932da949f372329ab7b75321a77324d92a8fc04c124d6933f7e`

### LE23 — PDH approached from above (open above PDH): first touch

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.34540364228108145 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.212 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from above (open above PDH): first touch. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "event": "FIRST_TOUCH", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 259 / 113 / 147
- **Effects (discovery / confirmation / holdout)**: 0.0348 / 0.0726 / 0.0074
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.345; BH q 0.646
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `70d872fe41acc4f1e446dd1dcfbb715281151f1936dc52bc5a3c71cdbbe3b332`

### LE24 — PDH approached from above (open above PDH): rejection on the first touch (close back on the opening side)

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.13899964454027583 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from above (open above PDH): rejection on the first touch (close back on the opening side). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "event": "REJECTION_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 124 / 59 / 85
- **Effects (discovery / confirmation / holdout)**: 0.0326 / 0.0819 / 0.0370
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.139; BH q 0.377
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `a959b9b0220b12c0a8b726d6cecc28206d952801da9a5c55eda2c7c755067df5`

### LE25 — PDH approached from above (open above PDH): sweep on the first touch (wick beyond by >= 0.25u, close back)

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.013713335673511913; holdout_bonferroni: holdout p=0.2354395068108559 vs alpha/m=0.000347 (m=144); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from above (open above PDH): sweep on the first touch (wick beyond by >= 0.25u, close back). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "event": "SWEEP_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 56 / 23 / 48
- **Effects (discovery / confirmation / holdout)**: 0.0283 / -0.0137 / 0.0596
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.235; BH q 0.526
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `0888abfb6ce7b555f256e5938f1330277ff2a946fe0776b9ff242a4a76a136b6`

### LE26 — PDH approached from above (open above PDH): first breakout close (close beyond by >= 0.25u)

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0017189570969365908; holdout_bonferroni: holdout p=0.7627892132795243 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.297 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from above (open above PDH): first breakout close (close beyond by >= 0.25u). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 228 / 100 / 126
- **Effects (discovery / confirmation / holdout)**: 0.0244 / -0.0017 / 0.0073
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.763; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `0217fa9dc40cdf5e1473c0e4bca3d300a5ad0809cf175f2f5fc78dcba63b353c`

### LE27 — PDH approached from above (open above PDH): failed breakout (close back within 6 bars)

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.6955396422975857 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.334 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDH approached from above (open above PDH): failed breakout (close back within 6 bars). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "event": "FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 102 / 54 / 61
- **Effects (discovery / confirmation / holdout)**: 0.0310 / 0.0493 / 0.0104
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.696; BH q 0.972
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `55b11a359641f65860ba2b214f3fed64fad3958009199292e558e536e952e739`

### LE28 — PDL approached from below (open below PDL): first touch

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.02353100574470943; holdout_bonferroni: holdout p=0.1102045898249988 vs alpha/m=0.000347 (m=144); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from below (open below PDL): first touch. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "event": "FIRST_TOUCH", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 74 / 36 / 75
- **Effects (discovery / confirmation / holdout)**: 0.0457 / -0.0235 / 0.0428
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.110; BH q 0.324
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `c38493b257118de218dcd2bd1f341280c0d5d3b01718e84cff446c2a64c85ada`

### LE29 — PDL approached from below (open below PDL): rejection on the first touch (close back on the opening side)

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.12039018998174908 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from below (open below PDL): rejection on the first touch (close back on the opening side). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "event": "REJECTION_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 38 / 25 / 37
- **Effects (discovery / confirmation / holdout)**: 0.0033 / 0.0014 / 0.0685
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.120; BH q 0.336
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `47b2a29e44b28cd7cbfec2490eb37cdd018299a20b03885b36d19055d2656c6a`

### LE30 — PDL approached from below (open below PDL): sweep on the first touch (wick beyond by >= 0.25u, close back)

- **Status**: INSUFFICIENT_DATA (discovery n=18 < 30 (PROVISIONAL minimum); confirmation n=14 < 20 (PROVISIONAL minimum); holdout n=17 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from below (open below PDL): sweep on the first touch (wick beyond by >= 0.25u, close back). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "event": "SWEEP_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 18 / 14 / 17
- **Effects (discovery / confirmation / holdout)**: 0.0632 / 0.0649 / 0.1410
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.072; BH q 0.225
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `09776fc841948a41cd2be646a39a210bfed22a01bd9a5d1ec5b5e26f231770a9`

### LE31 — PDL approached from below (open below PDL): first breakout close (close beyond by >= 0.25u)

- **Status**: REJECTED (holdout_direction: holdout effect -0.007915858503012803; holdout_bonferroni: holdout p=0.8625048019144997 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.152 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/10 calendar years hold the direction; parameter_sensitivity: 2/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from below (open below PDL): first breakout close (close beyond by >= 0.25u). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 64 / 32 / 68
- **Effects (discovery / confirmation / holdout)**: 0.0520 / 0.0092 / -0.0079
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.863; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `49701d600a746f34820d7c4d837b2f63354cdbceb1b20176421ea45ddfceadd7`

### LE32 — PDL approached from below (open below PDL): failed breakout (close back within 6 bars)

- **Status**: INSUFFICIENT_DATA (confirmation n=17 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: PDL approached from below (open below PDL): failed breakout (close back within 6 bars). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "event": "FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 37 / 17 / 31
- **Effects (discovery / confirmation / holdout)**: 0.0930 / -0.0470 / 0.0561
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.170; BH q 0.414
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `ddaeba27a6aaa70cd9c3e1496306b7c3fa6df985938110fa63afc37a9fafa480`

### LE33 — previous-range midpoint (either side): first touch

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0116520181677412; holdout_bonferroni: holdout p=0.3638451306691047 vs alpha/m=0.000347 (m=144); subperiod_years: 4/11 calendar years hold the direction; direction_symmetry: ['natural_down'] significantly opposite)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: previous-range midpoint (either side): first touch. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "MID", "event": "FIRST_TOUCH", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 638 / 241 / 404
- **Effects (discovery / confirmation / holdout)**: 0.0085 / -0.0117 / 0.0058
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.364; BH q 0.663
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS; direction_symmetry FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `539109ad891e3699009067fd6a58ca446efc6cb81a8844f3cbf51b91cc45c86f`

### LE34 — previous-range midpoint (either side): rejection on the first touch (close back on the opening side)

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.029836774569318804; holdout_bonferroni: holdout p=0.27295674499439126 vs alpha/m=0.000347 (m=144); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: previous-range midpoint (either side): rejection on the first touch (close back on the opening side). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "MID", "event": "REJECTION_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 313 / 127 / 222
- **Effects (discovery / confirmation / holdout)**: 0.0206 / -0.0298 / 0.0124
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.273; BH q 0.587
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `5e7ee9caee76089ab3aea26bd64f3c9bfe97542119e127374babff9ece9d16df`

### LE35 — previous-range midpoint (either side): first breakout close (close beyond by >= 0.25u)

- **Status**: REJECTED (holdout_direction: holdout effect -0.0009376492234795456; holdout_bonferroni: holdout p=0.905154537233329 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.066 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: previous-range midpoint (either side): first breakout close (close beyond by >= 0.25u). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "MID", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 528 / 198 / 335
- **Effects (discovery / confirmation / holdout)**: 0.0141 / 0.0427 / -0.0009
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.905; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `dfd9e8352aed0c8032d258bab14ae7c2de1eee6ccff8de1e3cd286c09334dcba`

### LE36 — previous-range midpoint (either side): acceptance (breakout + 2 more closes beyond)

- **Status**: REJECTED (holdout_direction: holdout effect -0.0048128280911020685; holdout_bonferroni: holdout p=0.6141547627335671 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.142 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout; direction_symmetry: ['natural_up'] significantly opposite)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: previous-range midpoint (either side): acceptance (breakout + 2 more closes beyond). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "MID", "event": "ACCEPTANCE", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 354 / 146 / 235
- **Effects (discovery / confirmation / holdout)**: 0.0339 / 0.0278 / -0.0048
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.614; BH q 0.893
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL; direction_symmetry FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `00ffb6b48477076731817b83e43817b3dde3680c320153cdf94ac8e064762611`

### LE37 — previous-range midpoint (either side): failed breakout (close back within 6 bars)

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.02014840220214684; holdout_bonferroni: holdout p=0.380365736950127 vs alpha/m=0.000347 (m=144); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: previous-range midpoint (either side): failed breakout (close back within 6 bars). Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "MID", "event": "FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 262 / 83 / 164
- **Effects (discovery / confirmation / holdout)**: 0.0013 / -0.0201 / 0.0065
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.380; BH q 0.676
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `b4e1713bfca71ba315d27873bc2135e056acb7e8fcc5e2144ccd0bf56fe5f2ea`

### LE38 — previous-range midpoint (either side): second touch episode

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.5936922174050572 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).
- **Statement**: After: previous-range midpoint (either side): second touch episode. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: level event at bar close, 12-bar forward return
- **Parameters**: `{"approach": "MID", "event": "TOUCH_2", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 207 / 85 / 160
- **Effects (discovery / confirmation / holdout)**: 0.0230 / 0.0951 / 0.0195
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.594; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `1030448fb2c5f7040c590a4e2ba5413cc0ef0f9c1f1cd1f3b7ae414d55f6e99a`

### LP01 — PDH approached from below: probability the level is reached versus placebo levels

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.050173069287684224 vs alpha/m=0.000347 (m=144); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: probability the level is reached versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 923 / 336 / 573
- **Effects (discovery / confirmation / holdout)**: 0.0090 / 0.0136 / 0.0258
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.050; BH q 0.162
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `018ac509002bcd35d429b9edcd7a9217f0ecb138f1e00b8cc5d0e9c7e2569ca5`

### LP02 — PDH approached from below: probability the session closes beyond the level versus placebo levels

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.19530258549922513 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: probability the session closes beyond the level versus placebo levels: the mean of probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "CLOSE_BEYOND"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 923 / 336 / 573
- **Effects (discovery / confirmation / holdout)**: 0.0047 / 0.0247 / 0.0122
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.195; BH q 0.454
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `23a644391681c616bf3b8d7e4864d8846e2d1b5c10630473c996fd6d54496f76`

### LP03 — PDH approached from below: rejection rate on the first touch versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.03404645968526461; holdout_direction: holdout effect -0.04736034761832604; holdout_bonferroni: holdout p=0.9097314601732226 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.969 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: rejection rate on the first touch versus placebo levels: the mean of rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "REJECT_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 358 / 121 / 218
- **Effects (discovery / confirmation / holdout)**: -0.0489 / 0.0340 / 0.0474
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.910; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `92f70864b9ecf93b3064ddbc8ec5b4d33503c8fad961132984f944041f9f2689`

### LP04 — PDH approached from below: sweep rate on the first touch versus placebo levels

- **Status**: REJECTED (holdout_direction: holdout effect -0.032499178956079414; holdout_bonferroni: holdout p=0.8730289230087933 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.691 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: sweep rate on the first touch versus placebo levels: the mean of sweep rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: sweep rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: sweep rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "SWEEP_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 358 / 121 / 218
- **Effects (discovery / confirmation / holdout)**: -0.0471 / -0.0604 / 0.0325
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.873; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `eca5841220265f56ca85bf30dc6c5eea08b343cfadc2515dd7e20bc7cd428876`

### LP05 — PDH approached from below: acceptance rate after a breakout versus placebo levels

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.008781304576934856 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: acceptance rate after a breakout versus placebo levels: the mean of acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "ACCEPT"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 310 / 101 / 184
- **Effects (discovery / confirmation / holdout)**: 0.0710 / 0.0037 / 0.0701
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.009; BH q 0.038
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `3767c97b878cf20e6aa856fc88d7fe5a1c1a557e7113f2605b49dba1544a5168`

### LP06 — PDH approached from below: failure rate after a breakout versus placebo levels

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.03916526125014558; holdout_bonferroni: holdout p=0.007404854135849657 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: failure rate after a breakout versus placebo levels: the mean of failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "FAIL"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 310 / 101 / 184
- **Effects (discovery / confirmation / holdout)**: -0.1058 / 0.0392 / -0.0927
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.007; BH q 0.033
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b0781b1af1a97ff2a4adc9699f262987dceee928f121f2a81e87854abeb740f0`

### LP07 — PDH approached from below: hold rate of retests after acceptance versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=48 < 100 (PROVISIONAL minimum); holdout n=92 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: hold rate of retests after acceptance versus placebo levels: the mean of hold rate of retests after acceptance minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: hold rate of retests after acceptance minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: hold rate of retests after acceptance minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "RETEST_HOLD"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 160 / 48 / 92
- **Effects (discovery / confirmation / holdout)**: 0.0451 / -0.0622 / -0.0690
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.911; BH q 1.000
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `43335b96c21e799747a11fb471645334b5d5747c0ebeb84fd69425d3a011442e`

### LP08 — PDH approached from below: reclaim rate after a failed breakout versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=50 < 100 (PROVISIONAL minimum); holdout n=68 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: reclaim rate after a failed breakout versus placebo levels: the mean of reclaim rate after a failed breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reclaim rate after a failed breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: reclaim rate after a failed breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "RECLAIM"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 112 / 50 / 68
- **Effects (discovery / confirmation / holdout)**: -0.0296 / 0.0409 / -0.0436
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.237; BH q 0.526
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `14660c0775da9c4efe40e8ef817cc51ed624adcd2e73dc6ca85361a4d29cc00c`

### LP09 — PDL approached from above: probability the level is reached versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.019461281215789; holdout_direction: holdout effect -0.021293522731087238; holdout_bonferroni: holdout p=0.9191319675000739 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -4.470 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: probability the level is reached versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,191 / 469 / 691
- **Effects (discovery / confirmation / holdout)**: 0.0048 / -0.0195 / -0.0213
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.919; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `8c34e5c4676ddbf28a5a2868c39327c07ef05a438d6fa5cb1727c151d95017ac`

### LP10 — PDL approached from above: probability the session closes beyond the level versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.01722560734783457; holdout_direction: holdout effect -0.013117431988421772; holdout_bonferroni: holdout p=0.8367571371453488 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -1.294 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: probability the session closes beyond the level versus placebo levels: the mean of probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "CLOSE_BEYOND"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,191 / 469 / 691
- **Effects (discovery / confirmation / holdout)**: 0.0101 / -0.0172 / -0.0131
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.837; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `1d5895e9e25df1063acbe403c2b2638115a33edfb747588dee97423901edbef1`

### LP11 — PDL approached from above: rejection rate on the first touch versus placebo levels

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.03224890578134088 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: rejection rate on the first touch versus placebo levels: the mean of rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "REJECT_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 490 / 160 / 259
- **Effects (discovery / confirmation / holdout)**: -0.0268 / -0.0690 / -0.0539
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.032; BH q 0.119
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a3c1445c76272a9c277d67e4af07326fd6103923333a1865b38507dc8be54906`

### LP12 — PDL approached from above: sweep rate on the first touch versus placebo levels

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.11593805810969741 vs alpha/m=0.000347 (m=144); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: sweep rate on the first touch versus placebo levels: the mean of sweep rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: sweep rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: sweep rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "SWEEP_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 490 / 160 / 259
- **Effects (discovery / confirmation / holdout)**: -0.0024 / -0.0252 / -0.0274
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.116; BH q 0.334
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b0931bf80c77941bf658a12a6d68f2f32ce69e717402229f86f5d56015ace390`

### LP13 — PDL approached from above: acceptance rate after a breakout versus placebo levels

- **Status**: REJECTED (holdout_direction: holdout effect -0.03165625795086775; holdout_bonferroni: holdout p=0.8588653028131681 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -2.353 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: acceptance rate after a breakout versus placebo levels: the mean of acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "ACCEPT"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 439 / 147 / 229
- **Effects (discovery / confirmation / holdout)**: -0.0135 / -0.0077 / 0.0317
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.859; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `43c9f0f732b23138dd49117f40fb240ce61b1bde856073f1f070920ebed107c4`

### LP14 — PDL approached from above: failure rate after a breakout versus placebo levels

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.051924487040303294; holdout_bonferroni: holdout p=0.4268686131672949 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.277 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: failure rate after a breakout versus placebo levels: the mean of failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "FAIL"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 439 / 147 / 229
- **Effects (discovery / confirmation / holdout)**: -0.0213 / 0.0519 / -0.0059
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.427; BH q 0.741
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `50024eb6ae911c893aac17bcf02547f4402d51ee36ccd486863cbeb93f541092`

### LP15 — PDL approached from above: hold rate of retests after acceptance versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=72 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: hold rate of retests after acceptance versus placebo levels: the mean of hold rate of retests after acceptance minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: hold rate of retests after acceptance minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: hold rate of retests after acceptance minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "RETEST_HOLD"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 169 / 72 / 109
- **Effects (discovery / confirmation / holdout)**: -0.0795 / 0.0108 / -0.1032
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.012; BH q 0.051
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a99e2d084f1213d7c3298b49284bfc77474e20876411b645ecea944732f6b346`

### LP16 — PDL approached from above: reclaim rate after a failed breakout versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=82 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: reclaim rate after a failed breakout versus placebo levels: the mean of reclaim rate after a failed breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reclaim rate after a failed breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: reclaim rate after a failed breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "RECLAIM"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 210 / 82 / 113
- **Effects (discovery / confirmation / holdout)**: -0.0305 / -0.0994 / -0.0224
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.296; BH q 0.615
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `8189cfab15400ccfcd5899bb33e342d0ccd50dd98a3f058859ae4f0f6487b2a1`

### LP17 — previous-range midpoint (either side): probability the level is reached versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.008167287358691166; holdout_direction: holdout effect -0.03879409069527105; holdout_bonferroni: holdout p=0.9931654043339111 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -4.263 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): probability the level is reached versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,302 / 521 / 786
- **Effects (discovery / confirmation / holdout)**: -0.0091 / 0.0082 / 0.0388
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.993; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `294ac6bf9dd09749cea3e94c589d6d80d60921f28222c0120b157420799b5f76`

### LP18 — previous-range midpoint (either side): rejection rate on the first touch versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.023077964474221745; holdout_direction: holdout effect -0.03571126511007029; holdout_bonferroni: holdout p=0.9578395005553518 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -1.306 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): rejection rate on the first touch versus placebo levels: the mean of rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "REJECT_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 689 / 262 / 430
- **Effects (discovery / confirmation / holdout)**: -0.0273 / 0.0231 / 0.0357
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.958; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `57847c5dda50ff9da071fa5ff86ac11c0712a2f448b0692c7a99efdcdd0ad7cb`

### LP19 — previous-range midpoint (either side): acceptance rate after a breakout versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.036141710668534104; holdout_direction: holdout effect -0.005394865413415688; holdout_bonferroni: holdout p=0.5842448359891289 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.284 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): acceptance rate after a breakout versus placebo levels: the mean of acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "ACCEPT"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 589 / 224 / 362
- **Effects (discovery / confirmation / holdout)**: -0.0190 / 0.0361 / 0.0054
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.584; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7eff44a46a887ddc491d876fac9c3e6fedba32256cd08b180e9f3cddeef1b5e6`

### LP20 — previous-range midpoint (either side): failure rate after a breakout versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.04939439645361286; holdout_bonferroni: holdout p=0.3259569631373578 vs alpha/m=0.000347 (m=144); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): failure rate after a breakout versus placebo levels: the mean of failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "FAIL"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 589 / 224 / 362
- **Effects (discovery / confirmation / holdout)**: 0.0164 / -0.0494 / 0.0123
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.326; BH q 0.634
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `997aec871face187471ff729e2ad69e2dc6d770573d1d5e614c024cfd0afb32f`

### LP21 — previous-range midpoint (either side): number of close-crossings versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.008391020751825896; holdout_direction: holdout effect -0.15810878821744356; holdout_bonferroni: holdout p=0.9224824194860693 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -2.088 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): number of close-crossings versus placebo levels: the mean of number of close-crossings minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: number of close-crossings minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: number of close-crossings minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "CROSS_COUNT"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,302 / 521 / 786
- **Effects (discovery / confirmation / holdout)**: -0.0757 / 0.0084 / 0.1581
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.922; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `fc72f7a6a1420d762cc6407af2ba02e610c4a9c060c83ae957de0055545c3303`

### LP22 — previous-range midpoint (either side): fraction of bars closing beyond the level versus placebo levels

- **Status**: REJECTED (holdout_direction: holdout effect -0.0003893559969898111; holdout_bonferroni: holdout p=0.5152500939882222 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.025 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; parameter_sensitivity: 1/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): fraction of bars closing beyond the level versus placebo levels: the mean of fraction of bars closing beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: fraction of bars closing beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: fraction of bars closing beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "TIME_BEYOND"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,302 / 521 / 786
- **Effects (discovery / confirmation / holdout)**: -0.0158 / -0.0144 / 0.0004
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.515; BH q 0.843
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `496b9cc97ae5bab913245c855bc3109c91e0aa982d5b39b7cc73fbbe5530d2d8`

### LP23 — PDH approached from above (open above PDH): probability the level is reached versus placebo levels

- **Status**: REJECTED (holdout_direction: holdout effect -0.025177584400459054; holdout_bonferroni: holdout p=0.8394015034766191 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -7.482 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from above (open above PDH): probability the level is reached versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 370 / 183 / 210
- **Effects (discovery / confirmation / holdout)**: -0.0034 / -0.0527 / 0.0252
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.839; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d2896b095f03372ee6c05466d41cc024cbe9dc05601bfde4ddfbdad2ec81a6a2`

### LP24 — PDH approached from above (open above PDH): rejection rate on the first touch versus placebo levels

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.012153911419865888 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from above (open above PDH): rejection rate on the first touch versus placebo levels: the mean of rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "quantity": "REJECT_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 271 / 117 / 151
- **Effects (discovery / confirmation / holdout)**: 0.0031 / 0.0518 / 0.1032
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.012; BH q 0.051
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `3cecf17a3bfbf9c82bbe73992c4de0b87544740aeb57f0ef000870c0add6d6dd`

### LP25 — PDH approached from above (open above PDH): failure rate after a breakout versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.07001059892962867; holdout_direction: holdout effect -0.0013265938270801204; holdout_bonferroni: holdout p=0.5140508022556198 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.111 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/10 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from above (open above PDH): failure rate after a breakout versus placebo levels: the mean of failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "quantity": "FAIL"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 242 / 106 / 134
- **Effects (discovery / confirmation / holdout)**: -0.0120 / 0.0700 / 0.0013
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.514; BH q 0.843
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `afceaac2e9e747b34406369fc07ab957dad5734edfa799c197653d7497d8c35a`

### LP26 — PDL approached from below (open below PDL): probability the level is reached versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=62 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from below (open below PDL): probability the level is reached versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 142 / 62 / 101
- **Effects (discovery / confirmation / holdout)**: 0.0485 / 0.1744 / 0.1733
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 9.97e-06; BH q 5.13e-05
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `5d46686c7230251242f46d4e3f96401ab681fdee52290879f2bc89ee7e9d9fc1`

### LP27 — PDL approached from below (open below PDL): rejection rate on the first touch versus placebo levels

- **Status**: INSUFFICIENT_DATA (discovery n=78 < 100 (PROVISIONAL minimum); confirmation n=39 < 100 (PROVISIONAL minimum); holdout n=75 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from below (open below PDL): rejection rate on the first touch versus placebo levels: the mean of rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "quantity": "REJECT_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 78 / 39 / 75
- **Effects (discovery / confirmation / holdout)**: -0.0103 / 0.1295 / -0.0043
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.464; BH q 0.787
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `0fec41c046d058f5b2b34a96d9646c5c176eadf3c7daa888b569123c9eca52b8`

### LP28 — PDL approached from below (open below PDL): failure rate after a breakout versus placebo levels

- **Status**: INSUFFICIENT_DATA (discovery n=67 < 100 (PROVISIONAL minimum); confirmation n=34 < 100 (PROVISIONAL minimum); holdout n=70 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from below (open below PDL): failure rate after a breakout versus placebo levels: the mean of failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: failure rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "quantity": "FAIL"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 67 / 34 / 70
- **Effects (discovery / confirmation / holdout)**: 0.1366 / 0.0358 / -0.0142
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.578; BH q 0.881
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b3403cf4cfd5f85a315fac7643508ea9ea60f8b59320b2fb179d16430fe70ac8`

### LS01 — PDH versus PDL symmetry: placebo-adjusted probability the level is reached

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.040083905253761445 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does PDL behave differently from PDH?
- **Statement**: PDH versus PDL symmetry: placebo-adjusted probability the level is reached: level is PDH (1) or PDL (0) predicts placebo-adjusted probability the level is reached with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted probability the level is reached. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: level is PDH (1) or PDL (0), placebo-adjusted probability the level is reached
- **Parameters**: `{"pdh_approach": "PDH_FROM_BELOW", "pdl_approach": "PDL_FROM_ABOVE", "quantity": "REACH"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,114 / 805 / 1,264
- **Effects (discovery / confirmation / holdout)**: 0.0042 / 0.0330 / 0.0471
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.040; BH q 0.138
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `363891ee8d8287835573befc255ade41ad670124467e53c09325b0bd53973e71`

### LS02 — PDH versus PDL symmetry: placebo-adjusted rejection rate on the first touch

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.10309534627824864; holdout_direction: holdout effect -0.10129965397870773; holdout_bonferroni: holdout p=0.984506159041509 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -4.597 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does PDL behave differently from PDH?
- **Statement**: PDH versus PDL symmetry: placebo-adjusted rejection rate on the first touch: level is PDH (1) or PDL (0) predicts placebo-adjusted rejection rate on the first touch with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted rejection rate on the first touch. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: level is PDH (1) or PDL (0), placebo-adjusted rejection rate on the first touch
- **Parameters**: `{"pdh_approach": "PDH_FROM_BELOW", "pdl_approach": "PDL_FROM_ABOVE", "quantity": "REJECT_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 848 / 281 / 477
- **Effects (discovery / confirmation / holdout)**: -0.0220 / 0.1031 / 0.1013
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.985; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ddd20824c3eed7f769bac2722056b51c4d081ead8f57744fb68eeb3d429356e3`

### LS03 — PDH versus PDL symmetry: placebo-adjusted sweep rate on the first touch

- **Status**: REJECTED (holdout_direction: holdout effect -0.05992795503260466; holdout_bonferroni: holdout p=0.9547395348875662 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -1.342 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does PDL behave differently from PDH?
- **Statement**: PDH versus PDL symmetry: placebo-adjusted sweep rate on the first touch: level is PDH (1) or PDL (0) predicts placebo-adjusted sweep rate on the first touch with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted sweep rate on the first touch. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: level is PDH (1) or PDL (0), placebo-adjusted sweep rate on the first touch
- **Parameters**: `{"pdh_approach": "PDH_FROM_BELOW", "pdl_approach": "PDL_FROM_ABOVE", "quantity": "SWEEP_FIRST"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 848 / 281 / 477
- **Effects (discovery / confirmation / holdout)**: -0.0447 / -0.0353 / 0.0599
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.955; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a8f70b17257d2006cba89ecbde41185d2aa3dec88ba8113f77fa0bc8971e1f42`

### LS04 — PDH versus PDL symmetry: placebo-adjusted acceptance rate after a breakout

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.19001487670256434 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.455 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does PDL behave differently from PDH?
- **Statement**: PDH versus PDL symmetry: placebo-adjusted acceptance rate after a breakout: level is PDH (1) or PDL (0) predicts placebo-adjusted acceptance rate after a breakout with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted acceptance rate after a breakout. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: level is PDH (1) or PDL (0), placebo-adjusted acceptance rate after a breakout
- **Parameters**: `{"pdh_approach": "PDH_FROM_BELOW", "pdl_approach": "PDL_FROM_ABOVE", "quantity": "ACCEPT"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 749 / 248 / 413
- **Effects (discovery / confirmation / holdout)**: 0.0845 / 0.0114 / 0.0384
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.190; BH q 0.449
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f4a6767de44266c2c24bb3f6a26e155bb863858d26bb975413d7bc0244df7146`

### LS05 — PDH versus PDL symmetry: placebo-adjusted failure rate after a breakout

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.03717347318306273 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does PDL behave differently from PDH?
- **Statement**: PDH versus PDL symmetry: placebo-adjusted failure rate after a breakout: level is PDH (1) or PDL (0) predicts placebo-adjusted failure rate after a breakout with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: level is PDH (1) or PDL (0); outcome: placebo-adjusted failure rate after a breakout. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: level is PDH (1) or PDL (0), placebo-adjusted failure rate after a breakout
- **Parameters**: `{"pdh_approach": "PDH_FROM_BELOW", "pdl_approach": "PDL_FROM_ABOVE", "quantity": "FAIL"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 749 / 248 / 413
- **Effects (discovery / confirmation / holdout)**: -0.0844 / -0.0128 / -0.0868
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.037; BH q 0.134
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `714e8d81a145a0e0b1da22da5f8f10a80a86a590d36003c185a8dd48624d8cbc`

### LT01 — PDH approached from below: does rejection change with repeated touches beyond placebo levels' own touch-number pattern?

- **Status**: REJECTED (holdout_direction: holdout effect -0.04183984177994303; holdout_bonferroni: holdout p=0.8048830144781958 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -1.208 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDH approached from below: does rejection change with repeated touches beyond placebo levels' own touch-number pattern?: touch number (1, 2, 3+) predicts rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: touch number (1, 2, 3+); outcome: rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: touch number (1, 2, 3+), rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "quantity": "REJECT_BY_TOUCH", "x": "TOUCH_NUMBER"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 501 / 177 / 322
- **Effects (discovery / confirmation / holdout)**: 0.0346 / 0.0493 / -0.0418
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.805; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `3ec3dac00420255fe78ad57cb98ab94ba05c158c7dd6e1963b142a6a06670412`

### LT02 — PDL approached from above: does rejection change with repeated touches beyond placebo levels' own touch-number pattern?

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.330163344365882 vs alpha/m=0.000347 (m=144); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: PDL approached from above: does rejection change with repeated touches beyond placebo levels' own touch-number pattern?: touch number (1, 2, 3+) predicts rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: touch number (1, 2, 3+); outcome: rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: touch number (1, 2, 3+), rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "quantity": "REJECT_BY_TOUCH", "x": "TOUCH_NUMBER"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 741 / 245 / 419
- **Effects (discovery / confirmation / holdout)**: 0.0253 / 0.0188 / 0.0163
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.330; BH q 0.634
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7c3daf7eb5322911ef69748d5049bd01970da488c207a0526bfa397e55595ba0`

### LT03 — previous-range midpoint (either side): does rejection change with repeated touches beyond placebo levels' own touch-number pattern?

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.054652041655000407; holdout_direction: holdout effect -0.014427326294308287; holdout_bonferroni: holdout p=0.701990960719493 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.493 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: previous-range midpoint (either side): does rejection change with repeated touches beyond placebo levels' own touch-number pattern?: touch number (1, 2, 3+) predicts rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: touch number (1, 2, 3+); outcome: rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: touch number (1, 2, 3+), rejection rate by touch number minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "REJECT_BY_TOUCH", "x": "TOUCH_NUMBER"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,038 / 392 / 678
- **Effects (discovery / confirmation / holdout)**: 0.0292 / -0.0547 / -0.0144
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.702; BH q 0.972
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e5de63c8ab1f8570f6e942aa6eb3b264655b99affe9ee8c3dde86b6a7e0bdde6`

## Domain M: Level context: opening position, range class, interactions and sequences

### AUTO-S8-01 — PDH from above or PDL from below: first breakout close (close beyond by >= 0.25u) within context 'prev_range_NARROW'

- **Status**: REJECTED (holdout_direction: holdout effect -0.0002772383377566998; holdout_bonferroni: holdout p=0.5041417083831448 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.003 vs minimum 0.5; parameter_sensitivity: 2/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: AUTONOMOUS_DISCOVERY / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: S8 interaction scan (135 level-event x context cells, discovery only): oriented mean +0.0881% (z=3.59, n=63) versus the event alone +0.0081% (n=292).
- **Statement**: After: PDH from above or PDL from below: first breakout close (close beyond by >= 0.25u) within context 'prev_range_NARROW'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "PDX_OUTSIDE", "context": "prev_range_NARROW", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 63 / 35 / 54
- **Effects (discovery / confirmation / holdout)**: 0.0883 / 0.0459 / -0.0003
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.504; BH q 0.843
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `add9c59ca99e97ee429e3c760ee8075f10959e1e02cb75ca793512348812df24`

### MI01 — PDH from below or PDL from above: rejection on the first touch (close back on the opening side) within context 'prev_range_NARROW'

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.03143597399666113; holdout_direction: holdout effect -0.006942120783995439; holdout_bonferroni: holdout p=0.5996230292879154 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.160 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/8 calendar years hold the direction; parameter_sensitivity: 1/5 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 brief: interactions of levels with context (pre-specified before data use).
- **Statement**: After: PDH from below or PDL from above: rejection on the first touch (close back on the opening side) within context 'prev_range_NARROW'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "PDX_INSIDE", "context": "prev_range_NARROW", "event": "REJECTION_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 74 / 30 / 74
- **Effects (discovery / confirmation / holdout)**: 0.0433 / -0.0314 / -0.0069
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.600; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `3c125317ff65e11c3fbc9b7e2cd23f79c6ea6f3e4dbb4eff47a64995b6d2d7af`

### MI02 — PDH from below or PDL from above: first breakout close (close beyond by >= 0.25u) within context 'or30_broken_same_dir'

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.34193972101323516 vs alpha/m=0.000347 (m=144); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 brief: interactions of levels with context (pre-specified before data use).
- **Statement**: After: PDH from below or PDL from above: first breakout close (close beyond by >= 0.25u) within context 'or30_broken_same_dir'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "PDX_INSIDE", "context": "or30_broken_same_dir", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 362 / 138 / 217
- **Effects (discovery / confirmation / holdout)**: 0.0108 / 0.0288 / 0.0077
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.342; BH q 0.646
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `bcf1430cc77046af3d85b73cbc6133a8c5b17517e29335e1e74f8cc06515947e`

### MI03 — PDH from below or PDL from above: failed breakout (close back within 6 bars) within context 'vol_regime_HIGH'

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.38039582128067195 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 brief: interactions of levels with context (pre-specified before data use).
- **Statement**: After: PDH from below or PDL from above: failed breakout (close back within 6 bars) within context 'vol_regime_HIGH'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "PDX_INSIDE", "context": "vol_regime_HIGH", "event": "FAILED_BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: AGAINST the condition (reversal/fade) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 70 / 20 / 43
- **Effects (discovery / confirmation / holdout)**: 0.0395 / 0.0626 / 0.0377
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.380; BH q 0.676
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `2295d7ab00c853430107d242015fd22bf38acb37a4021fe31c13688c80048e98`

### MI04 — PDH from below or PDL from above: sweep on the first touch (wick beyond by >= 0.25u, close back) within context 'after_opposite_level_visit'

- **Status**: INSUFFICIENT_DATA (discovery n=21 < 30 (PROVISIONAL minimum); confirmation n=8 < 20 (PROVISIONAL minimum); holdout n=10 < 20 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 brief: interactions of levels with context (pre-specified before data use).
- **Statement**: After: PDH from below or PDL from above: sweep on the first touch (wick beyond by >= 0.25u, close back) within context 'after_opposite_level_visit'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "PDX_INSIDE", "context": "after_opposite_level_visit", "event": "SWEEP_FIRST", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 21 / 8 / 10
- **Effects (discovery / confirmation / holdout)**: 0.0106 / -0.1075 / -0.0280
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.629; BH q 0.897
- **Checks**: 
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `bd0a73e94dc7bc5d8155071f494324d4f04813f601bb1b0cc5a2983493c45834`

### MI05 — previous-range midpoint (either side): first breakout close (close beyond by >= 0.25u) within context 'after_1330'

- **Status**: REJECTED (holdout_direction: holdout effect -0.00993364719272638; holdout_bonferroni: holdout p=0.9793052673339844 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.100 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 brief: interactions of levels with context (pre-specified before data use).
- **Statement**: After: previous-range midpoint (either side): first breakout close (close beyond by >= 0.25u) within context 'after_1330'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "MID", "context": "after_1330", "event": "BREAKOUT", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 55 / 24 / 20
- **Effects (discovery / confirmation / holdout)**: 0.0990 / 0.1042 / -0.0099
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.979; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `d57cd10bfe06b6ded1feeb450136b413329329daad041198f567b1844e3525be`

### MI06 — PDH from below or PDL from above: acceptance (breakout + 2 more closes beyond) within context 'fast_approach'

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.35925441827748283 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4 brief: interactions of levels with context (pre-specified before data use).
- **Statement**: After: PDH from below or PDL from above: acceptance (breakout + 2 more closes beyond) within context 'fast_approach'. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"approach": "PDX_INSIDE", "context": "fast_approach", "event": "ACCEPTANCE", "horizon": 12}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 195 / 66 / 123
- **Effects (discovery / confirmation / holdout)**: 0.0497 / 0.0462 / 0.0395
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.359; BH q 0.663
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS; direction_symmetry PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `23584f5db721fcf4661025d331353acf8d139633e7e29e4c1af6476ef7de0303`

### MO01 — OPEN_ABOVE_PDH: probability the session closes beyond the level for PDH versus placebo levels

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.2987443699682827 vs alpha/m=0.000347 (m=144); subperiod_years: 6/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_ABOVE_PDH: probability the session closes beyond the level for PDH versus placebo levels: the mean of probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_ABOVE", "open_class": "OPEN_ABOVE_PDH", "quantity": "CLOSE_BEYOND"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 370 / 183 / 210
- **Effects (discovery / confirmation / holdout)**: -0.0052 / -0.0229 / -0.0189
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.299; BH q 0.615
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ceeae843eff3b7711de9d2d948ab42ff93cf2e6f39e3b919f8a6a53e268a5a60`

### MO02 — OPEN_ABOVE_PDH: probability the level is reached for MID versus placebo levels

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.15590041914288902 vs alpha/m=0.000347 (m=144); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_ABOVE_PDH: probability the level is reached for MID versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "open_class": "OPEN_ABOVE_PDH", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 381 / 190 / 215
- **Effects (discovery / confirmation / holdout)**: -0.0183 / -0.0183 / -0.0296
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.156; BH q 0.395
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7f9709537b8e50c46eb064ec8f16cff8de8f9a5e9acb871b1f1967179cbeb884`

### MO03 — OPEN_BELOW_PDL: probability the session closes beyond the level for PDL versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=62 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BELOW_PDL: probability the session closes beyond the level for PDL versus placebo levels: the mean of probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the session closes beyond the level minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_BELOW", "open_class": "OPEN_BELOW_PDL", "quantity": "CLOSE_BEYOND"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 142 / 62 / 101
- **Effects (discovery / confirmation / holdout)**: 0.0500 / 0.0312 / 0.0823
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.050; BH q 0.162
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `b3ad15d5c78a218e41a26dac2d1f270e1b32214ae114de1e5543c0907a3d567e`

### MO04 — OPEN_BELOW_PDL: probability the level is reached for MID versus placebo levels

- **Status**: INSUFFICIENT_DATA (confirmation n=64 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BELOW_PDL: probability the level is reached for MID versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "open_class": "OPEN_BELOW_PDL", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 145 / 64 / 107
- **Effects (discovery / confirmation / holdout)**: 0.0846 / 0.0331 / 0.1588
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.000211; BH q 0.001
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `8cfcac844a6163c4fd3b10e24acbf46f1b41775064596c306a711b37200b958a`

### MO05 — OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDH versus placebo levels

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.04034966668450904 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDH versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "open_class": "OPEN_BETWEEN_PDH_AND_MID", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 394 / 132 / 244
- **Effects (discovery / confirmation / holdout)**: 0.0424 / 0.0474 / 0.0471
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.040; BH q 0.138
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `834e08147e2bc89fa3da9601493e06938139e3279915e720c5f623a0a2a0b1bf`

### MO06 — OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for MID versus placebo levels

- **Status**: REJECTED (holdout_direction: holdout effect -0.0037863333169860665; holdout_bonferroni: holdout p=0.5576350103301803 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.230 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for MID versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "open_class": "OPEN_BETWEEN_PDH_AND_MID", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 403 / 134 / 248
- **Effects (discovery / confirmation / holdout)**: -0.0165 / -0.0254 / 0.0038
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.558; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ed0772e96453d8331835b8372e32a24c2d451532c7fb34d962bf3effffabe798`

### MO07 — OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDL versus placebo levels

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.31409062099659335 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BETWEEN_PDH_AND_MID: probability the level is reached for PDL versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "open_class": "OPEN_BETWEEN_PDH_AND_MID", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 416 / 139 / 256
- **Effects (discovery / confirmation / holdout)**: -0.0260 / -0.0537 / -0.0137
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.314; BH q 0.634
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `73a8c4ad1e665bba7e611801353eb6def6c0fe1b31deafaf79d8a23c1a5eb4ac`

### MO08 — OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for PDL versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0021499701882790063; holdout_direction: holdout effect -0.025596808510496883; holdout_bonferroni: holdout p=0.8245030348527763 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.556 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for PDL versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDL_FROM_ABOVE", "open_class": "OPEN_BETWEEN_MID_AND_PDL", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 353 / 125 / 205
- **Effects (discovery / confirmation / holdout)**: 0.0461 / -0.0021 / -0.0256
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.825; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `628fad3ae6c2e4052c48d13743e1358fe12ffc7aecd07218dd639f400c0e682a`

### MO09 — OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for MID versus placebo levels

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.02908631586871428; holdout_direction: holdout effect -0.09257977194549427; holdout_bonferroni: holdout p=0.999526891076527 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -2.639 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for MID versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "open_class": "OPEN_BETWEEN_MID_AND_PDL", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 346 / 119 / 206
- **Effects (discovery / confirmation / holdout)**: -0.0351 / 0.0291 / 0.0926
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 1.000; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `389e41d7bad170fcda139c27af30446471136fd24c5c74d73ce5b35eb88362a9`

### MO10 — OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for PDH versus placebo levels

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.4403517823386425 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.101 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: OPEN_BETWEEN_MID_AND_PDL: probability the level is reached for PDH versus placebo levels: the mean of probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDH_FROM_BELOW", "open_class": "OPEN_BETWEEN_MID_AND_PDL", "quantity": "REACH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 358 / 127 / 209
- **Effects (discovery / confirmation / holdout)**: -0.0355 / -0.0120 / -0.0036
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.440; BH q 0.755
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `068994f1d6320646d2ead7d026c675b87b3a2704dbde2133ae57bfb8a6cd94e2`

### MO11 — OPEN_ABOVE_PDH: session open-to-close return

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.019478515162494638 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the opening position change the day?
- **Statement**: OPEN_ABOVE_PDH: session open-to-close return: the mean of session open-to-close return % differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: session open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: session open-to-close return %
- **Parameters**: `{"open_class": "OPEN_ABOVE_PDH"}`; sensitivity variants: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 381 / 190 / 215
- **Effects (discovery / confirmation / holdout)**: -0.1173 / -0.0929 / -0.0687
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.019; BH q 0.078
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7e3caa6bb94832255de0268d86dd6d8886f593cfa3f410a6dc175c40f32bf5b0`

### MO12 — OPEN_BETWEEN_PDH_AND_MID: session open-to-close return

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.08861941155458247 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.443 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the opening position change the day?
- **Statement**: OPEN_BETWEEN_PDH_AND_MID: session open-to-close return: the mean of session open-to-close return % differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: session open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: session open-to-close return %
- **Parameters**: `{"open_class": "OPEN_BETWEEN_PDH_AND_MID"}`; sensitivity variants: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 416 / 139 / 256
- **Effects (discovery / confirmation / holdout)**: -0.1156 / -0.0252 / -0.0512
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.089; BH q 0.268
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c8c69cfc9e9ac52eddc55c3155cf2609ab8b2c1e1f88c424d71bc3b2ffca6d10`

### MO13 — OPEN_BETWEEN_MID_AND_PDL: session open-to-close return

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.15635817465827548 vs alpha/m=0.000347 (m=144); subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the opening position change the day?
- **Statement**: OPEN_BETWEEN_MID_AND_PDL: session open-to-close return: the mean of session open-to-close return % differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: session open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: session open-to-close return %
- **Parameters**: `{"open_class": "OPEN_BETWEEN_MID_AND_PDL"}`; sensitivity variants: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 358 / 127 / 209
- **Effects (discovery / confirmation / holdout)**: -0.0742 / -0.0832 / -0.0397
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.156; BH q 0.395
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `5fc330b4978fabfca6a5dd56800ece3e087ec7d139fb980637964f743fb9e1c9`

### MO14 — OPEN_BELOW_PDL: session open-to-close return

- **Status**: INSUFFICIENT_DATA (confirmation n=64 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the opening position change the day?
- **Statement**: OPEN_BELOW_PDL: session open-to-close return: the mean of session open-to-close return % differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: session open-to-close return %. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: session open-to-close return %
- **Parameters**: `{"open_class": "OPEN_BELOW_PDL"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 145 / 64 / 107
- **Effects (discovery / confirmation / holdout)**: 0.0250 / -0.0366 / 0.0995
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.089; BH q 0.268
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `f046bc3b6485abc68e1c5ab9273c02a2841396e60da171dbf23550c47d190259`

### MR01 — Previous-range rank predicts today's range relative to the 20-session mean

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.0007254318503113801 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: range-conditioned behaviour.
- **Statement**: Previous-range rank predicts today's range relative to the 20-session mean: previous-range rank (causal) predicts log(today's range / 20-session mean range) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: previous-range rank (causal); outcome: log(today's range / 20-session mean range). Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: previous-range rank (causal), log(today's range / 20-session mean range)
- **Parameters**: `{}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,101 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1496 / 0.3016 / 0.1693
- **Statistical method**: robust slope test, HAC_NEWEY_WEST; holdout p 0.000725; BH q 0.003
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7d3717c55931c1201d5f02e70e8507590d1af8e6fd2fce71b30729bfc9e668e9`

### MR02 — Previous-range rank changes the placebo-adjusted probability the level is reached at PDH from below or PDL from above

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.08571544275235424; holdout_direction: holdout effect -0.12300910962125053; holdout_bonferroni: holdout p=0.9999297381750898 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -16.326 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 1/10 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: Previous-range rank changes the placebo-adjusted probability the level is reached at PDH from below or PDL from above: previous-range rank predicts probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: previous-range rank; outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: previous-range rank, probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDX_INSIDE", "quantity": "REACH", "x": "PREV_RANGE_RANK"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,732 / 805 / 1,264
- **Effects (discovery / confirmation / holdout)**: 0.0075 / -0.0857 / -0.1230
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 1.000; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `be804bd5e2d1a8f795354f0e655dc89818ff4aad483817ff42b888f77080c584`

### MR03 — Previous-range rank changes the placebo-adjusted rejection rate on the first touch at PDH from below or PDL from above

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.029561713681322162; holdout_bonferroni: holdout p=0.12124979612240394 vs alpha/m=0.000347 (m=144); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/10 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: Previous-range rank changes the placebo-adjusted rejection rate on the first touch at PDH from below or PDL from above: previous-range rank predicts rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: previous-range rank; outcome: rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: previous-range rank, rejection rate on the first touch minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDX_INSIDE", "quantity": "REJECT_FIRST", "x": "PREV_RANGE_RANK"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 688 / 281 / 477
- **Effects (discovery / confirmation / holdout)**: -0.0687 / 0.0296 / -0.1025
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.121; BH q 0.336
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `44802d6a5d8e65243b14350a6af88ad6125e3ed294771f58a434a780143597de`

### MR04 — Previous-range rank changes the placebo-adjusted probability the level is reached at previous-range midpoint (either side)

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.1414139841016641 vs alpha/m=0.000347 (m=144); walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: Previous-range rank changes the placebo-adjusted probability the level is reached at previous-range midpoint (either side): previous-range rank predicts probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: previous-range rank; outcome: probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: previous-range rank, probability the level is reached minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "MID", "quantity": "REACH", "x": "PREV_RANGE_RANK"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,062 / 521 / 786
- **Effects (discovery / confirmation / holdout)**: -0.0698 / -0.0380 / -0.0578
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.141; BH q 0.377
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c5568e158fb9b027befa696b46c0aae4035c57c62c988fe9267efab97324c2ae`

### MR05 — Previous-range rank changes the placebo-adjusted acceptance rate after a breakout at PDH from below or PDL from above

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.16090086970266146; holdout_direction: holdout effect -0.01872253381262669; holdout_bonferroni: holdout p=0.589329534578034 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.825 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/10 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: does the level matter beyond geometry?
- **Statement**: Previous-range rank changes the placebo-adjusted acceptance rate after a breakout at PDH from below or PDL from above: previous-range rank predicts acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero (no relation).
- **Measurement**: Predictor: previous-range rank; outcome: acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: previous-range rank, acceptance rate after a breakout minus the rate shown by placebo levels at the same normalised distance from the open (same side, time-of-day segment and volatility regime), fitted on discovery placebo levels
- **Parameters**: `{"approach": "PDX_INSIDE", "quantity": "ACCEPT", "x": "PREV_RANGE_RANK"}`; sensitivity variants: `[{"tau_break": 0.15}, {"tau_break": 0.5}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 612 / 248 / 413
- **Effects (discovery / confirmation / holdout)**: -0.0227 / 0.1609 / 0.0187
- **Statistical method**: robust slope test, CLUSTER_SESSION; holdout p 0.589; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c334fe3716847f1bfc623efd2449fb079524705fcc1c1b6c0fb11d7a881961c6`

### MS01 — Level sequence PDH then MID: forward return at the MID visit

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.4087769252754922 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.471 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4: level-visit sequences.
- **Statement**: After: Level sequence PDH then MID: forward return at the MID visit. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"horizon": 12, "sequence": "PDH_THEN_MID"}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 158 / 65 / 75
- **Effects (discovery / confirmation / holdout)**: 0.0181 / 0.0306 / 0.0085
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.409; BH q 0.718
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `eb1cc717d3c3cdd6db180f11ac5298c4c23a26afbdffebc3ee629328a1e5ebd8`

### MS02 — Level sequence PDH then MID: probability of then reaching PDL versus a distance- and time-matched baseline

- **Status**: INSUFFICIENT_DATA (confirmation n=77 < 100 (PROVISIONAL minimum); holdout n=84 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: do sequences carry information about the next level?
- **Statement**: Level sequence PDH then MID: probability of then reaching PDL versus a distance- and time-matched baseline: the mean of reached PDL later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reached PDL later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: reached PDL later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars
- **Parameters**: `{"sequence": "PDH_THEN_MID"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 188 / 77 / 84
- **Effects (discovery / confirmation / holdout)**: 0.1417 / 0.1031 / 0.0982
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.027; BH q 0.104
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `a04ed5f6546e1f47f9021b5300d12e8da7b5a3442a09cc8e3f4304dd1324445f`

### MS03 — Level sequence PDL then MID: forward return at the MID visit

- **Status**: REJECTED (holdout_direction: holdout effect -0.09655514380401045; holdout_bonferroni: holdout p=0.9869714257709101 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -28.384 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/10 calendar years hold the direction; parameter_sensitivity: 0/3 parameter variants hold the direction in the holdout)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4: level-visit sequences.
- **Statement**: After: Level sequence PDL then MID: forward return at the MID visit. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"horizon": 12, "sequence": "PDL_THEN_MID"}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 86 / 36 / 52
- **Effects (discovery / confirmation / holdout)**: 0.0034 / 0.0250 / -0.0966
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.987; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `11ead92667dd37b4fd188614468b49f91ea1d6975788310e09d80054f9df666f`

### MS04 — Level sequence PDL then MID: probability of then reaching PDH versus a distance- and time-matched baseline

- **Status**: INSUFFICIENT_DATA (confirmation n=42 < 100 (PROVISIONAL minimum); holdout n=67 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: do sequences carry information about the next level?
- **Statement**: Level sequence PDL then MID: probability of then reaching PDH versus a distance- and time-matched baseline: the mean of reached PDH later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reached PDH later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: reached PDH later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars
- **Parameters**: `{"sequence": "PDL_THEN_MID"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 102 / 42 / 67
- **Effects (discovery / confirmation / holdout)**: 0.0497 / -0.0234 / -0.0344
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.737; BH q 0.998
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `c42716fe4e998a9cec9dea3cebd15ba81175c530144de6001e7884bfefaf663f`

### MS05 — Level sequence MID then PDH: forward return at the PDH visit

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.5475127367702688 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.380 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4: level-visit sequences.
- **Statement**: After: Level sequence MID then PDH: forward return at the PDH visit. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"horizon": 12, "sequence": "MID_THEN_PDH"}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 110 / 38 / 70
- **Effects (discovery / confirmation / holdout)**: 0.0741 / 0.0264 / 0.0282
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.548; BH q 0.881
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `e0a7e86c45d3f93c15aa338dd47538b5a0ebbc9d686effa0024280e6d7a577d6`

### MS06 — Level sequence MID then PDH: probability of then reaching MID versus a distance- and time-matched baseline

- **Status**: INSUFFICIENT_DATA (confirmation n=42 < 100 (PROVISIONAL minimum); holdout n=80 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: do sequences carry information about the next level?
- **Statement**: Level sequence MID then PDH: probability of then reaching MID versus a distance- and time-matched baseline: the mean of reached MID later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reached MID later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: reached MID later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars
- **Parameters**: `{"sequence": "MID_THEN_PDH"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 133 / 42 / 80
- **Effects (discovery / confirmation / holdout)**: -0.0568 / -0.0300 / 0.0106
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.578; BH q 0.881
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d5e74ae2d5368143e09538b67adf87a023f5b7efab156c3eb964b50bcba4f1eb`

### MS07 — Level sequence MID then PDL: forward return at the PDL visit

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.3244253279397628 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.155 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / EVENT / PREDICTIVE_DIRECTION
- **Motivation**: M3.4: level-visit sequences.
- **Statement**: After: Level sequence MID then PDL: forward return at the PDL visit. Over 12 bars from the next bar's open, the forward return has a consistent direction (continuation or reversal, fixed from the discovery period).
- **Null hypothesis**: The forward return after the condition, in the tested direction, has zero mean and zero median (no directional information).
- **Measurement**: Decision at the bar close; entry at the next bar's open; exit 12 bars; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE.
- **Variables**: condition at bar close, forward return
- **Parameters**: `{"horizon": 12, "sequence": "MID_THEN_PDL"}`; sensitivity variants: `[{"horizon": 6}, {"horizon": 24}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: WITH the condition's direction (continuation) (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 126 / 51 / 96
- **Effects (discovery / confirmation / holdout)**: 0.0674 / 0.0451 / 0.0104
- **Statistical method**: event mean (cluster-by-session z) and exact sign test, larger p; holdout p 0.324; BH q 0.634
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Economic verdict**: NET_NEGATIVE_AFTER_COSTS
- **Fingerprint**: `9a07e7e5d50bbe0d77e466a7724cd32f1e5064e070fcb8f4d7fa1e5ef6513fa1`

### MS08 — Level sequence MID then PDL: probability of then reaching MID versus a distance- and time-matched baseline

- **Status**: INSUFFICIENT_DATA (confirmation n=51 < 100 (PROVISIONAL minimum))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4: do sequences carry information about the next level?
- **Statement**: Level sequence MID then PDL: probability of then reaching MID versus a distance- and time-matched baseline: the mean of reached MID later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: reached MID later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: reached MID later (1/0) minus the discovery probability of travelling the same normalised distance in the remaining bars
- **Parameters**: `{"sequence": "MID_THEN_PDL"}`; sensitivity variants: `[{"tau_touch": 0.05}, {"tau_touch": 0.2}, {"norm": "PREV_RANGE"}]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 149 / 51 / 108
- **Effects (discovery / confirmation / holdout)**: -0.0154 / 0.0769 / 0.0756
- **Statistical method**: robust mean test, HAC_NEWEY_WEST; holdout p 0.938; BH q 1.000
- **Checks**: 
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `6bf8f0cf1ec1acf7e4d9de009500ff1a75d8de78289916d023937d72caf7e170`

## Domain V: Volatility forecasting and expansion / contraction

### VC01 — Volatility after range compression (trailing 12-bar range in the discovery bottom decile for its time of day) versus the HAR forecast

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after range compression (trailing 12-bar range in the discovery bottom decile for its time of day) versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "COMPRESSION"}`; sensitivity variants: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 2,836 / 380 / 2,378
- **Effects (discovery / confirmation / holdout)**: -0.0341 / -0.0659 / -0.1721
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `049fa44cb228ca8fc745eab7da0793c0e1ac73737482e899c796eadc749d94ba`

### VC02 — Volatility after a large candle (range >= 2.5 ATR) versus the HAR forecast

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after a large candle (range >= 2.5 ATR) versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "LARGE_CANDLE"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 969 / 357 / 670
- **Effects (discovery / confirmation / holdout)**: 0.1444 / 0.1609 / 0.1434
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `fd89a8517e60d7f60dca4c927eadc5878cb72656ea9e56c5970ef3355f027596`

### VC03 — Volatility after a failed PDH/PDL breakout versus the HAR forecast

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.053745595003391634; holdout_direction: holdout effect -0.06938166820708995; holdout_bonferroni: holdout p=0.9891728678756373 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -7.931 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after a failed PDH/PDL breakout versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "FAILED_BREAKOUT"}`; sensitivity variants: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 278 / 119 / 159
- **Effects (discovery / confirmation / holdout)**: -0.0087 / 0.0537 / 0.0694
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.989; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `836a7f518bee62be11a8d0464cafbe869b4d3dd0e1d6c3d3ab6b0fd763db1854`

### VC04 — Volatility after the first PDH/PDL touch versus the HAR forecast

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after the first PDH/PDL touch versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "LEVEL_FIRST_TOUCH"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 729 / 261 / 429
- **Effects (discovery / confirmation / holdout)**: 0.0132 / 0.0873 / 0.0995
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 2.12e-07; BH q 1.13e-06
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e79bfe0afd76e054db9689b13b13faa5b211aad4446bf7f8897b303da958d8c5`

### VC05 — Volatility after the first midpoint breakout versus the HAR forecast

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.0004988753952948973 vs alpha/m=0.000347 (m=144))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after the first midpoint breakout versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "MID_CROSS"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 521 / 198 / 335
- **Effects (discovery / confirmation / holdout)**: 0.0252 / 0.1047 / 0.0733
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000499; BH q 0.002
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `dd7c99a61e1b720e78b4e6713d59a1e394101c37d8342e061d0fa01c0cc139a0`

### VC06 — Volatility after the first 30-minute opening-range break versus the HAR forecast

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.277429877864927 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.230 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after the first 30-minute opening-range break versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "OR30_BREAK"}`; sensitivity variants: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,269 / 535 / 775
- **Effects (discovery / confirmation / holdout)**: -0.0375 / -0.0421 / -0.0086
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.277; BH q 0.587
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ea0be0e7784434098a3e18098ec2e4612474391b2edfbf07211ff12d59dc3d63`

### VC07 — Volatility after an EXTREME previous-session range versus the HAR forecast

- **Status**: REJECTED (holdout_direction: holdout effect -0.1395212389000056; holdout_bonferroni: holdout p=0.9998898550711703 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -11.431 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/10 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after an EXTREME previous-session range versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "AFTER_EXTREME_SESSION"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,428 / 315 / 945
- **Effects (discovery / confirmation / holdout)**: 0.0122 / 0.0196 / -0.1395
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 1.000; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `d6d6113e750d9ff7e70fbc2f83be2e7f6c1ebcb6233545550649e4113d5e6bc2`

### VC08 — Volatility after a NARROW previous-session range versus the HAR forecast

- **Status**: REJECTED (holdout_direction: holdout effect -0.01880114906014085; holdout_bonferroni: holdout p=0.913738341765131 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.682 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: expansion / contraction beyond the forecast.
- **Statement**: Volatility after a NARROW previous-session range versus the HAR forecast: the mean of realised minus HAR-forecast log range of the next 60 minutes differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: realised minus HAR-forecast log range of the next 60 minutes. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: realised minus HAR-forecast log range of the next 60 minutes
- **Parameters**: `{"condition": "AFTER_NARROW_SESSION"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 4,872 / 2,415 / 4,494
- **Effects (discovery / confirmation / holdout)**: 0.0276 / 0.0227 / -0.0188
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.914; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7d9db1de4d0955dad178eb14dde99613327b7ead6911dc2eb7dba976a5a3c1e8`

### VF01 — HAR forecast beats the SEASONAL baseline for the next 15m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the SEASONAL baseline for the next 15m range: the mean of squared log-error of SEASONAL minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of HAR
- **Parameters**: `{"baseline": "SEASONAL", "model": "HAR", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,016 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.1519 / 0.1244 / 0.1259
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `38db9f6cd4db0a1ab12d4d0415a11145365de52ebfcea0aad96bfd9a508ac791`

### VF02 — HAR forecast beats the PERSIST baseline for the next 15m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the PERSIST baseline for the next 15m range: the mean of squared log-error of PERSIST minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of HAR
- **Parameters**: `{"baseline": "PERSIST", "model": "HAR", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,016 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.1550 / 0.0886 / 0.0950
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `2e61090dbbc716e56187ffea3fdfee10ff1d18978af34415e6905c173f64db2b`

### VF03 — ATR forecast beats the SEASONAL baseline for the next 15m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the SEASONAL baseline for the next 15m range: the mean of squared log-error of SEASONAL minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of ATR
- **Parameters**: `{"baseline": "SEASONAL", "model": "ATR", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,492 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.1405 / 0.1191 / 0.1267
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `083e5ed0ada809ba2f6292482002140d3a6f27d4a9c6b8795850f435b5e1224e`

### VF04 — ATR forecast beats the PERSIST baseline for the next 15m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the PERSIST baseline for the next 15m range: the mean of squared log-error of PERSIST minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of ATR
- **Parameters**: `{"baseline": "PERSIST", "model": "ATR", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,492 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.1440 / 0.0834 / 0.0958
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `9699643e1bde4ebfd1a0224db979e26bac395d99a491cc3b5ea2bf3e4ebff6dc`

### VF05 — EWMA forecast beats the PERSIST baseline for the next 15m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: EWMA forecast beats the PERSIST baseline for the next 15m range: the mean of squared log-error of PERSIST minus squared log-error of EWMA differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of EWMA. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of EWMA
- **Parameters**: `{"baseline": "PERSIST", "model": "EWMA", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,496 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.1415 / 0.0791 / 0.0915
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `dedf475474c009f9b98bba03bc7cb24ba2711e765db7a1c91cbc378b0295c7f8`

### VF06 — PARKINSON forecast beats the PERSIST baseline for the next 15m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: PARKINSON forecast beats the PERSIST baseline for the next 15m range: the mean of squared log-error of PERSIST minus squared log-error of PARKINSON differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of PARKINSON. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of PARKINSON
- **Parameters**: `{"baseline": "PERSIST", "model": "PARKINSON", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,493 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.1357 / 0.0806 / 0.0884
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `923774a344553d85ef57501f38b1f51a391851b04c0cebd65fdd2cc57c2d1ac5`

### VF07 — HAR forecast beats the ATR baseline for the next 15m range

- **Status**: REJECTED (holdout_direction: holdout effect -0.0008254569976003147; holdout_bonferroni: holdout p=0.8217377981068354 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.080 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the ATR baseline for the next 15m range: the mean of squared log-error of ATR minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of ATR minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of ATR minus squared log-error of HAR
- **Parameters**: `{"baseline": "ATR", "model": "HAR", "window": "15m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 32,016 / 13,008 / 19,512
- **Effects (discovery / confirmation / holdout)**: 0.0104 / 0.0053 / -0.0008
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.822; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `9506051a41a0efd16a8b0a50714009a0bc793d01a22c6953087a6464b6c3c3ef`

### VF08 — HAR forecast beats the SEASONAL baseline for the next 30m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the SEASONAL baseline for the next 30m range: the mean of squared log-error of SEASONAL minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of HAR
- **Parameters**: `{"baseline": "SEASONAL", "model": "HAR", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 30,682 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.1482 / 0.1197 / 0.1265
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `4cad3004400712be896830b244bf4b6ed88de14b7712825259e171201a12dd82`

### VF09 — HAR forecast beats the PERSIST baseline for the next 30m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the PERSIST baseline for the next 30m range: the mean of squared log-error of PERSIST minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of HAR
- **Parameters**: `{"baseline": "PERSIST", "model": "HAR", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 30,682 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.1604 / 0.0852 / 0.0932
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e4948e3fe1ba817021d728dc7622dba841cd846b454769e661da28465ae431e6`

### VF10 — ATR forecast beats the SEASONAL baseline for the next 30m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the SEASONAL baseline for the next 30m range: the mean of squared log-error of SEASONAL minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of ATR
- **Parameters**: `{"baseline": "SEASONAL", "model": "ATR", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 31,138 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.1372 / 0.1145 / 0.1295
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `0903b23babdf74baea86f10e3fb7f9a9b7b7e6504526959484f2828314aac5b1`

### VF11 — ATR forecast beats the PERSIST baseline for the next 30m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the PERSIST baseline for the next 30m range: the mean of squared log-error of PERSIST minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of ATR
- **Parameters**: `{"baseline": "PERSIST", "model": "ATR", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 31,138 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.1499 / 0.0800 / 0.0961
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `32b4e1ee2187a2e66a097bb057a1dad0278c060b15fa2c3bcc248e85cacb5b13`

### VF12 — EWMA forecast beats the PERSIST baseline for the next 30m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: EWMA forecast beats the PERSIST baseline for the next 30m range: the mean of squared log-error of PERSIST minus squared log-error of EWMA differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of EWMA. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of EWMA
- **Parameters**: `{"baseline": "PERSIST", "model": "EWMA", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 31,142 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.1480 / 0.0767 / 0.0935
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `ba6c4611f7d340730ddaccbed312361512a1c86b5de664b431e6e2107aa3aa61`

### VF13 — PARKINSON forecast beats the PERSIST baseline for the next 30m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: PARKINSON forecast beats the PERSIST baseline for the next 30m range: the mean of squared log-error of PERSIST minus squared log-error of PARKINSON differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of PARKINSON. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of PARKINSON
- **Parameters**: `{"baseline": "PERSIST", "model": "PARKINSON", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 31,139 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.1391 / 0.0770 / 0.0879
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `8be618b9189e40d61206fee45e5c5e727b502b6c2915e02e4c3a8fb0278b23bc`

### VF14 — HAR forecast beats the ATR baseline for the next 30m range

- **Status**: REJECTED (holdout_direction: holdout effect -0.002917266553633957; holdout_bonferroni: holdout p=0.9888938354573613 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.297 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the ATR baseline for the next 30m range: the mean of squared log-error of ATR minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of ATR minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of ATR minus squared log-error of HAR
- **Parameters**: `{"baseline": "ATR", "model": "HAR", "window": "30m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 30,682 / 12,466 / 18,699
- **Effects (discovery / confirmation / holdout)**: 0.0098 / 0.0052 / -0.0029
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.989; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `5bd9dbb0edb36a270a0de6a9b2872c14398f6d3b3936769c9a32b647a908f799`

### VF15 — HAR forecast beats the SEASONAL baseline for the next 60m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the SEASONAL baseline for the next 60m range: the mean of squared log-error of SEASONAL minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of HAR
- **Parameters**: `{"baseline": "SEASONAL", "model": "HAR", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,014 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.1466 / 0.1086 / 0.1211
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `bb9ee52b50db59be591a558072480fe83a481c822ee4cb2ccf31df4f289a395d`

### VF16 — HAR forecast beats the PERSIST baseline for the next 60m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the PERSIST baseline for the next 60m range: the mean of squared log-error of PERSIST minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of HAR
- **Parameters**: `{"baseline": "PERSIST", "model": "HAR", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,014 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.1757 / 0.1203 / 0.1161
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `4a282b006d7dc3c28d1feba4a8b495871fedd8619557eb611dbfeb645003c93c`

### VF17 — ATR forecast beats the SEASONAL baseline for the next 60m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the SEASONAL baseline for the next 60m range: the mean of squared log-error of SEASONAL minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of ATR
- **Parameters**: `{"baseline": "SEASONAL", "model": "ATR", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,430 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.1339 / 0.1049 / 0.1297
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e5f64212e3cedd4c4d18da32aa085e7b2d105786df800d31fc27d6a9eb1f5576`

### VF18 — ATR forecast beats the PERSIST baseline for the next 60m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the PERSIST baseline for the next 60m range: the mean of squared log-error of PERSIST minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of ATR
- **Parameters**: `{"baseline": "PERSIST", "model": "ATR", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,430 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.1637 / 0.1167 / 0.1247
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `42297166ab7d80d117211079f2b16939ce812f0fea6d959b9de6f3c3a35e4faa`

### VF19 — EWMA forecast beats the PERSIST baseline for the next 60m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: EWMA forecast beats the PERSIST baseline for the next 60m range: the mean of squared log-error of PERSIST minus squared log-error of EWMA differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of EWMA. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of EWMA
- **Parameters**: `{"baseline": "PERSIST", "model": "EWMA", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,434 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.1626 / 0.1138 / 0.1238
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `37f6a587bea5cf1723d2c531cf65406d3e861b1e97be8cd68bf78467729f8b19`

### VF20 — PARKINSON forecast beats the PERSIST baseline for the next 60m range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: PARKINSON forecast beats the PERSIST baseline for the next 60m range: the mean of squared log-error of PERSIST minus squared log-error of PARKINSON differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of PARKINSON. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of PARKINSON
- **Parameters**: `{"baseline": "PERSIST", "model": "PARKINSON", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,431 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.1464 / 0.1092 / 0.1140
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `87054f6209b01ef702c38c6eafa1cc1deaa965f4b2e1c0ab996589204ebef6e8`

### VF21 — HAR forecast beats the ATR baseline for the next 60m range

- **Status**: REJECTED (holdout_direction: holdout effect -0.00860287415899894; holdout_bonferroni: holdout p=0.9999984169463871 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect -0.740 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the ATR baseline for the next 60m range: the mean of squared log-error of ATR minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of ATR minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of ATR minus squared log-error of HAR
- **Parameters**: `{"baseline": "ATR", "model": "HAR", "window": "60m"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 28,014 / 11,382 / 17,073
- **Effects (discovery / confirmation / holdout)**: 0.0116 / 0.0036 / -0.0086
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 1.000; BH q 1.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `e6c4a502735a5bfd15c247ef09f691631821aa0215649fc17b4d06feeec9bd37`

### VF22 — HAR forecast beats the SEASONAL baseline for the next REST range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the SEASONAL baseline for the next REST range: the mean of squared log-error of SEASONAL minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of HAR
- **Parameters**: `{"baseline": "SEASONAL", "model": "HAR", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,338 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.1287 / 0.0766 / 0.1052
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `850f99bddc6d6fec209121c10ad8eb461d2a84bb3901455a82ab7441a8dd3e87`

### VF23 — HAR forecast beats the PERSIST baseline for the next REST range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the PERSIST baseline for the next REST range: the mean of squared log-error of PERSIST minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of HAR
- **Parameters**: `{"baseline": "PERSIST", "model": "HAR", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,338 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.1202 / 0.1332 / 0.1702
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `add4b6e691d61a27da1c7ba037c12493b78bbde40c16970bb98dad7c7a05998a`

### VF24 — ATR forecast beats the SEASONAL baseline for the next REST range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the SEASONAL baseline for the next REST range: the mean of squared log-error of SEASONAL minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of SEASONAL minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of SEASONAL minus squared log-error of ATR
- **Parameters**: `{"baseline": "SEASONAL", "model": "ATR", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,475 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.1174 / 0.0676 / 0.1013
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `7d211167abcf54056ca87760a8b2cff96bbe368596e6a72f928c2a28cc38d41f`

### VF25 — ATR forecast beats the PERSIST baseline for the next REST range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: ATR forecast beats the PERSIST baseline for the next REST range: the mean of squared log-error of PERSIST minus squared log-error of ATR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of ATR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of ATR
- **Parameters**: `{"baseline": "PERSIST", "model": "ATR", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,471 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.1092 / 0.1242 / 0.1662
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `598f9680c39203d3f6274e44a77ba20f98b82eef841a4719f45d036315af9d2d`

### VF26 — EWMA forecast beats the PERSIST baseline for the next REST range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: EWMA forecast beats the PERSIST baseline for the next REST range: the mean of squared log-error of PERSIST minus squared log-error of EWMA differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of EWMA. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of EWMA
- **Parameters**: `{"baseline": "PERSIST", "model": "EWMA", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,471 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.1026 / 0.1228 / 0.1690
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `6617209670b679df85c0cc8253b17dd952c2ee262794c179a8e4641a511277ff`

### VF27 — PARKINSON forecast beats the PERSIST baseline for the next REST range

- **Status**: VALIDATED (all applicable checks passed (thresholds PROVISIONAL))
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: PARKINSON forecast beats the PERSIST baseline for the next REST range: the mean of squared log-error of PERSIST minus squared log-error of PARKINSON differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of PERSIST minus squared log-error of PARKINSON. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of PERSIST minus squared log-error of PARKINSON
- **Parameters**: `{"baseline": "PERSIST", "model": "PARKINSON", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,471 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.0839 / 0.1159 / 0.1485
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.000; BH q 0.000
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni PASS; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `08d42edbc380df3be5ee70c4e0fb7449e7dd9612fe6069645acfbf20b316ad9b`

### VF28 — HAR forecast beats the ATR baseline for the next REST range

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.029827790950268267 vs alpha/m=0.000347 (m=144); holdout_retention: holdout/discovery effect 0.380 vs minimum 0.5)
- **Origin / kind / claim**: PRE_SPECIFIED / RELATION / PREDICTIVE_RELATION
- **Motivation**: M3.4 Workstream B: can volatility be forecast better than a baseline?
- **Statement**: HAR forecast beats the ATR baseline for the next REST range: the mean of squared log-error of ATR minus squared log-error of HAR differs from 0 in a consistent direction.
- **Null hypothesis**: The mean of the measured quantity equals the stated null value. (null value: 0)
- **Measurement**: Predictor: (none: mean test); outcome: squared log-error of ATR minus squared log-error of HAR. Robust slope / mean test (cluster-by-session for intraday data, Newey-West HAC for session series).
- **Variables**: squared log-error of ATR minus squared log-error of HAR
- **Parameters**: `{"baseline": "ATR", "model": "HAR", "window": "REST"}`; sensitivity variants: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 9,338 / 3,794 / 5,691
- **Effects (discovery / confirmation / holdout)**: 0.0103 / 0.0090 / 0.0039
- **Statistical method**: robust mean test, CLUSTER_SESSION; holdout p 0.030; BH q 0.113
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Economic verdict**: NOT_TRADE_LIKE
- **Fingerprint**: `87cf5078fdc7fb2a38f44c7ca84ce0926f8065b6893b3d3b354f9295973bbd87`
