"""Reusable QORVEX institutional UI components.

Includes:
- `draw_precision_q_logo`: Precision Q vector canvas mark.
- `SidebarNavItem`: Custom institutional nav item with icon, active gold bar, and hover state.
- `ActionButton`: Custom flat terminal button (primary gold, secondary, destructive, ghost).
- `StatusPill`: Semantic operational status & provenance pill.
- `make_card` / `card_body`: Tonal Midnight Navy surface cards with restrained hairline borders.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.desktop_app import theme
from src.desktop_app.models import (
    DATA_SOURCE_LIVE,
    DATA_SOURCE_MOCK,
    DATA_SOURCE_UNAVAILABLE,
)

NAV_ICONS: dict[str, str] = {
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


def badge_colors(source: str) -> tuple[str, str, str]:
    """Return (label, bg, fg) for provenance or operational status badges."""
    norm = source.upper()
    if norm in (DATA_SOURCE_MOCK, "PAPER_SIMULATED", "PLACEHOLDER", "AMBER"):
        return norm.replace("_", " "), theme.AMBER_BG, theme.AMBER
    if norm in (DATA_SOURCE_LIVE, "HEALTHY", "OK", "RUNNING", "ACTIVE", "OPEN", "PAPER"):
        return norm.replace("_", " "), theme.EMERALD_BG, theme.EMERALD
    if norm in (
        DATA_SOURCE_UNAVAILABLE,
        "DEGRADED",
        "RECOVERY_FAILED",
        "STOPPED",
        "DISABLED",
        "CRITICAL",
        "ERROR",
        "CRIMSON",
    ):
        return norm.replace("_", " "), theme.CRIMSON_BG, theme.CRIMSON
    return norm.replace("_", " "), theme.BG_SURFACE_ALT, theme.TEXT_SILVER


class StatusPill(tk.Label):
    """High-contrast operational status or provenance pill."""

    def __init__(self, parent: tk.Misc, text: str, kind: str = "NEUTRAL") -> None:
        _, bg, fg = badge_colors(kind)
        super().__init__(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=theme.FONT_BADGE,
            padx=6,
            pady=2,
            highlightthickness=1,
            highlightbackground=theme.BORDER_SUBTLE,
        )

    def set_status(self, text: str, kind: str) -> None:
        _, bg, fg = badge_colors(kind)
        self.configure(text=text, bg=bg, fg=fg)


class ActionButton(tk.Label):
    """Custom flat terminal button avoiding default Tkinter 3D button chrome."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        variant: str = "secondary",
        padx: int = 12,
        pady: int = 6,
    ) -> None:
        self._command = command
        self._variant = variant
        self._enabled = True

        if variant == "primary":
            self._bg, self._fg = theme.GOLD, theme.BG_APP
            self._hover_bg, self._press_bg = theme.GOLD_HOVER, theme.GOLD_PRESSED
            self._border = theme.GOLD
            font = (theme.FONT_UI, 9, "bold")
        elif variant == "destructive":
            self._bg, self._fg = theme.CRIMSON_BG, theme.CRIMSON
            self._hover_bg, self._press_bg = theme.CRIMSON_HOVER, theme.CRIMSON_BG
            self._border = "#5A2836"
            font = (theme.FONT_UI, 9, "bold")
        elif variant == "ghost":
            self._bg, self._fg = theme.BG_SIDEBAR, theme.TEXT_MUTED
            self._hover_bg, self._press_bg = theme.BG_SURFACE, theme.BG_SURFACE_ALT
            self._border = theme.BORDER_SUBTLE
            font = (theme.FONT_UI, 9)
        else:  # secondary
            self._bg, self._fg = theme.BG_SURFACE_ALT, theme.TEXT_SILVER
            self._hover_bg, self._press_bg = theme.BORDER, theme.BG_SURFACE
            self._border = theme.BORDER
            font = (theme.FONT_UI, 9)

        super().__init__(
            parent,
            text=text,
            bg=self._bg,
            fg=self._fg,
            font=font,
            padx=padx,
            pady=pady,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=self._border,
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _on_enter(self, _e: tk.Event) -> None:
        if self._enabled:
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _e: tk.Event) -> None:
        if self._enabled:
            self.configure(bg=self._bg)

    def _on_press(self, _e: tk.Event) -> None:
        if self._enabled:
            self.configure(bg=self._press_bg)

    def _on_release(self, _e: tk.Event) -> None:
        if self._enabled:
            self.configure(bg=self._hover_bg)
            self._command()


