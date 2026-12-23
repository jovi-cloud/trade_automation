"""Evidence / validation data-source classifications (R1.7).

Every readiness check and session evidence record must declare exactly one source.
Do not mix classifications in a single report or evidence stream.
"""

from __future__ import annotations

# Data sources — mutually exclusive labels.
SOURCE_MOCK = "MOCK"
SOURCE_HISTORICAL = "HISTORICAL"
SOURCE_SYNTHETIC = "SYNTHETIC"
SOURCE_LIVE_MARKET_DATA = "LIVE_MARKET_DATA"
SOURCE_LIVE_BROKER_READ = "LIVE_BROKER_READ"

ALL_SOURCES: frozenset[str] = frozenset(
    {
        SOURCE_MOCK,
        SOURCE_HISTORICAL,
        SOURCE_SYNTHETIC,
        SOURCE_LIVE_MARKET_DATA,
        SOURCE_LIVE_BROKER_READ,
    }
)

# Readiness / harness result classifications.
RESULT_PASS = "PASS"
RESULT_BLOCKED = "BLOCKED"
RESULT_UNKNOWN = "UNKNOWN"
RESULT_NOT_TESTED = "NOT_TESTED"

ALL_RESULTS: frozenset[str] = frozenset(
    {
        RESULT_PASS,
        RESULT_BLOCKED,
        RESULT_UNKNOWN,
        RESULT_NOT_TESTED,
    }
)

# Live sources require explicit operator approval before use.
LIVE_SOURCES: frozenset[str] = frozenset(
    {SOURCE_LIVE_MARKET_DATA, SOURCE_LIVE_BROKER_READ}
)


def require_source(data_source: str) -> str:
    text = str(data_source or "").strip().upper()
    if text not in ALL_SOURCES:
        raise ValueError(f"invalid_data_source:{data_source}")
    return text


def require_result(result: str) -> str:
    text = str(result or "").strip().upper()
    if text not in ALL_RESULTS:
        raise ValueError(f"invalid_result:{result}")
    return text


def is_live_source(data_source: str) -> bool:
    return require_source(data_source) in LIVE_SOURCES
