# QORVEX M2.0 Data Source and Licensing Register

| Source / Dataset | Classification | Notes & Unresolved Permissions |
|---|---|---|
| **NSE Trading Calendar (`config/nse_calendar.json`)** | `AVAILABLE_AND_AUTHORISED` | Verified against NSE 2026 calendar; actively used in production monitoring. |
| **Kite NIFTY 50 Spot Live & Historical (`1m`, `5m`)** | `AVAILABLE_PERMISSION_UNCONFIRMED` | Live/historical access works when 2FA valid; permanent local storage & `PAPER_LIVE_DATA` replay clarification `PENDING_ZERODHA` (`P6_ZERODHA_RESPONSE_TRACKER.md`). |
| **Kite NSE Sector Indices & `INDIA VIX`** | `AVAILABLE_PERMISSION_UNCONFIRMED` | Accessible as NSE index instruments without NFO; permanent storage clarification `PENDING_ZERODHA`. |
| **Kite NIFTY 50 Constituent Equities** | `AVAILABLE_PERMISSION_UNCONFIRMED` | Accessible via Kite NSE equity tokens; rate-limited; storage clarification `PENDING_ZERODHA`. |
| **RBI DBIE / MoSPI / US Treasury / EIA Official Macro** | `AVAILABLE_AND_AUTHORISED` | Public official data; requires clean provenance & revision-date tracking. |
| **Point-in-Time NIFTY 50 Historical Weights & Membership** | `PAID_SUBSCRIPTION_REQUIRED` | Requires NSE Indices or licensed vendor feed to avoid survivorship bias. |
| **S&P Global PMI & Live Global Index Feeds** | `PAID_SUBSCRIPTION_REQUIRED` | Full series/API requires commercial license. |
| **NFO Options Chain, Futures, OI, L2 Depth** | `BROKER_PERMISSION_PENDING` | Deferred until Zerodha enables NFO segment; **not a prerequisite for index-only research.** |
