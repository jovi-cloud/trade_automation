# QORVEX M3.6 — Early-session direction discovery and the dynamic bias engine: findings and answers

Final historical research extension. Research is frozen after this milestone. Nothing here is activated, connected to
decisions or orders, or changes risk, sizing, stops or targets. Generated detail:
`docs/research/M3_6_OPENING_DIRECTION_REPORT.md` and `docs/research/M3_6_HYPOTHESIS_CATALOGUE.md`. Machine-readable
results: `data/historical_intelligence/reports/m3_6_research_results.json`.

## 1. Executive summary

**On the approved 5-minute NIFTY 50 data, the day's dominant direction cannot be identified reliably from the opening
candles.** None of the 133 pre-registered M3.6 hypotheses validated. The status counts were 0 VALIDATED, 1 PROMISING,
9 EXPLORATORY and 123 REJECTED. The opening-direction signals that looked useful on 2015–2020 discovery data decayed
on the 2020–2022 confirmation data and disappeared on the 2022–2026 holdout:

- The first 5-minute candle's direction was right 54.6 % of the time at the close on discovery data, 51.2 % on
  confirmation data and 48.3 % on the holdout.
- The best dynamic policy found on discovery data, **G**, locks at a median of 09:20 and fell from 54.6 % on
  discovery data to 51.9 % on confirmation data and 49.5 % on the holdout.
- No opening window (5, 10, 15, 20 or 30 minutes) beats a coin flip on the holdout. Holdout accuracies range from
  47.4 % to 52.3 %, and every 95 % confidence interval includes 50 %.
- Waiting does not help. For lock deadlines from 09:20 to 11:15, the best discovery-tuned policy's holdout accuracy
  stays between 47.9 % and 49.7 %.
- One evidence-based reversal (models H and HC) recovered movement on the holdout close horizon (+0.70u per session
  versus G). The same reversal rule *lost* 0.66u per session on confirmation data, so it is EXPLORATORY and not
  usable.
- The only result surviving to PROMISING is the simple 30-minute opening-range breakout baseline (ORB30). It has a
  +4.9 percentage-point lock hit excess at the close on the holdout (p = 0.0034). It fails the Bonferroni threshold
  (0.05/133 = 0.00038), and its captured movement is not significant.

**There is therefore no recommended opening-direction algorithm.** The deterministic state machine
(`src/live_intelligence/opening_direction.py`) is complete, tested and replay-verified. It is suitable as a
transparent read-only *descriptor* of what the open has done so far. It must not be presented as a forecast.

## 2. Governance and scope

- This is a separately identified extension (program `program.m36.v1`), run on the registered dataset only.
- It wrote to a separate store, `data/historical_intelligence/historical_m36_research.sqlite`. The M3.2–M3.5 stores
  were opened read-only, and their row counts were verified unchanged before and after the run.
- M3.5 findings, reports, packs and code are unchanged. Edits to shared code were additive only: two new domains,
  **R** and **S**, in `hypotheses.DOMAINS`.
- Nothing was activated and no process was touched. Real execution and order mutation remain disabled. No risk
  configuration changed.
- All parameters were selected on discovery sessions only. No threshold was relaxed. The holdout was used once for
  the official run (see section 16 for one disclosed metric correction made before that run).

## 3. Data and provenance

| Item | Value |
|---|---|
| Dataset | `NIFTY50_5M_HISTORICAL_CSV:v0001` (genuine 5-minute candles; source CSV hashed, never modified) |
| File SHA-256 | `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362` |
| Content hash | `2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f` |
| Candles / sessions | 203,175 / 2,709 (2,694 eligible; 14 abnormal sessions excluded by the M3.2 quality report) |
| Discovery | 2015-01-09 .. 2020-07-24 (1,354 sessions) |
| Confirmation | 2020-07-27 .. 2022-09-30 (542 sessions) |
| Holdout | 2022-10-03 .. 2026-01-21 (813 sessions; 806 eligible) |
| Official run | `D-7a9c6cfede9d` |
| Results hash | `01a6df4a3ef97f7e28a09872e2cf1e650d807eae44407d2ae06a1654f5ae5059` (the independent re-run reproduced the same hash) |
| Config / registry fingerprint | `760d57d35e739dc4dd179c85837ac18842d5d9a9c4f440470e4da685b2b58b92` / `92eb99530dc78d8a7fad6ba9325689d314b3f1ee49668f18e61cde5c1f01d6b6` |
| Hypotheses (m) / Bonferroni alpha | 133 / 0.000376 |
| Versions | engine `DISCOVERY_ENGINE_VERSION` (unchanged), program `program.m36.v1`, outcome `opening_outcome.m36.v1`, core `opening_direction.m36.v1` |
| Evidence pack (NOT ACTIVATED) | `data/historical_intelligence/live_evidence/qorvex_opening_direction_evidence_v1.json`, content hash `bed4b02dc6fcfe33c46bb90cd1efcca4e8b5c08f7dab49cdc793223ddc3a04a7`, `recommended_policy: null` |

