# QORVEX P6 Zerodha Clarification Response Tracker

**Recipients:** `kiteconnect@zerodha.com` (CC: `compliance@zerodha.com`)  
**Date Sent:** Not recorded in repository artifacts (operator to verify sent timestamp in mailbox).  
**Response Status:** `AWAITING_REPLY` (silence is NOT interpreted as approval or rejection).

---

## 1. Tracked Questions & Required Closure Evidence

| # | Question / Topic | Status | Exact Evidence Required to Close |
|---|---|---|---|
| **Q1** | Eligibility for a self-developed, single-user retail algorithmic system under SEBI/NSE circular framework. | `UNANSWERED` | Written confirmation from Zerodha specifying applicable thresholds/registrations. |
| **Q2** | Whether unattended automated execution is permitted for a retail Kite Connect app or if manual confirmation is required. | `UNANSWERED` | Written confirmation of permitted automation level and any session/order approval rules. |
| **Q3** | Static IP whitelisting rules (primary + secondary IPv4/IPv6, change cooldowns, WebSocket vs REST scope). | `UNANSWERED` | Written confirmation + updated Kite Connect developer console documentation/confirmation. |
| **Q4** | Exact `algo_id` and `tag` API parameter expectations for registered vs registration-free/generic retail algos. | `UNANSWERED` | Written confirmation of exact Kite v3 `place_order`/`modify_order` parameter names and values. |
| **Q5** | Current order-rate limits (per-second rolling, per-minute, daily, and whether `MODIFY`/`CANCEL` share quotas). | `UNANSWERED` | Written confirmation of exact numerical limits and shared-bucket scope. |
| **Q6** | NFO segment enablement and NIFTY options market-data/execution prerequisites. | `UNANSWERED` | Written confirmation of NFO segment activation and Kite market-data entitlement. |
| **Q7** | Storage and local replay of Kite market data in a private single-user `PAPER_LIVE_DATA` environment. | `UNANSWERED` | Written confirmation clarifying permitted private storage, retention, and replay boundaries. |

---

## 2. Concise Follow-Up Email Draft (For Manual Operator Send Only)

> **To:** kiteconnect@zerodha.com  
> **Cc:** compliance@zerodha.com  
> **Subject:** Follow-up: Retail Algo Compliance, Static IP, Algo ID & Market-Data Clarification (QORVEX)
>
> Dear Zerodha Kite Connect & Compliance Teams,
>
> I am following up on my earlier email requesting written clarification for a self-developed, single-user retail algorithmic trading application using Kite Connect v3. Before enabling any live order execution, I want to ensure full alignment with Zerodha's API terms and SEBI/NSE requirements.
>
> Could you please confirm the following points in writing?
> 1. **Retail Algo Eligibility & Execution Mode:** For a single-user self-developed system, is unattended automated order execution permitted, or are additional registrations/manual approvals required?
> 2. **Static IP Whitelisting:** What are the exact primary/secondary static IP whitelisting requirements and change procedures for Kite Connect order APIs?
> 3. **Algo ID & Order Tagging:** For generic/registration-free vs registered retail algos, what exact `algo_id` and `tag` values/fields are expected on order placement and modification?
> 4. **Rate Limits:** Please confirm the current per-second, per-minute, and daily limits across `PLACE`, `MODIFY`, and `CANCEL` requests.
> 5. **Private Market-Data Storage:** Is local storage and replay of Kite market data permitted strictly for a private, single-user `PAPER_LIVE_DATA` simulation environment (no redistribution)?
> 6. **NFO Segment Access:** What steps are required to enable NFO options market data and execution permissions on the account?
>
> Thank you for your time and guidance.
>
> Regards,  
> [Operator Name]  
> [Zerodha Client ID / Kite App Name]
