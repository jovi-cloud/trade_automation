"""Owner activation boundary for broker authentication (M4.0).

Live (non-fixture) Zerodha login, token verification and session removal from the desktop stay disabled until the
owner separately approves real broker authentication, acknowledging that a valid stored session can cause the
collector supervisor to start or restart the market-data collector. Independent of the execution gates: enabling
authentication never enables order placement or mutation.
"""

LIVE_BROKER_AUTH_ENABLED = False


def live_broker_auth_enabled() -> bool:
    return LIVE_BROKER_AUTH_ENABLED is True
