# QORVEX M2.0 Existing Data Inventory

**Audit Date:** 20 December 2026 | **Safety Gates:** `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`

## 1. PostgreSQL Databases (Distinct Periods, Not One Continuous Dataset)

| Database | Table | Instrument | Source | Timeframe | Earliest (IST) | Latest (IST) | Count | Incomplete | Duplicates | Storage Permission |
|---|---|---|---|---|---|---|---:|---:|---:|---|
| **`trading_desk`** | `market_bars` | `NIFTY` | `kite_historical` | `1m` | `2024-01-01 09:15` | `2026-12-09 15:29` | 270,804 | 0 | 0 | `AVAILABLE_PERMISSION_UNCONFIRMED` |
| **`trading_desk`** | `market_bars` | `NIFTY` | `kite_historical` | `5m` | `2024-01-01 09:15` | `2026-12-10 09:50` | 54,170 | 0 | 0 | `AVAILABLE_PERMISSION_UNCONFIRMED` |
| **`nifty_market_ops`** | `market_bars` | `NIFTY` | `kite_historical` | `1m` | `2026-12-14 09:15` | `2026-12-18 15:29` | 1,875 | 0 | 0 | `AVAILABLE_PERMISSION_UNCONFIRMED` |
| **`nifty_market_ops`** | `market_bars` | `NIFTY` | `kite_historical` | `5m` | `2026-12-14 09:15` | `2026-12-18 15:25` | 375 | 0 | 0 | `AVAILABLE_PERMISSION_UNCONFIRMED` |

- `instruments` table contains `1` row (`NIFTY`) in each database.
- **Missing Interval Between Databases:** `2026-12-09 15:30` (`1m`) / `2026-12-10 09:55` (`5m`) through `2026-12-11 15:29` IST.
- **Freshness:** Both databases are `STALE` as of Sunday 20 December 2026; Kite auth is currently expired (`exit 1`).
