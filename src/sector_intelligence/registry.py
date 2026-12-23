"""Official NSE sector registry and source permission register for QORVEX M2.2."""

from __future__ import annotations

from .models import (
    PERM_BROKER_PERMISSION_PENDING,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    SectorDefinition,
    SectorSourcePermission,
)


DEFAULT_NSE_SECTORS: tuple[SectorDefinition, ...] = (
    SectorDefinition(
        sector_id="NIFTY_50",
        nse_symbol="NIFTY 50",
        display_name="NIFTY 50 (Benchmark)",
        sector_group="BROAD_BENCHMARK",
        is_benchmark=True,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_BANK",
        nse_symbol="NIFTY BANK",
        display_name="NIFTY Bank",
        sector_group="FINANCIALS",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_IT",
        nse_symbol="NIFTY IT",
        display_name="NIFTY IT",
        sector_group="TECHNOLOGY",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_AUTO",
        nse_symbol="NIFTY AUTO",
        display_name="NIFTY Auto",
        sector_group="AUTOMOBILES",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_FMCG",
        nse_symbol="NIFTY FMCG",
        display_name="NIFTY FMCG",
        sector_group="CONSUMER_STAPLES",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_PHARMA",
        nse_symbol="NIFTY PHARMA",
        display_name="NIFTY Pharma",
        sector_group="HEALTHCARE",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_METAL",
        nse_symbol="NIFTY METAL",
        display_name="NIFTY Metal",
        sector_group="METALS_MINING",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_REALTY",
        nse_symbol="NIFTY REALTY",
        display_name="NIFTY Realty",
        sector_group="REAL_ESTATE",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_ENERGY",
        nse_symbol="NIFTY ENERGY",
        display_name="NIFTY Energy",
        sector_group="ENERGY",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
    SectorDefinition(
        sector_id="NIFTY_FIN_SERVICE",
        nse_symbol="NIFTY FIN SERVICE",
        display_name="NIFTY Financial Services",
        sector_group="FINANCIALS",
        is_benchmark=False,
        effective_from="2020-01-01",
    ),
)


DEFAULT_SECTOR_SOURCE_PERMISSIONS: tuple[SectorSourcePermission, ...] = (
    SectorSourcePermission(
        source_id="KITE_NSE_INDICES",
        source_name="Zerodha Kite Connect NSE Index Quotes & Historical API",
        access_method="AUTHENTICATED_BROKER_API",
        permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        historical_coverage="Intraday and daily index bars subject to Kite API limits",
        update_frequency="Real-time tick / 1m / 5m / 1d",
        notes="Accessible as NSE index tokens without NFO; permanent local storage and research replay clarification PENDING_ZERODHA.",
    ),
    SectorSourcePermission(
        source_id="NSE_PUBLIC_INDEX_REPORTS",
        source_name="NSE India / NSE Indices Public Website Reports",
        access_method="PUBLIC_WEB_PORTAL",
        permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        historical_coverage="Daily index closing reports",
        update_frequency="Daily EOD",
        notes="Publicly viewable on nseindia.com / niftyindices.com; automated scraping or permanent redistribution is not authorised.",
    ),
    SectorSourcePermission(
        source_id="NSE_INDICES_COMMERCIAL",
        source_name="NSE Indices Limited Licensed Historical & Constituent Data",
        access_method="COMMERCIAL_LICENSE_FEED",
        permission_status=PERM_PAID_SUBSCRIPTION_REQUIRED,
        historical_coverage="Full historical index OHLC and point-in-time constituent weights",
        update_frequency="Daily / Intraday",
        notes="Requires commercial subscription with NSE Indices Limited.",
    ),
    SectorSourcePermission(
        source_id="KITE_NFO_SECTOR_DERIVATIVES",
        source_name="NSE NFO Sector / BankNifty / FinNifty Derivatives",
        access_method="BROKER_NFO_SEGMENT",
        permission_status=PERM_BROKER_PERMISSION_PENDING,
        historical_coverage="N/A",
        update_frequency="Real-time",
        notes="NFO segment enablement pending with Zerodha; not required for index-only sector intelligence.",
    ),
)
