# M2.5 Data Quality Checks and Purpose-Specific Certification

Certification is a research-data statement only (`RESEARCH_DATA_CERTIFICATION_ONLY_NO_TRADING_AUTHORITY`). It grants no trading authority.

## 1. Permission model

| State | Gate result |
| :--- | :--- |
| `AVAILABLE_AND_AUTHORISED` | Passes only for uses explicitly granted |
| `AVAILABLE_PERMISSION_UNCONFIRMED` | Always denied |
| `PAID_SUBSCRIPTION_REQUIRED` | Always denied |
| `BLOCKED` | Always denied |
| `NOT_AVAILABLE` | Always denied |

The six uses are `READ`, `LOCAL_TEMPORARY_PROCESSING`, `PERMANENT_STORAGE`, `HISTORICAL_REPLAY`, `REDISTRIBUTION` and `RESEARCH_USE`. They are evaluated independently, so a grant for one never implies another. `GENUINE_HISTORICAL` rows additionally require `HISTORICAL_REPLAY`. Unregistered sources and sources without a permission record are denied.

Default register (permission records are append-only):

| Source | State | Granted uses |
| :--- | :--- | :--- |
| `NIFTY_HISTORICAL_CSV_5M` | AVAILABLE_PERMISSION_UNCONFIRMED | none |
| `NSE_CALENDAR_JSON` | AVAILABLE_AND_AUTHORISED | read, temporary processing, research |
| `M2_1_OFFICIAL_MACRO` | AVAILABLE_AND_AUTHORISED | all except redistribution |
| `M2_2_SECTOR_FEEDS` | AVAILABLE_PERMISSION_UNCONFIRMED | none |
| `M2_3_INDIA_VIX` | AVAILABLE_PERMISSION_UNCONFIRMED | none |
| `M2_4_CONSTITUENT_PRICES` | PAID_SUBSCRIPTION_REQUIRED | none |
| `KITE_NIFTY_POSTGRES_BARS` | AVAILABLE_PERMISSION_UNCONFIRMED | none |
| `QORVEX_SYNTHETIC_DATASET_FIXTURES` | AVAILABLE_AND_AUTHORISED | all except redistribution; synthetic provenance only |

## 2. Provenance and partitions

The four provenance classes are `GENUINE_HISTORICAL`, `GENUINE_LIVE`, `DERIVED` and `SYNTHETIC_TEST_FIXTURE`. A dataset belongs to the `SYNTHETIC` partition if and only if its source type is `SYNTHETIC_TEST_FIXTURE`.

The partitions are kept apart in four ways:

- Mixed rows are rejected at build time.
- `PROV_CLASSIFICATION` fails if synthetic and genuine rows were ever combined.
- Synthetic dataset IDs carry the `synthetic-` prefix.
- The catalogue hides the synthetic partition by default.

Synthetic data is never used in place of missing genuine observations.

## 3. Quality checks

Every check returns `PASS`, `WARN`, `FAIL` or `NOT_APPLICABLE` with metrics. The overall status is the worst result. No check modifies data: missing observations are counted, never filled, and unknown schedules report `None`, never `0`.

| Category | Check | FAIL when | WARN when |
| :--- | :--- | :--- | :--- |
| Structural | `STRUCT_REQUIRED_FIELDS` | A required field is missing or null | — |
| | `STRUCT_DATA_TYPES` | A record is rejected for a non-numeric or non-finite value | — |
| | `STRUCT_NULL_VALUES` | — | Optional fields are null (kept as unavailable) |
| | `STRUCT_DUPLICATES` | Rows share a key but conflict (all excluded) | Exact duplicates were collapsed |
| | `STRUCT_UNIQUE_KEYS` | A key is not unique | — |
| | `STRUCT_INVALID_TIMESTAMPS` | A timestamp cannot be parsed | — |
| Temporal | `TEMP_MONOTONIC_SOURCE_ORDER` | — | Source rows are out of order (re-sorted) |
| | `TEMP_TIMEZONE_CONSISTENCY` | — | More than one UTC offset appears in the source |
| | `TEMP_FUTURE_OBSERVATIONS` | A row after `as_of` remains | — |
| | `TEMP_AS_OF_AVAILABILITY` | — | Rows with unknown availability were excluded |
| | `TEMP_MISSING_INTERVALS` | — | Expected observations are absent (missing ranges counted) |
| | `TEMP_UNEXPECTED_GAPS` | — | Interior gaps exist in otherwise observed sessions, or spacing exceeds 3x the median when no schedule exists |
| | `TEMP_SESSION_ALIGNMENT` | — | Bars fall outside NSE session slots, or dates lie outside verified calendar ranges |
| OHLC | `OHLC_RELATIONSHIPS` | High or low is inconsistent with open, close or each other | — |
| | `OHLC_NON_NEGATIVE_PRICES` | A price is negative | A price is zero |
| Volume | `VOLUME_INTEGRITY` | A volume is negative | Volume is missing, zero, constant or spiky (`volume_usable=false`) |
| Provenance | `PROV_SOURCE_IDENTIFIED` | The source is unregistered or a row comes from another source | — |
| | `PROV_PERMISSION` | Build uses are not authorised | Research use is not authorised |
| | `PROV_REVISION_INFO` | — | Rows lack upstream revision IDs |
| | `PROV_CLASSIFICATION` | Synthetic and genuine rows are mixed | — |
| | `PROV_SOURCE_QUALITY_FLAGS` | — | Source quality flags other than `VALID` are present |
| | `PROV_UPSTREAM_REJECTIONS` | — | Upstream permission or classification refused rows |
| | `PROV_LINEAGE` | No transformations are recorded | — |
| Coverage | `COVERAGE_COMPLETENESS` | The dataset is empty | Observations or sessions are missing |
| | `COVERAGE_FRESHNESS` | — | A series' latest row is older than the threshold before `min(as_of, end)` |

