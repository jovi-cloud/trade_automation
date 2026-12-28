"""Indian retail-algo compliance readiness matrix for M9.

Software checks are not a legal opinion and do not declare regulatory
compliance. Classifications follow the owner assignment vocabulary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

IMPLEMENTED = "IMPLEMENTED"
VERIFIED = "VERIFIED"
NOT_CONFIGURED = "NOT_CONFIGURED"
REQUIRES_BROKER_ACTION = "REQUIRES_BROKER_ACTION"
REQUIRES_OWNER_DECISION = "REQUIRES_OWNER_DECISION"
REQUIRES_EXTERNAL_VERIFICATION = "REQUIRES_EXTERNAL_VERIFICATION"


@dataclass(frozen=True)
class ComplianceControl:
    control_id: str
    requirement: str
    classification: str
    evidence: str
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "control_id": self.control_id,
            "requirement": self.requirement,
            "classification": self.classification,
            "evidence": self.evidence,
            "notes": self.notes,
        }


def compliance_matrix() -> tuple[ComplianceControl, ...]:
    return (
        ComplianceControl(
            "C_PERSONAL_ACCOUNT",
            "Personal-account-only operation",
            REQUIRES_OWNER_DECISION,
            "single-owner design; no multi-user order path",
            "Eligibility remains an owner/legal judgement.",
        ),
        ComplianceControl(
            "C_STATIC_IP",
            "Dedicated static IP for Kite API order placement",
            NOT_CONFIGURED,
            "src/compliance/egress_ip.py exists and fails closed",
            "Owner static IP is not provisioned.",
        ),
        ComplianceControl(
            "C_OPS_10",
            "Up to 10 OPS: broker-stated registration/algo-ID treatment",
            REQUIRES_BROKER_ACTION,
            "client limiter 5 OPS; OMS 20-character tag is not an exchange algo ID",
            "The 10 OPS threshold is not permission to bypass other requirements.",
        ),
        ComplianceControl(
            "C_OPS_ABOVE_10",
            "Above 10 OPS: applicable exchange registration and approval",
            REQUIRES_OWNER_DECISION,
            "OMS/rate controller refuse operation above configured ceilings",
            "QORVEX does not raise limits.",
        ),
        ComplianceControl(
            "C_DAILY_LOGOUT",
            "Daily logout and fresh authentication",
            REQUIRES_OWNER_DECISION,
            "documented Kite login path; session expiry fails closed",
            "Daily manual login remains an operator procedure.",
        ),
        ComplianceControl(
            "C_SESSION",
            "Documented Kite authentication/session handling",
            IMPLEMENTED,
            "src/integrations/kite and read-only session verification",
            "LIVE_BROKER_AUTH_ENABLED remains False for desktop login.",
        ),
        ComplianceControl(
            "C_ORDER_TAG",
            "Applicable exchange order tagging",
            IMPLEMENTED,
            "src/execution/oms/model.py broker_tag_for 20-character tag",
            "Tag is not a fabricated exchange algo_id.",
        ),
        ComplianceControl(
            "C_FREQUENCY",
            "Broker-compatible order-frequency limits",
            IMPLEMENTED,
            "src/compliance/rate_control.py 5 OPS / 10 exchange ceiling / 400 per min / 5000 per day",
        ),
        ComplianceControl(
            "C_MARKET_IOC",
            "Market and IOC restrictions applicable to algo trading",
            REQUIRES_OWNER_DECISION,
            "M9 intent path permits LIMIT and SL DAY only",
            "MARKET, SL-M and IOC remain refused on the M9 path.",
        ),
        ComplianceControl(
            "C_BROKER_RMS",
            "Broker-side risk controls",
            REQUIRES_EXTERNAL_VERIFICATION,
            "Zerodha RMS remains authoritative",
            "Client checks do not replace broker RMS.",
        ),
        ComplianceControl(
            "C_INTERNAL_RISK",
            "Internal deterministic risk controls",
            IMPLEMENTED,
            "approved risk profile and ExecutionSafetyGate",
        ),
        ComplianceControl(
            "C_AUDIT",
            "Auditable order/execution records",
            IMPLEMENTED,
            "OMS hash-chained events and M9 lifecycle audit",
        ),
        ComplianceControl(
            "C_ESTOP",
            "Emergency live-stop",
            IMPLEMENTED,
            "tier-1 admission block implemented; live cancel-all remains disabled",
            "A local flag is not proof of broker-side cancellation.",
        ),
    )


def compliance_ready() -> bool:
    """Software representation is never treated as overall compliance readiness."""
    return False


def matrix_payload() -> dict[str, Any]:
    rows = [c.to_dict() for c in compliance_matrix()]
    return {
        "compliance_ready": False,
        "legal_opinion": False,
        "controls": rows,
        "classifications": sorted({c.classification for c in compliance_matrix()}),
    }
