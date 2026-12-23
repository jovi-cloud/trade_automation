# QORVEX M3.7 hypothesis catalogue

Run `D-0ac6cfbad531`; m = 76; Bonferroni alpha/m = 0.000658. Every hypothesis was registered (definition + fingerprint) before any confirmation or holdout evaluation; calibration was frozen on discovery amplitude distributions and no parameter was chosen by outcome performance.

## Domain T: Price-action-derived buying / selling pressure components and candle events

### TE01 — Event REJECTION -> move over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.19464998336829115; confirmation_direction: confirmation effect -0.10594542185214598; holdout_direction: holdout effect -0.1511020413970083; holdout_bonferroni: holdout p=0.8511191058836731 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction)
- **Statement**: Event REJECTION -> move over 15m: the mean of event direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ4/5: after a rejected advance (decline) at a session extreme, does price continue down (up)?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "REJECTION", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1946 / -0.1059 / -0.1511
- **Holdout p / BH q**: 0.851 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `7f6ec9233dd65528ff619384224f9befeb9f38e3a6c8050143d7fe5ddd03440b`

### TE02 — Event REJECTION -> move over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.2980337223331762; confirmation_direction: confirmation effect -0.14483332711674887; holdout_direction: holdout effect -0.2278263783571793; holdout_bonferroni: holdout p=0.8580172880526065 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction)
- **Statement**: Event REJECTION -> move over 30m: the mean of event direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ4/5: after a rejected advance (decline) at a session extreme, does price continue down (up)?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "REJECTION", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.2980 / -0.1448 / -0.2278
- **Holdout p / BH q**: 0.858 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `979c6e42a0b0e58d1884fe745211c7f96fe46137f4a8bad5344370b88ce9c466`

### TE03 — Event REJECTION -> move over 60m

- **Status**: REJECTED (discovery_direction: discovery effect -0.43161901153151017; confirmation_direction: confirmation effect -0.4849700630185057; holdout_direction: holdout effect -0.35028078754383724; holdout_bonferroni: holdout p=0.862553233232302 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction)
- **Statement**: Event REJECTION -> move over 60m: the mean of event direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ4/5: after a rejected advance (decline) at a session extreme, does price continue down (up)?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "REJECTION", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.4316 / -0.4850 / -0.3503
- **Holdout p / BH q**: 0.863 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `2ab5f933bae15f02c3023c27fc980bb7097941c10da1275f3cff9834549e516f`

### TE04 — Event REJECTION -> move over 120m

