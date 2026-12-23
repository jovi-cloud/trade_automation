# QORVEX M3.6 hypothesis catalogue

Run `D-7a9c6cfede9d`; m = 133; Bonferroni alpha/m = 0.000376. Every hypothesis was registered (definition + fingerprint) before any confirmation or holdout evaluation; model parameters were frozen on discovery sessions before registration.

## Domain R: Early-session direction: opening windows, first / subsequent candles and opening context

### RC01 — second candle closes beyond the first candle's extreme in its direction -> first-candle-oriented move to NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.43171841827602697 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.179 vs minimum 0.5)
- **Statement**: second candle closes beyond the first candle's extreme in its direction -> first-candle-oriented move to NOON: second candle closes beyond the first candle's extreme in its direction predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second candle closes beyond the first candle's extreme in its direction; outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_CONTINUATION", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.3913 / -0.2599 / -0.0702
- **Holdout p / BH q**: 0.432 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `097dbd5e746e90f593eb767dc0eff479d37ee7cc09c7032aacfdb5ce020c69da`

### RC02 — second candle closes beyond the first candle's extreme in its direction -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.12307009262598376; holdout_direction: holdout effect -0.05265044704534198; holdout_bonferroni: holdout p=0.5347566258379424 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.066 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: second candle closes beyond the first candle's extreme in its direction -> first-candle-oriented move to CLOSE: second candle closes beyond the first candle's extreme in its direction predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second candle closes beyond the first candle's extreme in its direction; outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_CONTINUATION", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.7926 / 0.1231 / 0.0527
- **Holdout p / BH q**: 0.535 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `9e4b37bff91764880a9cfd895c3733717b2186b8b4bb08b266d23f059f9fb86c`

### RC03 — second candle closes beyond the first candle's opposite extreme -> first-candle-oriented move to NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.12377292056958086 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: second candle closes beyond the first candle's opposite extreme -> first-candle-oriented move to NOON: second candle closes beyond the first candle's opposite extreme predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second candle closes beyond the first candle's opposite extreme; outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_FAILURE", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3020 / 0.1764 / 0.8249
- **Holdout p / BH q**: 0.124 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `c18ea8a8947078c468e94cac645b564ecfaf6cc066168528e4907ab1775c5f36`

### RC04 — second candle closes beyond the first candle's opposite extreme -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.8344946689070619; holdout_bonferroni: holdout p=0.37054674131844395 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: second candle closes beyond the first candle's opposite extreme -> first-candle-oriented move to CLOSE: second candle closes beyond the first candle's opposite extreme predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second candle closes beyond the first candle's opposite extreme; outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_FAILURE", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4488 / -0.8345 / 0.3553
- **Holdout p / BH q**: 0.371 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `4ced561ee9ba8b7b0cb21d225deb82ee2d7d297b63fb241e691ad2137f74930b`

### RC05 — second candle pierces the first candle's extreme but closes back inside (failed breakout) -> first-candle-oriented move to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.06438199923035888; holdout_direction: holdout effect -0.22119263172398834; holdout_bonferroni: holdout p=0.742594612904413 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.565 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: second candle pierces the first candle's extreme but closes back inside (failed breakout) -> first-candle-oriented move to NOON: second candle pierces the first candle's extreme but closes back inside (failed breakout) predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second candle pierces the first candle's extreme but closes back inside (failed breakout); outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_PIERCE_REJECT", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3918 / -0.0644 / -0.2212
- **Holdout p / BH q**: 0.743 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `8bb277bd1d5ebd82fe92932e84ca7c030f5547b13e300690196d8a4bef096389`

### RC06 — second candle pierces the first candle's extreme but closes back inside (failed breakout) -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.78489872637236; holdout_bonferroni: holdout p=0.9366403631929814 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -2.280 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: second candle pierces the first candle's extreme but closes back inside (failed breakout) -> first-candle-oriented move to CLOSE: second candle pierces the first candle's extreme but closes back inside (failed breakout) predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second candle pierces the first candle's extreme but closes back inside (failed breakout); outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_PIERCE_REJECT", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3442 / 0.0575 / -0.7849
- **Holdout p / BH q**: 0.937 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `447ee35c8c253b8fd4637d0ff5969c4c90257eb2554ab76b88b3d760c847f919`

### RC07 — log(second-candle range / first-candle range) -> first-candle-oriented move to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.06929330243736626; holdout_bonferroni: holdout p=0.21545253663198016 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: log(second-candle range / first-candle range) -> first-candle-oriented move to NOON: log(second-candle range / first-candle range) predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: log(second-candle range / first-candle range); outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_RANGE_EXPANSION", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.2622 / 0.0693 / -0.3028
- **Holdout p / BH q**: 0.215 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS
- **Fingerprint**: `f37dafde3070d9848e0f81eea4d905eca55037b3429bf9ff9d671ca9102ca037`

### RC08 — log(second-candle range / first-candle range) -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4061259285827126 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.291 vs minimum 0.5)
- **Statement**: log(second-candle range / first-candle range) -> first-candle-oriented move to CLOSE: log(second-candle range / first-candle range) predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: log(second-candle range / first-candle range); outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_RANGE_EXPANSION", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.5088 / -0.7448 / -0.1480
- **Holdout p / BH q**: 0.406 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `8ab29abe91480ca290cba97d7f1eadb77387c6fc142cd742c122c8a4421bcd4e`

### RC09 — second-candle rejection wick against the first candle's direction (u) -> first-candle-oriented move to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.08272847599540493; holdout_bonferroni: holdout p=0.5427359363653101 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.427 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: second-candle rejection wick against the first candle's direction (u) -> first-candle-oriented move to NOON: second-candle rejection wick against the first candle's direction (u) predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second-candle rejection wick against the first candle's direction (u); outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_REJECTION_WICK_U", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1938 / -0.2614 / 0.0827
- **Holdout p / BH q**: 0.543 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `76911d4e33a65007eb1385deaf3542084d42085e4154c305a6b774bd1d45c9bd`

### RC10 — second-candle rejection wick against the first candle's direction (u) -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.2602646167555821; holdout_bonferroni: holdout p=0.6288079201267495 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -2.660 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: second-candle rejection wick against the first candle's direction (u) -> first-candle-oriented move to CLOSE: second-candle rejection wick against the first candle's direction (u) predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: second-candle rejection wick against the first candle's direction (u); outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B1_REJECTION_WICK_U", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0978 / -0.6251 / 0.2603
- **Holdout p / BH q**: 0.629 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `5caaf73bd4d55e9e35471a69c0e249cd715edcffbd2f608deb12d0bd6416b1fa`

### RC11 — number of the first three candles in the first candle's colour -> first-candle-oriented move to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.0038494594036351886; holdout_bonferroni: holdout p=0.5063026338445449 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.128 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: number of the first three candles in the first candle's colour -> first-candle-oriented move to NOON: number of the first three candles in the first candle's colour predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: number of the first three candles in the first candle's colour; outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B2_CONSECUTIVE", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0301 / -0.2644 / 0.0038
- **Holdout p / BH q**: 0.506 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `b322d6037c289de1e580abebf9f88e551f57be4d8475fcee58afe4dbe61d2e75`

### RC12 — number of the first three candles in the first candle's colour -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.17141478076025166; holdout_bonferroni: holdout p=0.47114559010387963 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.075 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: number of the first three candles in the first candle's colour -> first-candle-oriented move to CLOSE: number of the first three candles in the first candle's colour predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: number of the first three candles in the first candle's colour; outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B2_CONSECUTIVE", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3059 / -0.1714 / 0.0230
- **Holdout p / BH q**: 0.471 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `4df55d3b6899dabd2eea4c1c5564d4a4bc70f74e4b0fba0ba5558576f46038ae`

