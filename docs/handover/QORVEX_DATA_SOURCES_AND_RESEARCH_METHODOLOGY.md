# QORVEX Data Sources & Research Methodology

## 1. Known Datasets & Permitted Uses

| Dataset / Store | Role | Permitted Use | Restrictions |
| :--- | :--- | :--- | :--- |
| **`trading_desk` (PostgreSQL 18)** | Trading desk & engine historical/operational bars | Live/operational NIFTY analysis & engine queries | Do not alter schema or import unverified CSVs |
| **`nifty_market_ops` (PostgreSQL 18)** | Live Kite collector 1m/5m NIFTY spot candles | Genuine live NIFTY ingestion & monitoring | Do not alter schema or mix synthetic data |
| **`research/candidate_datasets/NIFTY 50_5minute.csv`** | Offline historical NIFTY 5m CSV | Isolated offline price-structure, trend, ATR, volatility & regime research (with exclusions) | **PROVENANCE/LICENSING UNKNOWN.** Do NOT import into PostgreSQL or use for live trading. Not suitable for volume/VWAP. |
| **`src/macro_data/` (SQLite WAL)** | Official macro releases (US Treasury, EIA, RBI, MoSPI) | Causal `as_of` macro research | EIA requires `EIA_API_KEY`; RBI/MoSPI fail closed until configured |
| **`src/sector_intelligence/` (SQLite WAL)** | NSE sector registry, relative strength & permissions | Permission-gated sector research | Live/historical NSE sector feeds blocked (`AVAILABLE_PERMISSION_UNCONFIRMED` / `PAID_SUBSCRIPTION_REQUIRED`) |
| **`src/volatility_research/` (SQLite WAL)** | India VIX & NIFTY realised volatility research | Realised vol + permission-gated VIX research | Genuine VIX missing (`AVAILABLE_PERMISSION_UNCONFIRMED`); synthetic fixtures isolated |

## 2. Historical CSV Audit Findings (`research/candidate_datasets/NIFTY 50_5minute.csv`)

- **Rows:** `204,167` | **Dates:** `2,734` | **Range:** `2015-01-09` to `2026-01-22`
- **Volume:** All volume values are `0` (unusable for volume or VWAP analysis).
- **Anomalies:** `8` identified intraday gap events, `22` short/partial sessions, `1` discrepant final overlapping candle.
- **Cross-check vs PostgreSQL:** `38,025` overlapping 5-minute timestamps; `38,024` exact OHLC matches.
- **Licensing:** `UNKNOWN`. Must remain isolated from live databases and execution.

## 3. Data Provenance Classifications

Every research dataset must explicitly tag observations as:
- `GENUINE_HISTORICAL`
- `GENUINE_LIVE`
- `DERIVED` (e.g., `DERIVED_REALISED_VOLATILITY`, `DERIVED_ANALYTICS`)
- `SYNTHETIC_TEST_FIXTURE` (excluded by default from research queries; never presented as real market data)

## 4. Temporal & Bias Controls

- **Timestamps:** Separate `observation_period`, `publication_timestamp`, `retrieval_timestamp`, and `revision_timestamp`.
- **`as_of` Queries:** Only return observations/revisions whose `publication_timestamp` / `revision_timestamp` is `<= as_of`. Unknown release timestamps (`RELEASE_UNKNOWN`) are excluded by default.
- **Missing Observations:** Missing bars/periods remain `None` / `MISSING_DATA`; never forward-fill or impute silently.
- **Look-Ahead & Survivorship Bias:** Chronological train/out-of-sample splits only; historical constituent/sector membership must use point-in-time `effective_from`/`effective_to` dates.
