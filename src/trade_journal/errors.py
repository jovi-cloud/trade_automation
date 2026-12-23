"""Exceptions for the PostgreSQL trade journal package."""


class TradeJournalError(Exception):
    """Base error for trade journal operations."""


class InvalidJournalInputError(TradeJournalError):
    """Raised when an input value or Decimal amount is invalid."""


class DuplicateEntityError(TradeJournalError):
    """Raised when a duplicate record conflicts with an existing unique key."""


class InvalidLifecycleTransitionError(TradeJournalError):
    """Raised when a requested paper-trade lifecycle transition is invalid."""


class JournalNotFoundError(TradeJournalError):
    """Raised when a requested signal or trade does not exist."""


class JournalPersistenceError(TradeJournalError):
    """Raised when PostgreSQL persistence fails."""
