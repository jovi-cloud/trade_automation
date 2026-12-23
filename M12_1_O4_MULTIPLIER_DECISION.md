# M12.1 — O4 Contract Multiplier Source-of-Record Decision

Status: **investigation complete; owner decision approved and implemented in M12.2.**  
Owner approved NIFTY options `multiplier = Decimal("1")` with `quantity = lots × lot_size`.  
`KiteOptionsFeed.snapshot` is enabled in M12.2 against injected `OptionsLiveFeed` (mocked validation).  
This file remains the evidence record; do not treat interim wording below as current runtime state.

---

## 1. Current calculation semantics

The desk treats three quantities separately:

| Term | Meaning in this codebase | How it is formed |
|---|---|---|
| `lot_size` | Units per exchange lot | From instrument metadata (Kite NFO `lot_size`) |
| `lots` | Number of lots sized by risk | Floor of per-trade risk / per-lot worst loss |
| `quantity` | Exchange units for the position | `quantity = lots * lot_size` |
| `multiplier` | Extra scale on premium → INR | Required on `ContractMetadata`; **not** from Kite |

### Sizing (risk admission)

```text
per_lot_gross   = (entry - stop) * lot_size * multiplier
per_lot_worst   = per_lot_gross + (tx + slip)          # costs are per lot
lots            = floor(per_trade_risk / per_lot_worst)
quantity        = lots * lot_size
exposure        = entry * quantity * multiplier
```

### PAPER exit / mark-to-market

```text
gross_pnl = (exit_or_mark - entry) * quantity * multiplier
costs     = (cost_tx + cost_slip) * lots               # not * multiplier again
net_pnl   = gross_pnl - costs
```

### Analytics

SQLite analytics sum persisted `gross_pnl` / `net_pnl`. They do not re-derive multiplier.

### Live observation path (M11)

`to_market_observation` copies `lot_size` / `tick_size` from `OptionContract`, and sets  
`multiplier = SelectionConfig.paper_multiplier` (interim **1**).  
`OptionContract` itself has **no** multiplier field.

---

## 2. Evidence (file paths and references)

### 2.1 Contract metadata requires an explicit multiplier

`src/operational_risk/option_sizing.py` — `ContractMetadata` documents that `lot_size`, `multiplier`, and `as_of` are not defaulted and must come from a source of record:

- Fields: `lot_size`, `multiplier`, `tick_size` (approx. lines 60–75)
- Per-lot risk: `(entry - stop) * lot_size * multiplier` (approx. lines 329–331)
- Quantity: `lots * contract.lot_size` (approx. line 346)
- Exposure: `entry * quantity * multiplier` (approx. line 348)

### 2.2 Kite / NFO master: lot size yes, multiplier no

`src/integrations/kite/nfo_instruments.py` — `OptionContract` stores `lot_size` and `tick_size` only (approx. lines 35–44, 230–245). Required master columns: `instrument_token`, `expiry`, `strike`, `lot_size`, `tick_size`. **No multiplier column is read or stored.**

Design already recorded this gap:

- `docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md` §1 table and O4 rows:  
  “Kite NFO master gives lot size and tick size. **Multiplier has no source in Kite data and needs an owner value.**”
- `docs/handoff/ROADMAP_AND_OPEN_BLOCKERS.md`: O4 open; blocks S7.

### 2.3 Interim paper multiplier = 1

`src/integrations/kite/option_selection.py` — `SelectionConfig.paper_multiplier: Decimal = Decimal("1")` with comment that O4 is unresolved (approx. lines 41–42).

`src/integrations/kite/option_quotes.py` — `to_market_observation(..., multiplier=settings.paper_multiplier)` (approx. lines 219–220).

### 2.4 PAPER persistence and P&L

`src/options_paper/service.py`:

- Entry stores `quantity=decision.quantity`, `multiplier=decision.trace["multiplier"]` (approx. lines 253–255)
- Exit: `gross = (price - entry) * qty * mult`; `costs = (tx + slip) * lots`; `net = gross - costs` (approx. lines 343–347)
- Unrealised uses the same gross formula (approx. lines 366–368)

### 2.5 Desk observation → sizing bridge

`src/desk_ops/replay.py` — `_contract_for` builds `ContractMetadata` from observation `lot_size` and `multiplier` (approx. lines 606–618). Synthetic fallback uses `lot_size=10`, `multiplier=Decimal("1")` (approx. lines 622–630).

### 2.6 Snapshot adapter still gated on O4

`src/desk_ops/feeds.py` — `KiteOptionsFeed.snapshot` raises `KiteNotEnabledError` awaiting O4 (approx. lines 155–170).  
`OptionsChainSnapshot.rows` are `ChainRow` objects whose `contract` is `ContractMetadata` (`src/options_engine/engine.py` approx. lines 64–69) — enabling snapshot **must** supply a multiplier on every row.

### 2.7 Tests demonstrating current behaviour (multiplier = 1)

| Test | What it shows |
|---|---|
| `tests/test_option_risk_sizing.py` | Fixture `lot_size=10`, `multiplier=1`; comment `(100.50-95)*10*1`; `quantity == 140` for 14 lots |
| `tests/test_options_exit_atomicity.py` | `_expected_pnl(..., qty=150)` uses `(price-entry)*qty` with comment “multiplier 1” |
| Recorded/paired fixtures | `"multiplier": "1"` with explicit `lot_size` |
| `tests/test_kite_live_market_data.py` | Live observation path uses `multiplier=Decimal("1")` |

### 2.8 Authoritative lot-size source already used

**Verified:** for NIFTY options ingestion, lot size is taken from the **Kite NFO instrument master** field `lot_size` via `validate_master_rows` / `_build_contract`. That is the project’s operational source for lot size and tick size today.

