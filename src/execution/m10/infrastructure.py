"""Operational infrastructure readiness checks.

Missing or failed observations fail closed. This module does not restart
services, write production databases, or expose secrets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import shutil
from typing import Any, Mapping

from src.execution.m9.contracts import require_aware

REQUIRED_CHECKS = (
    "network_availability",
    "static_ip_identity",
    "broker_session_health",
    "account_freshness",
    "market_feed_freshness",
    "engine_health",
    "collector_health",
    "clock_synchronization",
    "process_supervision",
    "audit_persistence",
    "database_availability",
    "disk_health",
    "memory_health",
    "emergency_stop_availability",
    "recovery_after_interruption",
)


@dataclass(frozen=True)
class InfrastructureReport:
    overall: str
    checks: dict[str, str]
    blockers: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall,
            "checks": dict(self.checks),
            "blockers": list(self.blockers),
            "ready": False,
        }


def sample_local_resources() -> dict[str, str]:
    usage = shutil.disk_usage(".")
    disk = "READY" if usage.free > 500 * 1024 * 1024 else "NOT_READY"
    memory = "UNVERIFIED"
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            memory = "READY" if int(stat.dwMemoryLoad) < 95 else "NOT_READY"
    except Exception:  # noqa: BLE001
        memory = "UNVERIFIED"
    return {"disk_health": disk, "memory_health": memory}


def assess_infrastructure(
    observations: Mapping[str, Any] | None,
    *,
    now: datetime,
) -> InfrastructureReport:
    require_aware(now, "now")
    observed = dict(observations or {})
    checks: dict[str, str] = {}
    blockers: list[str] = []
    for name in REQUIRED_CHECKS:
        value = observed.get(name)
        if value is True or str(value).upper() in {"READY", "OK", "CLEAR", "FRESH", "CONNECTED"}:
            checks[name] = "READY"
            continue
        if value in (None, "", False):
            checks[name] = "NOT_READY"
            blockers.append(f"missing_or_unverified:{name}")
        else:
            checks[name] = str(value)
            if str(value).upper() not in {"READY", "OK"}:
                blockers.append(f"{name}:{value}")
    overall = "READY" if not blockers else "NOT_READY"
    return InfrastructureReport(overall=overall, checks=checks, blockers=tuple(blockers))
