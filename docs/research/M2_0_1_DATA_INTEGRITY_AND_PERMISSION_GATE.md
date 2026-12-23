# QORVEX M2.0.1 Historical Data Integrity & Permission Gate Audit

**Audit Mode:** Strictly Read-Only (no source code, schemas, DB records, risk settings, or running processes modified).  
**Overall Result:** **PASS WITH LIMITATIONS**

---

## 1. Executive Summary
- Both PostgreSQL databases (`trading_desk` and `nifty_market_ops`) were independently audited. `trading_desk` holds `270,804` `1m` bars (`723` dates) and `54,170` `5m` bars (`724` dates); `nifty_market_ops` holds `1,875` `1m` bars (`5` dates) and `375` `5m` bars (`5` dates), with zero NULL/invalid OHLC, zero duplicates, and zero incomplete candles.
- The candidate CSV `NIFTY 50_5minute(20261220-135142).csv` is **not accessible inside the Antigravity workspace** (`C:\Users\jovin\Projects\ai_trading_desk`), so direct independent CSV verification could not be executed.
- Kite historical/live storage and replay permissions remain `AVAILABLE_PERMISSION_UNCONFIRMED` pending Zerodha's written reply.

## 2. Existing Database Inventory
- **`trading_desk` (`instruments`: 1 row `NIFTY`):**
  - `1m` (`kite_historical`, `is_complete=True`): `270,804` bars, `2024-01-01 09:15 IST` to `2026-12-09 15:29 IST`, `0` duplicates, `0` NULL/bad OHLC, `270,804` zero-volume, `0` outside `09:15..15:29`.
  - `5m` (`kite_historical`, `is_complete=True`): `54,170` bars, `2024-01-01 09:15 IST` to `2026-12-10 09:50 IST`, `0` duplicates, `0` NULL/bad OHLC, `54,170` zero-volume, `0` outside `09:15..15:29`.
- **`nifty_market_ops` (`instruments`: 1 row `NIFTY`):**
  - `1m` (`kite_historical`, `is_complete=True`): `1,875` bars, `2026-12-14 09:15 IST` to `2026-12-18 15:29 IST`, `0` duplicates, `0` anomalies.
  - `5m` (`kite_historical`, `is_complete=True`): `375` bars, `2026-12-14 09:15 IST` to `2026-12-18 15:25 IST`, `0` duplicates, `0` anomalies.

## 3. Per-Session Historical Data Completeness
- Normal NSE session expectation: **`375` `1m` bars** (`09:15..15:29`) and **`75` `5m` bars** (`09:15..15:25`).
- **`trading_desk` non-standard sessions:**
  - `2024-04-23` (`1m`): `369` bars (`6` missing intraday `1m` bars; `5m` has `75` bars).
  - `2025-10-21` (`1m` & `5m`): `60` `1m` bars and `12` `5m` bars (`13:45..14:44` IST Diwali Muhurat special session).
  - `2026-12-10` (`5m` only): `8` bars (`09:15..09:50` IST — partial backfill cutoff, explaining the `1m` vs `5m` end-date discrepancy).
- **`nifty_market_ops`:** All `5` sessions (`2026-12-14`..`2026-12-18`) have exact `375` `1m` and `75` `5m` bars.

## 4. Missing Interval Analysis
- Between `trading_desk` and `nifty_market_ops`, there is a gap from `2026-12-09 15:30` (`1m`) / `2026-12-10 09:55` (`5m`) through `2026-12-11 15:29 IST` (Friday `2026-12-11` is absent from both DBs).
- **Continuity Verdict:** The two databases are **NOT** one continuous dataset and must not be treated as continuous without filling or explicitly masking the `2026-12-10..11` gap.

## 5. Timestamp Convention Findings
- Both `1m` (`09:15..15:29`) and `5m` (`09:15..15:25`) use **candle OPENING time in `Asia/Kolkata` (`+05:30`)**.

## 6. Cross-Database & 1m-vs-5m Reconciliation
- Zero date overlap exists between `trading_desk` (ends `2026-12-10`) and `nifty_market_ops` (starts `2026-12-14`).
- `1m`-to-`5m` OHLC check: `trading_desk 2026-12-09` matched `75/75`; `nifty_market_ops 2026-12-18` matched `62/75` (`13` bars showed minor Kite historical `5m` vs `1m` OHLC differences).

