"""Live integration of historical evidence behind an owner-controlled gate (default DISABLED).

Flow: live bars -> NIFTY intelligence -> engine decision (setup) -> setup descriptor -> read-only
evidence lookup with compatibility checks -> HistoricalEvidence handed to the existing F1
qualification gate, which runs after the strategy engine and alongside risk and settlement checks.

Gate modes (config/operator/historical_evidence_gate.json; absent or malformed = DISABLED):
  DISABLED  evidence is not consulted; qualification reports it as not consulted.
  SHADOW    evidence is looked up and displayed; qualification does not require it.
  ENFORCE   qualification additionally requires VALIDATED evidence. This can only hold a QUALIFIED
            decision at WAIT; it can never create, upgrade or alter a decision.

The engine decision object is never modified, settlement (F1) and feed-health (M2) checks are not
touched, and nothing here can reach execution.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from src.historical_intelligence.definitions import (
    RegimeDefinition,
    TimeOfDayDefinition,
    classify_regime,
    segment_for,
)
from src.historical_intelligence.evidence_store import DEFAULT_EVIDENCE_DB_RELATIVE
from src.historical_intelligence.patterns import ENGINE_SETUP_DIRECTIONS, ENGINE_SETUP_PATTERN_ID
from src.historical_intelligence.provider import (
    LOOKUP_ERROR,
    EvidenceLookup,
    HistoricalEvidenceProvider,
    SetupDescriptor,
)
from src.settlement.qualification import HistoricalEvidence

LOG = logging.getLogger("qorvex.historical_evidence")
IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_PATH = REPO_ROOT / "config" / "operator" / "historical_evidence_gate.json"
EVIDENCE_DB_PATH = REPO_ROOT / DEFAULT_EVIDENCE_DB_RELATIVE

GATE_DISABLED = "DISABLED"
GATE_SHADOW = "SHADOW"
GATE_ENFORCE = "ENFORCE"
_MODES = (GATE_DISABLED, GATE_SHADOW, GATE_ENFORCE)

LIVE_INSTRUMENT = "NIFTY 50"
LIVE_TIMEFRAME = "5m"


@dataclass(frozen=True)
class EvidenceGate:
    mode: str
    detail: str
    source: str


def read_gate(path: Path | None = None) -> EvidenceGate:
    """Owner gate. Anything other than an explicit, owner-approved SHADOW/ENFORCE is DISABLED."""
    p = path or GATE_PATH
    if not p.is_file():
        return EvidenceGate(GATE_DISABLED, "gate file absent (default DISABLED)", p.name)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return EvidenceGate(GATE_DISABLED, f"gate file unreadable ({type(exc).__name__}); fail-safe DISABLED", p.name)
    mode = str(data.get("mode", "")).upper() if isinstance(data, dict) else ""
    if mode not in _MODES:
        return EvidenceGate(GATE_DISABLED, f"unknown gate mode {mode!r}; fail-safe DISABLED", p.name)
    if mode != GATE_DISABLED and data.get("owner_approved") is not True:
        return EvidenceGate(GATE_DISABLED, f"{mode} requested without owner_approved=true; DISABLED", p.name)
    return EvidenceGate(mode, f"{mode} (owner-approved)" if mode != GATE_DISABLED else "DISABLED by owner", p.name)


def _ts(raw: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return None
    return dt.astimezone(IST) if dt.tzinfo is not None else None


def descriptor_from_engine(decision: Any, intel: Any, *, regime: RegimeDefinition = RegimeDefinition(),
                           tod: TimeOfDayDefinition = TimeOfDayDefinition()) -> SetupDescriptor | None:
    """Structured description of the engine's current setup; None when the setup is not directional."""
    setup = str(getattr(decision, "setup_classification", "") or "")
    direction = ENGINE_SETUP_DIRECTIONS.get(setup)
    if direction is None:
        return None
    snap = classify_regime(
        quality=str(getattr(intel, "quality", "UNAVAILABLE") if intel is not None else "UNAVAILABLE"),
        trend=getattr(intel, "trend", "UNAVAILABLE"), momentum=getattr(intel, "momentum", "UNAVAILABLE"),
        bias=getattr(intel, "bias", "NONE"), strength=getattr(intel, "strength", None),
        volatility_pct=getattr(intel, "volatility_pct", None), last_close=getattr(intel, "last_close", None),
        support=getattr(intel, "support", None), resistance=getattr(intel, "resistance", None),
        freshness=getattr(intel, "freshness_5m", None) if intel is not None else "UNAVAILABLE", definition=regime)
    anchor = _ts(getattr(decision, "candle_timestamp_5m", None))
    return SetupDescriptor(
        instrument=LIVE_INSTRUMENT, timeframe=LIVE_TIMEFRAME, pattern_id=ENGINE_SETUP_PATTERN_ID,
        direction=direction, regime=snap, tod_segment=segment_for(anchor, tod), as_of=anchor,
        strategy_id=str(getattr(decision, "strategy_id", "nifty_index_decision_v1")),
        characteristics=(("setup_classification", setup),
                         ("engine_decision", str(getattr(decision, "final_decision", ""))),
                         ("engine_regime", str(getattr(decision, "regime", "")))),
    )