- **Status**: REJECTED (discovery_direction: discovery effect -0.7569533391456826; confirmation_direction: confirmation effect -0.7636669073084708; holdout_direction: holdout effect -1.117603762200087; holdout_bonferroni: holdout p=0.9863284226522793 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 0/11 calendar years hold the direction)
- **Statement**: Event REJECTION -> move over 120m: the mean of event direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ4/5: after a rejected advance (decline) at a session extreme, does price continue down (up)?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "REJECTION", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.7570 / -0.7637 / -1.1176
- **Holdout p / BH q**: 0.986 / 0.998
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3c4f27e169fcc6e6d63be2da20b214deb7ed58d8feea72ec27bb39cf0ad6820d`

### TE05 — Event WEAKENING -> move over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.5226237705411163; confirmation_direction: confirmation effect -0.6598648411636161; holdout_direction: holdout effect -0.2553836355328931; holdout_bonferroni: holdout p=0.9100414764889633 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Event WEAKENING -> move over 15m: the mean of event direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ3: when the dominant side's amplitude weakens for consecutive candles, does price move against the current state?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WEAKENING", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.5226 / -0.6599 / -0.2554
- **Holdout p / BH q**: 0.910 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `0bfad3ca023494523eb17053c38de7c5eec72397685fe5d041310f3bea0150cd`

### TE06 — Event WEAKENING -> move over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.6206114090911629; confirmation_direction: confirmation effect -0.6591012913060328; holdout_direction: holdout effect -0.3023118641655362; holdout_bonferroni: holdout p=0.8131116456661884 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Event WEAKENING -> move over 30m: the mean of event direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ3: when the dominant side's amplitude weakens for consecutive candles, does price move against the current state?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WEAKENING", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.6206 / -0.6591 / -0.3023
- **Holdout p / BH q**: 0.813 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `3206c1ed26bd65269e1c03fec10b6b3d4853ec983e93b1bf496e4acba1a79242`

### TE07 — Event WEAKENING -> move over 60m

- **Status**: REJECTED (discovery_direction: discovery effect -0.4274635976313641; confirmation_direction: confirmation effect -1.5096226329241182; holdout_direction: holdout effect -0.3946055529543482; holdout_bonferroni: holdout p=0.7900033435490321 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 1/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Event WEAKENING -> move over 60m: the mean of event direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ3: when the dominant side's amplitude weakens for consecutive candles, does price move against the current state?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WEAKENING", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.4275 / -1.5096 / -0.3946
- **Holdout p / BH q**: 0.790 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `8d936edf6249727eb8b4e36c299b0841d95a6d72a70b5e4b9c80d1c436d08a24`

### TE08 — Event WEAKENING -> move over 120m

- **Status**: REJECTED (discovery_direction: discovery effect -0.7216838733961387; confirmation_direction: confirmation effect -1.4537496359534794; holdout_direction: holdout effect -1.038960844540164; holdout_bonferroni: holdout p=0.9436752699325035 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 1/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Event WEAKENING -> move over 120m: the mean of event direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ3: when the dominant side's amplitude weakens for consecutive candles, does price move against the current state?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of event direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WEAKENING", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.7217 / -1.4537 / -1.0390
- **Holdout p / BH q**: 0.944 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `62ad06895a65fab51d207bba5447c28aa1d6f5dc3012aa3f596774903d4f25b9`

### TF01 — Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.5088218133720389; confirmation_direction: confirmation effect -0.22514590136241266; holdout_direction: holdout effect -0.1296358924912863; holdout_bonferroni: holdout p=0.6377841111028708 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction)
- **Statement**: Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "PROGRESS", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.5088 / -0.2251 / -0.1296
- **Holdout p / BH q**: 0.638 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `26d0acfc3e67594cc2cb720e2a68b7325e82ff7f823f1c4e3937a59b50a332b2`

### TF02 — Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 30m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4899431763009944 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.046 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "PROGRESS", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2575 / 0.5517 / 0.0119
- **Holdout p / BH q**: 0.490 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `d876dff3e0d11f7093e3a8b1b63c9937f140fd93a58db8dda5a10e631735744e`

### TF03 — Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.1553623980869161 vs alpha/m=0.000658 (m=76); subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "PROGRESS", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0166 / 1.9145 / 0.6973
- **Holdout p / BH q**: 0.155 / 0.492
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `d0508b1e1fa8921a73d73d4fc093abc79d88b6c30bfeca16787aef00d1465017`

### TF04 — Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 120m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2699776130748117 vs alpha/m=0.000658 (m=76); subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Pressure feature PROGRESS (close-to-close progress (buying minus selling)) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "PROGRESS", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2850 / 2.0111 / 0.5862
- **Holdout p / BH q**: 0.270 / 0.660
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `702326834d88d9824c4ff2ecce5aba119c1cc89e6fbeebf72e26116e9f99e639`

### TF05 — Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 15m

- **Status**: REJECTED (holdout_direction: holdout effect -0.5521348746457772; holdout_bonferroni: holdout p=0.9170833104433869 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -4.655 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "CLOSE_LOCATION", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1186 / 0.0663 / -0.5521
- **Holdout p / BH q**: 0.917 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `cf6785a6e0619debc4c72c99e2feb76d7f0b9ce97574c4f592f222ccf5fa4986`

### TF06 — Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 30m

- **Status**: REJECTED (holdout_direction: holdout effect -0.46404672850830525; holdout_bonferroni: holdout p=0.8003647978689354 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.641 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "CLOSE_LOCATION", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.7236 / 0.5468 / -0.4640
- **Holdout p / BH q**: 0.800 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `8600945a3c26aaa2ec42b8c5b5d95c3c2dd8cec62ee44ec7777e257ccfd73553`

### TF07 — Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 60m

- **Status**: REJECTED (holdout_direction: holdout effect -0.6329924818401149; holdout_bonferroni: holdout p=0.7938623478472926 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -1.965 vs minimum 0.5; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "CLOSE_LOCATION", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3222 / 1.1182 / -0.6330
- **Holdout p / BH q**: 0.794 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `119feb1c88d8a40795d9dae7b1b5c354f9ac2c68c33c1337b542da38b6852953`

### TF08 — Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 120m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4266066841311289 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.248 vs minimum 0.5)
- **Statement**: Pressure feature CLOSE_LOCATION (close location within the candle range) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "CLOSE_LOCATION", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.7492 / 2.3492 / 0.1854
- **Holdout p / BH q**: 0.427 / 0.954
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `c3e98ffdcef7c361bee7bf3353cf6e86325b340f830389ef21551e2004fc0a12`

### TF09 — Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 15m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.3677159272159765; holdout_direction: holdout effect -1.188653874472053; holdout_bonferroni: holdout p=0.9983061443635899 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -3.552 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WICK_REJECTION", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3346 / -0.3677 / -1.1887
- **Holdout p / BH q**: 0.998 / 0.998
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `1ccd7758fb40ceb9170b31a4d4e48ee293887fa245fcac88bcb3ff4092d6062a`

### TF10 — Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 30m

- **Status**: REJECTED (confirmation_direction: confirmation effect -1.1797641833807755; holdout_direction: holdout effect -1.2850398395533817; holdout_bonferroni: holdout p=0.9874483083757974 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -2.296 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WICK_REJECTION", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.5596 / -1.1798 / -1.2850
- **Holdout p / BH q**: 0.987 / 0.998
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `720cd1c1ae4eeae684aac814e61590ce7d87b9ad28c02488f23e3aded68d7c83`

### TF11 — Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 60m

- **Status**: REJECTED (confirmation_direction: confirmation effect -2.093425883005002; holdout_direction: holdout effect -0.990491835911206; holdout_bonferroni: holdout p=0.8876523851958715 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -2.532 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WICK_REJECTION", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3913 / -2.0934 / -0.9905
- **Holdout p / BH q**: 0.888 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `97cba5fd8cbe6c9e85c3006499a07e79b997209dbdf9c1ec6ba7ed76b347981a`

### TF12 — Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 120m

- **Status**: REJECTED (confirmation_direction: confirmation effect -1.4236061863427303; holdout_direction: holdout effect -0.6041142377369186; holdout_bonferroni: holdout p=0.6795565501459976 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.518 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Pressure feature WICK_REJECTION (wick rejection (lower wick minus upper wick)) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "WICK_REJECTION", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 1.1674 / -1.4236 / -0.6041
- **Holdout p / BH q**: 0.680 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `739f495d539e7d641408f22501228ce78df1ad6b396237129c96cb1d090609fb`

### TF13 — Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 15m

- **Status**: REJECTED (holdout_direction: holdout effect -0.19921202841935204; holdout_bonferroni: holdout p=0.8113891145985201 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.761 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RECOVERY", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2619 / 0.1108 / -0.1992
- **Holdout p / BH q**: 0.811 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `46b30282d0b415a14265a8131dfda4f5ba72bf64f4a83463e34874a27ab52aee`

### TF14 — Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.032919380575724674; confirmation_direction: confirmation effect -0.35140349811843663; holdout_direction: holdout effect -0.38185215841420944; holdout_bonferroni: holdout p=0.8983049973369603 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RECOVERY", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0329 / -0.3514 / -0.3819
- **Holdout p / BH q**: 0.898 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `d9d768f2ca09a49e57603ffdfd0bd35264e781d1615159287aa04de74471547e`

### TF15 — Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 60m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.5827699374419352; holdout_direction: holdout effect -0.023113700354080592; holdout_bonferroni: holdout p=0.5220910989557481 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.389 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RECOVERY", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0594 / -0.5828 / -0.0231
- **Holdout p / BH q**: 0.522 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `0b51f8799b8621ba5406e95f26d6f925b67b355cab1ab65f7d5bfd6476f2900a`

### TF16 — Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 120m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.9800419859260018; holdout_direction: holdout effect -0.35130215034579465; holdout_bonferroni: holdout p=0.740634212412703 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -5.365 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature RECOVERY (recovery of a break of the previous candle's low / high) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RECOVERY", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0655 / -0.9800 / -0.3513
- **Holdout p / BH q**: 0.741 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `63d07cdd78b1a03e2fbf6d018377fab3fb9353798fce7f9a383de5058a372927`

### TF17 — Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.0451815795192077; confirmation_direction: confirmation effect -0.3607315098678996; holdout_direction: holdout effect -0.07734277152526013; holdout_bonferroni: holdout p=0.6715473201920119 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "EXTENSION", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0452 / -0.3607 / -0.0773
- **Holdout p / BH q**: 0.672 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `bea19354157973683a7ddae8ef722589d4e912769eaa46a823b19b7b7a66807d`

### TF18 — Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 30m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.19904852103812773; holdout_direction: holdout effect -0.0512367313806736; holdout_bonferroni: holdout p=0.582597629357571 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.195 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "EXTENSION", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2625 / -0.1990 / -0.0512
- **Holdout p / BH q**: 0.583 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `8e63f428f414690e8b06de114a796d5eae1135d90b946381a59964a68f646697`

### TF19 — Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 60m

- **Status**: REJECTED (holdout_direction: holdout effect -0.1140935457977603; holdout_bonferroni: holdout p=0.6170024796394062 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -1.793 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "EXTENSION", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0636 / 0.3237 / -0.1141
- **Holdout p / BH q**: 0.617 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `df79d4b3f44b8ffc9aea4db1e8e56a9dde32eab984ad7fba63046c002aa4ebaa`

### TF20 — Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 120m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4833518847522637 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.138 vs minimum 0.5; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Pressure feature EXTENSION (close beyond the session high / low so far) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "EXTENSION", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1806 / 0.9948 / 0.0250
- **Holdout p / BH q**: 0.483 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `ed5f6e087e171f750047e2a91980180b78704adddc74a9f0d869fbfc4dbc55ea`

### TF21 — Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.7529114525428381; confirmation_direction: confirmation effect -0.10640932876054832; holdout_direction: holdout effect -0.03048897353082142; holdout_bonferroni: holdout p=0.5350209978169463 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "DEFENCE", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.7529 / -0.1064 / -0.0305
- **Holdout p / BH q**: 0.535 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `a35d42eb1ba50e8d037523d4e8c76bcaf628df85855316dbe79f863556e8cf05`

### TF22 — Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.010057069612928227; holdout_bonferroni: holdout p=0.22717708819222074 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction)
- **Statement**: Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "DEFENCE", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0101 / 0.9947 / 0.3456
- **Holdout p / BH q**: 0.227 / 0.617
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `68dd70582453dcd1f0127be0fc32414b5ed250cb8de777b252c0812533313e35`

### TF23 — Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 60m

- **Status**: REJECTED (discovery_direction: discovery effect -0.3736702209044757; holdout_bonferroni: holdout p=0.09918148006806374 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "DEFENCE", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.3737 / 2.2442 / 0.8330
- **Holdout p / BH q**: 0.099 / 0.419
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `30c874920539d4d820456c5e9243a8c9878a337f69c3b072497a095b1274ad19`

### TF24 — Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 120m

- **Status**: REJECTED (discovery_direction: discovery effect -0.11896898744161041; holdout_bonferroni: holdout p=0.13377810953412453 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction)
- **Statement**: Pressure feature DEFENCE (defence of the previous candle's low / high) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "DEFENCE", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1190 / 2.8806 / 1.0582
- **Holdout p / BH q**: 0.134 / 0.484
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `09068123702adcb10f4751dea20fcb36ceacde51169b2f6cc77e863edf0eafa7`

### TF25 — Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 15m

- **Status**: REJECTED (holdout_direction: holdout effect -0.5629554538444861; holdout_bonferroni: holdout p=0.9146621705867362 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -8.901 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RAW_BAR", "horizon": "15m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0632 / 0.3755 / -0.5630
- **Holdout p / BH q**: 0.915 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `7d4c4b1967e573b7d6c937a50ea59918969f6d6531209a063c2a8dd6cad0e721`

### TF26 — Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 30m

- **Status**: REJECTED (holdout_direction: holdout effect -0.8472350573100004; holdout_bonferroni: holdout p=0.9349456348990537 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.966 vs minimum 0.5)
- **Statement**: Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RAW_BAR", "horizon": "30m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.8770 / 1.0326 / -0.8472
- **Holdout p / BH q**: 0.935 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `5f804c47266ffb6bad530931c5d477b69ac4ce7d9424177a8f0e8a210850d516`

### TF27 — Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 60m

- **Status**: REJECTED (holdout_direction: holdout effect -0.3997046605723852; holdout_bonferroni: holdout p=0.6908233623104467 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.463 vs minimum 0.5)
- **Statement**: Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RAW_BAR", "horizon": "60m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.8632 / 1.8055 / -0.3997
- **Holdout p / BH q**: 0.691 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `b94de763e4c5ee08ac6be10df4c461ef8de694bc1ad1b1bb6084a101139bfefa`

### TF28 — Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 120m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.24331798154786757 vs alpha/m=0.000658 (m=76))
- **Statement**: Pressure feature RAW_BAR (single-candle evidence (sum of all six components, buying minus selling)) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "RAW_BAR", "horizon": "120m"}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 1.1116 / 2.6948 / 0.6884
- **Holdout p / BH q**: 0.243 / 0.635
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `491c753ff069bd7ce675dd602de70a55becee769d20c04e457ceec384b60f34d`

### TF29 — Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 15m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.12608129716864805 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.283 vs minimum 0.5)
- **Statement**: Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 15m: the mean of component direction x drift-adjusted move over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "NET_AMPLITUDE", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 2.2160 / 1.8886 / 0.6263
- **Holdout p / BH q**: 0.126 / 0.479
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `871ae161a441f4032debc3a7989b21f3d9e0a417805a8e2cc825c7ec64f9a4dc`

### TF30 — Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 30m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2506338405598717 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.198 vs minimum 0.5)
- **Statement**: Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 30m: the mean of component direction x drift-adjusted move over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "NET_AMPLITUDE", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 3.4249 / 2.7384 / 0.6789
- **Holdout p / BH q**: 0.251 / 0.635
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `b258d61f80e5e142fa190badfe56d23aec140a9e172982714232bda449627497`

### TF31 — Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2779520076625264 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.269 vs minimum 0.5)
- **Statement**: Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 60m: the mean of component direction x drift-adjusted move over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "NET_AMPLITUDE", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 3.5327 / 4.3817 / 0.9488
- **Holdout p / BH q**: 0.278 / 0.660
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `4be89b351054e0edf12017fa926a1a18f60c59a89c9e34bb7d611c14af5d4c32`

### TF32 — Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 120m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.028589403501695643 vs alpha/m=0.000658 (m=76))
- **Statement**: Pressure feature NET_AMPLITUDE (accumulated net amplitude (BUY minus SELL, exponentially weighted)) -> move over 120m: the mean of component direction x drift-adjusted move over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction (sign of buying minus selling), anticipate the subsequent move?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of component direction x drift-adjusted move over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"feature": "NET_AMPLITUDE", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 4.1223 / 5.5479 / 4.0340
- **Holdout p / BH q**: 0.029 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `32fdb13fb80a650c886237a00f8004ade479ef401e9f5b9e5e5130f006ec2faa`

## Domain U: Persistent narrative state engine, transitions and baseline comparisons

### UB01 — Engine state beats baseline FIRST_CANDLE over 15m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.032791564580117755 vs alpha/m=0.000658 (m=76); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Engine state beats baseline FIRST_CANDLE over 15m: the mean of engine-minus-FIRST_CANDLE directional capture over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the session's first 5-minute candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-FIRST_CANDLE directional capture over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "FIRST_CANDLE", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0067 / 0.0030 / 0.0240
- **Holdout p / BH q**: 0.033 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `4ada80627d1f198fe372bd8fcf710adf0ab237d2b7bffdd39aa6228e8ba226bf`

### UB02 — Engine state beats baseline FIRST_CANDLE over 30m

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.0017111863833654713; holdout_bonferroni: holdout p=0.033301322201764384 vs alpha/m=0.000658 (m=76); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Engine state beats baseline FIRST_CANDLE over 30m: the mean of engine-minus-FIRST_CANDLE directional capture over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the session's first 5-minute candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-FIRST_CANDLE directional capture over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "FIRST_CANDLE", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0059 / -0.0017 / 0.0483
- **Holdout p / BH q**: 0.033 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `a2dbba66d45b00c2a7c57b487c8db86192e6f463a72e232f6df08d5266664ab1`

### UB03 — Engine state beats baseline FIRST_CANDLE over 60m

- **Status**: REJECTED (discovery_direction: discovery effect -0.017162353552611316; holdout_bonferroni: holdout p=0.07779534911724978 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Engine state beats baseline FIRST_CANDLE over 60m: the mean of engine-minus-FIRST_CANDLE directional capture over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the session's first 5-minute candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-FIRST_CANDLE directional capture over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "FIRST_CANDLE", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0172 / 0.0215 / 0.0712
- **Holdout p / BH q**: 0.078 / 0.370
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `a6275d58f019264dbec2b6a426b16bfafb6a4c11c0cab15bd5278375c4f44cb7`

### UB04 — Engine state beats baseline FIRST_CANDLE over 120m

- **Status**: EXPLORATORY (discovery_direction: discovery effect -0.030475126193796245; holdout_bonferroni: holdout p=0.04320386138434081 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Engine state beats baseline FIRST_CANDLE over 120m: the mean of engine-minus-FIRST_CANDLE directional capture over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the session's first 5-minute candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-FIRST_CANDLE directional capture over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "FIRST_CANDLE", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0305 / 0.0928 / 0.1603
- **Holdout p / BH q**: 0.043 / 0.295
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `f5e0aefba945129f525231ce406b34a74d3a2c33aeb5f7b18c3ef126803468eb`

### UB05 — Engine state beats baseline LAST_CANDLE over 15m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.03200503263822538 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.351 vs minimum 0.5)
- **Statement**: Engine state beats baseline LAST_CANDLE over 15m: the mean of engine-minus-LAST_CANDLE directional capture over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the latest completed candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-LAST_CANDLE directional capture over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "LAST_CANDLE", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0352 / 0.0160 / 0.0124
- **Holdout p / BH q**: 0.032 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `19a02d37d06aa2138d723df180bd42ba02231a2784ac5421f8bef170a83bd159`

### UB06 — Engine state beats baseline LAST_CANDLE over 30m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.037914406763556355 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine state beats baseline LAST_CANDLE over 30m: the mean of engine-minus-LAST_CANDLE directional capture over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the latest completed candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-LAST_CANDLE directional capture over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "LAST_CANDLE", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0375 / 0.0104 / 0.0205
- **Holdout p / BH q**: 0.038 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `e67ea260cc0fedb0e568e0e1bfd1b6ed9ad9389ca03196351c4b1177fda95cb7`

### UB07 — Engine state beats baseline LAST_CANDLE over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.215674341551602 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.367 vs minimum 0.5)
- **Statement**: Engine state beats baseline LAST_CANDLE over 60m: the mean of engine-minus-LAST_CANDLE directional capture over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the latest completed candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-LAST_CANDLE directional capture over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "LAST_CANDLE", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0381 / 0.0181 / 0.0140
- **Holdout p / BH q**: 0.216 / 0.607
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `a84351cb5fd8172e43f2263f9bf8d4556731aa4bb7455fdfc28c91e250c4616a`

### UB08 — Engine state beats baseline LAST_CANDLE over 120m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.04149332217296612 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine state beats baseline LAST_CANDLE over 120m: the mean of engine-minus-LAST_CANDLE directional capture over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with direction of the latest completed candle (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-LAST_CANDLE directional capture over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "LAST_CANDLE", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0566 / 0.0366 / 0.0475
- **Holdout p / BH q**: 0.041 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `432230ce37a7c173b4875047fd1dd47219bfd39f495146549393ed7be1b62cdc`

### UB09 — Engine state beats baseline MOMENTUM_6 over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.0019424819573037465; confirmation_direction: confirmation effect -0.009011539281097948; holdout_direction: holdout effect -0.003924478867050589; holdout_bonferroni: holdout p=0.7216592005336575 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline MOMENTUM_6 over 15m: the mean of engine-minus-MOMENTUM_6 directional capture over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with sign of the close change over the last 6 candles (30 minutes) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-MOMENTUM_6 directional capture over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "MOMENTUM_6", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0019 / -0.0090 / -0.0039
- **Holdout p / BH q**: 0.722 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `2b2f4e7ad5c72ee997b1c281cc0642f4f98217a7a0c8a955a139c1d65eb8fbcf`

### UB10 — Engine state beats baseline MOMENTUM_6 over 30m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.020282004446115443; holdout_direction: holdout effect -0.000980743265311323; holdout_bonferroni: holdout p=0.5371404633112158 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.242 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline MOMENTUM_6 over 30m: the mean of engine-minus-MOMENTUM_6 directional capture over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with sign of the close change over the last 6 candles (30 minutes) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-MOMENTUM_6 directional capture over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "MOMENTUM_6", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0041 / -0.0203 / -0.0010
- **Holdout p / BH q**: 0.537 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `c0b74075a923a7e0fdcdf72e1ffb9339b38cbbf883fd8d6e8dfa10ffefade1fc`

### UB11 — Engine state beats baseline MOMENTUM_6 over 60m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.00943621765322143; holdout_direction: holdout effect -0.0016581236034144793; holdout_bonferroni: holdout p=0.5401491333717529 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.111 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline MOMENTUM_6 over 60m: the mean of engine-minus-MOMENTUM_6 directional capture over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with sign of the close change over the last 6 candles (30 minutes) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-MOMENTUM_6 directional capture over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "MOMENTUM_6", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0149 / -0.0094 / -0.0017
- **Holdout p / BH q**: 0.540 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `da31ddec606f214081c4e3bd222e76a61e8c6f8ee2d18c1eefad3eaebe8f80f4`

### UB12 — Engine state beats baseline MOMENTUM_6 over 120m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.001532539186615563; holdout_direction: holdout effect -0.012397324548427716; holdout_bonferroni: holdout p=0.6911916189489291 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -0.752 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 1/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline MOMENTUM_6 over 120m: the mean of engine-minus-MOMENTUM_6 directional capture over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with sign of the close change over the last 6 candles (30 minutes) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-MOMENTUM_6 directional capture over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "MOMENTUM_6", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0165 / -0.0015 / -0.0124
- **Holdout p / BH q**: 0.691 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `46089b5a60ff63227485583d932784632e33ecfba0282219f288373f53b4a9dd`

### UB13 — Engine state beats baseline OPENING_RANGE over 15m

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.009945231436105859; holdout_direction: holdout effect -0.006220916063283896; holdout_bonferroni: holdout p=0.8108277556040965 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect -1.582 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline OPENING_RANGE over 15m: the mean of engine-minus-OPENING_RANGE directional capture over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with close beyond the 30-minute opening range (zero inside it / before 09:45) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-OPENING_RANGE directional capture over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "OPENING_RANGE", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0039 / -0.0099 / -0.0062
- **Holdout p / BH q**: 0.811 / 0.996
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `c522212cb245e222e57fbb0a00f67c236ed3b6bfefaad01e84d5e5309c29e163`

### UB14 — Engine state beats baseline OPENING_RANGE over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.00115977693522101; confirmation_direction: confirmation effect -0.026306817164509846; holdout_direction: holdout effect -0.015182364503175092; holdout_bonferroni: holdout p=0.8593465681744344 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline OPENING_RANGE over 30m: the mean of engine-minus-OPENING_RANGE directional capture over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with close beyond the 30-minute opening range (zero inside it / before 09:45) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-OPENING_RANGE directional capture over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "OPENING_RANGE", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0012 / -0.0263 / -0.0152
- **Holdout p / BH q**: 0.859 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `cdae3418cd3a1f3f03702b85c02c99283b172f77b639dbf04c5c522317d42ffd`

### UB15 — Engine state beats baseline OPENING_RANGE over 60m

- **Status**: REJECTED (discovery_direction: discovery effect -0.020519905006916146; confirmation_direction: confirmation effect -0.034864990043152425; holdout_direction: holdout effect -0.03307106234612758; holdout_bonferroni: holdout p=0.8992646807138427 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline OPENING_RANGE over 60m: the mean of engine-minus-OPENING_RANGE directional capture over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with close beyond the 30-minute opening range (zero inside it / before 09:45) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-OPENING_RANGE directional capture over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "OPENING_RANGE", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0205 / -0.0349 / -0.0331
- **Holdout p / BH q**: 0.899 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `a0489037b18c548644da498c92dbc585c2851dd8b66d367d74224d22516f0c25`

### UB16 — Engine state beats baseline OPENING_RANGE over 120m

- **Status**: REJECTED (discovery_direction: discovery effect -0.027286213806543617; confirmation_direction: confirmation effect -0.041444589041155284; holdout_direction: holdout effect -0.02599962246820709; holdout_bonferroni: holdout p=0.7403550840722519 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline OPENING_RANGE over 120m: the mean of engine-minus-OPENING_RANGE directional capture over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with close beyond the 30-minute opening range (zero inside it / before 09:45) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-OPENING_RANGE directional capture over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "OPENING_RANGE", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0273 / -0.0414 / -0.0260
- **Holdout p / BH q**: 0.740 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `28c1362d5c46bbc677ef77e9d84c08aae4d52a823d265bad39083354dd6f37fb`

### UB17 — Engine state beats baseline STRUCTURE over 15m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.03403897019243548 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine state beats baseline STRUCTURE over 15m: the mean of engine-minus-STRUCTURE directional capture over 15m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with confirmed HH+HL (+1) / LH+LL (-1) swing structure (2/2 fractals, non-repainting) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-STRUCTURE directional capture over 15m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "STRUCTURE", "horizon": "15m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0250 / 0.0095 / 0.0140
- **Holdout p / BH q**: 0.034 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `945c5b880bab0589bcb22cf21b29fd4e1066821d461ee75f203c9a578246d7ea`

### UB18 — Engine state beats baseline STRUCTURE over 30m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.05745911486664199 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine state beats baseline STRUCTURE over 30m: the mean of engine-minus-STRUCTURE directional capture over 30m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with confirmed HH+HL (+1) / LH+LL (-1) swing structure (2/2 fractals, non-repainting) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-STRUCTURE directional capture over 30m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "STRUCTURE", "horizon": "30m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0365 / 0.0118 / 0.0224
- **Holdout p / BH q**: 0.057 / 0.312
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `97d65a17cd5196160f880313bff49569df1127e866b2deb5792d5e476d442ad4`

### UB19 — Engine state beats baseline STRUCTURE over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.15495761111652118 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine state beats baseline STRUCTURE over 60m: the mean of engine-minus-STRUCTURE directional capture over 60m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with confirmed HH+HL (+1) / LH+LL (-1) swing structure (2/2 fractals, non-repainting) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-STRUCTURE directional capture over 60m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "STRUCTURE", "horizon": "60m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0281 / 0.0349 / 0.0247
- **Holdout p / BH q**: 0.155 / 0.492
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `27ca8df7b807c0b25d5892ef25f88a1aff376f30763f8bc3b8f254e1af6696e6`

### UB20 — Engine state beats baseline STRUCTURE over 120m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4523903415361199 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.125 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine state beats baseline STRUCTURE over 120m: the mean of engine-minus-STRUCTURE directional capture over 120m (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ8: paired per-session comparison with confirmed HH+HL (+1) / LH+LL (-1) swing structure (2/2 fractals, non-repainting) (each bar: (engine direction - baseline direction) x drift-adjusted move; neutral = 0).
- **Measurement**: One observation per eligible session: the SUM over its scored bars of engine-minus-STRUCTURE directional capture over 120m (u) (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"baseline": "STRUCTURE", "horizon": "120m"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0345 / 0.0373 / 0.0043
- **Holdout p / BH q**: 0.452 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `5bcce513a3158259d8924a28458236204dccc326dfe6a938cc01e200bb987f09`

### UE01 — Engine narrative state direction: drift-adjusted move over 15m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.04654847317444229 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.395 vs minimum 0.5)
- **Statement**: Engine narrative state direction: drift-adjusted move over 15m: the mean of state direction x drift-adjusted move (u) over 15m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of state direction x drift-adjusted move (u) over 15m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "15m", "kind": "EDGE"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 1.9358 / 0.9652 / 0.7651
- **Holdout p / BH q**: 0.047 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `a199de8796c923338fdc4be4dc63bef00554d7ce33743bc5a8f604251fedf800`

### UE02 — Engine narrative state direction: drift-adjusted move over 30m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.07009502018376756 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.456 vs minimum 0.5)
- **Statement**: Engine narrative state direction: drift-adjusted move over 30m: the mean of state direction x drift-adjusted move (u) over 30m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of state direction x drift-adjusted move (u) over 30m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "30m", "kind": "EDGE"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 2.7615 / 1.2352 / 1.2589
- **Holdout p / BH q**: 0.070 / 0.355
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `9940a1f22ad2a723668328b348d71b8a44dae7bd319caae6c124761a686602a9`

### UE03 — Engine narrative state direction: drift-adjusted move over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.15085765661655182 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine narrative state direction: drift-adjusted move over 60m: the mean of state direction x drift-adjusted move (u) over 60m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of state direction x drift-adjusted move (u) over 60m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "60m", "kind": "EDGE"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 2.5594 / 2.8477 / 1.4093
- **Holdout p / BH q**: 0.151 / 0.492
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `c9a6de8a95885e397ef711081a8f89cd48b2d3d035d6d750b2996b916cccc722`

### UE04 — Engine narrative state direction: drift-adjusted move over 120m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.045035574592653324 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine narrative state direction: drift-adjusted move over 120m: the mean of state direction x drift-adjusted move (u) over 120m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of state direction x drift-adjusted move (u) over 120m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "120m", "kind": "EDGE"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 3.1031 / 3.8820 / 3.0682
- **Holdout p / BH q**: 0.045 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `9b3fb16fb86e0f80d80a0896941edc112aca264d851884056f1ad4589c9515c7`

### UE05 — Engine narrative state direction: hit excess over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.10594138366818064; holdout_bonferroni: holdout p=0.3876117656723241 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 2/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine narrative state direction: hit excess over 15m: the mean of directional hit minus the discovery base rate of that direction from the same bar (share) over 15m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of directional hit minus the discovery base rate of that direction from the same bar (share) over 15m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "15m", "kind": "HITEX"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1059 / 0.2015 / 0.0404
- **Holdout p / BH q**: 0.388 / 0.893
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `b275190f80a879be9d2f7097866badea421ccd43e0b33f8be6d807bda704c451`

### UE06 — Engine narrative state direction: hit excess over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.005141619116748139; holdout_bonferroni: holdout p=0.11806583325131134 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Engine narrative state direction: hit excess over 30m: the mean of directional hit minus the discovery base rate of that direction from the same bar (share) over 30m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of directional hit minus the discovery base rate of that direction from the same bar (share) over 30m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "30m", "kind": "HITEX"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0051 / 0.2070 / 0.2015
- **Holdout p / BH q**: 0.118 / 0.472
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `4b3b74ba48f5a73ec1dc889ca79346b1b93d8de9baa55cdf5e5fc6ef5b075fc4`

### UE07 — Engine narrative state direction: hit excess over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.0528798727844827 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine narrative state direction: hit excess over 60m: the mean of directional hit minus the discovery base rate of that direction from the same bar (share) over 60m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of directional hit minus the discovery base rate of that direction from the same bar (share) over 60m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "60m", "kind": "HITEX"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1538 / 0.5409 / 0.3166
- **Holdout p / BH q**: 0.053 / 0.309
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `220829d4d410757eff2e7339cd044e4b964331b2025918fd1cde6125de085744`

### UE08 — Engine narrative state direction: hit excess over 120m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.0008137237686257395 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine narrative state direction: hit excess over 120m: the mean of directional hit minus the discovery base rate of that direction from the same bar (share) over 120m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of directional hit minus the discovery base rate of that direction from the same bar (share) over 120m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "120m", "kind": "HITEX"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3596 / 0.5055 / 0.6293
- **Holdout p / BH q**: 0.000814 / 0.062
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `ed53e772d9dc01790ebd877d202ba9002612fe73bce0584941109270a6a32e98`

### UE09 — Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 15m

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.021629253988088605 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 15m: the mean of move in the new state's direction from the entry close (u) over 15m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move in the new state's direction from the entry close (u) over 15m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "15m", "kind": "ENTRY"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4687 / 0.2071 / 0.3115
- **Holdout p / BH q**: 0.022 / 0.295
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `d452a61344d867419828df4f78bf2525f603ad52e6001d56c1897412c10d54ce`

### UE10 — Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 30m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.08669301871219127 vs alpha/m=0.000658 (m=76); holdout_retention: holdout/discovery effect 0.414 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 30m: the mean of move in the new state's direction from the entry close (u) over 30m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move in the new state's direction from the entry close (u) over 30m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "30m", "kind": "ENTRY"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.6183 / 0.2702 / 0.2562
- **Holdout p / BH q**: 0.087 / 0.388
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `7617ce52b5322b1c82228e26b0c35155d0cc4502ea12415ac632fff1135a79f4`

### UE11 — Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 60m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.16760249645413505 vs alpha/m=0.000658 (m=76))
- **Statement**: Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 60m: the mean of move in the new state's direction from the entry close (u) over 60m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move in the new state's direction from the entry close (u) over 60m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "60m", "kind": "ENTRY"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4556 / 0.4798 / 0.2356
- **Holdout p / BH q**: 0.168 / 0.510
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `7478ca76a92ce777833e9cfc2e5fd9c35c486f0f26a7cbdf2c1ebea046819b9a`

### UE12 — Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 120m

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.18372590611301196 vs alpha/m=0.000658 (m=76); walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Engine new BULLISH / BEARISH interpretation: drift-adjusted move over 120m: the mean of move in the new state's direction from the entry close (u) over 120m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move in the new state's direction from the entry close (u) over 120m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "120m", "kind": "ENTRY"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4709 / 0.2734 / 0.2814
- **Holdout p / BH q**: 0.184 / 0.537
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `7f26a5045a3d58431881af57bb41051847a80e7e7fb2f55ad3ed2a712e52a8cb`

### UE13 — Engine move to TRANSITIONING: move against the previous state over 15m

- **Status**: REJECTED (discovery_direction: discovery effect -0.25953710546316977; holdout_direction: holdout effect -0.24125359776985286; holdout_bonferroni: holdout p=0.9639265561895305 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine move to TRANSITIONING: move against the previous state over 15m: the mean of move against the previous state's direction from the transition close (u) over 15m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move against the previous state's direction from the transition close (u) over 15m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "15m", "kind": "TRANSITION"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.2595 / 0.0917 / -0.2413
- **Holdout p / BH q**: 0.964 / 0.998
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `a897ef309de49dd306d782b81796271330a3b9117e4e5a2a8458fc76ac8c5788`

### UE14 — Engine move to TRANSITIONING: move against the previous state over 30m

- **Status**: REJECTED (discovery_direction: discovery effect -0.24865779104340083; confirmation_direction: confirmation effect -0.07607443867791631; holdout_direction: holdout effect -0.21691921111438459; holdout_bonferroni: holdout p=0.8739458747775988 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine move to TRANSITIONING: move against the previous state over 30m: the mean of move against the previous state's direction from the transition close (u) over 30m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move against the previous state's direction from the transition close (u) over 30m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "30m", "kind": "TRANSITION"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.2487 / -0.0761 / -0.2169
- **Holdout p / BH q**: 0.874 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `dbbfd942f7c3be58fde96c1020d7f1fd4778caa952acbdab1f6a0774ee955e5a`

### UE15 — Engine move to TRANSITIONING: move against the previous state over 60m

- **Status**: REJECTED (discovery_direction: discovery effect -0.17018459712921938; confirmation_direction: confirmation effect -0.257755617315791; holdout_direction: holdout effect -0.26364492123821043; holdout_bonferroni: holdout p=0.8626045348842262 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine move to TRANSITIONING: move against the previous state over 60m: the mean of move against the previous state's direction from the transition close (u) over 60m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move against the previous state's direction from the transition close (u) over 60m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "60m", "kind": "TRANSITION"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1702 / -0.2578 / -0.2636
- **Holdout p / BH q**: 0.863 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `5f14c7c0f08f2c546ab5beba90b4ab8533fa2a0e3e67c799eafaaeb0df036586`

### UE16 — Engine move to TRANSITIONING: move against the previous state over 120m

- **Status**: REJECTED (discovery_direction: discovery effect -0.335309138099343; confirmation_direction: confirmation effect -0.5887043090132917; holdout_direction: holdout effect -0.3396650495097231; holdout_bonferroni: holdout p=0.8834224481376826 vs alpha/m=0.000658 (m=76); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 0/4 parameter variants hold the direction in the holdout)
- **Statement**: Engine move to TRANSITIONING: move against the previous state over 120m: the mean of move against the previous state's direction from the transition close (u) over 120m is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Motivation**: M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the direction of the move that follows?
- **Measurement**: One observation per eligible session: the SUM over its scored bars of move against the previous state's direction from the transition close (u) over 120m (0 when it never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West HAC standard errors over the session series; every bar's direction uses bars 0..t only and the outcome runs from the close of bar t to the close of bar t + H (t + H <= 74).
- **Parameters**: `{"horizon": "120m", "kind": "TRANSITION"}`; sensitivity: `[{"half_life": 2.0}, {"half_life": 5.0}, {"entry_q": 0.6}, {"entry_q": 0.8}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.3353 / -0.5887 / -0.3397
- **Holdout p / BH q**: 0.883 / 0.996
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `a6f3d26e1fb8eaaa5deb31f1325281ab2ced4d0eb2cb9ae96d2226f91443dc7a`
