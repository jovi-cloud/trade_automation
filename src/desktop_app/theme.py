"""QORVEX Institutional Luxury × Quantitative Precision design system.

Palette (strictly preserved):
- Midnight Navy Background: #0B1324
- Navy Surface: #142238
- Secondary Surface: #1B2B42
- Champagne Gold: #C6A66B
- Silver Text: #E6E8ED
- Emerald: #239B78 (genuine healthy/positive states only)
- Crimson: #E05A5A (failures, disabled/critical states)
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

BG_APP = "#0B1324"
BG_SIDEBAR = "#09101F"
BG_SURFACE = "#142238"
BG_SURFACE_ALT = "#1B2B42"
BG_HOVER = "#172740"
BG_INPUT = "#0D1728"
BORDER = "#1F314D"
BORDER_SUBTLE = "#192840"

GOLD = "#C6A66B"
GOLD_HOVER = "#D7B97E"
GOLD_PRESSED = "#B09055"
GOLD_MUTED = "#9A7E4B"
TEXT_SILVER = "#E6E8ED"
TEXT_MUTED = "#8E9BB0"
TEXT_DIM = "#627188"

EMERALD = "#239B78"
EMERALD_BG = "#0F2B28"
CRIMSON = "#E05A5A"
CRIMSON_BG = "#2E1722"
CRIMSON_HOVER = "#422030"
AMBER = "#D4A148"
AMBER_BG = "#2B2112"

# Backward-compatible aliases
BG_CARD = BG_SURFACE
TEXT_PRIMARY = TEXT_SILVER
ACCENT = GOLD
STATUS_OK = EMERALD
STATUS_WARN = AMBER
STATUS_BAD = CRIMSON
BADGE_MOCK_BG = AMBER_BG
BADGE_MOCK_FG = AMBER
BADGE_LOCAL_BG = EMERALD_BG
BADGE_LOCAL_FG = EMERALD


def resolve_font_families(root: tk.Misc | None = None) -> tuple[str, str, bool, bool]:
    """Return (ui_font, mono_font, has_inter, has_ibm_plex_mono)."""
    try:
        families = set(tkfont.families(root))
    except tk.TclError:
        families = set()
    has_inter = "Inter" in families
    has_mono = "IBM Plex Mono" in families
    ui_font = "Inter" if has_inter else "Segoe UI"
    mono_font = "IBM Plex Mono" if has_mono else "Consolas"
    return ui_font, mono_font, has_inter, has_mono


FONT_UI = "Segoe UI"
FONT_MONO_FAMILY = "Consolas"
FONT_TITLE = (FONT_UI, 15, "bold")
FONT_SUBTITLE = (FONT_UI, 9)
FONT_H2 = (FONT_UI, 9, "bold")
FONT_BODY = (FONT_UI, 10)
FONT_SMALL = (FONT_UI, 8)
FONT_KPI = (FONT_UI, 16, "bold")
FONT_MONO = (FONT_MONO_FAMILY, 9)
FONT_BADGE = (FONT_UI, 8, "bold")


def apply_desk_theme(root: tk.Misc) -> ttk.Style:
    """Apply the refined QORVEX institutional theme to a Tk root."""
    ui_font, mono_font, _, _ = resolve_font_families(root)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=BG_APP)
    style.configure(".", background=BG_APP, foreground=TEXT_SILVER, font=(ui_font, 10))
    style.configure("App.TFrame", background=BG_APP)
    style.configure("Sidebar.TFrame", background=BG_SIDEBAR)
    style.configure("Header.TFrame", background=BG_SIDEBAR)
    style.configure("Card.TFrame", background=BG_SURFACE, relief="flat")
    style.configure("CardAlt.TFrame", background=BG_SURFACE_ALT, relief="flat")

    style.configure("Title.TLabel", background=BG_SIDEBAR, foreground=TEXT_SILVER, font=(ui_font, 14, "bold"))
    style.configure("BrandGold.TLabel", background=BG_SIDEBAR, foreground=GOLD, font=(ui_font, 12, "bold"))
    style.configure("BrandSub.TLabel", background=BG_SIDEBAR, foreground=TEXT_MUTED, font=(ui_font, 8))
    style.configure("NavGroup.TLabel", background=BG_SIDEBAR, foreground=TEXT_DIM, font=(ui_font, 7, "bold"))

    style.configure("ScreenTitle.TLabel", background=BG_APP, foreground=TEXT_SILVER, font=(ui_font, 16, "bold"))
    style.configure("ScreenSub.TLabel", background=BG_APP, foreground=TEXT_MUTED, font=(ui_font, 9))

    style.configure("CardTitle.TLabel", background=BG_SURFACE, foreground=GOLD, font=(ui_font, 8, "bold"))
    style.configure("CardValue.TLabel", background=BG_SURFACE, foreground=TEXT_SILVER, font=(ui_font, 17, "bold"))
    style.configure("CardHero.TLabel", background=BG_SURFACE, foreground=TEXT_SILVER, font=(mono_font, 20, "bold"))
    style.configure("CardMono.TLabel", background=BG_SURFACE, foreground=TEXT_SILVER, font=(mono_font, 9))
    style.configure("CardBody.TLabel", background=BG_SURFACE, foreground=TEXT_SILVER, font=(ui_font, 9))
    style.configure("CardMuted.TLabel", background=BG_SURFACE, foreground=TEXT_MUTED, font=(ui_font, 8))
    style.configure("StatusBar.TLabel", background=BG_SIDEBAR, foreground=TEXT_MUTED, font=(mono_font, 8))

    style.configure(
        "Desk.Treeview",
        background=BG_INPUT,
        fieldbackground=BG_INPUT,
        foreground=TEXT_SILVER,
        bordercolor=BORDER_SUBTLE,
        borderwidth=0,
        rowheight=26,
        font=(mono_font, 9),
    )
    style.configure(
        "Desk.Treeview.Heading",
        background=BG_SURFACE_ALT,
        foreground=GOLD,
        font=(ui_font, 8, "bold"),
        relief="flat",
        padding=(8, 6),
    )
    style.map("Desk.Treeview", background=[("selected", BG_SURFACE_ALT)], foreground=[("selected", GOLD)])
    return style
