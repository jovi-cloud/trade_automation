# QORVEX M0: Institutional Market Intelligence Vision

**Scope:** Evolution of QORVEX into an institutional-style **NIFTY Market Research and Intelligence Platform** across 8 analytical departments, strictly separated from execution, risk, and broker orders (`REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`).

## 1. Eight Analytical Departments
1. **NIFTY Price Structure:** Multi-timeframe OHLC structure, swing HH/HL/LH/LL, support/resistance, efficiency ratio.
2. **Market Breadth & Constituent Participation:** NIFTY 50 constituent advance/decline, equal-weight vs cap-weight divergence, F&O breadth.
3. **Sector Leadership & Rotation:** NSE sectoral index relative strength (Bank Nifty, IT, FinNifty, Auto, Pharma, Metals, Energy) & rotation.
4. **Volatility & Market Regimes:** True Range, ATR(5)/ATR(14), expansion/contraction, regime hysteresis, IV/VIX context (when authorised).
5. **Macro-Economic & Global Market Drivers:** RBI policy, India CPI/IIP, US yields/DXY, global indices, FII/DII flows (official/authorised feeds only).
6. **Market Microstructure & Liquidity:** Tick arrival quality, bid-ask spread, order-book depth, intraday volume profile (requires constituent/NFO/depth data).
7. **Historical Quantitative Research:** Causal replay, labelled regime datasets, hypothesis registry, out-of-sample statistical validation.
8. **Unified Evidence-Based Market Interpretation:** Deterministic department evidence aggregation + LLM-assisted structured synthesis (never authorising orders).

## 2. Core Architectural Principles
- **Separation of Concerns:** `Market Data -> Analytical Departments (Deterministic Python) -> Unified Analyst (Evidence + Optional LLM Summary) -> Decision Engine -> Risk Guard -> Execution (Disabled)`.
- **Institutional Research Standards:** Reproducible calculations, zero look-ahead leakage, out-of-sample validation, full source provenance, explicit uncertainty, no fabricated probabilities, and strict separation of index, constituent, futures, and options data.

```mermaid
flowchart LR
    MD["Authorised Market & Macro Data"] --> D1["1. Price Structure"]
    MD --> D2["2. Breadth"]
    MD --> D3["3. Sector Rotation"]
    MD --> D4["4. Volatility & Regime"]
    MD --> D5["5. Macro & Flows"]
    MD --> D6["6. Microstructure"]
    MD --> D7["7. Quant Research"]
    KL["Research & Knowledge Library"] --> UA["8. Unified Evidence Analyst"]
    D1 & D2 & D3 & D4 & D5 & D6 & D7 --> UA
    UA --> DE["Trade Decision Engine (Advisory / Read-Only)"]
    DE -. "Disabled (False)" .-> EX["Broker Execution"]
```
