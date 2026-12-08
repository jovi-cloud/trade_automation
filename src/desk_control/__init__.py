"""Short-lived desk run control. It calls DailyDeskService and then exits."""

from src.desk_control.controller import DeskRunController
from src.desk_control.errors import ProcessInspectionError, RunRequestError, SlotBusy
from src.desk_control.models import (
    DEFAULT_MAX_RUNTIME,
    STATUS_COMPLETED,
    STATUS_INTERRUPTED,
    STATUS_ORCHESTRATION_FAILED,
    STATUS_PERSISTENCE_FAILED,
    STATUS_REFUSED,
    STATUS_RUNNING,
    STATUS_SKIPPED,
    DeskRunOutcome,
    DeskRunRequest,
)

__all__ = [
    "DEFAULT_MAX_RUNTIME",
    "DeskRunController",
    "DeskRunOutcome",
    "DeskRunRequest",
    "ProcessInspectionError",
    "RunRequestError",
    "STATUS_COMPLETED",
    "STATUS_INTERRUPTED",
    "STATUS_ORCHESTRATION_FAILED",
    "STATUS_PERSISTENCE_FAILED",
    "STATUS_REFUSED",
    "STATUS_RUNNING",
    "STATUS_SKIPPED",
    "SlotBusy",
]
