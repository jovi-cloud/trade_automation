"""QORVEX Institutional Quantitative Terminal Design System (PySide6 QSS + Font Resolution)."""

from __future__ import annotations

QORVEX_COLORS: dict[str, str] = {
    "bg_app": "#05070B",
    "bg_navy": "#0B1324",
    "bg_sidebar": "#080B11",
    "bg_surface": "#0B0F17",
    "bg_surface_alt": "#111723",
    "bg_input": "#06090F",
    "bg_hover": "#161E2E",
    "border": "#1F293B",
    "border_subtle": "#161E2C",
    "gold": "#C6A66B",
    "gold_hover": "#D7B97E",
    "gold_pressed": "#AD8E54",
    "gold_muted": "#8F7444",
    "silver": "#E6E8ED",
    "muted": "#8B97AB",
    "dim": "#5A667A",
    "emerald": "#239B78",
    "emerald_bg": "#0D2420",
    "crimson": "#E05A5A",
    "crimson_bg": "#29141D",
    "amber": "#D4A148",
    "amber_bg": "#261D10",
}


def inspect_bundled_brand_font(project_root: object | None = None) -> tuple[str, bool, str]:
    """Register bundled Manrope font into Qt and return (family, loaded_ok, status_text)."""
    from pathlib import Path
    from PySide6.QtGui import QFontDatabase

    root = Path(project_root) if project_root is not None else Path(__file__).resolve().parents[2]
    manrope_path = root / "assets" / "fonts" / "Manrope.ttf"
    if not manrope_path.exists():
        return "Segoe UI", False, "Manrope.ttf missing; fallback Segoe UI active"
    font_id = QFontDatabase.addApplicationFont(str(manrope_path))
    if font_id >= 0:
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            return families[0], True, f"Bundled {families[0]} loaded ({manrope_path.name})"
    if "Manrope" in set(QFontDatabase.families()):
        return "Manrope", True, "Manrope available in Qt font database"
    return "Segoe UI", False, "Manrope.ttf failed to register; fallback Segoe UI active"


def load_bundled_brand_fonts(project_root: object | None = None) -> str:
    """Register bundled Manrope font into Qt's font database and return its family name."""
    family, _, _ = inspect_bundled_brand_font(project_root)
    return family


def resolve_qt_fonts() -> tuple[str, str, bool, bool]:
    """Detect Inter and IBM Plex Mono in Qt's font database; fall back to Segoe UI / Consolas."""
    from PySide6.QtGui import QFontDatabase

    families = set(QFontDatabase.families())
    has_inter = "Inter" in families
    has_mono = "IBM Plex Mono" in families
    ui_font = "Inter" if has_inter else "Segoe UI"
    mono_font = "IBM Plex Mono" if has_mono else "Consolas"
    return ui_font, mono_font, has_inter, has_mono