**Timeframe limitation:** only genuine 5-minute candles were used. The earliest decision point is the close of the
first 5-minute bar at 09:20. No 1-minute candles were reconstructed, and no 1-minute or 3-minute behaviour is claimed
(see section 19).

## 4. Methodology

- **Unit u:** the Wilder ATR(14) of 5-minute bars at the previous session's final close. It is known before the open.
  Its discovery-sample volatility terciles fall at 0.083 % and 0.113 % of the previous close.
- **Horizons:** NOON is the close of the 12:00 bar (bar 32), 13:00 is bar 44, and CLOSE is the last bar (bar 74,
  15:30). Bar b closes at 09:20 + 5b minutes.
- **No look-ahead:** every model outcome is measured from the model's own decision close. That is the close of the
  actual lock bar, or of the reversal bar for the reversal decision. Movement before the decision is never credited.
  The open-to-horizon move is reported separately as "credited-from-open" for transparency and is never used as the
  score.
- **Drift adjustment:** moves subtract the discovery mean per-bar drift. "Hit excess" subtracts the discovery
  frequency of the same direction measured from the same bar. Both stop a model being credited for the market's
  average tendency.
- **Selection:** every free parameter (dynamic policy grid, dead zones, reversal grid, cutoffs, regime thresholds)
  was chosen on discovery sessions by one objective: mean captured drift-adjusted movement per session over the
  three horizons. Parameters were frozen and recorded in the configuration fingerprint before any hypothesis was
  registered.
- **Testing:** 133 hypotheses were pre-registered. Each is tested on confirmation and holdout with Newey-West (HAC)
  errors. Bonferroni correction is applied over m = 133 for the holdout, with Benjamini-Hochberg q-values reported.
  Further checks are a 4-fold walk-forward, per-year stability, volatility regimes and parameter sensitivity
  (confirmation threshold ×0.75 and ×1.25 for every policy).
- **Status classes:** DISCOVERED, EXPLORATORY, PROMISING, VALIDATED, REJECTED and INSUFFICIENT_DATA, as defined in
  the engine. Coverage is always reported next to accuracy.

## 5. Outcome definitions and day-type distribution (Workstream A)

Each segment runs from a reference price to a horizon close. With N the net move in u, a "meaningful" move means
|N| ≥ 0.5·√(bars in the segment). The labels are:

- **BULLISH_DOMINANT / BEARISH_DOMINANT:** a meaningful move with efficiency |N|/range ≥ 0.5, adverse excursion
  ≤ 0.5·|N|, and price on the winning side of the reference for at least 60 % of bars.
- **REVERSAL:** a meaningful move, not dominant, whose adverse excursion was itself meaningful and came first.
- **SIDEWAYS:** not meaningful, and both excursions below 1.5× the meaningful threshold.
- **MIXED_OR_UNCLEAR:** everything else.

Labels measured from the open on the holdout (806 sessions):

| Horizon | Bullish dominant | Bearish dominant | Sideways | Reversal | Mixed / unclear |
|---|---|---|---|---|---|
| NOON | 16.6 % | 20.7 % | 27.1 % | 8.8 % | 26.8 % |
| 13:00 | 17.0 % | 21.0 % | 31.6 % | 6.6 % | 23.8 % |
| CLOSE | 17.7 % | 20.5 % | 33.8 % | 7.1 % | 21.0 % |

