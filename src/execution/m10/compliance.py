"""M10A compliance readiness matrix.

Software representation is not a legal opinion. Planned configuration is never
reported as verified configuration.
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
class ComplianceItem:
    control_id: str
    requirement: str
    classification: str
    evidence: str
    current_status: str
    required_action: str
    responsible_party: str
    dependency: str
    owner_authorization_required: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "control_id": self.control_id,
            "requirement": self.requirement,
            "classification": self.classification,
            "evidence": self.evidence,
            "current_status": self.current_status,
            "required_action": self.required_action,
            "responsible_party": self.responsible_party,
            "dependency": self.dependency,
            "owner_authorization_required": self.owner_authorization_required,
        }


def compliance_matrix() -> tuple[ComplianceItem, ...]:
    return (
        ComplianceItem(
            "C_PERSONAL_ACCOUNT",
            "Personal-account-only operation",
            REQUIRES_OWNER_DECISION,
            "single-owner design; no multi-user order path",
            "UNVERIFIED_OWNER_ELIGIBILITY",
            "Owner confirms personal-account-only operation in writing",
            "OWNER",
            "broker account eligibility",
            True,
        ),
        ComplianceItem(
            "C_STATIC_IP",
            "Dedicated static IP for Kite API order placement",
            NOT_CONFIGURED,
            "config/operator/static_ip.json absent; Airtel Wi-Fi DHCP; public egress observed and masked; address not proven static",
            "NOT_CONFIGURED",
            "Owner provisions dedicated static IP and later authorizes broker whitelist submission",
            "OWNER",
            "ISP static IP and Zerodha whitelist",
            True,
        ),
        ComplianceItem(
            "C_STATIC_IP_SECONDARY",
            "Optional secondary static IP",
            NOT_CONFIGURED,
            "secondary slot supported by verifier; none configured",
            "NOT_CONFIGURED",
            "Owner decides whether a secondary IP is required",
            "OWNER",
            "primary static IP",
            True,
        ),
        ComplianceItem(
            "C_OPS_10",
            "Up to 10 OPS: broker-stated registration/algo-ID treatment",
            REQUIRES_BROKER_ACTION,
            "client limiter 5 OPS; OMS tag is not an exchange algo ID; NSE TOPS 10; ticket 638132 artifact not present in the repository",
            "BROKER_CLARIFICATION_PENDING",
            "Obtain written Zerodha algo-ID/tag treatment; do not invent algo_id",
            "BROKER",
            "Zerodha written response",
            True,
        ),
        ComplianceItem(
            "C_OPS_ABOVE_10",
            "Above 10 OPS: applicable exchange registration and approval",
            REQUIRES_OWNER_DECISION,
            "OMS/rate controller refuse operation above configured ceilings",
            "NOT_REQUESTED",
            "Owner decides whether any rate above 10 OPS will ever be sought",
            "OWNER",
            "exchange registration",
            True,
        ),
        ComplianceItem(
            "C_ORDER_TAG",
            "Applicable exchange order tagging",
            IMPLEMENTED,
            "src/execution/oms/model.py 20-character broker tag; algo_id not fabricated",
            "SOFTWARE_IMPLEMENTED_NOT_BROKER_CONFIRMED",
            "Broker confirmation of tag/algo_id fields remains outstanding",
            "ENGINEERING",
            "broker written confirmation",
            True,
        ),
        ComplianceItem(
            "C_FREQUENCY",
            "Broker-compatible order-frequency limits",
            IMPLEMENTED,
            "src/compliance/rate_control.py 5 OPS / 10 exchange ceiling / 400 per min / 5000 per day",
            "SOFTWARE_IMPLEMENTED",
            "Keep ceilings; do not raise without owner and broker confirmation",
            "ENGINEERING",
            "broker rate-limit confirmation",
            False,
        ),
        ComplianceItem(
            "C_MARKET_IOC",
            "Market and IOC restrictions applicable to algo trading",
            REQUIRES_OWNER_DECISION,
            "M9/M10 intent path permits LIMIT and SL DAY only",
            "RESTRICTED_IN_SOFTWARE",
            "Owner confirms MARKET/SL-M/IOC remain prohibited for this desk",
            "OWNER",
            "exchange/broker algo order-type rules",
            True,
        ),
        ComplianceItem(
            "C_UNDERTAKINGS",
            "Required broker undertakings or declarations",
            REQUIRES_BROKER_ACTION,
            "no owner-authorized undertaking submitted; ticket 638132 artifact not present in the repository",
            "NOT_SUBMITTED",
            "Owner separately authorizes any broker declaration; none submitted in M10",
            "OWNER",
            "broker compliance process",
            True,
        ),
        ComplianceItem(
            "C_RECORDKEEPING",
            "Relevant operational recordkeeping",
            IMPLEMENTED,
            "OMS hash-chained events, compliance audit trail, M9 lifecycle audit",
            "SOFTWARE_IMPLEMENTED",
            "Preserve audit persistence; no production DB migration in M10",
            "ENGINEERING",
            "audit store availability",
            False,
        ),
        ComplianceItem(
            "C_DAILY_LOGOUT",
            "Daily logout and fresh authentication",
            REQUIRES_OWNER_DECISION,
            "documented Kite login path; session expiry fails closed",
            "OPERATOR_PROCEDURE",
            "Owner confirms daily logout/login operating procedure",
            "OWNER",
            "valid Kite session",
            True,
        ),
        ComplianceItem(
            "C_SESSION",
            "Documented Kite authentication/session handling",
            IMPLEMENTED,
            "read-only session verification; LIVE_BROKER_AUTH_ENABLED remains False",
            "READ_ONLY_PATH_IMPLEMENTED",
            "Keep execution authentication disabled",
            "ENGINEERING",
            "read-only account gate",
            False,
        ),
        ComplianceItem(
            "C_BROKER_RMS",
            "Broker-side risk controls",
            REQUIRES_EXTERNAL_VERIFICATION,
            "Zerodha RMS remains authoritative; client checks do not replace it",
            "UNVERIFIED",
            "External verification of broker exposure, loss, quantity and instrument controls",
            "BROKER",
            "broker RMS confirmation",
            True,
        ),
        ComplianceItem(
            "C_INTERNAL_RISK",
            "Internal deterministic risk controls",
            IMPLEMENTED,
            "approved risk profile and ExecutionSafetyGate",
            "SOFTWARE_IMPLEMENTED",
            "Do not change approved risk values",
            "ENGINEERING",
            "approved risk profile hash",
            False,
        ),
        ComplianceItem(
            "C_ESTOP",
            "Emergency live-stop",
            IMPLEMENTED,
            "tier-1 admission block implemented; live cancel-all remains disabled",
            "LOCAL_BLOCK_IMPLEMENTED",
            "Live broker cancellation remains separately unauthorized",
            "ENGINEERING",
            "future authorized execution mode",
            True,
        ),
    )


def compliance_ready() -> bool:
    return False


def matrix_payload() -> dict[str, Any]:
    rows = [item.to_dict() for item in compliance_matrix()]
    return {
        "compliance_ready": False,
        "legal_opinion": False,
        "controls": rows,
        "classifications": sorted({item.classification for item in compliance_matrix()}),
        "owner_authorization_open_items": [
            item.control_id for item in compliance_matrix() if item.owner_authorization_required
        ],
    }
