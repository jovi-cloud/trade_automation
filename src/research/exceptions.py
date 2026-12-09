"""Exceptions for the L6 research dataset and analytics foundation."""

from __future__ import annotations


class ResearchError(ValueError):
    """Base error for L6 research dataset and analytics operations."""


class UnsupportedResearchScopeError(ResearchError):
    """Raised when an unsupported symbol or timeframe is requested."""


class InvalidResearchRangeError(ResearchError):
    """Raised when a requested research date/time range is invalid."""


class ResearchExportError(ResearchError):
    """Raised when exporting a research dataset fails."""


class ResearchImportError(ResearchError):
    """Raised when loading an exported research dataset fails."""
