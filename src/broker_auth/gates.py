"""Owner activation boundary for broker authentication (M4.0 / M7A).

Live (non-fixture) Zerodha login, token verification and session removal from the desktop stay disabled until the
owner separately approves real broker authentication, acknowledging that a valid stored session can cause the
collector supervisor to start or restart the market-data collector. Independent of the execution gates: enabling
authentication never enables order placement or mutation.

``READ_ONLY_ACCOUNT_ACCESS_ENABLED`` is a separate M7A gate. It permits the engine to compose the existing
read-only Kite account provider for genuine funds/margin/position/order observation. It does not enable desktop
login, session writes, collector recovery, order mutation, or PAPER OMS.
"""

LIVE_BROKER_AUTH_ENABLED = False
READ_ONLY_ACCOUNT_ACCESS_ENABLED = True


def live_broker_auth_enabled() -> bool:
    return LIVE_BROKER_AUTH_ENABLED is True


def read_only_account_access_enabled() -> bool:
    return READ_ONLY_ACCOUNT_ACCESS_ENABLED is True
