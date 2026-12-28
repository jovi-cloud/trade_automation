"""Production dependency injection for Kite read-only broker access (R1.4).

Reuses ``LocalTokenStore`` / ``load_kite_config`` — no second token store.
Never logs, prints, or returns access tokens or API secrets.
Does not place, modify, or cancel orders.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from src.execution.broker_read import BrokerReadPort
from src.execution.ledger import BrokerOrderLedger
from src.execution.reconciliation import OrderReconciliationEngine
from src.execution.reconciliation_schedule import (
    ReconciliationSchedulePolicy,
    real_schedule_policy,
)
from src.integrations.kite.order_read import KiteBrokerReadClient

# Non-secret connection states for operational evidence.
CONN_SESSION_READY = "session_ready"
CONN_MISSING_SESSION = "missing_session"
CONN_INVALID_SESSION = "invalid_session"
CONN_CONFIG_UNAVAILABLE = "config_unavailable"
CONN_FACTORY_ERROR = "client_factory_error"


class KiteReadDependencyError(RuntimeError):
    """Read-only Kite dependency composition refused (fail closed)."""


@dataclass(frozen=True)
class KiteReadStack:
    """Wired read-only broker stack. Contains no secret material in repr/status."""

    broker_read: BrokerReadPort
    ledger: BrokerOrderLedger
    engine: OrderReconciliationEngine
    schedule: ReconciliationSchedulePolicy
    connection_state: str
    detail: str
    token_store_path: str | None = None

    def status(self) -> dict[str, Any]:
        """Non-secret composition status."""
        return {
            "connection_state": self.connection_state,
            "detail": self.detail,
            "broker_read_name": getattr(self.broker_read, "name", type(self.broker_read).__name__),
            "ledger_path": str(self.ledger.path),
            "schedule_enabled": self.schedule.enabled,
            "token_store_configured": self.token_store_path is not None,
            # Path presence only — never open or echo session contents here.
            "token_store_path_set": bool(self.token_store_path),
        }


class AuthenticatedKiteClientProvider:
    """Builds authenticated Kite clients from the existing local token store.

    Inject ``token_store``, ``kite_factory``, and ``api_key`` for tests.
    Production uses ``from_project_defaults()``.
    """

    def __init__(
        self,
        *,
        token_store: Any,
        kite_factory: Callable[[str], Any],
        api_key: str,
        token_store_path: Path | str | None = None,
    ) -> None:
        if not api_key or not str(api_key).strip():
            raise KiteReadDependencyError("api_key_required")
        self._token_store = token_store
        self._kite_factory = kite_factory
        self._api_key = str(api_key).strip()
        self._token_store_path = (
            None if token_store_path is None else str(Path(token_store_path))
        )

    @classmethod
    def from_project_defaults(
        cls,
        *,
        token_store: Any | None = None,
        kite_factory: Callable[[str], Any] | None = None,
        config: Any | None = None,
    ) -> AuthenticatedKiteClientProvider:
        """Compose from existing Kite config + LocalTokenStore (no second store)."""
        from src.integrations.kite.config import load_kite_config
        from src.integrations.kite.storage import LocalTokenStore

        try:
            cfg = config if config is not None else load_kite_config()
        except Exception as error:  # noqa: BLE001
            raise KiteReadDependencyError(
                f"{CONN_CONFIG_UNAVAILABLE}:{type(error).__name__}"
            ) from error
        store = token_store if token_store is not None else LocalTokenStore(cfg.token_store_path)
        factory = kite_factory or (
            lambda api_key: __import__(
                "kiteconnect", fromlist=["KiteConnect"]
            ).KiteConnect(api_key=api_key)
        )
        return cls(
            token_store=store,
            kite_factory=factory,
            api_key=cfg.api_key,
            token_store_path=cfg.token_store_path,
        )

    @property
    def token_store_path(self) -> str | None:
        return self._token_store_path

    def session_present(self) -> bool:
        """True when a stored session with an access token exists. Never returns the token."""
        try:
            session = self._token_store.load()
        except Exception:  # noqa: BLE001
            return False
        if session is None:
            return False
        token = getattr(session, "access_token", None)
        return isinstance(token, str) and bool(token.strip())

    def connection_state(self) -> str:
        try:
            session = self._token_store.load()
        except Exception:  # noqa: BLE001
            return CONN_INVALID_SESSION
        if session is None:
            return CONN_MISSING_SESSION
        token = getattr(session, "access_token", None)
        if not isinstance(token, str) or not token.strip():
            return CONN_INVALID_SESSION
        return CONN_SESSION_READY

    def client_factory(self) -> Callable[[], Any]:
        """Zero-arg factory for ``KiteBrokerReadClient``. Raises if session missing."""

        def _factory() -> Any:
            from src.integrations.kite.errors import KiteSessionExpiredError

            try:
                session = self._token_store.load()
            except Exception as error:  # noqa: BLE001
                raise KiteReadDependencyError(
                    f"{CONN_INVALID_SESSION}:{type(error).__name__}"
                ) from error
            if session is None or not getattr(session, "access_token", None):
                raise KiteSessionExpiredError(
                    "No stored Kite session. Authenticate before broker read."
                )
            try:
                kite = self._kite_factory(self._api_key)
                kite.set_access_token(session.access_token)
            except KiteSessionExpiredError:
                raise
            except Exception as error:  # noqa: BLE001
                raise KiteReadDependencyError(
                    f"{CONN_FACTORY_ERROR}:{type(error).__name__}"
                ) from error
            from src.operations.read_only_kite import read_only

            return read_only(kite)

        return _factory


def compose_kite_read_stack(
    *,
    ledger_path: Path | str,
    provider: AuthenticatedKiteClientProvider | None = None,
    broker_read: BrokerReadPort | None = None,
    schedule: ReconciliationSchedulePolicy | None = None,
    require_session: bool = True,
) -> KiteReadStack:
    """Wire ledger + read client + reconciliation engine.

    Pass ``broker_read`` in tests to avoid any Kite/session dependency.
    Production: omit ``broker_read`` and supply/construct ``provider``.
    """
    path = Path(ledger_path)
    ledger = BrokerOrderLedger(path)
    engine = OrderReconciliationEngine(ledger)
    policy = schedule if schedule is not None else real_schedule_policy()

    if broker_read is not None:
        return KiteReadStack(
            broker_read=broker_read,
            ledger=ledger,
            engine=engine,
            schedule=policy,
            connection_state="injected_broker_read",
            detail="broker_read_injected",
            token_store_path=None if provider is None else provider.token_store_path,
        )

    if provider is None:
        ledger.close()
        raise KiteReadDependencyError("provider_or_broker_read_required")

    state = provider.connection_state()
    if require_session and state != CONN_SESSION_READY:
        ledger.close()
        raise KiteReadDependencyError(f"kite_session_unavailable:{state}")

    client = KiteBrokerReadClient(client_factory=provider.client_factory())
    for forbidden in ("place_order", "modify_order", "cancel_order"):
        if hasattr(client, forbidden):
            ledger.close()
            raise KiteReadDependencyError(f"forbidden_order_api_surface:{forbidden}")

    return KiteReadStack(
        broker_read=client,
        ledger=ledger,
        engine=engine,
        schedule=policy,
        connection_state=state,
        detail="kite_read_stack_composed",
        token_store_path=provider.token_store_path,
    )
