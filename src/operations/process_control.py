"""Graceful stop and orphan prevention for supervised child processes (M4.1).

* ``graceful_stop`` asks the child to stop (CTRL_BREAK_EVENT on Windows, SIGTERM elsewhere),
  waits a bounded time, then terminates and finally kills.
* ``KillOnCloseJob`` places children in a Windows Job Object with
  JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, so if the supervisor dies the OS reaps the collector
  instead of leaving an orphan that holds the WebSocket and database connections.
"""

from __future__ import annotations

from dataclasses import dataclass
import signal
import subprocess
import sys
from typing import Any

STOP_GRACEFUL = "GRACEFUL"
STOP_TERMINATED = "TERMINATED"
STOP_KILLED = "KILLED"
STOP_ALREADY_EXITED = "ALREADY_EXITED"
STOP_FAILED = "FAILED"

IS_WINDOWS = sys.platform == "win32"
NEW_PROCESS_GROUP_FLAGS = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if IS_WINDOWS else 0


@dataclass(frozen=True)
class StopOutcome:
    method: str
    returncode: int | None
    detail: str = ""


def request_stop(proc: Any) -> str:
    """Send the platform's graceful stop request. Returns a short description."""
    if IS_WINDOWS:
        proc.send_signal(signal.CTRL_BREAK_EVENT)
        return "CTRL_BREAK_EVENT"
    proc.send_signal(signal.SIGTERM)
    return "SIGTERM"


def graceful_stop(proc: Any, *, graceful_timeout: float = 20.0, terminate_timeout: float = 5.0) -> StopOutcome:
    if proc.poll() is not None:
        return StopOutcome(STOP_ALREADY_EXITED, proc.returncode)
    detail = ""
    try:
        detail = request_stop(proc)
        proc.wait(timeout=graceful_timeout)
        return StopOutcome(STOP_GRACEFUL, proc.returncode, detail)
    except subprocess.TimeoutExpired:
        detail = f"{detail}: no exit within {graceful_timeout:g}s"
    except (OSError, ValueError) as error:
        detail = f"stop_request_failed:{type(error).__name__}"
    try:
        proc.terminate()
        proc.wait(timeout=terminate_timeout)
        return StopOutcome(STOP_TERMINATED, proc.returncode, detail)
    except subprocess.TimeoutExpired:
        pass
    except OSError:
        if proc.poll() is not None:
            return StopOutcome(STOP_TERMINATED, proc.returncode, detail)
    try:
        proc.kill()
        proc.wait(timeout=terminate_timeout)
        return StopOutcome(STOP_KILLED, proc.returncode, detail)
    except (OSError, subprocess.TimeoutExpired) as error:
        return StopOutcome(STOP_FAILED, proc.poll(), f"{detail}; kill_failed:{type(error).__name__}")


class KillOnCloseJob:
    """Windows Job Object whose member processes die when the last job handle closes.

    No-op (``available`` is False) on other platforms or if the Win32 calls fail.
    """

    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001

    def __init__(self) -> None:
        self._handle = None
        self._kernel32 = None
        self.available = False
        if not IS_WINDOWS:
            return
        try:
            self._create()
        except Exception:  # noqa: BLE001 - orphan protection is best-effort, never fatal
            self._handle = None
            self.available = False

    def _create(self) -> None:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        k32.SetInformationJobObject.restype = wintypes.BOOL
        k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
        k32.AssignProcessToJobObject.restype = wintypes.BOOL
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class BASIC_LIMIT(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class EXTENDED_LIMIT(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC_LIMIT),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        handle = k32.CreateJobObjectW(None, None)
        if not handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
        info = EXTENDED_LIMIT()
        info.BasicLimitInformation.LimitFlags = self._JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(handle, self._JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                           ctypes.byref(info), ctypes.sizeof(info)):
            k32.CloseHandle(handle)
            raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")
        self._kernel32, self._handle, self.available = k32, handle, True

    def assign(self, pid: int) -> bool:
        if not self.available or self._kernel32 is None:
            return False
        k32 = self._kernel32
        proc_handle = k32.OpenProcess(self._PROCESS_SET_QUOTA | self._PROCESS_TERMINATE, False, int(pid))
        if not proc_handle:
            return False
        try:
            return bool(k32.AssignProcessToJobObject(self._handle, proc_handle))
        finally:
            k32.CloseHandle(proc_handle)

    def close(self) -> None:
        """Closing the job kills every member still running."""
        if self._handle is not None and self._kernel32 is not None:
            self._kernel32.CloseHandle(self._handle)
        self._handle, self.available = None, False
