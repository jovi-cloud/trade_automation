"""Wire KiteTicker callbacks into OptionsLiveFeed reconnect state.

KiteTicker owns transport auto-reconnect (exponential backoff). This module does
not open a competing reconnect loop. It mirrors SDK callbacks into the feed's
bounded state machine and restores/verifies the selected subscription set.

Optional ``on_event`` observers receive redacted lifecycle facts for evidence
(no secrets). No broker orders.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from src.integrations.kite.options_live_feed import OptionsLiveFeed

TickHandler = Callable[[Sequence[Mapping[str, Any]]], None]
ErrorHandler = Callable[[Any, Any], None]
# event_name, detail dict (JSON-serialisable, no secrets)
LifecycleEventHandler = Callable[[str, Mapping[str, Any]], None]

EVENT_CONNECTED_SUBS_RESTORED = "CONNECTED_SUBS_RESTORED"
EVENT_DISCONNECTED = "DISCONNECTED"
EVENT_RECONNECTING = "RECONNECTING"
EVENT_RECONNECT_EXHAUSTED = "RECONNECT_EXHAUSTED"
EVENT_CONNECTION_ERROR = "CONNECTION_ERROR"
EVENT_SHUTDOWN = "SHUTDOWN"


@dataclass
class OptionsTickerLifecycle:
    """Owns callback attachment and shutdown gating for one OptionsLiveFeed."""

    feed: OptionsLiveFeed
    on_ticks: TickHandler | None = None
    on_connection_error: ErrorHandler | None = None
    on_event: LifecycleEventHandler | None = None
    stop_event: threading.Event | None = None
    _ticker: Any = field(default=None, init=False, repr=False)
    _stop_retry_requested: bool = field(default=False, init=False, repr=False)

    @property
    def ticker(self) -> Any | None:
        return self._ticker

    def attach(self, ticker: Any) -> "OptionsTickerLifecycle":
        """Bind SDK callbacks. Does not call ``connect()``."""
        self._ticker = ticker
        feed = self.feed

        def on_connect(ws: Any, _response: Any) -> None:
            if self._is_stopped():
                return
            # Restore + verify selection. Does not claim data_healthy.
            ok = feed.handle_ticker_connect(ws)
            self._emit(
                EVENT_CONNECTED_SUBS_RESTORED,
                {
                    "subscriptions_restored": bool(ok and feed._subscriptions_match_expected()),
                    "subscription_generation": feed._subscription_generation,
                    "subscribed_tokens": len(feed._subscribed),
                    "expected_subscriptions": len(feed.subscription_tokens()),
                    "connection_state": feed._connection_state,
                },
            )

        def on_ticks(ws: Any, ticks: Any) -> None:
            if self._is_stopped():
                return
            batch = [tick for tick in (ticks or []) if isinstance(tick, Mapping)]
            if not batch:
                return
            if self.on_ticks is not None:
                self.on_ticks(batch)
            else:
                feed.ingest_packets(batch)

        def on_close(_ws: Any, code: Any, reason: Any) -> None:
            # Invalidate health immediately. Do not call ws.stop() here —
            # that would disable KiteTicker's auto-reconnect.
            # Do not call close()-style stop_retry; SDK reconnect must remain possible.
            if feed.stopped:
                return
            feed.mark_disconnected(reason="websocket_close")
            self._emit(
                EVENT_DISCONNECTED,
                {
                    "reason": "websocket_close",
                    "code": code if isinstance(code, (int, str)) or code is None else type(code).__name__,
                    "connection_state": feed._connection_state,
                },
            )

        def on_error(_ws: Any, code: Any, reason: Any) -> None:
            if self._is_stopped():
                return
            feed.note_connection_failure(reason=f"ticker_error:{code}")
            self._emit(
                EVENT_CONNECTION_ERROR,
                {
                    "code": code if isinstance(code, (int, str)) or code is None else type(code).__name__,
                    "connection_state": feed._connection_state,
                },
            )
            if self.on_connection_error is not None:
                self.on_connection_error(code, reason)

        def on_reconnect(ws: Any, attempts_count: Any) -> None:
            if self._is_stopped():
                return
            allowed = feed.note_sdk_reconnect_attempt(attempts_count)
            detail = {
                "attempt": int(attempts_count) if str(attempts_count).lstrip("-").isdigit() else attempts_count,
                "allowed": allowed,
                "reconnect_attempts": feed._reconnect_attempts,
                "reconnect_exhausted": feed._reconnect_exhausted,
                "connection_state": feed._connection_state,
            }
            if allowed:
                self._emit(EVENT_RECONNECTING, detail)
            else:
                self._emit(EVENT_RECONNECT_EXHAUSTED, detail)
                self._request_stop_retry(ws)

        def on_noreconnect(_ws: Any) -> None:
            feed.note_reconnect_exhausted(reason="reconnect_exhausted")
            self._emit(
                EVENT_RECONNECT_EXHAUSTED,
                {
                    "reason": "on_noreconnect",
                    "reconnect_attempts": feed._reconnect_attempts,
                    "connection_state": feed._connection_state,
                },
            )

        ticker.on_connect = on_connect
        ticker.on_ticks = on_ticks
        ticker.on_close = on_close
        ticker.on_error = on_error
        ticker.on_reconnect = on_reconnect
        ticker.on_noreconnect = on_noreconnect
        return self

    def shutdown(self, *, reason: str = "shutdown") -> None:
        """Stop accepting revival from late callbacks; ask ticker to halt retries."""
        self.feed.request_shutdown(reason=reason)
        if self.stop_event is not None:
            self.stop_event.set()
        self._request_stop_retry(self._ticker)
        self._emit(
            EVENT_SHUTDOWN,
            {
                "reason": reason,
                "connection_state": self.feed._connection_state,
                "stopped": self.feed.stopped,
            },
        )

    def _emit(self, event: str, detail: Mapping[str, Any]) -> None:
        if self.on_event is None:
            return
        try:
            self.on_event(event, dict(detail))
        except Exception:  # noqa: BLE001 - evidence must not break feed path
            pass

    def _is_stopped(self) -> bool:
        if self.feed.stopped:
            return True
        if self.stop_event is not None and self.stop_event.is_set():
            if not self.feed.stopped:
                self.feed.request_shutdown(reason="shutdown")
            return True
        return False

    def _request_stop_retry(self, ticker: Any | None) -> None:
        if ticker is None or self._stop_retry_requested:
            return
        stop_retry = getattr(ticker, "stop_retry", None)
        if callable(stop_retry):
            try:
                stop_retry()
            except Exception:  # noqa: BLE001 - best-effort; feed already fail-closed
                pass
            self._stop_retry_requested = True


def attach_options_ticker_lifecycle(
    feed: OptionsLiveFeed,
    ticker: Any,
    *,
    on_ticks: TickHandler | None = None,
    on_connection_error: ErrorHandler | None = None,
    on_event: LifecycleEventHandler | None = None,
    stop_event: threading.Event | None = None,
) -> OptionsTickerLifecycle:
    """Convenience: create and attach a lifecycle controller."""
    lifecycle = OptionsTickerLifecycle(
        feed=feed,
        on_ticks=on_ticks,
        on_connection_error=on_connection_error,
        on_event=on_event,
        stop_event=stop_event,
    )
    return lifecycle.attach(ticker)


def configure_ticker_reconnect_bounds(ticker: Any, max_attempts: int) -> None:
    """Align KiteTicker retry budget with the feed bound when attributes exist.

    Must run before ``connect()`` so ``_create_connection`` copies the bound into
    ``factory.maxRetries``.
    """
    if max_attempts < 1:
        return
    for name in ("reconnect_max_tries", "max_retry_attempts", "maxRetries"):
        if hasattr(ticker, name):
            try:
                setattr(ticker, name, int(max_attempts))
            except Exception:  # noqa: BLE001
                continue
            break
