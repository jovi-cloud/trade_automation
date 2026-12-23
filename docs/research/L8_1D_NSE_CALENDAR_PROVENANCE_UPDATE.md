# L8.1D: NSE Calendar Provenance Update Report

**Date:** 2026-12-09
**Target:** [config/nse_calendar.json](file:///c:/Users/jovin/Projects/ai_trading_desk/config/nse_calendar.json)
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Provenance Updates Made
All `52` entries in `config/nse_calendar.json` were updated with exact official circular identifiers, publication dates, verification date (`2026-12-09`), and explicit direct-URL status without altering trading dates, session classifications, timings, or `verified_date_ranges` (`2024-01-01` to `2026-12-31`).

---

## 2. Independently Verified Direct URLs (`30` entries)
- **`NSE/CMTR/59722`** (published `2023-12-12`) -> `https://archives.nseindia.com/content/circulars/CMTR59722.pdf`
  - Supports `13` regular 2024 weekday holidays (`2024-01-26` through `2024-12-25`).
- **`NSE/CMTR/71775`** (published `2025-12-12`) -> `https://archives.nseindia.com/content/circulars/CMTR71775.pdf`
  - Supports `15` regular 2026 weekday holidays (`2026-01-26` through `2026-12-25`).
- **`NSE/CMTR/72260`** (published `2026-01-12`) -> `https://archives.nseindia.com/content/circulars/CMTR72260.pdf`
  - Supports `2026-01-15` Maharashtra Municipal Corporation Election holiday.
- **`NSE/CMTR/76941`** (published `2026-10-19`) -> `https://archives.nseindia.com/content/circulars/CMTR76941.pdf`
  - Supports `2026-11-08` Sunday Diwali Muhurat Trading (`14:20–15:30 IST`).

---

## 3. Circular References Without Independently Verified Direct URLs (`20` entries)
Per L8.1D rules, archive URLs were **not** constructed from circular numbers; each entry retains its circular identifier and publication date with `direct URL unresolved`:
- **`NSE/CMTR/60338` & `NSE/MSD/60340`** (published `2024-01-19`) — `2024-01-20` Sat makeup regular session (`09:15–15:30 IST`).
- **`NSE/CMTR/60338`** (published `2024-01-19`) — `2024-01-22` Ram Mandir Pran Pratishtha holiday.
- **`NSE/CMTR/61518`** (published `2024-04-08`) — `2024-05-20` Mumbai Parliamentary Elections holiday.
- **`NSE/CMTR/64628`** (published `2024-10-19`) — `2024-11-01` Diwali Muhurat (`18:00–19:00 IST`).
- **`NSE/CMTR/65587`** (published `2024-12-13`) — `13` regular 2025 weekday holidays (`2025-02-26` through `2025-12-25`).
- **`NSE/CMTR/65729`** (published `2024-12-23`) — `2025-02-01` Sat Union Budget session (`09:15–15:30 IST`).
- **`NSE/CMTR/70319`** (`Circular Ref 124/2025`, exact publication date & direct URL unresolved) — `2025-10-21` Diwali Muhurat (`13:45–14:45 IST`).
- **`NSE/CMTR/72349`** (published `2026-01-16`) — `2026-02-01` Sun Union Budget session (`09:15–15:30 IST`).

---

## 4. Outstanding DR Saturday Session Evidence (`2` entries)
- **`2024-03-02`** and **`2024-05-18`:** Primary (`09:15–10:00 IST`) and DR (`11:30–12:30 IST`) timings preserved; `exact CMTR circular ID and direct URL unresolved`.

---

## 5. 2020–2023 Verification Status
- Confirmed **`UNVERIFIED`** (`2020`, `2021`, `2022`, `2023` all remain outside `verified_date_ranges`).

---

## 6. Test Results
- Direct calendar validation: `52` unique entries, `0` duplicates, `2020–2023` `UNVERIFIED`, `2024–2026` `VERIFIED`.
- `tests.test_nse_calendar`, `tests.test_session_integrity`, `tests.test_research_coverage_readiness`: **35/35 passed** (0.352s).

---

## 7. Git Isolation Audit
- `git diff --stat 17e3802 -- src/ tests/` is empty: zero frozen L4–L7 source files or tests were modified.
- No PostgreSQL writes, no historical backfill, and no Git commits were performed.
