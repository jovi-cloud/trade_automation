# L9 Research Index: NIFTY Strategy Hypothesis & Backtesting Programme

**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`) | L8 Closed ([L8_RESEARCH_INDEX.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_RESEARCH_INDEX.md))  
**Programme Status:** **CLOSED (L9.5)** — Zero strategies promoted; `src/backtest/` preserved as research infrastructure

---

## 1. L9 Stage & Deliverable Index

| Stage | Scope | Deliverable | Key Outcome |
|---|---|---|---|
| **L9.1** | Existing System Audit & Strategy Hypothesis Register | [L9_1_EXISTING_SYSTEM_AUDIT_AND_STRATEGY_HYPOTHESIS_REGISTER.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L9_1_EXISTING_SYSTEM_AUDIT_AND_STRATEGY_HYPOTHESIS_REGISTER.md) | Audited `src/` (`0` backtesting modules); defined `L9-H-01`–`L9-H-07` |
| **L9.2** | Deterministic NIFTY Index Backtesting Engine | [L9_2_DETERMINISTIC_NIFTY_BACKTEST_ENGINE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L9_2_DETERMINISTIC_NIFTY_BACKTEST_ENGINE.md) | Built isolated `src/backtest/` + `tests/test_backtest_engine.py` |
| **L9.3** | Controlled Exploratory & Confirmation Backtesting (`H-01`–`H-04`) | [L9_3_CONTROLLED_NIFTY_STRATEGY_BACKTESTING.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L9_3_CONTROLLED_NIFTY_STRATEGY_BACKTESTING.md) | `H-03` falsified; `H-01`/`H-04` mixed; `H-02` flagged for outlier check |
| **L9.4** | `L9-H-02` Robustness, Outlier & Stability Analysis | [L9_4_NIFTY_H02_ROBUSTNESS_AND_OUTLIER_ANALYSIS.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L9_4_NIFTY_H02_ROBUSTNESS_AND_OUTLIER_ANALYSIS.md) | Top-10 sessions account for >100% of `H-02` profit; downgraded |
| **L9.5** | Final Programme Closure & Archive | [L9_FINAL_PROGRAMME_CLOSURE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L9_FINAL_PROGRAMME_CLOSURE.md) | Formal L9 closure; operational desk programme recommended |

---

## 2. Preserved Backtesting Infrastructure & Tests
- **Source Package:** `src/backtest/` (`__init__.py`, `exceptions.py`, `models.py`, `data_loader.py`, `costs.py`, `risk.py`, `execution.py`, `metrics.py`, `strategies.py`, `engine.py`)
- **Test Suite:** [test_backtest_engine.py](file:///c:/Users/jovin/Projects/ai_trading_desk/tests/test_backtest_engine.py) (`8/8` passed in `0.083s`)

---

## 3. Preserved Datasets & Experiment Artifact References
- **`5m` Exploratory (`2024–2025`):** `nifty-5m-8f0144920a769546` (`36,912` rows)
- **`5m` Confirmation (`2026-01-01`–`2026-12-09`):** `nifty-5m-f9968da35afa149a` (`17,250` rows)
- **`1m` Annual Partitions:** `NIFTY_1M_2024` (`nifty-1m-9d0027775766df28`, `91,869`), `NIFTY_1M_2025` (`nifty-1m-75a409d85d0e45e6`, `92,685`), `NIFTY_1M_2026` (`nifty-1m-112e77b381f6c5e2`, `86,250`)
- **Experiment Outputs:** Stored in `scratch/l8_4_workspace/l9_3_results.json` and `scratch/l8_4_workspace/l9_4_results.json` with SHA-256 `config_hash` and `result_fingerprint` per run.
