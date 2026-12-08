"""Failures of one desk command. These are not market-data errors."""


class RunRequestError(ValueError):
    """The command is not a valid manual or scheduled request."""


class SlotBusy(RuntimeError):
    """Another desk job already holds the single running slot."""


class ProcessInspectionError(RuntimeError):
    """The current process identity could not be read."""
