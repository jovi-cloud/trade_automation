# Historical Evidence Engine (M3.1 — Historical Intelligence Integration)

Status: **implemented and tested. Live gate not enabled.** The live gate defaults to `DISABLED` and
no gate file exists. Since M3.2 the owner-approved genuine NIFTY 50 5-minute dataset has been
ingested and analysed and genuine evidence is published in
`data/historical_intelligence/historical_evidence.sqlite` (no cell VALIDATED; see
`M3_2_RESEARCH_RESULTS.md` and `M3_2_INGESTION_AND_REPRODUCIBILITY.md`). M3.2 changes:
outcomes.v2 (non-overlapping samples), the owner-approved per-order cost model, duplicate-ingestion
prevention, reproducibility hashes and supersede-scope STALE marking.

## 1. Pipeline stages

`detection → outcomes → statistics → validation → publication → (read-only) live retrieval`

| Stage | Module | Output |
|---|---|---|
| Definitions | `src/historical_intelligence/definitions.py` | versioned regime + NSE session definitions shared by research and live |
| Detection | `patterns.py` | `SetupEvent`s, causal (bar *t* uses bars ≤ *t* only) |
| Outcomes | `outcomes.py` | per-event `Outcome` (MFE/MAE/forward/time-to-outcome/result) |
| Statistics | `outcomes.summarise` | counts, distributions, percentiles |
| Validation | `validation.py` | `ValidationResult` with every check recorded |
| Publication | `evidence_store.py`, `evidence_pipeline.py` | append-only `EvidenceRecord`s + status events |
| Retrieval | `provider.py` | `EvidenceLookup` from a precomputed in-memory index |
| Live wiring | `src/desk_ops/historical_evidence.py` | `HistoricalEvidence` for settled qualification |
| Ingestion | `connector.py` | governed registration + quality report + manifest |

## 2. Evidence model (`evidence.py`)

`EvidenceRecord` is frozen and stored as canonical JSON with a SHA-256 `payload_hash`. It carries the
pattern ID/version/fingerprint, dataset ID/partition and provenance (`source_id`, licence, synthetic
flag), instrument, timeframe, regime key + definition version/fingerprint, time-of-day segment +
definition version, direction, horizon, sample count, occurrence period, observation window,
outcome configuration (ATR thresholds, costs, slippage), MFE/MAE and forward-return distributions,
failure/invalidation conditions, validation checks (IS/OOS/walk-forward), confidence class,
research run ID, created timestamp, version and lineage parent.

Confidence is a **classification**, never a score: `NOT_ASSESSED`,
`SAMPLE_BELOW_PROVISIONAL_MINIMUM`, `SAMPLE_MEETS_PROVISIONAL_MINIMUM`. No probability or win-rate
field is published to live consumers.

`validate()` rejects records without provenance, with a sample count that disagrees with the
summary, `VALIDATED` without known costs, or a version > 1 without a lineage parent.

### Store

Separate SQLite file (default next to the lab DB: `data/historical_intelligence/historical_evidence.sqlite`).
The existing lab DB is not migrated. Tables `research_runs`, `evidence_records`,
`evidence_status_events`, `dataset_manifests` are protected by `BEFORE UPDATE/DELETE` triggers
(append-only). Status is the latest status event. A run is published in **one transaction**: each
record is versioned against the latest record for the same key, the superseded parent receives a
`STALE` event when the transition is allowed, and a failure rolls back the whole run.

## 3. Statuses and transitions

```
(new) → UNVALIDATED
UNVALIDATED → VALIDATING | EXPLORATORY
EXPLORATORY → VALIDATING | STALE
VALIDATING  → VALIDATED | REJECTED | EXPLORATORY
VALIDATED   → STALE | REJECTED
REJECTED    → STALE
STALE       → VALIDATING
```

Every event requires a non-empty reason. Illegal transitions raise `LabStorageError`.
Definition changes (`mark_stale_for_definition_change`) move dependent evidence to `STALE`.