**Not verified in this task:** whether that Kite field always matches the NSE circular on every day without exception (would require a live master sample vs NSE notice; out of scope here).

---

## 3. Source-of-record recommendation

### Verified facts

1. Kite NFO instruments do **not** expose a multiplier field used by this repo.
2. Under current formulas, rupee scale is already applied once through `quantity = lots * lot_size` when `multiplier = 1`.
3. Setting `multiplier` to `lot_size` (or any value other than 1) while keeping `quantity = lots * lot_size` would **scale P&L and exposure a second time** (double-count).
4. Charges are applied **per lot × lots**, independent of multiplier — so an inflated multiplier would distort gross/net without a matching cost scale.
5. Enabling `KiteOptionsFeed.snapshot` requires every `ChainRow.contract` to carry a positive multiplier; there is no Kite field to copy.

### Assumptions (not proven by repo evidence alone)

1. **NSE NIFTY index options** are valued in INR as roughly  
   `(premium change in points) × (units in the position)`,  
   where units come from exchange lot size — i.e. there is no additional hidden contract multiplier beyond lot size for rupee P&L.
2. Therefore the desk’s abstract `multiplier` field, for NIFTY options under the existing quantity convention, should be the constant **1**, documented as an **owner-approved source-of-record**, not invented from Kite.

### Recommendation

| Field | Source of record | Value |
|---|---|---|
| `lot_size` | Kite NFO master `lot_size` (existing) | Per contract, dynamic |
| `tick_size` | Kite NFO master `tick_size` (existing) | Per contract, dynamic |
| `multiplier` | **Owner-approved constant** (not Kite) | **`1`** for NIFTY options under current `quantity = lots * lot_size` convention |

No additional Kite / NSE master field is required **if** the owner accepts multiplier = 1 as the SoR for this quantity convention.  
If the owner instead defines quantity as “number of lots” only, then multiplier would need to equal lot size — that would be a **different convention** and would require coordinated formula changes (explicitly out of scope until decided).

---

## 4. Is multiplier = 1 mathematically appropriate?

**Yes, under the existing quantity convention.**

With `quantity = lots * lot_size` and `multiplier = 1`:

```text
gross = Δpremium * lots * lot_size
```

which matches the intended “premium points × exchange units” scale used throughout PAPER tests.

With `multiplier = lot_size` and the same quantity:

```text
gross = Δpremium * lots * lot_size * lot_size   # double-count — incorrect under current convention
```

So **keeping multiplier = 1 is the consistent choice** unless the owner changes the quantity convention.

---

## 5. Exact owner decision required

Approve **one** of the following (wording for sign-off):

> **O4 decision (recommended):**  
> For NIFTY CE/PE desk valuation, `ContractMetadata.multiplier` is the constant **1**, with source-of-record = owner approval.  
> Exchange units remain `quantity = lots * lot_size` using Kite NFO `lot_size`.  
> This does **not** change any formula; it only closes the SoR gap so S7 may proceed.

**Reject / alternate** (would block S7 until redesign):

> Quantity shall mean lots only; multiplier shall equal lot size (or another value).  
> Then sizing, PAPER P&L, fixtures, and analytics must be redesigned together — not a silent constant flip.

Until one of these is signed, leave interim `paper_multiplier = 1` and keep `KiteOptionsFeed.snapshot` disabled.

---

## 6. Minimal implementation changes after approval

Do **not** apply these until O4 is signed. Suggested minimal set:

1. **Record the decision** in `docs/handoff/ROADMAP_AND_OPEN_BLOCKERS.md` and L12.2 O4 row (Open → Resolved: multiplier = 1, SoR = owner).
2. **Single named constant** (e.g. `APPROVED_NIFTY_OPTIONS_MULTIPLIER = Decimal("1")`) used by:
   - `SelectionConfig.paper_multiplier` default / construction
   - Future `KiteOptionsFeed.snapshot` → `ContractMetadata.multiplier`
3. **Implement S7 adapter** in `KiteOptionsFeed`:
   - Build `OptionsChainSnapshot` from live/selected quotes + `OptionContract`
   - Map each row to `ChainRow(contract=ContractMetadata(..., lot_size=contract.lot_size, multiplier=APPROVED_..., tick_size=...), quote=...)`
   - `status()` returns UNKNOWN on missing master, failed selection, stale quotes, crossed books (existing fail-closed rules)
4. **Do not** change `option_sizing` / PAPER P&L formulas if decision is “multiplier = 1”.
5. **Do not** invent a multiplier from lot size.

---

## 7. Focused tests required before enabling the snapshot adapter

Run only these (or equivalents) before flipping `snapshot` on — still no full suite, no live Kite, no prod DB:

1. **Invariant:** for fixture contracts with `multiplier=1`,  
   `gross == (exit-entry) * lots * lot_size` and  
   `gross != (exit-entry) * lots * lot_size * lot_size`.
2. **Snapshot mapping:** `KiteOptionsFeed.snapshot` populates `ContractMetadata.multiplier` with the approved constant and `lot_size` from the NFO contract.
3. **Fail-closed status:** missing selection / stale quote / crossed book → `status() == UNKNOWN`, no fabricated rows.
4. **No order APIs** on the adapter path.
5. **Regression:** existing `tests/test_option_risk_sizing.py`, `tests/test_options_exit_atomicity.py`, and M11 `tests/test_kite_live_market_data.py` remain green with multiplier 1.
6. **Refuse path until enabled:** current raise message may be replaced only after tests for the real adapter pass.

---

## 8. Stop condition

Investigation complete. No code or calculation changes were made in this milestone.  
Owner sign-off on §5 is the remaining gate before S7 / `KiteOptionsFeed.snapshot`.
