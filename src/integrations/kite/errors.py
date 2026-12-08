"""Exceptions for Kite Connect authentication and session management."""


class KiteAuthError(Exception):
    """Base error for Kite Connect authentication failures."""


class KiteConfigError(KiteAuthError):
    """Raised when required Kite configuration is missing or invalid."""


class KiteCallbackError(KiteAuthError):
    """Raised when the local OAuth callback fails, times out, or is cancelled."""


class KiteTokenExchangeError(KiteAuthError):
    """Raised when exchanging a single-use request_token fails."""


class KiteSessionExpiredError(KiteAuthError):
    """Raised when the stored or supplied access_token is invalid or expired."""


class KiteNetworkError(KiteAuthError):
    """Raised when a network or transport error occurs talking to Kite Connect."""


class KiteProfileError(KiteAuthError):
    """Raised when profile verification fails or returns an invalid payload."""


class KiteMappingError(KiteAuthError):
    """Raised when instrument-token mapping, validation, or caching fails."""


class KiteHistoricalError(KiteAuthError):
    """Raised when historical 5-minute candle retrieval fails."""


class KiteTickError(KiteAuthError):
    """Raised when a live Kite tick packet is malformed or invalid."""