## 4. Definitions (`definitions.py`)

**Regime `regime.v1`** — derived from the same `assess_underlying` context the live intelligence
uses (trend, momentum, volatility %, support/resistance), so research and live classify identically.
Match dimensions: `trend`, `momentum`, `volatility`. PROVISIONAL bands: volatility LOW < 0.05 %,
HIGH > 0.15 %; range NARROW < 0.30 %, WIDE > 0.80 %. Changing any band changes the fingerprint and
makes old evidence `INCOMPATIBLE` at retrieval.

Data handling: fewer bars than the 20-bar window → `INSUFFICIENT_DATA`; non-numeric/invalid inputs →
`INVALID_DATA`; stale freshness → `STALE_DATA`. A non-OK live regime restricts retrieval to
evidence that is not regime-conditioned, with an explicit warning.

**Time of day `tod.nse.v1`** (Asia/Kolkata): OPENING 09:15–09:45, MORNING 09:45–11:30,
MIDDAY 11:30–14:30, CLOSING 14:30–15:30. Outside → `OUTSIDE_SESSION`; naive or missing timestamp →
`UNKNOWN_TIME` (never guessed).

## 5. Pattern families (`patterns.py`)

Eleven versioned detectors, each with description, invalidation text, parameters and fingerprint:
trend continuation, trend reversal, swing breakout, swing breakdown, range expansion, range
contraction, volatility shift (high), momentum ignition, pullback recovery, opening-segment
continuation (fires on the bar whose close reaches the segment end — clock based, no look-ahead),
and `nifty_index_decision_v1.momentum_setup`, which replays the live engine's own
BULLISH/BEARISH momentum classification so live setups have a research counterpart.
Events are onsets (first bar a condition becomes true).

## 6. Outcome calculations (`outcomes.py`)

- Entry: **open of the next bar in the same session** after the setup bar. No next bar → `NO_ENTRY_BAR`.
- Window: `horizon` bars starting at the entry bar, never crossing the session close. Fewer bars than
  the horizon → `TRUNCATED_WINDOW` (excluded by default and counted).
- ATR (Wilder, period 14) measured **at the setup bar**. Missing → `NO_ATR_AT_SETUP`.
- Favourable / adverse levels: entry ± `favourable_atr`·ATR / ∓ `adverse_atr`·ATR (direction aware).
- MFE % = best excursion in the window / entry; MAE % = worst adverse excursion / entry.
- Forward return % = direction · (close of last window bar / entry − 1) · 100.
- Net forward %: with the owner-approved cost model (`cost_model.py`), per trade from entry and exit
  order values (max(INR 20, 0.01 %) per order plus 0.1 % slippage per side); otherwise
  gross − 2·(cost_bps + slippage_bps)/100 when both flat costs are known; else `NET_UNAVAILABLE`.
- Non-overlapping samples (outcomes.v2): within a pattern, direction and horizon, an event whose
  entry falls inside the previously kept window is excluded (`OVERLAPPING_WINDOW`).
- Result: `SUCCESS` if the favourable level is hit first, `FAILURE` if the adverse level is hit first,
  `NEITHER` otherwise. A bar touching both levels counts as `FAILURE` (conservative).
- Percentiles: linear interpolation (Hyndman–Fan type 7). Distributions report n, mean, min, p10,
  p25, median, p75, p90, max.

## 7. Validation (`validation.py`)

Hypothesis: the mean **net** forward return has the expected sign. Sessions are ordered and split
chronologically: in-sample = first 70 %, out-of-sample = remainder. Outcomes whose exit date falls
after their period's last session are **purged** (no leakage across the split).

Outcome:
- `EXPLORATORY` if costs are unknown, IS/OOS samples are below minimum, or fewer than two
  walk-forward folds are evaluable. No conclusion is drawn.
