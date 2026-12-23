# L8.1: NIFTY Historical Data Audit & Research Question Catalogue

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)
**Status:** Research Planning & Read-Only Data Audit Only (no code, schema, backfill, or live-workspace changes)

---

## 1. PostgreSQL Historical Data Audit (`NSE:NIFTY 50`, token `256265`)

Read-only audit executed against PostgreSQL `market_bars` and L6 `HistoricalCoverageAnalyzer` (`config/nse_calendar.json`).

### 1.1 1-Minute (`1m`) Coverage Summary
- **Total rows:** `1,447`
- **Sources:** `1,446` `kite_historical`, `1` `kite_websocket`
- **Volume status:** `1,447` `UNAVAILABLE`
- **Earliest timestamp:** `2026-12-03 09:15:00 IST`
- **Latest timestamp:** `2026-12-08 14:36:00 IST`
- **Distinct trading dates:** `4` (`2026-12-03`, `2026-12-04`, `2026-12-07`, `2026-12-08`)
- **Incomplete rows (`is_complete = false`):** `0`
- **Duplicate primary keys:** `0`
- **Per-date breakdown (IST):**
  - `2026-12-03` (Thu): `375` bars (`09:15`–`15:29`)
  - `2026-12-04` (Fri): `375` bars (`09:15`–`15:29`)
  - `2026-12-07` (Mon): `375` bars (`09:15`–`15:29`)
  - `2026-12-08` (Tue): `322` bars (`09:15`–`14:36`) — **partial session** (stops at `14:36 IST`; `53` trailing minutes absent)
- **L6 Coverage & Readiness:**
  - `verified_trading_sessions=0`, `unverified_dates=4`, `verified_non_trading_dates=2` (`2026-12-05`, `2026-12-06` weekends)
  - **L6 Readiness:** `UNVERIFIED` (`unverified_calendar_dates=4`, `non_blocking_quality_warnings_present`)

### 1.2 5-Minute (`5m`) Coverage Summary
- **Total rows:** `289`
- **Sources:** `289` `kite_historical`
- **Volume status:** `289` `UNAVAILABLE`
- **Earliest timestamp:** `2026-12-03 09:15:00 IST`
- **Latest timestamp:** `2026-12-08 14:30:00 IST`
- **Distinct trading dates:** `4` (`2026-12-03`, `2026-12-04`, `2026-12-07`, `2026-12-08`)
- **Incomplete rows (`is_complete = false`):** `0`
- **Duplicate primary keys:** `0`
- **Per-date breakdown (IST):**
  - `2026-12-03` (Thu): `75` bars (`09:15`–`15:25`)
  - `2026-12-04` (Fri): `75` bars (`09:15`–`15:25`)
  - `2026-12-07` (Mon): `75` bars (`09:15`–`15:25`)
  - `2026-12-08` (Tue): `64` bars (`09:15`–`14:30`) — **partial session** (stops at `14:30 IST`; `11` trailing 5m bars absent)
- **L6 Coverage & Readiness:**
  - `verified_trading_sessions=0`, `unverified_dates=4`, `verified_non_trading_dates=2`
  - **L6 Readiness:** `UNVERIFIED` (`unverified_calendar_dates=4`, `non_blocking_quality_warnings_present`)

---

## 2. Research Question Catalogue

> **Catalogue Note:** Questions are documented here for planning and review only; none have been written to a live L7 workspace or executed.

### Domain D1: Intraday Session Behaviour (Tier 1 — Priority 1)
- **L8-Q-D1-01** *(D1 / Session Drift)*
  - **Objective:** Describe the distribution of full-session open-to-close percentage returns on verified regular NIFTY sessions.
  - **Variables & Timeframe:** `session_open`, `session_close`, `pct_change(open, close)` on `5m`.
  - **Outcomes:** Mean, median, IQR, min/max, positive vs negative session counts.
  - **Feasibility & Limitations:** Blocked until calendar is verified; only 3 complete + 1 partial sessions currently in PostgreSQL (`small_sample_flagged`).
  - **Priority & Dependencies:** Tier 1 baseline; prerequisite for D6 and D10.
- **L8-Q-D1-02** *(D1 / Close Location)*
  - **Objective:** Measure where the session close settles relative to the session's high-low range `(close - low) / (high - low)`.
  - **Variables & Timeframe:** Session `high`, `low`, `close` on `5m` (returns `MISSING` if `high == low`).
  - **Outcomes:** Quantile distribution (p05, q25, median, q75, p95).
  - **Feasibility & Limitations:** Requires complete sessions (`2026-12-08` partial session must be excluded).
  - **Priority & Dependencies:** Tier 1; independent of other questions.
