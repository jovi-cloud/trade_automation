# QORVEX M2.6 — Evidence, Conflict, Scenario and Confidence Methodology

All rules are deterministic and explicit. Nothing here is a trading signal,
forecast, probability or price target.

## 1. Evidence model

Each `EvidenceItem` carries: `evidence_id`, department, layer, metric,
observation text, optional interpretation, value, `source_id`, provenance,
`observation_timestamp`, `available_at` (publication/availability),
`retrieval_timestamp`, `as_of`, quality status, permission status, freshness,
methodology, source revision, limitations, `supports` (lineage) and optional
stance.

IDs are `<DEPT>:<metric>:<sha256 prefix>` over the item content, so identical
inputs produce identical IDs.

### Layers and classes

| Layer | Meaning | Validation |
|---|---|---|
| `OBSERVATION` | a value reported by a source | needs a timestamp and source; cannot carry `DERIVED` provenance |
| `DERIVED_MEASUREMENT` | a calculation | must cite supporting evidence or an `UPSTREAM:` methodology |
| `RESEARCH_INTERPRETATION` | a rule-based reading | must cite supporting evidence |
| `HYPOTHESIS` | a conjecture | must cite supporting evidence |

The five evidence classes are derived from layer and provenance:
`GENUINE_OBSERVATION`, `DERIVED_MEASUREMENT`, `RESEARCH_INTERPRETATION`,
`HYPOTHESIS`, `SYNTHETIC_FIXTURE` (any item with synthetic provenance).

### Integrity rules

- **No look-ahead**: `observation_timestamp` and `available_at` must be `<= as_of`.
- **No promotion**: an interpretation or derived value can never be recorded as an observation.
- **No contamination**: a genuine-labelled item may not cite synthetic evidence.
- **Referential completeness**: every cited ID must exist in the catalogue.
- **One as-of**: every item in an assessment carries the same `as_of`.

`trace(evidence_id)` returns the item and every item it rests on (depth-first).

## 2. Department stance rules (section 4)

| Department | Stance rule |
|---|---|
| Price | TRENDING_BULLISH → POSITIVE; TRENDING_BEARISH → NEGATIVE; SIDEWAYS_RANGE / VOLATILITY_CONTRACTION → NEUTRAL; VOLATILITY_EXPANSION / TRANSITIONAL_UNCERTAIN → MIXED; unknown/stale → no stance |
| Breadth | BROAD/NARROW_POSITIVE → POSITIVE; BROAD/NARROW_NEGATIVE → NEGATIVE; MIXED → MIXED; insufficient/unknown → unavailable |
| Sector | ≥ 65% of ranked sectors with positive primary-horizon return → POSITIVE; ≥ 65% negative → NEGATIVE; else MIXED |
| Macro | only via an explicit owner-supplied `interpretation_map` (+1/−1 per indicator); otherwise UNINTERPRETED |
| Volatility, dataset quality | NOT_DIRECTIONAL |

## 3. Agreement and overall stance

Directional departments: price, breadth, sector, macro. For each pair:
same stance → `AGREE`; POSITIVE vs NEGATIVE → `CONFLICT`; other directional
combinations → `PARTIAL_AGREEMENT`; a department without a usable directional
stance → `UNAVAILABLE`.

Overall stance: fewer than two usable directional departments →
`INSUFFICIENT_EVIDENCE`; all POSITIVE → `ALIGNED_POSITIVE`; all NEGATIVE →
`ALIGNED_NEGATIVE`; all NEUTRAL → `ALIGNED_NEUTRAL`; otherwise `MIXED`. Mixed is a
valid result and is never forced into a single label. No averaging is used.

## 4. Conflict rules