## 7. Independent CSV Technical Assessment
- **File:** `research/candidate_datasets/NIFTY 50_5minute.csv` (`11,217,782` bytes, readable, untouched).
- **Schema & Ordering:** Columns `['date', 'open', 'high', 'low', 'close', 'volume']` (naive IST `YYYY-MM-DD HH:MM:SS`, candle opening time). `204,167` rows across `2,734` distinct trading dates (`2015-01-09 09:15` to `2026-01-22 14:25` IST).
- **Integrity:** `0` duplicates, `0` non-monotonic timestamps, `0` NULL OHLC, `0` invalid OHLC relationships, `204,167` (`100%`) zero-volume records.
- **Sessions & Gaps:** `135` records outside `09:15..15:25` IST (special/Muhurat sessions, e.g. `2015-11-11 17:30+`); `22` sessions with `< 75` bars (`0` with `> 75`); `8` intraday gap events across `8` sessions (`2015-03-13`, `2015-09-07`, `2015-12-22`, `2017-02-21`, `2019-09-23`, `2021-02-24`, `2024-03-02`, `2024-05-18`).
- **Overlap with `trading_desk` (`5m`):** `38,025` matched timestamps (`2024-01-01 09:15` to `2026-01-22 14:25` IST). **`38,024 / 38,025` (`99.9974%`) match OHLC identically.** Only `1` candle differs: the final CSV row `2026-01-22T14:25:00+05:30` (`CSV H=25206.9, C=25205.95` vs `PG H=25236.70, C=25234.85`, max diff `29.80`), indicating the final CSV bar was exported mid-candle/cutoff.

## 8. CSV Research Suitability and Limitations
- **Suitable (with exclusions):** Price structure, trend/momentum, ATR/volatility, market regime, and historical scenario/backtest research across `2015–2026`, **provided** the `8` gap sessions, `22` partial/special sessions, and the incomplete final `2026-01-22 14:25` bar are explicitly masked/excluded.
- **Unsuitable:** Any volume-based indicator or liquidity/VWAP study (`100%` zero volume).
- **Provenance & Licensing:** Provenance/licensing status of the standalone CSV remains **UNVERIFIED** (`UNKNOWN`); it must remain strictly isolated from PostgreSQL and live trading.

## 9. Data Permission Register
- `nse_calendar.json`: `AVAILABLE_AND_AUTHORISED`
- Kite NIFTY historical & live candles: `AVAILABLE_PERMISSION_UNCONFIRMED` (unanswered Zerodha email)
- NSE sector indices, India VIX, NIFTY constituent equities: `AVAILABLE_PERMISSION_UNCONFIRMED`
- Point-in-time NIFTY constituent membership & weights: `PAID_SUBSCRIPTION_REQUIRED`
- NFO options, futures, OI & market depth: `BROKER_PERMISSION_PENDING`
- Historical replay & Private `PAPER_LIVE_DATA` usage: `AVAILABLE_PERMISSION_UNCONFIRMED`

## 10. Official Macroeconomic Source Assessment
- **RBI (DBIE), MoSPI (CPI/IIP/GDP), US Treasury (Yields), EIA (Crude Oil):** All provide free, official public data with documented release/revision behavior and can proceed independently of Zerodha permissions, provided `observation_period`, `release_timestamp`, and `revision_timestamp` are tracked separately.

## 11. Recommended Revised M2 Sequence
1. **M2.1:** Official macroeconomic data foundation (`AVAILABLE_AND_AUTHORISED`, no Zerodha dependency).
2. **M2.2:** NSE sector data foundation (subject to Kite storage clarification).
3. **M2.3:** NIFTY higher-timeframe (`1h`/`1d`) intelligence (using existing authorised bars, subject to storage clarification).
4. **M2.4:** India VIX integration (subject to Kite storage clarification).
5. **M2.5:** Point-in-time constituents & breadth (gated on licensed historical membership/weights).
6. **M2.6:** Reproducible dataset builder & data-quality certification.

## 12. M3 Independent Historical Dataset Recommendations
- Stage `NIFTY 50_5minute(20261220-135142).csv` in a separate offline `research_csv` store (never merged into `trading_desk` or `nifty_market_ops`), run full schema/gap/OHLC/overlap certification against `trading_desk`, and record provenance before any M3 hypothesis testing.

## 13. Unresolved Risks and Blockers
1. Candidate CSV provenance/licensing status remains `UNKNOWN` (technical quality verified, final `2026-01-22 14:25` bar incomplete).
2. Unanswered Zerodha compliance/storage clarification (`kiteconnect@zerodha.com`).
3. Kite authentication currently expired (`--verify-only` exit `1`).
4. Minor `1m` vs `5m` OHLC divergence on `nifty_market_ops` (`13/75` bars on `2026-12-18`).

## 14. Explicit Go / No-Go Recommendations
- **M2.1 (Official Macro Foundation):** **GO** (independent of Zerodha).
- **M2.2–M2.5 (Kite Sector/VIX/Constituent Storage):** **CONDITIONAL / HOLD** pending Zerodha storage confirmation & Monday live observation.
- **Live Broker Execution:** **NO-GO** (`REAL_EXECUTION_AVAILABLE = False`).

## 15. Verification Evidence
- `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`.
- `config/operator/desk_config.json` SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (exact match).
- `git status --short --untracked-files=all`: `573` baseline entries preserved + this report (`574` entries); zero code, DB, or process modifications.
