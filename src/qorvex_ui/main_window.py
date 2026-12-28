"""QORVEX PySide6 Main Window Shell."""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.broker_auth.controller import AuthController, CollectorStatus, MarketDataStatus, SubprocessHelperLauncher
from src.desktop_app.boundary import DeskEngineBoundary, LocalDeskEngineBoundary
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.historical_intelligence.lab_screen import HISTORICAL_LAB_SECTION, HistoricalIntelligenceLabScreen
from src.historical_intelligence.store import DEFAULT_DB_RELATIVE as HISTORICAL_LAB_DB_RELATIVE
from src.live_intelligence.evidence import default_pack_path
from src.live_intelligence.service import LiveIntelligenceService
from src.live_intelligence.store import TRANSIENT_STORE_PATH
from src.desktop_app.models import NAV_SECTIONS, DeskCommand, DeskCommandResult
from src.desktop_app.preferences import (
    UiPreferences,
    load_ui_preferences,
    save_ui_preferences,
)
from src.qorvex_ui.screens import (
    DashboardScreen,
    MarketIntelligenceScreen,
    PerformanceScreen,
    PositionsOrdersScreen,
    RiskConfigScreen,
    SettingsScreen,
    StrategiesScreen,
    SystemMonitoringScreen,
    TradeJournalScreen,
    TradingWorkspaceScreen,
)
from src.qorvex_ui.broker_connection_panel import (
    BROKER_CONNECTION_SECTION,
    BrokerConnectionPanel,
    BrokerConnectionScreen,
)
from src.qorvex_ui.theme import (
    QORVEX_COLORS,
    build_qss_stylesheet,
    inspect_bundled_brand_font,
    resolve_qt_fonts,
)
from src.qorvex_ui.widgets import QorvexBrandLockup, StatusBadge

IST = ZoneInfo("Asia/Kolkata")

_NAV_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("TERMINAL", ("Dashboard", "Trading Workspace", "Strategies")),
    ("EXECUTION & LEDGER", ("Positions & Orders", "Trade Journal", "Performance")),
    ("GOVERNANCE & OPS", ("Risk & Configuration", "Market Intelligence", "System & Monitoring", "Settings")),
)

_NAV_ICONS: dict[str, str] = {
    "Dashboard": "◈",
    "Trading Workspace": "⚡",
    "Strategies": "◎",
    "Positions & Orders": "▤",
    "Trade Journal": "☰",
    "Performance": "↗",
    "Risk & Configuration": "⛨",
    "Market Intelligence": "◉",
    "System & Monitoring": "∿",
    "Settings": "⚙",
}


class _RefreshSignals(QObject):
    finished = Signal(int, object, object)


class _RefreshWorker(QRunnable):
    def __init__(self, seq: int, fetch_fn) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._seq = seq
        self._fetch_fn = fetch_fn
        self.signals = _RefreshSignals()

    def run(self) -> None:
        try:
            bundle = self._fetch_fn()
        except Exception as exc:  # noqa: BLE001
            self.signals.finished.emit(self._seq, None, exc)
            return
        self.signals.finished.emit(self._seq, bundle, None)


