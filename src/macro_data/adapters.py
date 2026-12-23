"""Official macroeconomic source adapters and parsers for QORVEX M2.1.

Each adapter parses official source payloads (CSV, JSON, XML) into
``MacroObservationInput`` records without fabricating observations or
interpolating missing values. Live network fetches are optional and
fail closed with ``MacroSourceUnavailableError`` when credentials,
endpoints, or network connectivity are unavailable.
"""

from __future__ import annotations

import csv
import io
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Protocol, Sequence

from .models import (
    FREQ_DAILY,
    FREQ_EVENT,
    FREQ_MONTHLY,
    FREQ_QUARTERLY,
    QUALITY_PROVISIONAL,
    QUALITY_REVISED,
    QUALITY_UNKNOWN_RELEASE,
    QUALITY_VALID,
    RELEASE_UNKNOWN,
    MacroObservationInput,
    MacroSourceUnavailableError,
    MacroValidationError,
)
from .store import MacroDataStore


IST_OFFSET = "+05:30"


class MacroSourceAdapter(Protocol):
    """Protocol for official macroeconomic data adapters."""

    source_id: str

    def parse_payload(
        self,
        raw_payload: str | bytes,
        *,
        indicator_id: str | None = None,
        source_url: str | None = None,
    ) -> list[MacroObservationInput]:
        """Parse an official payload into validated observation inputs."""
        ...

    def fetch_live(
        self,
        *,
        indicator_id: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> list[MacroObservationInput]:
        """Fetch live observations from the official endpoint if permitted."""
        ...


def _to_decimal(raw: Any, *, field_name: str = "value") -> Decimal:
    text = str(raw).strip()
    if not text or text.upper() in {"N/A", "NA", "NULL", "NONE", "-", "."}:
        raise MacroValidationError(f"Missing or non-numeric {field_name}: {raw!r}")
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise MacroValidationError(f"Invalid decimal for {field_name}: {raw!r}") from exc


def _normalize_iso_timestamp(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        return RELEASE_UNKNOWN
    text = str(raw).strip()
    if text.upper() == RELEASE_UNKNOWN:
        return RELEASE_UNKNOWN
    # Accept YYYY-MM-DD by converting to end-of-day UTC or explicit ISO timestamp
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return f"{text}T00:00:00+00:00"
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MacroValidationError(f"Invalid ISO timestamp: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _http_get_text(url: str, *, timeout_seconds: float = 10.0, headers: Mapping[str, str] | None = None) -> str:
    req_headers = {"User-Agent": "QORVEX-MacroResearch/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MacroSourceUnavailableError(f"Official endpoint unreachable ({url}): {exc}") from exc


class UsTreasuryYieldAdapter:
    """Official US Treasury Daily Par Yield Curve CSV adapter.

    Official endpoint:
    https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&page&_format=csv
    Access: Free, no API key required.
    """

    source_id = "US_TREASURY"
    default_url_template = (
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
        "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&page&_format=csv"
    )
    column_to_indicator = {
        "10 Yr": "UST_10Y_YIELD",
        "2 Yr": "UST_2Y_YIELD",
        "3 Mo": "UST_3M_YIELD",
    }

    def parse_payload(
        self,
        raw_payload: str | bytes,
        *,
        indicator_id: str | None = None,
        source_url: str | None = None,
    ) -> list[MacroObservationInput]:
        text = raw_payload.decode("utf-8") if isinstance(raw_payload, bytes) else raw_payload
        if not text.strip():
            raise MacroValidationError("US Treasury CSV payload is empty.")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or "Date" not in reader.fieldnames:
            raise MacroValidationError("US Treasury CSV missing required 'Date' column.")

        target_columns = {
            col: ind
            for col, ind in self.column_to_indicator.items()
            if indicator_id is None or ind == indicator_id
        }
        if not target_columns:
            raise MacroValidationError(f"Unsupported US Treasury indicator_id: {indicator_id}")

        url = source_url or self.default_url_template.format(year=datetime.now(timezone.utc).year)
        results: list[MacroObservationInput] = []
        for row in reader:
            raw_date = (row.get("Date") or "").strip()
            if not raw_date:
                continue
            period = self._parse_treasury_date(raw_date)
            # US Treasury publishes daily par yields around 18:00 US/Eastern (~23:00 UTC)
            pub_ts = f"{period}T23:00:00+00:00"
            for col, ind_id in target_columns.items():
                raw_val = row.get(col)
                if raw_val is None or not str(raw_val).strip():
                    continue
                val = _to_decimal(raw_val, field_name=col)
                results.append(
                    MacroObservationInput(
                        indicator_id=ind_id,
                        observation_period=period,
                        publication_timestamp=pub_ts,
                        value=val,
                        unit="PERCENT",
                        frequency=FREQ_DAILY,
                        source_url=url,
                        currency="USD",
                        quality_status=QUALITY_VALID,
                    )
                )
        return results

    @staticmethod
    def _parse_treasury_date(raw_date: str) -> str:
        for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(raw_date, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        raise MacroValidationError(f"Unrecognized US Treasury date format: {raw_date!r}")

    def fetch_live(
        self,
        *,
        indicator_id: str | None = None,
        timeout_seconds: float = 10.0,
        year: int | None = None,
    ) -> list[MacroObservationInput]:
        target_year = year or datetime.now(timezone.utc).year
        url = self.default_url_template.format(year=target_year)
        text = _http_get_text(url, timeout_seconds=timeout_seconds)
        return self.parse_payload(text, indicator_id=indicator_id, source_url=url)


class EiaCrudeOilAdapter:
    """Official US Energy Information Administration (EIA) Open Data API v2 adapter.

    Official endpoint:
    https://api.eia.gov/v2/petroleum/pri/spt/data/
    Access: Free, requires ``EIA_API_KEY`` environment variable.
    """

    source_id = "EIA"
    endpoint_url = "https://api.eia.gov/v2/petroleum/pri/spt/data/"
    series_to_indicator = {
        "RBRTE": "EIA_BRENT_SPOT_USD",
        "RWTC": "EIA_WTI_SPOT_USD",
    }

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key

    def parse_payload(
        self,
        raw_payload: str | bytes,
        *,
        indicator_id: str | None = None,
        source_url: str | None = None,
    ) -> list[MacroObservationInput]:
        text = raw_payload.decode("utf-8") if isinstance(raw_payload, bytes) else raw_payload
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MacroValidationError(f"Invalid EIA JSON payload: {exc}") from exc

        if isinstance(payload, Mapping) and "error" in payload:
            raise MacroSourceUnavailableError(f"EIA API returned error: {payload['error']}")

        rows: Sequence[Mapping[str, Any]] = []
        if isinstance(payload, Mapping):
            response = payload.get("response")
            if isinstance(response, Mapping) and isinstance(response.get("data"), list):
                rows = response["data"]
            elif isinstance(payload.get("data"), list):
                rows = payload["data"]

        if not rows:
            return []

        url = source_url or self.endpoint_url
        results: list[MacroObservationInput] = []
        for row in rows:
            series = str(row.get("series") or "").strip().upper()
            mapped_indicator = self.series_to_indicator.get(series) or indicator_id
            if mapped_indicator is None:
                continue
            if indicator_id is not None and mapped_indicator != indicator_id:
                continue
            period = str(row.get("period") or "").strip()
            if not period:
                raise MacroValidationError("EIA row missing observation 'period'.")
            val = _to_decimal(row.get("value"), field_name="EIA value")
            pub_raw = row.get("publication_timestamp") or row.get("released_at")
            pub_ts = _normalize_iso_timestamp(pub_raw)
            quality = QUALITY_UNKNOWN_RELEASE if pub_ts == RELEASE_UNKNOWN else QUALITY_VALID
            results.append(
                MacroObservationInput(
                    indicator_id=mapped_indicator,
                    observation_period=period,
                    publication_timestamp=pub_ts,
                    value=val,
                    unit="USD_PER_BBL",
                    frequency=FREQ_DAILY,
                    source_url=url,
                    currency="USD",
                    quality_status=quality,
                )
            )
        return results

    def fetch_live(
        self,
        *,
        indicator_id: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> list[MacroObservationInput]:
        key = self._api_key or os.environ.get("EIA_API_KEY", "").strip()
        if not key:
            raise MacroSourceUnavailableError(
                "EIA_API_KEY is not configured; cannot query official EIA Open Data API v2."
            )
        url = (
            f"{self.endpoint_url}?api_key={key}&frequency=daily&data[0]=value"
            "&facets[series][]=RBRTE&sort[0][column]=period&sort[0][direction]=desc&length=30"
        )
        text = _http_get_text(url, timeout_seconds=timeout_seconds)
        return self.parse_payload(text, indicator_id=indicator_id, source_url=self.endpoint_url)


class RbiPolicyRateAdapter:
    """Official Reserve Bank of India (RBI / DBIE) structured JSON/CSV adapter.

    Official portal: https://data.rbi.org.in/
    Supports structured RBI policy rate (Repo Rate) and FX reserve payloads.
    """

    source_id = "RBI_DBIE"
    endpoint_url = "https://data.rbi.org.in/"

    def parse_payload(
        self,
        raw_payload: str | bytes,
        *,
        indicator_id: str | None = None,
        source_url: str | None = None,
    ) -> list[MacroObservationInput]:
        text = raw_payload.decode("utf-8") if isinstance(raw_payload, bytes) else raw_payload
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MacroValidationError(f"Invalid RBI JSON payload: {exc}") from exc

        records = payload.get("records", []) if isinstance(payload, Mapping) else payload
        if not isinstance(records, list):
            raise MacroValidationError("RBI payload must contain a list of records.")

        url = source_url or self.endpoint_url
        results: list[MacroObservationInput] = []
        for rec in records:
            ind = str(rec.get("indicator_id") or indicator_id or "RBI_REPO_RATE").strip()
            if indicator_id is not None and ind != indicator_id:
                continue
            period = str(rec.get("observation_period") or rec.get("effective_date") or "").strip()
            if not period:
                raise MacroValidationError("RBI record missing observation_period / effective_date.")
            val = _to_decimal(rec.get("value"), field_name="RBI value")
            pub_ts = _normalize_iso_timestamp(rec.get("publication_timestamp"))
            rev_ts = (
                _normalize_iso_timestamp(rec["revision_timestamp"])
                if rec.get("revision_timestamp")
                else None
            )
            quality = str(rec.get("quality_status") or (QUALITY_UNKNOWN_RELEASE if pub_ts == RELEASE_UNKNOWN else QUALITY_VALID))
            if rev_ts and quality == QUALITY_VALID:
                quality = QUALITY_REVISED
            results.append(
                MacroObservationInput(
                    indicator_id=ind,
                    observation_period=period,
                    publication_timestamp=pub_ts,
                    value=val,
                    unit=str(rec.get("unit") or "PERCENT"),
                    frequency=str(rec.get("frequency") or FREQ_EVENT),
                    source_url=str(rec.get("source_url") or url),
                    currency=rec.get("currency"),
                    revision_timestamp=rev_ts,
                    quality_status=quality,
                )
            )
        return results

    def fetch_live(
        self,
        *,
        indicator_id: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> list[MacroObservationInput]:
        raise MacroSourceUnavailableError(
            "RBI DBIE automated bulk endpoint requires interactive/session-backed portal export or configured RBI_DBIE_FEED_URL."
        )


class MospiMacroAdapter:
    """Official MoSPI (CPI, IIP, GDP) structured JSON adapter.

    Official portal: https://mospi.gov.in/ (eSankhyiki)
    Explicitly preserves provisional vs. revised release status and exact
    publication timestamps to prevent look-ahead leakage.
    """

    source_id = "MOSPI"
    endpoint_url = "https://mospi.gov.in/"

    def parse_payload(
        self,
        raw_payload: str | bytes,
        *,
        indicator_id: str | None = None,
        source_url: str | None = None,
    ) -> list[MacroObservationInput]:
        text = raw_payload.decode("utf-8") if isinstance(raw_payload, bytes) else raw_payload
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MacroValidationError(f"Invalid MoSPI JSON payload: {exc}") from exc

        records = payload.get("releases", []) if isinstance(payload, Mapping) else payload
        if not isinstance(records, list):
            raise MacroValidationError("MoSPI payload must contain a list of releases.")

        url = source_url or self.endpoint_url
        results: list[MacroObservationInput] = []
        for rec in records:
            ind = str(rec.get("indicator_id") or indicator_id or "").strip()
            if not ind:
                raise MacroValidationError("MoSPI release missing indicator_id.")
            if indicator_id is not None and ind != indicator_id:
                continue
            period = str(rec.get("observation_period") or "").strip()
            if not period:
                raise MacroValidationError("MoSPI release missing observation_period.")
            val = _to_decimal(rec.get("value"), field_name="MoSPI value")
            pub_ts = _normalize_iso_timestamp(rec.get("publication_timestamp"))
            rev_ts = (
                _normalize_iso_timestamp(rec["revision_timestamp"])
                if rec.get("revision_timestamp")
                else None
            )
            status_flag = str(rec.get("release_status") or "").strip().upper()
            if pub_ts == RELEASE_UNKNOWN:
                quality = QUALITY_UNKNOWN_RELEASE
            elif status_flag == "REVISED" or rev_ts is not None:
                quality = QUALITY_REVISED
            elif status_flag == "PROVISIONAL":
                quality = QUALITY_PROVISIONAL
            else:
                quality = QUALITY_VALID
            freq = str(rec.get("frequency") or (FREQ_QUARTERLY if "GDP" in ind else FREQ_MONTHLY))
            results.append(
                MacroObservationInput(
                    indicator_id=ind,
                    observation_period=period,
                    publication_timestamp=pub_ts,
                    value=val,
                    unit=str(rec.get("unit") or "PERCENT_YOY"),
                    frequency=freq,
                    source_url=str(rec.get("source_url") or url),
                    currency=rec.get("currency"),
                    revision_timestamp=rev_ts,
                    quality_status=quality,
                )
            )
        return results

    def fetch_live(
        self,
        *,
        indicator_id: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> list[MacroObservationInput]:
        raise MacroSourceUnavailableError(
            "MoSPI eSankhyiki automated JSON endpoint is not configured; supply an official MoSPI release payload or configure MOSPI_FEED_URL."
        )


def register_default_m2_1_catalog(store: MacroDataStore) -> None:
    """Register the official M2.1 sources and core macroeconomic indicators."""
    sources = [
        dict(
            source_id="RBI_DBIE",
            organisation="Reserve Bank of India",
            name="RBI Database on Indian Economy (DBIE)",
            access_method="OFFICIAL_STRUCTURED_EXPORT",
            endpoint_url="https://data.rbi.org.in/",
            licensing_status="OFFICIAL_PUBLIC_ATTRIBUTED",
        ),
        dict(
            source_id="MOSPI",
            organisation="Ministry of Statistics and Programme Implementation (India)",
            name="MoSPI eSankhyiki Official Releases",
            access_method="OFFICIAL_STRUCTURED_RELEASE",
            endpoint_url="https://mospi.gov.in/",
            licensing_status="OFFICIAL_PUBLIC_ATTRIBUTED",
        ),
        dict(
            source_id="US_TREASURY",
            organisation="U.S. Department of the Treasury",
            name="Daily Treasury Par Yield Curve Rates",
            access_method="OFFICIAL_HTTP_CSV",
            endpoint_url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/",
            licensing_status="OFFICIAL_PUBLIC_NO_KEY",
        ),
        dict(
            source_id="EIA",
            organisation="U.S. Energy Information Administration",
            name="EIA Open Data API v2 (Petroleum Spot Prices)",
            access_method="OFFICIAL_REST_API_KEY",
            endpoint_url="https://api.eia.gov/v2/petroleum/pri/spt/data/",
            licensing_status="OFFICIAL_PUBLIC_API_KEY_REQUIRED",
        ),
    ]
    for src in sources:
        store.register_source(**src)

    indicators = [
        dict(
            indicator_id="RBI_REPO_RATE",
            source_id="RBI_DBIE",
            name="RBI Policy Repo Rate",
            country="IN",
            unit="PERCENT",
            frequency=FREQ_EVENT,
            expected_lag_days=1,
        ),
        dict(
            indicator_id="IN_CPI_YOY",
            source_id="MOSPI",
            name="India CPI Combined Inflation YoY",
            country="IN",
            unit="PERCENT_YOY",
            frequency=FREQ_MONTHLY,
            expected_lag_days=15,
        ),
        dict(
            indicator_id="IN_IIP_YOY",
            source_id="MOSPI",
            name="India Index of Industrial Production YoY",
            country="IN",
            unit="PERCENT_YOY",
            frequency=FREQ_MONTHLY,
            expected_lag_days=45,
        ),
        dict(
            indicator_id="IN_GDP_YOY",
            source_id="MOSPI",
            name="India Real GDP Growth YoY",
            country="IN",
            unit="PERCENT_YOY",
            frequency=FREQ_QUARTERLY,
            expected_lag_days=65,
        ),
        dict(
            indicator_id="UST_10Y_YIELD",
            source_id="US_TREASURY",
            name="US Treasury 10-Year Par Yield",
            country="US",
            unit="PERCENT",
            frequency=FREQ_DAILY,
            currency="USD",
            expected_lag_days=2,
        ),
        dict(
            indicator_id="UST_2Y_YIELD",
            source_id="US_TREASURY",
            name="US Treasury 2-Year Par Yield",
            country="US",
            unit="PERCENT",
            frequency=FREQ_DAILY,
            currency="USD",
            expected_lag_days=2,
        ),
        dict(
            indicator_id="UST_3M_YIELD",
            source_id="US_TREASURY",
            name="US Treasury 3-Month Par Yield",
            country="US",
            unit="PERCENT",
            frequency=FREQ_DAILY,
            currency="USD",
            expected_lag_days=2,
        ),
        dict(
            indicator_id="EIA_BRENT_SPOT_USD",
            source_id="EIA",
            name="Europe Brent Spot Price FOB",
            country="GLOBAL",
            unit="USD_PER_BBL",
            frequency=FREQ_DAILY,
            currency="USD",
            expected_lag_days=3,
        ),
        dict(
            indicator_id="EIA_WTI_SPOT_USD",
            source_id="EIA",
            name="Cushing OK WTI Spot Price FOB",
            country="US",
            unit="USD_PER_BBL",
            frequency=FREQ_DAILY,
            currency="USD",
            expected_lag_days=3,
        ),
    ]
    for ind in indicators:
        store.register_indicator(**ind)
