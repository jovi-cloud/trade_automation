# L12.2 — Live NIFTY Options Ingestion: Readiness Assessment and Design

Status: **design only. Nothing implemented. No commits.** Scope: NIFTY index and NIFTY options (CE/PE) only.
No individual stock options. No broker orders. No production database writes. No change to the risk engine.
No autonomous trading. Credentials and session files were not read. Working NIFTY index ingestion is unchanged.

Baseline (pure, no network or database): **463 tests, OK, 32 skipped.** The skips are the 21 PostgreSQL
integration tests and 11 E2E-02 tests, which need `PAPER_L11_TEST_DSN`.

## 1. What exists today (inspected)

| Area | Location | What it does | Gap for options |
|---|---|---|---|
| Instrument master | `src/integrations/kite/instruments.py` `KiteInstrumentService.fetch_nse_master` (line ~362) | Calls `kite.instruments("NSE")` and maps NSE equities and INDICES by exact key. | Never fetches `NFO`. `KiteInstrument` has no expiry, strike, lot size, tick size or underlying name. |
| Instrument cache | `.kite/instruments_nse.json`; `KiteInstrumentCache` | Daily snapshot with staleness check. | NSE only. No option cache. |
| Live feed | `src/integrations/kite/live_feed.py` `_wire_callbacks` (line ~240) | Subscribes one token (NIFTY) in `MODE_FULL`, and resubscribes that one token on connect. | Single-token design. No option subscription set. |
| Symbol filter | `live_feed.py` line 98 `allowed_symbols=(self.SYMBOL,)`; `candle_builder.py` lines 158, 221 | Drops ticks whose symbol is not NIFTY. | Option symbols would be rejected. |
| Tick model | `src/integrations/kite/ticks.py` `LiveTick` (lines 77–90), `normalize_ticker_packet` (line 95) | Parses symbol, token, mode, price, `volume_traded` (None when absent), exchange timestamp, optional OHLC. | **No bid, ask, depth, or open interest.** |
| Candle builder | `candle_builder.py` `LiveCandleBuilder` | Deterministic 1m and 5m candles per symbol, late-tick counters, duplicate and out-of-order rejection, volume deltas. | Keyed by symbol and reusable. Needs the symbol filter widened. |
| Desk options feed | `src/desk_ops/feeds.py` `KiteOptionsFeed` | **Enabled (M12.2):** builds `OptionsChainSnapshot` from injected `OptionsLiveFeed` with O4 multiplier = 1. | Live market-hours validation still open. |
| Desk chain shape | `feeds.py` `OptionsChainSnapshot` (line 39): `as_of`, `spot`, `rows` | Existing interface, already consumed by the options engine. | None. Keep. |
| Options contract model | `src/operational_risk/option_sizing.py` `ContractMetadata` (line 60): symbol, underlying, option type, expiry, strike, lot size, multiplier, tick size, `as_of` | Requires explicit source-of-record values. Multiplier is not defaulted. | Kite NFO master gives lot size and tick size. **Multiplier has no source in Kite data and needs an owner value.** |
| Quote model | `option_sizing.py` `OptionQuote` (line 79): bid, ask, quote time, volume, open interest | Matches what the desk needs. | Feed must populate it from depth and OI. |
| Chain row | `src/options_engine/engine.py` `ChainRow` (line 64) | Contract and quote may be missing; the engine handles that. | None. |
| Fixtures | `tests/test_options_engine.py` (`_contract`, `_quote`, `BULL`/`BEAR`/`FLAT`); `tests/test_desk_ops.py` (`_snapshot`, `SyntheticOptionsFeed`); `tests/test_kite_ticks_and_quality.py` (raw packet dicts) | Synthetic options fixtures already exist for the engine and desk. No recorded Kite options packets exist. | Need a labelled options packet fixture set. |

## 2. Assessment of each requirement

### 2.1 Retrieve and refresh the NFO instrument master

- **Approach:** add a second fetch, `kite.instruments("NFO")`, alongside the existing NSE fetch, using the same
  authenticated session and the same token-error and network-error handling. Do not change the NSE path.
- **Cache:** a new daily file, for example `.kite/instruments_nfo.json`. `.kite/` is already git-ignored.
  Refresh once per trading day before market open, and when the cache is older than the current trading day.
- **Record shape:** a new dataclass, for example `KiteOptionContract`, holding instrument token, trading symbol,
  underlying name, instrument type (CE or PE), expiry, strike, lot size, tick size, and segment. Keep `KiteInstrument`
  unchanged so existing tests and interfaces stay valid.
- **Validation:** reject the whole master on a missing required column, an unparseable expiry or strike, or a
  zero or negative lot size or tick size. Fail closed. Do not partially load.
- **Fail-closed rule:** if no valid, current-day NFO master is available, the options feed reports UNKNOWN and admits nothing.

### 2.2 Identify valid NIFTY options contracts, expiries, strikes, CE and PE

- **Underlying match:** exact match on the master's underlying name `NIFTY`. Do not match on trading-symbol prefix,
  because prefix matching would catch `BANKNIFTY`, `FINNIFTY` and `MIDCPNIFTY`.
- **Instrument type:** CE or PE only.
- **Stock-option exclusion:** require the NIFTY underlying match above. Stock options never match, so no separate
  stock filter is needed, but a test must prove that a stock underlying is rejected.
