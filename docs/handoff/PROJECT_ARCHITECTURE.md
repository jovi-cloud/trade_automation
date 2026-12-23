# PROJECT ARCHITECTURE

Architecture, component interactions and data flows. Companion files: `CURSOR_START_HERE.md`, `IMPLEMENTATION_INVENTORY.md` (per-component status), `DATABASE_AND_ENVIRONMENT.md`, `ROADMAP_AND_OPEN_BLOCKERS.md`.

Evidence classes used below: **Code** (read in this audit), **Tested** (a test exists and was run in this audit), **Real-data** (user-run live market evidence), **Historical** (recorded in a report, not re-verified here), **UNVERIFIED**.

## 1. Overall system

```mermaid
flowchart LR
  subgraph Ingestion["Market data ingestion (no trade decisions)"]
    K[Kite Connect REST and WebSocket]
    IDX[NIFTY index feed<br/>live_feed.py, ticks.py]
    OPT[Options feed (S0 probe only)<br/>s0_probe.py]
    CB[Candle builder<br/>candle_builder.py]
    REC[Reconciler and feed health<br/>reconciler.py, feed_health.py]
  end
  subgraph Desk["Trading desk (decisions)"]
    ENG[Options engine<br/>options_engine/]
    RISK[Deterministic risk and sizing<br/>risk/, operational_risk/]
    PAPER[Paper trading and options paper<br/>paper_trading/, options_paper/]
    MON[Monitoring, exits, journal<br/>monitoring/, trade_journal/]
  end
  subgraph Store["Persistence (paper_test only for operations and tests)"]
    PG[(PostgreSQL)]
  end
  K --> IDX --> CB --> REC
  K --> OPT
  REC --> ENG
  ENG --> RISK --> PAPER --> MON
  MON --> PG
  PAPER --> PG
```

**Ownership:** ingestion owns data validity. The options engine owns candidate evaluation. Risk and sizing own the admission decision and can refuse. Paper trading owns simulated execution. Persistence stores results.

**Gaps:** `KiteOptionsFeed.snapshot` is enabled (M12.2) over an injected `OptionsLiveFeed` with O4 multiplier = 1, but live market-hours validation and a desk runtime entry point for live feeds remain open.

## 2. Market data ingestion flow (NIFTY index)

```mermaid
sequenceDiagram
  participant Auth as Kite auth (daily login)
  participant Feed as live_feed.NiftyLiveCollector
  participant WS as KiteTicker (WebSocket)
  participant Tick as ticks.normalize_ticker_packet
  participant CB as candle_builder
  participant Health as feed_health / reconciler
  Auth->>Feed: session (from local token store)
  Feed->>WS: connect, subscribe NIFTY 50 (token 256265)
  WS-->>Feed: packets
  Feed->>Tick: normalise (naive exchange times read as IST)
  Tick->>CB: validated ticks
  CB->>Health: bar completeness and feed status
```

- **Status:** Code, Tested, and **Real-data**. The user ran a 15-minute data-only smoke test (`docs/research/L12_1_KITE_LIVE_FEED_ACTIVATION_READINESS.md`, section 7).
- **Persistence:** `persistence.py` defaults to the production `DB_*` target. It must not be used until a target is approved (see `DATABASE_AND_ENVIRONMENT.md`).

## 3. NIFTY index and options data flow (L12.2)

```mermaid
flowchart TD
  M[NFO instrument master<br/>kite.instruments('NFO')] --> V[validate_master_rows<br/>NIFTY OPT rows only]
  V --> E[resolve_expiry<br/>nearest valid, non-expired]
  E --> I[derive_strike_interval<br/>most common step]
  T[NSE master: NIFTY 50 token 256265] --> S1[Subscribe index, FULL mode]
  S1 --> W{Valid index tick within 20 s?}
  W -- no --> FC1[INDEX_TICK_TIMEOUT<br/>no option subscribed]
  W -- yes --> A[ATM = nearest strike to live tick price]
  A --> SEL[select_window: ATM +/-10, CE and PE<br/>42 contracts or fail closed]
  SEL --> S2[Subscribe 42 options, FULL mode]
  S2 --> P[Collect packets<br/>receipt time at callback arrival]
  P --> Q[Book rules R1 to R5 and freshness]
  Q --> EV[Evidence under .kite/s0 only]
```

Decision points:

- **Index-first:** options are subscribed only after a valid index tick. The tick is the anchor.
- **ATM rule:** the listed strike nearest the live tick price. If the ATM CE or PE is missing or invalid, the run fails closed.
- **Window rule:** a missing CE or PE on a non-ATM strike excludes both sides of that strike and marks the run DEGRADED.
- **Freshness:** exchange age and receipt age are each limited to 15 seconds for the end-of-run decision.

## 4. Options contract resolution flow

| Step | Function | Location | Behaviour |
|---|---|---|---|
| Master validation | `validate_master_rows` | `s0_probe.py` | NFO-OPT rows with underlying NIFTY only. Rejects duplicates, ambiguous and invalid fields. |
| Expiry | `resolve_expiry` | `s0_probe.py` | Nearest non-expired expiry. Fails closed if none. One expiry only. |
| Strike step | `derive_strike_interval` | `s0_probe.py` | Most common difference. Ties are ambiguous and fail. |
| Window | `select_window` | `s0_probe.py` | ATM +/-10 at the derived step, CE and PE. |

**Status:** implemented and tested in the S0 probe. It is **not yet** a production module. Stage S2 in the design would move it (see `ROADMAP_AND_OPEN_BLOCKERS.md`).