- **L8-Q-D1-03** *(D1 / Novel: Intraday Path Efficiency)*
  - **Objective:** Compare net session displacement `abs(session_close - session_open)` against cumulative absolute 5m bar-to-bar movement (path efficiency / choppiness ratio).
  - **Variables & Timeframe:** Sum of `abs(close - open)` per 5m bar vs `abs(session_close - session_open)` on `5m`.
  - **Outcomes:** Mean/median efficiency ratio across sessions.
  - **Feasibility & Limitations:** Sensitive to partial sessions; purely descriptive (no profitability claim).
  - **Priority & Dependencies:** Tier 1 exploratory; informs D4/D11.

### Domain D2: Time-of-Day Effects (Tier 1 — Priority 2)
- **L8-Q-D2-01** *(D2 / Clock-Bucket Range Profile)*
  - **Objective:** Compare 5m high-low range distributions across IST clock buckets (`09:15–10:00`, `10:00–12:30`, `12:30–14:30`, `14:30–15:30`).
  - **Variables & Timeframe:** `high - low`, `time_of_day` grouping on `5m`.
  - **Outcomes:** Group summaries, IQR, session-aware block bootstrap CIs.
  - **Feasibility & Limitations:** Intraday autocorrelation and session clustering require `session_aware_block_percentile`; `2026-12-08` lacks `14:35–15:25`.
  - **Priority & Dependencies:** Tier 1; prerequisite for D3.
- **L8-Q-D2-02** *(D2 / Signed Return Symmetry by Hour)*
  - **Objective:** Test whether hourly 5m bar return means differ across IST market hours or remain indistinguishable from zero-mean noise.
  - **Variables & Timeframe:** `pct_change(open, close)` grouped by `hour` on `5m`.
  - **Outcomes:** Per-hour mean, median, permutation test across hours with Holm correction.
  - **Feasibility & Limitations:** High risk of inconclusive/null result on small session counts; multiple-testing correction mandatory.
  - **Priority & Dependencies:** Tier 1; depends on `L8-Q-D2-01` bucket definitions.

### Domain D4: Volatility & Range Distributions (Tier 1 — Priority 3)
- **L8-Q-D4-01** *(D4 / Bar-Range Distribution)*
  - **Objective:** Characterize empirical 1m and 5m candle high-low range distributions (quantiles, skewness proxy, 1.5*IQR outlier rate).
  - **Variables & Timeframe:** `high - low` and `(high - low) / open` on `1m` and `5m`.
  - **Outcomes:** Descriptive summaries and outlier counts (retained, never discarded).
  - **Feasibility & Limitations:** Currently 1,447 (`1m`) and 289 (`5m`) bars; 4 sessions limit cross-day generalization.
  - **Priority & Dependencies:** Tier 1; prerequisite for D5, D9, D11.
- **L8-Q-D4-02** *(D4 / Novel: Zero-Range & Micro-Compression Frequency)*
  - **Objective:** Measure how frequently 1m candles exhibit near-zero range (`high - low <= 0.01%` of `open`) and whether they cluster in specific clock windows.
  - **Variables & Timeframe:** `(high - low) / open` on `1m`.
  - **Outcomes:** Frequency by `hour` / `time_of_day`.
  - **Feasibility & Limitations:** Index quotes can show flat ticks during low-activity intervals.
  - **Priority & Dependencies:** Tier 1 exploratory; complements `L8-Q-D4-01`.

### Domain D7: Candle Sequencing & Price Movement (Tier 1 — Priority 4)
- **L8-Q-D7-01** *(D7 / Body-to-Range Ratio)*
  - **Objective:** Describe the distribution of `abs(close - open) / (high - low)` across 5m candles.
  - **Variables & Timeframe:** `abs(close - open)`, `high - low` on `5m`.
  - **Outcomes:** Quantiles; explicit count of `MISSING` when `high == low`.
  - **Feasibility & Limitations:** Zero-range bars must not be coerced to 0.
  - **Priority & Dependencies:** Tier 1; independent.
- **L8-Q-D7-02** *(D7 / Directional vs Indecision Candle Transitions)*
  - **Objective:** Measure empirical transition frequencies from narrow-body candles (`body/range < 0.25`) to next-bar range and body ratio.
  - **Variables & Timeframe:** `body_ratio`, `next_bar` (`offset=1, length=1`) on `5m`.
  - **Outcomes:** Comparison of `event_bars` vs `non_event_bars` forward range.
  - **Feasibility & Limitations:** Excludes final bar of each session if cross-session lookahead is disallowed.
  - **Priority & Dependencies:** Tier 1; depends on `L8-Q-D7-01`.