- **Expiries:** take the set of expiries that the master lists for NIFTY. Do not infer expiry dates from the calendar.
  The NSE calendar is needed only for reconciliation windows.
- **Strikes:** derive the strike step from the master itself, as the distinct difference between consecutive listed
  strikes for each expiry. Do not hardcode 50.

### 2.3 Select contracts for live subscription without hardcoded tokens

- **Anchor:** the NIFTY index last price already streamed by the existing index feed.
- **ATM:** the listed strike nearest to the anchor, for each selected expiry.
- **Window (decided):** ATM plus or minus 10 strike steps, ATM included, CE and PE for every selected strike: 21 strikes × 2 = 42 contracts at a 50-point interval. The interval is resolved from the validated NFO master, never assumed.
- **Expiry (decided):** the nearest valid, non-expired NIFTY expiry in the validated master. Resolved dynamically, never hardcoded. Exactly one expiry. Re-resolved at session change and at expiry roll. Expired, missing, duplicate or inconsistent contracts are rejected. If the master or calendar cannot establish a valid expiry, the resolver fails closed.
- **Rebalancing:** when the index moves beyond an owner-set threshold from the anchor used for the current selection,
  recompute the set. Subscribe new tokens first, then unsubscribe removed ones, so there is no gap in coverage.
- **No hardcoded tokens:** every token comes from the master snapshot of the day.

### 2.4 Subscribe to selected options through the Kite WebSocket

- **Current behaviour:** `live_feed.py` subscribes and sets mode for one token on connect.
- **Required change:** maintain a desired-subscription set (index token plus option tokens). On connect, subscribe and
  set `MODE_FULL` for the whole set in batches. Make the batch size a configuration value, not a constant.
- **Design choice (decided):** one WebSocket connection carrying the index token and the 42 option tokens (43 total), well inside the documented 3,000-token limit (section 8.3). A second connection is not needed.
- **Desired-set ownership:** the subscription manager owns the set. The feed reads it. Nothing else adds tokens.

### 2.5 Quote fields available and required

| Desk field (`OptionQuote`) | Required | Kite source (to confirm, E2) | Today |
|---|---|---|---|
| `bid` | yes | best buy price from market depth | **not parsed** |
| `ask` | yes | best sell price from market depth | **not parsed** |
| `quote_time` | yes | exchange timestamp | parsed for index ticks (`exchange_timestamp`) |
| `volume` | optional | `volume_traded` | parsed |
| `open_interest` | optional | `oi` in full mode | **not parsed** |
| `last_price` | used for the candle and for context | `last_price` | parsed |
| OHLC | used for candles | `ohlc` | parsed when present |

- **Additive model change:** add optional fields to `LiveTick` for depth levels, open interest, and open-interest
  day range. Default them to None. Existing NIFTY index behaviour is preserved.
- **Missing depth is unknown, not zero.** A missing bid or ask becomes None and blocks admission for that contract.
  It must never default to 0.

### 2.6 Validation of ticks, timestamps, duplicates and stale quotes

Rules, in order:

1. Reject a packet whose token is not in the desired set (unknown token).
2. Require a valid exchange timestamp (timezone-aware, IST). A missing timestamp makes the quote unusable.
3. Require bid greater than zero, ask greater than zero, and ask greater than or equal to bid. A crossed or zero
   book is rejected and counted, not silently repaired.
4. Duplicates: the same token with the same exchange timestamp and the same last price and volume is a duplicate.
   The existing duplicate logic in the candle builder is the model to follow.
5. Out-of-order: a packet older than the last accepted exchange timestamp for that token is rejected and counted.
6. Staleness: a quote is stale when its exchange timestamp is older than the owner-set maximum quote age. The desk
   already has this as a parameter (`max_quote_age_seconds`), currently synthetic. **Its production value is an owner
   decision and must not be invented.**
7. Staleness also applies to receipt time, so a quiet feed cannot make an old quote look fresh.

### 2.7 Subscription limits, reconnects and resubscriptions

- **Limits:** enforce a configured maximum token count before subscribing. Exceeding it is a fail-closed error, and
  the feed reports UNKNOWN. Set the value from Kite's documented limit (E3), not from an assumption.
- **Reconnect:** on every connect, resubscribe the whole desired set and set the mode again. The current on_connect
  path resubscribes only the index token, so this needs to change.
- **Gap reconciliation after reconnect:** the existing reconciler is NIFTY index only. Options candles missed during
  a disconnect need a per-token reconciliation design (stage S8, see section 5). Until then, any option gap makes the
  options feed UNKNOWN for admission purposes.
- **Resubscription failure:** if any token fails to subscribe, the options feed reports UNKNOWN and admits nothing,
  even if the index feed is healthy.

### 2.8 Build 1-minute and 5-minute candles for options

- The existing `LiveCandleBuilder` works per symbol. It needs its symbol filter widened from NIFTY to the
  desired-option-symbol set, and it needs per-symbol state for each option.
- Volume deltas per option come from `volume_traded`. Open interest is tracked as the last known value per candle,
  not summed.
- Memory is bounded by the number of selected tokens times two timeframes, so the window in 2.3 must be a bounded setting.
- The existing late-tick, duplicate and out-of-order rules apply unchanged.
- Output converts to `MarketBar` through the existing `to_market_bar` method. Option volume is available, so
  `allow_unavailable_volume` is not needed for options.

### 2.9 Testing without live orders or production database writes