## 5. Quote validation and freshness flow

```mermaid
flowchart LR
  R[Raw packet] --> BK{Book rules<br/>bid present, ask present,<br/>bid>0, ask>0, ask>=bid}
  BK -- fail --> RJ[Rejected with reason<br/>never repaired]
  BK -- pass --> FR{Freshness<br/>exchange age and receipt age<br/>at run end, 15 s}
  FR -- stale --> ST[STALE_EXCHANGE_TIME or STALE_RECEIPT_TIME]
  FR -- fresh --> OK[Valid quote]
```

- **A. End-of-run freshness:** the latest packet per contract, measured at run end. Implemented in the probe and checked by the verifier.
- **B. Packet-silence analysis:** gaps between receipt times per contract. A gap over 15 s is missing packet activity. It does not prove a stale quote. Implemented in `scripts/s0_evidence_verify.py`.
- **C. Continuous stale-state monitoring:** **NOT EVIDENCED.** The probe does not record stale-state transitions during capture. Do not describe B as C.

## 6. Trade candidate evaluation flow

Source: `src/options_engine/pipeline.py`. Documented sequence:

`intelligence → options engine → candidate trace → manual stop → deterministic sizing → risk admission → options paper execution (src/options_paper) → candidate record`

- **Status:** Code. Documented as synthetic-tested, with live data not verified (`src/options_engine/__init__.py`).
- **Selection rule:** the engine never prefers a contract only because it is cheap or far out of the money (`engine.py` docstring).
- **Underlying context:** `underlying.py` consumes confirmed `MarketBar` candles and the regime label from the market sentiment module.
- **UNVERIFIED:** the intelligence and sentiment inputs (`src/agents/`, `src/research/`) were not inspected in depth in this audit.

## 7. Risk engine and position-sizing flow

- `src/risk/` holds deterministic risk checks (4 files).
- `src/operational_risk/` holds option sizing and operational risk (7 files), accepted in an earlier milestone on synthetic tests.
- **Rule:** deterministic risk is authoritative. GPT or any agent output may inform a candidate, but never overrides a risk refusal (`ENGINEERING_DECISIONS.md`).
- **UNVERIFIED:** the exact invocation chain from `pipeline.py` into `option_sizing.py` was not traced line by line in this audit.

## 8. Paper-trading lifecycle

```mermaid
stateDiagram-v2
  [*] --> Candidate
  Candidate --> Refused: risk or data refusal
  Candidate --> Admitted: deterministic admission
  Admitted --> Open: paper entry recorded
  Open --> Exited: target, stop or manual exit
  Exited --> Journaled: trade journal record
  Refused --> [*]
  Journaled --> [*]
```

- **Status:** `src/paper_trading/`, `src/options_paper/`. Options paper service has `ManualStop`, target and exit-reason handling per the options paper milestone. Persistence is tested against `paper_test` (historical).
- **Persistence:** `migrations/010_options_paper_trading.sql` and `src/options_paper/postgres_repository.py`.
- **UNVERIFIED:** lifecycle states above are a simplified view. Confirm exact state names in code before relying on them.

## 9. Trade monitoring and exit flow

- `src/monitoring/` holds the paper runner, sessions, supervisor, health and daily report CLIs (19 files).
- Exit reasons recorded by the options paper service include manual stop and target inputs.
- **Status:** Historical (L10 work). Not closed. L10 is "NOT READY FOR FORMAL CLOSURE" (`docs/research/L10_FINAL_CLOSURE_ASSESSMENT.md`).
- **Open safety item:** two production connection attempts recorded in L10 reports have no confirmed outcome. Operational CLIs take their target from `.env`. See `DATABASE_AND_ENVIRONMENT.md`.

## 10. Database persistence and reporting flow

```mermaid
flowchart LR
  subgraph Test["Approved test path"]
    ENVT[PAPER_L11_TEST_DSN] --> CPT[connect_paper_test<br/>paper_test only]
    CPT --> PDB[get_paper_connection]
  end
  subgraph Prod["Forbidden for operations and tests"]
    ENVP[.env DB_* via connection.py] --> GC[get_connection]
    GC -. points at .-> TD[(trading_desk)]
  end
  PDB --> PT[(paper_test)]
  PT --> RPT[Daily report CLI]
```

- **Guarded path:** `src/monitoring/paper_db.py` refuses any target except `paper_test`. It never reads `.env` and refuses `environ=None`.
- **Unguarded path:** `src/database/connection.py` loads `.env` on import and connects to `DB_*`. Several test modules use it. See `DATABASE_AND_ENVIRONMENT.md` section 5.
- **Reporting:** `src/paper_trading/daily_report_cli.py`.

## 11. Architecture gaps and disconnected components

| Gap | Effect |
|---|---|
| Live options desk path not market-hours validated | Snapshot adapter exists (M12.2); live connectivity still unproven. |
| No runtime desk entry point with live feeds (B6) | The desk cannot run end to end on live data. |
| No per-token option reconciliation (B4, S8) | Options admission cannot be gated on reconciliation. |
| `LiveTick` has no depth or OI fields (B1, S3) | Options packets are handled only in the probe. |
| No multi-token subscription manager (S4) | Subscription limits and resubscription on reconnect are not implemented. |
| Option candles (S6) not built | No 1-minute or 5-minute option bars. |
| `reconciler.py` imports database code | Reconciliation paths touch persistence; check before use. |
| Most L8–L12 code is untracked in git | Repository history does not capture the accepted work. |
