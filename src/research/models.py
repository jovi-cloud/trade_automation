"""Immutable models for L6.1 research datasets and manifests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.market_data.models import MarketBar
from src.market_data.session_integrity import MissingTimestampRange, SessionIntegrityReport


SUPPORTED_RESEARCH_SYMBOLS = ("NIFTY",)
SUPPORTED_RESEARCH_TIMEFRAMES = ("1m", "5m")


@dataclass(frozen=True)
class ResearchDatasetManifest:
    """Reproducible metadata and validation summary for a research dataset."""

    dataset_id: str
    symbol: str
    timeframe: str
    requested_start: datetime
    requested_end: datetime
    actual_start: datetime | None
    actual_end: datetime | None
    generated_at: datetime
    record_count: int
    source_provider: str
    timezone: str
    calendar_source: str
    calendar_verified_dates: tuple[str, ...]
    calendar_unverified_dates: tuple[str, ...]
    session_integrity_status: str
    session_integrity_reports: tuple[SessionIntegrityReport, ...]
    missing_intervals_count: int
    missing_ranges: tuple[MissingTimestampRange, ...]
    quality_is_valid: bool
    quality_error_count: int
    quality_warning_count: int
    duplicate_count: int
    fingerprint_algorithm: str
    sha256_fingerprint: str

    def to_dict(self) -> dict[str, object]:
        """Serialize manifest metadata into a JSON-safe dictionary."""
        return {
            "dataset_id": self.dataset_id,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "requested_start": self.requested_start.isoformat(),
            "requested_end": self.requested_end.isoformat(),
            "actual_start": self.actual_start.isoformat() if self.actual_start else None,
            "actual_end": self.actual_end.isoformat() if self.actual_end else None,
            "generated_at": self.generated_at.isoformat(),
            "record_count": self.record_count,
            "source_provider": self.source_provider,
            "timezone": self.timezone,
            "calendar_source": self.calendar_source,
            "calendar_verified_dates": list(self.calendar_verified_dates),
            "calendar_unverified_dates": list(self.calendar_unverified_dates),
            "session_integrity_status": self.session_integrity_status,
            "session_integrity_statuses": [
                {
                    "trading_date": r.trading_date.isoformat(),
                    "status": r.status,
                    "session_type": r.session_type,
                    "verification_status": r.verification_status,
                    "expected_count": r.expected_count,
                    "present_count": r.present_count,
                    "missing_count": r.missing_count,
                    "incomplete_count": r.incomplete_count,
                    "unexpected_count": r.unexpected_count,
                    "duplicate_count": r.duplicate_count,
                }
                for r in self.session_integrity_reports
            ],
            "missing_intervals_count": self.missing_intervals_count,
            "missing_ranges": [
                {
                    "start": r.start.isoformat(),
                    "end": r.end.isoformat(),
                    "count": r.count,
                }
                for r in self.missing_ranges
            ],
            "quality_is_valid": self.quality_is_valid,
            "quality_error_count": self.quality_error_count,
            "quality_warning_count": self.quality_warning_count,
            "duplicate_count": self.duplicate_count,
            "fingerprint_algorithm": self.fingerprint_algorithm,
            "sha256_fingerprint": self.sha256_fingerprint,
        }


@dataclass(frozen=True)
class ResearchDataset:
    """Immutable, ordered NIFTY 50 research dataset with manifest and fingerprint."""

    dataset_id: str
    symbol: str
    timeframe: str
    start: datetime
    end: datetime
    bars: tuple[MarketBar, ...]
    record_count: int
    sha256_fingerprint: str
    manifest: ResearchDatasetManifest
