# M16 — Continuous Live-Data PAPER Runbook

**Audience:** Operator of the NIFTY Options PAPER Trading Engine  
**Execution mode:** PAPER only (simulated fills). **No broker orders.**  
**This document does not authorize a live session by itself.**

Do **not** run the live procedures until:

1. Written owner approval for that calendar session,  
2. NSE F&O market is open (or an explicit conditional policy is accepted),  
3. Operator composition prerequisites below are satisfied (M16.2 / M16.3).

M16.1 harness: `src/desk_ops/live_paper_harness.py`  
M16.2 composition: `src/desk_ops/live_paper_provider.py` + `src/desk_ops/live_paper_operator.py`  
M16.3 local app: `src/desk_ops/live_paper_app_main.py` (dashboard + START/PAUSE/RESUME/STOP)  
M16.4 / M16.4.1 offline preflight: `src/desk_ops/operator_preflight_main.py` + `scripts/run_operator_preflight.bat`  
Reports: `M16_1_…`, `M16_2_…`, `M16_3_…`, `M16_4_OPERATOR_READINESS_REPORT.md`, `M16_4_1_PREFLIGHT_PLACEHOLDER_VALIDATION_REPORT.md`

---

## 1. Preconditions

| Check | Requirement |
|-------|-------------|
| Purpose | Continuous LIVE-MARKET-DATA analysis with PAPER execution only |
| Approval | Explicit owner approval for live-data PAPER (not smoke-only) |
| Market | NSE cash/F&O session open for intended CE/PE coverage |
| Config | Complete owner `DeskConfig` with `environment=PAPER_LIVE_DATA` (never broker `LIVE`) |
| Journal | Dedicated SQLite path (not production Postgres) |
| Health | Collector JSONL status log present and healthy; reconciliation not CRITICAL/UNKNOWN |
| Underlying | Completed NIFTY bars available to the underlying factory (never invented) |
| Stop | Contract-matched manual stop premium available if admits are intended |
| Secrets | Stored Kite session available to **production options factory only** — never paste into chat/logs |
| Machine | Project venv; repo root; no conflicting continuous session on the same journal |

---

## 2. Required configuration (non-secret)

Owner parameters (all mandatory for TRADING):

- `stop_freshness_seconds`
- `risk_settings` / `risk_bounds`
- `cost_per_lot`
- `max_underlying_age_seconds`
- `max_quote_age_seconds`
- `max_collector_evidence_age_seconds`

Environment label: **`PAPER_LIVE_DATA`**.

Broker **`LIVE`** remains unavailable and must be refused.

---

## 3. Modes (do not confuse)

| Mode | Flags / entry | Behaviour |
|------|---------------|-----------|
| Synthetic continuous | `--continuous --synthetic-test --paper-journal …` | Offline fixture PAPER |
| Live-data PAPER (operator compose) | `python -m src.desk_ops.live_paper_operator` + confirm + journal | M16.2 factories → bundle → M16.1 preflight → runtime |
| Live-data PAPER (factories on CLI) | `--continuous --kite-live --confirm-…` via `main(..., live_paper_factories=…)` | Same compose path without manual `LivePaperDeps` |
| Live-data without confirm | `--continuous --kite-live --paper-journal …` | **REFUSED** |
| Live-data confirm, no provider | confirm only on plain `src.desk_ops` | **REFUSED** `live_paper_provider_required` |
| Market-data smoke | `--kite-options-smoke --confirm-live-market-data` | Quotes only — **not** PAPER continuous |
| Broker LIVE | — | **Not available** |

---

## 4. Approved startup procedure (future live session)

**This section is the operator procedure. It does not authorize a live session by itself.**  
**M16.2 did not execute this live path.**

### 4.0 Offline preflight (M16.4 / M16.4.1 — do this first)

