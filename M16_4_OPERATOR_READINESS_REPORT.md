# M16.4 — Operator Readiness for First Live-Data PAPER Session

**Verdict: PASS (offline preparation + mocked/isolated tests)**  
**Date:** 2026-12-16  
**Scope:** Offline preflight, non-secret templates, Windows launch helpers, runbook  
**Not proven:** Live Kite connect, live-data PAPER session, six-hour endurance, token validity

Product direction unchanged: Windows autonomous NIFTY trading workstation long-term; this milestone only prepares the existing engine for a future controlled live-data PAPER session.

---

## 1. Prerequisite audit (facts vs assumptions)

| Prerequisite | Offline status | Notes |
|--------------|----------------|-------|
| Owner `PAPER_LIVE_DATA` DeskConfig JSON | **Verifiable** | Load + completeness + risk within bounds |
| Kite authentication / session file | **Path only** | File presence PASS/FAIL; contents never read → validity **NOT_VERIFIED** |
| Live options feed connection | **NOT_VERIFIED** | Requires approved connect |
| Non-synthetic completed NIFTY bars | **Verifiable** | JSON load; synthetic sources FAIL |
| Collector status log | **Partially verifiable** | File present, recent mtime, healthy hint; runtime `observe()` still authoritative at START |
| Reconciliation live status | **NOT_VERIFIED** | Not queried offline |
| Contract-matched ManualStop | **Verifiable** | JSON load of required fields |
| PAPER journal / ownership | **Verifiable** | SQLite create/inspect; ownership established only at START |
| M13 CE/PE freshness | **NOT_VERIFIED** | Requires live quotes |
| Transport connect gate | **PASS by design** | Remains disabled unless separately approved |
| Broker LIVE | **PASS by design** | Disabled |
| Written calendar approval | **NOT_VERIFIED** | Human |
| Six-hour endurance | **NOT_VERIFIED** | Unproven |

---

## 2. Offline preflight command

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.operator_preflight_main ^
  --paths-file config\operator\launch_paths.json
```

Or:

```text
scripts\run_operator_preflight.bat
```

- Prints `PASS` / `FAIL` / `NOT_VERIFIED` per check with corrective text.  
- Overall `FAIL` if any check is `FAIL` (exit code 3).  
- Never connects to Kite, never starts runtime, never admits trades, never prints secrets.

---

## 3. Operator setup (simplified)

### Templates (non-secret)

Copy from `config/operator_templates/` into `config/operator/`:

| Template | Copy to |
|----------|---------|
| `desk_config.PAPER_LIVE_DATA.template.json` | `config/operator/desk_config.json` |
| `completed_bars.template.json` | `config/operator/completed_bars.json` |
| `manual_stop.template.json` | `config/operator/manual_stop.json` |
| `launch_paths.template.json` | `config/operator/launch_paths.json` |

Replace template numbers/symbols with **owner-approved** values. Do not put API keys or tokens in these files.

### Launch local application (no auto-trade)

```text
scripts\launch_nifty_paper_desk.bat
```

Or:

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.live_paper_app_main ^
  --confirm-live-market-data-paper ^
  --paths-file config\operator\launch_paths.json ^
  --bind 127.0.0.1 --port 8765
```

Open `ui_url`. **START only after** written approval + market open + preflight PASS (and live gates when separately authorised).

### Pause / resume / stop

UI buttons, or:

```text
python -m src.desk_ops --continuous-pause --paper-journal <path>
python -m src.desk_ops --continuous-resume --paper-journal <path>
python -m src.desk_ops --continuous-stop --paper-journal <path>
```

---

## 4. Safety preserved

- Deterministic risk / M13 / M14 unchanged.  
- ContinuousSession ownership unchanged.  
- PAPER-only; no synthetic bar fallback; connect stays off.  
- No broker orders; no LIVE enablement in this milestone.

---

## 5. Focused tests

```text
.\.venv\Scripts\python.exe -B -m unittest tests.test_m16_4_operator_preflight -v
```

**11/11 passed.**

Covered: valid offline checks, missing deps, invalid environment, risk bounds, synthetic/empty bars, manual stop, collector failures, journal inspect, CLI fail-closed output, paths-file CLI.

---

## 6. Files changed

| File | Role |
|------|------|
| `src/desk_ops/operator_preflight.py` | Offline preflight engine |
| `src/desk_ops/operator_preflight_main.py` | CLI entry |
| `src/desk_ops/live_paper_app_main.py` | `--paths-file` support |
| `config/operator_templates/*` | Non-secret templates |
| `config/operator/.gitkeep` | Operator config directory |
| `scripts/launch_nifty_paper_desk.bat` | UI launcher (no Kite/auto-start) |
| `scripts/run_operator_preflight.bat` | Preflight launcher |
| `tests/test_m16_4_operator_preflight.py` | Focused tests |
| `M16_4_OPERATOR_READINESS_REPORT.md` | This report |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` | Updated |

---

## 7. Exact remaining human-supplied prerequisites

1. Written owner approval for the specific calendar session.  
2. Owner-approved `desk_config.json` (not template placeholders).  
3. Non-synthetic fresh `completed_bars.json` (or approved live bar source later).  
4. Contract-matched `manual_stop.json` when admissions are intended.  
5. Healthy collector writing `collector_status_log`.  
6. Stored Kite session file present **and** valid (validity only at approved connect).  
7. Separate approval to enable transport connect (still off by default).  
8. Market open; M13 fresh CE+PE after any reconnect.  
9. Dedicated SQLite paper journal path.  
10. Acceptance that six-hour endurance is still unproven until a live session completes.

---

## 8. Stop

M16.4 complete. Do not connect to Kite, do not start a live-data PAPER session, do not begin another milestone from this report alone.