class QorvexMainWindow(QMainWindow):
    """Institutional PySide6 terminal window for QORVEX."""

    TITLE = "QORVEX — Autonomous Trading System"
    VERSION = "v0.7  •  PySide6 TERMINAL"

    def __init__(
        self,
        *,
        boundary: DeskEngineBoundary | None = None,
        journal_path: Path | None = None,
        preferences_path: Path | None = None,
        project_root: Path | None = None,
        broker_auth_controller: AuthController | None = None,
    ) -> None:
        super().__init__()
        self._root_path = project_root or Path(__file__).resolve().parents[2]
        self._broker_auth = broker_auth_controller or AuthController(SubprocessHelperLauncher())
        self._boundary: DeskEngineBoundary = boundary or LocalDeskEngineBoundary(project_root=self._root_path)
        self._journal_path = journal_path or (self._root_path / "data" / "paper_session.sqlite")
        self._prefs_path = preferences_path
        self._prefs = load_ui_preferences(preferences_path)
        self._closed = False
        self._last_refresh_mono: float | None = None
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._refresh_seq = 0
        self._refresh_in_flight = False
        self._refresh_pending = False
        self._latest_bundle: dict[str, object] | None = None
        self._dirty_screens: set[str] = set(NAV_SECTIONS)
        # Forecasts embed Kite-derived prices; they are kept in memory only, never on disk.
        self._live_intel = LiveIntelligenceService(
            pack_path=default_pack_path(self._root_path),
            store_path=TRANSIENT_STORE_PATH,
        )
        self._live_bars_key: str | None = None
        self._live_bars: tuple = ()

        self._brand_font, self._brand_font_loaded, self._brand_font_status = inspect_bundled_brand_font(
            self._root_path
        )
        self._ui_font, self._mono_font, self._has_inter, self._has_mono = resolve_qt_fonts()
        self.setStyleSheet(build_qss_stylesheet(self._ui_font, self._mono_font))
        self.setWindowTitle(self.TITLE)
        self.setMinimumSize(1180, 740)
        self._apply_geometry(self._prefs.window_geometry)
        self._apply_icon()

        self._nav_buttons: dict[str, QPushButton] = {}
        self._screens: dict[str, QWidget] = {}
        self._active_section = self._prefs.last_section

        self._build_ui()
        self._unsubscribe = self._boundary.subscribe(self._on_snapshot)
        self.select_section(self._active_section)
        self.refresh()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_async)
        self._timer.start(self._prefs.refresh_interval_ms)

    def _apply_geometry(self, geom: str) -> None:
        w, h = 1400, 880
        try:
            dims = geom.split("+", 1)[0]
            w_s, h_s = dims.split("x", 1)
            w, h = max(1180, int(w_s)), max(740, int(h_s))
        except Exception:  # noqa: BLE001
            pass
        app = QApplication.instance()
        screen = app.primaryScreen() if isinstance(app, QApplication) else None
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(w, max(1180, avail.width() - 20))
            h = min(h, max(740, avail.height() - 40))
            self.move(max(avail.x(), avail.x() + 20), max(avail.y(), avail.y() + 20))
        self.resize(w, h)

    def _apply_icon(self) -> None:
        ico = self._root_path / "assets" / "qorvex" / "qorvex.ico"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

    @property
    def active_section(self) -> str:
        return self._active_section

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("RootWindow")
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Tier 1: Global Terminal Header (Brand + Safety/Ops Pills + Clock + Refresh)
        top_hdr = QWidget()
        top_hdr.setObjectName("TopHeader")
        hdr_lay = QHBoxLayout(top_hdr)
        hdr_lay.setContentsMargins(10, 5, 10, 5)
        hdr_lay.setSpacing(6)

        self.brand_lockup = QorvexBrandLockup(self._brand_font)
        hdr_lay.addWidget(self.brand_lockup)
        brand_sep = QFrame()
        brand_sep.setFrameShape(QFrame.Shape.VLine)
        brand_sep.setStyleSheet(f"color: {QORVEX_COLORS['border_subtle']}; margin: 2px 4px;")
        hdr_lay.addWidget(brand_sep)

        self.pill_mode = StatusBadge("PAPER MODE", "AMBER")
        self.pill_real = StatusBadge("REAL EXEC: DISABLED", "CRIMSON")
        self.pill_mkt = StatusBadge("MKT: UNKNOWN", "NEUTRAL")
        self.pill_feed = StatusBadge("FEED: UNKNOWN", "NEUTRAL")
        self.pill_col = StatusBadge("COL: STOPPED", "NEUTRAL")
        self.pill_db = StatusBadge("DB: UNKNOWN", "NEUTRAL")
        self.pill_sup = StatusBadge("SUP: STOPPED", "NEUTRAL")
        self.pill_eng = StatusBadge("ENG: IN-PROCESS", "NEUTRAL")
        for p in (self.pill_mode, self.pill_real, self.pill_mkt, self.pill_feed, self.pill_col, self.pill_db, self.pill_sup, self.pill_eng):
            hdr_lay.addWidget(p)

        hdr_lay.addStretch(1)
        self.clock_lbl = QLabel("--:--:-- IST")
        self.clock_lbl.setObjectName("MonoValue")
        hdr_lay.addWidget(self.clock_lbl)

        self.ref_btn = QPushButton("↻ Refresh")
        self.ref_btn.setObjectName("GhostBtn")
        self.ref_btn.clicked.connect(self.refresh_async)
        hdr_lay.addWidget(self.ref_btn)
        outer.addWidget(top_hdr)

        # Tier 2: Horizontal Workspace Command Bar (replaces fixed left sidebar)
        nav_bar = QWidget()
        nav_bar.setObjectName("TopNavBar")
        nav_lay = QHBoxLayout(nav_bar)
        nav_lay.setContentsMargins(8, 0, 8, 0)
        nav_lay.setSpacing(2)
        for section in NAV_SECTIONS:
            icon = _NAV_ICONS.get(section, "•")
            label_text = section.replace("&", "&&")
            btn = QPushButton(f"{icon} {label_text}")
            btn.setObjectName("TopNavTab")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, s=section: self.select_section(s))
            nav_lay.addWidget(btn)
            self._nav_buttons[section] = btn
        research_lbl = QLabel("  RESEARCH")
        research_lbl.setObjectName("MutedText")
        nav_lay.addWidget(research_lbl)
        lab_btn = QPushButton("⌬ Historical Lab")
        lab_btn.setObjectName("TopNavTab")
        lab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        lab_btn.clicked.connect(lambda _c=False: self.select_section(HISTORICAL_LAB_SECTION))
        nav_lay.addWidget(lab_btn)
        self._nav_buttons[HISTORICAL_LAB_SECTION] = lab_btn
        broker_lbl = QLabel("  BROKER")
        broker_lbl.setObjectName("MutedText")
        nav_lay.addWidget(broker_lbl)
        broker_btn = QPushButton("⇄ Broker Connection")
        broker_btn.setObjectName("TopNavTab")
        broker_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        broker_btn.clicked.connect(lambda _c=False: self.select_section(BROKER_CONNECTION_SECTION))
        nav_lay.addWidget(broker_btn)
        self._nav_buttons[BROKER_CONNECTION_SECTION] = broker_btn
        nav_lay.addStretch(1)
        outer.addWidget(nav_bar)

        # Stacked Screens
        self.stack = QStackedWidget()
        stack_wrap = QWidget()
        sw_lay = QVBoxLayout(stack_wrap)
        sw_lay.setContentsMargins(10, 8, 10, 8)
        sw_lay.addWidget(self.stack)

        self.dash_screen = DashboardScreen(
            self._root_path,
            on_drilldown=self.handle_dashboard_drilldown,
            read_bars_fn=self._boundary.read_completed_bars,
        )
        self.trade_screen = TradingWorkspaceScreen(
            self._root_path,
            self._send_command,
            self.refresh,
            read_bars_fn=self._boundary.read_completed_bars,
        )
        self.strat_screen = StrategiesScreen(on_refresh=self.refresh_async, on_navigate=self.select_section)
        self.pos_ord_screen = PositionsOrdersScreen(self.refresh_async, on_navigate=self.select_section)
        self.journal_screen = TradeJournalScreen(self.refresh_async, on_navigate=self.select_section)
        self.perf_screen = PerformanceScreen(on_refresh=self.refresh_async, on_navigate=self.select_section)
        self.risk_screen = RiskConfigScreen(self._send_command, on_refresh=self.refresh_async, on_navigate=self.select_section)
        self.mkt_intel_screen = MarketIntelligenceScreen(
            read_bars_fn=self._boundary.read_completed_bars,
            on_refresh=self.refresh_async,
            on_navigate=self.select_section,
        )
        self.sys_mon_screen = SystemMonitoringScreen(
            on_refresh=self.refresh_async,
            on_navigate=self.select_section,
            read_bars_fn=self._boundary.read_completed_bars,
        )
        self.settings_screen = SettingsScreen(
            refresh_interval_ms=self._prefs.refresh_interval_ms,
            brand_font=self._brand_font,
            brand_font_loaded=self._brand_font_loaded,
            brand_font_status=self._brand_font_status,
            ui_font=self._ui_font,
            mono_font=self._mono_font,
            has_inter=self._has_inter,
            has_mono=self._has_mono,
            on_save_refresh=self.apply_refresh_interval,
            preferences=self._prefs,
            on_save_preferences=self.apply_ui_preferences,
            project_root=self._root_path,
            preferences_path=self._prefs_path,
        )

        self._screens = {
            "Dashboard": self.dash_screen,
            "Trading Workspace": self.trade_screen,
            "Strategies": self.strat_screen,
            "Positions & Orders": self.pos_ord_screen,
            "Trade Journal": self.journal_screen,
            "Performance": self.perf_screen,
            "Risk & Configuration": self.risk_screen,
            "Market Intelligence": self.mkt_intel_screen,
            "System & Monitoring": self.sys_mon_screen,
            "Settings": self.settings_screen,
        }
        for section in NAV_SECTIONS:
            self.stack.addWidget(self._screens[section])
        self.hist_lab_screen = HistoricalIntelligenceLabScreen(self._root_path / HISTORICAL_LAB_DB_RELATIVE)
        self._screens[HISTORICAL_LAB_SECTION] = self.hist_lab_screen
        self.stack.addWidget(self.hist_lab_screen)
        self.broker_panel = BrokerConnectionPanel(self._broker_auth)
        self.broker_screen = BrokerConnectionScreen(self.broker_panel)
        self._screens[BROKER_CONNECTION_SECTION] = self.broker_screen
        self.stack.addWidget(self.broker_screen)
        outer.addWidget(stack_wrap, 1)

        # Bottom Footer Bar
        status_footer = QWidget()
        status_footer.setObjectName("StatusFooter")
        sf_lay = QHBoxLayout(status_footer)
        sf_lay.setContentsMargins(10, 4, 10, 4)
        self.status_lbl = QLabel("QORVEX Terminal Ready — PAPER mode only")
        self.status_lbl.setObjectName("MutedText")
        sf_lay.addWidget(self.status_lbl)
        sf_lay.addStretch(1)
        ver_lbl = QLabel(f"{self.VERSION}  •  Autonomy built on quantitative intelligence.")
        ver_lbl.setObjectName("MutedText")
        sf_lay.addWidget(ver_lbl)
        outer.addWidget(status_footer)

    def select_section(self, section: str) -> None:
        if section not in self._screens:
            raise ValueError(f"Unknown navigation section: {section!r}")
        self._active_section = section
        for name, btn in self._nav_buttons.items():
            btn.setProperty("active", name == section)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.stack.setCurrentWidget(self._screens[section])
        if self._latest_bundle is not None:
            if section in self._dirty_screens:
                age = max(0.0, time.monotonic() - self._last_refresh_mono) if self._last_refresh_mono is not None else 0.0
                self._render_section_from_bundle(section, self._latest_bundle, refresh_age_s=age)
            if self._is_cycle_stale():
                self.refresh_async()

    def apply_refresh_interval(self, interval_ms: int) -> None:
        if not isinstance(interval_ms, int) or interval_ms < 1000 or interval_ms > 60000:
            raise ValueError("Refresh interval must be between 1000 and 60000 ms.")
        from dataclasses import replace

        geom = f"{self.width()}x{self.height()}+{self.x()}+{self.y()}"
        self._prefs = replace(
            self._prefs,
            window_geometry=geom,
            last_section=self._active_section,
            refresh_interval_ms=interval_ms,
        )
        save_ui_preferences(self._prefs, self._prefs_path)
        self._timer.setInterval(interval_ms)
        self.settings_screen.set_refresh_interval(interval_ms)

    def apply_ui_preferences(self, prefs: UiPreferences) -> None:
        if not isinstance(prefs.refresh_interval_ms, int) or prefs.refresh_interval_ms < 1000 or prefs.refresh_interval_ms > 60000:
            raise ValueError("Refresh interval must be between 1000 and 60000 ms.")
        from dataclasses import replace

        geom = f"{self.width()}x{self.height()}+{self.x()}+{self.y()}"
        updated = replace(prefs, window_geometry=geom, last_section=self._active_section)
        save_ui_preferences(updated, self._prefs_path)
        self._prefs = updated
        self._timer.setInterval(updated.refresh_interval_ms)
        self.settings_screen.set_refresh_interval(updated.refresh_interval_ms)

    def handle_dashboard_drilldown(self, section: str, context: dict[str, str]) -> None:
        self.select_section(section)
        if section == "Trade Journal":
            self.journal_screen.focus_trade(context.get("trade_id", ""))
        elif section == "Trading Workspace":
            self.trade_screen.focus_candidate(context.get("trace_id", ""))
        elif section == "Positions & Orders":
            self.pos_ord_screen.focus_symbol(context.get("symbol", ""))
        elif section == "System & Monitoring":
            self.sys_mon_screen.focus_event(
                timestamp=context.get("timestamp", ""),
                source=context.get("source", ""),
                message=context.get("message", ""),
            )

    def _is_cycle_stale(self) -> bool:
        if self._last_refresh_mono is None:
            return True
        ttl_s = max(1.0, float(self._prefs.refresh_interval_ms) / 1000.0)
        return (time.monotonic() - self._last_refresh_mono) >= ttl_s

    def _fetch_cycle_bundle(self, *, dash_override: object | None = None) -> dict[str, object]:
        if isinstance(self._boundary, RemoteDeskEngineBoundary):
            raw_snap = self._boundary._fetch_engine_snapshot()
            dash = dash_override if dash_override is not None else self._boundary.read_dashboard(snap=raw_snap)
            risk = self._boundary.read_risk_config()
            paper = self._boundary.read_paper_workspace(dash=dash, risk_cfg=risk, snap=raw_snap)
        else:
            dash = dash_override if dash_override is not None else self._boundary.read_dashboard()
            risk = self._boundary.read_risk_config()
            paper = self._boundary.read_paper_workspace()
        return {
            "dash": dash,
            "paper": paper,
            "perf": self._boundary.read_performance(),
            "risk": risk,
            "journal": self._boundary.read_trade_journal(),
            "intel": self._boundary.read_nifty_intelligence(),
            "decision": self._boundary.read_trade_decision(),
            "pos_ord": self._boundary.read_positions_orders(),
            "live_intel": self._read_live_intel(),
        }

    def _read_live_intel(self) -> dict[str, object]:
        """Live volatility / PDH-PDL analytics; probes the latest 5m bar and refetches only on change."""
        try:
            probe = self._boundary.read_completed_bars("5m", limit=1)
            latest = probe.bars[-1] if probe.bars else None
            key = f"{latest.timestamp}|{latest.close}" if latest is not None else ""
            if key != self._live_bars_key:
                self._live_bars = tuple(self._boundary.read_completed_bars("5m", limit=1000).bars) if key else ()
                self._live_bars_key = key
            return self._live_intel.update(self._live_bars)
        except Exception as exc:  # noqa: BLE001 - analytics must never break the refresh cycle
            return {"status": "UNAVAILABLE", "reason": f"{type(exc).__name__}", "events": []}

    def _render_section_from_bundle(self, section: str, bundle: dict[str, object], *, refresh_age_s: float) -> None:
        dash = bundle["dash"]
        paper = bundle["paper"]
        perf = bundle["perf"]
        risk = bundle["risk"]
        journal = bundle["journal"]
        intel = bundle["intel"]
        decision = bundle["decision"]
        pos_ord = bundle["pos_ord"]
        live_intel = bundle.get("live_intel")
        if section == "Dashboard":
            self.dash_screen.render(
                dash,
                paper,
                perf,
                self._journal_path,
                risk=risk,
                journal=journal,
                intel=intel,
                decision=decision,
                refresh_age_s=refresh_age_s,
                live_intel=live_intel,
            )
        elif section == "Trading Workspace":
            self.trade_screen.render(paper, decision=decision, dash=dash, intel=intel, live_intel=live_intel)
        elif section == "Strategies":
            self.strat_screen.render(paper, decision=decision, dash=dash, intel=intel, perf=perf, risk=risk,
                                     live_intel=live_intel)
        elif section == "Positions & Orders":
            self.pos_ord_screen.render(pos_ord, dash=dash, paper=paper, journal=journal, perf=perf)
        elif section == "Trade Journal":
            self.journal_screen.render(journal, perf=perf, dash=dash, decision=decision, intel=intel)
        elif section == "Performance":
            self.perf_screen.render(perf, self._journal_path, journal=journal, decision=decision, intel=intel, dash=dash)
        elif section == "Risk & Configuration":
            self.risk_screen.render(risk, paper=paper, dash=dash)
        elif section == "Market Intelligence":
            self.mkt_intel_screen.render(dash, intel=intel, decision=decision)
        elif section == "System & Monitoring":
            self.sys_mon_screen.render(dash, paper=paper, risk=risk, journal=journal, decision=decision)
        self._dirty_screens.discard(section)

    def _update_header_pills(self, snap: object) -> None:
        self.clock_lbl.setText(datetime.now(IST).strftime("%H:%M:%S IST"))
        self.pill_mode.set_status(f"{snap.trading_mode} MODE", "MOCK" if snap.trading_mode == "PAPER" else "CRIMSON")
        self.pill_real.set_status(
            "REAL EXEC: ENABLED" if snap.real_execution_available else "REAL EXEC: DISABLED",
            "OK" if snap.real_execution_available else "CRITICAL",
        )
        mkt_short = "OPEN" if "OPEN" in snap.market_session_status else ("CLOSED" if "CLOSED" in snap.market_session_status else "UNKNOWN")
        self.pill_mkt.set_status(f"MKT: {mkt_short}", "OPEN" if mkt_short == "OPEN" else "NEUTRAL")
        feed_txt = getattr(snap, "feed_status_display", "") or snap.feed_overall_state
        self.pill_feed.set_status(f"FEED: {feed_txt}",
                                  getattr(snap, "feed_display_kind", "") or snap.feed_overall_state)
        dq_detail = getattr(snap, "data_quality_detail", "")
        self.pill_feed.setToolTip(f"Data quality: {dq_detail}" if dq_detail else "")
        self.pill_col.set_status(f"COL: {snap.collector_process_state}", snap.collector_process_state)
        self.pill_col.setToolTip(getattr(snap, "collector_detail", ""))
        db_state = getattr(snap, "database_state", None) or snap.persistence_health_state
        self.pill_db.set_status(f"DB: {db_state}", db_state)
        self.pill_db.setToolTip(getattr(snap, "database_detail", ""))
        self.pill_sup.set_status(f"SUP: {snap.supervisor_state}", snap.supervisor_state)
        self.pill_sup.setToolTip(getattr(snap, "supervisor_detail", ""))
        if "DISCONNECTED" in snap.trading_engine_status:
            self.pill_eng.set_status("ENG: DISCONNECTED", "CRITICAL")
        elif "REMOTE" in snap.trading_engine_status:
            self.pill_eng.set_status("ENG: CONNECTED", "OK")
        else:
            self.pill_eng.set_status("ENG: IN-PROCESS", "NEUTRAL")

    def _update_broker_panel_context(self, snap: object) -> None:
        """Feed and collector rows come from the engine snapshot only; never from the broker session."""
        feed = str(getattr(snap, "feed_overall_state", "") or "NOT_REPORTED")
        self.broker_panel.set_market_data_status(MarketDataStatus(
            state=feed, detail=str(getattr(snap, "feed_status_display", "") or "") or None))
        self.broker_panel.set_collector_status(CollectorStatus(
            state=str(getattr(snap, "collector_process_state", "") or "NOT_REPORTED"),
            supervisor_state=str(getattr(snap, "supervisor_state", "") or "") or None))
        self.broker_panel.set_account_observation(getattr(snap, "account_observation", None))

    def _apply_cycle_bundle(self, bundle: dict[str, object], *, active_only: bool) -> None:
        age = max(0.0, time.monotonic() - self._last_refresh_mono) if self._last_refresh_mono is not None else 0.0
        self._latest_bundle = bundle
        self._last_refresh_mono = time.monotonic()
        self._dirty_screens.update(NAV_SECTIONS)
        dash = bundle["dash"]
        if active_only:
            self._render_section_from_bundle(self._active_section, bundle, refresh_age_s=age)
        else:
            for sec in ("Dashboard", "Trading Workspace", "Strategies", "System & Monitoring", "Market Intelligence", self._active_section):
                self._render_section_from_bundle(sec, bundle, refresh_age_s=age)
        self._update_header_pills(dash)
        self._update_broker_panel_context(dash)
        self.status_lbl.setStyleSheet("")
        self.status_lbl.setText(
            f"Telemetry: {dash.telemetry_status} | Feed: {dash.feed_status_display or dash.feed_overall_state} | Engine: {dash.trading_engine_status}"
        )

    def _refresh_active_screen(self) -> None:
        if self._latest_bundle is not None:
            age = max(0.0, time.monotonic() - self._last_refresh_mono) if self._last_refresh_mono is not None else 0.0
            self._render_section_from_bundle(self._active_section, self._latest_bundle, refresh_age_s=age)

    def _send_command(self, command: DeskCommand) -> DeskCommandResult:
        res = self._boundary.send_command(command)
        self.status_lbl.setText(f"[{res.status}] {res.message}")
        return res

    def _on_snapshot(self, snap) -> None:
        bundle = self._fetch_cycle_bundle(dash_override=snap)
        self._apply_cycle_bundle(bundle, active_only=True)

    def refresh_async(self) -> None:
        if self._closed:
            return
        if self._refresh_in_flight:
            self._refresh_pending = True
            return
        self._refresh_in_flight = True
        self._refresh_pending = False
        self._refresh_seq += 1
        seq = self._refresh_seq
        self.ref_btn.setText("↻ Syncing...")
        self.status_lbl.setStyleSheet("")
        self.status_lbl.setText("Refreshing telemetry from engine...")
        worker = _RefreshWorker(seq, self._fetch_cycle_bundle)
        worker.signals.finished.connect(self._on_async_refresh_done)
        self._thread_pool.start(worker)

    def _on_async_refresh_done(self, seq: int, bundle: object, err: object) -> None:
        self._refresh_in_flight = False
        self.ref_btn.setText("↻ Refresh")
        if self._closed:
            return
        if seq == self._refresh_seq:
            if err is not None:
                self.status_lbl.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
                self.status_lbl.setText(f"Refresh error ({type(err).__name__}): {err}")
            elif isinstance(bundle, dict):
                self._apply_cycle_bundle(bundle, active_only=True)
        if self._refresh_pending:
            self._refresh_pending = False
            self.refresh_async()

    def refresh(self) -> None:
        self.ref_btn.setEnabled(False)
        self.ref_btn.setText("↻ Syncing...")
        self.status_lbl.setStyleSheet("")
        self.status_lbl.setText("Refreshing telemetry from engine...")
        try:
            bundle = self._fetch_cycle_bundle()
        except Exception as exc:  # noqa: BLE001
            self.status_lbl.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.status_lbl.setText(f"Refresh error ({type(exc).__name__}): {exc}")
            return
        finally:
            self.ref_btn.setEnabled(True)
            self.ref_btn.setText("↻ Refresh")
        self._refresh_seq += 1
        self._apply_cycle_bundle(bundle, active_only=False)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if not self._closed:
            self._closed = True
            self._timer.stop()
            self.broker_panel.shutdown()
            self._thread_pool.waitForDone(2000)
            geom = f"{self.width()}x{self.height()}+{self.x()}+{self.y()}"
            from dataclasses import replace

            self._prefs = replace(
                self._prefs,
                window_geometry=geom,
                last_section=self._active_section,
            )
            save_ui_preferences(self._prefs, self._prefs_path)
            self._unsubscribe()
            self._boundary.notify_ui_closing()
        super().closeEvent(event)
