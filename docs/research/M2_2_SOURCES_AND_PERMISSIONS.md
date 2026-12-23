# QORVEX M2.2: Sector Data Sources & Permissions

| Source ID | Source Name | Classification | Historical Coverage | Update Frequency | Operational Status & Blocker |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `KITE_NSE_INDICES` | Zerodha Kite Connect NSE Index Quotes & Historical API | `AVAILABLE_PERMISSION_UNCONFIRMED` | Intraday & daily index bars subject to Kite API limits | Real-time tick / 1m / 5m / 1d | **Blocked on Zerodha clarification** (`PENDING_ZERODHA`) for permanent local storage and research replay. |
| `NSE_PUBLIC_INDEX_REPORTS` | NSE India / NSE Indices Public Website Reports | `AVAILABLE_PERMISSION_UNCONFIRMED` | Daily closing reports | Daily EOD | Publicly viewable only; automated scraping/permanent storage not authorised. |
| `NSE_INDICES_COMMERCIAL` | NSE Indices Limited Licensed Historical & Constituent Data | `PAID_SUBSCRIPTION_REQUIRED` | Full historical OHLC & point-in-time weights | Daily / Intraday | Requires commercial license. |
| `KITE_NFO_SECTOR_DERIVATIVES` | NSE NFO Sector Derivatives | `BROKER_PERMISSION_PENDING` | N/A | Real-time | NFO segment pending with Zerodha; not required for index-only sector research. |

## Fail-Closed Enforcement

`SectorResearchService.assert_source_authorised(source_id)` raises `SectorDataUnavailableError` unless `permission_status == "AVAILABLE_AND_AUTHORISED"`. No live or historical sector bars are fabricated or scraped.
