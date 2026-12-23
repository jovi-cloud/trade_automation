# L10.4.5 E1-R1: Existing Kite Data Investigation for D8

Status: read-only investigation. **No database was queried, no SQL was executed, no production access occurred, and no code or configuration was changed.** Only files in this repository were read, plus this report.

Date reference: 2026-12-10. D8 asked for data through 2027-01-31. That period has not happened. It is split into three parts:

| Period | Status |
|---|---|
| Available historical period through 2026-12-09 (last documented bar) | Documented, not re-verified here |
| Required anomaly verification, 2026-08-03 to 2026-12-04 | Documented, not re-verified here |
| Future observation period, after 2026-12-10 | **Pending. Cannot be evidenced yet.** |

The D8 anomaly boundary is not changed by this report.

---

## 1. Summary

- The Kite collection pipeline exists and persists NIFTY 1-minute candles to `market_bars`. The repository confirms the code path. It does not contain a copy of the bars.
- **No local copy of the bars exists in the project.** `data/raw`, `data/processed` and `data/historical` are empty. No `candles.csv`, manifest, backup or database dump exists outside `.venv`. The only CSV fixtures are 5-minute test fixtures.
- Existing research documents **summarise** earlier read-only analyses of production. They contain aggregate counts and a per-minute pattern for the anomaly. They do **not** retain the per-date table that D8 requires, nor the query or its output.
- Therefore **existing evidence cannot replace the D8 extraction.** It can serve as a cross-check target once D8 produces its own table.
- Several research statements disagree with each other. The most precise one is in L8.8. Section 5 lists the conflicts.

---

## 2. The Kite data pipeline (source-code evidence)

| Stage | Location | What it does |
|---|---|---|
| Historical fetch, 1-minute | `src/integrations/kite/historical.py`: `KITE_1M_INTERVAL = "minute"`, `KITE_HISTORICAL_SOURCE = "kite_historical"`, chunks of `MAX_CHUNK_DAYS = 60`, filters to regular NSE open minutes | Calls the Kite historical API and converts bars to `MarketBar` |
| Live capture | `src/integrations/kite/live_feed.py` (`NiftyLiveCollector`), `src/integrations/kite/persistence.py` (`LiveCandlePersistenceWorker`) | WebSocket candles, tagged `kite_websocket` |
| Persistence | `src/database/bars.py`: `PostgresMarketDataRepository.save_bars_with_outcomes` (line 192) | Writes to `market_bars`; upgrades a `kite_websocket` row to `kite_historical` when the historical version arrives (lines 42–43, 257) |
| Reconciliation | `src/integrations/kite/reconciler.py` (around line 438) | Replaces websocket rows that are not `kite_historical` |
| Table | `src/database/schema.sql` lines 14–35 (`market_bars`); columns `symbol`, `timeframe`, `bar_time`, `open`, `high`, `low`, `close`, `volume`, `volume_status`, `source`, `is_complete`; primary key `(symbol, timeframe, bar_time)` | 1-minute NIFTY rows are `timeframe = '1m'` |

Fields available for D8 from this table: O, H, L, C, `bar_time`, `is_complete`, `source`. `volume_status` is `UNAVAILABLE` for index bars (documented in L8.2 and L8.3), so volume cannot be used.

Whether the Kite API itself returned the flat bars is not established. Section 4.3 explains why.

---

## 3. Coverage (documented, not re-verified)

Source: `docs/research/L8_3_PHASE2_1M_BACKFILL_REPORT.md`, dated 2026-12-09.

- Backfill range requested: 2024-01-01 to 2026-12-09, in 18 chunks of 60 days.
- After ingestion: 270,804 one-minute rows, from `2024-01-01 09:15 IST` to `2026-12-09 15:29 IST`. The report counts 723 trading dates.
- Incomplete rows: 0.
- Per-year partitions:

| Partition | Date range | Rows | Verified trading sessions / complete / missing |
|---|---|---|---|
| NIFTY_1M_2024 | 2024-01-01 to 2024-12-31 | 91,869 | 249 / 244 / 5 |
| NIFTY_1M_2025 | 2025-01-01 to 2025-12-31 | 92,685 | 249 / 248 / 1 |
| NIFTY_1M_2026 | 2026-01-01 to 2026-12-09 | 86,250 | 232 / 230 / 2 |

