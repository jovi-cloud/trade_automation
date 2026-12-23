# ENGINEERING DECISIONS

Established product, safety and engineering decisions for the AI NIFTY Trading Desk. Each entry records its source. Decisions marked **Non-negotiable** must not be reversed without explicit owner approval in chat.

Companion files: `CURSOR_START_HERE.md`, `ROADMAP_AND_OPEN_BLOCKERS.md`.

## 1. Product direction

| Decision | Status | Source |
|---|---|---|
| The trading universe is **NIFTY index and NIFTY options**. Do not reintroduce individual stock selection as the primary universe. | **Non-negotiable** | Owner direction, L12 readiness |
| Stock options are out of scope. | **Non-negotiable** | Owner direction (L12.2 readiness request) |

## 2. Trading safety

| Decision | Status | Source |
|---|---|---|
| No autonomous live trading. | **Non-negotiable** | Project rule |
| No broker order placement, live execution or order-related API calls. | **Non-negotiable** | Project rule; S0 probe requirements |
| Paper trading and analysis only. | **Non-negotiable** | Project rule |
| Deterministic risk controls are authoritative. | **Non-negotiable** | Project rule |
| GPT, agents and any model output must not override a deterministic risk decision. | **Non-negotiable** | Project rule |
| Invalid or stale data must not enter trade admission. | **Non-negotiable** | Project rule; L12.2 design |
| Fail closed when essential market data is missing or invalid. | **Non-negotiable** | Project rule; L12.2 design sections 9 and 10 |
| No weakening of risk controls, fail-closed behaviour or the audit trail. | **Non-negotiable** | Standing user instruction |

## 3. Separation of responsibilities

| Decision | Source |
|---|---|
| Market data ingestion supplies validated data. It makes **no** trade-selection decision. | Project rule; L12.2 design section 3 |
| The trading desk evaluates data independently and selects candidates. | Project rule |
| Subscription selection (which contracts to subscribe) is an ingestion default, not a trading strategy. | L12.2 design |
| The desk decides qualification. | L12.2 design |

## 4. Options ingestion (L12.2) parameters

| Decision | Value | Source |
|---|---|---|
| Strike window | ATM ±10 strikes, ATM included, CE and PE both (42 contracts at 50-point step) | O1, design section 8.2 |
| Expiry | Nearest valid, non-expired NIFTY expiry from the validated master. One expiry only. Re-resolved dynamically. Fail closed if none. | O2, design |
| Missing CE or PE on a non-ATM strike | Exclude both sides of that strike. Record it. Status DEGRADED. | U1, design section 9.1 |
| Missing ATM CE or PE | Fail closed for the whole window. | U1 |
| Maximum quote age | 15 seconds, configurable. Stale quotes rejected from admission. | O3, design section 9.2 |
| Book quality (zero tolerance) | Bid present, ask present, bid > 0, ask > 0, ask >= bid. Every rejection recorded with instrument and reason. Invalid quotes never admitted. Never repaired. | Design section 10.1 |
| Coverage reporting | Subscribed coverage and valid-quote coverage reported separately. | Design section 10.2 |
| Non-ATM invalid quote | DEGRADED. | Design section 10.3 |
| ATM invalid quote | Fail closed. | Design section 10.3 |

## 5. Index-first anchoring (S0 probe)

| Decision | Source |
|---|---|
| The market phase takes **no manual anchor**. The authoritative ATM anchor is the first valid, fresh NIFTY 50 index tick from KiteTicker (token 256265). | S0 live-anchor revision, design section 12 |
| A valid tick is full-mode, has a finite positive price, and has an exchange timestamp within 15 s. | Design section 12.1 |
| If no valid index tick arrives within 20 s, the run stops with `INDEX_TICK_TIMEOUT`. No option is subscribed. | Design section 12.2 |
| The manual anchor is allowed **only** in the offline phase, and the result is always DEGRADED and PROVISIONAL. | Design section 11.3 |
| Options are subscribed only after a valid index tick. | Design section 12.1 |

## 6. Time and clock

| Decision | Source |
|---|---|
| The host must be on IST (UTC+05:30) before any market subscription. Otherwise `HOST_TIMEZONE_NOT_IST`. | Design section 11.4 |
| Naive SDK timestamps are read as IST. Naive values in an evidence record are not accepted as receipt times. | Probe design |
| The host clock must be within one second of NTP. | S0 preflight, 2026-12-14 |