_PROVIDER: HistoricalEvidenceProvider | None = None
_PROVIDER_LOCK = threading.Lock()


def default_provider() -> HistoricalEvidenceProvider:
    global _PROVIDER
    with _PROVIDER_LOCK:
        if _PROVIDER is None:
            _PROVIDER = HistoricalEvidenceProvider(EVIDENCE_DB_PATH)
        return _PROVIDER


def _context(gate: EvidenceGate, lookup: EvidenceLookup | None, *, status: str | None = None,
             detail: str = "") -> dict[str, Any]:
    if lookup is None:
        return {"gate": gate.mode, "gate_detail": gate.detail, "status": status or "UNAVAILABLE",
                "label": "UNAVAILABLE", "summary": detail, "influences_qualification": False, "evidence": []}
    return {**lookup.to_payload(), "gate": gate.mode, "gate_detail": gate.detail,
            "influences_qualification": gate.mode == GATE_ENFORCE}


def historical_evidence_for(decision: Any, intel: Any, *, gate: EvidenceGate | None = None,
                            provider: HistoricalEvidenceProvider | None = None) -> HistoricalEvidence:
    """HistoricalEvidence for the F1 qualification gate. Never raises."""
    gate = gate or read_gate()
    if gate.mode == GATE_DISABLED:
        detail = "historical evidence not consulted (owner gate DISABLED)"
        return HistoricalEvidence(required=False, validated=None, detail=detail,
                                  context=_context(gate, None, status="NOT_CONSULTED", detail=detail))
    try:
        setup = descriptor_from_engine(decision, intel)
        lookup = (provider or default_provider()).lookup(setup)
    except Exception as exc:  # noqa: BLE001 - explicit failure; ENFORCE fails closed
        LOG.warning("historical evidence integration failed: %s", type(exc).__name__)
        detail = f"historical evidence integration failed ({type(exc).__name__})"
        return HistoricalEvidence(required=gate.mode == GATE_ENFORCE, validated=False, detail=detail,
                                  context=_context(gate, None, status=LOOKUP_ERROR, detail=detail))
    required = gate.mode == GATE_ENFORCE
    if setup is None:
        # No directional setup: nothing for evidence to support, so it is never required.
        required = False
    detail = f"[{gate.mode}] {lookup.summary()}"
    return HistoricalEvidence(required=required, validated=lookup.validated, detail=detail,
                              context=_context(gate, lookup))


__all__ = ["EVIDENCE_DB_PATH", "EvidenceGate", "GATE_DISABLED", "GATE_ENFORCE", "GATE_PATH", "GATE_SHADOW",
           "default_provider", "descriptor_from_engine", "historical_evidence_for", "read_gate"]
