"""Cached, bounded Kite session probe for the collector supervisor (M4.1).

The supervisor previously called ``verify_stored_session()`` on every poll (every 5 s) and treated
any exception, including a transient network failure, as an invalid session. That parked the
supervisor in WAITING_FOR_AUTH and forced a collector restart when the next probe succeeded.

``CachedAuthProbe`` distinguishes three outcomes:

* VALID      - verification succeeded; cached for ``valid_ttl_seconds`` but never past the next
               06:00 IST Kite session expiry boundary.
* INVALID    - the broker rejected the session (expired / missing token); cached for
               ``invalid_ttl_seconds`` so an expired session is not re-verified every poll.
* UNKNOWN    - network / timeout / unexpected error. The last VALID result is reused for at most
               ``network_grace_seconds``; with no prior VALID result the probe fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import threading
from typing import Callable

AUTH_VALID = "VALID"
AUTH_INVALID = "INVALID"
AUTH_UNKNOWN = "UNKNOWN"

IST = timezone(timedelta(hours=5, minutes=30))


def next_kite_session_expiry(verified_at: datetime) -> datetime:
    """First 06:00 IST strictly after ``verified_at`` (Kite access tokens expire then)."""
    if verified_at.tzinfo is None:
        raise ValueError("verified_at must be timezone-aware")
    local = verified_at.astimezone(IST)
    boundary = local.replace(hour=6, minute=0, second=0, microsecond=0)
    if local >= boundary:
        boundary += timedelta(days=1)
    return boundary


_INVALID_ERROR_NAMES = frozenset({"KiteSessionExpiredError", "KiteConfigError"})


def _default_classifier(error: BaseException) -> str:
    # By class name so a re-imported errors module still classifies; a match can only fail closed.
    if any(cls.__name__ in _INVALID_ERROR_NAMES for cls in type(error).__mro__):
        return AUTH_INVALID
    return AUTH_UNKNOWN


@dataclass(frozen=True)
class AuthProbeResult:
    state: str
    checked_at: datetime
    from_cache: bool
    detail: str
    valid: bool


class CachedAuthProbe:
    """Callable ``() -> bool`` compatible with ``OperationalFeedMonitor(auth_probe=...)``."""

    def __init__(
        self,
        verify: Callable[[], object],
        *,
        now_fn: Callable[[], datetime] | None = None,
        valid_ttl_seconds: float = 300.0,
        invalid_ttl_seconds: float = 60.0,
        network_grace_seconds: float = 900.0,
        timeout_seconds: float = 10.0,
        classify_error: Callable[[BaseException], str] | None = None,
    ) -> None:
        if min(valid_ttl_seconds, invalid_ttl_seconds, timeout_seconds) <= 0 or network_grace_seconds < 0:
            raise ValueError("ttl/timeout values must be positive")
        self._verify = verify
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._valid_ttl = timedelta(seconds=valid_ttl_seconds)
        self._invalid_ttl = timedelta(seconds=invalid_ttl_seconds)
        self._grace = timedelta(seconds=network_grace_seconds)
        self._timeout = float(timeout_seconds)
        self._classify = classify_error or _default_classifier
        self._lock = threading.Lock()
        self._last: AuthProbeResult | None = None
        self._last_valid_at: datetime | None = None
        self._cache_until: datetime | None = None
        self.verify_calls = 0

    def invalidate(self) -> None:
        """Drop the cached verdict (e.g. after laptop resume) so the next call re-verifies."""
        with self._lock:
            self._cache_until = None

    @property
    def last_result(self) -> AuthProbeResult | None:
        return self._last

    def __call__(self) -> bool:
        return self.probe().valid

    def probe(self) -> AuthProbeResult:
        with self._lock:
            now = self._now_fn()
            if self._last is not None and self._cache_until is not None and now < self._cache_until:
                cached = self._last
                return AuthProbeResult(cached.state, cached.checked_at, True, cached.detail, cached.valid)
            state, detail = self._run_verify()
            self.verify_calls += 1
            if state == AUTH_VALID:
                self._last_valid_at = now
                self._cache_until = min(now + self._valid_ttl, next_kite_session_expiry(now))
                valid = True
            elif state == AUTH_INVALID:
                self._last_valid_at = None
                self._cache_until = now + self._invalid_ttl
                valid = False
            else:
                grace_ok = (
                    self._last_valid_at is not None
                    and now - self._last_valid_at <= self._grace
                    and now < next_kite_session_expiry(self._last_valid_at)
                )
                valid = bool(grace_ok)
                # Re-probe on the next poll; never cache an UNKNOWN verdict.
                self._cache_until = None
            self._last = AuthProbeResult(state, now, False, detail, valid)
            return self._last

    def _run_verify(self) -> tuple[str, str]:
        outcome: dict[str, object] = {}

        def _target() -> None:
            try:
                self._verify()
                outcome["state"] = AUTH_VALID
            except BaseException as error:  # noqa: BLE001 - classified, never re-raised
                outcome["error"] = error

        worker = threading.Thread(target=_target, name="kite-auth-probe", daemon=True)
        worker.start()
        worker.join(self._timeout)
        if worker.is_alive():
            return AUTH_UNKNOWN, "verify_timeout"
        if outcome.get("state") == AUTH_VALID:
            return AUTH_VALID, "verified"
        error = outcome.get("error")
        if isinstance(error, BaseException):
            return self._classify(error), type(error).__name__
        return AUTH_UNKNOWN, "verify_no_result"
