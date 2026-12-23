"""Collector supervisor process-liveness for REAL read-only desk host (R1.6).

Reuses ``verify_supervisor_ownership`` (lock PID + process identity + started_at).
Never infers HEALTHY from a JSONL status file alone. Never starts or stops the
collector. Read-only lock inspection only.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from src.monitoring.paper_collector_supervision import (
    DEFAULT_COLLECTOR_LOCK_PATH,
    REASON_LOCK_UNREADABLE,
    REASON_NO_LOCK,
    REASON_OWNER_IDENTITY_MISMATCH,
    REASON_OWNER_NOT_LIVE,
    REASON_OWNER_UNINSPECTABLE,
    REASON_ROLE_MISMATCH,
    REASON_SUPERVISED,
    SupervisionVerdict,
    verify_supervisor_ownership,
)

# Operator-facing process states (non-secret).
PROC_ALIVE = "ALIVE"
PROC_STOPPED = "STOPPED"
PROC_UNKNOWN = "UNKNOWN"
PROC_IDENTITY_MISMATCH = "IDENTITY_MISMATCH"
PROC_ROLE_MISMATCH = "ROLE_MISMATCH"


@dataclass(frozen=True)
class CollectorLivenessReport:
    """Trustworthy process-liveness evidence for status + CollectorStatusSource."""

    process_state: str
    process_alive: bool
    reason_code: str
    owner_pid: int | None = None
    supervised: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "process_state": self.process_state,
            "process_alive": self.process_alive,
            "reason_code": self.reason_code,
            # PID is supervisor process identity for ops — not a broker account id.
            "supervisor_pid_present": self.owner_pid is not None,
            "supervised": self.supervised,
        }


def _map_verdict(verdict: SupervisionVerdict) -> CollectorLivenessReport:
    code = verdict.reason_code
    if verdict.supervised and code == REASON_SUPERVISED:
        return CollectorLivenessReport(
            process_state=PROC_ALIVE,
            process_alive=True,
            reason_code=code,
            owner_pid=verdict.owner_pid,
            supervised=True,
        )
    if code in {REASON_NO_LOCK, REASON_OWNER_NOT_LIVE}:
        return CollectorLivenessReport(
            process_state=PROC_STOPPED,
            process_alive=False,
            reason_code=code,
            owner_pid=verdict.owner_pid,
            supervised=False,
        )
    if code == REASON_OWNER_IDENTITY_MISMATCH:
        return CollectorLivenessReport(
            process_state=PROC_IDENTITY_MISMATCH,
            process_alive=False,
            reason_code=code,
            owner_pid=verdict.owner_pid,
            supervised=False,
        )
    if code == REASON_ROLE_MISMATCH:
        return CollectorLivenessReport(
            process_state=PROC_ROLE_MISMATCH,
            process_alive=False,
            reason_code=code,
            owner_pid=verdict.owner_pid,
            supervised=False,
        )
    # UNINSPECTABLE / UNREADABLE / anything else → UNKNOWN (fail closed).
    if code in {REASON_OWNER_UNINSPECTABLE, REASON_LOCK_UNREADABLE}:
        return CollectorLivenessReport(
            process_state=PROC_UNKNOWN,
            process_alive=False,
            reason_code=code,
            owner_pid=verdict.owner_pid,
            supervised=False,
        )
    return CollectorLivenessReport(
        process_state=PROC_UNKNOWN,
        process_alive=False,
        reason_code=code or "UNKNOWN",
        owner_pid=verdict.owner_pid,
        supervised=False,
    )


class CollectorLivenessProbe:
    """Read-only probe over the collector supervisor lock.

    Inject ``ownership_verifier`` in tests to avoid Windows process inspection.
    """

    def __init__(
        self,
        lock_path: str | Path = DEFAULT_COLLECTOR_LOCK_PATH,
        *,
        ownership_verifier: Callable[..., SupervisionVerdict] | None = None,
        inspector: Any | None = None,
    ) -> None:
        self.lock_path = Path(lock_path)
        self._verifier = ownership_verifier or verify_supervisor_ownership
        self._inspector = inspector

    def report(self) -> CollectorLivenessReport:
        try:
            if self._verifier is verify_supervisor_ownership:
                verdict = self._verifier(self.lock_path, inspector=self._inspector)
            else:
                # Test injectables may accept lock_path only or kwargs.
                try:
                    verdict = self._verifier(self.lock_path, inspector=self._inspector)
                except TypeError:
                    verdict = self._verifier(self.lock_path)
        except Exception:  # noqa: BLE001
            return CollectorLivenessReport(
                process_state=PROC_UNKNOWN,
                process_alive=False,
                reason_code="LIVENESS_PROBE_ERROR",
                supervised=False,
            )
        if not isinstance(verdict, SupervisionVerdict):
            return CollectorLivenessReport(
                process_state=PROC_UNKNOWN,
                process_alive=False,
                reason_code="LIVENESS_INVALID_VERDICT",
                supervised=False,
            )
        return _map_verdict(verdict)

    def process_alive(self) -> bool:
        """Callable suitable for ``CollectorStatusSource(process_alive=...)``."""
        return self.report().process_alive