| Conflict | Condition |
|---|---|
| `PRICE_POSITIVE_BREADTH_DETERIORATING` | price POSITIVE and breadth NEGATIVE or trend BREADTH_DETERIORATION |
| `PRICE_NEGATIVE_BREADTH_IMPROVING` | mirror case |
| `INDEX_POSITIVE_MOST_SECTORS_UNDERPERFORM` | price POSITIVE and ≥ 65% of sectors underperform the benchmark |
| `INDEX_POSITIVE_SECTOR_LEADERSHIP_CONCENTRATED` | price POSITIVE and M2.2 regime CONCENTRATED_LEADERSHIP |
| `PRICE_VS_SECTOR_DIRECTION` | price and sector stances are opposite |
| `VOLATILITY_EXPANDING_PRICE_REGIME_STABLE` | realised vol EXPANDING while regime SIDEWAYS_RANGE or VOLATILITY_CONTRACTION |
| `MACRO_VS_PRICE` | interpreted macro stance opposite to price |
| `BREADTH_VS_SECTOR` | breadth and sector stances are opposite |

Each conflict records the departments involved, what each department observes,
quality and freshness per department, the evidence IDs, and the evidence that
would resolve it. A conflict is **meaningful** only if every involved department
is `AVAILABLE` and `FRESH`; otherwise it is reported with an explanation of why
its weight is limited.

## 5. Scenarios

Five templates: `CONTINUED_POSITIVE_PARTICIPATION`, `NARROWING_LEADERSHIP`,
`VOLATILITY_EXPANSION`, `BREADTH_DETERIORATION`, `PARTICIPATION_RECOVERY`.
Each has preconditions, confirmation conditions, invalidation conditions,
departments, data quality, supporting evidence and a descriptive observation
window.

Condition values are `True`, `False` or `None` (evidence unavailable).
Confirmation conditions are forward-looking and always `None`
(`AWAITING_FUTURE_OBSERVATION`).

Status order:
1. any invalidation condition `True` → `INVALIDATED_BY_CURRENT_EVIDENCE`
2. any precondition `None` → `INSUFFICIENT_EVIDENCE`
3. any precondition `False` → `PRECONDITIONS_NOT_MET`
4. otherwise → `PRECONDITIONS_MET_AWAITING_CONFIRMATION`

`probability` is always `None` (`NOT_ESTIMATED_NO_EMPIRICALLY_VALIDATED_PROBABILITY_MODEL`),
`price_target` is always `None`, and no accuracy claims are made. Synthetic
fixtures validate logic only.

## 6. Confidence (ordinal, explained)

Labels: `HIGH`, `MODERATE`, `LOW`, `VERY_LOW`, `UNAVAILABLE`, and
`NOT_APPLICABLE_SYNTHETIC_FIXTURES` in synthetic mode. They are evidence-quality
labels, not probabilities.

**Data confidence** — core departments: price, breadth, sector, volatility, macro.
Count those usable (`AVAILABLE`/`PARTIAL`) and not stale: 0 → UNAVAILABLE,
1 → VERY_LOW, 2 → LOW, 3 → MODERATE, 4–5 → HIGH. Then:
- price department unusable → cap at LOW;
- any usable department `PARTIAL` (partial coverage or certification limitations) → down one level;
- any stale core department → down one level.
Permission-blocked, missing and synthetic-excluded departments never count;
synthetic evidence can never raise genuine confidence.

**Analytical confidence** — UNAVAILABLE when data confidence is UNAVAILABLE or no
directional pair is comparable. Otherwise start at data confidence: any
meaningful conflict → down two; any other conflict or partial agreement → down
one; full agreement → unchanged. Never above data confidence.

**Scenario confidence** — UNAVAILABLE for `INSUFFICIENT_EVIDENCE` scenarios;
otherwise the analytical level (or data level minus one if analytical is
unavailable), down one if any involved department is not fully `AVAILABLE`,
capped at MODERATE because no scenario outcome has been validated on genuine
history.

Every rule that fires is recorded as a `ConfidenceFactor` and summarised in
`explanation`.

## 7. As-of rules

- `as_of` is mandatory, timezone-aware and not later than the service clock.
- All departments are queried with the same `as_of`; every evidence item carries it.
- Observations, publications and revisions after `as_of` are excluded upstream
  (M2.1 publication/revision gating, M2.4 point-in-time membership and prices,
  M2.5 `available_at`) and re-checked by evidence validation.
- Bar-start-time stores (sector, VIX) are queried at `as_of − timeframe`.
- A department unable to answer at `as_of` is reported unavailable; later data is never substituted.