### RC13 — third candle closes beyond the 10-minute opening range in the first candle's direction -> first-candle-oriented move to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.5086747904069407; holdout_bonferroni: holdout p=0.8517320529005219 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -21.212 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: third candle closes beyond the 10-minute opening range in the first candle's direction -> first-candle-oriented move to NOON: third candle closes beyond the 10-minute opening range in the first candle's direction predicts move to NOON oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: third candle closes beyond the 10-minute opening range in the first candle's direction; outcome: move to NOON oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B2_OR10_ACCEPT", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0240 / -0.5704 / 0.5087
- **Holdout p / BH q**: 0.852 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3f673d42af35dc25f365c81e9bf4e19ba53e47ea4ca898f9b90a869f07f87ebb`

### RC14 — third candle closes beyond the 10-minute opening range in the first candle's direction -> first-candle-oriented move to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.6676585329178578; holdout_bonferroni: holdout p=0.8516894802289293 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -3.890 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: third candle closes beyond the 10-minute opening range in the first candle's direction -> first-candle-oriented move to CLOSE: third candle closes beyond the 10-minute opening range in the first candle's direction predicts move to CLOSE oriented by the first candle (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: third candle closes beyond the 10-minute opening range in the first candle's direction; outcome: move to CLOSE oriented by the first candle (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "B2_OR10_ACCEPT", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1716 / -0.3323 / 0.6677
- **Holdout p / BH q**: 0.852 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `b7eb3919be2862963bcf0d4cc7b79eee96bf85d36d3ba00380b35c2aff575e8e`

### RF01 — first-candle signed body / range -> move from 09:20 to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.17334667995844516; holdout_bonferroni: holdout p=0.71476526971911 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.384 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: first-candle signed body / range -> move from 09:20 to NOON: first-candle signed body / range predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle signed body / range; outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_BODY_RATIO", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4509 / 0.0645 / -0.1733
- **Holdout p / BH q**: 0.715 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `9adb5efeeab67808923b37cfd5b52635932b38ef4c40dd0807d8db4c777f1398`

### RF02 — first-candle signed body / range -> move from 09:20 to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.6122678592135411; holdout_bonferroni: holdout p=0.9003365486387503 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.713 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: first-candle signed body / range -> move from 09:20 to CLOSE: first-candle signed body / range predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle signed body / range; outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_BODY_RATIO", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.8591 / 0.5521 / -0.6123
- **Holdout p / BH q**: 0.900 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `a6a38bf33c3090d3ef27bbe9b67247727c96c7eaf5bff5d463ae0589404fa69a`

### RF03 — first-candle signed body (u) -> move from 09:20 to NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.287456903131066 vs alpha/m=0.000376 (m=133); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: first-candle signed body (u) -> move from 09:20 to NOON: first-candle signed body (u) predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle signed body (u); outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_BODY_U", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0398 / 0.0572 / 0.0795
- **Holdout p / BH q**: 0.287 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `934b3593683df34d86f622cdb71c7b88f8c4ff577a252f7d36179c3281d73b87`

### RF04 — first-candle signed body (u) -> move from 09:20 to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.012373518327127388; holdout_bonferroni: holdout p=0.5300248187928661 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.055 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: first-candle signed body (u) -> move from 09:20 to CLOSE: first-candle signed body (u) predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle signed body (u); outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_BODY_U", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2254 / 0.1910 / -0.0124
- **Holdout p / BH q**: 0.530 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `6f8c432f584687bb9f69f1202826e53033fb4f8fd5826ff40ffb24d8bbed7e17`

### RF05 — first-candle close location minus 0.5 -> move from 09:20 to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.4835013504281576; holdout_bonferroni: holdout p=0.8169137127288959 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.923 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: first-candle close location minus 0.5 -> move from 09:20 to NOON: first-candle close location minus 0.5 predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle close location minus 0.5; outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_CLOSE_LOCATION", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.5238 / 0.3322 / -0.4835
- **Holdout p / BH q**: 0.817 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `501e8931e334233e5508c5f184d5671d118602c90a6ee954c40d5a23dc591a00`

### RF06 — first-candle close location minus 0.5 -> move from 09:20 to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -1.7524180303457195; holdout_bonferroni: holdout p=0.9820137930849189 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -3.790 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: first-candle close location minus 0.5 -> move from 09:20 to CLOSE: first-candle close location minus 0.5 predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle close location minus 0.5; outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_CLOSE_LOCATION", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4624 / 1.6890 / -1.7524
- **Holdout p / BH q**: 0.982 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `bb2795b8d3c07ae82658068632c4330da0b0b6b0fa518966c2a36bf0f14a9af2`

### RF07 — first-candle direction (+1 / -1) -> move from 09:20 to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.021041170974684605; holdout_direction: holdout effect -0.04321448619454867; holdout_bonferroni: holdout p=0.5959765406039375 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.144 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: first-candle direction (+1 / -1) -> move from 09:20 to NOON: first-candle direction (+1 / -1) predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle direction (+1 / -1); outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_DIRECTION", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2996 / -0.0210 / -0.0432
- **Holdout p / BH q**: 0.596 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `c7fae36286921a2dac5ca28d0080c93b4455c7bac2ced05f6d37207bb44562e3`

### RF08 — first-candle direction (+1 / -1) -> move from 09:20 to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.214334598583121; holdout_bonferroni: holdout p=0.7901307596364493 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.404 vs minimum 0.5)
- **Statement**: first-candle direction (+1 / -1) -> move from 09:20 to CLOSE: first-candle direction (+1 / -1) predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle direction (+1 / -1); outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_DIRECTION", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.5300 / 0.2443 / -0.2143
- **Holdout p / BH q**: 0.790 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `2eeebd57b17360af2f16b199b1886f0fcbc3aa9a1c8d29080f7234c19f065f26`

### RF09 — first-candle lower wick (u) -> move from 09:20 to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.07930771060108671; holdout_direction: holdout effect -0.7254894122996884; holdout_bonferroni: holdout p=0.9480131318950764 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -6.238 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction)
- **Statement**: first-candle lower wick (u) -> move from 09:20 to NOON: first-candle lower wick (u) predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle lower wick (u); outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_LOWER_WICK_U", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1163 / -0.0793 / -0.7255
- **Holdout p / BH q**: 0.948 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `0ead857098945e12f53291c86128d9a3ec5acef4ed85e1823ad27d8d0885dc4f`

### RF10 — first-candle lower wick (u) -> move from 09:20 to CLOSE

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.33182968624748044; holdout_bonferroni: holdout p=0.009091008721152588 vs alpha/m=0.000376 (m=133))
- **Statement**: first-candle lower wick (u) -> move from 09:20 to CLOSE: first-candle lower wick (u) predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle lower wick (u); outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_LOWER_WICK_U", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1876 / 0.3318 / -1.1273
- **Holdout p / BH q**: 0.009 / 0.377
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `aca3ddc286929973f8587b637f0903723210d77d3045738440a3306e2eace2c3`

### RF11 — first-candle range (u) signed by its direction -> move from 09:20 to NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2908968838920451 vs alpha/m=0.000376 (m=133); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: first-candle range (u) signed by its direction -> move from 09:20 to NOON: first-candle range (u) signed by its direction predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle range (u) signed by its direction; outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_RANGE_DIR_U", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0419 / 0.0300 / 0.0479
- **Holdout p / BH q**: 0.291 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `6bde746340a3bd1efdbb763892c0701f5b2d581deb0c753709d4cb25f243016d`

### RF12 — first-candle range (u) signed by its direction -> move from 09:20 to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.47408810080042696 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.041 vs minimum 0.5)
- **Statement**: first-candle range (u) signed by its direction -> move from 09:20 to CLOSE: first-candle range (u) signed by its direction predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle range (u) signed by its direction; outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_RANGE_DIR_U", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1637 / 0.1381 / 0.0067
- **Holdout p / BH q**: 0.474 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `afba26d012c44d1f517a75bfb12d7a829ff26c0025732c22b678e2cb78ba2730`

### RF13 — first-candle upper wick (u) -> move from 09:20 to NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4601254039437094 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.113 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: first-candle upper wick (u) -> move from 09:20 to NOON: first-candle upper wick (u) predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle upper wick (u); outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_UPPER_WICK_U", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2181 / 0.0067 / 0.0247
- **Holdout p / BH q**: 0.460 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `de4c17d08279ba2bae0adafd6f455a11294831864cc691440c167c13a18fb5b5`

### RF14 — first-candle upper wick (u) -> move from 09:20 to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.1992363694538825; holdout_bonferroni: holdout p=0.24461943414201634 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.269 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: first-candle upper wick (u) -> move from 09:20 to CLOSE: first-candle upper wick (u) predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle upper wick (u); outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "FC_UPPER_WICK_U", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 1.0832 / -0.1992 / 0.2918
- **Holdout p / BH q**: 0.245 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS
- **Fingerprint**: `bc4db026b8ea0a156cdcdf70f3c6a2ac84b00acb67ee1b2ed2a83821d3813d4d`

### RF15 — opening gap (u) -> move from 09:20 to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.04260922759136367; holdout_bonferroni: holdout p=0.8973236037856623 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -2.115 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: opening gap (u) -> move from 09:20 to NOON: opening gap (u) predicts drift-adjusted move to NOON (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: opening gap (u); outcome: drift-adjusted move to NOON (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "GAP_U", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0201 / -0.0370 / 0.0426
- **Holdout p / BH q**: 0.897 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `4dd3882e8fbfa21373c28c75f1e7de19d44abb8b71b9e4d099ebaf45f79d1868`

### RF16 — opening gap (u) -> move from 09:20 to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.03716898805381413; holdout_bonferroni: holdout p=0.7116585564070717 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.452 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: opening gap (u) -> move from 09:20 to CLOSE: opening gap (u) predicts drift-adjusted move to CLOSE (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: opening gap (u); outcome: drift-adjusted move to CLOSE (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "GAP_U", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0823 / -0.0005 / 0.0372
- **Holdout p / BH q**: 0.712 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `e224bceb364a73fa84d01bc56885c2394d1b8c4549e9d013bf55d5c028557466`

### RW01 — Model A (first 5-minute candle direction): captured movement to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.02537691351687996; holdout_direction: holdout effect -0.07005752937276613; holdout_bonferroni: holdout p=0.6559151278114151 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.242 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model A (first 5-minute candle direction): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "A", "spec": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2896 / -0.0254 / -0.0701
- **Holdout p / BH q**: 0.656 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `ac9b0599e62e7f7ab9b55c5d00b9abef7365bac67d19621c737814781b6e390a`

### RW02 — Model A (first 5-minute candle direction): lock-decision hit excess to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.000197604864373063; holdout_direction: holdout effect -0.033464679344412065; holdout_bonferroni: holdout p=0.9727071475237354 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.645 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model A (first 5-minute candle direction): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "A", "spec": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0519 / -0.0002 / -0.0335
- **Holdout p / BH q**: 0.973 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `969864e4d8ebc0683d4c2658bdac8b30e26c176350613c78fdb83527109f580b`

### RW03 — Model A (first 5-minute candle direction): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.18845919614532533; holdout_direction: holdout effect -0.05795436932585764; holdout_bonferroni: holdout p=0.6149087918815186 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.181 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model A (first 5-minute candle direction): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "A", "spec": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3204 / -0.1885 / -0.0580
- **Holdout p / BH q**: 0.615 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `0336bea578f124857a9ea3fedcb02dc1d45bfa5134305f6abefec0bc41f5c11a`

### RW04 — Model A (first 5-minute candle direction): lock-decision hit excess to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.0038807399753268326; holdout_direction: holdout effect -0.028107677938843965; holdout_bonferroni: holdout p=0.9408508365860797 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.496 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model A (first 5-minute candle direction): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "A", "spec": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0567 / -0.0039 / -0.0281
- **Holdout p / BH q**: 0.941 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3c3e7195eb8d47a04788631964f8e6a29d77cf2cbf7025c6771668573e33eef7`