Only about 38 % of sessions are cleanly directional by the close. A third are sideways and a fifth are mixed. Six
label-parameter variants were run (k_net 0.35 and 0.75, e_min 0.4 and 0.6, t_min 0.5, a_max 0.75). They shift the
label shares, but no hypothesis status depends on the labels, because the tests use continuous drift-adjusted moves.

## 6. Opening windows: 5, 10, 15, 20 and 30 minutes (Workstream A)

Each window model takes the direction of the open-to-window close and is scored from the window close. Holdout
results at the CLOSE horizon:

| Window | Model | Decision time | Coverage | Accuracy (95 % CI) | Captured / session (u) | Status (capture, 3 horizons) |
|---|---|---|---|---|---|---|
| 5 min | A | 09:20 | 100 % | 48.3 % (44.8–51.7) | −0.27 | REJECTED |
| 10 min | C | 09:25 | 100 % | 50.5 % (47.1–53.9) | −0.18 | REJECTED |
| 15 min | D | 09:30 | 99.9 % | 49.9 % (46.5–53.4) | −0.16 | REJECTED |
| 20 min | E | 09:35 | 100 % | 50.0 % (46.6–53.4) | −0.10 | REJECTED |
| 30 min | F | 09:45 | 99.9 % | 52.3 % (48.9–55.7) | +0.10 | REJECTED |

Adding a discovery-chosen dead zone (models A*, C*, D*, E*, F*) cuts coverage but does not improve accuracy. For
example, F* covers 35 % of sessions at 51.1 %. Longer windows are slightly less bad, but none is reliable.

## 7. First-candle analysis (Workstream B)

The tests covered direction, body, range, close location, upper and lower wicks, signed body/range, and the gap,
each against the move from 09:20 to NOON and to the close (hypotheses RF01–RF16). All were REJECTED except RF10
(lower wick → close), which is EXPLORATORY. RF10's sign flipped between confirmation and holdout, so it is not usable.

Holdout descriptive shares, for whether the move from 09:20 to the close continues the first candle's direction:

- **Bullish first candle (337 sessions):** continues 48.7 % of the time. Large bodies: 50.0 %. Closing at the high:
  47.5 %.
- **Bearish first candle (469 sessions):** continues 48.0 %. Large bodies: 46.9 %. Closing at the low: 46.1 %.

On discovery data, bearish first candles continued 56–61 % of the time. That effect has not persisted.

## 8. Subsequent-candle confirmation (Workstream B)

The tests covered second-candle continuation beyond the first candle's extreme, an opposite break, a failed break,
the range ratio, the rejection wick, the count of same-colour candles among the first three, and a third-candle
breakout of the 10-minute range (RC01–RC14). All were REJECTED. Model **B** commits only when the second candle
breaks the first candle's extreme. It covers 34 % of sessions at 53.1 % holdout accuracy (47.2–59.0 %). Its CLOSE
hit excess is EXPLORATORY and its captured movement is negative.

Holdout continuation at the close, with the move measured from 09:25:

| Pattern | Holdout sessions | Continuation at close |
|---|---|---|
| Bullish first candle, second candle continues | 99 | 51.5 % |
| Bearish first candle, second candle continues | 113 | 49.6 % |
| Failed second candle (bull / bear) | 20 / 41 | 35.0 % / 39.0 % |

The failed-second-candle cells are below the minimum sample size for testing. They are descriptive only.

## 9. Opening context (Workstream B)

The eight context flags were: gap aligned or opposed, previous-day direction aligned, open outside the previous
range, high volatility, large first candle, wide previous range, and previous close location aligned. Each was
tested as a modifier of the 15-minute direction (RX01–RX16) and all were REJECTED. Holdout accuracy at the close
with and without each flag:

- Gap aligned: 53.8 % (132 sessions) versus 49.2 %.
- Large first candle: 46.4 % (528 sessions) versus 56.7 % (277). This points the opposite way from the continuation
  intuition. It is descriptive only and was not significant after correction.
- Every other flag: between 46.6 % and 51.3 %.

## 10. Dynamic bias state machine (Workstream C)

`src/live_intelligence/opening_direction.py` (`opening_direction.m36.v1`) is deterministic, versioned and
bar-by-bar. It uses only completed bars.

**States:** UNCONFIRMED, PROVISIONAL_BULLISH/BEARISH, CONFIRMED_BULLISH/BEARISH (pending a hold) and
FINAL_BULLISH/BEARISH (locked).

