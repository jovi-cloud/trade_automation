# QORVEX M3.7 — Findings and answers (continuous price-action intelligence)

Research only; **NOT ACTIVATED.** Real execution and order mutation remain disabled. All pressure is
PRICE-ACTION-DERIVED from 5-minute OHLC. Companion documents: methodology / specification
(`M3_7_PRICE_ACTION_METHODOLOGY_AND_SPEC.md`), generated report (`M3_7_PRICE_ACTION_REPORT.md`), hypothesis
catalogue (`M3_7_HYPOTHESIS_CATALOGUE.md`).

## 1. Bottom line

The engine produces deterministic, causal, readable candle-by-candle narratives, and its BUY / SELL amplitudes
are a well-behaved, independent, calibrated description of how bullish or bearish the candles *looked*. As a
**predictor** it is weak: **no hypothesis is VALIDATED** (0 / 76). The narrative state carries a small positive
directional edge that is consistent in sign across discovery, confirmation and holdout but is not statistically
strong enough to survive the multiple-testing correction (best: 120-minute hit excess, holdout p = 0.0008 against
the Bonferroni threshold 0.00066, BH q = 0.062). Holdout accuracy of the state is 50.1% (15m) to 52.8% (120m).
It does not beat simple 30-minute momentum or the opening-range state. Weakening and transitions do **not**
anticipate reversals — the old direction tends to resume. The engine is useful as an *explanation* layer, not as a
signal. The negative M3.6 result stands and is not revisited.

## 2. Evidence pack (official run)

| Item | Value |
|---|---|
| Run | `D-0ac6cfbad531` (program.m37.v2; shared discovery engine unchanged) |
| Results hash | `39763490a29428bed0bc69460b49bb26a7aaff017225e27586efe4566f9814c5` (independent re-run: identical) |
| Config / registry fingerprint | `6e7bdfacc60fc1b5d511802626dc1fa8000e90317c18c699aeab6dae301e8a61` / `6db544bbbf3daf447128a9c4d834738cb88d4a663d65b1d918bef177a74ba74e` |
| Hypotheses | m = 76; Bonferroni α/m = 0.000658 |
| Status counts | VALIDATED 0, PROMISING 10, EXPLORATORY 2, REJECTED 64 |
| Evidence pack | `data/historical_intelligence/live_evidence/qorvex_price_action_evidence_v2.json`, hash `75f7d70d64e7fd1351a922ffb805c5761f1fba378188a0e9a2bb801a2ace0924`, NOT ACTIVATED |
| Store | `data/historical_intelligence/historical_m37_research.sqlite` (separate; M3.2–M3.6 stores verified unchanged) |
| Report JSON | `data/historical_intelligence/reports/m3_7_research_results.json` |
| Dataset | `NIFTY50_5M_HISTORICAL_CSV:v0001`, SHA-256 `48c3a7b0…7362`, content hash `2d7f55fc…325f` (verified) |
| Replay | 0 / 806 holdout state-sequence mismatches (live core vs research arrays); unit from 14 prior sessions identical (max diff 0); future-perturbation check 40 sessions × 7 cut bars: 0 violations; two independent passes hash `2bdc3de4…5886` (match) |
| Superseded | program.m37.v1 run `D-4c7100c0e220` (hash `8e0c84d5…a4d0`) and pack `qorvex_price_action_evidence_v1.json` (hash `85510009…edb6`) — per-session-mean weighting artefact (§5); retained unmodified, not to be used |

## 3. Hypothesis results (holdout effect; sums per session in u unless stated)

