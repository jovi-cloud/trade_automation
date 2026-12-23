# QORVEX M3.7 — Continuous price-action intelligence: methodology and specification

Status: **research only, NOT ACTIVATED.** Core `price_action.m37.v1` (`src/live_intelligence/price_action.py`),
research program `program.m37.v2` (`src/historical_intelligence/discovery/pressure.py`), runner
`scripts/run_m3_7_research.py`. Nothing here is connected to the Trade Candidate Evaluator, the Trade Desk
Orchestrator, the Risk Engine, broker execution, order placement / mutation or live signals.

Everything described as "buying" or "selling" is **PRICE-ACTION-DERIVED** from 5-minute OHLC. OHLC does not reveal
aggressive orders, order flow, depth, who initiated trades or volume (volume is zero in the dataset). The engine
interprets what the candles *look like*; it does not claim to know who was buying or selling.

## 1. Architecture inspection and reuse

| Existing capability | Location | M3.7 use |
|---|---|---|
| Candle ingestion, QA, session settlement | `HistoricalIntelligenceService.assess`, `MarketFrame.from_candles` | reused unchanged (registered dataset, 14 abnormal sessions excluded) |
| Chronological split, statistics, Bonferroni / BH, walk-forward, annual, sensitivity checks, append-only store | `discovery/engine.py`, `evaluation.py`, `store.py` | reused unchanged; M3.7 publishes to its own store file |
| Unit, eligibility, discovery drift, volatility regimes | `discovery/opening.py` `Base` (M3.6) | reused (no duplicate implementation) |
| Market structure (HH / HL swings) | `src/market_regime/features.py::detect_confirmed_swings` | mirrored as a vectorised causal series for the STRUCTURE baseline; parity proven by test |
| Wilder ATR, canonical hashing | `src/live_intelligence/core.py` | reused |
| Candle-level buying / selling pressure, persistent narrative | — | **new** (no existing capability) |

The live core is the single implementation: the research program runs the live narrator bar by bar over every
eligible session, so there is no separate research re-implementation that could drift from it (replay parity:
0 / 806 holdout sessions mismatched).

## 2. Methodology

- Dataset `NIFTY50_5M_HISTORICAL_CSV:v0001` (203,175 genuine 5-minute candles, 2,709 sessions, 2,694 eligible).
  No 1-minute candles were reconstructed.
- Unit **u** = ATR(14) of 5-minute bars at the previous session's final close (known before the session opens).
- Decision point: the close of every bar t (09:20 … 15:30). Every state at bar t uses bars 0..t of the same session
  only; the narrator resets at each session open.
- Horizons H = 3 / 6 / 12 / 24 bars (15 / 30 / 60 / 120 minutes). Outcome = (close[t+H] − close[t]) / u minus the
  DISCOVERY mean drift over the same bars; only t + H ≤ 74 is scored (no overnight outcome).
- Split (registered, unchanged): DISCOVERY 2015-01-09..2020-07-24 (1,354 sessions), CONFIRMATION
  2020-07-27..2022-09-30 (542), HOLDOUT 2022-10-03..2026-01-21 (813; 806 eligible).
- All calibration (percentile grids, thresholds, conviction cuts) is taken from the DISCOVERY distribution of the
  amplitudes themselves; no parameter was chosen by outcome performance. Component weights (equal), half-life
  (3 bars) and threshold quantiles (0.70 / 0.40) were fixed before any outcome was examined.
- Overlap control: one observation per session per hypothesis — the **sum** over the session's committed bars of
  direction × outcome (zero when it never commits); comparisons use the mean over all scorable bars (constant
  denominator). Newey–West HAC errors over the session series. See §8 for why the per-session *mean* is invalid.
- Multiple testing: 76 pre-registered hypotheses, Bonferroni α/m = 0.000658 for VALIDATED, Benjamini–Hochberg
  q-values reported. Status rules are the shared engine's (unchanged).

## 3. Feature definitions (per completed bar, all ≥ 0, in u)

Notation: o, h, l, c of the bar; pc = previous close in the session (session open for bar 0); mid = (h + l)/2;
prev_h / prev_l = previous bar's high / low; session high / low so far exclude the current bar.

