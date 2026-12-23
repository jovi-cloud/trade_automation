# QORVEX M3 — Historical Intelligence Lab

Engine version `m3.0.0`. Research only: nothing in the lab is a trading signal or
an approved strategy, and the lab has no access to live trading, risk, broker or
execution state.

## 1. Dataset permission status

The historical NIFTY 50 5-minute CSV (`research/candidate_datasets/NIFTY 50_5minute.csv`,
source id `NIFTY_HISTORICAL_CSV_5M`) is registered in the M2.5 permission register
as `AVAILABLE_PERMISSION_UNCONFIRMED` with **no granted uses**; licensing is UNKNOWN
(see `M2_0_1_DATA_INTEGRITY_AND_PERMISSION_GATE.md`).

Consequently M3 did **not** read, hash, copy, ingest or analyse the CSV. Only file
metadata (size, modification time) was checked. The lab shows a permission blocker
banner and runs on clearly labelled `SYNTHETIC_TEST_FIXTURE` data only.

To unblock genuine data, the owner must record a documented permission review
(`HistoricalLabStore.record_permission`) granting `READ`, `PERMANENT_STORAGE`,
`RESEARCH` and `HISTORICAL_REPLAY` with status `AVAILABLE_AND_AUTHORISED` and an
evidence reference. The ingestion path then records source, provenance, permission
snapshot, file SHA-256, file size, content hash, ingestion timestamp and version.

## 2. Architecture

```
src/historical_intelligence/
  models.py        data contracts, constants, evidence classes
  permissions.py   permission gate (mirrors M2.5 register; fail-closed)
  store.py         own SQLite (WAL) store; all tables append-only via triggers
  ingestion.py     gated CSV ingestion (gate runs before the file is opened) + synthetic ingestion
  timeutil.py      Asia/Kolkata parsing (bar-open semantics), shared NSE calendar
  fixtures.py      deterministic SYNTHETIC fixture generator with optional defects
  quality.py       validation + dataset quality report
  query.py         filtering, within-session resampling, chart series
  analytics.py     causal price-structure, momentum, volatility/regime, behaviour metrics
  experiments.py   hypothesis/experiment engine, statistics, IS/OOS, walk-forward
  journal.py       append-only research journal with revision conflicts
  service.py       HistoricalIntelligenceService facade (UI + tests)
  lab_screen.py    PySide6 Lab screen (only module importing Qt)
```

Database: `data/historical_intelligence/historical_lab.sqlite`, created lazily the
first time the Lab screen is shown. Tables: `permissions`, `datasets`, `raw_records`
(source strings exactly as received), `quality_reports`, `experiments`
(experiment_id + version), `journal_revisions` (entry_id + revision). UPDATE and
DELETE are rejected by triggers on every table. It is separate from
`paper_session.sqlite`, `compliance_audit.sqlite` and PostgreSQL.

Desktop integration: a separate **RESEARCH → ⌬ Historical Lab** nav button in
`QorvexMainWindow` (14 added lines); `NAV_SECTIONS` is unchanged.

## 3. Data quality policy

Source values are never repaired, interpolated or filled. Findings carry a severity
(`INFO`, `WARN`, `EXCLUDE`) and every exclusion carries a reason.

| Check | Handling |
|---|---|
| Unparseable timestamp | record excluded |
| Non-monotonic order | warned; analysis uses sorted order |
| Identical duplicate | first kept, later copies excluded |
| Conflicting duplicate | all copies excluded (none can be chosen) |
| Missing / non-numeric OHLC | record excluded |
| Invalid OHLC (H < max(O,C), L > min(O,C), ≤ 0) | record excluded |
| Weekend / holiday date | record excluded |
| Timestamp not an expected bar-open for the session | record excluded |
| Missing intervals inside a session | session excluded |
| Short session (ends early) / partial session (starts late) | session excluded |
| Special / Muhurat sessions | expected bars from the calendar; flagged and excluded from default analysis |
| Unverified calendar dates | info finding |
| Zero / missing volume | volume analytics and VWAP rejected |
| Outliers (range or return ≫ median) | warned, not excluded |
| First / last session incomplete | boundary warning |

The report contains identity, version, source, permission status, date range,
record and session counts, findings, exclusions, limitations, supported/rejected
purposes and a deterministic `report_hash`.

## 4. Analytics (all causal; no volume)

Each metric is registered in `analytics.METRIC_SPECS` with formula, parameters,
lookback and requirements (also shown in the Lab's Structure tab): true range,
Wilder ATR, ATR %, intra-session realised volatility, volatility state
(expansion/contraction), trailing-percentile volatility regime and transitions,
swing pivots (confirmed only after `right` bars), HH/HL/LH/LL structure, support
and resistance clusters, breakouts with failure evaluation only after the window
elapses, rolling return, acceleration, persistence, exhaustion, efficiency ratio
(range-bound vs directional), time-of-day profile and behaviour by regime.

## 5. Experiments

Entry rules: trend continuation, breakout, mean reversion, momentum exhaustion,
time of day. Signal at bar close t; entry at bar t+1 open (same session); ATR stop
and target (stop assumed first when both are touched in one bar; gap-through fills
at the open); time exit or session end; no overlapping or overnight trades.

Statistics: sample size, win rate, average and median return, maximum drawdown
(cumulative percentage points), profit factor, expectancy, realised and planned
risk/reward, results by volatility regime. Gross and net are separate; net exists
only when both cost and slippage are supplied, otherwise `NET_UNAVAILABLE_COSTS_UNKNOWN`.
Samples under 30 are flagged; a descriptive t-statistic is shown only for n ≥ 30
and explicitly makes no significance claim.

Validation: chronological in-sample/out-of-sample split and expanding walk-forward
folds. The engine never optimises parameters, so it cannot optimise and report on
the same sample.

Reproducibility: `sha256(spec + dataset content hash + quality report hash + engine
version)`. Every run is saved as a new version; `verify_reproducibility` reruns a
stored version and compares result hashes.

## 6. Journal

Fields: title, hypothesis, research question, dataset and version, parameters,
results, interpretation, limitations, next step, linked experiment, evidence class,
created and updated timestamps. Each save appends a revision; an edit based on a
stale revision raises `JournalConflictError` instead of overwriting.

## 7. Known limitations

* No genuine data analysed: CSV permission unconfirmed. All demonstrated results
  are synthetic engineering verification and carry no market meaning.
* Volume is zero in the candidate dataset; volume indicators, VWAP and
  participation are unavailable by design.
* Resampling buckets are anchored at 09:15; special sessions are excluded from the
  default (clean) view.
* Fills are modelled (next open, ATR levels); real fills may differ.
* No multiple-testing correction; no significance testing is provided.
* Charts show at most 6,000 bars per view (latest bars; truncation is labelled).
* Volatility-regime labels can flip frequently near percentile thresholds (no hysteresis).