### RW05 — Model A (first 5-minute candle direction): captured movement to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.2657828621403437; holdout_bonferroni: holdout p=0.8455851904351597 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.519 vs minimum 0.5)
- **Statement**: Model A (first 5-minute candle direction): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "A", "spec": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.5123 / 0.2402 / -0.2658
- **Holdout p / BH q**: 0.846 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `240218baf12dc48a20f06b6449198df866f4009c743bd54a7c17fb9cadc0e296`

### RW06 — Model A (first 5-minute candle direction): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.02229382084256716; holdout_bonferroni: holdout p=0.8993987660379108 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.550 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model A (first 5-minute candle direction): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "A", "spec": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0406 / 0.0111 / -0.0223
- **Holdout p / BH q**: 0.899 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `09e12d65af6a1db007d122123cb7f04e6d87c0620b1611f24a1c25322c3bcea1`

### RW07 — Model C (first 10 minutes direction): captured movement to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.1539477864039503; holdout_direction: holdout effect -0.12681172948829264; holdout_bonferroni: holdout p=0.7749108847197974 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.994 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Model C (first 10 minutes direction): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "C", "spec": {"W": 2, "dead": 0.0, "kind": "window", "name": "C"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1276 / -0.1539 / -0.1268
- **Holdout p / BH q**: 0.775 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `4654a6413d30b609829936fefb60c1419dd2df2a2954cd52d6ff47d405ad1651`

### RW08 — Model C (first 10 minutes direction): lock-decision hit excess to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.006298655051891857; holdout_direction: holdout effect -0.012959595903772936; holdout_bonferroni: holdout p=0.7849003590481386 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.453 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model C (first 10 minutes direction): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "C", "spec": {"W": 2, "dead": 0.0, "kind": "window", "name": "C"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0286 / -0.0063 / -0.0130
- **Holdout p / BH q**: 0.785 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `ee48ef9d0a8e15f4f09299ae55d9a8b718461f524a2a861a190254476b18c371`

### RW09 — Model C (first 10 minutes direction): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2721179739593308; holdout_direction: holdout effect -0.03757662362909715; holdout_bonferroni: holdout p=0.5808840291006016 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.183 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Model C (first 10 minutes direction): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "C", "spec": {"W": 2, "dead": 0.0, "kind": "window", "name": "C"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2052 / -0.2721 / -0.0376
- **Holdout p / BH q**: 0.581 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `fa3e5eef73553f076eb1fae308f0ce3788838a2d2a28c4737efb4e3623339c5c`

### RW10 — Model C (first 10 minutes direction): lock-decision hit excess to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.017121638144325654; holdout_direction: holdout effect -0.013122627067594383; holdout_bonferroni: holdout p=0.7779910054803312 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.388 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model C (first 10 minutes direction): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "C", "spec": {"W": 2, "dead": 0.0, "kind": "window", "name": "C"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0338 / -0.0171 / -0.0131
- **Holdout p / BH q**: 0.778 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3342645c900210f9b950da4914dc6eee2a84ac9dba59c8c8a53a864727f0037f`

### RW11 — Model C (first 10 minutes direction): captured movement to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.17499623853505653; holdout_bonferroni: holdout p=0.7595739002300632 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.768 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model C (first 10 minutes direction): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "C", "spec": {"W": 2, "dead": 0.0, "kind": "window", "name": "C"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2280 / 0.0202 / -0.1750
- **Holdout p / BH q**: 0.760 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `ad9bf0a85b8f53ed3a5ed1ebf11ec6bd7515493d9ab0eb7061b2fbf9b0c09fad`

### RW12 — Model C (first 10 minutes direction): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.48377434029675553 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.044 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model C (first 10 minutes direction): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "C", "spec": {"W": 2, "dead": 0.0, "kind": "window", "name": "C"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0157 / 0.0054 / 0.0007
- **Holdout p / BH q**: 0.484 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `71cb73fc792af53386c59844a4fc60a65e838a3b5c99a34b46afe14d339378fc`

### RW13 — Model D (first 15 minutes direction): captured movement to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.01805845016230941; holdout_direction: holdout effect -0.13293741231559925; holdout_bonferroni: holdout p=0.8020512028753612 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.368 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model D (first 15 minutes direction): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "D", "spec": {"W": 3, "dead": 0.0, "kind": "window", "name": "D"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0972 / -0.0181 / -0.1329
- **Holdout p / BH q**: 0.802 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `a6a205d8848b10d3e3662a3b1e679778ca4e437820ddb30860aaa71fa4eb9ccd`

### RW14 — Model D (first 15 minutes direction): lock-decision hit excess to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.006134635513932503; holdout_bonferroni: holdout p=0.6392864398253407 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.243 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model D (first 15 minutes direction): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "D", "spec": {"W": 3, "dead": 0.0, "kind": "window", "name": "D"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0253 / 0.0020 / -0.0061
- **Holdout p / BH q**: 0.639 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `280610a1bd52bd6990cf874be952ccd5dd50c7b7fe6bbd994dcf549cffd3acfc`

### RW15 — Model D (first 15 minutes direction): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.167108827460569; holdout_direction: holdout effect -0.04822857514281177; holdout_bonferroni: holdout p=0.6077311705217401 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.197 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model D (first 15 minutes direction): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "D", "spec": {"W": 3, "dead": 0.0, "kind": "window", "name": "D"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.2448 / -0.1671 / -0.0482
- **Holdout p / BH q**: 0.608 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `1f175403d9b90b5ec3ac4dbacb0aeef53e3ab1d47046a329baee2dc6b5df00ca`

### RW16 — Model D (first 15 minutes direction): lock-decision hit excess to 13:00

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.2851712990450664 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.274 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model D (first 15 minutes direction): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "D", "spec": {"W": 3, "dead": 0.0, "kind": "window", "name": "D"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0376 / 0.0043 / 0.0103
- **Holdout p / BH q**: 0.285 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `fa2fc9581cfa9376b5af394415c0e0857bfc0852deb16d35b4a2b2aae7d94451`

### RW17 — Model D (first 15 minutes direction): captured movement to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -8.031732667604082e-06; holdout_direction: holdout effect -0.1580166867270798; holdout_bonferroni: holdout p=0.7382788039469388 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.382 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model D (first 15 minutes direction): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "D", "spec": {"W": 3, "dead": 0.0, "kind": "window", "name": "D"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.4131 / -8.03e-06 / -0.1580
- **Holdout p / BH q**: 0.738 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `1687501abbed54f7a2450b8d59f3f74d60994c1de5caf3a227635000697dbac6`

### RW18 — Model D (first 15 minutes direction): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.00385213056850512; holdout_bonferroni: holdout p=0.5872764251800656 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.107 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model D (first 15 minutes direction): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "D", "spec": {"W": 3, "dead": 0.0, "kind": "window", "name": "D"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0359 / 0.0024 / -0.0039
- **Holdout p / BH q**: 0.587 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `840faacafe912751b506bd383269d9bafe5d90342d530efb446b66a0aadb03b0`

### RW19 — Model E (first 20 minutes direction): captured movement to NOON

- **Status**: REJECTED (discovery_direction: discovery effect -0.029896913897828455; confirmation_direction: confirmation effect -0.12075518973782355; holdout_direction: holdout effect -0.10870355580094337; holdout_bonferroni: holdout p=0.7701713445520719 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model E (first 20 minutes direction): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "E", "spec": {"W": 4, "dead": 0.0, "kind": "window", "name": "E"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0299 / -0.1208 / -0.1087
- **Holdout p / BH q**: 0.770 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `6a3a21aae68c485348c47af65f9197ee42f98272f8818cc89d6adb2e00651045`

### RW20 — Model E (first 20 minutes direction): lock-decision hit excess to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.008822233840656375; holdout_direction: holdout effect -0.01690734487630817; holdout_bonferroni: holdout p=0.849218795137181 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.232 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model E (first 20 minutes direction): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "E", "spec": {"W": 4, "dead": 0.0, "kind": "window", "name": "E"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0137 / -0.0088 / -0.0169
- **Holdout p / BH q**: 0.849 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `ec142622a676e2a80cac64a730fed881ce7c05d474e5726002632db913f093bc`

### RW21 — Model E (first 20 minutes direction): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2502783719201111; holdout_direction: holdout effect -0.08301685967786666; holdout_bonferroni: holdout p=0.6923398752110985 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.111 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model E (first 20 minutes direction): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "E", "spec": {"W": 4, "dead": 0.0, "kind": "window", "name": "E"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0747 / -0.2503 / -0.0830
- **Holdout p / BH q**: 0.692 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `ad9c3595220d53fadc5938ae171fb024a8feee3d63a2c4ffc51ca1193daf1669`

### RW22 — Model E (first 20 minutes direction): lock-decision hit excess to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.00687911934098781; holdout_direction: holdout effect -0.00047435621111895554; holdout_bonferroni: holdout p=0.5110214398084016 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.018 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model E (first 20 minutes direction): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "E", "spec": {"W": 4, "dead": 0.0, "kind": "window", "name": "E"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0259 / -0.0069 / -0.0005
- **Holdout p / BH q**: 0.511 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `c2ea6dff8f55231262324debee59df38ef004d14a193e62e2077160424e0e896`

### RW23 — Model E (first 20 minutes direction): captured movement to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.09924271037800489; holdout_bonferroni: holdout p=0.670126701151278 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.567 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model E (first 20 minutes direction): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "E", "spec": {"W": 4, "dead": 0.0, "kind": "window", "name": "E"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1751 / 0.1078 / -0.0992
- **Holdout p / BH q**: 0.670 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `2efc794c858c7cc20933552bf5cc79bd7ca0afe47a0dd45b1b2f318974acecc6`

### RW24 — Model E (first 20 minutes direction): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.002988904670059928; holdout_bonferroni: holdout p=0.5778123216270755 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.155 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model E (first 20 minutes direction): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "E", "spec": {"W": 4, "dead": 0.0, "kind": "window", "name": "E"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0193 / 0.0018 / -0.0030
- **Holdout p / BH q**: 0.578 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `e2c7b04bac19955316ebf06f83054c48b7d143bdee0f1efcf6849045fa5f5206`

### RW25 — Model F (first 30 minutes direction): captured movement to NOON

- **Status**: REJECTED (discovery_direction: discovery effect -0.10070296546129305; confirmation_direction: confirmation effect -0.07146286592973625; holdout_direction: holdout effect -0.03597447398009828; holdout_bonferroni: holdout p=0.6017413061479764 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Model F (first 30 minutes direction): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "F", "spec": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,345 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.1007 / -0.0715 / -0.0360
- **Holdout p / BH q**: 0.602 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `9606786b0157c9048153bf43fada7ae9bca4eee65d973eea6b4ff8fc05352aa1`

### RW26 — Model F (first 30 minutes direction): lock-decision hit excess to NOON

- **Status**: REJECTED (discovery_direction: discovery effect -0.0008312565718118323; confirmation_direction: confirmation effect -0.0064372529081535715; holdout_bonferroni: holdout p=0.344858507610708 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model F (first 30 minutes direction): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "F", "spec": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,345 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.0008 / -0.0064 / 0.0070
- **Holdout p / BH q**: 0.345 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `ca01f16aee35ddb8d7d5ef4b9c55827fcedefd15077ac899c349cc3b9a9f9d8c`

### RW27 — Model F (first 30 minutes direction): captured movement to 13:00

- **Status**: REJECTED (discovery_direction: discovery effect -0.026247076234875943; confirmation_direction: confirmation effect -0.07637762225271746; holdout_bonferroni: holdout p=0.49767094272250934 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model F (first 30 minutes direction): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "F", "spec": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,345 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.0262 / -0.0764 / 0.0010
- **Holdout p / BH q**: 0.498 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `483876279198bd4762b7f93ff308c1c3d066d81b366dc463ade85c5ca7eeb378`

### RW28 — Model F (first 30 minutes direction): lock-decision hit excess to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.01449651241136942; holdout_bonferroni: holdout p=0.18933170573008584 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model F (first 30 minutes direction): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "F", "spec": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,345 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0169 / -0.0145 / 0.0152
- **Holdout p / BH q**: 0.189 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3edc64761377c6aba742da70a0361e90806110e297a71678c284d64cec73a6df`