| Group | IDs | Discovery / confirmation / holdout direction | Status |
|---|---|---|---|
| Narrative state direction, drift-adjusted move | UE01–UE04 | positive in all three periods at every horizon | PROMISING at 15m (p 0.047) and 120m (p 0.045); REJECTED at 30m (p 0.070) and 60m (p 0.151) |
| Narrative state hit excess | UE05–UE08 | positive at 120m in all periods | UE08 PROMISING (p 0.0008, q 0.062); others REJECTED |
| New BULLISH / BEARISH entry | UE09–UE12 | positive in all periods | UE09 (15m) PROMISING p 0.022; 30–120m REJECTED (p 0.09–0.18) |
| Move to TRANSITIONING predicts a move against the old state | UE13–UE16 | **negative** in all periods | REJECTED (the old direction tends to resume) |
| Engine beats LAST_CANDLE | UB05–UB08 | positive | PROMISING at 15m / 30m / 120m (holdout +0.012 to +0.048u per bar), REJECTED at 60m |
| Engine beats FIRST_CANDLE | UB01–UB04 | mixed by period | UB01 PROMISING, UB02 / UB04 EXPLORATORY, UB03 REJECTED |
| Engine beats STRUCTURE (HH/HL) | UB17–UB20 | positive, small | UB17 (15m) PROMISING; others REJECTED |
| Engine beats MOMENTUM_6 | UB09–UB12 | ≈ 0 / negative in holdout | REJECTED |
| Engine beats OPENING_RANGE | UB13–UB16 | negative | REJECTED (the opening-range state is the better simple descriptor) |
| Single-candle components (6) | TF01–TF24 | inconsistent signs across periods | all REJECTED |
| Single-candle total evidence | TF25–TF28 | positive on discovery, negative on holdout at 15–60m | REJECTED |
| Accumulated net amplitude sign | TF29–TF32 | positive in all periods | TF32 (120m) PROMISING p 0.029; 15–60m REJECTED |
| Rejection at session extremes (continuation of the rejected side's opponent) | TE01–TE04 | **negative** in all periods | REJECTED — after a rejected advance price more often recovers upward (holdout pooled −0.32u per rejected advance at 120m, CI −0.59..−0.04) |
| Weakening predicts a move against the state | TE05–TE08 | **negative** in all periods | REJECTED |

Consistent *reversed* effects (rejections, weakening, transitions) were pre-registered in the opposite direction.
Re-testing them with the sign flipped on the same holdout would be holdout tuning; they are recorded as forward
hypotheses only.

## 4. Answers to the research questions

1. **Sustained vs temporary buying.** Partly. A sustained BULLISH state (accumulated amplitude, entry threshold,
   persistence rules) is followed by a slightly positive drift-adjusted move (holdout pooled +0.024u per committed
   bar at 15m, +0.13u at 120m; CIs include 0) and beats the single latest candle (UB05/06/08 PROMISING), which
   itself has no edge (holdout accuracy 49.1–50.1%). The single-candle components cannot tell sustained from
   temporary buying (all TF REJECTED). Not validated.
2. **Sustained vs temporary selling.** Same mechanism and the same answer; holdout precision of BEARISH states
   49.3% (15m) to 51.9% (120m), slightly below BULLISH (50.8–53.5%).
3. **Weakening before transitions.** Weakening is followed by a transition within 6 bars slightly more often
   (holdout 74.0% vs 68.7% otherwise; discovery 74.4% vs 70.4%), so it does flag fragility — but it does **not**
   anticipate the next price move: after weakening, price tends to continue in the state's direction (TE05–TE08
   negative in all periods, REJECTED).
4. **Rejected advances / declines.** Detectable, frequent (≈ 3.6 rejected advances and 3.3 rejected declines per
   session) and **not** predictive of reversal. Rejected advances are more often followed by further upside
   (holdout pooled −0.07u at 30m, −0.32u at 120m in the expected direction); rejected declines ≈ 0.
5. **Failed movements and recoveries.** RECOVERY (a break of the previous bar reversed) is common (≈ 17 per side per
   session) and has no directional value (holdout pooled −0.03..+0.06u, all CIs include 0; TF13–TF16 REJECTED).
6. **Short-horizon improvement.** Accumulation helps relative to single candles: net-amplitude sign and the
   narrative state are positive in every period while single-candle evidence flips sign out of sample. The
   improvement is small (holdout accuracy +1.0 to +2.6 points over the last candle) and only partly significant.
7. **Transitions vs subsequent behaviour.** New entries are followed by a small move in the new direction (UE09
   15m PROMISING; pooled +0.04u at 30m) but 48.7% of entries leave the state within 3 bars and 50.1% of entries
   see an adverse 15-minute move. Moves to TRANSITIONING are followed by resumption of the old direction.
8. **Performance vs baselines.** Better than LAST_CANDLE, FIRST_CANDLE and STRUCTURE by small margins
   (PROMISING / EXPLORATORY), not better than MOMENTUM_6 (REJECTED) and worse than the opening-range state, which
   has the best holdout descriptive profile (accuracy 51.3–55.0%, pooled edge +0.03 to +0.19u at 52–46% coverage).
   No comparison is VALIDATED.
9. **Regime robustness.** Weak. 30-minute pooled edge by year is positive in all 11 years (0.01–0.18u) but small
   and declining after 2020; by volatility regime the holdout edge is +0.075u (LOW), −0.012u (MID), −0.029u
   (HIGH): the little edge there is disappears in higher volatility. Accuracy by year 48.5–52.1%.
10. **Too many false changes?** Yes. Holdout: 6.9 entries and 6.5 transitions per session, 2.9 direction flips per
    session, mean directional state duration 4.8 bars (24 minutes), 48.7% of entries exit within 3 bars. The
    state is directional on 44% of bars (NEUTRAL 25%, TRANSITIONING 31%). Raising the entry quantile to 0.80
    reduces coverage to 35% without improving accuracy (15m 50.6%, 120m 52.8%).