- Combined verified trading sessions: 730 / 722 / 8 (the report also says 723 trading dates; see section 5).
- The 2026 partition covers 2026-07-01 to 2026-12-09 in full, including the anomaly window and the period after it.

Volume is `UNAVAILABLE` for all index rows. OHLC values are present.

---

## 4. Anomaly evidence (documented, not re-verified)

### 4.1 Source

`docs/research/L8_8_TIER1_CONSOLIDATION_AND_TIER2_PLANNING.md` (section 4) records a **"direct read-only PostgreSQL audit of `market_bars` (`symbol = 'NIFTY'`)"**. Its counts are repeated in L8.7, L8.9, L8.10, L8.11 and L8.13.

The audit query and its raw output are **not** in the repository. Its date and authorisation record are not in the repository either. This report cannot reproduce it.

### 4.2 Documented facts (from L8.8)

- 1-minute zero-range bars (`open = high = low = close`): 1,194 in total. One is on `2025-12-15 15:16 IST` at 26026.65. The other 1,193 run from 2026-08-03 onward.
- 5-minute zero-range bars: 173, all from 2026-08-03 onward.
- In 100% of these bars: `is_complete = True`, `source = 'kite_historical'`, `volume_status = 'UNAVAILABLE'`.
- Affected dates: 85 consecutive trading days, **2026-08-03 through 2026-12-04**, out of 88 trading days since 2026-08-03.
- **Unaffected dates: 2026-12-07, 2026-12-08 and 2026-12-09.** The pattern stops after 2026-12-04 in the data available up to 2026-12-09.
- Per-minute pattern (1-minute, 85 days):
  - 15:15 to 15:27 zero-range on all 85 days (13 bars).
  - 15:28 zero-range on 47 of 85 days.
  - 15:29 zero-range on 41 of 85 days.
  - Total: 13×85 + 47 + 41 = 1,193.
- Per-minute pattern (5-minute): 15:15 and 15:20 on all 85 days; 15:25 on 3 days (2026-11-23, 2026-11-30, 2026-12-03).
- Sample, 2026-08-03: normal prices through 15:14; O=H=L=C = 24573.35 from 15:15 to 15:28; a jump of +200.95 points in the 15:29 bar (24573.35 to 24774.30).
- Cause: **unresolved**. The bars match stored `kite_historical` records. Raw tick logs and upstream Kite/NSE feed diagnostics for those dates are not available.

### 4.3 What this does and does not establish

- The pattern is in the stored data. It is consistent across 85 days and starts at 15:15 on every one.
- The pattern stops after 2026-12-04 in the data up to 2026-12-09. This is a documented observation, not a re-check.
- "Matches the stored `kite_historical` records" does not show that Kite delivered those values. The stored record and the API response are not compared. Whether the upstream feed produced flat bars is **not established**.

---

## 5. Conflicts and gaps in the research record

1. **Anomaly end minute.** Documents say "15:15–15:28" (L8.7, L8.10, L8.13) or "15:15–15:29" (L8.13 summary, L8.8 counts, the E1 report). L8.8 is the most precise: 15:15–15:27 always, 15:28 on 47 days, 15:29 on 41 days. The E1 design's 15:14 ceiling is unaffected.
2. **"Every day 14 bars".** L8.7 says every affected day has 14 consecutive zero-range 1-minute bars at 15:15–15:28. L8.8 gives 15:28 on only 47 of 85 days, so L8.7's statement is inaccurate. L8.8 governs.
3. **Trading-date count.** L8.3 says 723 trading dates. Its own table gives 730 verified sessions. The difference is not explained.
4. **Filtered dates with 0 bars (L8.3).** L8.3 lists seven dates with "0 bars" under its L4 filter: 2024-01-20 (Saturday makeup, **a REGULAR session in the calendar**), 2024-03-02 and 2024-05-18 (SPECIAL DR-switchover sessions), 2024-11-01 (Muhurat), 2025-02-01 (Budget special), 2026-02-01 (Budget special) and **2026-11-08 (Muhurat, inside the anomaly window)**. Whether the database holds bars for these dates is not stated. This must be resolved before any D8 count for these dates is read as "no data".
5. **Stale coverage statement.** `L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md` says only four trading days are in `market_bars`. That was true before the backfill described in L8.2 and L8.3. It is superseded, and should not be used as a coverage source.
6. **Upstream cause.** Unresolved in all documents.

