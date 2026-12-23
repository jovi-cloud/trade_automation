# QORVEX Milestone & Roadmap Status

Status classifications: `COMPLETED`, `COMPLETED WITH LIMITATIONS`, `IN PROGRESS`, `NOT STARTED`, `BLOCKED`, `DEFERRED`.

| Milestone | Objective | Status | Main Files | Tests Reported | Limitations / Deferred / Dependencies |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M0** | Institutional Market Intelligence Architecture & Capability Audit | `COMPLETED` | `docs/research/M0_*.md` | Verification audit | Audit-only baseline; preserved across M0.1. |
| **M1** | Institutional Research & Knowledge Library | `COMPLETED` | `src/knowledge_library/`, `requirements-knowledge.txt` | Verified in M1 & M1.2 | Standalone SQLite WAL; `pypdf==5.9.0`. |
| **M1.1 / M1.2** | Knowledge Library Audit & Reliability Corrections | `COMPLETED` | `src/knowledge_library/governance.py`, `tests/test_m1_2_reliability.py` | 36/36 regression tests | Atomic `BEGIN IMMEDIATE` withdrawal & WAL retry. |
| **M2.0** | Institutional Market Data Foundation Audit | `COMPLETED` | `docs/research/M2_0_*.md` | Audit-only | Identified missing VIX, sector, breadth, macro data. |
| **M2.0.1** | Historical Data Integrity & Permission Gate Audit | `COMPLETED WITH LIMITATIONS` | `docs/research/M2_0_1_DATA_INTEGRITY_AND_PERMISSION_GATE.md` | 77/77 validation | Candidate CSV (`204,167` rows) has `volume=0` & `UNKNOWN` licensing; kept isolated. |
| **M2.1** | Official Macroeconomic Data Foundation | `COMPLETED WITH LIMITATIONS` | `src/macro_data/`, `tests/test_m2_1_macro_data.py` | 7/7 focused, 35/35 regression | Live US Treasury verified; EIA requires `EIA_API_KEY`; RBI/MoSPI fail closed until configured. |
| **M2.1.1** | Macro Data Reliability & Temporal Integrity Audit | `COMPLETED WITH LIMITATIONS` | `tests/test_m2_1_1_macro_audit.py`, `docs/research/M2_1_1_MACRO_RELIABILITY_AUDIT.md` | 12/12 focused, 35/35 regression | `EiaCrudeOilAdapter.fetch_live()` hardcodes `RBRTE` & `length=30`. |
| **M2.2** | Institutional Sector Intelligence Foundation | `COMPLETED WITH LIMITATIONS` | `src/sector_intelligence/`, `tests/test_m2_2_sector_intelligence.py` | 5/5 focused, 40/40 regression | Live/historical NSE sector ingestion blocked (`PENDING_ZERODHA` / commercial license). |
| **M2.3** | India VIX & Institutional Volatility Research Foundation | `COMPLETED WITH LIMITATIONS` (**PASS WITH LIMITATIONS**) | `src/volatility_research/`, `tests/test_m2_3_volatility_research.py` | 5/5 focused, 45/45 regression | See M2.3 limitations below. |
| **M2.4** | NIFTY Breadth & Constituent Participation Foundation | `NOT STARTED` | — | — | Immediate next milestone (do not start without owner instruction). |
| **M2.5** | Reproducible Dataset Builder & Quality Certification | `NOT STARTED` | — | — | Depends on M2.1–M2.4. |
| **M2.6** | Unified Institutional Intelligence Integration | `NOT STARTED` | — | — | Depends on M2.5. |
| **M3** | Historical Intelligence Lab | `NOT STARTED` | — | — | Depends on M2.5–M2.6. |
| **NFO / Options** | Live Options Chain, Greeks, PCR, Execution | `DEFERRED` | `src/options_engine/`, `src/options_paper/` | — | Blocked until owner enables NFO with Zerodha & authorises execution. |

## M2.3 Explicit Limitations (`PASS WITH LIMITATIONS`)

1. No genuine India VIX observations currently exist in the two PostgreSQL databases (`trading_desk`, `nifty_market_ops`).
2. Zerodha Kite Connect storage and historical replay permissions remain unconfirmed (`AVAILABLE_PERMISSION_UNCONFIRMED`, `PENDING_ZERODHA`).
3. NSE public website access does not authorise automated scraping or permanent storage.
4. Commercial NSE Indices historical data requires a paid subscription (`PAID_SUBSCRIPTION_REQUIRED`).
5. Synthetic fixtures (`SYNTHETIC_TEST_FIXTURE`) are strictly separated and are not genuine market observations.
