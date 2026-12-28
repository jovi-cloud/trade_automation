"""Run unittest modules in a child process with database and secret variables withheld.

Usage (from the repository root):
    .venv\\Scripts\\python.exe scripts\\run_isolated_tests.py tests.test_m2_6_institutional_intelligence
    .venv\\Scripts\\python.exe scripts\\run_isolated_tests.py --list-postgres-tests

Only the child process environment is filtered. The caller's process and the
user's persistent environment settings are never modified. Withheld variable
names are reported; their values are never printed.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Mapping


ROOT = Path(__file__).resolve().parents[1]
# Child bootstrap: install the fail-closed protected-path guard (tests/isolation.py) before any
# test module is imported, and fail the run if any blocked attempt was recorded, even if the
# application code swallowed the exception.
GUARDED_CHILD = (
    "import sys, unittest\n"
    "from tests import isolation\n"
    "isolation.install()\n"
    "prog = unittest.main(module=None, argv=['unittest', '-v', *sys.argv[1:]], exit=False)\n"
    "found = isolation.violations()\n"
    "if found:\n"
    "    print(f'PROTECTED-PATH VIOLATIONS ({len(found)}):')\n"
    "    for v in found:\n"
    "        print('  ' + v)\n"
    "sys.exit(0 if prog.result.wasSuccessful() and not found else 1)\n"
)
WITHHELD_EXACT = frozenset({
    "NIFTY_OPS_DSN", "PAPER_RUNNER_TEST_DSN", "DATABASE_URL", "DB_PASSWORD", "EIA_API_KEY",
})
WITHHELD_PREFIXES = ("PG", "KITE_")
WITHHELD_PATTERN = re.compile(r"DSN|PASSWORD|PASSWD|API_KEY|TOKEN|SECRET|CREDENTIAL", re.IGNORECASE)
POSTGRES_MARKERS = ("NIFTY_OPS_DSN", "PAPER_RUNNER_TEST_DSN", "connect_nifty_ops", "psycopg.connect",
                    "src.database.connection")


def is_withheld(name: str) -> bool:
    upper = name.upper()
    return upper in WITHHELD_EXACT or upper.startswith(WITHHELD_PREFIXES) or bool(WITHHELD_PATTERN.search(upper))


def build_child_env(parent: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    """Return (child environment, sorted withheld names). The parent mapping is not modified."""
    child: dict[str, str] = {}
    withheld: list[str] = []
    for name, value in parent.items():
        if is_withheld(name):
            withheld.append(name)
        else:
            child[name] = value
    child["PYTHONDONTWRITEBYTECODE"] = "1"
    child["QORVEX_ISOLATED_TEST_RUN"] = "1"
    # Offscreen Qt belongs only in the isolated child. The caller environment is unchanged,
    # so a later desktop launch is not forced onto a windowless platform.
    if not str(child.get("QT_QPA_PLATFORM") or "").strip():
        child["QT_QPA_PLATFORM"] = "offscreen"
    return child, sorted(withheld)


def postgres_dependent_tests(tests_dir: Path = ROOT / "tests") -> dict[str, list[str]]:
    """Static scan: test modules that reference PostgreSQL DSNs or connectors."""
    found: dict[str, list[str]] = {}
    for path in sorted(tests_dir.glob("test_*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        markers = [m for m in POSTGRES_MARKERS if m in text]
        if markers:
            found[path.stem] = markers
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("modules", nargs="*", help="unittest module names, e.g. tests.test_m2_6_institutional_intelligence")
    parser.add_argument("--list-postgres-tests", action="store_true")
    parser.add_argument("--no-path-guard", action="store_true",
                        help="diagnostics only: run without the protected-path guard")
    args = parser.parse_args(argv)

    if args.list_postgres_tests:
        deps = postgres_dependent_tests()
        print("PostgreSQL-dependent test modules (static scan; not run by default):")
        for module, markers in deps.items():
            print(f"  {module}: {', '.join(markers)}")
        if not deps:
            print("  none")
        return 0
    if not args.modules:
        parser.error("no test modules given")

    env, withheld = build_child_env(os.environ)
    print(f"Withheld from child environment ({len(withheld)}): {', '.join(withheld) or 'none'}")
    flagged = sorted(set(m.rsplit('.', 1)[-1] for m in args.modules) & set(postgres_dependent_tests()))
    if flagged:
        print(f"Note: {', '.join(flagged)} reference PostgreSQL; database-dependent cases will skip or fail "
              f"in an isolated run because connections are blocked.")
    if args.no_path_guard and flagged:
        print("Refusing --no-path-guard: src.database.connection loads .env, so withholding variables "
              "does not stop these modules reaching PostgreSQL.")
        return 2
    if args.no_path_guard:
        print("Protected-path guard: OFF (diagnostics only)")
        command = [sys.executable, "-m", "unittest", "-v", *args.modules]
    else:
        print("Protected-path guard: ON (real data/, logs/, research/, config/, .kite/ and PostgreSQL blocked)")
        command = [sys.executable, "-c", GUARDED_CHILD, *args.modules]
    result = subprocess.run(command, cwd=ROOT, env=env)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
