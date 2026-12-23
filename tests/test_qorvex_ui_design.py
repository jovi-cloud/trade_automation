"""Tests for QORVEX design system, brand assets, 10-screen navigation, and safety pills."""

from __future__ import annotations

import gc
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from src.desktop_app import theme
from src.desktop_app.app import NiftyDesktopApp
from src.desktop_app.components import badge_colors
from src.desktop_app.models import NAV_SECTIONS
from src.desktop_app.preferences import load_ui_preferences
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from tests import isolation


def setUpModule() -> None:
    isolation.install()


class QorvexDesignSystemTests(unittest.TestCase):
    def test_qorvex_palette_tokens_and_semantic_badges(self) -> None:
        self.assertEqual(theme.BG_APP, "#0B1324")
        self.assertEqual(theme.BG_SURFACE, "#142238")
        self.assertEqual(theme.BG_SURFACE_ALT, "#1B2B42")
        self.assertEqual(theme.GOLD, "#C6A66B")
        self.assertEqual(theme.TEXT_SILVER, "#E6E8ED")
        self.assertEqual(theme.EMERALD, "#239B78")
        self.assertEqual(theme.CRIMSON, "#E05A5A")

        # Emerald only for healthy/active/ok, Crimson for unavailable/disabled/critical
        _, bg_ok, fg_ok = badge_colors("HEALTHY")
        self.assertEqual(fg_ok, theme.EMERALD)
        self.assertEqual(bg_ok, theme.EMERALD_BG)

        _, bg_bad, fg_bad = badge_colors("UNAVAILABLE")
        self.assertEqual(fg_bad, theme.CRIMSON)
        self.assertEqual(bg_bad, theme.CRIMSON_BG)

    def test_qorvex_brand_assets_and_windows_icon_exist(self) -> None:
        assets_dir = Path(__file__).resolve().parents[1] / "assets" / "qorvex"
        for name in (
            "qorvex.ico",
            "qorvex_symbol_gold.svg",
            "qorvex_logo_primary_dark.svg",
            "qorvex_logo_primary_light.svg",
            "qorvex_lockup_horizontal_dark.svg",
            "qorvex_lockup_horizontal_light.svg",
            "qorvex_icon_256.png",
        ):
            p = assets_dir / name
            self.assertTrue(p.exists(), f"Missing asset: {p}")
            self.assertGreater(p.stat().st_size, 0)

    def test_all_ten_screens_render_with_unavailable_and_composed_data(self) -> None:
        self.assertEqual(len(NAV_SECTIONS), 10)
        comp, _root = isolation.isolated_desktop_composition(self)
        self.assertTrue(comp.paper_attached)

        with tempfile.TemporaryDirectory() as tmp:
            pref_path = Path(tmp) / "ui_prefs.json"
            tk_root = tk.Tk()
            tk_root.withdraw()
            app = NiftyDesktopApp(
                boundary=comp.boundary,
                preferences_path=pref_path,
                root=tk_root,
            )
            try:
                self.assertEqual(tk_root.title(), "QORVEX — Autonomous Trading System")
                self.assertEqual(app._pill_mode.cget("text"), "PAPER MODE")
                self.assertEqual(app._pill_real.cget("text"), "REAL EXEC: DISABLED")
                for section in NAV_SECTIONS:
                    app.select_section(section)
                    self.assertEqual(app.active_section, section)
                tk_root.update_idletasks()
            finally:
                app.close()
                tk_root.destroy()
                del app, tk_root
                gc.collect()

            self.assertEqual(load_ui_preferences(pref_path).last_section, NAV_SECTIONS[-1])
            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
