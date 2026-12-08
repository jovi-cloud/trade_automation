"""Application services. They call existing components and do not recalculate them."""

from src.application.errors import ApplicationError
from src.application.models import (
    PERSISTENCE_FAILED,
    PERSISTENCE_NOT_ATTEMPTED,
    PERSISTENCE_SAVED,
    DeskApplicationResult,
)
from src.application.service import DailyDeskService

__all__ = [
    "ApplicationError",
    "DailyDeskService",
    "DeskApplicationResult",
    "PERSISTENCE_FAILED",
    "PERSISTENCE_NOT_ATTEMPTED",
    "PERSISTENCE_SAVED",
]