**Rules:**
- **Provisional:** the close is at least `prov_disp`·u from the open.
- **Confirmation:** the close is at least the confirmation threshold·u from the open, and path efficiency is at
  least `min_eff`. Optionally a "break" is also required: at 09:20, a close-location test; later, a close beyond
  the session's high or low so far.
- **Lock:** after `hold_bars` further bars that still meet the threshold. A pending confirmation is invalidated if
  the close falls back below the threshold.
- **No forced lock:** after the lock deadline the window closes and the state stays UNCONFIRMED ("no reliable bias
  for this session").
- **No mandatory wait:** a lock can happen at 09:20.

Every transition records its bar, time and a plain-language reason. Each result also carries supporting and
contradicting evidence and an invalidation level.

**Discovery-selected policy G:** confirmation threshold 0.75u, no break requirement, no efficiency filter, earliest
bar 0, deadline 11:15 (bar 23), no hold. Under G, 71 % of holdout sessions lock at 09:20 and 99 % by 09:45, so the
best discovery policy is essentially "first candle direction with a small threshold". That is why its decay matches
model A's.

**Engineering verification:**
- The vectorised research runner reproduces the core exactly (lock bar, direction, reversal, initial bias and
  confirmation bar). Mismatches for G, H, HC and I over all 806 holdout sessions: 0, 0, 0, 0.
- The unit recomputed from 14 sessions of prior bars only matches the research unit exactly (maximum difference 0).
- The truncation check (40 sessions × 75 bars × 4 policies, each snapshot built from inputs cut at that bar) found
  0 look-ahead violations.

## 11. One-reversal policies (Workstream D)

A reversal is allowed at most once, after the lock and up to a cutoff. It fires only when *all* of these hold:
- The close is at least `rev_disp`·u against the lock close.
- Price is on the opposite side of the session open.
- Optionally, the close is beyond the session's high or low at the time of the lock.

A single opposite candle never triggers a reversal unless it alone satisfies all of these conditions. The tests
cover this case.

The discovery selections were: H has `rev_disp` 3.0u with no range condition and no cutoff; HC is the same with a
13:00 cutoff (bar 44).

| Model | Period | Reversals by close | Reversal accuracy | Benefit / session vs G at close | Status of "beats G at close" |
|---|---|---|---|---|---|
| H | Discovery | 622 of 1,346 | 54.2 % | +0.48u | — |
| H | Confirmation | 300 of 541 | 46.7 % | **−0.66u** | — |
| H | Holdout | 428 of 806 | 53.3 % | +0.70u | EXPLORATORY (SX09) |
| HC | Holdout | 362 of 806 | 53.9 % | +0.64u | EXPLORATORY (SX12) |

The reversal rule's value changes sign across periods, failing the confirmation-direction and walk-forward checks.
At NOON and 13:00, reversals help nobody (benefit ≈ 0, REJECTED). **Comparing the three options (none, one, or one
before a cutoff), none is reliably better than the others.**

## 12. Earliest reliable lock time (Workstream E)

For each lock deadline, the best discovery policy was re-selected. All figures are at the CLOSE horizon, with
accuracy measured from the actual lock close:

| Deadline | Discovery accuracy | Confirmation accuracy | Holdout accuracy | Holdout coverage |
|---|---|---|---|---|
| 09:20 (bar 0) | 55.0 % | 51.5 % | 47.9 % | 81 % |
| 09:25 | 54.6 % | 50.7 % | 49.5 % | 93 % |
| 09:30 | 54.9 % | 50.6 % | 49.7 % | 89 % |
| 09:35 | 55.0 % | 50.3 % | 49.3 % | 93 % |
| 09:45 | 55.1 % | 50.3 % | 49.5 % | 94 % |
| 10:00 | 55.1 % | 50.7 % | 49.4 % | 95 % |
| 10:15 | 55.0 % | 50.7 % | 49.4 % | 95 % |
| 10:45 / 11:15 | 54.6 % | 51.9 % | 49.5 % | 100 % |

**No lock time is reliable.** The pattern is the same at every deadline: about 55 % on discovery, about 51 % on
confirmation and about 49 % on the holdout.

A descriptive note on G's holdout lock buckets: locks at 09:25 were right 62.4 % of the time (117 sessions, CI
53–71 %), while locks at 09:20 were right 46.7 % (570 sessions). This is a post-hoc subgroup of an untested split.
It was not pre-registered, is subject to multiple comparisons, and must not be used without new forward data.