### RW29 — Model F (first 30 minutes direction): captured movement to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.32808067425821824 vs alpha/m=0.000376 (m=133))
- **Statement**: Model F (first 30 minutes direction): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "F", "spec": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,345 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0573 / 0.5029 / 0.1039
- **Holdout p / BH q**: 0.328 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `614773e3492644294ff8d7c62ce6171b2b558aa54f47a1472f712a142bdd4b7d`

### RW30 — Model F (first 30 minutes direction): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.12185745418163493 vs alpha/m=0.000376 (m=133); subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model F (first 30 minutes direction): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "F", "spec": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,345 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.0154 / 0.0465 / 0.0202
- **Holdout p / BH q**: 0.122 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `33add769d0290d64fd7dfa28d7a8ec59d46cbc840c02deda85276b5eee564e3b`

### RX01 — Context: gap of at least 0.25% in the 15-minute direction -> 15-minute-direction move to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.3481703724498005; holdout_bonferroni: holdout p=0.060029857635923056 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Context: gap of at least 0.25% in the 15-minute direction -> 15-minute-direction move to NOON: gap of at least 0.25% in the 15-minute direction predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: gap of at least 0.25% in the 15-minute direction; outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_GAP_ALIGNED", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.3912 / -0.3482 / 0.7496
- **Holdout p / BH q**: 0.060 / 0.887
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS
- **Fingerprint**: `491f09212542fa9f35155757af28842de4bc723530c81c8cd0b894523b0c775a`

### RX02 — Context: gap of at least 0.25% in the 15-minute direction -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.06642464466172299; holdout_bonferroni: holdout p=0.20676016768286115 vs alpha/m=0.000376 (m=133))
- **Statement**: Context: gap of at least 0.25% in the 15-minute direction -> 15-minute-direction move to CLOSE: gap of at least 0.25% in the 15-minute direction predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: gap of at least 0.25% in the 15-minute direction; outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_GAP_ALIGNED", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.8069 / -0.0664 / 0.5766
- **Holdout p / BH q**: 0.207 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `54e8f7f903bae12d9fa125969f0f923cd0efd2c75d8579014da01653bae7c678`

### RX03 — Context: gap of at least 0.25% against the 15-minute direction -> 15-minute-direction move to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2628830875233429; holdout_direction: holdout effect -0.08744930299855301; holdout_bonferroni: holdout p=0.6019983084805202 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.106 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction)
- **Statement**: Context: gap of at least 0.25% against the 15-minute direction -> 15-minute-direction move to NOON: gap of at least 0.25% against the 15-minute direction predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: gap of at least 0.25% against the 15-minute direction; outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_GAP_OPPOSED", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.0791 / 0.2629 / 0.0874
- **Holdout p / BH q**: 0.602 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `b69cc8540af77bc80e8b5c5724a3a4a07a66bbff4aa1924e035be105255490ed`

### RX04 — Context: gap of at least 0.25% against the 15-minute direction -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.32843520740227117; holdout_direction: holdout effect -0.2717640523923129; holdout_bonferroni: holdout p=0.7091648112260776 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -2.286 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction)
- **Statement**: Context: gap of at least 0.25% against the 15-minute direction -> 15-minute-direction move to CLOSE: gap of at least 0.25% against the 15-minute direction predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: gap of at least 0.25% against the 15-minute direction; outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_GAP_OPPOSED", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.1189 / -0.3284 / -0.2718
- **Holdout p / BH q**: 0.709 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `b29e0f2b7495fabcb86c908ff7a290bcc6ccdb01d98a8e78fad2607c13feb723`

### RX05 — Context: high volatility regime (M3.3 20-day rank > 2/3) -> 15-minute-direction move to NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.07449715284545905 vs alpha/m=0.000376 (m=133))
- **Statement**: Context: high volatility regime (M3.3 20-day rank > 2/3) -> 15-minute-direction move to NOON: high volatility regime (M3.3 20-day rank > 2/3) predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: high volatility regime (M3.3 20-day rank > 2/3); outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_HIGH_VOL", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.5146 / -0.1903 / -0.5578
- **Holdout p / BH q**: 0.074 / 0.901
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `9660c0db1a5bdbd3e11e894687b39b8d885e737c85c5bfc99563c1782963a543`

### RX06 — Context: high volatility regime (M3.3 20-day rank > 2/3) -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.10772128212707217 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Context: high volatility regime (M3.3 20-day rank > 2/3) -> 15-minute-direction move to CLOSE: high volatility regime (M3.3 20-day rank > 2/3) predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: high volatility regime (M3.3 20-day rank > 2/3); outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_HIGH_VOL", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.4367 / -0.0383 / -0.7457
- **Holdout p / BH q**: 0.108 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS
- **Fingerprint**: `71946882f377a1c23bac0007c94f97f57a682e668fba259f3351eac3d55e919b`

### RX07 — Context: first-candle range above the discovery median (u) -> 15-minute-direction move to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.40994690729266114; holdout_bonferroni: holdout p=0.9049587512354674 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.466 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Context: first-candle range above the discovery median (u) -> 15-minute-direction move to NOON: first-candle range above the discovery median (u) predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle range above the discovery median (u); outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_LARGE_FIRST_CANDLE", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.2797 / 0.0925 / -0.4099
- **Holdout p / BH q**: 0.905 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `27b55dd209ca608ac8f0c1d89ff5854197f131aa640120d9c39eff2b6f0ec06e`

### RX08 — Context: first-candle range above the discovery median (u) -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.9034097060220975; holdout_bonferroni: holdout p=0.9677462201636076 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -2.171 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Context: first-candle range above the discovery median (u) -> 15-minute-direction move to CLOSE: first-candle range above the discovery median (u) predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: first-candle range above the discovery median (u); outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_LARGE_FIRST_CANDLE", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.4161 / 0.7903 / -0.9034
- **Holdout p / BH q**: 0.968 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `e403cd44c2e26c562505f9780a6b2df60708b332ee8a8b35503eacbf1369bbc8`

### RX09 — Context: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction -> 15-minute-direction move to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.48772730514450324; holdout_direction: holdout effect -0.36202339119644533; holdout_bonferroni: holdout p=0.7942987359768281 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.817 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Context: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction -> 15-minute-direction move to NOON: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction; outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_OPEN_OUTSIDE_ALIGNED", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.4431 / -0.4877 / -0.3620
- **Holdout p / BH q**: 0.794 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `68bd69e76c5bcc9012ac2d2b9913aa88f59551fce483ef4cc332783f98efc715`

### RX10 — Context: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.7727670522030934; holdout_direction: holdout effect -0.033876464572428176; holdout_bonferroni: holdout p=0.5192052871570961 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.083 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Context: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction -> 15-minute-direction move to CLOSE: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction; outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_OPEN_OUTSIDE_ALIGNED", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: positive (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: 0.4072 / -0.7728 / -0.0339
- **Holdout p / BH q**: 0.519 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `a5c18734408c7e184326a47954e6b95db7334f735d854a80dfff424444293efa`

