# QORVEX Milestone 4B — Final Live-Data Security & Provenance Report

Date: 25 Dec 2026 (NSE holiday). Status: **READY FOR OWNER-APPROVED RESTART.**
No process was started, stopped or restarted. No Zerodha authentication was attempted. `.kite/` was
not read or modified. No existing database or historical records were modified or deleted. No Git
staging/commit. Real execution and production PAPER OMS remain inactive.

## 1. Port 8766 Security (`src/market_data/transient_bars_server.py`)

Only two production callers use port 8766: `src/integrations/kite/collector_cli.py` (server) and
`src/desk_ops/ops_bars_reader.py` (engine client via `fetch_transient_bars`).

Implemented protections:
- **Loopback-only binding and client restriction:** Server and client reject any non-loopback host
  (`0.0.0.0`, LAN IPs, `::`, external hostnames) with `ValueError`. Default remains `127.0.0.1:8766`.
- **Per-run HMAC-SHA256 authentication:** On startup, `TransientBarsServer` generates a 256-bit
  random secret (`secrets.token_hex(32)`) and writes it atomically to an owner-only key file
  (`logs/transient_bars.key` by default, override via `QORVEX_TRANSIENT_BARS_TOKEN_FILE`; Windows
  `icacls /inheritance:r /grant:r <USERNAME>:(R,W)`, POSIX `0600`). The key file is deleted on clean
  server shutdown.
- **Request signing & replay protection:** Every request to `/health` and `/bars` must carry
  `X-Qorvex-Timestamp`, `X-Qorvex-Nonce` (16–64 URL-safe chars), and `X-Qorvex-Signature` =
  HMAC-SHA256 over `METHOD\nPATH_AND_QUERY\nTIMESTAMP\nNONCE`. Verified with `hmac.compare_digest`.
  Requests outside ±30 s are rejected (`401 timestamp_out_of_range`); replayed nonces are rejected
  (`401 replay_detected`).
- **Method, payload & query validation:** Only `GET` is allowed (`POST`/`PUT`/`DELETE`/`PATCH`/
  `HEAD`/`OPTIONS` → `405 read_only`). Non-empty `Content-Length` or `Transfer-Encoding` is rejected
  (`400 body_not_allowed`). Query parameters are validated: `symbol` (`^[A-Z0-9._-]{1,32}$`),
  `timeframe` (`1m` or `5m`), `limit` (`0..2000`), `before` (timezone-aware ISO timestamp).
- **No token exposure:** Request logging is disabled (`log_message` is a no-op); missing/invalid
  token errors return generic messages without the token value; `logs/` is gitignored.

## 2. `recorded_quotes` Provenance & Persistence Prevention

- **No `recorded_quotes` database table exists** in any SQLite database (`paper_session.sqlite`,
  `compliance_audit.sqlite`, `live_intelligence.sqlite`, `historical_*.sqlite`) or SQL schema.
- **What it is:** `src/desk_ops/recorded_quotes.py` (`RecordedQuoteSource`) is a read-only local CSV
  loader used by offline replay (`src/desk_ops/cli.py --replay --recorded-quotes` and
  `src/desk_ops/dataset.py` `PairedDataset`). It has no network access and no writer.
- **In-repo fixtures:** Only `src/desk_ops/fixtures/recorded_quote_schema.csv` and
  `src/desk_ops/fixtures/paired_session/options.csv`. Both carry `origin=RECORDED_QUOTE_TEST` with
  future synthetic timestamps (`2030-01-04`), not real market data.
- **Payload:** Raw option quote fields (`spot`, `underlying_close`, `bid`, `ask`, `last_price`,
  `volume`, contract metadata).
- **Kite ingestion prevention:** Hardened `RecordedQuoteSource._observation_from_csv` to call
  `refuse_kite_in_simulation()` whenever `is_kite_origin(origin)` or `is_kite_source(origin)` is True,
  raising `KiteDataPolicyViolation`.
- **Additional persistent-quote path closed:** `src/integrations/kite/s0_probe.py` (`run_market`)
  previously wrote raw Kite WebSocket ticks and quote packets to `.kite/s0/run_*_market/`. It now
  refuses to run while `PERSISTENT_KITE_STORAGE_ENABLED` is `False` (`KiteDataPolicyViolation`).

## 3. Existing Data Protection & Safety Verification

