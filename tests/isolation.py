"""Test isolation support: a fail-closed protected-path guard and temp-root desktop fixtures.

The guard stops a test process from touching real operator state in this
repository: SQLite connections, file writes, renames, deletions and new
directories under the protected directories below, and any PostgreSQL connection. Reading ordinary
files (for example copying the approved desk config into a temp directory) is
allowed.

Every blocked attempt raises ``ProtectedPathError`` and is also recorded, because
application code sometimes catches broad exceptions; ``assert_no_violations``
and the isolated runner report recorded attempts so they cannot pass silently.
"""

from __future__ import annotations

import builtins
import io
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
PROTECTED_DIRS: tuple[Path, ...] = tuple(REPO_ROOT / d for d in ("data", "logs", "research", "config", ".kite"))
_WRITE_MODE_CHARS = frozenset("wax+")


class ProtectedPathError(RuntimeError):
    """A test attempted to use real operator state."""


_lock = threading.RLock()
_installed: dict[str, Any] = {}
_violations: list[str] = []


def _norm(path: Path) -> str:
    return os.path.normcase(str(path.resolve(strict=False)))


_PROTECTED_NORM = tuple(_norm(p) for p in PROTECTED_DIRS)


def is_protected(target: Any) -> bool:
    if isinstance(target, int) or target is None:
        return False
    try:
        text = os.fspath(target)
    except TypeError:
        return False
    if isinstance(text, bytes):
        text = text.decode(errors="replace")
    if not text or text == ":memory:":
        return False
    if text.startswith("file:"):
        parsed = urlparse(text)
        text = unquote(parsed.path or text[5:].split("?", 1)[0])
        if len(text) > 2 and text[0] == "/" and text[2] == ":":
            text = text[1:]
        if not text or text == ":memory:":
            return False
    norm = _norm(Path(text))
    return any(norm == p or norm.startswith(p + os.sep) for p in _PROTECTED_NORM)


def _block(kind: str, target: Any) -> None:
    message = f"protected path blocked in test: {kind} {os.fspath(target) if not isinstance(target, int) else target}"
    with _lock:
        _violations.append(message)
    raise ProtectedPathError(message)


def _guard_sqlite_connect(original):
    def connect(database, *args, **kwargs):
        if is_protected(database):
            _block("sqlite3.connect", database)
        return original(database, *args, **kwargs)

    return connect


def _guard_open(original):
    def guarded_open(file, mode="r", *args, **kwargs):
        if isinstance(mode, str) and _WRITE_MODE_CHARS & set(mode) and is_protected(file):
            _block(f"open(mode={mode!r})", file)
        return original(file, mode, *args, **kwargs)

    return guarded_open


def _guard_two_path(name, original):
    def guarded(src, dst, *args, **kwargs):
        for p in (src, dst):
            if is_protected(p):
                _block(name, p)
        return original(src, dst, *args, **kwargs)

    return guarded


def _guard_one_path(name, original):
    def guarded(path, *args, **kwargs):
        if is_protected(path):
            _block(name, path)
        return original(path, *args, **kwargs)

    return guarded


def _guard_mkdir(original):
    def guarded(path, *args, **kwargs):
        if is_protected(path) and not os.path.exists(path):
            _block("os.mkdir", path)
        return original(path, *args, **kwargs)

    return guarded


def _blocked_postgres(*_args, **_kwargs):
    _block("postgres connect", "<connection withheld in isolated tests>")


