# QORVEX M0: Dependency-Aware Implementation Roadmap (M1–M9)

Prioritises achievable work using **existing authorised NIFTY index data** first; defers NFO-dependent microstructure until Zerodha enables NFO.

```mermaid
flowchart TD
    M1["M1: Regime v1.1 & Price Structure (1h/1d + Sideways/Vol Fix)"] --> M2["M2: Labelled Quant Research & Hypothesis Registry"]
    M1 --> M3["M3: NSE Sector & Index Breadth (Kite Index/Constituents)"]
    M2 --> M4["M4: Research & Knowledge Library"]
    M3 --> M5["M5: Macro & Global Drivers (Official Feeds)"]
    M1 & M2 & M3 & M4 & M5 --> M6["M6: Unified Deterministic Analyst & Report Store"]
    M6 --> M7["M7: LLM Synthesis Layer (Read-Only Prose)"]
    M6 --> M8["M8: QORVEX UI Research & Intelligence Workspace"]
    M8 --> M9["M9: Microstructure & Options Intelligence (Gated on NFO)"]
```

| Milestone | Objective & Deliverable | Modules Affected | Dependencies | Est. Effort | Explicit Stop Condition |
|---|---|---|---|---|---|
| **M1** | Price Structure & Regime v1.1 (1h/1d agg, fix `SIDEWAYS_RANGE` & `VOL_EXPANSION`, `STALE_BULLISH` separation) | `src/market_regime/`, `src/desk_ops/nifty_intelligence.py` | Existing `5m` PG bars | 2–3 days | If `trade_decision_engine` risk gates or PAPER fills change unexpectedly |
| **M2** | Quant Research & Hypothesis Registry (human-verified regime labels, walk-forward stats) | `src/research/`, `src/market_regime/validation.py` | M1 | 2–3 days | If look-ahead leakage is detected |
| **M3** | Breadth & Sector Leadership (NSE sector indices + NIFTY 50 constituent ingestion) | `src/agents/market_sentiment/`, `src/integrations/kite/` | M1 + Kite tokens | 3–4 days | If constituent polling exceeds Kite rate limits |
| **M4** | Research & Knowledge Library (source registry, chunking, epistemic tags, contradictions) | `src/knowledge_library/` (new) | M2 | 3–4 days | If copyrighted/unauthorised sources are requested |
| **M5** | Macro & Global Drivers (official RBI/CPI/FII-DII/global index ingestion + calendar) | `src/macro_intelligence/` (new) | M1 | 2–3 days | If unapproved scraping or paid API is required |
| **M6** | Unified Deterministic Analyst (department bus, conflict handling, calibrated confidence, persistence) | `src/unified_analyst/` (new), `src/desk_ops/` | M1–M5 | 3–4 days | If any department fabricates probabilities or touches execution |
| **M7** | Controlled LLM Synthesis Layer (summarises `DepartmentEvidence` + citations; zero numeric/order authority) | `src/unified_analyst/llm_narrator.py` | M4, M6 | 2 days | If LLM output can alter `OrderAuthorisation` or `RegimeContext` |
| **M8** | QORVEX UI Research & Unified Intelligence Screens (read-only visualization + post-hoc scorecard) | `src/qorvex_ui/`, `src/desk_ops/live_paper_app_server.py` | M6, M7 | 3–4 days | If UI polling mutates decisions or blocks Qt main thread |
| **M9** | Microstructure & Options Volatility Intelligence (L2 depth, IV skew, PCR — **GATED ON NFO**) | `src/options_engine/`, `src/integrations/kite/options_*` | Zerodha NFO approval | 4–5 days | **HARD STOP** until Zerodha enables NFO segment & permissions |