## 13. Model comparison (Workstream F)

Holdout results at the CLOSE horizon. Accuracy is the lock decision's accuracy, measured from the lock close:

| Model | Description | Coverage | Accuracy (95 % CI) | Hit excess | Captured / session (u) |
|---|---|---|---|---|---|
| A | First 5-minute candle | 100 % | 48.3 % (44.8–51.7) | −2.2 pp | −0.27 |
| B | First candle + second-candle confirmation | 34 % | 53.1 % (47.2–59.0) | +3.2 pp | −0.07 |
| C | First 10 minutes | 100 % | 50.5 % (47.1–53.9) | +0.1 pp | −0.18 |
| D | First 15 minutes | 99.9 % | 49.9 % (46.5–53.4) | −0.4 pp | −0.16 |
| E | First 20 minutes | 100 % | 50.0 % (46.6–53.4) | −0.3 pp | −0.10 |
| F | First 30 minutes | 99.9 % | 52.3 % (48.9–55.7) | +2.0 pp | +0.10 |
| G | Dynamic confirmation (discovery-selected) | 100 % | 49.5 % (46.1–53.0) | −0.9 pp | −0.33 |
| H | G + one reversal | 100 % | 49.5 % lock; 53.3 % reversal | −0.9 pp | +0.37 |
| HC | G + one reversal before 13:00 | 100 % | 49.5 % lock; 53.9 % reversal | −0.9 pp | +0.30 |
| I | H + volatility-aware thresholds | 99.8 % | 49.6 % lock; 54.6 % reversal | −0.8 pp | +0.34 |
| ORB30 | 30-minute opening-range breakout | 82 % | 54.9 % (51.0–58.6) | +4.9 pp | +0.17 |
| MAJORITY | Always the discovery-majority direction (bearish) | 100 % | 52.5 % | −2.9 pp | −0.50 |
| ALWAYS_SIDEWAYS | Never commits | 0 % | — | — | 0 |

- Model I's volatility-aware thresholds (LOW 1.5u, NORMAL 0.5u, HIGH 0.75u) do not beat H (SX13–SX15, all
  REJECTED).
- G does not beat the simple first-candle model (SX01–SX03 REJECTED) or the 30-minute window (SX04–SX06 REJECTED).
- The three-class balanced accuracy (bullish / bearish / sideways) is 0.33–0.37 for every model, which is chance
  level.

## 14. Statistical validation summary (Workstream G)

| Domain | VALIDATED | PROMISING | EXPLORATORY | REJECTED |
|---|---|---|---|---|
| R: windows, first and subsequent candles, context (76) | 0 | 0 | 1 | 75 |
| S: dynamic models, reversals, comparisons (57) | 0 | 1 | 8 | 48 |

- **Non-rejected results:**
  - SM36 (ORB30 hit excess at CLOSE) is PROMISING (q = 0.38).
  - The EXPLORATORY results are RF10; SR03 and SR06 (the reversed direction is right by the close); SX09 and SX12
    (reversal beats G at the close); SM17 (H capture at the close); SM32 (ORB30 hit excess at NOON); and SM04 and
    SM06 (model B hit excess).
- **Reproducibility:** an independent in-memory re-run reproduced results hash `01a6df4a…5059` exactly.

## 15. Robustness

- **By year:** results are erratic. G's accuracy at the close by calendar year was:
  - 2015–2018: 53.7 %, 56.5 %, 50.0 %, 61.2 %
  - 2019–2022: 49.6 %, 52.4 %, 51.8 %, 56.7 %
  - 2023–2026: 45.3 %, 46.1 %, 55.1 %, 42.9 % (2026 is a partial year)

  Model A follows the same pattern. Full tables are in the generated report, section 14.
- **By unit-volatility regime** (all eligible sessions, close): G scores 51.2 % in LOW, 54.1 % in NORMAL and 52.6 %
  in HIGH. These figures are in-sample-weighted, because they include discovery sessions. The per-period tables show
  the decay.