1. Copy templates from `config/operator_templates/` to `config/operator/`.  
2. **Replace every placeholder** before expecting PASS (M16.4.1):
   - `desk_config.json`: remove `TEMPLATE ONLY` documentation, set real owner limits, set `"owner_approved": true` only after written approval of those limits. Leaving `owner_approved: false` or template documentation → **FAIL**.  
   - `completed_bars.json`: at least **12** completed NIFTY bars; `source` must be `kite_historical` or `kite_websocket`; no `REPLACE_WITH_…`; timestamps timezone-aware and **not in the future**.  
   - `manual_stop.json`: real `contract_symbol` (never `REPLACE_WITH_NIFTY_OPTION_TRADINGSYMBOL`); positive `stop_premium`; timezone-aware `set_at` not in the future; remove `TEMPLATE ONLY` documentation.  
3. Edit `config/operator/launch_paths.json` paths.  
4. Run:

```text
scripts\run_operator_preflight.bat
```

Or:

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.operator_preflight_main --paths-file config\operator\launch_paths.json
```

5. Read each `check=… status=PASS|FAIL|NOT_VERIFIED` line. Fix every **FAIL** before any authorised START.  
6. A file that merely parses is **not** operational readiness (`operational_vs_syntactic` must PASS). Unmodified templates must overall **FAIL**.  
7. Treat **NOT_VERIFIED** items (live feed, M13 freshness, token validity, six-hour endurance, calendar approval) as human/live gates — offline preflight cannot prove them.

Preflight never connects to Kite and never starts trading.  
Do **not** invent OHLC, stop premiums, or option symbols to force a PASS.

### 4.1 Exact operator startup — local application (M16.3 / M16.4)

Windows launcher (no auto-start, no Kite connect):

```text
scripts\launch_nifty_paper_desk.bat
```

Equivalent:

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.live_paper_app_main ^
  --confirm-live-market-data-paper ^
  --paths-file config\operator\launch_paths.json ^
  --bind 127.0.0.1 --port 8765
```

1. Confirm stdout shows `ui_url=http://127.0.0.1:8765/` and `orders_placed=0`.  
2. Open the UI.  
3. Press **START** only after written owner approval, market open, and offline preflight with no FAIL checks.  
4. Use **PAUSE** / **RESUME** / **STOP** in the UI (authoritative runtime, not a simulated status).

`connect_on_start` stays **false**. Do not enable transport connect without separate written approval.

### 4.1b Headless composition entry (optional)

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.live_paper_operator ^
  --continuous --kite-live --confirm-live-market-data-paper ^
  --paper-journal C:\path\to\paper_session.sqlite ^
  --desk-config C:\path\to\desk_config.json ^
  --completed-bars C:\path\to\completed_bars.json ^
  --manual-stop C:\path\to\manual_stop.json ^
  --collector-status-log C:\path\to\nifty_collector_status.jsonl
