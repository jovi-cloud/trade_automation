"""NIFTY Trading Desk — Windows Desktop Application (Phase 6, Stage 1).

Presentation and supervisory control shell over the Python trading engine.
Never duplicates trading decisions, risk calculations, or broker order paths.
"""

from src.desktop_app.models import (
    DATA_SOURCE_LIVE,
    DATA_SOURCE_MOCK,
    DATA_SOURCE_READ_ONLY,
    NAV_SECTIONS,
    DashboardSnapshot,
    DeskCommand,
    DeskCommandResult,
    OpenPositionSummary,
    RiskConfigSnapshot,
    SystemEventItem,
)
from src.desktop_app.boundary import (
    DeskEngineBoundary,
    LocalDeskEngineBoundary,
)

__all__ = [
    "DATA_SOURCE_LIVE",
    "DATA_SOURCE_MOCK",
    "DATA_SOURCE_READ_ONLY",
    "NAV_SECTIONS",
    "DashboardSnapshot",
    "DeskCommand",
    "DeskCommandResult",
    "DeskEngineBoundary",
    "LocalDeskEngineBoundary",
    "OpenPositionSummary",
    "RiskConfigSnapshot",
    "SystemEventItem",
]