Additional measurements:
- **Conviction** does not order outcomes. Holdout 120m accuracy: WEAK 53.6%, MODERATE 53.3%, STRONG 52.3%;
  pooled edge WEAK +0.30u, STRONG +0.04u. It describes how one-sided the candles were, not reliability.
- **Amplitude calibration** orders volatility, not direction (methodology §5).
- **Lag.** Net-amplitude change is strongly correlated with the same bar's return (0.72, by construction) and
  uncorrelated with every later bar (|r| ≤ 0.016 holdout for k = 1..12). Price-action pressure is coincident, not
  leading: it describes the move as it happens.
- **Balanced accuracy (3-class: up / flat / down, flat = discovery lower tercile of |move|)** 36.7–37.1% for the
  engine against 33.3% chance; false commitment (committed bar followed by a meaningful opposite move) 34–36%.
- **Remaining MFE / MAE after entries** are nearly symmetric (holdout 30m: 1.65u vs 1.59u; 120m: 3.07u vs 3.01u).
- **Combinations.** Each component alone and the equal-weight combination have holdout pooled 30m edges between
  −0.019u and +0.007u; leaving any one component out changes nothing material. No component carries the others.

## 5. Failures and how they were handled

- **Session-weighting artefact (program.m37.v1).** The first official run aggregated each session as the mean over
  its commitments. Because later bars determine how many commitments a session has, this manufactures effects on
  a random walk (synthetic proof: t = −5.2 / +4.3 / +2.7 for extension / entry / rejection). v1 reported 3
  VALIDATED hypotheses (rejection at 60m / 120m, entry at 15m) that were artefacts. Detected during result
  scrutiny (an opening-range baseline showed 55% accuracy with a negative session-weighted edge), proven on
  synthetic data, fixed by switching to the per-session sum (definitions and parameters unchanged), covered by a
  regression test, and re-run as v2. The v1 run and pack were retained unmodified and marked superseded.
- **Descriptive edge discrepancy.** The same artefact affected v1's descriptive "edge per committed bar"; v2
  reports pooled edges with session-clustered intervals.
- No other test or replay failure occurred in the official run.

## 6. Limitations

- OHLC only: no order flow, depth, aggressor side or volume; "buying / selling pressure" is an interpretation of
  candle shape and position.
- Genuine 5-minute candles only; intrabar ordering of high and low is unknown.
- Fixed a-priori weights, half-life and quantiles; better settings may exist but would need fresh data.
- The holdout has now been examined by M3.2–M3.7; only forward data is fully independent.
- Bar-level metrics overlap heavily and are descriptive; inference uses one observation per session.
- State, swings and amplitudes reset at each session; overnight context is ignored.
- Percentiles and conviction are distribution positions, never probabilities.

## 7. Acceptance criteria

| # | Criterion | Evidence |
|---|---|---|
| 1 | Deterministic, candle-by-candle engine with persistent memory | `PressureNarrator`; determinism hash match; replay tests |
| 2 | Independent BUY and SELL amplitudes, not summing to 100% | correlation 0.053; percentile sum 0..199; tests |
| 3 | Scale calibrated and documented with historical evidence; limitation reported | methodology §5; amplitude tables in the report |
| 4 | States, conviction (not probability), invalidation, what changed | spec §6–7; `explain()` tests |
| 5 | Single opposite candle cannot reverse; stale interpretations cannot persist | state-machine tests; random-session no-direct-flip test |
| 6 | Features tested independently and in combination | TF01–TF32, combination / leave-one-out table |
| 7 | Research questions 1–10 answered with metrics at 15 / 30 / 60 / 120m | §4; report sections 4–15 |
| 8 | Baselines compared | UB01–UB20; report sections 4–6 |
| 9 | Chronological split, no look-ahead, overlap control, multiple-testing correction, CIs, sample sizes | engine checks; future-perturbation 0 violations; session-sum unit; Bonferroni / BH; clustered CIs |
| 10 | Every hypothesis recorded with status; no repeated holdout tuning | catalogue (76); v1 → v2 changed aggregation only, disclosed |
| 11 | Evidence pack with run IDs and hashes, NOT ACTIVATED, never overwritten | §2; v1 pack retained |
| 12 | Tests on isolated temporary data | `tests/test_m3_7_price_action.py` (34 tests) via `run_isolated_tests.py` |
| 13 | Honest report of limited predictive value | §1, §3, §4 |
| 14 | No production integration or activation | no imports from / into evaluator, orchestrator, risk, execution, broker; safety test |
