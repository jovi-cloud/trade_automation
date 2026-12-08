"""Results of one desk run or one persistence retry.

These records do not add market calculations. The report, when present,
is the object the orchestrator or the caller supplied.
"""

from dataclasses import dataclass
from uuid import UUID

from src.orchestration.models import DeskReport

PERSISTENCE_SAVED = "SAVED"
PERSISTENCE_FAILED = "FAILED"
PERSISTENCE_NOT_ATTEMPTED = "NOT_ATTEMPTED"


@dataclass(frozen=True)
class DeskApplicationResult:
    """Outcome of run or retry_save.

    report is None only when orchestration failed before a report existed.
    report_id is None when nothing was stored. persistence_error is the
    original exception text when save failed.
    """

    report: DeskReport | None
    idempotency_key: UUID
    report_id: int | None
    persistence_status: str
    orchestration_error: str | None = None
    persistence_error: str | None = None