## 7. Evidence and measurement

| Decision | Source |
|---|---|
| S0 evidence is written **only** under `.kite/s0/`, which is git-ignored. No command-line option changes the root. | S0 probe design |
| Each run writes to a new folder and never overwrites. | S0 probe design |
| Receipt times are **callback-batch arrival times**. Equal timestamps within a batch are expected. | Owner decision on G1 review |
| End-of-run freshness is **not** the only freshness measure. Packet-silence analysis is also reported. | Owner decision on G1 review |
| A packet gap is **packet silence**, not a confirmed stale quote. Do not call it stale. | Owner decision on G1 review |
| Continuous stale-state monitoring (C) remains **NOT EVIDENCED** until implemented and evidenced. | Owner decision on G1 review |
| Subscription acceptance is **inferred** from received full-mode packets. The SDK gives no server acknowledgement. | S0 design |
| Clean shutdown means closing with code 1000 and observing `on_close`. A reactor stop is not a close. | S0 design |

## 8. Database and data safety

| Decision | Source |
|---|---|
| Production database `trading_desk` is **never** used for tests, paper trading, options persistence or operational writes. | **Non-negotiable.** Standing user instruction; L12.2 O6. |
| The disposable `paper_test` database (127.0.0.1:55432) is the only permitted test target, through `PAPER_L11_TEST_DSN`. | Standing user instruction |
| No silent fallback from a test or paper path to `DB_*` or `.env`. | **Non-negotiable.** Standing user instruction |
| Migrations 006–009 must not be modified. | Standing user instruction |
| Production schemas are not modified in milestone work. | Standing user instruction |
| `src/database/connection.py` and `config/nse_calendar.json` are not modified without approval. | Standing user instruction |
| Do not connect to a database unless explicitly authorised for the task. | Standing user instruction |

## 9. Credentials and secrets

| Decision | Source |
|---|---|
| Never print, read, copy or expose: DSN, password, environment values, API keys, access tokens, `.kite/session.json` contents, account identifiers. | **Non-negotiable.** Standing user instruction |
| Never read `.env` or print its contents. | **Non-negotiable.** Standing user instruction |
| Never ask the user for a password in chat. | Standing user instruction |
| Daily Kite login is performed by the user. | Kite requirement |

## 10. Engineering discipline

| Decision | Source |
|---|---|
| Every milestone has a deliverable, acceptance criteria, tests or measurable evidence, explicit stop conditions, and a clear separation of blockers from deferred enhancements. | Engineering discipline (owner) |
| No claim of completion without evidence. | Owner instruction |
| Fixture and synthetic results are not described as live results. | Owner instruction; evidence-class discipline |
| Documentation-only milestones are avoided unless the owner asks for them. | Engineering discipline |
| No rewriting of working components without justification. No broad refactors unrelated to the milestone. | Engineering discipline |
| Premature architectural complexity is avoided. | Engineering discipline |
| Blockers are separated from deferred enhancements. | Engineering discipline |
| Stop conditions are honoured. Do not start the next milestone without an instruction. | Owner instruction |

## 11. Git and change control

| Decision | Source |
|---|---|
| No commit, stage or push without explicit approval. | **Non-negotiable.** Standing user instruction |
| Do not delete or rename existing files without approval. | Standing user instruction |
| Do not overwrite an existing document without first reporting the conflict. | Handover instruction |
| The frozen baselines are `bf89b0b` (L4), `d679a4b` (L5), `4502356` (L6), `17e3802` (L7). | Release freeze reports |
| L10 commit or tag decision is an owner decision (`ROADMAP_AND_OPEN_BLOCKERS.md`). | L10 closure assessment |

## 12. Operational and live-run controls

| Decision | Source |
|---|---|
| No live market capture without explicit chat approval for the exact command. | Standing user instruction |
| No Kite connection for audit or documentation work. | Handover instruction |
| The S0 probe is read-only: no orders, no database, no persistence. | S0 probe requirements |
| Live runs only in the NSE regular session, on a synchronised clock. | S0 preflight |
| Stop after completing an approved milestone. Do not start the next one. | Owner instruction |
