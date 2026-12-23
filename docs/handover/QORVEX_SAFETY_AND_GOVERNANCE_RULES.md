# QORVEX Safety and Governance Rules

## 1. Execution Safety Gates (Non-Negotiable)

- `REAL_EXECUTION_AVAILABLE = False`
- `order_mutation_enabled() = False`
- **Never** enable live execution or modify safety flags without explicit owner authorisation.
- **Never** place, modify, or cancel genuine broker orders.

## 2. Anti-Fabrication & Index-Only Policy

Never fabricate:
- Market observations, ticks, or historical candles.
- Option contracts, option-chain data, Greeks, implied volatility, or PCR.
- Prices, fills, or trading results.

**NFO / options access is deferred** until the owner explicitly enables it through Zerodha. Until then:
- Genuine NIFTY index data remains strictly separate from options functionality.
- Do not simulate or present options functionality as available, and do not infer option prices or executable options signals.

## 3. Owner-Approved Risk Configuration (`config/operator/desk_config.json`)

- **Verified SHA-256:** `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`
- **Verified Approved Settings (from `config/operator/desk_config.json`):**
  - `owner_approved`: `true`
  - `environment`: `"PAPER_LIVE_DATA"`
  - `risk_profile_id`: `"risk-048a296946848830"`
  - `risk_profile_approved_at`: `"2026-12-17T08:21:27.801608+00:00"`
  - `per_trade_risk`: `"100"` (bounds `["100", "5000"]`)
  - `daily_loss_ceiling`: `"400"` (bounds `["100", "10000"]`)
  - `max_trades_per_day`: `3` (bounds `[1, 10]`)
  - `max_open_positions`: `1` (bounds `[1, 3]`)
  - `max_exposure`: `"10000"` (bounds `["10000", "500000"]`)
  - `max_spread_pct`: `"2"` (bounds `["0.5", "5"]`)
  - `min_volume`: `100` (bounds `[1, 1000]`)
  - `max_quote_age_seconds`: `10` (bounds `[1, 30]`)
  - `max_metadata_age_days`: `7` (bounds `[1, 30]`)
  - `cost_per_lot`: `transaction_costs="10"`, `slippage="5"`
- Do **not** modify `config/operator/desk_config.json` without explicit owner approval.

## 4. Broker, Regulatory & Operational Governance

- **Kite Session & 2FA:** Zerodha Kite Connect requires manual daily 2FA login and session renewal. Never automate 2FA or store passwords/secrets in code or docs.
- **Network & Broker Controls (P3–P7):** Static IP / whitelisting, Centralised Order Rate Control (`CentralOrderRateController`), Exchange Algo ID tagging, Broker RMS checks, Emergency Stop, and tamper-evident `AuditTrailStore` must remain enforced.
- **Separation of Concerns:** Broker authentication, market-data access, and order execution remain strictly separated.
- **No Secrets:** Never commit, log, or request passwords, API keys, or access tokens in source code or documentation.
