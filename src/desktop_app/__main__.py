"""Entry point for launching QORVEX Desktop (`--tk` retains the Tkinter fallback)."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--tk" in args:
        from src.desktop_app.app import NiftyDesktopApp
        from src.desktop_app.composition import compose_desktop_boundary

        comp = compose_desktop_boundary()
        app = NiftyDesktopApp(boundary=comp.boundary)
        if comp.composition_error:
            app._status_label.configure(
                text=f"Composition warning (PAPER unattached): {comp.composition_error}"
            )
        app.run()
        return 0

    from src.qorvex_ui.__main__ import main as qorvex_main

    return qorvex_main()


if __name__ == "__main__":
    raise SystemExit(main())
