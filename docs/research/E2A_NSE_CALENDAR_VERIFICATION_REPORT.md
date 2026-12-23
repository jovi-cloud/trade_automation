# E2A NSE Calendar Verification Report

Outcome: **no official NSE 2027 trading-holiday circular was found. Coverage stays at 2026-12-31. 2027 dates remain UNKNOWN and block admission.** No calendar data was invented or extended.

Verification performed: 13 December 2026 (the NSE page footer reads "13 Dec 2026 | 22:30 (IST)"; the browser check ran on the same date).

## 1. Official sources checked

| Source | URL | What was seen | Result |
|---|---|---|---|
| NSE Market Timings & Holidays | https://www.nseindia.in/resources/exchange-communication-holidays (also nseindia.com/products-services/equity-market-timings-holidays) | "Holidays for the calendar year 2026 - Equities", Trading Holidays table with 16 rows; the year selector offers only "2026" | 2026 only. No 2027 list. |
| NSE circulars listing | https://www.nseindia.in/resources/exchange-communication-circulars | Default view shows circulars for 06-12-2026 to 13-12-2026. Subject headings visible in the readable portion contain no holiday notice. | Last week only. Not a full archive search. |
| NSE circulars keyword search | same page, "Search by Circular no. or by keyword" | The keyword entry did not take effect in the browser. | **Not completed.** |
| NSE circular for 2026 holidays | `NSE/CMTR/71775` (per calendar config, published 2025-12-12) | Not re-opened in this session. | Cited from the config's own source field only. |

Non-authoritative (search results and third-party calendars, not used as evidence): rupeezy.in, pocketful.in, aliceblueonline.com, calendarlabs.com, and similar. Their statements that NSE had not published a 2027 list are consistent with the official page, but they are not authority.

Two direct fetches of nseindia.com timed out in an automated fetch. The browser pane loaded the official pages successfully.

## 2. Circular publication status

- **2027 trading-holiday circular:** not found on the official holiday page (which offers no 2027 year). Not found in the circular listing for the last week. The archive keyword search was not completed, so this is **not proven absent from the full archive**. Treat it as not published as far as I could verify.
- **2026 trading-holiday circular:** `NSE/CMTR/71775`, published 2025-12-12, per the calendar config. The 2026 dates on the official page match the config exactly (section 3).
- **Muhurat 2026:** the official page says Muhurat trading is on Sunday 8 November 2026 with timings "to be notified subsequently through a circular". The config carries `2026-11-08 MUHURAT 14:20–15:30` citing `NSE/CMTR/76941` (published 2026-10-19). That circular was not re-opened in this session.

## 3. Exact verified coverage (unchanged)

`config/nse_calendar.json`, read-only in this milestone:

- `verified_date_ranges`: 2024-01-01 to 2026-12-31.
- Default source: "NSE Equity Market regular schedule (verified 2024-01-01 to 2026-12-31 via nseindia.com circulars; verified_on=2026-12-09)".

2026 cross-check, official page against config:

| Official 2026 trading holiday | In config as HOLIDAY |
|---|---|
| 15-Jan, 26-Jan, 03-Mar, 26-Mar, 31-Mar, 03-Apr, 14-Apr, 01-May, 28-May, 26-Jun, 14-Sep, 02-Oct, 20-Oct, 10-Nov, 24-Nov, 25-Dec (16 dates) | All 16 present, same dates |

Weekend items on the official page: Mahashivratri (15-Feb, Sunday), Id-Ul-Fitr (21-Mar, Saturday), Independence Day (15-Aug, Saturday), Diwali Laxmi Pujan (08-Nov, Sunday). These fall on weekends and are not trading days by default; the config treats weekends as closed unless a special session is listed. The config's 2026 special sessions are Budget day `2026-02-01` (Sunday, 09:15–15:30) and Muhurat `2026-11-08` (14:20–15:30).

## 4. Decision

**Branch taken: no official 2027 circular found, so the verified calendar is not extended.**

