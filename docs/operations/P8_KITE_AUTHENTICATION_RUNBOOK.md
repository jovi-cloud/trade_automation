# QORVEX P8 Kite Authentication Runbook

**Implementation:** `src/integrations/kite/auth.py` (`KiteAuthService`)

## 1. Safe Verify-Only Check (Non-Interactive)
```powershell
.\.venv\Scripts\python.exe -m src.integrations.kite --verify-only
```
- Returns exit code `0` with redacted profile (`user_id`, `exchanges`) when valid.
- Returns exit code `1` (`KiteSessionExpiredError`) when missing or expired, without exposing tokens or secrets.

## 2. Manual Interactive 2FA Renewal (Operator Only)
```powershell
.\.venv\Scripts\python.exe -m src.integrations.kite --timeout-seconds 300
```
- Operator must complete Zerodha browser login and 2FA personally.
- Never automate 2FA or store plaintext tokens in logs/reports.
- Re-run `--verify-only` immediately after login to confirm `NSE` exchange entitlement before starting the collector.
