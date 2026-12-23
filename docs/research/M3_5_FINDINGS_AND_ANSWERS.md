# QORVEX M3.5 findings and answers

Research only. Every number below is a historical conditional frequency or a historical average on NIFTY 50
5-minute index candles (2015-01 to 2026-01); none is a calibrated probability, a forecast guarantee or a
trading signal. Real execution and order mutation remain disabled. Forward validation has not been done.

Source: run `D-e09364de95ce` (results hash `0c9a0c16…e337`, reproduced exactly by an independent re-run),
dataset content hash `2d7f55fc…325f`, live evidence pack `82ea6d04…9c79`. Full tables are in
`M3_5_RESEARCH_REPORT.md`; every hypothesis is in `M3_5_HYPOTHESIS_CATALOGUE.md`.

## Short answers

| Question | Answer |
|---|---|
| Does crossing PDH or PDL lead to more continuation than crossing an arbitrary level at the same distance? | No. Placebo-adjusted continuation frequencies are within about ±2 percentage points in every family and horizon, in discovery and holdout alike. |
| Is there a measurable post-crossing behaviour at all? | Weakly, in the opposite direction to the "breakout" narrative: after a PDH upward cross, the favourable net move and excursion balance are lower than at placebo levels (PX04, PX05, PX10, PX15 PROMISING, all negative). |
| Do close-confirmed breakouts behave better than wick crosses? | Raw continuation is a few points higher (for example PDH 60m: 41.0% close-confirmed vs 39.9% any cross), but the placebo-adjusted difference is close to zero; the higher raw frequency is explained by distance and timing, not by the level. |
| Do failed breakouts / breakdowns mean-revert? | Some support for failed PDL breakdowns: the 120-minute excursion balance back inside is above placebo in all three periods (PF30 PROMISING, holdout n = 167). It is not VALIDATED and does not survive costs as a trade. |
| PDH vs PDL: are they different? | No significant difference (all 18 symmetry tests REJECTED). |
| Any conditional scenario with an edge? | No VALIDATED scenario. Q03 (PDH crossed in high volatility: less continuation than placebo) is PROMISING; others are EXPLORATORY, REJECTED or INSUFFICIENT_DATA. The single autonomous scenario promoted from the screen has only 34 holdout events (INSUFFICIENT_DATA). |
| Is anything tradable after costs? | No. All 18 trade-like tests (PT01–PT18) are REJECTED; mean net return per trade after the approved ₹60 round-trip cost is about −0.57% to −0.63%. |
| Are historical frequencies stable enough to show live? | Yes, as descriptive context: 69 of 72 calibration cells are CONSISTENT (pre-holdout frequency inside the holdout 95% interval); three PDL 120-minute cells (downward cross crossed-back; close breakdown reversal and crossed-back) are INCONSISTENT and are flagged as such. |
| Does the live volatility forecast work? | Yes, as a range estimate: out-of-sample R² vs the seasonal baseline 0.44–0.46 for 15/30/60 minutes and 0.33 for the rest of session; the 80% band covers 80–81% of holdout outcomes for 15–60 minutes but only 73% for the rest of session. |

Status totals: 143 hypotheses; 0 VALIDATED, 10 PROMISING, 27 EXPLORATORY, 7 INSUFFICIENT_DATA, 99 REJECTED.
Multiple-testing: Bonferroni α/m = 0.00035 and Benjamini–Hochberg q are reported; no result reaches q < 0.40.

## Workstream A — live volatility forecasting

- Model: the frozen M3.4 ATR model, coefficients verified identical to run `D-24e29d610df0`. No refit on new data.
- Range bands: discovery residual quantiles within the time-of-day ATR% tercile; holdout 80% coverage
  80.9% (15m), 80.9% (30m), 79.7% (60m), 73.4% (rest of session). The rest-of-session band is too narrow and
  the forecast is biased high by 0.16 log points; the UI shows it, but it should be read with that caveat.
