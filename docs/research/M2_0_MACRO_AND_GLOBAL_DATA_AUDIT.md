# QORVEX M2.0 Macroeconomic and Global Data Audit

All macroeconomic records must separate `observation_period`, `release_timestamp`, and `revision_timestamp` (preventing look-ahead bias from revised GDP/CPI/IIP series).

| Dataset | Authoritative Organisation | Access / Format | Frequency | Revision Policy | Cost / Licensing |
|---|---|---|---|---|---|
| **RBI Monetary Policy, Repo Rate & FX Reference (USD/INR)** | Reserve Bank of India (RBI DBIE) | Official DBIE / RBI CSV/JSON downloads | Event / Daily | Occasional FX/monetary revisions | Free public official (`AVAILABLE_PERMISSION_UNCONFIRMED` for automated redistribution) |
| **India CPI & IIP** | MoSPI | Official MoSPI releases / DBIE | Monthly | Provisional -> Final revised | Free public official |
| **India WPI** | Office of Economic Adviser (DPIIT) | Official DPIIT releases | Monthly | Provisional -> Final (10-week lag) | Free public official |
| **India GDP** | MoSPI | Official quarterly press releases / DBIE | Quarterly | Advance -> Provisional -> Revised | Free public official |
| **India PMI** | S&P Global | Paid/licensed summary releases | Monthly | Flash / Final | `PAID_SUBSCRIPTION_REQUIRED` for full series |
| **US Treasury Yields (2Y, 10Y)** | US Treasury / FRED | Official Treasury XML / FRED API | Daily | Rare | Free official API (key required for FRED) |
| **Crude Oil (Brent/WTI)** | EIA / ICE | EIA Open Data API (daily/weekly) | Daily | Weekly/monthly revisions | Free official (EIA); live futures `PAID_SUBSCRIPTION_REQUIRED` |
| **Major Global Indices (S&P 500, Nasdaq, Nikkei)** | Licensed vendors / Exchange feeds | Delayed public vs paid API | Daily / Intraday | N/A | `PAID_SUBSCRIPTION_REQUIRED` for commercial/live API |
| **Official Economic Calendars** | RBI / MoSPI / NSE (`nse_calendar.json`) | Official schedules | Periodic | Schedule updates | Free official (`nse_calendar.json` already `AVAILABLE_AND_AUTHORISED`) |