1. **Labelled synthetic packet fixtures** for full-mode option packets (depth, OI, timestamps), including crossed,
   zero, missing and duplicate cases. Fixtures are clearly marked `SYNTHETIC_TEST` and contain no recorded market data.
2. **Fake NFO master** fixtures, labelled synthetic, covering NIFTY, BANKNIFTY, FINNIFTY, a stock underlying, several
   expiries and strikes, to test exclusion and selection.
3. **Replay of recorded packets:** a live options session can be recorded to a git-ignored JSONL file under `.kite/`,
   then replayed offline through the same parser and candle builder. This is the main way to test without a live feed.
4. **In-memory persistence only** for tests. No production database.
5. **No-order guard test:** a test that the options ingestion modules import no order-placement API. Nothing in this
   design adds one.
6. **Desk tests:** the adapter's output is tested against the existing `OptionsChainSnapshot` interface, using the same
   fixture style as `tests/test_desk_ops.py`.
7. **Any database work** is limited to `paper_test`, only with separate approval, and never to `trading_desk`.

### 2.10 How the future live options feed connects to the desk

```
Kite WebSocket (index + option tokens, FULL mode)
  -> ticks.normalize_ticker_packet (extended: depth, OI)
  -> option quote validator (2.6)
  -> LiveMarketState (latest validated quote per token)
  -> OptionsChainSnapshot builder:
       spot  = NIFTY index last price
       rows  = ChainRow(ContractMetadata from the NFO master, OptionQuote from validated quotes)
       as_of = oldest validated quote time in the selected set
  -> KiteOptionsFeed (replaces the refusing stub; implements snapshot() and status())
  -> DeskRuntime._health_gates and evaluate() (unchanged admission logic)
  -> OptionsPaperService and the risk engine (unchanged)
```

- `status(now)` reports UNKNOWN when the master is stale, any token is unsubscribed, the quote set is stale, or any
  gap is unreconciled. It reports OK only when every check passes.
- The index feed and its health are unchanged. Options health is an additional gate, not a replacement.
- The desk runner that constructs `DeskRuntime` with live feeds is **not** part of L12.2. It is a separate milestone.

## 3. Owner decisions required (must not be invented)

| # | Decision | Why it is needed |
|---|---|---|
| O1 | **RESOLVED:** strike window ATM ±10, ATM included, CE and PE (42 contracts at 50-point interval) | Sets the subscription set and memory |
| O2 | **RESOLVED:** nearest valid, non-expired NIFTY expiry only; dynamic; fail closed | Sets the subscription set |
| O3 | Maximum quote age (production value) | Freshness gate for admission |
| O4 | Contract multiplier for NIFTY options | **Resolved (M12.2):** owner-approved `Decimal("1")`; quantity = lots × lot_size; Kite supplies lot_size/tick_size only |
| O5 | Rebalance threshold: index move that triggers a new selection | Subscription churn |
| O6 | Live persistence target for option candles | Persistence cannot use `trading_desk`; must be approved |

## 4. External dependencies and blockers

| ID | Item | Type | Status |
|---|---|---|---|
| E1 | NFO instrument master access and subscription permissions under the account | External | **Unverified.** Requires an account-side check, which this design cannot perform without credentials (section 8.3). |
| E2 | Kite full-mode packet contents: depth levels, OI, and timestamp fields | External | **Partly confirmed** by search summaries of the Kite docs (184-byte full packet, OI at bytes 48–60, five bid and five ask levels at bytes 64–184). The official page was not fetched directly, and a forum thread reports MODE_FULL depth missing. **Must be confirmed with one recorded sample (S0).** |
| E3 | Kite WebSocket limits: tokens per connection, connections per key, subscribe batch size | External | **Partly confirmed**: 3,000 tokens per connection and up to 3 connections per key (soft limit), per search of the docs and forum (section 8.3). Subscribe batch size not found; confirm in S0. |
| E4 | Historical data for NIFTY option instruments, needed for per-token gap reconciliation | External | Unverified |
| E5 | Daily access token lifetime and refresh timing | External | Known to require daily re-authentication; confirm the rule |
| B1 | Code: `LiveTick` has no depth or OI fields | Code | Design in 2.5 |
| B2 | Code: no NFO master fetch or option contract record | Code | Design in 2.1–2.2 |
| B3 | Code: live feed and candle builder accept only NIFTY | Code | Design in 2.4 and 2.8 |
| B4 | Code: no per-token reconciliation for options | Code | Stage S8 |
| B5 | Code: `KiteOptionsFeed` refuses every call | Code | **Cleared (M12.2)** — snapshot enabled over injected live feed |
| B6 | Desk: no runtime entry point with live feeds | Code | Outside L12.2 |
| B7 | Calendar 2027 is UNKNOWN | Data | Blocks reconciliation for 2027 |
| B8 | Persistence target undecided | Owner | O6 |

## 5. Proposed implementation breakdown

Each stage is independently testable and keeps existing interfaces. Each stage has acceptance criteria and a stop condition.

