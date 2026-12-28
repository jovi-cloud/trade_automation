"""Collector entry point that makes Windows CTRL_BREAK a graceful stop (M4.1).

``collector_cli`` already stops cleanly on SIGINT/SIGTERM (flushes candles, writes
``final_status``) but on Windows the supervisor could only ``TerminateProcess`` it. A child
started in its own process group can receive CTRL_BREAK_EVENT, which Python delivers as SIGBREAK;
this launcher forwards SIGBREAK to whatever SIGINT handler is installed at that moment (the
collector's own stop handler once it is running). The collector module is imported and run
unchanged, so its import closure is not modified.

    python -m src.operations.collector_launcher <collector_cli arguments>
"""

from __future__ import annotations

import signal
import sys


def install_break_bridge() -> bool:
    sigbreak = getattr(signal, "SIGBREAK", None)
    if sigbreak is None:
        return False

    def _forward_to_sigint(signum, frame):  # noqa: ANN001 - signal handler signature
        handler = signal.getsignal(signal.SIGINT)
        if callable(handler):
            handler(signum, frame)
        else:
            raise KeyboardInterrupt

    signal.signal(sigbreak, _forward_to_sigint)
    return True


def main(argv: list[str] | None = None) -> int:
    install_break_bridge()
    from src.integrations.kite.collector_cli import main as collector_main

    return int(collector_main(sys.argv[1:] if argv is None else argv) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
