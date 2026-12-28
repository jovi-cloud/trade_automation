"""Zerodha broker-session panel (M4.0): connect / disconnect / status through the secure authentication helper.

Presentation only. All broker-session work happens in ``src.broker_auth.helper`` (separate process) via
``AuthController``; this widget never sees the API secret or access token and contains no trading logic. Broker
session, market data and collector are shown as three separate rows; none is derived from another. Construction
never launches the helper: status is only read when the operator presses "Refresh status".
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from src.broker_auth import models as m
from src.broker_auth.controller import AuthController, AuthSnapshot, CollectorStatus, MarketDataStatus
from src.qorvex_ui.widgets import QorvexPanel, StatusBadge

BROKER_CONNECTION_SECTION = "Broker Connection"

_BADGE_KIND = {
    m.CONNECTED_VERIFIED: "HEALTHY",
    m.CONNECTED_UNVERIFIED: "AMBER",
    m.DISCONNECTED: "DISCONNECTED",
    m.EXPIRED: "ERROR",
    m.FAILED: "ERROR",
    m.NOT_CONFIGURED: "DISABLED",
    m.LIVE_AUTH_NOT_AUTHORISED: "DISABLED",
}
_BADGE_TEXT = {
    m.CONNECTED_VERIFIED: "CONNECTED",
    m.CONNECTED_UNVERIFIED: "SESSION STORED",
    m.LIVE_AUTH_NOT_AUTHORISED: "LIVE LOGIN DISABLED",
}


def _default_confirm(parent: QWidget, title: str, text: str) -> bool:
    answer = QMessageBox.question(parent, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                  QMessageBox.StandardButton.No)
    return answer == QMessageBox.StandardButton.Yes


def _format_expiry(snap: AuthSnapshot) -> str:
    if not snap.expected_expiry:
        return "-"
    if snap.seconds_to_expiry is None:
        return snap.expected_expiry
    hours, rem = divmod(int(snap.seconds_to_expiry), 3600)
    return f"{snap.expected_expiry} (in {hours}h {rem // 60:02d}m)" if snap.seconds_to_expiry > 0 else \
        f"{snap.expected_expiry} (passed)"


class BrokerConnectionPanel(QorvexPanel):
    def __init__(self, controller: AuthController, *,
                 market_data_provider: Callable[[], MarketDataStatus] | None = None,
                 collector_provider: Callable[[], CollectorStatus] | None = None,
                 confirm: Callable[[QWidget, str, str], bool] | None = None,
                 pump_interval_ms: int = 150, parent: QWidget | None = None) -> None:
        super().__init__("ZERODHA BROKER SESSION", source="READ_ONLY_LOCAL", parent=parent)
        self.controller = controller
        self._market_data_provider = market_data_provider
        self._collector_provider = collector_provider
        self._confirm = confirm or _default_confirm
        self._market: MarketDataStatus | None = None
        self._collector: CollectorStatus | None = None

        row = QHBoxLayout()
        row.addWidget(QLabel("Broker session"))
        self.state_badge = StatusBadge("UNKNOWN", "NEUTRAL")
        row.addWidget(self.state_badge)
        row.addStretch(1)
        self.body_layout.addLayout(row)

        self.state_lbl = QLabel()
        self.state_lbl.setWordWrap(True)
        self.account_lbl = QLabel()
        self.expiry_lbl = QLabel()
        self.verified_lbl = QLabel()
        self.account_obs_lbl = QLabel("Genuine account: UNAVAILABLE — live authentication disabled")
        self.account_obs_lbl.setWordWrap(True)
        for w in (self.state_lbl, self.account_lbl, self.expiry_lbl, self.verified_lbl, self.account_obs_lbl):
            self.body_layout.addWidget(w)

        md_row = QHBoxLayout()
        md_row.addWidget(QLabel("Market data"))
        self.market_badge = StatusBadge("NOT REPORTED", "NEUTRAL")
        md_row.addWidget(self.market_badge)
        md_row.addSpacing(16)
        md_row.addWidget(QLabel("Collector"))
        self.collector_badge = StatusBadge("NOT REPORTED", "NEUTRAL")
        md_row.addWidget(self.collector_badge)
        md_row.addStretch(1)
        self.body_layout.addLayout(md_row)
        self.independence_lbl = QLabel(m.MARKET_DATA_INDEPENDENCE_NOTE)
        self.independence_lbl.setWordWrap(True)
        self.body_layout.addWidget(self.independence_lbl)

        self.message_lbl = QLabel()
        self.message_lbl.setWordWrap(True)
        self.guidance_lbl = QLabel()
        self.guidance_lbl.setWordWrap(True)
        self.body_layout.addWidget(self.message_lbl)
        self.body_layout.addWidget(self.guidance_lbl)

        buttons = QHBoxLayout()
        self.connect_btn = QPushButton("Connect Zerodha")
        self.cancel_btn = QPushButton("Cancel")
        self.verify_btn = QPushButton("Verify session")
        self.refresh_btn = QPushButton("Refresh status")
        self.disconnect_btn = QPushButton("Disconnect")
        for b in (self.connect_btn, self.cancel_btn, self.verify_btn, self.refresh_btn, self.disconnect_btn):
            buttons.addWidget(b)
        self.body_layout.addLayout(buttons)

        self.notice_lbl = QLabel(m.SUPERVISOR_NOTICE)
        self.notice_lbl.setObjectName("MutedText")
        self.notice_lbl.setWordWrap(True)
        self.body_layout.addWidget(self.notice_lbl)

        self.connect_btn.clicked.connect(self.on_connect)
        self.cancel_btn.clicked.connect(self.controller.cancel)
        self.verify_btn.clicked.connect(self.controller.verify)
        self.refresh_btn.clicked.connect(self.controller.refresh_status)
        self.disconnect_btn.clicked.connect(self.on_disconnect)

        self._timer = QTimer(self)
        self._timer.setInterval(pump_interval_ms)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.controller.add_listener(self.render)
        self.render(self.controller.snapshot())

    def on_connect(self) -> bool:
        if not self.controller.live_auth_enabled():
            return self.controller.connect(acknowledged=False)
        ok = self._confirm(self, "Connect Zerodha",
                           m.SUPERVISOR_NOTICE + "\n\nYou will complete the Zerodha login and 2FA in your browser. "
                           "Continue?")
        return self.controller.connect(acknowledged=ok)

    def on_disconnect(self) -> bool:
        if not self.controller.live_auth_enabled():
            return self.controller.disconnect(acknowledged=False)
        ok = self._confirm(self, "Disconnect Zerodha",
                           m.SUPERVISOR_NOTICE + "\n\nRemove the locally stored Zerodha session?")
        return self.controller.disconnect(acknowledged=ok)

    def shutdown(self) -> None:
        """Stop the pump and terminate any in-flight helper (e.g. on window close)."""
        self._timer.stop()
        if self.controller.busy:
            self.controller.cancel()

    def _tick(self) -> None:
        if self.controller.busy:
            self.controller.pump()
        if self._market_data_provider is not None:
            self.set_market_data_status(self._market_data_provider())
        if self._collector_provider is not None:
            self.set_collector_status(self._collector_provider())

    def set_market_data_status(self, md: MarketDataStatus) -> None:
        if md == self._market:
            return
        self._market = md
        self.market_badge.set_status(md.state.replace("_", " "), md.state)
        self.market_badge.setToolTip(md.detail or "")

    def set_collector_status(self, col: CollectorStatus) -> None:
        if col == self._collector:
            return
        self._collector = col
        self.collector_badge.set_status(col.state.replace("_", " "), col.state)
        tip = f"Supervisor: {col.supervisor_state}" if col.supervisor_state else ""
        self.collector_badge.setToolTip("\n".join(t for t in (tip, col.detail or "") if t))

    def render(self, snap: AuthSnapshot) -> None:
        busy = snap.busy
        kind = "CONFIRMING" if busy else _BADGE_KIND.get(snap.state, "NEUTRAL")
        self.state_badge.set_status(_BADGE_TEXT.get(snap.state, snap.state.replace("_", " ")), kind)
        self.state_lbl.setText(snap.state_text)
        self.account_lbl.setText(f"Account: {snap.masked_account or '-'}   Broker: {snap.broker or '-'}")
        self.expiry_lbl.setText(f"Expected expiry: {_format_expiry(snap)}")
        self.verified_lbl.setText(f"Profile verified: {snap.verified_at}" if snap.verified else
                                  "Profile verified: not in this check")
        self.message_lbl.setText(snap.message or "")
        self.guidance_lbl.setText(snap.guidance or "")
        live = snap.live_auth_enabled
        if not hasattr(self, "_account_observation_text"):
            self._account_observation_text = "Genuine account: UNAVAILABLE — live authentication disabled"
        self.account_obs_lbl.setText(self._account_observation_text)
        self.connect_btn.setEnabled(live and not busy)
        self.verify_btn.setEnabled(live and not busy)
        self.disconnect_btn.setEnabled(live and not busy)
        self.refresh_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy and snap.operation == "login")
        tip = "" if live else m.RECOVERY_GUIDANCE[m.LIVE_AUTH_NOT_AUTHORISED]
        for b in (self.connect_btn, self.verify_btn, self.disconnect_btn):
            b.setToolTip(tip)

    def set_account_observation(self, observation: dict | None) -> None:
        if not isinstance(observation, dict) or observation.get("genuine") is not True:
            reason = "broker_account_unavailable" if not isinstance(observation, dict) else str(observation.get("reason") or "UNAVAILABLE")
            self._account_observation_text = f"Genuine account: UNAVAILABLE — {reason}"
        else:
            self._account_observation_text = (
                f"Genuine account: {observation.get('identity_masked')} | "
                f"Funds {observation.get('available_funds')} | "
                f"Margin {observation.get('available_margin')} / used {observation.get('used_margin')} | "
                f"P&L R {observation.get('realised_pnl')} U {observation.get('unrealised_pnl')} | "
                f"{observation.get('freshness')} @ {observation.get('observed_at')}"
            )
        self.account_obs_lbl.setText(self._account_observation_text)


class BrokerConnectionScreen(QWidget):
    """Full-page host for the broker panel in the main window (layout only)."""

    def __init__(self, panel: BrokerConnectionPanel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.panel = panel
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(panel)
        lay.addStretch(1)
