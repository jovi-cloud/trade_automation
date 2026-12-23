"""Main QORVEX Windows desktop shell (`NiftyDesktopApp`)."""

from __future__ import annotations

import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from src.desktop_app import theme
from src.desktop_app.boundary import DeskEngineBoundary, LocalDeskEngineBoundary
from src.desktop_app.components import (
    ActionButton,
    SidebarNavItem,
    StatusPill,
    draw_precision_q_logo,
)
from src.desktop_app.models import NAV_SECTIONS, DeskCommand, DeskCommandResult
from src.desktop_app.preferences import (
    UiPreferences,
    load_ui_preferences,
    save_ui_preferences,
)
from src.desktop_app.views import (
    DashboardView,
    MarketIntelligenceView,
    PerformanceView,
    PositionsOrdersView,
    RiskConfigurationView,
    SettingsView,
    StrategiesView,
    SystemMonitoringView,
    TradeJournalView,
    TradingWorkspaceView,
)

_NAV_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("TERMINAL", ("Dashboard", "Trading Workspace", "Strategies")),
    ("EXECUTION & LEDGER", ("Positions & Orders", "Trade Journal", "Performance")),
    ("GOVERNANCE & OPS", ("Risk & Configuration", "Market Intelligence", "System & Monitoring", "Settings")),
)


