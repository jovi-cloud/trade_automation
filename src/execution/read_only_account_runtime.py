"""Production composition of the genuine read-only account provider (M7A).

Loads the existing Kite session only when the narrow read-only account gate is
enabled. Never enables desktop login, order mutation, or PAPER OMS. Isolated
tests never touch `.kite/` or `.env`.
"""

from __future__ import annotations

import os
from typing import Any

from src.broker_auth.gates import read_only_account_access_enabled
from src.execution.account_snapshot_service import AccountSnapshotService
from src.execution.broker_account import KiteReadOnlyAccountProvider
from src.execution.kite_read_provider import (
    CONN_SESSION_READY,
    AuthenticatedKiteClientProvider,
    KiteReadDependencyError,
)
from src.integrations.kite.order_read import KiteBrokerReadClient


def isolated_test_run() -> bool:
    return os.environ.get("QORVEX_ISOLATED_TEST_RUN") == "1"


def compose_read_only_account_provider(
    *,
    kite_provider: AuthenticatedKiteClientProvider | None = None,
) -> KiteReadOnlyAccountProvider:
    """Build a mutation-refusing account provider from the existing token store."""
    if not read_only_account_access_enabled():
        raise KiteReadDependencyError("read_only_account_access_disabled")
    provider = kite_provider or AuthenticatedKiteClientProvider.from_project_defaults()
    state = provider.connection_state()
    if state != CONN_SESSION_READY:
        raise KiteReadDependencyError(f"kite_session_unavailable:{state}")
    client = KiteBrokerReadClient(client_factory=provider.client_factory())
    for forbidden in ("place_order", "modify_order", "cancel_order"):
        if hasattr(client, forbidden):
            raise KiteReadDependencyError(f"forbidden_order_api_surface:{forbidden}")
    expected = None
    try:
        session = provider._token_store.load()
        expected = str(getattr(session, "user_id", "") or "").strip() or None
    except Exception:  # noqa: BLE001
        expected = None
    return KiteReadOnlyAccountProvider(client, expected_account_id=expected)


def default_runtime_account_service() -> AccountSnapshotService:
    """Engine default. Isolated tests stay unwired and never open the session store."""
    if isolated_test_run() or not read_only_account_access_enabled():
        return AccountSnapshotService(provider=None)
    try:
        return AccountSnapshotService(compose_read_only_account_provider())
    except Exception:  # noqa: BLE001
        return AccountSnapshotService(provider=None)
