# L8 Research Index: NIFTY Market Behaviour Discovery Programme

**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)  
**Programme Status:** **CLOSED (L8.13)** — Tier 1 & Core Tier 2 Complete; D8 & Tier 3 D9–D12 Formally Blocked

---

## Stage & Deliverable Index

| Stage | Scope / Question ID | Deliverable | Protocol ID(s) | Execution ID(s) | Final Verdict / Status |
|---|---|---|---|---|---|
| **L8.0** | Architecture & Programme Plan | [L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_0_RESEARCH_PROGRAMME_ARCHITECTURE.md) | `—` | `—` | **Approved** |
| **L8.1** | Initial DB Audit & Question Catalogue | [L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1_NIFTY_RESEARCH_QUESTION_CATALOGUE.md) | `—` | `—` | **Approved** |
| **L8.1A** | Calendar Verification & Backfill Plan | [L8_1A_CALENDAR_AND_BACKFILL_PLAN.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1A_CALENDAR_AND_BACKFILL_PLAN.md) | `—` | `—` | **Approved** |
| **L8.1B** | Verified 2024–2026 Calendar & Readiness | [L8_1B_VERIFIED_CALENDAR_AND_BACKFILL_READINESS.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1B_VERIFIED_CALENDAR_AND_BACKFILL_READINESS.md) | `—` | `—` | **Approved** |
| **L8.1C** | NSE Calendar Evidence Resolution | [L8_1C_NSE_CALENDAR_EVIDENCE_RESOLUTION.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1C_NSE_CALENDAR_EVIDENCE_RESOLUTION.md) | `—` | `—` | **Approved** |
| **L8.1D** | NSE Calendar Provenance Update | [L8_1D_NSE_CALENDAR_PROVENANCE_UPDATE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_1D_NSE_CALENDAR_PROVENANCE_UPDATE.md) | `—` | `—` | **Approved** |
| **L8.2** | Phase 1 `5m` Historical Backfill | [L8_2_PHASE1_5M_BACKFILL_REPORT.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_2_PHASE1_5M_BACKFILL_REPORT.md) | `—` | `—` | **Complete (`54,162` rows)** |
| **L8.2A** | Phase 1 Coverage Exceptions Audit | [L8_2A_PHASE1_COVERAGE_EXCEPTIONS_AUDIT.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_2A_PHASE1_COVERAGE_EXCEPTIONS_AUDIT.md) | `—` | `—` | **Approved** |
| **L8.2B** | `2024-11-20` Holiday Fix & Phase 2 Plan | [L8_2B_CALENDAR_CORRECTION_AND_PHASE2_READINESS.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_2B_CALENDAR_CORRECTION_AND_PHASE2_READINESS.md) | `—` | `—` | **Approved** |
| **L8.3** | Phase 2 `1m` Historical Backfill | [L8_3_PHASE2_1M_BACKFILL_REPORT.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_3_PHASE2_1M_BACKFILL_REPORT.md) | `—` | `—` | **Complete (`270,804` rows)** |
| **L8.4** | `L8-Q-D1-01` (Session Drift, `5m`) | [L8_4_FIRST_CONTROLLED_RESEARCH_EXPERIMENT.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_4_FIRST_CONTROLLED_RESEARCH_EXPERIMENT.md) | `proto_l8_q_d1_01` `v1` | `exec_b096d28bf117`, `exec_6aae3848989d` | **Null / No Unconditional Drift** |
| **L8.5** | `L8-Q-D2-01` (Time-of-Day Range, `5m`) | [L8_5_TIME_OF_DAY_RANGE_PROFILE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_5_TIME_OF_DAY_RANGE_PROFILE.md) | `proto_l8_q_d2_01` `v1` | `exec_864642aa48f9`, `exec_f69d2c5e3c1a` | **Supported (`B1` `+70–83%`)** |
| **L8.6** | `L8-Q-D4-01` (Bar-Range Dist., `1m`/`5m`) | [L8_6_BAR_RANGE_DISTRIBUTION.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_6_BAR_RANGE_DISTRIBUTION.md) | `proto_l8_q_d4_01_1m` `v1`, `proto_l8_q_d4_01_5m` `v1` | `exec_54d85c95625d`, `exec_4d8441d858ad`, `exec_e464175b0843`, `exec_0cb887c5ccca`, `exec_6e701ad30c10` | **Supported (Skew/Clustering) / Mixed** |
| **L8.7** | `L8-Q-D7-01` (Body-to-Range Ratio, `1m`/`5m`) | [L8_7_BODY_TO_RANGE_RATIO.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_7_BODY_TO_RANGE_RATIO.md) | `proto_l8_q_d7_01_1m` `v1`, `proto_l8_q_d7_01_5m` `v1` | `exec_8703205def44`, `exec_d4ee49cdb48b`, `exec_e9c4b297f690`, `exec_ef625f0e5b05`, `exec_c5a3f4b6c22e` | **Supported (`1m > 5m`) / Mixed** |
| **L8.8** | Tier 1 Consolidation, Anomaly & Tier 2 Plan | [L8_8_TIER1_CONSOLIDATION_AND_TIER2_PLANNING.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_8_TIER1_CONSOLIDATION_AND_TIER2_PLANNING.md) | `—` | `—` | **Approved** |
| **L8.9** | `L8-Q-D3-01` (Opening 30m Range Share, `5m`) | [L8_9_OPENING_30M_RANGE_SHARE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_9_OPENING_30M_RANGE_SHARE.md) | `proto_l8_q_d3_01_clean` `v1` | `exec_f2d6d5fb6535`, `exec_894dcac138fd` | **Supported (`~52–54%` share)** |
| **L8.10** | `L8-Q-D7-02` (Narrow-Body Transitions, `1m`/`5m`) | [L8_10_CANDLE_TRANSITION_RESEARCH.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_10_CANDLE_TRANSITION_RESEARCH.md) | `proto_l8_q_d7_02_1m` `v1`, `proto_l8_q_d7_02_5m` `v1` | `exec_3f4330d0d5f3`, `exec_240684b329e4`, `exec_20b325dc6a6e`, `exec_04f00bf209fe`, `exec_d91fbc1b2787` | **Null / Not Supported** |
| **L8.11** | `L8-Q-D6-01` (3-Bar Persistence vs Reversal, `5m`) | [L8_11_DIRECTIONAL_PERSISTENCE_VS_REVERSAL.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_11_DIRECTIONAL_PERSISTENCE_VS_REVERSAL.md) | `proto_l8_q_d6_01` `v1` | `exec_bab387b0f7ac`, `exec_0a8195ff2183` | **Mixed / Practically Null** |
| **L8.12** | `L8-Q-D5-01` (Fwd 6-Bar Range Expansion, `5m`) | [L8_12_FORWARD_RANGE_EXPANSION_CONTRACTION.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_12_FORWARD_RANGE_EXPANSION_CONTRACTION.md) | `proto_l8_q_d5_01` `v1` | `exec_1d0717c3f8b5`, `exec_d06be9d4512e` | **Supported (`d = 0.92` vs ctrl)** |
| **L8.13** | Final Programme Synthesis & Closure | [L8_13_FINAL_PROGRAMME_SYNTHESIS_AND_CLOSURE.md](file:///c:/Users/jovin/Projects/ai_trading_desk/docs/research/L8_13_FINAL_PROGRAMME_SYNTHESIS_AND_CLOSURE.md) | `—` | `—` | **Programme Closed** |