class NiftyDesktopApp:
    """QORVEX Windows desktop terminal shell with decoupled engine boundary."""

    TITLE = "QORVEX — Autonomous Trading System"
    VERSION = "v0.6  •  PAPER TERMINAL"

    def __init__(
        self,
        *,
        boundary: DeskEngineBoundary | None = None,
        preferences_path: Path | None = None,
        root: tk.Tk | None = None,
    ) -> None:
        self._boundary: DeskEngineBoundary = boundary or LocalDeskEngineBoundary()
        self._prefs_path = preferences_path
        self._prefs = load_ui_preferences(preferences_path)
        self._root = root or tk.Tk()
        self._owns_root = root is None
        self._closed = False
        self._after_id: str | None = None
        self._last_refresh_mono: float | None = None
        self._last_snapshot = None

        self._root.title(self.TITLE)
        self._root.geometry(self._prefs.window_geometry)
        self._root.minsize(1100, 720)
        self._apply_window_icon()
        theme.apply_desk_theme(self._root)
        self._ui_font, self._mono_font, self._has_inter, self._has_mono = (
            theme.resolve_font_families(self._root)
        )

        self._active_section = self._prefs.last_section
        self._nav_items: dict[str, SidebarNavItem] = {}
        self._views: dict[str, ttk.Frame] = {}

        self._build_layout()
        self._unsubscribe = self._boundary.subscribe(self._on_snapshot)
        self.select_section(self._active_section)
        self.refresh()

        self._root.protocol("WM_DELETE_WINDOW", self.close)
        self._schedule_refresh()

    def _apply_window_icon(self) -> None:
        ico_path = Path(__file__).resolve().parents[2] / "assets" / "qorvex" / "qorvex.ico"
        if ico_path.exists():
            try:
                self._root.iconbitmap(default=str(ico_path))
            except tk.TclError:
                pass

    @property
    def root(self) -> tk.Tk:
        return self._root

    @property
    def active_section(self) -> str:
        return self._active_section

    def _build_layout(self) -> None:
        self._root.columnconfigure(1, weight=1)
        self._root.rowconfigure(1, weight=1)

        # Left Sidebar (spanned across header + content for institutional terminal framing)
        sidebar = tk.Frame(
            self._root,
            width=238,
            bg=theme.BG_SIDEBAR,
            highlightthickness=1,
            highlightbackground=theme.BORDER_SUBTLE,
        )
        sidebar.grid(row=0, column=0, rowspan=2, sticky="ns")
        sidebar.pack_propagate(False)

        # Brand Header
        brand_box = tk.Frame(sidebar, bg=theme.BG_SIDEBAR, padx=16, pady=14)
        brand_box.pack(fill="x")

        logo_canvas = tk.Canvas(
            brand_box, width=42, height=42, bg=theme.BG_SIDEBAR, highlightthickness=0
        )
        logo_canvas.pack(side="left", padx=(0, 12))
        draw_precision_q_logo(logo_canvas, 42)

        wordmark_box = tk.Frame(brand_box, bg=theme.BG_SIDEBAR)
        wordmark_box.pack(side="left", fill="x")
        tk.Label(
            wordmark_box,
            text="Q O R V E X",
            bg=theme.BG_SIDEBAR,
            fg=theme.GOLD,
            font=(self._ui_font, 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            wordmark_box,
            text="AUTONOMOUS TRADING",
            bg=theme.BG_SIDEBAR,
            fg=theme.TEXT_MUTED,
            font=(self._ui_font, 7, "bold"),
        ).pack(anchor="w", pady=(2, 0))

        tk.Frame(sidebar, height=1, bg=theme.BORDER_SUBTLE).pack(fill="x", padx=14, pady=(0, 10))

        # Grouped Navigation Items
        for group_idx, (group_name, items) in enumerate(_NAV_GROUPS):
            if group_idx > 0:
                tk.Frame(sidebar, height=1, bg=theme.BORDER_SUBTLE).pack(
                    fill="x", padx=14, pady=(8, 6)
                )
            tk.Label(
                sidebar,
                text=group_name,
                bg=theme.BG_SIDEBAR,
                fg=theme.TEXT_DIM,
                font=(self._ui_font, 7, "bold"),
                anchor="w",
            ).pack(fill="x", padx=16, pady=(2, 4))
            for section in items:
                nav = SidebarNavItem(
                    sidebar, section, lambda s=section: self.select_section(s)
                )
                nav.pack(fill="x", padx=8, pady=1)
                self._nav_items[section] = nav

        # Sidebar Footer
        footer = tk.Frame(sidebar, bg=theme.BG_SIDEBAR, padx=16, pady=10)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, height=1, bg=theme.BORDER_SUBTLE).pack(fill="x", pady=(0, 8))
        tk.Label(
            footer,
            text=self.VERSION,
            bg=theme.BG_SIDEBAR,
            fg=theme.GOLD_MUTED,
            font=(self._mono_font, 8, "bold"),
        ).pack(anchor="w")
        tk.Label(
            footer,
            text="Autonomy built on\nquantitative intelligence.",
            bg=theme.BG_SIDEBAR,
            fg=theme.TEXT_DIM,
            font=(self._ui_font, 8),
            justify="left",
        ).pack(anchor="w", pady=(3, 0))

        # Top Operational Status Bar
        header = tk.Frame(
            self._root,
            bg=theme.BG_SIDEBAR,
            padx=18,
            pady=10,
            highlightthickness=1,
            highlightbackground=theme.BORDER_SUBTLE,
        )
        header.grid(row=0, column=1, sticky="ew")

        pills_frame = tk.Frame(header, bg=theme.BG_SIDEBAR)
        pills_frame.pack(side="left", fill="x", expand=True)

        self._pill_mode = StatusPill(pills_frame, "PAPER MODE", "AMBER")
        self._pill_real = StatusPill(pills_frame, "REAL EXEC: DISABLED", "CRIMSON")
        self._pill_market = StatusPill(pills_frame, "MKT: UNKNOWN", "NEUTRAL")
        self._pill_feed = StatusPill(pills_frame, "FEED: UNKNOWN", "NEUTRAL")
        self._pill_engine = StatusPill(pills_frame, "COLLECTOR: STOPPED", "NEUTRAL")
        self._pill_db = StatusPill(pills_frame, "DB: UNKNOWN", "NEUTRAL")
        self._pill_recovery = StatusPill(pills_frame, "SUP: STOPPED", "NEUTRAL")
        for p in (
            self._pill_mode,
            self._pill_real,
            self._pill_market,
            self._pill_feed,
            self._pill_engine,
            self._pill_db,
            self._pill_recovery,
        ):
            p.pack(side="left", padx=(0, 6))

        ActionButton(
            header, "↻  Refresh", self.refresh, variant="ghost", padx=10, pady=4
        ).pack(side="right")

        # Main Content Area
        self._content = ttk.Frame(self._root, style="App.TFrame", padding=(20, 16))
        self._content.grid(row=1, column=1, sticky="nsew")
        self._content.columnconfigure(0, weight=1)
        self._content.rowconfigure(0, weight=1)

        self._dashboard_view = DashboardView(self._content)
        self._trading_workspace_view = TradingWorkspaceView(
            self._content, self._send_command, self.refresh
        )
        self._strategies_view = StrategiesView(self._content)
        self._positions_orders_view = PositionsOrdersView(self._content, self.refresh)
        self._trade_journal_view = TradeJournalView(self._content, self.refresh)
        self._performance_view = PerformanceView(self._content, self.refresh)
        self._risk_view = RiskConfigurationView(self._content, self._send_command)
        self._market_intel_view = MarketIntelligenceView(self._content)
        self._monitoring_view = SystemMonitoringView(self._content, self._send_command)
        self._settings_view = SettingsView(
            self._content,
            refresh_ms=self._prefs.refresh_interval_ms,
            ui_font=self._ui_font,
            mono_font=self._mono_font,
            has_inter=self._has_inter,
            has_ibm_plex_mono=self._has_mono,
        )

        self._views = {
            "Dashboard": self._dashboard_view,
            "Trading Workspace": self._trading_workspace_view,
            "Strategies": self._strategies_view,
            "Positions & Orders": self._positions_orders_view,
            "Trade Journal": self._trade_journal_view,
            "Performance": self._performance_view,
            "Risk & Configuration": self._risk_view,
            "Market Intelligence": self._market_intel_view,
            "System & Monitoring": self._monitoring_view,
            "Settings": self._settings_view,
        }
        for view in self._views.values():
            view.grid(row=0, column=0, sticky="nsew")
            view.grid_remove()

        # Bottom Status Bar
        status_bar = tk.Frame(self._root, bg=theme.BG_SIDEBAR, padx=16, pady=6)
        status_bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        self._status_label = ttk.Label(
            status_bar,
            text="QORVEX Terminal Ready — PAPER mode only",
            style="StatusBar.TLabel",
        )
        self._status_label.pack(side="left")

    def select_section(self, section: str) -> None:
        if section not in self._views:
            raise ValueError(f"Unknown navigation section: {section!r}")
        self._active_section = section
        for name, item in self._nav_items.items():
            item.set_active(name == section)
        for name, view in self._views.items():
            if name == section:
                view.grid(row=0, column=0, sticky="nsew")
            else:
                view.grid_remove()
        self._refresh_active_section()

    def _refresh_active_section(self) -> None:
        if self._active_section == "Risk & Configuration":
            self._risk_view.render(self._boundary.read_risk_config())
        elif self._active_section == "Trading Workspace":
            self._trading_workspace_view.render(self._boundary.read_paper_workspace())
        elif self._active_section == "Strategies":
            self._strategies_view.render(self._boundary.read_paper_workspace())
        elif self._active_section == "Positions & Orders":
            self._positions_orders_view.render(self._boundary.read_positions_orders())
        elif self._active_section == "Trade Journal":
            self._trade_journal_view.render(self._boundary.read_trade_journal())
        elif self._active_section == "Performance":
            self._performance_view.render(self._boundary.read_performance())

    def _send_command(self, command: DeskCommand) -> DeskCommandResult:
        result = self._boundary.send_command(command)
        self._status_label.configure(text=f"[{result.status}] {result.message}")
        return result

    def _on_snapshot(self, snapshot) -> None:
        self._last_snapshot = snapshot
        age = (
            max(0.0, time.monotonic() - self._last_refresh_mono)
            if self._last_refresh_mono is not None
            else 0.0
        )
        self._dashboard_view.render(snapshot, refresh_age_seconds=age)
        self._monitoring_view.render(snapshot)
        self._market_intel_view.render(snapshot)

        self._pill_mode.set_status(
            f"{snapshot.trading_mode} MODE",
            "MOCK" if snapshot.trading_mode == "PAPER" else "CRIMSON",
        )
        self._pill_real.set_status(
            "REAL EXEC: ENABLED" if snapshot.real_execution_available else "REAL EXEC: DISABLED",
            "CRITICAL" if not snapshot.real_execution_available else "OK",
        )
        mkt_short = "OPEN" if "OPEN" in snapshot.market_session_status else ("CLOSED" if "CLOSED" in snapshot.market_session_status else "UNKNOWN")
        mkt_kind = "OPEN" if mkt_short == "OPEN" else "NEUTRAL"
        self._pill_market.set_status(f"MKT: {mkt_short}", mkt_kind)
        self._pill_feed.set_status(f"FEED: {snapshot.feed_overall_state}", snapshot.feed_overall_state)
        self._pill_engine.set_status(
            f"COL: {snapshot.collector_process_state}",
            snapshot.collector_process_state,
        )
        self._pill_db.set_status(f"DB: {snapshot.persistence_health_state}", snapshot.persistence_health_state)
        self._pill_recovery.set_status(
            f"SUP: {snapshot.supervisor_state}",
            snapshot.supervisor_state,
        )

    def refresh(self) -> None:
        try:
            snap = self._boundary.read_dashboard()
        except Exception as exc:  # noqa: BLE001
            self._status_label.configure(text=f"Refresh error ({type(exc).__name__}): {exc}")
            if self._last_snapshot is not None and self._last_refresh_mono is not None:
                age = max(0.0, time.monotonic() - self._last_refresh_mono)
                self._dashboard_view.render(self._last_snapshot, refresh_age_seconds=age)
            return
        self._last_refresh_mono = time.monotonic()
        self._on_snapshot(snap)
        self._status_label.configure(text=f"Telemetry: {snap.telemetry_status} | Feed: {snap.feed_overall_state}")
        self._refresh_active_section()

    def _schedule_refresh(self) -> None:
        if self._closed:
            return
        self._after_id = self._root.after(self._prefs.refresh_interval_ms, self._periodic_refresh)

    def _periodic_refresh(self) -> None:
        if self._closed:
            return
        self.refresh()
        self._schedule_refresh()

    def close(self) -> None:
        """Close the desktop UI cleanly without terminating any independent engine."""
        if self._closed:
            return
        self._closed = True
        if self._after_id is not None:
            try:
                self._root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        try:
            geometry = self._root.winfo_geometry()
        except tk.TclError:
            geometry = self._prefs.window_geometry
        save_ui_preferences(
            UiPreferences(
                window_geometry=geometry,
                last_section=self._active_section,
                refresh_interval_ms=self._prefs.refresh_interval_ms,
            ),
            self._prefs_path,
        )
        self._unsubscribe()
        self._boundary.notify_ui_closing()
        if self._owns_root:
            self._root.destroy()

    def run(self) -> None:
        self._root.mainloop()
