# QORVEX — CURSOR START HERE

> **MANDATORY INSTRUCTION:** Read the entire QORVEX handover package in `docs/handover/` before proposing or implementing any changes.

## 1. What QORVEX Is

**QORVEX** is an AI-assisted, deterministic **NIFTY Institutional Market Intelligence and Trading Desk** built in Python (`3.13.7`), PySide6 / PyQtGraph, SQLite WAL, and PostgreSQL (`18`) at `C:\Users\jovin\Projects\ai_trading_desk`.

It is transitioning from Antigravity IDE to Cursor IDE at an active, healthy engineering state.

## 2. Long-Term Objective

QORVEX is evolving from an index-only deterministic trading desk into an institutional-grade NIFTY Market Research & Intelligence Platform capable of:
1. Observing genuine NIFTY 50 index market data, macro releases, sector leadership, volatility, and constituent breadth.
2. Classifying market regimes and evaluating deterministic setups without look-ahead bias or fabricated data.
3. Preserving full auditability, tamper-evident decision history, and strict deterministic risk governance.
4. Eventually supporting forward-looking conditional scenario analysis, historical analogue research, and broker-authorised execution (strictly gated until explicit owner and Zerodha/exchange approvals).

## 3. Current Development Stage

- **Completed:** Core Desktop UI (Pages 01–10), Independent Background Paper Engine (`127.0.0.1:8765`), Compliance & Audit Infrastructure (P3–P7), Deterministic Market Regime Intelligence (`A2.1` / `A2.2`), Institutional Research & Knowledge Library (`M1` / `M1.2`), Data Foundation & CSV Audit (`M2.0` / `M2.0.1`), Official Macroeconomic Data Foundation (`M2.1` / `M2.1.1`), Institutional Sector Intelligence Foundation (`M2.2`), and India VIX & Institutional Volatility Research Foundation (`M2.3` — **PASS WITH LIMITATIONS**).
- **Immediate Next Milestone:** **`M2.4: NIFTY Breadth and Constituent Participation Foundation`** (do NOT start until the owner explicitly instructs you to begin).

## 4. Critical Safety Restrictions (Non-Negotiable)

- `REAL_EXECUTION_AVAILABLE = False`
- `order_mutation_enabled() = False`
- `config/operator/desk_config.json` SHA-256 must remain `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`.
- **NFO / options access is NOT available.** Operate in **NIFTY INDEX-ONLY MODE**; never fabricate option chains, Greeks, premiums, or fills.
- **Preserve all uncommitted work:** The repository intentionally holds extensive uncommitted tracked and untracked work. Never run `git reset`, `git clean`, `git checkout --`, `git stash`, or stage/commit/push without explicit owner instruction.
- **Do not** restart running services (Paper Engine, Collector, Desktop UI, PostgreSQL) or delete lock files unnecessarily.

## 5. Reading Order for Cursor

Read every file in `docs/handover/` in this order:
1. [`CURSOR_START_HERE.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/CURSOR_START_HERE.md)
2. [`QORVEX_MASTER_PROJECT_CONTEXT.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_MASTER_PROJECT_CONTEXT.md)
3. [`QORVEX_ARCHITECTURE_AND_MODULE_MAP.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_ARCHITECTURE_AND_MODULE_MAP.md)
4. [`QORVEX_MILESTONE_AND_ROADMAP_STATUS.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_MILESTONE_AND_ROADMAP_STATUS.md)
5. [`QORVEX_INSTITUTIONAL_INTELLIGENCE_ROADMAP.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_INSTITUTIONAL_INTELLIGENCE_ROADMAP.md)
6. [`QORVEX_SAFETY_AND_GOVERNANCE_RULES.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_SAFETY_AND_GOVERNANCE_RULES.md)
7. [`QORVEX_DATA_SOURCES_AND_RESEARCH_METHODOLOGY.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_DATA_SOURCES_AND_RESEARCH_METHODOLOGY.md)
8. [`QORVEX_TESTING_AND_VALIDATION_RECORD.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/QORVEX_TESTING_AND_VALIDATION_RECORD.md)
9. [`CURSOR_DEVELOPMENT_RULES.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/CURSOR_DEVELOPMENT_RULES.md)
10. [`CURSOR_FIRST_TASK_M2_4.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/CURSOR_FIRST_TASK_M2_4.md)
11. [`CURSOR_INITIAL_MESSAGE.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/CURSOR_INITIAL_MESSAGE.md)

## 6. How Cursor Should Continue

1. Onboard in read-only mode using [`CURSOR_INITIAL_MESSAGE.md`](file:///C:/Users/jovin/Projects/ai_trading_desk/docs/handover/CURSOR_INITIAL_MESSAGE.md).
2. Inspect `git status --short --untracked-files=all` before every task.
3. Work milestone-by-milestone with explicit acceptance criteria, deterministic tests using `.\.venv\Scripts\python.exe -m unittest`, and strict stop conditions.