Volume is usable only when all five conditions hold: no missing values, no negative values, at least one non-zero value, zero values at or below 5% of rows, and volume not constant.

Expected schedules:

- `NSE_EQUITY_SESSIONS` uses `NseMarketCalendar`. For 1m and 5m it takes bar opens inside `[start, end)`; for 1d it uses IST trading dates. Sessions are classified as missing, short (contiguous but incomplete) or gap (interior holes). A date counts as unverified only if it contributes expected observations.
- `CONTINUOUS` steps by the timeframe.
- `MONTHLY` produces calendar months.
- `NONE` has no schedule, so coverage is reported as undetermined.

## 4. Certification

`assess_suitability` produces a **technical status** from data quality alone and a **final status** that also applies the partition and research permission.

| Purpose | Families | Min rows | Min coverage | Min span | Other |
| :--- | :--- | ---: | ---: | ---: | :--- |
| Price structure | OHLC, sector OHLC | 100 | 90% | 1 day | |
| Trend and regime | OHLC, sector OHLC | 200 | 90% | 30 days | |
| Realised volatility | OHLC, sector OHLC, volatility value | 30 | 90% | 20 days | |
| Volume and VWAP | OHLC, sector OHLC | 100 | 90% | 1 day | volume must be usable |
| Breadth | breadth prices | 20 | 80% | 1 day | at least 5 series |
| Macro | macro value | 12 | 90% | 180 days | |
| Sector relative strength | sector OHLC | 60 | 90% | 30 days | at least 2 series |
| Historical quantitative | OHLC, sector OHLC | 1000 | 95% | 365 days | |

The technical status takes the first rule that matches:

1. The family does not apply to the purpose: `REJECTED`.
2. The dataset is empty: `INSUFFICIENT_DATA`.
3. A relevant check fails (coverage completeness is excluded, because thresholds handle it): `REJECTED`.
4. The purpose needs volume but volume is unusable: `REJECTED`.
5. Series count, row count, span or coverage is below the minimum: `INSUFFICIENT_DATA`.
6. Any of the following applies: `CERTIFIED_WITH_LIMITATIONS`.
   - Warnings are present.
   - Coverage is undetermined.
   - Volume is unusable (for purposes that do not need it).
   - There are recommended exclusions: gap sessions, short sessions or unverified calendar dates.
7. Otherwise: `CERTIFIED`.

The final status is `SYNTHETIC_ONLY` for the synthetic partition. Otherwise it is `PERMISSION_BLOCKED` when `RESEARCH_USE` is denied, and otherwise it equals the technical status. When the manifest, quality report or permission evidence is missing, the result is `UNKNOWN`. Assessments made by `DatasetBuilder.certify` are appended and never overwritten. The service computes suitability without persisting it.

## 5. Historical NIFTY CSV (findings unchanged)

The recorded findings are stored verbatim in the CSV source's `known_findings`:

- 204,167 rows over 2,734 dates.
- 100% zero volume.
- 8 intraday gap sessions and 22 short or partial sessions.
- 135 records outside 09:15–15:25 IST.
- An incomplete final 2026-01-22 14:25 bar.
- Licensing UNKNOWN.

How M2.5 applies them:

- **Permission.** The source is `AVAILABLE_PERMISSION_UNCONFIRMED` with no grants. Every build is `PERMISSION_BLOCKED` before the file is opened, and certification of any build from it would be `PERMISSION_BLOCKED`.
- **Price-based research.** A dataset with the same characteristics comes out technically `CERTIFIED_WITH_LIMITATIONS` for price structure. Its recommended exclusions list the gap and partial sessions, and it carries a `VOLUME_UNUSABLE` limitation. This matches "may be suitable for isolated price-based research after applying documented exclusions."
- **Volume and VWAP.** The same dataset is technically `REJECTED` (`VOLUME_UNUSABLE ... all_zero=True`). This matches "not suitable for volume/VWAP research."
- The CSV itself was not read or modified in M2.5. The test `test_csv_like_findings_are_preserved` demonstrates both outcomes on a synthetic replica.

Using the CSV in a build requires a recorded owner decision granting at least `READ` and `LOCAL_TEMPORARY_PROCESSING`. A non-persisted assessment needs only those two. Storage needs `PERMANENT_STORAGE` as well, genuine historical replay needs `HISTORICAL_REPLAY`, and certification beyond `PERMISSION_BLOCKED` needs `RESEARCH_USE`.