```

No manual `LivePaperDeps`. Missing JSON inputs refuse with an explicit reason.  
Plain `python -m src.desk_ops --continuous --kite-live --confirm-…` without factories still refuses (`live_paper_provider_required`) and does not load secrets.

### 4.2 How dependencies are constructed (M16.2)

| Dependency | Construction |
|------------|--------------|
| Owner config | `DeskConfig(environment=PAPER_LIVE_DATA)` validated fail-closed |
| Options feed | Production factory: stored Kite session → masters/anchor → `OptionsLiveFeed` + lifecycle; `connect` deferred |
| Underlying | `BufferedUnderlyingFeed` from **completed** bars only (`completed_bars` on compose context) |
| Collector | `CollectorStatusSource` over existing JSONL (`--collector-status-log` or default path) |
| Reconciliation | Status adapter (or injected reconciler `status()`); no silent synthetic health |
| Stop / target | Contract-matched `ManualStop` / optional `TargetInput` |
| Bundle | `compose_live_paper_bundle` → `LivePaperComponentBundle` |
| Preflight / ownership | Existing M16.1 `LivePaperOperatorHarness` (authoritative) |

No duplicate feed/collector/recon/engine. No synthetic options fallback in live mode.

### 4.3 Exact startup sequence

1. `--confirm-live-market-data-paper` required.  
2. Validate owner `PAPER_LIVE_DATA` config.  
3. `composition=running` → factory compose → `bundle_constructed=true`.  
4. M16.1 fail-closed preflight (`preflight_ok` / `admissions_ready`).  
5. Establish feed-session ownership.  
6. Start existing continuous PAPER runtime only if HARD preflight passes.  
7. Emit status (`engine_ready`, `orders_placed=0`, `execution_mode=PAPER`).  
8. Shutdown releases ownership (`shutdown=complete`).

CLI continuous path keeps `start_connect=False` unless an approved connect hook is later enabled — transport connect remains operator-gated.

### 4.4 Failure and recovery

| Failure | Behaviour |
|---------|-----------|
| Missing confirm | REFUSED |
| Missing provider / factory error | REFUSED with explicit `reason=` |
| HARD preflight fail | REFUSED; runtime not started |
| Soft options/subscription fail | Start allowed; `admissions_ready=false`; MONITOR_ONLY blocks new admits |
| Disconnect / reconnect | M13 gate must pass again on **fresh** CE+PE; websocket up alone is not enough |
| Collector / recon unhealthy | HARD refuse or MONITOR_ONLY per existing gates |

### 4.5 How to read startup

| Signal | Meaning |
|--------|---------|
| `operator_composition=m16_2` | Composition layer active |
| `composition=ok` / `bundle_constructed=true` | Bundle built without manual `LivePaperDeps` |
| `confirm_live_market_data_paper=true` | Explicit approval flag present |
| `preflight_ok=true` | HARD checks passed |
| `admissions_ready=true` | Soft checks also passed — admits possible when TRADING |
| `admissions_ready=false` | Engine may run MONITOR_ONLY; **no** PAPER admissions until healthy |
| `ownership=established` | Feed session ownership bound |
| `engine_ready=true` | Controller RUNNING |
| `status=REFUSED reason=…` | Startup refused — read reason; do not force |
| `orders_placed=0` | Always required |
| `execution_mode=PAPER` | Always required |

### 4.6 Safe stop / pause / resume

| Action | UI | CLI signal |
|--------|----|------------|
| Pause | **PAUSE** | `--continuous-pause --paper-journal <path>` |
| Resume | **RESUME** | `--continuous-resume --paper-journal <path>` |
| Stop | **STOP** or Ctrl+C | `--continuous-stop --paper-journal <path>` |

After STOP: confirm `shutdown=complete` and `orders_placed=0`. Open PAPER positions may remain OPEN (no fabricated exit). Do not delete the journal.

### 4.7 Remaining prerequisites before a real live session

1. Written owner approval for that calendar day.  
2. Valid stored Kite session (production options factory).  
3. Complete owner `--desk-config` JSON (`PAPER_LIVE_DATA`, no broker LIVE).  
4. Collector status JSONL path with healthy evidence.  
5. Non-synthetic `--completed-bars` JSON (or approved live bar supplier).  
6. Contract-matched `--manual-stop` when admits are intended.  
7. Separate approval to enable transport connect (still off by default).  
8. Market open / CE+PE fresh after any reconnect.  
9. Six-hour endurance still unproven until an approved live session.

---

## 5. Explicit operator confirmation

`--confirm-live-market-data-paper` means:

- You approve **live market data** into the PAPER decision path for this session.  
- You do **not** approve broker order placement.  
- You accept fail-closed behaviour when data or health is incomplete.

Without this flag the engine must refuse live continuous PAPER.

---

## 6. Market-session requirements

- Prefer the official NSE session calendar; do not invent a hard-coded six-hour sleep.  
- End-of-session: use continuous stop / session_end from harness aligned to market close.  
- If CE/PE go silent near close, expect MONITOR_ONLY / blocked admits — do not force trades.

---

## 7. Expected runtime status

| Signal | Meaning |
|--------|---------|
| `controller_state=RUNNING` | Loop active; admits allowed only if runtime TRADING |
| `runtime_state=TRADING` | Config + feeds + collector/recon gates OK |
| `runtime_state=MONITOR_ONLY` | Evaluating/recording; **no new admits** |
| `controller_state=DEGRADED` | Bad observation/source; marks may continue; admits blocked |
| `live_quotes_reached_paper=true` | A validated `KITE_LIVE` observation was applied to mark/evaluate — **not** “socket connected” alone |
| `orders_placed=0` | Always required |
| `execution_mode=PAPER` | Always required |

Transport **connected** ≠ **data healthy**. Wait for M13 gate PASS (fresh CE and PE, restored subscriptions, current generation).

---

## 8. Feed-health interpretation

| Condition | Operator action |
|-----------|-----------------|
| Reconnecting / disconnected | Expect blocked admits; do not invent marks |
| Subscriptions not restored | Blocked; wait for restore + fresh quotes |
| Only CE or only PE fresh | Unhealthy; no admit |
| Stale / crossed books | Unhealthy; no admit |
| Collector CRITICAL/UNKNOWN | No TRADING |
| Reconciliation CRITICAL/UNKNOWN | No TRADING |
| Reconciliation DEGRADED | Warnings; admits may still be allowed per existing policy |

---

## 9. PAPER trade lifecycle

1. Validated live options snapshot (M13).  
2. Candidate evaluation.  
3. Deterministic risk + manual stop validation.  
4. PAPER admit (journal ENTRY).  
5. Marks use **exact open `tradingsymbol`**.  
6. Exit on stop / target / EOD rules (existing).  
7. Gross / costs / net persisted.  
8. No duplicate admit/exit for the same trace/position.

The engine must **not** force a trade to “prove” it works.

---

## 10. Monitoring and intervention

- **Preferred:** local app dashboard at `ui_url` (auto-refresh).  
- Status: `--continuous-status --paper-journal <path>`  
- Pause / resume / stop: UI buttons or `--continuous-pause` / `--continuous-resume` / `--continuous-stop`.  
- Watch `live_quotes_reached_paper`, open trade id, controller reason, `admits_allowed`.  
- Pause/degrade: do not fabricate exits for open positions.

---

## 11. Disconnect and recovery

1. On disconnect, health fails closed; open PAPER positions remain open.  
2. After reconnect: subscriptions restored → **new** subscription generation → fresh CE **and** PE required.  
3. Old-generation quotes must not revive health.  
4. Process crash: SQLite session stays open; resume seeks after last observation; no duplicate entry for same trace.

---

## 12. Safe shutdown

1. Issue continuous-stop (or harness `request_stop`).  
2. Confirm `shutdown=complete` and `orders_placed=0`.  
3. Open positions may remain **OPEN** — that is correct (no fabricated exit).  
4. Do not delete the journal file.

---

## 13. End-of-session reconciliation and reporting

1. `--analytics --paper-journal <path>` for read-only performance.  
2. Verify journal consistency / closed trade P&L.  
3. Confirm no broker order attempts in logs.  
4. Archive stdout + journal path as evidence (redact any accidental secrets).

---

## 14. Evidence files

| Artifact | Content |
|----------|---------|
| CLI stdout | Mode, confirm, live_quotes_reached_paper, orders_placed, status |
| SQLite journal | Candidates, trades, ENTRY/MARK/EXIT events |
| Options market status | From DeskRuntime last assessment (no tokens) |
| Config dump | `config_*` redacted lines only |

**Mocked tests ≠ live-market evidence.**

---

## 15. Stop the session immediately if

- Any broker order API is invoked or `orders_placed` ≠ 0.  
- Secrets/tokens appear in logs.  
- Live mode silently falls back to synthetic data.  
- Health gates are bypassed.  
- Unresolved journal corruption / failed recovery.  
- Owner withdraws approval.

---

## 16. Synthetic rehearsal (safe anytime)

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops ^
  --continuous --synthetic-test --paper-journal C:\path\to\paper_rehearsal.sqlite
```

Use this to practice start/status/stop **before** any live-data session.