- **Parameter sensitivity:** every policy hypothesis was re-tested with the confirmation threshold at ×0.75 and
  ×1.25. The sensitivity check failed for 27 policy and comparison hypotheses, so the policies' results depend on
  the exact threshold, which is a further sign of fragility.
- **Label sensitivity:** strong accuracy varies with the label thresholds as expected (13–29 %). The ranking of
  models does not change.

## 16. Evaluation-integrity disclosure (metric correction before the official run)

Two unpublished dry runs wrote to temporary directories outside the repository. They found that the first scoring
design measured reversal models by their *final* state. Under that design, H, HC and I showed 63–67 % "accuracy",
and their hit-excess hypotheses passed all checks (9 VALIDATED).

This was a survivorship artefact, not skill. A losing lock is reversed, after an average −3.8u first segment, and so
drops out of the non-reversed group. The surviving locks (holdout: 71–82 % "accurate") are selected by the future
path. The reversed decisions themselves were right only 50–53 % of the time, against a base rate of about 50 %.

The scoring was corrected to be decision-level before the official run:
- the lock is scored from the lock close, whether or not a reversal follows;
- the reversal is scored separately from its own close;
- the final-state figure is kept only as a labelled, survivorship-biased number.

No model parameter changed: selection is discovery-only and uses captured movement, which was always correct. The
correction removed every VALIDATED result. It made the evaluation stricter, never looser.

## 17. Answers to the research questions

1. **Can the dominant direction be identified from the opening candles?** No. Not with genuine 5-minute data. Every
   window from 5 to 30 minutes is at chance level on the holdout.
2. **Is the first candle informative?** It was on discovery data (about 55 %). It is not now (48 % on the holdout).
   Its body, wicks, close location and the gap carry no validated information.
3. **Do subsequent candles confirm it?** Second-candle continuation or failure does not validate. Model B (break
   confirmation) is EXPLORATORY with 34 % coverage.
4. **Does context help?** No context flag improves holdout accuracy significantly.
5. **Does a dynamic, evidence-based lock beat fixed windows?** No (SX01–SX06 REJECTED).
6. **Does one reversal help?** Not reliably. It is positive on the holdout close and negative on confirmation data.
7. **Earliest reliable lock time?** None exists in this data.
8. **Can sideways days be identified?** Not usefully. When the abstaining models (C*, E*, F*, B) decline to commit,
   the day is sideways at the close 40–45 % of the time. The holdout base rate is 37–39 %. This small lift was not
   pre-registered or tested, and no sideways classifier is supported.
9. **What is actually supported?** A transparent description of the open, and the PROMISING ORB30 observation that
   needs forward data.

## 18. Recommended algorithm

**None.** The recommendation rule was fixed in `scripts/run_m3_6_research.py` before the run. It requires every
CAPTURE and HIT_EXCESS hypothesis of a policy to be VALIDATED at all three horizons. No policy met it, so the
evidence pack records `recommended_policy: null`. The deterministic engine may be shown only as a descriptor of the
open, labelled "no validated forecasting value".

## 19. Genuine 1-minute data required for exact validation

To test claims about the first 1-minute or 3-minute candles, the minimum data needed is:
- Genuine exchange 1-minute OHLC for NIFTY 50 spot, plus ideally the current-month future. It must be licensed, with
  provenance recorded, and never reconstructed from 5-minute bars.
- Coverage of at least 2015–2026 (about 2,700 sessions) to reproduce the same 50/20/30 split. As a floor, at least
  750 sessions are needed for a 300-session holdout at the engine's adequacy level.
- The same quality controls as M3.2 (abnormal and special sessions, gaps, duplicate bars), a registered dataset ID,
  a content hash and a permission record.
- The pre-open (09:00–09:08) indicative price, if a gap-based claim is to be tested at the 1-minute level.
- Ideally, volume or futures open interest. The current dataset has zero volume.

Until such data is registered, any 1-minute or 3-minute statement is unsupported.

## 20. Live intelligence design (Workstream H, offline only)

The design is in `docs/research/M3_6_LIVE_AND_UI_SPEC.md`. In summary:
- It is a read-only descriptor fed by completed 5-minute bars, using the same core that the research replay
  verified.
- The research pack is used only for context and is NOT ACTIVATED.
- The descriptor never touches decisions, orders, risk, sizing, stops, targets or WAIT → QUALIFIED.

## 21. Tests and regression results