| Check | Result |
|---|---|
| Risk config hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` / `order_mutation_enabled()` | `False` / `False` |
| `LIVE_BROKER_AUTH_ENABLED` / `broker_cancel_all_enabled()` | `False` / `False` |
| Engine processes | PIDs 3092 / 21832 (started 24 Dec 15:56:15) — untouched |
| UI processes | PIDs 28992 / 29660 (started 25 Dec 12:45:32) — untouched |
| Collector / supervisor | Not running |
| `data/paper_session.sqlite` | `nifty_analysis_history=120`, `nifty_trade_decisions=3` (unchanged) |
| PostgreSQL / audit / historical / `.kite/` | Untouched; zero destructive operations |
| Git | 0 staged; 3 new/modified entries since M4B baseline (`recorded_quotes.py`, `s0_probe.py`, `test_m4b_security_and_provenance.py`) plus `transient_bars_server.py`, `collector_cli.py`, `test_m3_kite_data_compliance.py`, `test_m4a_restart_readiness.py` |

## 4. Test Results (isolated runner, DSN withheld, offscreen Qt)

- `tests.test_m4b_security_and_provenance` + `tests.test_m4a_restart_readiness` +
  `tests.test_m3_kite_data_compliance` + `tests.test_collector_exit_status` +
  `tests.test_p03_supervisor_readiness`: **110/110 PASS (`OK`).**
- Covers: localhost-only binding, HMAC auth, wrong/missing token rejection, clock-skew rejection,
  nonce replay rejection, HTTP method/body/query validation, token-file cleanup on stop, authenticated
  engine-to-collector connectivity, `recorded_quotes` Kite origin refusal, `s0_probe.run_market`
  persistence refusal, and all four safety switches.

## 5. Exact Restart Commands & Post-Restart Checks (run only after owner approval)

Dependency order: **Owner Kite auth → Supervisor+Collector (8766) → Engine (8765) → UI.**

1. **Owner Kite authentication (owner terminal only):**
   ```powershell
   cd C:\Users\jovin\Projects\ai_trading_desk
   .\.venv\Scripts\python.exe -m src.integrations.kite
   .\.venv\Scripts\python.exe -m src.integrations.kite --verify-only
   ```
2. **Start collector & supervisor (window A):**
   ```powershell
   cd C:\Users\jovin\Projects\ai_trading_desk
   .\scripts\start_nifty_collector_supervisor.ps1
   ```
   Expect: `logs\nifty_collector_supervisor.lock`, `logs\transient_bars.key` (owner-only), loopback `127.0.0.1:8766`.
3. **Restart engine (window B):**
   ```powershell
   cd C:\Users\jovin\Projects\ai_trading_desk
   .\scripts\stop_nifty_paper_engine.ps1
   Start-Sleep -Seconds 5
   Get-Process -Id 3092,21832 -ErrorAction SilentlyContinue
   Start-Process -FilePath .\.venv\Scripts\python.exe -WorkingDirectory (Get-Location) -WindowStyle Hidden -ArgumentList @(
     "-m","src.desk_ops.paper_engine_service","--paths-file","config/operator/launch_paths.json",
     "--project-root",(Get-Location).Path,"--bind","127.0.0.1","--port","8765")
   ```
4. **Restart UI:** Close QORVEX window (PIDs 28992/29660 exit), then run `.\scripts\launch_nifty_desktop.ps1`.
5. **Post-restart verification (read-only):**
   ```powershell
   # Unauthenticated 8766 must return 401:
   try { Invoke-WebRequest http://127.0.0.1:8766/health -ErrorAction Stop } catch { $_.Exception.Response.StatusCode.value__ }
   # Authenticated 8766 health check (via signed request):
   .\.venv\Scripts\python.exe -c "import urllib.request; from src.market_data.transient_bars_server import read_token_file, sign_request; r=urllib.request.Request('http://127.0.0.1:8766/health', headers=sign_request('GET','/health',read_token_file())); print(urllib.request.urlopen(r,timeout=3).read().decode())"
   # Engine health & bars:
   $ep = Get-Content logs\nifty_paper_engine_endpoint.json -Raw | ConvertFrom-Json
   Invoke-RestMethod "$($ep.url)/api/health"
   Invoke-RestMethod "$($ep.url)/api/bars?timeframe=1m&limit=5"
   # Status log has no latest_price; safety switches remain False:
   Get-Content logs\nifty_collector_status.jsonl -Tail 3
   .\.venv\Scripts\python.exe -c "from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled, broker_cancel_all_enabled; from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED; print(REAL_EXECUTION_AVAILABLE, order_mutation_enabled(), LIVE_BROKER_AUTH_ENABLED, broker_cancel_all_enabled())"
   ```

## 6. Final Restart-Readiness Assessment

All technical blockers from M4A (port 8766 local authentication and `recorded_quotes` provenance) are
resolved and verified. The only remaining prerequisites are **explicit owner approval to restart** and
**interactive Kite re-authentication by the owner**.