| Component | Buying side | Selling side (mirror) | Question it encodes |
|---|---|---|---|
| PROGRESS | max(c − pc, 0) | max(pc − c, 0) | net close-to-close progress |
| CLOSE_LOCATION | 2·max(c − mid, 0) | 2·max(mid − c, 0) | who controlled the close within the range |
| WICK_REJECTION | lower wick min(o,c) − l (selling rejected) | upper wick h − max(o,c) (buying rejected) | failed attempts inside the bar |
| RECOVERY | c − prev_l if l < prev_l < c | prev_h − c if h > prev_h > c | a break of the previous bar reversed (failed selling / buying) |
| EXTENSION | max(c − session_high_so_far, 0) | max(session_low_so_far − c, 0) | acceptance beyond established prices |
| DEFENCE | max(l − prev_l, 0) if c ≥ pc | max(prev_h − h, 0) if c ≤ pc | previous bar's low / high defended |

Bar 0 has no previous bar or session extremes, so RECOVERY / EXTENSION / DEFENCE are 0 there. The two sides are
exact mirror images (tested by price reflection). Candle events derived alongside: UP / DOWN_EXTENSION,
REJECTED_ADVANCE (new session high, close back below the prior session high), REJECTED_DECLINE (mirror),
RECOVERY_UP / DOWN, WEAKENING / STRENGTHENING (dominant amplitude falling / rising for 2 consecutive bars while
directional), INDECISION (both amplitudes below their median and body < 30% of range).

## 4. Pressure methodology

- Raw bar evidence: BUY_raw = Σ buying components, SELL_raw = Σ selling components (equal weights, a priori).
- Amplitude (memory): bias-corrected exponentially weighted mean, half-life 3 bars:
  A_t = Σ_k λ^k raw_{t−k} / Σ_k λ^k, λ = 0.5^(1/3), reset at the session open.
- BUY and SELL amplitudes are computed independently and **never normalised against each other**: they do not sum
  to 100%, both can be high (two-sided volatile contest) or both low (quiet market). Discovery correlation 0.053;
  both ≥ 80th percentile on 5.5% of bars, both < 50th on 26.6%; the percentile sum ranges 0..199.
- Net = A_buy − A_sell (u); net change = Net_t − Net_{t−1}.

## 5. Amplitude calibration

Reported as raw u and as the percentile of that amplitude within the DISCOVERY distribution (101-point grid,
frozen in the evidence pack). Bands: LOW < 50th, MODERATE 50–79th, HIGH 80–94th, EXTREME ≥ 95th.

| Discovery quantile (u) | p10 | p25 | p50 | p75 | p90 | p95 | p99 |
|---|---|---|---|---|---|---|---|
| BUY amplitude | 0.510 | 0.675 | 0.926 | 1.287 | 1.795 | 2.261 | 3.825 |
| SELL amplitude | 0.471 | 0.636 | 0.897 | 1.296 | 1.902 | 2.489 | 4.382 |

What the scale means (measured, holdout): amplitude bands order **volatility**, not direction. Mean 30-minute
excursion rises monotonically from LOW to EXTREME on both sides (BUY: up 1.09 → 2.10u, down 1.15 → 2.25u). The
mean drift-adjusted move in the amplitude's own direction is not monotone (holdout decile Spearman −0.03 BUY,
−0.07 SELL, against 0.38 / 0.96 on discovery). **Limitation:** a high BUY percentile means "the candles looked
strongly bullish relative to history", not "price is likely to rise"; it must never be presented as a probability.

## 6. State-machine specification

States: NEUTRAL, BULLISH, BEARISH, TRANSITIONING. Thresholds (discovery quantiles of |Net|): entry θ_in = 0.6768u
(q0.70), exit θ_out = 0.3054u (q0.40). Medians m_buy / m_sell = discovery p50 of each amplitude.

| From | Condition (evaluated on each completed bar) | To |
|---|---|---|
| NEUTRAL | Net ≥ θ_in and A_buy ≥ m_buy | BULLISH |
| NEUTRAL | Net ≤ −θ_in and A_sell ≥ m_sell | BEARISH |
| BULLISH | Net < θ_out, or SELL_raw > BUY_raw on 3 consecutive bars | TRANSITIONING (from BULLISH) |
| BEARISH | mirror | TRANSITIONING (from BEARISH) |
| TRANSITIONING | Net ≥ θ_in and A_buy ≥ m_buy | BULLISH ("recovered" if it came from BULLISH) |
| TRANSITIONING | Net ≤ −θ_in and A_sell ≥ m_sell | BEARISH |
| TRANSITIONING | \|Net\| < θ_out on 3 consecutive bars | NEUTRAL |

