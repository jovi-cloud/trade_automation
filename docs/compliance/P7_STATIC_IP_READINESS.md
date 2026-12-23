# QORVEX P7 Static IP Readiness

**Module:** `src/compliance/network_security.py`  
**Distinction Enforced by `StaticIpCheckResult`:**
1. **Static IP Configured Locally (`local_configured`):** Primary/secondary IPv4/IPv6 validated via `ipaddress.ip_address`; deterministic `StaticIpConfig.config_fingerprint()` generated.
2. **Actual Outbound IP Verified (`ready`):** `StaticIpVerificationService.verify()` compares observed egress IP against primary/secondary slots, emits `COMPLIANCE_DECISION` audit events, and provides operator `recovery_instruction` on mismatch/failure.
3. **Broker Whitelist Confirmed (`broker_whitelist_confirmed`):** Defaults to `False` (`PENDING_EXTERNAL_CONFIRMATION`). Only explicit broker confirmation establishes Zerodha-side whitelisting.
