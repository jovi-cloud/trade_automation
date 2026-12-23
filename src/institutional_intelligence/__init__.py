"""QORVEX M2.6 Unified Institutional Market Intelligence (research only).

Integrates M1-M2.5 research services through read-only adapters into a single
evidence-driven NIFTY assessment. Not connected to execution, risk gates,
TradeDecisionEngine or the UI.
"""

from .adapters import (
    BreadthAdapter,
    DatasetQualityAdapter,
    MacroAdapter,
    PriceRegimeAdapter,
    SectorAdapter,
    VolatilityAdapter,
)
from .assessment import build_assessment
from .evidence import EvidenceBuilder, EvidenceCatalogue, validate_evidence
from .models import (
    ENGINE_VERSION,
    MODE_GENUINE,
    MODE_SYNTHETIC,
    EvidenceItem,
    EvidenceValidationError,
    InstitutionalIntelligenceError,
    UnifiedAssessment,
)
from .service import InstitutionalIntelligenceService

__all__ = [
    "BreadthAdapter",
    "DatasetQualityAdapter",
    "ENGINE_VERSION",
    "EvidenceBuilder",
    "EvidenceCatalogue",
    "EvidenceItem",
    "EvidenceValidationError",
    "InstitutionalIntelligenceError",
    "InstitutionalIntelligenceService",
    "MODE_GENUINE",
    "MODE_SYNTHETIC",
    "MacroAdapter",
    "PriceRegimeAdapter",
    "SectorAdapter",
    "UnifiedAssessment",
    "VolatilityAdapter",
    "build_assessment",
    "validate_evidence",
]
