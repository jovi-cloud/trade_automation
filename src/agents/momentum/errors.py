"""Scanner request errors. Bad market data is reported as warnings, not raised."""


class ScannerError(ValueError):
    """The scan request itself is outside the scanner rules."""
