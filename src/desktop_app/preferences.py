"""Persistent local UI preferences (window geometry, active section) without engine state."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from src.desktop_app.models import NAV_SECTIONS

DEFAULT_GEOMETRY = "1360x860"
DEFAULT_SECTION = "Dashboard"


@dataclass(frozen=True)
class UiPreferences:
    """User-interface-only preferences persisted locally."""

    window_geometry: str = DEFAULT_GEOMETRY
    last_section: str = DEFAULT_SECTION
    refresh_interval_ms: int = 5000
    theme: str = "Midnight Navy"
    density: str = "Compact"
    default_timeframe: str = "5m"
    show_crosshair: bool = True
    show_grid: bool = True
    default_landing_section: str = DEFAULT_SECTION
    restore_window_geometry: bool = True
    confirm_sensitive_actions: bool = True
    notify_critical: bool = True
    notify_warning: bool = True
    notify_info: bool = False
    notify_sound: bool = False
    timestamp_format: str = "YYYY-MM-DD HH:MM:SS IST"
    decimal_precision: int = 2
    table_density: str = "Compact"


def default_preferences_path(project_root: Path | None = None) -> Path:
    root = (
        Path(project_root)
        if project_root is not None
        else Path(__file__).resolve().parents[2]
    )
    return root / "config" / "operator" / "ui_preferences.json"


def load_ui_preferences(path: Path | None = None) -> UiPreferences:
    target = path or default_preferences_path()
    if not target.exists():
        return UiPreferences()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return UiPreferences()
    if not isinstance(raw, dict):
        return UiPreferences()

    geometry = str(raw.get("window_geometry", DEFAULT_GEOMETRY)).strip() or DEFAULT_GEOMETRY
    section = str(raw.get("last_section", DEFAULT_SECTION))
    legacy_map = {
        "Risk Configuration": "Risk & Configuration",
        "System Monitoring": "System & Monitoring",
    }
    section = legacy_map.get(section, section)
    if section not in NAV_SECTIONS:
        section = DEFAULT_SECTION
    try:
        interval = int(raw.get("refresh_interval_ms", 5000))
    except (TypeError, ValueError):
        interval = 5000
    interval = max(1000, min(60000, interval))
    theme = str(raw.get("theme", "Midnight Navy")).strip() or "Midnight Navy"
    if theme != "Midnight Navy":
        theme = "Midnight Navy"
    density = str(raw.get("density", "Compact")).strip()
    if density not in ("Compact", "Comfortable"):
        density = "Compact"
    tf = str(raw.get("default_timeframe", "5m")).strip()
    if tf not in ("1m", "5m"):
        tf = "5m"
    landing = str(raw.get("default_landing_section", DEFAULT_SECTION))
    if landing not in NAV_SECTIONS:
        landing = DEFAULT_SECTION
    ts_fmt = str(raw.get("timestamp_format", "YYYY-MM-DD HH:MM:SS IST"))
    if ts_fmt not in ("YYYY-MM-DD HH:MM:SS IST", "ISO-8601 IST", "HH:MM:SS IST"):
        ts_fmt = "YYYY-MM-DD HH:MM:SS IST"
    try:
        prec = int(raw.get("decimal_precision", 2))
    except (TypeError, ValueError):
        prec = 2
    if prec not in (2, 4):
        prec = 2
    tbl_dens = str(raw.get("table_density", "Compact"))
    if tbl_dens not in ("Compact", "Standard"):
        tbl_dens = "Compact"
    return UiPreferences(
        window_geometry=geometry,
        last_section=section,
        refresh_interval_ms=interval,
        theme=theme,
        density=density,
        default_timeframe=tf,
        show_crosshair=bool(raw.get("show_crosshair", True)),
        show_grid=bool(raw.get("show_grid", True)),
        default_landing_section=landing,
        restore_window_geometry=bool(raw.get("restore_window_geometry", True)),
        confirm_sensitive_actions=bool(raw.get("confirm_sensitive_actions", True)),
        notify_critical=bool(raw.get("notify_critical", True)),
        notify_warning=bool(raw.get("notify_warning", True)),
        notify_info=bool(raw.get("notify_info", False)),
        notify_sound=bool(raw.get("notify_sound", False)),
        timestamp_format=ts_fmt,
        decimal_precision=prec,
        table_density=tbl_dens,
    )


def save_ui_preferences(prefs: UiPreferences, path: Path | None = None) -> Path:
    target = path or default_preferences_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(asdict(prefs), indent=2) + "\n",
        encoding="utf-8",
    )
    return target
