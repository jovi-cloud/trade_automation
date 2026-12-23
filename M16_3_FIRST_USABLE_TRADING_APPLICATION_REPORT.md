# M16.3 — First Usable NIFTY PAPER Trading Application

**Verdict: PASS (implementation + mocked verification)**  
**Date:** 2026-12-16  
**Scope:** Local operator application with dashboard and START/PAUSE/RESUME/STOP over the existing continuous live-data PAPER runtime  
**Not proven:** Live Kite connect, live-data PAPER session, six-hour market endurance

---

## 1. Investigation

| Question | Finding |
|----------|---------|
| Existing web/desktop UI for desk continuous PAPER? | **No** |
| Existing controls? | Stdout CLI + `{journal}.stop` / `{journal}.pause` flags over one `ContinuousSession` |
| Dashboard building blocks? | `build_dashboard`, `lifecycle_snapshot`, journal trades/candidates |

No second engine was added. The app drives M16.1 harness + M16.2 composition.

---

## 2. Working local application

| Piece | Path |
|-------|------|
| Application controller | `src/desk_ops/live_paper_app.py` |
| Stdlib HTTP UI | `src/desk_ops/live_paper_app_server.py` |
| Entry | `python -m src.desk_ops.live_paper_app_main` |
| Owner JSON loaders | `src/desk_ops/owner_inputs.py` |
| Pause/resume signals | `continuous.write_pause_signal` / `clear_pause_signal` + CLI flags |

**UI sections:** Dashboard, Market Analysis, Trade Signal, PAPER positions/trades, Alerts, Activity.  
Snapshot reads the **authoritative** runtime/journal — never fabricates live analysis.  
`orders_placed=0`, `execution_mode=PAPER`, `connect_on_start=false` always.

---

## 3. Operator controls

| Control | Behaviour |
|---------|-----------|
| **START** | Confirm required → load/compose deps → M16.1 preflight → harness start → continuous loop thread (~6h `session_end` horizon) |
| **PAUSE** | Write `.pause`; controller PAUSED; **no new admits**; open positions continue marking |
| **RESUME** | Clear pause; re-assess options gate; stay paused if unhealthy (websocket alone is not enough) |
| **STOP** | Stop signal → request_stop → harness shutdown → preserve open PAPER positions → release ownership |

Duplicate START refused. Transport connect remains disabled unless separately approved (`connect_on_start` must stay false).

Out-of-process signals also available:

```text
python -m src.desk_ops --continuous-pause --paper-journal <path>
python -m src.desk_ops --continuous-resume --paper-journal <path>
python -m src.desk_ops --continuous-stop --paper-journal <path>
```

---

## 4. Normal operator dependency path

No manual `LivePaperDeps` construction.

Non-secret files:

| Input | Flag |
|-------|------|
| Owner `PAPER_LIVE_DATA` DeskConfig | `--desk-config` |
| Completed underlying bars | `--completed-bars` (synthetic sources **refused**) |
| Contract-matched ManualStop | `--manual-stop` |
| Optional target | `--target` |
| Collector JSONL | `--collector-status-log` |
| SQLite journal | `--paper-journal` |
| Confirm | `--confirm-live-market-data-paper` |

Missing files → explicit `missing_dependencies:…` / refuse admissions/start.

Production options factory remains available for an approved live session; M16.3 did **not** invoke it.

---

## 5. Exact startup / shutdown (local app)

### Start UI (offline-safe bind; START still needs inputs + confirm)

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.live_paper_app_main ^
  --confirm-live-market-data-paper ^
  --paper-journal C:\path\to\paper_session.sqlite ^
  --desk-config C:\path\to\desk_config.json ^
  --completed-bars C:\path\to\completed_bars.json ^
  --manual-stop C:\path\to\manual_stop.json ^
  --collector-status-log C:\path\to\nifty_collector_status.jsonl ^
  --bind 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/` → **START**.

### Stop

UI **STOP**, or Ctrl+C in the app process, or `--continuous-stop`.

Confirm `shutdown=complete` / `orders_placed=0`. Open PAPER positions may remain OPEN.

---

## 6. Six-hour continuous-session readiness

- App uses `ContinuousSession` loop (not smoke duration).  
- Default `session_end = clock_start + 6 hours` (operator STOP still authoritative).  
- Pause/resume/recovery flags preserved.  

**Not claimed:** six-hour live endurance. That requires an approved market session.

---

## 7. Focused tests

```text
.\.venv\Scripts\python.exe -B -m unittest tests.test_m16_3_live_paper_app -v
```

**15/15 passed** (mocked factories + temp SQLite + local HTTP).

Covered: startup/shutdown, ownership, START/PAUSE/RESUME/STOP, duplicate start, UI refresh, UI failure, feed-health admission block, stale data, pause monitoring, position preservation, JSON composition, missing deps, no synthetic/confirm/connect gates, no broker orders, resume blocked when options unhealthy.

**Evidence class: mocked — not live.**

---

## 8. Files changed

| File | Role |
|------|------|
| `src/desk_ops/live_paper_app.py` | Application + controls + snapshot |
| `src/desk_ops/live_paper_app_server.py` | Local HTTP UI |
| `src/desk_ops/live_paper_app_main.py` | Entry |
| `src/desk_ops/owner_inputs.py` | Non-secret JSON loaders |
| `src/desk_ops/live_paper_operator.py` | Path-based owner inputs |
| `src/desk_ops/continuous.py` | Pause signal helpers |
| `src/desk_ops/cli.py` | `--continuous-pause` / `--continuous-resume` |
| `src/options_paper/sqlite_repository.py` | `check_same_thread=False` for in-process UI+loop |
| `tests/test_m16_3_live_paper_app.py` | Focused tests |
| `M16_3_FIRST_USABLE_TRADING_APPLICATION_REPORT.md` | This report |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` | Updated |

---

## 9. Operator-supplied prerequisites

1. Written owner approval for the calendar session.  
2. Complete `--desk-config` JSON (`environment=PAPER_LIVE_DATA`).  
3. `--completed-bars` JSON with **non-synthetic** completed NIFTY bars.  
4. `--manual-stop` JSON matched to intended contract when admits are desired.  
5. Healthy `--collector-status-log` JSONL.  
6. Dedicated `--paper-journal` SQLite path.  
7. `--confirm-live-market-data-paper`.  
8. For genuine live quotes: stored Kite session + separate approval to enable transport connect (still off by default).

---

## 10. Still blocking the first genuine live-data PAPER session

1. No live Kite connection executed in M16.3.  
2. Transport `connect` remains disabled (`connect_on_start=false`).  
3. Production options factory not exercised offline.  
4. Completed bars must be supplied as files until a live bar poller is approved/wired.  
5. Market must be open with fresh CE+PE after any reconnect (M13).  
6. Six-hour endurance unproven.  
7. Owner must approve the live calendar session explicitly.

---

## 11. Acceptance mapping

| Criterion | Status |
|-----------|--------|
| Local application launches | Met (stdlib UI) |
| Dashboard reflects runtime state | Met |
| Market analysis / candidates visible | Met |
| PAPER lifecycle visible | Met |
| START/PAUSE/RESUME/STOP via existing runtime | Met |
| Normal operator path documented / usable | Met (JSON paths; no `LivePaperDeps`) |
| Missing deps refuse safely | Met |
| No synthetic production fallback | Met |
| Risk/safety gates intact | Met |
| Focused tests pass | Met |
| Live operational proof | **Not claimed** |

---

## 12. Stop

M16.3 complete. Do not connect to Kite, do not start a live PAPER session, do not begin M17 from this report alone.
