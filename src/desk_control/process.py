"""Process identity for the machine that is running the command.

Windows reuses process IDs. The creation time from GetProcessTimes is the
identity that does not move to the next process. A PID whose creation time
differs from the stored time is a different process.

Observation states:
- ALIVE: this host has that PID and its creation time was read.
- ABSENT: this host has no such process.
- UNINSPECTABLE: the process is on another host, or this host could not
  read the creation time. That is not proof the owner has exited.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
import socket

from src.desk_control.errors import ProcessInspectionError

PROCESS_ALIVE = "ALIVE"
PROCESS_ABSENT = "ABSENT"
PROCESS_UNINSPECTABLE = "UNINSPECTABLE"

_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)
_ERROR_ACCESS_DENIED = 5
_ERROR_INVALID_PARAMETER = 87


def host_name():
    """Return a stable host label. It is not a credential."""
    return socket.gethostname().casefold()


def same_instant(left, right):
    """Compare timezone-aware times as the same UTC microsecond."""
    if left is None or right is None:
        return False
    return _utc(left) == _utc(right)


def instant_before(left, right):
    """True when left is strictly earlier than right."""
    if left is None or right is None:
        return False
    return _utc(left) < _utc(right)


def _utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None)


@dataclass(frozen=True)
class ProcessIdentity:
    """One operating-system process on one host."""

    host: str
    pid: int
    started_at: datetime


@dataclass(frozen=True)
class ProcessObservation:
    """What this machine can prove about a stored owner."""

    state: str
    identity: ProcessIdentity | None = None


class WindowsProcessInspector:
    """Read Windows process creation times without a heartbeat thread."""

    def __init__(self, host=None):
        self.host = host_name() if host is None else host.casefold()

    def current(self):
        """Return this process. Raise if its creation time cannot be read."""
        observation = self.observe(self.host, os.getpid())
        if observation.state != PROCESS_ALIVE or observation.identity is None:
            raise ProcessInspectionError(
                "the current process creation time could not be read"
            )
        return observation.identity

    def observe(self, host, pid):
        """Look up a PID on this host.

        Another host is uninspectable. An access failure is uninspectable.
        A missing PID is absent.
        """
        if host is None or pid is None:
            return ProcessObservation(PROCESS_ABSENT)
        if str(host).casefold() != self.host:
            return ProcessObservation(PROCESS_UNINSPECTABLE)
        started_at = _creation_time(int(pid))
        if started_at is None:
            return ProcessObservation(PROCESS_ABSENT)
        if started_at is _UNREADABLE:
            return ProcessObservation(PROCESS_UNINSPECTABLE)
        return ProcessObservation(
            PROCESS_ALIVE,
            ProcessIdentity(host=self.host, pid=int(pid), started_at=started_at),
        )


class _Unreadable:
    """Sentinel: a PID exists but its creation time was not readable."""


_UNREADABLE = _Unreadable()


def _creation_time(pid):
    """Return the UTC creation time, None if the PID is gone, or _UNREADABLE."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    process_query = 0x1000

    class FileTime(ctypes.Structure):
        _fields_ = (
            ("dwLowDateTime", wintypes.DWORD),
            ("dwHighDateTime", wintypes.DWORD),
        )

    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(FileTime),
        ctypes.POINTER(FileTime),
        ctypes.POINTER(FileTime),
        ctypes.POINTER(FileTime),
    )
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL

    handle = kernel.OpenProcess(process_query, False, pid)
    if not handle:
        error = ctypes.get_last_error()
        if error == _ERROR_INVALID_PARAMETER:
            return None
        return _UNREADABLE
    creation = FileTime()
    exit_time = FileTime()
    kernel_time = FileTime()
    user_time = FileTime()
    try:
        ok = kernel.GetProcessTimes(
            handle,
            ctypes.byref(creation),
            ctypes.byref(exit_time),
            ctypes.byref(kernel_time),
            ctypes.byref(user_time),
        )
        if not ok:
            return _UNREADABLE
        ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        return _EPOCH + timedelta(microseconds=ticks // 10)
    finally:
        kernel.CloseHandle(handle)