- High-volatility cells are slightly under-covered (78–79% for 15–60 minutes; 66% in the 30-session replay).
- Classification (low / normal / elevated / unusual level; contracting / stable / expanding trend) is descriptive.
  Level classes separate realised ranges as expected (LOW −0.47, NORMAL −0.14, ELEVATED +0.35 log vs seasonal).
  UNUSUAL pools both tails and its average is not meaningful on its own. The trend classes do not change the
  ATR-model error materially (−0.07 to −0.10), so "expanding" / "contracting" is context, not a forecast input.
- Absolute move: the median |close-to-close move| is about 0.42–0.46 of the forecast range.

## Workstream B — PDH / PDL post-crossing behaviour

Event counts (2,694 eligible sessions): PDH upward cross 3,028; PDH close breakout 1,659; PDH failed breakout 771;
PDL downward cross 2,916; PDL close breakdown 1,682; PDL failed breakdown 838. Outcomes whose horizon passes
15:25 are INCOMPLETE and excluded (for example 455 of the PDH upward crosses at 60 minutes).

Typical 60-minute path after a PDH upward cross: continuation 39.9%, reversal 47.8%, consolidation 12.4%;
price comes back within 0.1u of the level in 90.8% of events and closes back below it at some point in 77.2%.
PDL is nearly a mirror image (continuation 40.5%, reversal 48.3%). The retest is the norm, not the exception.

Placebo comparison: observed minus placebo-expected continuation is between −2 and +4 percentage points in all
families and periods. The net move is consistently below placebo after upward/downward crosses (for example
PDH 60m: −0.15u discovery, −0.14u holdout), meaning a small tendency to give back the crossing move. This is the
strongest consistent effect found, and it is small relative to costs.

## Workstream C — conditional scenarios and governance

- 16 pre-specified scenario hypotheses (Q01–Q16) and one autonomous screen (S9: 7,484 cells on discovery only,
  one promoted). Chronological discovery / confirmation / holdout split, Benjamini–Hochberg and Bonferroni
  correction, sensitivity to policy variants, and stability by year and by volatility regime.
- Q03 PROMISING: PDH crossings during high volatility continue less often than comparable placebo crossings.
- Narrow previous range, compression, wide early range, gap against, volatility expansion and repeated tests do
  not produce a validated change in behaviour; several have too few holdout events.

## Workstream D — live detection, context and persistence

- Live events use exactly the research code (`src/live_intelligence/core.py`). Replay of the last 30 holdout
  sessions bar by bar: 146 live events vs 146 research events, 0 mismatching sessions, 0 condition mismatches;
  live and research 60-minute forecasts agree to 8e-11.
- Context shown for 30 / 60 / 120 minutes: sample size, evidence class (HISTORICAL_FREQUENCY, LOW_SAMPLE,
  INSUFFICIENT_EVIDENCE), continuation / reversal / consolidation / retest / crossed-back frequencies, MFE / MAE
  medians converted to points at the current ATR, matched condition cells, related hypothesis statuses and the
  holdout calibration status. Wording is always "historical frequency"; no probability is displayed.
- Persistence (append-only SQLite, update/delete blocked by triggers): forecasts (only for fresh bars), events
  (with detection latency and a late flag), per-horizon event context recorded before the outcome, and outcomes
  (COMPLETE / INCOMPLETE_SESSION_END / DATA_GAP / UNRESOLVABLE). Late detections are excluded from performance.

## Workstream F — forward validation

Deferred. Nothing in M3.5 is claimed as forward-validated. The live store now records forecasts, events and
outcomes prospectively, which is the raw material for a future forward evaluation.

## What this means for QORVEX

PDH / PDL are useful as **reference levels and context** (where price is relative to them, how often price
returns to them, how wide the next hour is likely to be). They are **not** a source of directional edge on their
own, and nothing here should promote a WAIT to QUALIFIED, change stops, targets or sizing.