- Otherwise all checks must pass for `VALIDATED`, else `REJECTED`:
  `in_sample_direction`, `out_of_sample_direction`, `oos_sign_test_bonferroni`
  (one-sided exact binomial p ≤ α / m, m = number of hypotheses tested in the run),
  `oos_retention` (OOS mean ≥ 0.5 × IS mean — overfitting check),
  `walk_forward_consistency` (anchored folds, ≥ 75 % of evaluable folds with the expected sign).

PROVISIONAL defaults (`ValidationConfig`, owner review required): min IS 30, min OOS 20,
IS fraction 0.70, 4 folds, min 5 per fold, WF pass fraction 0.75, α 0.05, retention 0.5,
costs required, max evidence age 90 days.

Smoke result on the synthetic fixture (engineering only): without costs every cell is
`EXPLORATORY`; with 1 bps cost + 1 bps slippage, 31 cells `REJECTED`, 568 `EXPLORATORY`, 0
`VALIDATED`. No edge was manufactured.

## 8. Provider (`provider.py`)

- Opens the store with `file:…?mode=ro` + `PRAGMA query_only=ON`; never creates the file.
  Missing file → empty index, lookups return `UNAVAILABLE`.
- Index built in memory; refresh rate-limited (default 60 s) and non-blocking once an index exists;
  on refresh failure the cached index is served with a warning. `lookup()` never raises
  (unexpected errors → `ERROR`).
- Match order (most specific first): regime + time-of-day → regime → time-of-day → unconditional.
- Rejections: pattern version/fingerprint, regime fingerprint or session-definition mismatch →
  `INCOMPATIBLE`; synthetic evidence (unless `allow_synthetic`, tests only) → skipped; unknown
  costs → skipped; status `STALE` or age > max → `STALE`.
- Only `VALIDATED` evidence yields `validated=True`. Exploratory evidence is reported with label
  `EXPLORATORY` and `validated=False` — never silently used.
- Payloads contain no probability/confidence-score keys. Changes in result are logged to
  `qorvex.historical_evidence`.

## 9. Live integration and gate (`src/desk_ops/historical_evidence.py`)

Gate file: `config/operator/historical_evidence_gate.json` (**not created**). Absent or malformed →
`DISABLED`. Modes:

| Mode | Lookup | Effect on qualification |
|---|---|---|
| `DISABLED` (default) | none | none; context `NOT_CONSULTED` |
| `SHADOW` | yes | none (`required=False`); visible in payload/UI/logs |
| `ENFORCE` | yes | `required=True`; can only hold a QUALIFIED decision at WAIT when not validated |

`SHADOW` and `ENFORCE` additionally require `"owner_approved": true`. Errors under `ENFORCE` fail
closed. Evidence can never promote a decision, bypass F1 settlement/freshness/canonical checks, or
touch M2 feed admission. The engine remains the sole decision writer; the UI only displays
`historical_context`.

Example (owner action only, not performed):

```json
{"mode": "SHADOW", "owner_approved": true, "approved_by": "<owner>", "approved_at": "<ISO time>"}
```

## 10. Connector (`connector.py`)

Order of checks — the file is not opened until all governance checks pass:
provenance/licence → restricted-source guard (`NIFTY 50_5minute.csv`, `NIFTY_HISTORICAL_CSV_5M`)
→ permission gate → timeframe/timezone (Asia/Kolkata only) → file presence → prescan (header,
`+05:30` offsets, instrument column, modal spacing) → ingest + quality assessment (duplicates,
missing candles, invalid OHLC, invalid timestamps) → manifest with reproducible hash
(excludes the registration time).

## 11. Operator steps (none performed in this milestone)

1. Review PROVISIONAL validation thresholds and regime bands.
2. Decide the historical CSV licensing/permission status (currently blocked).
3. With an approved genuine dataset: register via the connector, run the pipeline with known costs.
4. Restart engine/UI (approval required) so the new code is loaded.
5. Optionally create the gate file in `SHADOW` mode; review before considering `ENFORCE`.
