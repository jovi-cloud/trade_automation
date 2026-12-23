"""Hypothesis specification, catalogue statuses and the pre-registration fingerprint (M3.3)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from ..models import HistoricalLabError

HYPOTHESIS_SCHEMA_VERSION = "hypothesis.m33.v1"

STATUS_DISCOVERED = "DISCOVERED"
STATUS_EXPLORATORY = "EXPLORATORY"
STATUS_PROMISING = "PROMISING"
STATUS_VALIDATED = "VALIDATED"
STATUS_REJECTED = "REJECTED"
STATUS_INSUFFICIENT = "INSUFFICIENT_DATA"
STATUS_STALE = "STALE"
# Forward validation only (M3.4): a frozen VALIDATED definition re-confirmed on genuine data after the
# original dataset. Never assigned by the historical engine.
STATUS_FORWARD_CONFIRMED = "FORWARD_CONFIRMED"
CATALOGUE_STATUSES = (STATUS_DISCOVERED, STATUS_EXPLORATORY, STATUS_PROMISING, STATUS_VALIDATED, STATUS_REJECTED,
                      STATUS_INSUFFICIENT, STATUS_STALE, STATUS_FORWARD_CONFIRMED)
# Display/ranking tier order (lower first). Not a score: a fixed ordering of evidence categories.
STATUS_TIER = {STATUS_FORWARD_CONFIRMED: -1, STATUS_VALIDATED: 0, STATUS_PROMISING: 1, STATUS_EXPLORATORY: 2,
               STATUS_INSUFFICIENT: 3, STATUS_REJECTED: 4, STATUS_DISCOVERED: 5, STATUS_STALE: 6}

KIND_EVENT = "EVENT"          # trade-like: decision at a bar close, entry next open, measured exit
KIND_RELATION = "RELATION"    # statistical relation between a causal predictor and a later quantity
KIND_UNTESTABLE = "UNTESTABLE"  # required data is not available; recorded, never evaluated

CLAIM_DIRECTION = "PREDICTIVE_DIRECTION"   # gross directional information (economics reported separately)
CLAIM_RELATION = "PREDICTIVE_RELATION"     # statistical relation (volatility, range, timing)
CLAIM_ECONOMIC = "ECONOMIC_NET"            # trade-like setup: net return after approved costs

ORIGIN_PRESPECIFIED = "PRE_SPECIFIED"
ORIGIN_AUTONOMOUS = "AUTONOMOUS_DISCOVERY"

DOMAINS = {
    "A": "Price-action and behavioural footprints",
    "B": "Volatility structure",
    "C": "Intraday seasonality and session structure",
    "D": "Price memory and reference levels",
    "E": "Candle sequences and market memory",
    "F": "Market regime discovery",
    "G": "Calendar and session effects",
    "H": "Multi-condition interactions",
    "I": "Statistical and mathematical discovery",
    "J": "Strategy and setup discovery",
    # M3.4 workstreams
    "L": "Previous-session levels (PDH / PDL / midpoint)",
    "M": "Level context: opening position, range class, interactions and sequences",
    "V": "Volatility forecasting and expansion / contraction",
    # M3.5 workstreams
    "P": "Post-crossing behaviour at PDH / PDL (breakouts, breakdowns and failures)",
    "Q": "Conditional PDH / PDL crossing scenarios",
    # M3.6 final historical extension
    "R": "Early-session direction: opening windows, first / subsequent candles and opening context",
    "S": "Dynamic directional bias engine, one-reversal policies and model comparisons",
    # M3.7 continuous price-action intelligence
    "T": "Price-action-derived buying / selling pressure components and candle events",
    "U": "Persistent narrative state engine, transitions and baseline comparisons",
}


@dataclass(frozen=True)
class HypothesisSpec:
    hypothesis_id: str
    title: str
    domain: str
    origin: str
    kind: str
    claim: str
    motivation: str
    statement: str
    null_hypothesis: str
    measurement: str
    builder: str
    params: dict[str, Any] = field(default_factory=dict)
    variables: tuple[str, ...] = ()
    data_requirements: tuple[str, ...] = ("NIFTY 50 5-minute OHLC (clean sessions)",)
    sample_requirements: dict[str, int] = field(default_factory=dict)
    sensitivity: tuple[dict[str, Any], ...] = ()
    components: tuple[str, ...] = ()
    prior_expectation: str = ""
    fixed_sign: int | None = None
    expected_sign: int | None = None
    direction_source: str = ""
    discovery: dict[str, Any] = field(default_factory=dict)
    untestable_reason: str = ""

    def validate(self) -> None:
        if self.domain not in DOMAINS:
            raise HistoricalLabError(f"unknown research domain {self.domain!r}")
        if self.kind not in (KIND_EVENT, KIND_RELATION, KIND_UNTESTABLE):
            raise HistoricalLabError(f"unknown hypothesis kind {self.kind!r}")
        if self.claim not in (CLAIM_DIRECTION, CLAIM_RELATION, CLAIM_ECONOMIC):
            raise HistoricalLabError(f"unknown claim {self.claim!r}")
        if self.origin not in (ORIGIN_PRESPECIFIED, ORIGIN_AUTONOMOUS):
            raise HistoricalLabError(f"unknown origin {self.origin!r}")
        if not self.hypothesis_id or not self.statement or not self.null_hypothesis:
            raise HistoricalLabError("hypothesis id, statement and null hypothesis are required")
        if self.fixed_sign not in (None, 1, -1) or self.expected_sign not in (None, 1, -1):
            raise HistoricalLabError("signs must be +1, -1 or None")

    def definition(self) -> dict[str, Any]:
        """Everything that defines the test (results excluded)."""
        d = asdict(self)
        d.pop("discovery")
        d["schema_version"] = HYPOTHESIS_SCHEMA_VERSION
        return d

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(self.definition(), sort_keys=True, default=str).encode()).hexdigest()

    def with_sign(self, sign: int, source: str, discovery: dict[str, Any]) -> "HypothesisSpec":
        return replace(self, expected_sign=sign, direction_source=source, discovery=discovery)

    def describe(self) -> dict[str, Any]:
        return {**asdict(self), "domain_name": DOMAINS[self.domain], "fingerprint": self.fingerprint()}


def registry_fingerprint(specs: list[HypothesisSpec]) -> str:
    return hashlib.sha256("\n".join(sorted(s.fingerprint() for s in specs)).encode()).hexdigest()


__all__ = ["CATALOGUE_STATUSES", "CLAIM_DIRECTION", "CLAIM_ECONOMIC", "CLAIM_RELATION", "DOMAINS",
           "HYPOTHESIS_SCHEMA_VERSION", "HypothesisSpec", "KIND_EVENT", "KIND_RELATION", "KIND_UNTESTABLE",
           "ORIGIN_AUTONOMOUS", "ORIGIN_PRESPECIFIED", "STATUS_DISCOVERED", "STATUS_EXPLORATORY",
           "STATUS_FORWARD_CONFIRMED",
           "STATUS_INSUFFICIENT", "STATUS_PROMISING", "STATUS_REJECTED", "STATUS_STALE", "STATUS_TIER",
           "STATUS_VALIDATED", "registry_fingerprint"]