---

## 6. Local datasets and exports

| Location | Finding |
|---|---|
| `data/raw`, `data/processed`, `data/historical` | Empty |
| Repository-wide search (excluding `.venv`) for `candles.csv`, `candles.jsonl`, `manifest.json` | None found |
| Dump or backup files (`.bak`, `.dump`, `.backup`) | None found |
| `tests/fixtures/historical_5m_ist.csv`, `historical_5m_utc.csv` | 5-minute test fixtures, not coverage data |
| `src/research/export.py` | Can write `candles.csv` and a manifest, but no retained output exists in the repository |
| Research lab workspace (`src/research/lab/store.py`) | Location supplied by the caller; its contents are not in the repository |
| `.kite/` | Session and instrument metadata; not read, because it may contain credentials |

No authorised local export of the required aggregates exists in the repository.

Two places could still hold such an export outside the repository: a research workspace directory, and whatever location the L8.8 audit output was saved to. Neither is recorded here. The owner can check them. Reading them is local, read-only, and does not touch production.

---

## 7. Can D8 be supported without production access?

| Requirement | Existing evidence | Verdict |
|---|---|---|
| Per-date table: total bars, incomplete, non-Kite-historical, anomaly and control windows, flat counts, first and last flat times | Not retained. Only summaries | **Not met** |
| Anomaly start and end | Documented (15:15 start; stop after 2026-12-04; 85 days) | Partially met, not verifiable here |
| Control window (15:00–15:14) clean | Implied by the documented pattern; not counted anywhere | Not met |
| Total and incomplete bars per date | L8.3 gives totals for the whole period and zero incomplete rows | Partially met |
| Unaffected dates after 2026-12-04 | Documented: 2026-12-07, 12-08, 12-09 | Partially met, not verifiable here |
| Calendar agreement | Calendar covers 2024–2026; L8.3 filter list conflicts (section 5.4) | Not met for 2026-11-08 and 2024-01-20 |
| Period after 2026-12-10 | Not available | **Pending** |

Conclusion: the documents support the hypothesis and tell us what D8 should roughly find. They do not provide D8 evidence, because D8 needs a retained per-date result that can be checked.

---

## 8. Safest next step

1. **Do not treat the L8 summaries as D8 evidence.** Use them as a cross-check once D8 has produced its own table.
2. **Owner to check, locally and read-only:** whether the L8.8 audit's output or query was saved anywhere (a research workspace, a scratch folder, or a notes file). If it was, its date, authorisation record and exact query can be compared with the D8 query. Nothing needs to be run against production to do this.
3. **Owner to confirm the authorisation status of the L8.8 audit.** The repository does not record the authority under which that production read was made. This should be confirmed before its results are cited as evidence.
4. **Resolve the calendar-filter conflicts (section 5.4)** for 2024-01-20 and 2026-11-08 before reading any zero-bar result for those dates.
5. **Correct the research record** after owner review: the 15:28/15:29 wording, the "14 bars every day" statement, and the L8.1 coverage line. This is documentation only, and is not part of this stage.
6. **Keep G1 pending.** The approved D8 extraction, as documented in the procedure, remains the only route to per-date evidence that can be checked. Nothing in this investigation changes that.
7. **The 2026-12-10 onward period stays pending.** It must not be used for D8 until it has happened and been verified.

---

## 9. Limitations

- The conclusions rely on research documents, not on re-running any query.
- The L8.8 audit's query and output are not in the repository.
- The file lists were checked by name and location; file contents outside the named docs were not all read.
- No check was made of whether the database still matches the documented counts, because the database was not accessed.
- The `.kite/` directory was not read, to avoid exposing credentials.

---

## 10. Repository state

- Git HEAD: `17e3802` (not changed).
- This report is the only new file. `config/nse_calendar.json` and the other uncommitted work were not touched.
- Nothing was committed or pushed.