| Stage | Work | Acceptance criteria | Stop condition |
|---|---|---|---|
| **S0** | Confirm E2 and E3 against Kite documentation and record one full-mode sample (user-run, data only) | Documented packet fields and limits written into the design. Sample stored under `.kite/`, git-ignored | Documentation contradicts 2.5 or 2.7: stop and revise the design |
| **S1** | NFO master fetch, daily cache, validation (2.1) | Fake-master tests pass. A live refresh (user-run) reports NIFTY CE and PE counts per expiry. Invalid master refused | Master requires permissions not granted (E1) |
| **S2** | Contract identification and selection (2.2–2.3), pure logic | Tests exclude BANKNIFTY, FINNIFTY, stock underlyings. Strike step derived, not hardcoded. Selection deterministic | Owner parameters O1, O2 not decided |
| **S3** | Additive tick model: depth and OI fields, default None (2.5) | Existing `test_kite_ticks_and_quality` passes unchanged. New tests cover depth, OI and missing fields | Any existing NIFTY test changes behaviour |
| **S4** | Multi-token subscription manager and resubscription on connect (2.4, 2.7) | Fake ticker: all tokens subscribed in batches, resubscribed on reconnect, limit exceeded fails closed | Limit from E3 unknown |
| **S5** | Option quote validation, duplicates, out-of-order, staleness (2.6) | Crossed, zero, missing, duplicate and stale cases each rejected with a reason and a counter | O3 not decided (validation can be built with the bound as a parameter, but not enabled in production) |
| **S6** | Options candles 1m and 5m per token (2.8) | Replay of recorded packets produces the expected candles. Existing NIFTY candle tests pass | Memory bound not set |
| **S7** | `KiteOptionsFeed` adapter to `OptionsChainSnapshot` (2.10) | Desk tests pass with the adapter. `status()` returns UNKNOWN on each failure mode | **Done (M12.2)** with O4 = 1; live market-hours validation still open |
| **S8** | Per-token gap reconciliation design and implementation (2.7) | Gap after simulated disconnect is detected and reported. Options admission blocked until reconciled | E4 unverified |
| **S9** | Live data-only options smoke test (user-run, 15 minutes, no persistence) | Quote receipt for each selected contract. Depth present. No crossed books. Stale count recorded. Clean shutdown | Any gap in S0–S8 |
| **S10** | Persistence of option candles | Only with separate approval, only to an approved non-production target | O6 not decided |

Stages S1–S8 are offline and can be built and tested without a live session. S9 is the first live step.

## 6. Recommended sequence and owner inputs

1. Decide O1 to O6, or at least O1 to O4, before S2 and S7.
2. Run S0 as a user-run data-only capture: record one full-mode options sample under `.kite/`. This settles E2
   before any code is written.
3. Build S1 to S7 offline. Replay the S0 sample through the parser and candle builder.
4. Run S9 as a 15-minute data-only session, the same pattern as L12.1.
5. Treat S8 and S10 as separate milestones.

## 7. What this design does not claim

- It does not claim that Kite full-mode packets contain depth or OI. That is E2, to be confirmed.
- It does not claim any Kite limit. That is E3.
- It does not claim options live readiness. The current state is: NIFTY index ingestion verified (L12.1), options
  ingestion not implemented.
- It does not change the risk engine, any owner parameter, or any database.

## 8. Revision 2: decisions incorporated (2026-12-14)

### 8.1 Decisions

| Area | Decision |
|---|---|
| Strike window | ATM ±10 strikes, ATM included. CE and PE for every selected strike: 21 × 2 = **42 contracts** at a 50-point interval. The actual interval is resolved from the validated NFO master and validated before use. If the master gives a different interval, the count stays 42 and the span changes. |
| Expiry | The nearest valid, non-expired NIFTY expiry from the validated master. Resolved dynamically, never hardcoded. Re-resolved at session change and at expiry roll. Expired, missing, duplicate or inconsistent contracts are rejected. If the master or calendar cannot establish a valid expiry, fail closed. |
| Scope | **One expiry only.** Next-expiry subscriptions are not implemented. |
| Configurability | Strike steps each side, include-ATM, option types and expiry count are configuration values. Expiry count is fixed at 1 for this stage. |
| Separation | **The feed collects and validates. Contract selection is a separate resolver that produces the subscription set. The trading desk decides which validated contract qualifies for a setup.** |
| Status | These are ingestion defaults. They are **not** an approved trading strategy. |

### 8.2 Impact on the design

- **Section 2.3 (selection):** a pure resolver takes the validated master and the spot anchor, and emits the
  subscription set. The ingestion feed subscribes to what it is given and never chooses contracts.
- **Section 2.2 (validation):** the resolver rejects expired, missing, duplicate and inconsistent contracts. Here,
  "inconsistent" means for example a strike off the resolved interval, a CE and PE pair with mismatched expiry, or a
  missing lot size or tick size.
- **Count check:** 42 option tokens plus 1 NIFTY index token = **43 tokens** on one connection.
- **Section 2.10 (desk):** the desk's qualification step sits downstream of ingestion. Ingestion does not decide
  which contract trades.

### 8.3 Verification of the 42-contract subscription

Checked 2026-12-14 by search of Kite's documentation and developer forum. These are secondary summaries, not a direct
read of the official page.

| Fact | Finding | Impact on 43 tokens |
|---|---|---|
| Tokens per WebSocket connection | Documented limit **3,000**; forum replies agree | Within limit |
| Connections per API key | Up to **3**; Kite staff describe it as a soft limit | One connection is enough |
| Modes | ltp 8 bytes, quote 44 bytes, **full 184 bytes** (includes depth) | Use full mode |
| Full-mode open interest | OI at bytes 48–60 (OI, day high, day low) | Supports `open_interest` |
| Full-mode depth | Five bid and five ask levels at bytes 64–184 | Supports bid and ask |
| Index packets | No depth | Index and option packets need separate parsing rules |
| Known issue | A forum thread reports MODE_FULL depth missing | Test in S0 |
| Account permissions | **Not verifiable from here.** It needs account access and credentials, which I must not read | **Unverified constraint** (E1) |