- **Focused tests:** `tests/test_m3_6_opening_direction.py` has 25 synthetic tests, all passing. They cover:
  - every state-machine case: provisional, unconfirmed, early and late lock, close-location rule, break rule, hold,
    invalid confirmation and re-confirmation, the deadline without a forced bias, one reversal, the allowance being
    consumed, no second reversal, a single opposite candle, the other-side-of-open rule, the cutoff, the
    no-reversal policy, symmetry, session completion and regime thresholds;
  - the no-look-ahead truncation test;
  - research integrity: core/vectorised parity on synthetic frames, discovery-only selection (identical after
    perturbing every post-discovery bar), scoring from the decision close, reversal segments, the summary
    calculations, label consistency, disjoint periods, hypothesis registration, the multiple-testing count, pack
    tamper detection and reproducibility.
- **Full isolated regression** (`scripts/run_isolated_tests.py`, all `tests/test_*.py` modules): 2,768 tests, 31
  failures, 45 errors, 123 skipped. The M3.5 baseline was 2,743 tests, 29 failures and 45 errors. The 25 extra tests
  are M3.6's. No baseline failure disappeared, and two new failures appeared. Both are unrelated to M3.6 (no
  M3.6-changed module is imported by either test or by `collector_cli`):
  - `test_ui_performance_optimisation…test_large_file_tail_read…` took 52.4 ms against a 50 ms limit. It is
    **environment-dependent** (timing) and passes on an isolated re-run.
  - `test_recovery_runtime_integration…test_08_to_15_session_renewal…` is **environment- and date-dependent**. The
    test refreshes the Kite instrument cache through the real `.kite/` path. The cache dates from 22-Dec, so on
    23-Dec it counts as stale and the test tries to rewrite it. The isolation guard blocks the rename and delete, so
    the test fails, as it does again on re-run. Its sibling `test_01_and_02` is in the baseline. As a side effect,
    the guard does not block temp-file creation, so the two runs left 8 stray `.kite/.kite_instruments_*.tmp` files
    (2,568 bytes in total). They were not opened, are git-ignored, and were left in place because `.kite/` is
    protected. Removing them and fixing the test's cache path both need owner approval.

## 22. Git preservation report

- HEAD is unchanged (`17e380210d425196554ff99841e2c382a010d5a8`). There are no staged files and no stash entries.
  Nothing was committed, discarded or overwritten.
- Status entries went from 776 to 790. All 14 new entries are untracked:
  - 9 M3.6 files: 2 source modules, 1 script, 1 test file and 5 documents.
  - The evidence pack.
  - 4 SQLite `-wal`/`-shm` sidecars. These came from the read-only before/after row-count checks on the lab and
    M3.5 stores. The `-wal` files are 0 bytes, and the main database files were not modified (their last write times
    are 21-Dec and 22-Dec).
- `hypotheses.py` (adding domains R and S) was already modified before M3.6, so it does not add a new status entry.
- The M3.6 store `historical_m36_research.sqlite` and the report JSON are git-ignored (`*.sqlite`, `reports/`).

## 23. Production safety verification

- The risk configuration hash is unchanged: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`.
- The historical evidence gate is DISABLED, `REAL_EXECUTION_AVAILABLE` is False and `order_mutation_enabled()` is
  False.
- All processes are unchanged and alive: engine 29916/24140, supervisor 28120/30912 and UI 5820/22580. None was
  stopped, started or restarted.
- There was no Kite authentication or verification, no session-file or log changes, no migrations, no PostgreSQL
  access, no monitoring or recovery changes, and no edits to the collector import closure (verified by import check).
- The M3.2–M3.5 store row counts were identical before and after the run.

## 24. Future live integration specification

See `docs/research/M3_6_LIVE_AND_UI_SPEC.md`, sections 3–6: activation prerequisites, data contract, labelling
rules and a forward-validation protocol. The minimum prerequisites are:
- a forward-validation period of at least 250 live sessions logged read-only;
- at least one VALIDATED opening-direction hypothesis on forward data;
- explicit owner approval.

## 25. M4.0 handover

See `docs/handover/M4_0_HANDOVER_AFTER_M3_6.md`. Historical research is frozen. The next milestone is M4.0: in-app
Kite authentication and market-data connection management. It awaits explicit approval.
