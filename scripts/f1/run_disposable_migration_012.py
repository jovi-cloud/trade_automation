"""Validate migrations 012 and 013 (apply, use, rollback, restore) on a throwaway PostgreSQL cluster, then destroy it.

Creates a new cluster with initdb in a temporary directory, on a free 127.0.0.1 port (never 5432 or
55432), applies the real nifty_market_ops bootstrap, runs tests/test_f1_migration_012_pg.py with every
production database variable removed, writes the log to the evidence directory and removes the cluster.
Touches no existing database.

    .venv\\Scripts\\python.exe scripts\\f1\\run_disposable_migration_012.py [--evidence-dir DIR]
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_PG_BIN = Path(r"C:\Program Files\PostgreSQL\18\bin")
DEFAULT_EVIDENCE = Path.home() / "qorvex_evidence" / "F1_activation"
STRIPPED_ENV = ("NIFTY_OPS_DSN", "PAPER_L11_TEST_DSN", "DATABASE_URL", "PGPASSWORD", "PGHOST", "PGPORT",
                "PGUSER", "PGDATABASE", "PGSERVICE", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")


def _free_port() -> int:
    while True:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port not in (5432, 55432):
            return port


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pg-bin", type=Path, default=DEFAULT_PG_BIN)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE)
    args = parser.parse_args()

    env = {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(REPO))
    root = Path(tempfile.mkdtemp(prefix="qorvex_f1_pg_"))
    data, log = root / "data", root / "server.log"
    port = _free_port()
    args.evidence_dir.mkdir(parents=True, exist_ok=True)
    report = args.evidence_dir / f"migration_012_013_disposable_{datetime.now():%Y%m%d_%H%M%S}.txt"
    lines = [f"disposable cluster: {root} port {port}", f"started: {datetime.now().isoformat()}"]
    started = False
    try:
        steps = [
            [str(args.pg_bin / "initdb"), "-D", str(data), "-U", "postgres", "--auth=trust", "-E", "UTF8",
             "--locale=C"],
            [str(args.pg_bin / "pg_ctl"), "-D", str(data), "-l", str(log), "-w", "-o",
             f"-p {port} -c listen_addresses=127.0.0.1", "start"],
        ]
        for cmd in steps:
            # The server inherits pg_ctl's handles on Windows: never pipe them, or the call never returns.
            out = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=env, timeout=180)
            lines.append(f"$ {Path(cmd[0]).name} -> {out.returncode}")
            if out.returncode != 0:
                lines.append(log.read_text(encoding="utf-8", errors="replace") if log.exists() else "")
                return 1
        started = True
        env.update(QORVEX_F1_PG_PORT=str(port), QORVEX_F1_PG_BIN=str(args.pg_bin))
        out = subprocess.run(
            [sys.executable, "-m", "unittest", "-v", "tests.test_f1_migration_012_pg"],
            cwd=REPO, capture_output=True, text=True, env=env, timeout=900,
        )
        lines.append(out.stdout + out.stderr)
        lines.append(f"unittest exit code: {out.returncode}")
        return out.returncode
    finally:
        if started:
            subprocess.run([str(args.pg_bin / "pg_ctl"), "-D", str(data), "-m", "fast", "-w", "stop"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=env, timeout=120)
        shutil.rmtree(root, ignore_errors=True)
        lines.append(f"cluster removed: {not root.exists()}  finished: {datetime.now().isoformat()}")
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        print(f"evidence: {report}")


if __name__ == "__main__":
    sys.exit(main())
