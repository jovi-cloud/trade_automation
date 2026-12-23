# QORVEX M2.1: Official Macroeconomic Sources & Permissions

| Source ID | Organisation | Indicators | Access Method | Auth / Credential Requirement | Licensing / Attribution |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `US_TREASURY` | U.S. Department of the Treasury | `UST_10Y_YIELD`, `UST_2Y_YIELD`, `UST_3M_YIELD` | Official Daily Par Yield Curve CSV (`home.treasury.gov`) | None (public endpoint) | `OFFICIAL_PUBLIC_NO_KEY` |
| `EIA` | U.S. Energy Information Administration | `EIA_BRENT_SPOT_USD`, `EIA_WTI_SPOT_USD` | Official Open Data API v2 (`api.eia.gov/v2/petroleum/pri/spt/data/`) | Requires `EIA_API_KEY` env var; fails closed with `MacroSourceUnavailableError` when absent | `OFFICIAL_PUBLIC_API_KEY_REQUIRED` |
| `RBI_DBIE` | Reserve Bank of India | `RBI_REPO_RATE` | Official RBI DBIE structured export (`data.rbi.org.in`) | Portal/session export or configured feed; live fetch fails closed unless configured | `OFFICIAL_PUBLIC_ATTRIBUTED` |
| `MOSPI` | Ministry of Statistics & Programme Implementation | `IN_CPI_YOY`, `IN_IIP_YOY`, `IN_GDP_YOY` | Official MoSPI / eSankhyiki structured release (`mospi.gov.in`) | Official release payload or configured feed; live fetch fails closed unless configured | `OFFICIAL_PUBLIC_ATTRIBUTED` |

## Limitations

- `EIA` live fetching requires an operator-supplied `EIA_API_KEY`; without it, `EiaCrudeOilAdapter.fetch_live()` raises `MacroSourceUnavailableError` and `MacroIngestionService.ingest_live()` records a `FAILED` batch and `INGESTION_FAILED` quality event.
- `RBI_DBIE` and `MOSPI` automated live endpoints are not hard-coded to unofficial scrapers; they accept official structured payloads cleanly and fail closed on `fetch_live()` until an official feed URL/credential is configured.
- No unofficial scraping, paid vendor APIs, or fabricated/interpolated observations are used anywhere in `src/macro_data/`.
