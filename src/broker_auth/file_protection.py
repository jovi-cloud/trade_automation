"""Owner-only protection for the stored broker session file.

``LocalTokenStore`` (collector import closure, not modified) calls ``chmod(0o600)``, which on Windows only
toggles the read-only bit and leaves inherited ACLs in place. On Windows this module removes inheritance and
grants full control to the current user's SID only, using the built-in ``icacls`` and ``whoami`` tools. On
other platforms it applies mode 0600. Nothing here reads or prints file contents.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

PROTECTED = "PROTECTED"
NOT_PROTECTED = "NOT_PROTECTED"
MISSING = "MISSING"
UNKNOWN = "UNKNOWN"

_SID_RE = re.compile(r"S-1-[0-9-]+")
_TIMEOUT = 15
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


@dataclass(frozen=True)
class ProtectionResult:
    status: str
    detail: str


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=_TIMEOUT, creationflags=_NO_WINDOW, check=False)


def current_user_sid() -> str | None:
    if os.name != "nt":
        return None
    try:
        out = _run(["whoami", "/user", "/fo", "csv", "/nh"])
    except (OSError, subprocess.SubprocessError):
        return None
    match = _SID_RE.search(out.stdout or "")
    return match.group(0) if match else None


def _acl_entries(path: Path) -> list[str] | None:
    try:
        out = _run(["icacls", str(path)])
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    text = (out.stdout or "").replace(str(path), "", 1)
    return [line.strip() for line in text.splitlines() if ":" in line and "(" in line]


def inspect_protection(path: Path | str) -> ProtectionResult:
    """Read-only: is the file restricted to the current user with no inherited entries?"""
    p = Path(path)
    if not p.exists():
        return ProtectionResult(MISSING, "file not present")
    if os.name != "nt":
        mode = stat.S_IMODE(p.stat().st_mode)
        ok = mode & 0o077 == 0
        return ProtectionResult(PROTECTED if ok else NOT_PROTECTED, f"mode {mode:o}")
    sid = current_user_sid()
    entries = _acl_entries(p)
    if sid is None or entries is None:
        return ProtectionResult(UNKNOWN, "ACL could not be read")
    names = _sid_names()
    inherited = [e for e in entries if "(I)" in e]
    foreign = [e for e in entries if not any(n and n.lower() in e.lower() for n in (sid, *names))]
    if inherited or foreign or not entries:
        return ProtectionResult(NOT_PROTECTED, f"{len(entries)} ACL entries, {len(inherited)} inherited, "
                                               f"{len(foreign)} for other principals")
    return ProtectionResult(PROTECTED, "owner-only ACL, inheritance removed")


def _sid_names() -> tuple[str, ...]:
    user = os.environ.get("USERNAME") or ""
    domain = os.environ.get("USERDOMAIN") or ""
    return tuple(n for n in (f"{domain}\\{user}" if domain and user else "", user) if n)


def restrict_to_current_user(path: Path | str) -> ProtectionResult:
    """Remove inherited ACEs and grant full control to the current user only (Windows), else chmod 0600."""
    p = Path(path)
    if not p.exists():
        return ProtectionResult(MISSING, "file not present")
    if os.name != "nt":
        try:
            os.chmod(p, 0o600)
        except OSError as exc:
            return ProtectionResult(NOT_PROTECTED, f"chmod failed: {type(exc).__name__}")
        return inspect_protection(p)
    sid = current_user_sid()
    if sid is None:
        return ProtectionResult(NOT_PROTECTED, "current user SID unavailable")
    try:
        out = _run(["icacls", str(p), "/inheritance:r", "/grant:r", f"*{sid}:(F)"])
    except (OSError, subprocess.SubprocessError) as exc:
        return ProtectionResult(NOT_PROTECTED, f"icacls failed: {type(exc).__name__}")
    if out.returncode != 0:
        return ProtectionResult(NOT_PROTECTED, f"icacls exit {out.returncode}")
    entries = _acl_entries(p) or []
    others = [e for e in entries if sid.lower() not in e.lower()
              and not any(n.lower() in e.lower() for n in _sid_names())]
    for entry in others:
        principal = entry.split(":", 1)[0].strip()
        if principal:
            _run(["icacls", str(p), "/remove:g", principal])
    return inspect_protection(p)