Guarantees (tested): BULLISH ↔ BEARISH never happens in one step, so a single opposite candle cannot reverse the
interpretation; an interpretation cannot survive 3 consecutive contradicting candles; repeated identical candles
converge and do not flip; quiet markets stay NEUTRAL.

Conviction (directional states only) = tercile of |Net| among discovery bars with |Net| ≥ θ_out: WEAK < 0.5217u,
MODERATE < 0.9166u, STRONG otherwise. **Conviction is a position in a distribution, not a probability**, and the
holdout shows it does not order accuracy (see findings).

Persistent memory: entry bar / close / defended high-low since entry, supporting and contradicting event counts,
consecutive contradiction count, milestone history (establishments, recoveries, weakenings, rejections,
recoveries). Invalidation text: BULLISH — a close below the lowest price since the interpretation began, Net below
θ_out, or 3 consecutive contradicting candles (mirror for BEARISH).

Data quality: invalid / missing OHLC (NaN, None, non-numeric, h < max(o,c), l > min(o,c)) is rejected without
changing state; an already-processed bar index is ignored (idempotent re-delivery); a skipped index is accepted and
flagged `GAP`; a missing unit rejects all bars (fail closed); bars beyond index 74 are refused.

## 7. Explanation builder

`PressureNarrator.explain()` is deterministic and uses only the recorded history: milestones (last six), what
changed on the latest candle, the current interpretation with conviction, amplitudes with percentiles and bands,
supporting / contradicting evidence and invalidation. Every sentence maps to a recorded event or number. A future
LLM layer may rephrase this structure but must not add evidence (see §9).

Example (holdout session, 11:15): "At 10:55 buyers recovered a break of the previous candle's low. At 11:05 a decline
to a new session low was rejected and closed back above it. … At 11:15 the bearish interpretation lost credibility
and moved to TRANSITIONING. … Current interpretation: TRANSITIONING from BEARISH; sellers hold the slight edge but
confirmation is still developing. BUY amplitude 0.74u (31th percentile of history, LOW), SELL amplitude 0.79u
(40th percentile of history, LOW)."

## 8. Why the per-session mean is invalid (program.m37.v1 superseded)

Averaging direction × outcome over a session's commitments makes each commitment's weight depend on how many
commitments follow later in the same session — which depends on the outcome. On a pure synthetic random walk this
manufactures "reversal after extension" (t = −5.2), "continuation after entry" (t = +4.3) and "reversal after
rejection" (t = +2.7); the per-session sum stays within noise (test
`test_session_sum_is_unbiased_where_the_session_mean_is_not`). The first official run (program.m37.v1,
`D-4c7100c0e220`) used the mean and produced 3 VALIDATED hypotheses that were artefacts of this weighting. It is
retained unmodified in the append-only store and its pack (`qorvex_price_action_evidence_v1.json`) was not
overwritten; both are superseded and must not be used. Hypothesis definitions, parameters and thresholds were not
changed between v1 and v2 — only the per-session aggregation.

## 9. Future integration specification (NOT ACTIVATED)

Activation requires owner approval and a separate milestone; nothing below exists in the desktop application.

1. **Read-only narrative panel.** One compact line plus an expandable explanation: state, conviction, BUY / SELL
   amplitude with percentile band, what changed, invalidation. No dashboard, no charts of "pressure meters".
   Mandatory caption: "Price-action-derived interpretation from 5-minute OHLC; not order flow, not a probability,
   not a trading signal."
2. **Data path.** Completed 5-minute candles only (`is_complete`), fed in order to one `PressureNarrator` per
   session; the unit computed with `unit_from_history` from the previous 14 sessions; calibration loaded only via
   `load_price_action_pack` (schema + content-hash verified) from the v2 pack. Fail closed (no state shown) on a
   missing unit, pack mismatch or gaps.
3. **Isolation.** The narrator is a pure function of candles; it must not import or be imported by the Trade
   Candidate Evaluator, Orchestrator, Risk Engine, execution or broker modules, and must not write decisions or
   execution state (the engine remains the sole writer). No UI-side trading logic.
4. **LLM explanations.** Optional; may only rephrase `explain()` output; must not introduce events, levels or
   numbers that are not in it; must keep the caption.
5. **Forward monitoring before any reliance.** Record live states and outcomes append-only for at least one
   year of fresh sessions and re-evaluate the registered hypotheses on that forward data only (the historical
   holdout has now been used).
