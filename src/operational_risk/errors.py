"""Exceptions for the operational risk guard package."""


class OperationalRiskError(Exception):
    """Base error for operational risk guard operations."""


class InvalidRiskConfigError(OperationalRiskError):
    """Raised when operational risk configuration is invalid."""


class RiskDatabaseUnavailableError(OperationalRiskError):
    """Raised when PostgreSQL is unavailable for risk-state operations."""


class InconsistentRiskStateError(OperationalRiskError):
    """Raised when persisted daily risk state is internally inconsistent."""
