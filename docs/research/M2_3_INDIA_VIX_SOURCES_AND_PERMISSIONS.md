# QORVEX M2.3: India VIX Data Sources & Permissions

| Source ID | Source Name | Classification | Actual Genuine Availability | Blocker / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `KITE_INDIA_VIX` | Zerodha Kite Connect `NSE:INDIA VIX` Index Feed | `AVAILABLE_PERMISSION_UNCONFIRMED` | Not stored in `nifty_market_ops` or `trading_desk` | Permanent local storage & historical replay clarification `PENDING_ZERODHA`. |
| `NSE_PUBLIC_INDIA_VIX` | NSE India / NSE Indices Public Display | `AVAILABLE_PERMISSION_UNCONFIRMED` | Publicly viewable only | Automated scraping / permanent redistribution not authorised. |
| `NSE_INDICES_VIX_LICENSED` | NSE Indices Limited Licensed Historical VIX Feed | `PAID_SUBSCRIPTION_REQUIRED` | Not subscribed | Requires commercial license. |

## Fail-Closed Policy

`VolatilityResearchService.assert_vix_source_authorised(source_id)` raises `VolatilityDataUnavailableError` unless `permission_status == "AVAILABLE_AND_AUTHORISED"`. India VIX is never reconstructed from NIFTY spot candles and never fabricated.