- Coverage ends 2026-12-31. 2027 dates are not verified, including weekdays such as Monday 2027-01-04 and Tuesday 2027-01-26 (Republic Day, in secondary sources only). Neither is inferred.
- No lunar holiday, weekend special session, or closure is inferred for 2027.
- The calendar is a **trading** calendar. Settlement holidays (NSE Clearing circulars) are not used or inferred.

## 5. Special sessions and settlement

- Weekend special sessions are honoured only where explicitly listed (2026-02-01 Budget, 2026-11-08 Muhurat). Saturdays and Sundays are not assumed to be trading days in general.
- For 2027 there is no special-session notice I could verify, so none is assumed.

## 6. Changes made

No calendar data changed. No production code changed. One new test module:

- `tests/test_calendar_2027_coverage.py` (9 tests):
  - Official 2026 holiday list matches config (16 dates).
  - 2026 regular and holiday sessions are verified.
  - 2026 special sessions honoured; 2026 Saturday closed.
  - Last verified day 2026-12-31; 2027-01-01 not verified.
  - 2027 dates UNKNOWN including weekdays (2027-01-01, 01-04, 01-26, 06-15, 12-31).
  - Range crossing 2026-12-31 into 2027 flags calendar coverage UNKNOWN, unhealthy, not caught up (real reconciler).
  - Feed health reads 2027 UNKNOWN as UNKNOWN.
  - Desk admission is blocked for a 2027 request, with no trade written.
  - Verified 2027 dates become usable only in an updated calendar copy (a temporary, explicitly synthetic copy); the real file stays unverified for 2027.

Existing calendar and propagation tests were not altered. `calendar_coverage_unknown`, reconciliation UNKNOWN, feed-health UNKNOWN and admission blocking are all unchanged.

## 7. Test commands and results

```
./.venv/Scripts/python.exe -B -m unittest tests.test_calendar_2027_coverage
  Ran 9 tests ... OK

./.venv/Scripts/python.exe -B -m unittest tests.test_calendar_2027_coverage tests.test_reconciliation_calendar_coverage tests.test_offline_operational_rehearsal tests.test_desk_ops tests.test_kite_reconciler tests.test_reconciliation_ledger tests.test_health_defect_correction tests.test_feed_health_monitoring tests.test_recovery_runtime_integration
  Ran 194 tests ... OK

./.venv/Scripts/python.exe -B -m unittest discover -s tests -p "test_*.py" -t .
  Ran 1373 tests ... OK (skipped=82)
```

## 8. Remaining calendar limitations

1. **Coverage expires 2026-12-31.** From 2027-01-01 the reconciler reports calendar coverage UNKNOWN and the desk refuses new admissions. Open positions stay monitored.
2. **Archive search incomplete.** The NSE circular keyword search did not run. The absence of a 2027 circular is established only from the holiday page and the last week's circulars.
3. **Circular 71775 and 76941 not re-opened** in this session; their dates and numbers are taken from the calendar config.
4. **Muhurat 2026 timings** rely on the config's `14:20–15:30` from circular 76941, which was not re-checked.
5. **Settlement calendar** is not modelled. This is intentional.
6. **Secondary sources disagree** on tentative 2027 dates and on Holi 2027 (22 vs 23 March). None is used.

## 9. Next review trigger

- **Deadline: 2026-12-20**, or earlier if NSE publishes the 2027 holiday circular. Secondary sources say NSE usually publishes in the 5–20 December window.
- **Re-verify** on the NSE holiday page and the circular archive (keyword search for "holiday" and "2027"). Record the circular number, date and affected segments.
- **Extend coverage** only from explicitly announced dates in that circular, using the existing schema, with `verified_date_ranges` extended to cover the verified span.
- If no circular is published by **2026-12-31**, the desk will block new admissions from 2027-01-01 as designed. That is the expected fail-closed result, not a defect.

## 10. Owner action needed

The owner should decide whether to permit extending the verified range once NSE publishes the 2027 circular, and confirm who performs that review before 2027-01-01.