### RX11 — Context: previous session closed in its half on the 15-minute direction side -> 15-minute-direction move to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.039993627538044946; holdout_direction: holdout effect -0.5769218012338174; holdout_bonferroni: holdout p=0.963339965409951 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -3.382 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Context: previous session closed in its half on the 15-minute direction side -> 15-minute-direction move to NOON: previous session closed in its half on the 15-minute direction side predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: previous session closed in its half on the 15-minute direction side; outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_PREV_CLOSE_LOC_ALIGNED", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.1706 / 0.0400 / 0.5769
- **Holdout p / BH q**: 0.963 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `c18241551359949925df64d4d996431741d826328e57860a9ace5750d93a957f`

### RX12 — Context: previous session closed in its half on the 15-minute direction side -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.4742923742131872 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.046 vs minimum 0.5)
- **Statement**: Context: previous session closed in its half on the 15-minute direction side -> 15-minute-direction move to CLOSE: previous session closed in its half on the 15-minute direction side predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: previous session closed in its half on the 15-minute direction side; outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_PREV_CLOSE_LOC_ALIGNED", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.7256 / -0.8294 / -0.0336
- **Holdout p / BH q**: 0.474 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `d64acf26b8e1b7cf09010ac9a61bebf477e93324cc464a8beba13303a39034e5`

### RX13 — Context: previous session closed in the 15-minute direction -> 15-minute-direction move to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.47304418573046225; holdout_bonferroni: holdout p=0.9243557736029344 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.661 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Context: previous session closed in the 15-minute direction -> 15-minute-direction move to NOON: previous session closed in the 15-minute direction predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: previous session closed in the 15-minute direction; outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_PREV_DIR_ALIGNED", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.2847 / -0.2671 / 0.4730
- **Holdout p / BH q**: 0.924 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `c9e5e656ccae2cd2c97337106353742b84d481b04e375f3b93f6c9bb644822b3`

### RX14 — Context: previous session closed in the 15-minute direction -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.49126818688769947 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.021 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Context: previous session closed in the 15-minute direction -> 15-minute-direction move to CLOSE: previous session closed in the 15-minute direction predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: previous session closed in the 15-minute direction; outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_PREV_DIR_ALIGNED", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.5205 / -0.5077 / -0.0111
- **Holdout p / BH q**: 0.491 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `1b04102d35b5e60fdd4dd3f3a4d1b3fc48c3ca8fa89f5c08dbff4223d17ba7ba`

### RX15 — Context: previous-session range in the top third of the trailing 250 sessions -> 15-minute-direction move to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.0792870419396112; holdout_bonferroni: holdout p=0.5905983834756716 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.343 vs minimum 0.5; subperiod_years: 6/10 calendar years hold the direction)
- **Statement**: Context: previous-session range in the top third of the trailing 250 sessions -> 15-minute-direction move to NOON: previous-session range in the top third of the trailing 250 sessions predicts move to NOON oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: previous-session range in the top third of the trailing 250 sessions; outcome: move to NOON oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_PREV_RANGE_WIDE", "horizon": "NOON"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,100 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.2313 / -0.6092 / 0.0793
- **Holdout p / BH q**: 0.591 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `1cda210efe05eb85daf0e64a0ee324d940f0544852f945c48ac7fc0fcf310581`

### RX16 — Context: previous-session range in the top third of the trailing 250 sessions -> 15-minute-direction move to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.2887603122468124; holdout_bonferroni: holdout p=0.6994919053780263 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.922 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 6/10 calendar years hold the direction)
- **Statement**: Context: previous-session range in the top third of the trailing 250 sessions -> 15-minute-direction move to CLOSE: previous-session range in the top third of the trailing 250 sessions predicts move to CLOSE oriented by the 15-minute direction (u) with a consistent slope sign out of sample.
- **Null hypothesis**: The slope of the outcome on the predictor is zero.
- **Measurement**: One observation per session (predictor: previous-session range in the top third of the trailing 250 sessions; outcome: move to CLOSE oriented by the 15-minute direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"feature": "CTX_PREV_RANGE_WIDE", "horizon": "CLOSE"}`; sensitivity: `[]`
- **Tested direction**: negative (source DISCOVERY_PERIOD)
- **Samples (discovery / confirmation / holdout)**: 1,100 / 541 / 805
- **Effects (discovery / confirmation / holdout)**: -0.3131 / -0.4850 / 0.2888
- **Holdout p / BH q**: 0.699 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `22933898891cd0bdb08cef306fa5e630beda3795a85e608731cd3084fd33ea8c`

## Domain S: Dynamic directional bias engine, one-reversal policies and model comparisons

### SM01 — Model B (first candle plus second-candle confirmation): captured movement to NOON

- **Status**: REJECTED (discovery_direction: discovery effect -0.12820208695528384; confirmation_direction: confirmation effect -0.2045270940777983; holdout_direction: holdout effect -0.27729985195619383; holdout_bonferroni: holdout p=0.8070114481737503 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Model B (first candle plus second-candle confirmation): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "B", "spec": {"kind": "first_confirm"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 478 / 217 / 273
- **Effects (discovery / confirmation / holdout)**: -0.1282 / -0.2045 / -0.2773
- **Holdout p / BH q**: 0.807 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `948e39a9e25a8c314457b4d899fd10a5fc93c37dd060d963a083b3619f4f5242`

### SM02 — Model B (first candle plus second-candle confirmation): lock-decision hit excess to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.02298331503015747; holdout_direction: holdout effect -0.0002800960484702137; holdout_bonferroni: holdout p=0.5043650186760905 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.296 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction)
- **Statement**: Model B (first candle plus second-candle confirmation): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "B", "spec": {"kind": "first_confirm"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 478 / 217 / 273
- **Effects (discovery / confirmation / holdout)**: 0.0009 / -0.0230 / -0.0003
- **Holdout p / BH q**: 0.504 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3820ca110e6de9de5f43f94c2c3fd4e6dd7317a5f6eff949bd4490b1d7a352c2`

### SM03 — Model B (first candle plus second-candle confirmation): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.34869754295913724; holdout_direction: holdout effect -0.11773721782730134; holdout_bonferroni: holdout p=0.6295434285577375 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -7.853 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Model B (first candle plus second-candle confirmation): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "B", "spec": {"kind": "first_confirm"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 478 / 217 / 273
- **Effects (discovery / confirmation / holdout)**: 0.0150 / -0.3487 / -0.1177
- **Holdout p / BH q**: 0.630 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `a1da4412e63422735926feb5a4e9681a2686453b6753febcf68632ee6702fe7d`

