# QORVEX M2.0 Market Breadth Requirements

| Breadth Metric | Exact Inputs Required | Calculation Status Today |
|---|---|---|
| **Advance / Decline** | Point-in-time NIFTY 50 constituent closes vs previous close | **CANNOT BE CALCULATED** (no constituent data) |
| **Weighted Advance / Decline** | Constituent returns × point-in-time index weights | **CANNOT BE CALCULATED** (no weights) |
| **% Above Moving Averages** | Multi-session constituent daily/intraday closes (20/50/200 DMA) | **CANNOT BE CALCULATED** |
| **Constituent Index Contribution** | Constituent point change × weight / divisor | **CANNOT BE CALCULATED** |
| **Sector Breadth** | Sector index returns + sector constituent adv/dec | **CANNOT BE CALCULATED** |
| **New Highs / Lows (52w / session)** | Rolling 252-day constituent highs/lows | **CANNOT BE CALCULATED** |
| **Breadth Divergence** | NIFTY index direction vs weighted/unweighted adv/dec | **CANNOT BE CALCULATED** |
| **Index Concentration** | Top-5 / Top-10 constituent weights & contribution share | **CANNOT BE CALCULATED** |

**Rule:** Missing constituent observations are never fabricated; `src/agents/market_sentiment/regime.py` already fails closed (`REGIME_INSUFFICIENT`) when breadth sample is below minimum.