Sources:
- [Kite Connect v3 WebSocket documentation](https://kite.trade/docs/connect/v3/websocket/)
- [Kite forum: WebSocket streaming limits](https://kite.trade/forum/discussion/6044/websocket-streaming-limits)
- [Kite forum: subscribing over 3000 instruments per connection](https://kite.trade/forum/discussion/15708/websocket-limit-behavior-subscribing-3000-instruments-per-connection-will-ticks-be-dropped)
- [Kite forum: structure of websocket response](https://kite.trade/forum/discussion/12685/structure-of-websocket-response-is-inconsistent)
- [Kite forum: MODE_FULL not giving market depth](https://kite.trade/forum/discussion/15152/mode-full-not-giving-market-depth-data)

**Conclusion:** the 42-contract subscription is within the documented token and connection limits. No coverage has been
reduced. Account permissions to subscribe to NFO instruments and receive full-mode depth are **unverified** and are
reported as a constraint, not assumed. The check is in S0 (section 5), user-run, data only.

### 8.4 Parameters

**Resolved:** strike window (±10, ATM included), option types (CE and PE), expiry policy (nearest valid, non-expired,
one expiry), contract count (42), tokens per connection (43, one connection).

**Still unresolved. These must be decided before the stage that needs them:**

| ID | Parameter | Needed by | Note |
|---|---|---|---|
| U1 | **DECIDED (section 9.1):** missing CE or PE excludes both sides of that strike; missing ATM CE or PE fails closed for the whole window | S2 | Resolved. |
| O3 | **DECIDED (section 9.2):** 15 seconds, initial configurable engineering default, to be validated in live options testing | S5, S7 | Resolved as initial value. |
| O4 | Contract multiplier for NIFTY options | S7 | **Resolved (M12.2):** `Decimal("1")`; quantity = lots × lot_size |
| O5 | Rebalance threshold for a moving index | S4 | Owner decision. Still needed with a fixed ±10 window. |
| O6 | Live persistence target for option candles | S10 | Owner decision. `trading_desk` is excluded. |
| E1 | Account permissions for NFO and full-mode depth | S1, S9 | Verified by the user-run S0 probe. |
| E4 | Historical data for option instruments, for gap reconciliation | S8 | Unverified. |
| E5 | Daily token lifetime and refresh timing | S9 | Confirm the rule. |
| B7 | Calendar 2027 is UNKNOWN | S8 | Blocks reconciliation for that range. |
| U2 | Subscribe batch size and reconnect backoff | S4 | Engineering parameters, set in S4 with a stated rationale. Not owner decisions. |

**Recommendation:** decide U1 and O3 before S5, and O4 before S7. Nothing else blocks S0 to S4.

### 8.5 Status

Design revision 2 is written, and section 9 records the U1 and O3 decisions. Implementation has **not** started and is on hold. The design needs review before S1.

## 9. Revision 3: U1 and O3 decisions (2026-12-14)

### 9.1 U1: missing contracts in a selected window

Rules, in order:

1. **Pair exclusion.** If either the CE or the PE contract is missing for a selected strike, **both** sides of that strike are excluded from the subscription set.
2. **Record.** Each missing contract is recorded with the strike, the expiry, the missing side, and the exclusion reason (for example `MISSING_COUNTERPART`). Each excluded strike is recorded with its reason.
3. **Degraded, never silent.** The resolver reports the actual subscription coverage, for example `40 of 42 contracts`. When coverage is incomplete, the status is **DEGRADED**. The 42-contract figure is never reported as full coverage unless every contract in the window resolves.
4. **ATM is mandatory.** If the ATM CE or the ATM PE is missing, the resolver **fails closed for the entire selection window**. No subscription set is produced, and the options feed reports UNKNOWN. This follows from the decision that ATM is central to the window.
5. **Configurable.** The window size, the ATM rule and the exclusion behaviour stay configurable. The fail-closed ATM rule is a safety rule, so it is not a tuning value.

Effect on coverage: a degraded selection still feeds the desk its usable strikes. Admission must not treat a degraded set
as full coverage, and the desk's qualification step decides what to do with an excluded strike. Ingestion never
substitutes a different strike to fill a gap.

### 9.2 O3: maximum quote age

- **Initial value:** **15 seconds**, configurable.
- **Rule:** a quote older than the configured maximum is marked **stale** and is rejected from desk admission.
- **Events:** each stale event is recorded with the contract, the quote age, and the configured limit.
- **Feed health:** stale counts and the stale status are exposed through feed health. Admission is blocked while the
  relevant quotes are stale, and open positions remain monitored (consistent with the existing desk rule).
- **Status:** 15 seconds is an **engineering default**, to be validated during live options testing (S9). It is not an owner-approved production value.
- **Age reference:** age is measured from the exchange timestamp and also from receipt time, as set out in section 2.6. Either check exceeding the limit marks the quote stale.

### 9.3 Configurable parameters

| Parameter | Initial value | Kind | Where it applies |
|---|---|---|---|
| Strike steps each side of ATM | 10 | Configurable | Selection resolver |
| Include ATM | yes | Configurable | Selection resolver |
| Expiry count | 1 | Configurable (fixed for this stage) | Selection resolver |
| Missing-counterpart behaviour | exclude both sides | Configurable within the fail-closed rule | Selection resolver |
| ATM-missing behaviour | fail closed for the whole window | **Safety rule, not tunable** | Selection resolver |
| Maximum quote age | 15 seconds | Configurable (engineering default) | Quote validator and admission gate |

### 9.4 Proposed S0 acceptance criteria

S0 is the user-run, data-only check that settles E1 and E2 before any implementation. It places no orders and writes to no database.

| # | Criterion | Pass condition |
|---|---|---|
| S0-1 | NFO master access | A current NFO master fetch succeeds under the account. NIFTY CE and PE contracts are listed for at least one expiry |
| S0-2 | Expiry resolution | The nearest valid, non-expired NIFTY expiry resolves from the master. Exactly one expiry is selected |
| S0-3 | Strike interval | The actual interval between listed strikes is derived from the master and reported. It is not assumed |
| S0-4 | Pairing | Each strike in the ATM ±10 window is checked for both CE and PE. Any missing side is reported with its strike and reason |
| S0-5 | Subscription | The index token plus the resolved option tokens (43 for a complete window) are subscribed on one connection, and **acceptance is inferred from received full-mode packets** for every one of them. The SDK provides no server acknowledgement. Request return values and raised errors are recorded, but a request is not evidence of acceptance (section 11.2) |
| S0-6 | Full-mode depth and open interest | For **every** option contract in the window, reported separately: five or more bid levels; five or more ask levels; a top-of-book bid and ask; and an integer open-interest value. All must be present in full-mode packets. Top-of-book alone never passes (section 11.1) |
| S0-7 | Book quality (zero tolerance, section 10) | Each sampled quote is checked: bid and ask both present; bid > 0; ask > 0; ask >= bid. Every failing quote is recorded with its instrument and reason. A failing quote is never repaired. Any failure means the quote is invalid, and invalid quotes never enter admission |
| S0-8 | Timestamp | Each option packet carries an exchange timestamp. The age against the 15-second limit is recorded for each sample |
| S0-9 | Stale behaviour | Quotes older than 15 seconds are counted as stale in the sample. The stale count is recorded |
| S0-10 | Coverage report | Two figures are reported separately: **subscribed coverage** (for example `N of 42` contracts streaming) and **valid quote coverage** (for example `M of 42` contracts with a valid quote). Neither is reported as full unless every contract meets it |
| S0-11 | Limits | The number of tokens subscribed and the number of connections used are recorded. Neither exceeds the documented limits |
| S0-12 | Clean shutdown | The WebSocket is closed with code 1000 and the SDK's `on_close` is observed before the timeout. A reactor stop alone does not count as a close |
| S0-13 | Storage | The sample is written only under the git-ignored `.kite/` folder. No database write occurs |

**Stop conditions for S0:**
- NFO master access is denied (S0-1 fails). Stop and report E1.
- Any option contract lacks five bid levels, five ask levels, a top-of-book bid and ask, or open interest in full-mode packets (S0-6 fails). Stop and revise section 2.5 before any implementation.
- An ATM CE or ATM PE cannot produce a valid quote (section 10.3). Stop: the selection window fails closed.
- Invalid book quotes appear in the sample at all (S0-7). This is not a stop: each one is recorded, rejected, and reflected in degraded coverage. It becomes a stop only if the ATM rule applies.
- Any step would need a credential, a production database, or an order. Stop.

**Pass condition for S0 as a whole:** S0-1 to S0-13 all pass, or each failure is recorded with its cause and the design is revised. S0 does not claim live options readiness.

### 9.5 Remaining blockers

| ID | Item | Status |
|---|---|---|
| O4 | Contract multiplier for NIFTY options | **Resolved (M12.2):** `Decimal("1")`; quantity = lots × lot_size |
| O5 | Rebalance threshold for a moving index | Open. Needed before S4 |
| O6 | Live persistence target for option candles | Open. Needed before S10. `trading_desk` excluded |
| E1 | Account permissions for NFO and full-mode depth | Open. Verified by S0-1 and S0-6 |
| E2 | Full-mode packet contents | Partly confirmed by search. Verified by S0-6 |
| E3 | Subscribe batch size | Open. Confirm in S0-5 |
| E4 | Historical data for options, for gap reconciliation | Unverified. Needed before S8 |
| E5 | Daily token lifetime | Open. Confirm before S9 |
| B7 | Calendar 2027 is UNKNOWN | Open. Blocks reconciliation for that range |
| U2 | Subscribe batch size and reconnect backoff | Engineering parameters, set in S4 |

## 10. Revision 4: book-quality threshold (2026-12-14)

### 10.1 Rules (zero tolerance for invalid books among admitted quotes)

A quote is **valid** only if every check below passes. Any failure makes the quote **invalid**.

| Check | Rule | Outcome |
|---|---|---|
| R1 | Bid present | Missing bid: reject, reason `BID_MISSING` |
| R2 | Ask present | Missing ask: reject, reason `ASK_MISSING` |
| R3 | Bid positive | Bid <= 0: reject, reason `BID_NON_POSITIVE` |
| R4 | Ask positive | Ask <= 0: reject, reason `ASK_NON_POSITIVE` |
| R5 | Not crossed | Ask < bid: reject, reason `CROSSED_BOOK` |
| R6 | Pass | Both positive, ask >= bid: this check passes |

- **Recording:** every rejection is recorded with its instrument (trading symbol and token), the strike and side, the
  reason, the exchange timestamp, and the time of the rejection.
- **No repair:** a rejected book is never adjusted, averaged, or filled from another source.
- **Admission:** only valid quotes enter desk admission. Invalid quotes never do.
- **Staleness still applies:** a valid quote older than the 15-second maximum (section 9.2) is stale and also excluded.

### 10.2 Consequences for coverage and feed health

- **Two coverage figures, reported separately:**
  - **Subscribed coverage:** contracts that are subscribed and streaming (for example `N of 42`).
  - **Valid quote coverage:** contracts that currently have a valid, non-stale quote (for example `M of 42`).
- **Non-ATM invalid quote:** the feed is **not** failed as a whole. The contract is marked invalid, the coverage is
  marked **DEGRADED**, and the rejection is recorded.
- **Coverage is never reported as full** unless every contract in the window has a valid, non-stale quote.

### 10.3 ATM rule (unchanged, reaffirmed)

If the ATM CE or the ATM PE cannot produce a valid quote, the feed **fails closed for the entire selection window**.
The options feed reports UNKNOWN and admits nothing for that window. This rule takes precedence over the non-ATM
degradation rule in 10.2.

### 10.4 Changes to the S0 acceptance criteria

- **S0-7 (book quality):** updated in section 9.4 to the zero-tolerance rules in 10.1. The pass condition is that the
  sample is checked against R1 to R6, every rejection is recorded with instrument and reason, and no rejected quote is repaired.
- **S0-10 (coverage):** updated to report subscribed coverage and valid quote coverage separately.
- **S0 stop conditions:** an invalid book appearing in the sample is **not** a stop by itself. It is recorded and
  reflected in degraded coverage. It becomes a stop only when it affects an ATM contract, because the ATM rule then
  fails closed.

### 10.5 Remaining blockers after revision 4

| ID | Item | Status |
|---|---|---|
| O4 | Contract multiplier for NIFTY options | **Resolved (M12.2):** `Decimal("1")`; quantity = lots × lot_size |
| O5 | Rebalance threshold for a moving index | Open. Needed before S4 |
| O6 | Live persistence target for option candles | Open. Needed before S10. `trading_desk` excluded |
| E1 | Account permissions for NFO and full-mode depth | Open. Verified by S0-1 and S0-6 |
| E2 | Full-mode packet contents | Partly confirmed by search. Verified by S0-6 |
| E3 | Subscribe batch size | Open. Confirm in S0-5 |
| E4 | Historical data for options, for gap reconciliation | Unverified. Needed before S8 |
| E5 | Daily token lifetime | Open. Confirm before S9 |
| B7 | Calendar 2027 is UNKNOWN | Open. Blocks reconciliation for that range |
| U2 | Subscribe batch size and reconnect backoff | Engineering parameters, set in S4 |

The book-quality threshold is resolved. No blocker remains on it.

Implementation is on hold. Nothing in this revision changes application code, a schema, credentials or production configuration.

## 11. Revision 5: pre-S0 consistency (documentation only, 2026-12-14)

This revision aligns sections 9.4 and 10 with the reviewed S0 probe and the runbook. It changes no application code,
test, credential or database. It records no S0 result.

### 11.1 S0-6: five-level depth and open interest

- For each option contract, depth is counted per side: five or more **bid levels** and five or more **ask levels**
  from the `depth` entries of a full-mode packet.
- **Top-of-book** bid and ask, and **open interest** (an integer `oi`), are separate properties.
- The four properties are reported independently. S0-6 passes only when every option contract has all of them in
  full-mode packets.
- Top-of-book alone never passes S0-6. Depth levels show presence, not validity. Validity is S0-7 (rules R1 to R6).
- The distinction is preserved: S0-6 depth counts are not coverage. **Subscribed coverage** (`N of 42`) and
  **valid quote coverage** (`M of 42`) remain separate figures under S0-10.

### 11.2 S0-5: subscription acceptance is inferred

- The SDK's `subscribe` and `set_mode` send frames and return. The SDK exposes no server acknowledgement.
- Acceptance is therefore **inferred from received full-mode packets**, one for each option token and the index token.
- The SDK's local request map is recorded for diagnosis only. It is not evidence of acceptance.
- A raised error from `subscribe` or `set_mode` fails S0-5.

### 11.3 Manual anchor (offline phase only; the market phase uses section 12)

- The manually supplied anchor must have a finite positive price and a timezone-aware time.
- The anchor must be no more than 60 seconds old and no more than 5 seconds in the future.
- The anchor source is recorded as an operator manual entry, with its time.
- **Market phase:** a live NIFTY index tick must be present and fresh (the 15-second rule). Its ATM must equal the anchor
  ATM. Otherwise the run fails closed.
- **Offline phase:** the anchor is validated, but the ATM cannot be verified without a live index. A selection that does
  not fail closed is reported **PROVISIONAL and DEGRADED**, and a selection that fails closed stays FAILED_CLOSED. An
  offline run never reports full coverage.

### 11.4 IST host requirement

- Exchange timestamps in SDK packets are naive local times that are read as IST.
- The host's UTC offset must be +05:30 before any subscription. Otherwise the run fails closed with
  `HOST_TIMEZONE_NOT_IST`, and nothing is subscribed.

### 11.5 Clean shutdown

- S0-12 requires an acknowledged close with code 1000, as stated in section 9.4. A reactor stop is not a close.

### 11.6 Status

- Documentation only. No application code, test, credential, configuration or database was changed.
- S0 market phase has been executed once (10 minutes). E2 (full-mode depth and OI) and E1 (NFO full-mode permission) are
observed in that run, but full S0 acceptance is not claimed: see section 13.

## 12. Revision 6: live index anchor for the market phase (2026-12-14)

**Decision:** the market phase takes no manual anchor. The authoritative ATM anchor is a validated, fresh NIFTY 50
index tick from KiteTicker (token 256265, resolved from the in-memory NSE master). The manual anchor remains only for the
offline, master-only phase, where it is provisional (section 11.3).

### 12.1 Flow

1. Fetch and validate the NFO master. Resolve the nearest valid, non-expired NIFTY expiry dynamically; derive the strike
   interval from the master. Nothing is cached.
2. Connect KiteTicker. On connect, subscribe the index token and set full mode.
3. Wait up to 20 seconds (engineering default, configurable) for a valid index tick.
4. Validate the tick: token 256265; full-mode packet (only full mode carries an exchange timestamp); finite positive last
   price; exchange timestamp present and no more than 15 seconds old. Naive SDK times are read as IST, and the host must be
   IST (section 11.4).
5. Resolve ATM as the listed strike nearest the tick price, and the ATM ±10 window (42 CE and PE contracts when complete).
6. Subscribe the resolved option contracts in full mode, on the same callback thread.
7. Collect for the bounded duration. Apply the depth rule (five bid and five ask levels per contract, with top-of-book and
   OI reported separately), the 15-second quote age, and the zero-tolerance book rules R1 to R6.
8. Report subscribed coverage and valid quote coverage separately (sections 5.2 and 10.2 of the runbook).
9. Close the WebSocket with code 1000 and require the SDK's `on_close`. A reactor stop is not a close.
10. Write evidence only under `.kite/s0/`.

### 12.2 Fail-closed rules

- No valid index tick within the wait: `INDEX_TICK_TIMEOUT`. No option is subscribed.
- Rejected index ticks are recorded in `s0_index_ticks.jsonl` with the reason. They never anchor.
- A window that fails closed (for example a missing ATM CE or PE) subscribes no option.
- A raised subscribe or set_mode error fails S0-5. An unacknowledged close fails S0-12.

### 12.3 Unchanged

- One expiry. ATM ±10 window. 15-second quote age. Zero-tolerance book rules.
- Subscribed coverage and valid quote coverage remain separate.
- Subscription acceptance is inferred from received full-mode packets, because the SDK gives no server acknowledgement.

### 12.4 Status

Implemented in `src/integrations/kite/s0_probe.py`, with fixture-based tests. The market phase was executed once (10 minutes, 2026-12-14), with results and
gaps in section 13.


## 13. Revision 7: live market phase results (10 minutes, 2026-12-14)

The detailed results, check-by-check status and outstanding gates are in the runbook, section 11. Summary:

- **Outcome:** COMPLETE under the probe's own rules. Anchor from a live, validated index tick (25,856.20). Window
  ATM 25,850, 21 strikes, 42 of 42 contracts with CE and PE. Expiry 2026-12-15.
- **E2 (full-mode packets) observed:** all 31,889 option packets carry five bid and five ask levels, OI and an exchange
  timestamp. Top bid > 0, top ask > 0 and ask >= bid on all of them.
- **E1 (NFO full-mode permission) observed:** full-mode packets were received for all 42 options and the index.
- **Clean shutdown:** close code 1000 with `on_close` observed.
- **Not claimed:** full S0 acceptance. S0-9 cannot be reproduced from the evidence (no receipt time per option
  packet). Negative paths (index timeout, stale index tick, ATM-missing fail-closed, book-rejection) and the
  15-minute duration were not exercised live. Post-anchor index ticks are not validated. Acceptance of subscription
  is inferred from packets. See runbook section 11.6 for the gates G1 to G6.
- **Deviation:** 10 minutes was approved, not the 15-minute runbook default.

## 14. Revision 8: probe evidence integrity (gate G1, 2026-12-14)

Scope: evidence only. Trading logic, the risk engine and the database are unchanged.

- **Receipt time:** every option packet (and every index packet) carries `received_at`, a timezone-aware IST receipt
  time, alongside the SDK's exchange timestamp. The exchange timestamp is also kept in normalised form as
  `exchange_timestamp_ist`.
- **Token identity:** `s0_subscribe.json` records the exact token list for each subscription call, alongside the count.
- **Reproducible quote decisions:** `s0_quote_assessment.json` records the run-end assessment time and each contract's
  ages and verdict. A pure function rebuilds these decisions from the saved packets. The reproduction confirms the probe's
  own verdicts, and a mismatch is recorded.
- **Fail closed:** a saved record without a timezone-aware receipt time is `RECEIPT_TIME_MISSING`. Earlier evidence therefore
  cannot reproduce its quote-age decisions. This is intended.
- **Not verified:** a new live run is needed to confirm the new fields against real packets. It has not been run and needs
  separate approval. Details in runbook section 12.
- **Still open:** gates G2 to G6 in runbook section 11.6, unchanged by this revision.