def install() -> None:
    """Install the guard process-wide (idempotent)."""
    with _lock:
        if _installed:
            return
        _installed["sqlite3.connect"] = (sqlite3, "connect", sqlite3.connect)
        sqlite3.connect = _guard_sqlite_connect(sqlite3.connect)
        original_open = builtins.open
        _installed["builtins.open"] = (builtins, "open", original_open)
        _installed["io.open"] = (io, "open", io.open)
        guarded_open = _guard_open(original_open)
        builtins.open = guarded_open
        io.open = guarded_open
        for name in ("replace", "rename"):
            _installed[f"os.{name}"] = (os, name, getattr(os, name))
            setattr(os, name, _guard_two_path(f"os.{name}", getattr(os, name)))
        for name in ("remove", "unlink", "rmdir"):
            _installed[f"os.{name}"] = (os, name, getattr(os, name))
            setattr(os, name, _guard_one_path(f"os.{name}", getattr(os, name)))
        _installed["os.mkdir"] = (os, "mkdir", os.mkdir)
        os.mkdir = _guard_mkdir(os.mkdir)
        _installed["shutil.rmtree"] = (shutil, "rmtree", shutil.rmtree)
        shutil.rmtree = _guard_one_path("shutil.rmtree", shutil.rmtree)
        for module_name in ("psycopg", "psycopg2"):
            try:
                module = __import__(module_name)
            except ImportError:
                continue
            attr = "con" + "nect"
            _installed[f"{module_name}.{attr}"] = (module, attr, getattr(module, attr))
            setattr(module, attr, _blocked_postgres)


def uninstall() -> None:
    with _lock:
        for module, attr, original in _installed.values():
            setattr(module, attr, original)
        _installed.clear()


def installed() -> bool:
    return bool(_installed)


def violations() -> tuple[str, ...]:
    with _lock:
        return tuple(_violations)


def reset_violations() -> None:
    with _lock:
        _violations.clear()


def assert_no_violations(testcase: unittest.TestCase | None = None) -> None:
    found = violations()
    if found:
        message = "protected-path violations: " + "; ".join(found)
        if testcase is not None:
            testcase.fail(message)
        raise AssertionError(message)


def assert_outside_protected(testcase: unittest.TestCase, *paths: Any) -> None:
    for p in paths:
        if p is not None:
            testcase.assertFalse(is_protected(p), f"{p} is real operator state")


# ---------------------------------------------------------------------- desktop fixtures


def build_isolated_desktop_root(root: Path) -> Path:
    """Create a test-owned operator layout under `root`; return its launch_paths.json.

    The approved desk config is copied (read only) so risk validation and
    confirmation operate on a test-owned file with the same approved content.
    """
    (root / "config" / "operator").mkdir(parents=True, exist_ok=True)
    (root / "logs").mkdir(parents=True, exist_ok=True)
    (root / "data").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REPO_ROOT / "config" / "operator" / "desk_config.json",
                    root / "config" / "operator" / "desk_config.json")
    paths_file = root / "config" / "operator" / "launch_paths.json"
    paths_file.write_text(json.dumps({
        "desk_config": "config/operator/desk_config.json",
        "paper_journal": "data/paper_session.sqlite",
        "collector_status_log": "logs/nifty_collector_status.jsonl",
    }), encoding="utf-8")
    return paths_file


def isolated_desktop_composition(testcase: unittest.TestCase, **compose_kwargs: Any):
    """Compose the real desktop boundary over a temporary operator root.

    Returns (composition, root). The directory is removed by the test's cleanup.
    """
    from src.desktop_app.composition import compose_desktop_boundary

    tmp = tempfile.TemporaryDirectory(prefix="qorvex_desk_", ignore_cleanup_errors=True)
    testcase.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    paths_file = build_isolated_desktop_root(root)
    compose_kwargs.setdefault("allow_in_process_fallback", True)
    comp = compose_desktop_boundary(project_root=root, paths_file=paths_file, **compose_kwargs)
    assert_outside_protected(testcase, root, comp.journal_path)
    return comp, root


__all__ = [
    "PROTECTED_DIRS", "ProtectedPathError", "assert_no_violations", "assert_outside_protected",
    "build_isolated_desktop_root", "install", "installed", "is_protected", "isolated_desktop_composition",
    "reset_violations", "uninstall", "violations",
]
