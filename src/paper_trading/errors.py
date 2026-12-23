"""Errors for L10.4 shadow paper trading."""


class PaperTradingError(Exception):
    """Base error for the paper-trading package."""


class InvalidPaperSignalError(PaperTradingError):
    """A signal or input violates the shadow-trading contract."""


class PaperTradingPersistenceError(PaperTradingError):
    """A shadow-trade persistence operation failed."""


class OutOfOrderObservationError(PaperTradingError):
    """An observation is older than the last committed observation. It is refused, never applied."""


class LateSignalError(PaperTradingError):
    """A signal arrived after its entry bar had already been processed. It is refused, never backfilled."""


class RunnerHaltedError(PaperTradingError):
    """The runner refuses to continue: session completed, recovery required, or another session is open."""


class ObservationConflictError(PaperTradingError):
    """An observation repeats a processed timestamp with different content. Refused; nothing is changed.

    Attributes carry the diagnostics for monitoring: the timestamp, both fingerprints, the
    canonical payloads, and the names of the fields that differ.
    """

    def __init__(self, message, *, session_date, timestamp, stored_fingerprint, incoming_fingerprint,
                 stored_payload, incoming_payload, changed_fields):
        super().__init__(message)
        self.session_date = session_date
        self.timestamp = timestamp
        self.stored_fingerprint = stored_fingerprint
        self.incoming_fingerprint = incoming_fingerprint
        self.stored_payload = stored_payload
        self.incoming_payload = incoming_payload
        self.changed_fields = tuple(changed_fields)


class FeedGateBlockedError(PaperTradingError):
    """The feed-health gate refused a signal registration. Nothing is registered; the incident is kept."""

    def __init__(self, message, *, reason_code):
        super().__init__(message)
        self.reason_code = reason_code