### SM04 — Model B (first candle plus second-candle confirmation): lock-decision hit excess to 13:00

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.04713666485345486; holdout_bonferroni: holdout p=0.3510795060484775 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.352 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model B (first candle plus second-candle confirmation): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "B", "spec": {"kind": "first_confirm"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 478 / 217 / 273
- **Effects (discovery / confirmation / holdout)**: 0.0297 / -0.0471 / 0.0105
- **Holdout p / BH q**: 0.351 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `3626d904fe85436dd0f2a57c0ed5de49b5ac53f6e3a7fbbb3a58d89f7051b66a`

### SM05 — Model B (first candle plus second-candle confirmation): captured movement to CLOSE

- **Status**: REJECTED (discovery_direction: discovery effect -0.25619189486445676; holdout_direction: holdout effect -0.21825949826633403; holdout_bonferroni: holdout p=0.6658425794681502 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 4/11 calendar years hold the direction)
- **Statement**: Model B (first candle plus second-candle confirmation): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "B", "spec": {"kind": "first_confirm"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 478 / 217 / 273
- **Effects (discovery / confirmation / holdout)**: -0.2562 / 0.3459 / -0.2183
- **Holdout p / BH q**: 0.666 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `8cbd7ec10847d20a5ede442e6c3c04fa8c4136b2158dde4e2164363183105c6b`

### SM06 — Model B (first candle plus second-candle confirmation): lock-decision hit excess to CLOSE

- **Status**: EXPLORATORY (holdout_bonferroni: holdout p=0.13341862104076674 vs alpha/m=0.000376 (m=133))
- **Statement**: Model B (first candle plus second-candle confirmation): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "B", "spec": {"kind": "first_confirm"}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 478 / 217 / 273
- **Effects (discovery / confirmation / holdout)**: 0.0145 / 0.0159 / 0.0321
- **Holdout p / BH q**: 0.133 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `11ef3eea99b209e823b31c696ad8440b5fd87377b1a6e5bdcfb32efe1012bb8f`

### SM07 — Model G (dynamic confirmation with early lock (no reversal)): captured movement to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.16475912133747556; holdout_bonferroni: holdout p=0.8262086335356658 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.084 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G (dynamic confirmation with early lock (no reversal)): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "G", "spec": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1520 / 0.0146 / -0.1648
- **Holdout p / BH q**: 0.826 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `49924f768d0d83e84bfbdc1e3b10ee9c1a9d5f3d5dc6dabad0e0b36c846c58c5`

### SM08 — Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.034705374133493956; holdout_bonferroni: holdout p=0.9763854047247442 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.165 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "G", "spec": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0298 / 0.0062 / -0.0347
- **Holdout p / BH q**: 0.976 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Fingerprint**: `8fa4478a53191c0aac27d43f6e6330782a366f3a0286e6b2c12f9551aff8c580`

### SM09 — Model G (dynamic confirmation with early lock (no reversal)): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.11647695139342795; holdout_direction: holdout effect -0.07545472206353585; holdout_bonferroni: holdout p=0.6465034773876666 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.289 vs minimum 0.5; walk_forward: 0/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G (dynamic confirmation with early lock (no reversal)): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "G", "spec": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2611 / -0.1165 / -0.0755
- **Holdout p / BH q**: 0.647 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `294d008dbff2c48c3867821f762e1fefed81e272be5093c89eb844a40accab74`

### SM10 — Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to 13:00

- **Status**: REJECTED (holdout_direction: holdout effect -0.0109949322177212; holdout_bonferroni: holdout p=0.7303080811998672 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.232 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "G", "spec": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0474 / 0.0045 / -0.0110
- **Holdout p / BH q**: 0.730 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `ac7f6fcaa6a2fa5d1970ebebe738d62a6b0efd976f05b1a935395eb5e02cd9a5`

### SM11 — Model G (dynamic confirmation with early lock (no reversal)): captured movement to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.33322872998772063; holdout_bonferroni: holdout p=0.9024447940298138 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.726 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G (dynamic confirmation with early lock (no reversal)): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "G", "spec": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4587 / 0.4400 / -0.3332
- **Holdout p / BH q**: 0.902 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `c3d96b03bb0e17b11d3d6dc60f61657f1a6adcd85364785da796a84950a866ec`

### SM12 — Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.008980530210503624; holdout_bonferroni: holdout p=0.6950111189254652 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.220 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G (dynamic confirmation with early lock (no reversal)): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "G", "spec": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0409 / 0.0178 / -0.0090
- **Holdout p / BH q**: 0.695 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `cf4d6eea24376390cd1f728d80f0e881ad4e0537af50e16077239e5078bb53f7`

### SM13 — Model H (dynamic confirmation with one reversal (any time)): captured movement to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2394538674328019; holdout_direction: holdout effect -0.09906933699714261; holdout_bonferroni: holdout p=0.7284819409713479 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.582 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model H (dynamic confirmation with one reversal (any time)): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1701 / -0.2395 / -0.0991
- **Holdout p / BH q**: 0.728 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `f82d3c6ab4687d83ee766158471df41569fa4d7a240b9a198ac35b71ab6d3b0b`

### SM14 — Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.034705374133493956; holdout_bonferroni: holdout p=0.9763854047247442 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.165 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0298 / 0.0062 / -0.0347
- **Holdout p / BH q**: 0.976 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Fingerprint**: `67b1935f76bb832a4c828a06a25922d2976266d7cdaf3debda4ef939c0e75d97`

### SM15 — Model H (dynamic confirmation with one reversal (any time)): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.18545207993135998; holdout_bonferroni: holdout p=0.42865543699180453 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.100 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model H (dynamic confirmation with one reversal (any time)): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3251 / -0.1855 / 0.0324
- **Holdout p / BH q**: 0.429 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `d77329649028e9e0e7b4020f2187d102c30aac6f0fc4799053464d0d83704564`

### SM16 — Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to 13:00

- **Status**: REJECTED (holdout_direction: holdout effect -0.0109949322177212; holdout_bonferroni: holdout p=0.7303080811998672 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.232 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0474 / 0.0045 / -0.0110
- **Holdout p / BH q**: 0.730 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `7e8fdc00dcb7b3a5065343f6ed9f08c7982854c483a89585f55bb87e55d2d8c4`

### SM17 — Model H (dynamic confirmation with one reversal (any time)): captured movement to CLOSE

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.22057880172136518; holdout_bonferroni: holdout p=0.04547242682949729 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.397 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Model H (dynamic confirmation with one reversal (any time)): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.9352 / -0.2206 / 0.3713
- **Holdout p / BH q**: 0.045 / 0.756
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `13725b4282df338405926975040fed13e38d47557801219894d5c8b200373993`

### SM18 — Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.008980530210503624; holdout_bonferroni: holdout p=0.6950111189254652 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.220 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model H (dynamic confirmation with one reversal (any time)): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0409 / 0.0178 / -0.0090
- **Holdout p / BH q**: 0.695 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `873372512af53f0c76c3226ca60f41c9734a65dd30b91ca0ef1c97d5fa984b3d`

### SM19 — Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2394538674328019; holdout_direction: holdout effect -0.09906933699714261; holdout_bonferroni: holdout p=0.7284819409713479 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.582 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.1701 / -0.2395 / -0.0991
- **Holdout p / BH q**: 0.728 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `c9699d128a01c4e87a469b0897c41b7b2233248ca7872eb467f69ddaf14cc70a`

### SM20 — Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.034705374133493956; holdout_bonferroni: holdout p=0.9763854047247442 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.165 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0298 / 0.0062 / -0.0347
- **Holdout p / BH q**: 0.976 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity FAIL
- **Fingerprint**: `7be17d392a9dd97669a6b3ba3812d0d77a1fbf45a1b4c055a589cca8b47dc0cf`

### SM21 — Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.18545207993135998; holdout_bonferroni: holdout p=0.42865543699180453 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.100 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.3251 / -0.1855 / 0.0324
- **Holdout p / BH q**: 0.429 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `d0e7efb50cfbadd1bc709e9202d5da1b626d32f687b15d924efafbb4d45da639`

### SM22 — Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to 13:00

- **Status**: REJECTED (holdout_direction: holdout effect -0.0109949322177212; holdout_bonferroni: holdout p=0.7303080811998672 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.232 vs minimum 0.5; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0474 / 0.0045 / -0.0110
- **Holdout p / BH q**: 0.730 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `237cc7711630f9ed22a02442442a8c180b9aab02f7ce2fb2c82330c23963d00a`

### SM23 — Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.13506990679152298; holdout_bonferroni: holdout p=0.08971195182830198 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.408 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Model HC (dynamic confirmation with one reversal before a discovered cutoff): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.7426 / -0.1351 / 0.3031
- **Holdout p / BH q**: 0.090 / 0.918
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `592ade742202d380bbf906bd3846a98872616847f1d54a0131f5429acb3c442a`

### SM24 — Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.008980530210503624; holdout_bonferroni: holdout p=0.6950111189254652 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.220 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model HC (dynamic confirmation with one reversal before a discovered cutoff): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,346 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0409 / 0.0178 / -0.0090
- **Holdout p / BH q**: 0.695 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `f4bd24ecbcb3ea8abf343a88eb8b754ae471ad6fbec9c871adbd70bb864eb0c0`

### SM25 — Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.22568185433345686; holdout_direction: holdout effect -0.023519919737509182; holdout_bonferroni: holdout p=0.5566128938078657 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.114 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "I", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,339 / 538 / 804
- **Effects (discovery / confirmation / holdout)**: 0.2069 / -0.2257 / -0.0235
- **Holdout p / BH q**: 0.557 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `5422ecf3bf405b2204c1ef59dc0f5dbf61170ee231171646217d7f73382c797a`

### SM26 — Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.01961240567762523; holdout_bonferroni: holdout p=0.8681649651918459 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.513 vs minimum 0.5; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "I", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,339 / 538 / 804
- **Effects (discovery / confirmation / holdout)**: 0.0382 / 0.0130 / -0.0196
- **Holdout p / BH q**: 0.868 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Fingerprint**: `6c1dfaffe54f600ee5e11772893920706f1180a5b7710c55ff3716277bd64f6e`

### SM27 — Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.17606334232458365; holdout_bonferroni: holdout p=0.2829301640926938 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.280 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "I", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,339 / 538 / 804
- **Effects (discovery / confirmation / holdout)**: 0.3733 / -0.1761 / 0.1046
- **Holdout p / BH q**: 0.283 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `11e505f05dd34b417746f9c5c6d51e2b28b210e93f25ab9a7698315a0c0e9bba`

### SM28 — Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to 13:00

- **Status**: REJECTED (holdout_direction: holdout effect -0.0045845383328347; holdout_bonferroni: holdout p=0.5989614994458001 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.098 vs minimum 0.5; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "I", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,339 / 538 / 804
- **Effects (discovery / confirmation / holdout)**: 0.0468 / 0.0021 / -0.0046
- **Holdout p / BH q**: 0.599 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Fingerprint**: `2e8dc8d56909de5c4a7adaf8363efbcf6dff8eb7c02b54559e26d38f04797c32`

### SM29 — Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.18268561410134584; holdout_bonferroni: holdout p=0.0685864525926301 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect 0.342 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Model I (dynamic confirmation, one reversal, volatility-aware thresholds): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "I", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,339 / 538 / 804
- **Effects (discovery / confirmation / holdout)**: 0.9893 / -0.1827 / 0.3381
- **Holdout p / BH q**: 0.069 / 0.901
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `bfa63df0275bfb44a09f941e1d4eaa15180984a86781a4a5e79d5d975d17a96e`

### SM30 — Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.007451606111979071; holdout_bonferroni: holdout p=0.6613469215664428 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.157 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I (dynamic confirmation, one reversal, volatility-aware thresholds): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "I", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,339 / 538 / 804
- **Effects (discovery / confirmation / holdout)**: 0.0476 / 0.0097 / -0.0075
- **Holdout p / BH q**: 0.661 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `36dddf45e0ff3e578eb17875f71dfc6feeda02b08844f7528d4203ae9c92cb6c`

### SM31 — Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to NOON

- **Status**: REJECTED (discovery_direction: discovery effect -0.11917188105648992; confirmation_direction: confirmation effect -0.11462453389578818; holdout_direction: holdout effect -0.059516386477132775; holdout_bonferroni: holdout p=0.6627643030031369 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 2/11 calendar years hold the direction)
- **Statement**: Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to NOON: the mean of drift-adjusted movement captured from the decision to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "CAPTURE", "model": "ORB30", "spec": {"deadline": 23, "kind": "orb", "or_bars": 6}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,014 / 447 / 658
- **Effects (discovery / confirmation / holdout)**: -0.1192 / -0.1146 / -0.0595
- **Holdout p / BH q**: 0.663 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL
- **Fingerprint**: `26d6cc6fcf652f3b69c86d7926df49abf54994634bf4202d6618be2b55b4629b`

### SM32 — Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to NOON

- **Status**: EXPLORATORY (discovery_direction: discovery effect -0.02106441518810887; confirmation_direction: confirmation effect -0.035241127437058754; holdout_bonferroni: holdout p=0.03383049216537552 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 3/11 calendar years hold the direction)
- **Statement**: Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to NOON: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to NOON (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "metric": "HIT_EXCESS", "model": "ORB30", "spec": {"deadline": 23, "kind": "orb", "or_bars": 6}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,014 / 447 / 658
- **Effects (discovery / confirmation / holdout)**: -0.0211 / -0.0352 / 0.0311
- **Holdout p / BH q**: 0.034 / 0.643
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `e0ec9af572d5b7bd2c49e1e2b609d73935c85d9d2fea1833a10de9fda7434dc0`

### SM33 — Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to 13:00

- **Status**: REJECTED (discovery_direction: discovery effect -0.08029875800297959; holdout_bonferroni: holdout p=0.15504433520119257 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to 13:00: the mean of drift-adjusted movement captured from the decision to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "CAPTURE", "model": "ORB30", "spec": {"deadline": 23, "kind": "orb", "or_bars": 6}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,014 / 447 / 658
- **Effects (discovery / confirmation / holdout)**: -0.0803 / 0.0166 / 0.1580
- **Holdout p / BH q**: 0.155 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `1980e148467969836a86fc9b7ec5210e0f5860d904e8818cc02b74c765e824c6`

### SM34 — Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to 13:00

- **Status**: REJECTED (discovery_direction: discovery effect -0.011764766176278939; confirmation_direction: confirmation effect -0.013158747004279948; holdout_bonferroni: holdout p=0.3166067283290248 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to 13:00: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to 13:00 (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "metric": "HIT_EXCESS", "model": "ORB30", "spec": {"deadline": 23, "kind": "orb", "or_bars": 6}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,014 / 447 / 658
- **Effects (discovery / confirmation / holdout)**: -0.0118 / -0.0132 / 0.0087
- **Holdout p / BH q**: 0.317 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `7241a8b7018550323399924cc5ceba70a85065beed2b4666f5a20d485bd38cb6`

### SM35 — Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to CLOSE

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.16398916487531234 vs alpha/m=0.000376 (m=133); subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model ORB30 (simple 30-minute opening-range breakout baseline): captured movement to CLOSE: the mean of drift-adjusted movement captured from the decision to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted movement captured from the decision to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "CAPTURE", "model": "ORB30", "spec": {"deadline": 23, "kind": "orb", "or_bars": 6}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,014 / 447 / 658
- **Effects (discovery / confirmation / holdout)**: 0.2401 / 0.5644 / 0.2035
- **Holdout p / BH q**: 0.164 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL
- **Fingerprint**: `cce9016105bfad5ffe6b9b961bc3f0cd0a3efc3a891c8ced7a3f4b39dc1dddec`

### SM36 — Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to CLOSE

- **Status**: PROMISING (holdout_bonferroni: holdout p=0.0034482243727424824 vs alpha/m=0.000376 (m=133))
- **Statement**: Model ORB30 (simple 30-minute opening-range breakout baseline): lock-decision hit excess to CLOSE: the mean of lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: lock-decision accuracy (scored from the lock close, whether or not a reversal follows) minus the unconditional frequency of that direction from the same bar to CLOSE (u or share)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "metric": "HIT_EXCESS", "model": "ORB30", "spec": {"deadline": 23, "kind": "orb", "or_bars": 6}}`; sensitivity: `[]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,014 / 447 / 658
- **Effects (discovery / confirmation / holdout)**: 0.0304 / 0.0514 / 0.0493
- **Holdout p / BH q**: 0.003 / 0.377
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS
- **Fingerprint**: `1ce4e2efc87e8a77d23c85ace3722a036f2cb7cd3810c12ebf475895185e1d1f`

### SR01 — Model H: the revised direction after a reversal is right by NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.367426273867228; holdout_bonferroni: holdout p=0.353367457897089 vs alpha/m=0.000376 (m=133); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model H: the revised direction after a reversal is right by NOON: the mean of drift-adjusted move from the reversal close to NOON in the new direction (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted move from the reversal close to NOON in the new direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 370 / 187 / 322
- **Effects (discovery / confirmation / holdout)**: 0.0330 / -0.3674 / 0.0822
- **Holdout p / BH q**: 0.353 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `977ff6a899b59be83e19a99af4b8ea5612c7b9c4b67b25123cb4d512961ec5fa`

### SR02 — Model H: the revised direction after a reversal is right by 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.08329362620317234; holdout_bonferroni: holdout p=0.29636332427659007 vs alpha/m=0.000376 (m=133); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model H: the revised direction after a reversal is right by 13:00: the mean of drift-adjusted move from the reversal close to 13:00 in the new direction (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted move from the reversal close to 13:00 in the new direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 428 / 224 / 357
- **Effects (discovery / confirmation / holdout)**: 0.1006 / -0.0833 / 0.1218
- **Holdout p / BH q**: 0.296 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `e3e273cbfba956dfdb314fc3cb8a75903c7b5be5ed2a5e8092412c16fa39d5b6`

### SR03 — Model H: the revised direction after a reversal is right by CLOSE

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.5955837319207969; holdout_bonferroni: holdout p=0.009917863219297923 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Model H: the revised direction after a reversal is right by CLOSE: the mean of drift-adjusted move from the reversal close to CLOSE in the new direction (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted move from the reversal close to CLOSE in the new direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "model": "H", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 622 / 300 / 428
- **Effects (discovery / confirmation / holdout)**: 0.5156 / -0.5956 / 0.6633
- **Holdout p / BH q**: 0.010 / 0.377
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `a889b7931a007414b8dd4ec210eca0b0375b7dd3bad9ced7598695ececdafb60`

### SR04 — Model HC: the revised direction after a reversal is right by NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.367426273867228; holdout_bonferroni: holdout p=0.353367457897089 vs alpha/m=0.000376 (m=133); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model HC: the revised direction after a reversal is right by NOON: the mean of drift-adjusted move from the reversal close to NOON in the new direction (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted move from the reversal close to NOON in the new direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "NOON", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 370 / 187 / 322
- **Effects (discovery / confirmation / holdout)**: 0.0330 / -0.3674 / 0.0822
- **Holdout p / BH q**: 0.353 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `a036c3f30796babdf6bffcc6038957182ac675e282a80c4c7ab527b64027a1a7`

### SR05 — Model HC: the revised direction after a reversal is right by 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.08329362620317234; holdout_bonferroni: holdout p=0.29636332427659007 vs alpha/m=0.000376 (m=133); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model HC: the revised direction after a reversal is right by 13:00: the mean of drift-adjusted move from the reversal close to 13:00 in the new direction (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted move from the reversal close to 13:00 in the new direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "13:00", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 428 / 224 / 357
- **Effects (discovery / confirmation / holdout)**: 0.1006 / -0.0833 / 0.1218
- **Holdout p / BH q**: 0.296 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `4ea06eba5c81c901aaa7807bc058dfed0269fb9a585c4ef5bb9a75c6bb2a5ec1`

### SR06 — Model HC: the revised direction after a reversal is right by CLOSE

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.688252050874853; holdout_bonferroni: holdout p=0.014784515799880046 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model HC: the revised direction after a reversal is right by CLOSE: the mean of drift-adjusted move from the reversal close to CLOSE in the new direction (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: drift-adjusted move from the reversal close to CLOSE in the new direction (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"horizon": "CLOSE", "model": "HC", "spec": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 432 / 226 / 362
- **Effects (discovery / confirmation / holdout)**: 0.4423 / -0.6883 / 0.7084
- **Holdout p / BH q**: 0.015 / 0.393
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `7d9ccad4f0acd75ba76c89ef1bff32aecc6584b8048781b742ecaf5bde15bc12`

### SX01 — Model G captures more than model A by NOON

- **Status**: REJECTED (discovery_direction: discovery effect -0.13754080906400193; holdout_direction: holdout effect -0.09470159196470941; holdout_bonferroni: holdout p=0.7643187815482981 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 3/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G captures more than model A by NOON: the mean of per-session capture of G minus A (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of G minus A (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "a_name": "G", "b": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}, "b_name": "A", "horizon": "NOON"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.1375 / 0.0399 / -0.0947
- **Holdout p / BH q**: 0.764 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `dbd4f78297f65c4cba25a3cfd039d821360ee71c903d9c4bef910a10969c3a18`

### SX02 — Model G captures more than model A by 13:00

- **Status**: REJECTED (discovery_direction: discovery effect -0.059277511331337046; holdout_direction: holdout effect -0.017500352737678172; holdout_bonferroni: holdout p=0.5521170256882962 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 3/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G captures more than model A by 13:00: the mean of per-session capture of G minus A (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of G minus A (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "a_name": "G", "b": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}, "b_name": "A", "horizon": "13:00"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0593 / 0.0720 / -0.0175
- **Holdout p / BH q**: 0.552 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `b2c492c93f20a0e6b84292fbd8fb741ca61f75a104d14958504e4543455779e3`

### SX03 — Model G captures more than model A by CLOSE

- **Status**: REJECTED (discovery_direction: discovery effect -0.05353029982472791; holdout_direction: holdout effect -0.06744586784737698; holdout_bonferroni: holdout p=0.65308705194548 vs alpha/m=0.000376 (m=133); holdout_retention: discovery effect not in the hypothesised direction; subperiod_years: 4/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G captures more than model A by CLOSE: the mean of per-session capture of G minus A (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of G minus A (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "a_name": "G", "b": {"W": 1, "dead": 0.0, "kind": "window", "name": "A"}, "b_name": "A", "horizon": "CLOSE"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: -0.0535 / 0.1998 / -0.0674
- **Holdout p / BH q**: 0.653 / 0.982
- **Checks**: discovery_direction FAIL; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `dccdbb50666bb68621bd824cd1b7cb4841081867a6b54963d2d21e61f01ac9d3`

### SX04 — Model G captures more than model F by NOON

- **Status**: REJECTED (holdout_direction: holdout effect -0.12882928069978433; holdout_bonferroni: holdout p=0.770095654920594 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.510 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G captures more than model F by NOON: the mean of per-session capture of G minus F (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of G minus F (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "a_name": "G", "b": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}, "b_name": "F", "horizon": "NOON"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2524 / 0.0860 / -0.1288
- **Holdout p / BH q**: 0.770 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `79d06c2a1fcfdedde598747dc94d7d6f0f6ce4ff6d5a64b02e2e2989cfa62da0`

### SX05 — Model G captures more than model F by 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.04009932914071053; holdout_direction: holdout effect -0.07640604436867474; holdout_bonferroni: holdout p=0.6677142268459204 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.266 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G captures more than model F by 13:00: the mean of per-session capture of G minus F (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of G minus F (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "a_name": "G", "b": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}, "b_name": "F", "horizon": "13:00"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2871 / -0.0401 / -0.0764
- **Holdout p / BH q**: 0.668 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `0f15fbb2b4a4f1afc85f2af5760ce9ddc5a8420c21e0b934e76913ecc90d1d72`

### SX06 — Model G captures more than model F by CLOSE

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.06289909903922827; holdout_direction: holdout effect -0.4369608284195023; holdout_bonferroni: holdout p=0.9744998251951527 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -1.089 vs minimum 0.5; walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 6/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model G captures more than model F by CLOSE: the mean of per-session capture of G minus F (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of G minus F (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "a_name": "G", "b": {"W": 6, "dead": 0.0, "kind": "window", "name": "F"}, "b_name": "F", "horizon": "CLOSE"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4011 / -0.0629 / -0.4370
- **Holdout p / BH q**: 0.974 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `04f063713f04f0359f3262fb0dfc88d2894812af4e90d701357a589247884795`

### SX07 — Model H captures more than model G by NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2540063335052556; holdout_bonferroni: holdout p=0.35316145927039644 vs alpha/m=0.000376 (m=133); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model H captures more than model G by NOON: the mean of per-session capture of H minus G (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of H minus G (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "a_name": "H", "b": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "b_name": "G", "horizon": "NOON"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0181 / -0.2540 / 0.0657
- **Holdout p / BH q**: 0.353 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `0e8a4029009f209df6d001670ad48af171d43ebd9acb7c0c7848884c0e831cc9`

### SX08 — Model H captures more than model G by 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.06897512853793199; holdout_bonferroni: holdout p=0.2987908690630787 vs alpha/m=0.000376 (m=133); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model H captures more than model G by 13:00: the mean of per-session capture of H minus G (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of H minus G (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "a_name": "H", "b": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "b_name": "G", "horizon": "13:00"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0639 / -0.0690 / 0.1079
- **Holdout p / BH q**: 0.299 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `2f03f250e2e13fd2be79be8698ac12341e5fe2fd1d9c74592905c1c1b33bef77`

### SX09 — Model H captures more than model G by CLOSE

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.6605364864186289; holdout_bonferroni: holdout p=0.01132471107566724 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction)
- **Statement**: Model H captures more than model G by CLOSE: the mean of per-session capture of H minus G (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of H minus G (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "a_name": "H", "b": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "b_name": "G", "horizon": "CLOSE"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.4762 / -0.6605 / 0.7045
- **Holdout p / BH q**: 0.011 / 0.377
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years PASS; parameter_sensitivity PASS
- **Fingerprint**: `364b00545826f38485efc8d00d7ea380398b653f58cecb7d9ef49f5c9f3e9162`

### SX10 — Model HC captures more than model G by NOON

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.2540063335052556; holdout_bonferroni: holdout p=0.35316145927039644 vs alpha/m=0.000376 (m=133); walk_forward: 1/4 post-discovery folds hold the direction; subperiod_years: 5/11 calendar years hold the direction)
- **Statement**: Model HC captures more than model G by NOON: the mean of per-session capture of HC minus G (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of HC minus G (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}, "a_name": "HC", "b": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "b_name": "G", "horizon": "NOON"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0181 / -0.2540 / 0.0657
- **Holdout p / BH q**: 0.353 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `4f8c848fd88347468f082345b32f9b9c0a062991f38a03e5782ed3ca76bef959`

### SX11 — Model HC captures more than model G by 13:00

- **Status**: REJECTED (confirmation_direction: confirmation effect -0.06897512853793199; holdout_bonferroni: holdout p=0.2987908690630787 vs alpha/m=0.000376 (m=133); subperiod_years: 6/11 calendar years hold the direction)
- **Statement**: Model HC captures more than model G by 13:00: the mean of per-session capture of HC minus G (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of HC minus G (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}, "a_name": "HC", "b": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "b_name": "G", "horizon": "13:00"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0639 / -0.0690 / 0.1079
- **Holdout p / BH q**: 0.299 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `405c3deea03ddec18aac5e328d92733c88e4bbfa9ece3c277b1633b28e5d1175`

### SX12 — Model HC captures more than model G by CLOSE

- **Status**: EXPLORATORY (confirmation_direction: confirmation effect -0.5750275914887866; holdout_bonferroni: holdout p=0.018712837465681156 vs alpha/m=0.000376 (m=133); walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction)
- **Statement**: Model HC captures more than model G by CLOSE: the mean of per-session capture of HC minus G (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of HC minus G (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "HC", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": 44, "rev_disp": 3.0}}, "a_name": "HC", "b": {"kind": "policy", "policy": {"allow_reversal": false, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "G", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": true, "rev_cutoff_bar": null, "rev_disp": 2.0}}, "b_name": "G", "horizon": "CLOSE"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.2837 / -0.5750 / 0.6363
- **Holdout p / BH q**: 0.019 / 0.415
- **Checks**: discovery_direction PASS; confirmation_direction FAIL; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity PASS
- **Fingerprint**: `1e11d41caff7fa1e020adbf3513139661a916e0c8f4a49e677565faf6a7e4d4e`

### SX13 — Model I captures more than model H by NOON

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.0883129437268228 vs alpha/m=0.000376 (m=133); parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I captures more than model H by NOON: the mean of per-session capture of I minus H (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of I minus H (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "a_name": "I", "b": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "b_name": "H", "horizon": "NOON"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0357 / 0.0150 / 0.0756
- **Holdout p / BH q**: 0.088 / 0.918
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years PASS; parameter_sensitivity FAIL
- **Fingerprint**: `b90c08147099f5daa3af5ec95e176651c7e8a36f20368466cdccdd2e2278be51`

### SX14 — Model I captures more than model H by 13:00

- **Status**: REJECTED (holdout_bonferroni: holdout p=0.1287789540153324 vs alpha/m=0.000376 (m=133); subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 1/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I captures more than model H by 13:00: the mean of per-session capture of I minus H (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of I minus H (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "a_name": "I", "b": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "b_name": "H", "horizon": "13:00"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0463 / 0.0104 / 0.0719
- **Holdout p / BH q**: 0.129 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction PASS; holdout_bonferroni FAIL; holdout_retention PASS; walk_forward PASS; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `ae106ce44651c13109424fcca7afeec37890b8d1ab771a4236e4539285ac61c0`

### SX15 — Model I captures more than model H by CLOSE

- **Status**: REJECTED (holdout_direction: holdout effect -0.03397233726578331; holdout_bonferroni: holdout p=0.6469841928092797 vs alpha/m=0.000376 (m=133); holdout_retention: holdout/discovery effect -0.694 vs minimum 0.5; walk_forward: 2/4 post-discovery folds hold the direction; subperiod_years: 7/11 calendar years hold the direction; parameter_sensitivity: 0/2 parameter variants hold the direction in the holdout)
- **Statement**: Model I captures more than model H by CLOSE: the mean of per-session capture of I minus H (u) is positive.
- **Null hypothesis**: The mean of the outcome is zero (null value: 0).
- **Measurement**: One observation per session (outcome: per-session capture of I minus H (u)); Newey-West HAC standard errors over the session series; outcomes measured from the decision close to the horizon close (never earlier).
- **Parameters**: `{"a": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "I", "prov_disp": 0.25, "regime_conf": [1.5, 0.5, 0.75], "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "a_name": "I", "b": {"kind": "policy", "policy": {"allow_reversal": true, "conf_disp": 0.75, "earliest_bar": 0, "first_bar_clv": 0.7, "hold_bars": 0, "lock_deadline_bar": 23, "min_eff": 0.0, "name": "H", "prov_disp": 0.25, "regime_conf": null, "require_break": false, "rev_beyond_range": false, "rev_cutoff_bar": null, "rev_disp": 3.0}}, "b_name": "H", "horizon": "CLOSE"}`; sensitivity: `[{"conf_scale": 0.75}, {"conf_scale": 1.25}]`
- **Tested direction**: positive (source PRE_DECLARED)
- **Samples (discovery / confirmation / holdout)**: 1,347 / 541 / 806
- **Effects (discovery / confirmation / holdout)**: 0.0489 / 0.0389 / -0.0340
- **Holdout p / BH q**: 0.647 / 0.982
- **Checks**: discovery_direction PASS; confirmation_direction PASS; holdout_direction FAIL; holdout_bonferroni FAIL; holdout_retention FAIL; walk_forward FAIL; subperiod_years FAIL; parameter_sensitivity FAIL
- **Fingerprint**: `b5bc9ae797804a1888f336d041cb7696c173940b0fbcedcab41f6c15cf9f9b33`
