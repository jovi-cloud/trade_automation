"""Broker authentication and session management (M4.0).

Desktop-safe package: importing it (models, protocol, gates, controller) never loads the Kite API secret, the
token store or kiteconnect. Only ``src.broker_auth.helper`` (run as a separate process) touches credentials.
"""
