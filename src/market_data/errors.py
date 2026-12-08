"""Errors raised while loading or checking market bars."""

from dataclasses import dataclass
from datetime import datetime


class MarketDataError(ValueError):
    """A market-data request or file could not be processed."""


@dataclass(frozen=True)
class ValidationIssue:
    """One structural problem in a bar series.

    Missing session intervals are reported separately. They are not silently
    dropped, and they are not given the same code as a corrupt candle.
    """

    code: str
    message: str
    symbol: str = ""
    timestamp: datetime | None = None


class MarketDataQualityError(MarketDataError):
    """Bars failed structural validation and were not stored or returned."""

    def __init__(self, issues):
        self.issues = tuple(issues)
        detail = "; ".join(issue.message for issue in self.issues)
        super().__init__(detail or "Market data failed validation")


class CsvLoadError(MarketDataError):
    """A CSV file contains malformed rows. No rows from it are returned."""

    def __init__(self, path, errors):
        self.path = str(path)
        self.errors = tuple(errors)
        listing = "\n".join(self.errors)
        super().__init__(f"{self.path} has malformed market data:\n{listing}")
