# QORVEX P6 External Dependency Register

All external broker, exchange, and infrastructure dependencies remain explicitly separated from completed local engineering controls. Silence or successful offline tests never imply external approval.

## 1. Zerodha & Exchange Clarification Dependencies

| ID | Dependency | Status | Evidence Available | Responsible Party | Classification | Required Next Action |
|---|---|---|---|---|---|---|
| **Z-01** | Retail self-developed algo eligibility under SEBI/NSE framework | `PENDING_ZERODHA` | Clarification email sent to `kiteconnect@zerodha.com` (CC `compliance@zerodha.com`); no reply yet | Zerodha / Exchange | **BLOCKING** | Obtain written confirmation of retail algo eligibility & registration threshold. |
| **Z-02** | Unattended automated execution vs manual intervention rules | `PENDING_ZERODHA` | Clarification email sent; no reply yet | Zerodha | **BLOCKING** | Confirm whether unattended execution is permitted for owner's account or if per-order/session manual confirmation is required. |
| **Z-03** | Static IP requirement & whitelist procedure (primary + secondary IP) | `PENDING_ZERODHA` | Local `StaticIpVerificationService` implemented; Zerodha whitelist not yet configured | Zerodha / Operator | **BLOCKING** | Confirm exact static IP whitelist process, primary/secondary IP rules, and cooldown/change policy. |
| **Z-04** | Algo ID & `tag` propagation rules (`algo_id` vs generic retail tag) | `PENDING_ZERODHA` | `OrderIdentification` implemented for `REGISTERED`/`GENERIC`/`REGISTRATION_FREE_OMIT` | Zerodha / Exchange | **BLOCKING** | Confirm exact Kite v3 API field names (`algo_id`, `tag`) and registered vs generic IDs. |
| **Z-05** | Rate limits for place, modify, cancel & daily/monthly caps | `PENDING_ZERODHA` | Local `CentralOrderRateController` enforces rolling 1s, 400/min, 5000/day, and exchange TOPS | Zerodha | **BLOCKING** | Confirm current Kite Connect API per-second/minute/daily limits and whether non-order endpoints share buckets. |
| **Z-06** | NFO segment & NIFTY options market-data/execution access | `PENDING_ZERODHA` | NFO access currently unavailable; system operates in NIFTY index-only mode | Zerodha / Operator | **BLOCKING** (for options) | Enable/confirm NFO segment permissions and Kite market-data subscription for options. |
| **Z-07** | Storage & reuse of live Kite market data in private `PAPER_LIVE_DATA` | `PENDING_ZERODHA` | Clarification email sent; PostgreSQL stores NIFTY index bars locally | Zerodha | **BLOCKING** (for commercial/replay scope) | Obtain written confirmation for private single-user `PAPER_LIVE_DATA` storage and historical replay. |

## 2. Infrastructure Dependencies

| ID | Dependency | Status | Evidence Available | Responsible Party | Classification | Required Next Action |
|---|---|---|---|---|---|---|
| **I-01** | Static public IP provisioning (primary & optional secondary) | `PENDING_INFRASTRUCTURE` | None yet | Operator / ISP / Cloud | **BLOCKING** | Provision dedicated static IPv4/IPv6 egress and configure `StaticIpConfig`. |
| **I-02** | Zerodha developer console IP whitelist registration | `PENDING_OPERATOR` | None yet | Operator | **BLOCKING** | Register provisioned static IP(s) in Kite Connect app settings once Z-03 is confirmed. |
| **I-03** | External KMS / key management for AES-256-GCM audit backups | `PENDING_INFRASTRUCTURE` | `Aes256GcmBackupEncryptor` & `OffHostEncryptionPolicy` tested with synthetic keys | Operator / Infra | **BLOCKING** | Provision KMS key (`key_id`) and runtime key retrieval without storing keys with backups. |
| **I-04** | Encrypted off-host backup target & WORM/immutable retention | `PENDING_INFRASTRUCTURE` | `OffHostBackupTarget` protocol & fail-closed `UnconfiguredOffHostBackupTarget` | Operator / Infra | **BLOCKING** | Implement concrete `OffHostBackupTarget` against approved WORM object storage (5-year retention). |
| **I-05** | Off-host backup monitoring & periodic restore drill | `PENDING_OPERATOR` | `AuditBackupScheduler` local backup/verify tested | Operator | **NON-BLOCKING** (for PAPER) / **BLOCKING** (for LIVE) | Schedule periodic off-host upload health checks and restore verification drills. |