class SidebarNavItem(tk.Frame):
    """Institutional sidebar item with left gold accent bar, icon, and hover feedback."""

    def __init__(
        self,
        parent: tk.Misc,
        section: str,
        command: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=theme.BG_SIDEBAR, cursor="hand2")
        self._section = section
        self._command = command
        self._active = False

        self._bar = tk.Frame(self, width=3, bg=theme.BG_SIDEBAR)
        self._bar.pack(side="left", fill="y")

        icon = NAV_ICONS.get(section, "•")
        self._icon_lbl = tk.Label(
            self,
            text=icon,
            bg=theme.BG_SIDEBAR,
            fg=theme.TEXT_DIM,
            font=(theme.FONT_UI, 10),
            width=2,
            anchor="center",
        )
        self._icon_lbl.pack(side="left", padx=(8, 4), pady=5)

        self._text_lbl = tk.Label(
            self,
            text=section,
            bg=theme.BG_SIDEBAR,
            fg=theme.TEXT_MUTED,
            font=(theme.FONT_UI, 9),
            anchor="w",
        )
        self._text_lbl.pack(side="left", fill="x", expand=True, padx=(0, 10), pady=5)

        for widget in (self, self._bar, self._icon_lbl, self._text_lbl):
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
            widget.bind("<Button-1>", self._on_click)

    def set_active(self, active: bool) -> None:
        self._active = active
        if active:
            bg = theme.BG_SURFACE_ALT
            self._bar.configure(bg=theme.GOLD)
            self._icon_lbl.configure(bg=bg, fg=theme.GOLD)
            self._text_lbl.configure(bg=bg, fg=theme.TEXT_SILVER, font=(theme.FONT_UI, 9, "bold"))
            self.configure(bg=bg)
        else:
            bg = theme.BG_SIDEBAR
            self._bar.configure(bg=bg)
            self._icon_lbl.configure(bg=bg, fg=theme.TEXT_DIM)
            self._text_lbl.configure(bg=bg, fg=theme.TEXT_MUTED, font=(theme.FONT_UI, 9))
            self.configure(bg=bg)

    def _on_enter(self, _e: tk.Event) -> None:
        if not self._active:
            bg = theme.BG_HOVER
            self.configure(bg=bg)
            self._bar.configure(bg=theme.GOLD_MUTED)
            self._icon_lbl.configure(bg=bg, fg=theme.TEXT_SILVER)
            self._text_lbl.configure(bg=bg, fg=theme.TEXT_SILVER)

    def _on_leave(self, _e: tk.Event) -> None:
        if not self._active:
            self.set_active(False)

    def _on_click(self, _e: tk.Event) -> None:
        self._command()


def draw_precision_q_logo(canvas: tk.Canvas, size: int = 42) -> None:
    """Render the crisp vector Precision Q symbol on a Midnight Navy badge."""
    canvas.delete("all")
    pad = size * 0.17
    x0, y0, x1, y1 = pad, pad, size - pad, size - pad
    sw = max(2.2, size * 0.11)
    canvas.create_oval(x0, y0, x1, y1, outline=theme.GOLD, width=sw)
    cx, cy = size * 0.5, size * 0.5
    canvas.create_line(
        cx + size * 0.08,
        cy + size * 0.08,
        cx + size * 0.34,
        cy + size * 0.34,
        fill=theme.GOLD,
        width=sw,
        capstyle=tk.PROJECTING,
    )


def make_card(
    parent: tk.Misc, title: str, source: str = "READ_ONLY_LOCAL"
) -> tuple[ttk.Frame, StatusPill]:
    """Create a tonal QORVEX surface card with restrained border and subtle header rule."""
    outer = tk.Frame(
        parent,
        bg=theme.BG_SURFACE,
        highlightthickness=1,
        highlightbackground=theme.BORDER_SUBTLE,
    )
    inner = ttk.Frame(outer, style="Card.TFrame", padding=(16, 12))
    inner.pack(fill="both", expand=True)

    header = ttk.Frame(inner, style="Card.TFrame")
    header.pack(fill="x", pady=(0, 6))
    ttk.Label(header, text=title, style="CardTitle.TLabel").pack(side="left")
    label, _, _ = badge_colors(source)
    pill = StatusPill(header, text=label, kind=source)
    pill.pack(side="right")

    tk.Frame(inner, height=1, bg=theme.BORDER_SUBTLE).pack(fill="x", pady=(0, 8))
    return outer, pill  # type: ignore[return-value]


def card_body(card_outer: tk.Misc) -> ttk.Frame:
    """Return the padded inner frame of a card created by `make_card`."""
    return card_outer.winfo_children()[0]  # type: ignore[return-value]


def make_screen_header(parent: tk.Misc, title: str, subtitle: str) -> ttk.Frame:
    """Consistent screen header with institutional typography hierarchy."""
    hdr = ttk.Frame(parent, style="App.TFrame")
    ttk.Label(hdr, text=title, style="ScreenTitle.TLabel").pack(anchor="w")
    ttk.Label(hdr, text=subtitle, style="ScreenSub.TLabel").pack(anchor="w", pady=(2, 10))
    return hdr
