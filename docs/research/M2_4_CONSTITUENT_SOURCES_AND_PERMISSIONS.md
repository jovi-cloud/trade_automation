# QORVEX M2.4: Constituent Sources and Permissions

## 1. Permission States

| State | Meaning | Gate result |
| :--- | :--- | :--- |
| `AVAILABLE_AND_AUTHORISED` | Owner has recorded explicit authorisation, with stated storage and replay rights | Allowed only for the uses its rights cover |
| `AVAILABLE_PERMISSION_UNCONFIRMED` | Data is technically reachable but rights are not confirmed | **Refused** |
| `PAID_SUBSCRIPTION_REQUIRED` | Requires a commercial licence not held | **Refused** |
| `BLOCKED` | Prohibited by owner policy | **Refused** |
| `NOT_AVAILABLE` | No such data exists locally | **Refused** |

The gate (`registry.evaluate_permission`) additionally refuses:

- unregistered sources or sources with no effective permission record;
- ingestion without `storage_permission`;
- `GENUINE_HISTORICAL` ingestion or historical research without `historical_replay_permission`;
- synthetic provenance from a non-synthetic source, and any genuine provenance from the synthetic source;
- permission records whose `effective_date` is in the future.

Permission history is append-only (`breadth_permissions`); the latest record effective now applies. Read queries re-check permission, so a revoked source's rows disappear from genuine results.

## 2. Candidate Sources (seeded catalogue)

| Source ID | Description | Status | Storage | Replay | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `NSE_INDICES_LICENSED_CONSTITUENTS` | NSE Indices licensed membership, weights and history | `PAID_SUBSCRIPTION_REQUIRED` | No | No | `M2_0_NIFTY_CONSTITUENT_DATA_AUDIT.md` |
| `NSE_PUBLIC_WEBSITE_CONSTITUENTS` | Current constituent list on the NSE website | `AVAILABLE_PERMISSION_UNCONFIRMED` | No | No | Public visibility ≠ automated retrieval or storage rights |
| `NSE_WEBSITE_AUTOMATED_SCRAPING` | Programmatic NSE page extraction | `BLOCKED` | No | No | Owner policy: no scraping |
| `KITE_CONSTITUENT_HISTORICAL_CANDLES` | Kite Connect equity instruments / historical candles | `AVAILABLE_PERMISSION_UNCONFIRMED` | No | No | Storage and replay clarification `PENDING_ZERODHA` |
| `LOCAL_HISTORICAL_CONSTITUENT_ARCHIVE` | Local point-in-time archive | `NOT_AVAILABLE` | No | No | `nifty_market_ops` holds NIFTY index bars only |
| `QORVEX_SYNTHETIC_FIXTURES` | Deterministic test fixtures | `AVAILABLE_AND_AUTHORISED` (synthetic only) | Yes | Yes | Accepted only with `SYNTHETIC_TEST_FIXTURE` provenance |

No source was contacted during M2.4. No subscription was purchased or activated.

## 3. Currently Unavailable

- Genuine point-in-time NIFTY 50 membership history (additions, removals, effective dates).
- Historical constituent weights / free-float factors.
- Genuine constituent OHLC history with confirmed storage and replay rights.
- Corporate-action adjusted constituent prices.

Consequently every genuine-mode service query currently returns `UNAVAILABLE` membership (`NO_AUTHORISED_GENUINE_POINT_IN_TIME_MEMBERSHIP`) and an `UNKNOWN_STALE_OR_UNAVAILABLE` regime. Today's constituent list is never substituted for historical membership, and weights are never inferred.

## 4. Requirements to Enable Genuine Ingestion

1. Obtain written rights from the provider covering automated retrieval, permanent local storage and historical replay for research (e.g. an NSE Indices licence or a licensed vendor; Zerodha written confirmation for Kite candles).
2. Record the decision in the store (`record_permission`) with status `AVAILABLE_AND_AUTHORISED`, accurate `storage_permission` / `historical_replay_permission`, an `effective_date`, and an `evidence_reference` pointing at the licence or correspondence. This is an owner action.
3. Build a separate, owner-approved ingestion job that maps the provider's data into `ConstituentMembership`, `PriceObservation` and `ConstituentWeight` with genuine provenance, real `published_at` / `retrieved_at` timestamps and membership tenures with effective dates. Not implemented in M2.4.
4. Validate coverage and survivorship (e.g. membership counts per date equal 50, removed companies retained) before any analytic is treated as evidence.

## 5. Why Synthetic Fixtures Are Not Market Evidence

Synthetic fixtures are hand-constructed price paths and memberships designed to exercise specific code paths (e.g. "five constituents, one advancing"). They encode the test author's assumptions, not market behaviour. They prove that calculations, temporal filtering and permission gates behave as specified; they say nothing about actual NIFTY breadth, participation or leadership. They are therefore stored in a separate partition, excluded from the default `GENUINE_ONLY` mode, and every synthetic result carries `SYNTHETIC_TEST_FIXTURE_NOT_MARKET_EVIDENCE`.
