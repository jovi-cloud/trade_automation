"""Exceptions for L10.3 operational monitoring and recovery."""


class MonitoringError(Exception):
    """Base error for operational monitoring and recovery."""


class DuplicateCollectorError(MonitoringError):
    """Raised when another active collector or supervisor already owns the feed."""


class RecoveryLimitExceededError(MonitoringError):
    """Raised when bounded recovery attempts are exhausted."""
