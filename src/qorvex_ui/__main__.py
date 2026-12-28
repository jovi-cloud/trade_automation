"""Entry point for QORVEX PySide6 Terminal: `python -m src.qorvex_ui`."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from src.desktop_app.composition import compose_desktop_boundary
from src.operations.log_redaction import install as install_log_redaction
from src.qorvex_ui.main_window import QorvexMainWindow


_OFFSCREEN_PLATFORMS = frozenset({"offscreen", "minimal", "vnc"})


def ensure_desktop_qt_platform() -> str | None:
    """Desktop UI must use the normal Windows Qt plugin.

    Isolated tests set QORVEX_ISOLATED_TEST_RUN=1 and may keep QT_QPA_PLATFORM=offscreen.
    A leaked offscreen value in a desktop launch hides the window; clear it here.
    """
    current = os.environ.get("QT_QPA_PLATFORM", "").strip().lower()
    isolated = os.environ.get("QORVEX_ISOLATED_TEST_RUN", "").strip() == "1"
    if current in _OFFSCREEN_PLATFORMS and not isolated:
        os.environ.pop("QT_QPA_PLATFORM", None)
        return current
    return None


def main() -> int:
    install_log_redaction()
    cleared = ensure_desktop_qt_platform()
    if cleared:
        print(f"[QORVEX-STARTUP] cleared inherited QT_QPA_PLATFORM={cleared}", file=sys.stderr, flush=True)
    if "--in-process" in sys.argv[1:]:
        os.environ["QORVEX_IN_PROCESS"] = "1"
    print("[QORVEX-STARTUP] creating QApplication", file=sys.stderr, flush=True)
    app = QApplication.instance() or QApplication(sys.argv)
    print(
        f"[QORVEX-STARTUP] QApplication ready platform={app.platformName()} screens={len(app.screens())}",
        file=sys.stderr,
        flush=True,
    )
    comp = compose_desktop_boundary()
    print(f"[QORVEX-STARTUP] boundary composed error={comp.composition_error!r}", file=sys.stderr, flush=True)
    win = QorvexMainWindow(boundary=comp.boundary, journal_path=comp.journal_path)
    print(
        f"[QORVEX-STARTUP] window constructed size={win.size().width()}x{win.size().height()} pos={win.x()},{win.y()} parent={win.parent()}",
        file=sys.stderr,
        flush=True,
    )
    if comp.composition_error:
        win.status_lbl.setText(f"Composition warning (PAPER unattached): {comp.composition_error}")
    win.setWindowState((win.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
    win.show()
    win.raise_()
    win.activateWindow()
    app.processEvents()
    print(
        f"[QORVEX-STARTUP] after show() visible={win.isVisible()} active={win.isActiveWindow()} "
        f"geom={win.geometry().getRect()} screen={win.screen().name() if win.screen() else None}",
        file=sys.stderr,
        flush=True,
    )
    print("[QORVEX-STARTUP] entering app.exec()", file=sys.stderr, flush=True)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