### Tier 2 & Tier 3 Domains (Catalogued for Later Stages)
- **D3 (`L8-Q-D3-01`):** Opening 30m (`09:15–09:45 IST`) range share of full-session range (`5m`, depends on D2).
- **D5 (`L8-Q-D5-01`):** Forward 6-bar (`30m`) range expansion/contraction after top-decile 5m range bars (`5m`, depends on D4; overlapping-window risk).
- **D6 (`L8-Q-D6-01`):** Next-bar sign persistence vs reversal after 3 consecutive same-sign 5m bars (`5m`, depends on D1; high multiple-testing risk).
- **D9 (`L8-Q-D9-01`):** Intraday range and return conditioned on prior-session high/low location (`5m`, requires cross-session context in L8.4).
- **D10 (`L8-Q-D10-01`):** Overnight close-to-open gap distribution and first-hour range (`5m`, requires consecutive-session calendar check in L8.4).
- **D11 (`L8-Q-D11-01`):** Intraday behaviour across prior-day range regimes (`5m`, requires multi-session history + chronological OOS split in L8.4).
- **D12 (`L8-Q-D12-01`):** 1m intra-bar range dispersion inside wide 5m bars (`1m` + `5m`, requires cross-timeframe alignment in L8.4).
- **D8 (`L8-Q-D8-01`):** Session VWAP relationships — **BLOCKED** (`VOLUME_UNAVAILABLE` on NIFTY index).

### Potential Overlap / Duplicate Notes
- `L8-Q-D2-01` (clock-bucket range) and `L8-Q-D3-01` (opening 30m range share) share the `09:15–09:45` window; `L8-Q-D3-01` normalizes by full-day range and is kept distinct.
- `L8-Q-D4-01` (static range distribution) and `L8-Q-D5-01` (conditional forward range after wide bars) are separated so baseline distributions are established before conditional tests.

---

## 3. Domain Prioritization

Approved Tier 1 execution order: **D1 → D2 → D4 → D7**, followed by Tier 2 (**D3, D5, D6**), Tier 3 (**D9, D10, D11, D12**), and **D8** remaining **BLOCKED**.

---

## 4. Data Requirements

- **Symbol & Timeframes:** `NIFTY` (`instrument_token = 256265`), `1m` and `5m` OHLC + `is_complete`.
- **Calendar Verification:** Verified NSE trading dates, holidays, and special sessions in `config/nse_calendar.json` (with official NSE source references and publication dates).
- **Historical Depth:** Current PostgreSQL store has only **4 trading dates** (`2026-12-03` to `2026-12-08`). Reliable multi-session inference will require either user-authorized historical backfill in a separate stage or restricting initial L8.2 runs to pipeline/baseline validation with explicit `small_sample_flagged` disclaimers.

---

## 5. Research Dependencies

- **Calendar Verification** -> unlocks L6 `READY`/`READY_WITH_LIMITATIONS` datasets -> unlocks **D1, D2, D4, D7** (L8.2).
- **D1, D2, D4** baselines -> inform **D3, D5, D6** (L8.3).
- **Multi-session / Cross-timeframe context** -> unlocks **D9, D10, D11, D12** (L8.4).
- **Volume-bearing data** (not present for NIFTY index) -> **D8 remains BLOCKED**.

---

## 6. Known Data Limitations

1. **Unverified Calendar:** `config/nse_calendar.json` is an empty template (`UNVERIFIED` readiness for all 4 stored dates).
2. **Small Historical Sample in PostgreSQL:** Only 4 trading days (`2026-12-03`, `2026-12-04`, `2026-12-07`, and partial `2026-12-08`) are currently in `market_bars`.
3. **Partial Session (`2026-12-08`):** Ends at `14:36 IST` (`1m`) / `14:30 IST` (`5m`); full-session metrics (D1, D3) must exclude `2026-12-08` explicitly.
4. **Volume Unavailable:** All `1,447` (`1m`) and `289` (`5m`) rows have `volume_status = 'UNAVAILABLE'`.

---

## 7. Proposed First Research Batch (L8.2)

After calendar verification (and any user-approved historical backfill decision):
1. `L8-Q-D1-01` (Full-session open-to-close return distribution)
2. `L8-Q-D2-01` (Time-of-day 5m range profile)
3. `L8-Q-D4-01` (1m and 5m candle range distribution)
4. `L8-Q-D7-01` (5m body-to-range ratio distribution)

---

## 8. Questions Requiring User Clarification

1. **Calendar Population:** Should we populate `config/nse_calendar.json` with verified official NSE 2026 holiday/session records in L8.2 before running Tier 1?
2. **Historical Depth:** Given PostgreSQL currently holds only 4 trading days (`2026-12-03`–`2026-12-08`), do you want to authorize a separate historical backfill stage before L8.2 empirical runs, or proceed with the 4-day dataset as an initial baseline validation batch (with explicit `small_sample_flagged` warnings)?
3. **Batch Size:** Do you approve the 4-question Tier 1 starter batch (`L8-Q-D1-01`, `L8-Q-D2-01`, `L8-Q-D4-01`, `L8-Q-D7-01`)?
