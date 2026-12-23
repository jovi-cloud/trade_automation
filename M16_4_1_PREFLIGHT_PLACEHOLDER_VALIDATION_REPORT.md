# M16.4.1 — Preflight Placeholder Validation Defect

**Verdict: FIXED (offline validation + focused tests)**  
**Date:** 2026-12-16  
**Scope:** Reject unmodified templates / placeholders in offline preflight  
**Not done:** Kite connect, collector start, live PAPER, owner value invention, Git

---

## 1. Root cause (verified)

Operator files under `config/operator/` were **unmodified copies** of `config/operator_templates/`:

| File | Defect content accepted before fix |
|------|-------------------------------------|
| `desk_config.json` | Same numbers as template; `_documentation` still `TEMPLATE ONLY`; no owner approval gate |
| `completed_bars.json` | One bar; `source=REPLACE_WITH_APPROVED_SOURCE`; open `2030-01-04…` (future vs 2026-12-16) |
| `manual_stop.json` | `contract_symbol=REPLACE_WITH_NIFTY_OPTION_TRADINGSYMBOL`; future `set_at` |
| Collector log | Missing (correctly FAIL) |

**Why PASS happened:**

1. `load_desk_config_json` only checked `PAPER_LIVE_DATA` + completeness + risk-in-bounds. Template numerics satisfied that. `_documentation` was ignored.  
2. `load_completed_bars_json` only forbade *synthetic* sources. `REPLACE_WITH_APPROVED_SOURCE` is not synthetic, so it loaded.  
3. Stale-bar preflight used `age = now - timestamp`. A **future** timestamp yields **negative** age, which failed the “too stale” branch and fell through to **PASS**.  
4. `load_manual_stop_json` only required non-empty strings / parseable decimals / timezone-aware `set_at`. Placeholder symbols and future `set_at` were accepted.  
5. Overall FAIL still occurred only because collector status was missing — but desk / bars / stop incorrectly reported **PASS**, which is unsafe operator signal.

**Fact vs assumption:** Files inspected matched templates byte-for-byte aside from path usage. No owner-approved values were present.

---

## 2. Corrections

In `src/desk_ops/owner_inputs.py` and `src/desk_ops/operator_preflight.py`:

| Rule | Behaviour |
|------|-----------|
| Template documentation | `_documentation` containing `TEMPLATE ONLY` / placeholder fragments → **FAIL** |
| Desk approval gate | `"owner_approved": true` required; `false` / missing → **FAIL** |
| Placeholder strings | `REPLACE_WITH_…`, `PLACEHOLDER`, etc. refused in required string fields |
| Bar sources | Only `kite_historical` / `kite_websocket`; synthetic + placeholders + other labels refused |
| Bar usability | Default minimum **12** completed bars; single bar insufficient |
| Future timestamps | Bar open and ManualStop `set_at` must not be after the validation clock |
| ManualStop | All fields required; positive premium; timezone-aware `set_at`; real contract symbol |
| Operational vs syntactic | New check `operational_vs_syntactic` — placeholders / unusable inputs → **FAIL**; blocks overall PASS |

Templates updated to document `owner_approved` and supported sources. **Operator config values were not rewritten** to manufacture a PASS.

---

## 3. Tests

```text
.\.venv\Scripts\python.exe -B -m unittest tests.test_m16_4_1_preflight_placeholder_validation tests.test_m16_4_operator_preflight -v
```

**22/22 passed** (11 new M16.4.1 + 11 updated M16.4).

Covered: exact template-evidence FAIL, placeholder source, future bars, single-bar insufficiency, unsupported source, placeholder contract, future stop, missing `owner_approved`, template documentation, legitimate PASS path, naive timestamp.

---

## 4. What the owner must genuinely supply

1. **`desk_config.json`** — Owner-chosen PAPER_LIVE_DATA limits and matching bounds; remove `TEMPLATE ONLY` docs; set `owner_approved: true` only after written approval of those exact limits.  
2. **`completed_bars.json`** — ≥12 completed NIFTY bars from a real supported source (`kite_historical` or `kite_websocket`), timezone-aware timestamps not in the future, `is_complete: true`. Do not invent OHLC.  
3. **`manual_stop.json`** — Exact NFO `contract_symbol` intended for admission; owner `stop_premium` (must later sit below live entry); `source`; fresh timezone-aware `set_at` (not future).  
4. **Collector status JSONL** — Still required; still live/approval-gated to produce (unchanged blocker).  
5. Live gates remain **NOT_VERIFIED** offline (token validity, options feed, M13, calendar approval, six-hour endurance).

---

## 5. Files touched

| File | Role |
|------|------|
| `src/desk_ops/owner_inputs.py` | Placeholder / source / future / min-bars / owner_approved gates |
| `src/desk_ops/operator_preflight.py` | Future-age FAIL; operational_vs_syntactic; pass `now` into loaders |
| `config/operator_templates/*.json` | Document gates (still fail if copied unmodified) |
| `tests/test_m16_4_1_preflight_placeholder_validation.py` | Regression for reported evidence |
| `tests/test_m16_4_operator_preflight.py` | Valid fixtures updated for new rules |
| `tests/test_m16_3_live_paper_app.py` | Loader fixture alignment (`owner_approved`, `kite_historical`) |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` | §4.0 M16.4.1 operator notes |
| `M16_4_1_PREFLIGHT_PLACEHOLDER_VALIDATION_REPORT.md` | This report |

---

## 6. Stop

M16.4.1 complete. No Kite connection, no collector start, no PAPER session, no broker orders, no production DB writes, no secret inspection, no Git operations. Do not start another milestone from this report alone.