def build_qss_stylesheet(ui_font: str, mono_font: str) -> str:
    """Return the deep-charcoal & restrained-gold institutional terminal QSS stylesheet."""
    c = QORVEX_COLORS
    return f"""
    QMainWindow, QWidget#RootWindow {{
        background-color: {c['bg_app']};
        color: {c['silver']};
        font-family: "{ui_font}";
        font-size: 11px;
    }}
    QWidget#TopHeader {{
        background-color: {c['bg_sidebar']};
        border-bottom: 1px solid {c['border_subtle']};
    }}
    QWidget#TopNavBar {{
        background-color: {c['bg_app']};
        border-bottom: 1px solid {c['border_subtle']};
    }}
    QWidget#StatusFooter {{
        background-color: {c['bg_sidebar']};
        border-top: 1px solid {c['border_subtle']};
    }}
    QFrame#QorvexPanel {{
        background-color: {c['bg_surface']};
        border: 1px solid {c['border_subtle']};
        border-radius: 2px;
    }}
    QFrame#KpiStrip {{
        background-color: {c['bg_surface']};
        border: 1px solid {c['border_subtle']};
        border-radius: 2px;
    }}
    QFrame#Hairline {{
        background-color: {c['border_subtle']};
        max-height: 1px;
        min-height: 1px;
    }}
    QSplitter::handle {{
        background-color: {c['border_subtle']};
    }}
    QSplitter::handle:horizontal {{
        width: 3px;
    }}
    QSplitter::handle:vertical {{
        height: 3px;
    }}
    QSplitter::handle:hover {{
        background-color: {c['gold_muted']};
    }}
    QTabWidget::pane {{
        border: 1px solid {c['border_subtle']};
        background-color: {c['bg_surface']};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {c['bg_sidebar']};
        color: {c['muted']};
        border: 1px solid {c['border_subtle']};
        border-bottom: none;
        padding: 4px 10px;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.5px;
    }}
    QTabBar::tab:selected {{
        background-color: {c['bg_surface']};
        color: {c['gold']};
        border-top: 2px solid {c['gold']};
    }}
    QTabBar::tab:hover:!selected {{
        color: {c['silver']};
        background-color: {c['bg_hover']};
    }}
    QProgressBar {{
        background-color: {c['bg_input']};
        border: 1px solid {c['border_subtle']};
        border-radius: 1px;
        max-height: 6px;
        min-height: 6px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: {c['gold']};
    }}
    QLabel#ScreenTitle {{
        color: {c['silver']};
        font-size: 14px;
        font-weight: 700;
    }}
    QLabel#ScreenSubtitle {{
        color: {c['muted']};
        font-size: 10px;
    }}
    QLabel#PanelTitle {{
        color: {c['gold']};
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.8px;
    }}
    QLabel#HeroPrice {{
        color: {c['silver']};
        font-family: "{mono_font}";
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel#KpiValue {{
        color: {c['silver']};
        font-family: "{mono_font}";
        font-size: 13px;
        font-weight: 700;
    }}
    QLabel#KpiLabel {{
        color: {c['dim']};
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 0.5px;
    }}
    QLabel#MonoValue {{
        color: {c['silver']};
        font-family: "{mono_font}";
        font-size: 11px;
    }}
    QLabel#MutedText {{
        color: {c['muted']};
        font-size: 10px;
    }}
    QPushButton#TopNavTab {{
        background-color: transparent;
        color: {c['muted']};
        border: none;
        border-bottom: 2px solid transparent;
        padding: 5px 10px;
        font-size: 10px;
        font-weight: 600;
        letter-spacing: 0.4px;
    }}
    QPushButton#TopNavTab:hover {{
        color: {c['silver']};
        background-color: {c['bg_hover']};
    }}
    QPushButton#TopNavTab[active="true"] {{
        background-color: {c['bg_surface']};
        color: {c['gold']};
        font-weight: 700;
        border-bottom: 2px solid {c['gold']};
    }}
    QPushButton#PrimaryGoldBtn {{
        background-color: {c['gold']};
        color: {c['bg_app']};
        border: 1px solid {c['gold']};
        border-radius: 2px;
        padding: 4px 10px;
        font-weight: 700;
        font-size: 10px;
    }}
    QPushButton#PrimaryGoldBtn:hover {{
        background-color: {c['gold_hover']};
    }}
    QPushButton#PrimaryGoldBtn:pressed {{
        background-color: {c['gold_pressed']};
    }}
    QPushButton#SecondaryBtn {{
        background-color: {c['bg_surface_alt']};
        color: {c['silver']};
        border: 1px solid {c['border']};
        border-radius: 2px;
        padding: 4px 10px;
        font-size: 10px;
    }}
    QPushButton#SecondaryBtn:hover {{
        background-color: {c['bg_hover']};
        border-color: {c['gold_muted']};
    }}
    QPushButton#DestructiveBtn {{
        background-color: {c['crimson_bg']};
        color: {c['crimson']};
        border: 1px solid #5A2836;
        border-radius: 2px;
        padding: 4px 10px;
        font-weight: 700;
        font-size: 10px;
    }}
    QPushButton#DestructiveBtn:hover {{
        background-color: #422030;
    }}
    QPushButton#GhostBtn {{
        background-color: transparent;
        color: {c['muted']};
        border: 1px solid {c['border_subtle']};
        border-radius: 2px;
        padding: 3px 8px;
        font-size: 10px;
    }}
    QPushButton#GhostBtn:hover {{
        background-color: {c['bg_surface']};
        color: {c['silver']};
    }}
    QLineEdit {{
        background-color: {c['bg_input']};
        color: {c['silver']};
        border: 1px solid {c['border']};
        border-radius: 2px;
        padding: 4px 8px;
        font-family: "{mono_font}";
        font-size: 11px;
    }}
    QLineEdit:focus {{
        border-color: {c['gold']};
    }}
    QComboBox {{
        background-color: {c['bg_input']};
        color: {c['silver']};
        border: 1px solid {c['border']};
        border-radius: 2px;
        padding: 3px 8px;
        font-family: "{ui_font}";
        font-size: 10px;
    }}
    QComboBox:focus {{
        border-color: {c['gold']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {c['bg_surface']};
        color: {c['silver']};
        selection-background-color: {c['bg_surface_alt']};
        selection-color: {c['gold']};
        border: 1px solid {c['border']};
    }}
    QTableWidget {{
        background-color: {c['bg_input']};
        alternate-background-color: {c['bg_surface']};
        color: {c['silver']};
        gridline-color: {c['border_subtle']};
        border: 1px solid {c['border_subtle']};
        font-family: "{mono_font}";
        font-size: 11px;
        selection-background-color: {c['bg_surface_alt']};
        selection-color: {c['gold']};
    }}
    QTableWidget::item {{
        padding: 2px 6px;
    }}
    QHeaderView::section {{
        background-color: {c['bg_surface_alt']};
        color: {c['gold']};
        border: none;
        border-bottom: 1px solid {c['border']};
        border-right: 1px solid {c['border_subtle']};
        padding: 4px 6px;
        font-family: "{ui_font}";
        font-size: 10px;
        font-weight: 700;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: {c['bg_app']};
        width: 7px;
    }}
    QScrollBar::handle:vertical {{
        background: {c['border']};
        border-radius: 3px;
        min-height: 20px;
    }}
    """
