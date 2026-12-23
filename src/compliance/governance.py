"""Version-controlled AI and strategy governance registry (Task 09B).

Enforces explicit deployment lifecycle:
    DRAFT -> VALIDATING -> VALIDATED -> APPROVED -> DEPLOYED -> RETIRED

Strict approval boundaries:
- AI / model actors cannot approve their own release.
- Unapproved or failed-validation versions cannot be deployed or qualify for
  future live execution.
- Strategy changes never modify owner-approved risk settings.
- Model output never creates broker order authorisations.
- Rollback restores a previously approved version without deleting history.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Mapping, Sequence
import uuid

from src.compliance.audit_trail import AuditTrailStore, canonical_json, sha256_hex

DEPLOYMENT_STATES = frozenset(
    {"DRAFT", "VALIDATING", "VALIDATED", "APPROVED", "DEPLOYED", "RETIRED"}
)
VALIDATION_STATES = frozenset({"PENDING", "PASSED", "FAILED"})
_DISALLOWED_APPROVAL_ACTOR_TYPES = frozenset({"AI", "AI_SYSTEM", "LLM", "MODEL", "AGENT", "AUTO"})
_ALLOWED_HUMAN_ACTOR_TYPES = frozenset({"HUMAN_OWNER", "OPERATOR"})

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS strategy_governance_versions (
        version_id TEXT PRIMARY KEY,
        strategy_id TEXT NOT NULL,
        strategy_version TEXT NOT NULL,
        ai_provider TEXT,
        model_id TEXT,
        prompt_or_policy_version TEXT,
        config_fingerprint TEXT NOT NULL,
        code_release_id TEXT NOT NULL,
        validation_status TEXT NOT NULL,
        validation_evidence_json TEXT NOT NULL,
        approval_actor TEXT,
        approval_actor_type TEXT,
        approved_at TEXT,
        deployment_status TEXT NOT NULL,
        rollback_from_version_id TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (strategy_id, strategy_version)
    )
    """,
)


class GovernanceError(RuntimeError):
    """Raised when an AI/strategy governance rule or transition is violated."""


def compute_config_fingerprint(config: Mapping[str, Any]) -> str:
    return sha256_hex(canonical_json(dict(config)))


@dataclass(frozen=True)
class StrategyVersionRecord:
    version_id: str
    strategy_id: str
    strategy_version: str
    ai_provider: str | None
    model_id: str | None
    prompt_or_policy_version: str | None
    config_fingerprint: str
    code_release_id: str
    validation_status: str
    validation_evidence_refs: tuple[str, ...]
    approval_actor: str | None
    approval_actor_type: str | None
    approved_at: str | None
    deployment_status: str
    rollback_from_version_id: str | None
    created_at: str
    updated_at: str


class StrategyGovernanceRegistry:
    """Persistent version registry and approval gate for strategies and AI models."""

    def __init__(
        self,
        db_path: Path,
        *,
        audit_store: AuditTrailStore | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._audit = audit_store
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            for stmt in _SCHEMA:
                conn.execute(stmt)

    @staticmethod
    def _row_to_record(r: sqlite3.Row) -> StrategyVersionRecord:
        return StrategyVersionRecord(
            version_id=str(r["version_id"]),
            strategy_id=str(r["strategy_id"]),
            strategy_version=str(r["strategy_version"]),
            ai_provider=r["ai_provider"],
            model_id=r["model_id"],
            prompt_or_policy_version=r["prompt_or_policy_version"],
            config_fingerprint=str(r["config_fingerprint"]),
            code_release_id=str(r["code_release_id"]),
            validation_status=str(r["validation_status"]),
            validation_evidence_refs=tuple(json.loads(str(r["validation_evidence_json"]))),
            approval_actor=r["approval_actor"],
            approval_actor_type=r["approval_actor_type"],
            approved_at=r["approved_at"],
            deployment_status=str(r["deployment_status"]),
            rollback_from_version_id=r["rollback_from_version_id"],
            created_at=str(r["created_at"]),
            updated_at=str(r["updated_at"]),
        )

    def _record_audit(
        self,
        *,
        event_type: str,
        actor: str,
        correlation_id: str,
        payload: Mapping[str, Any],
    ) -> None:
        if self._audit is not None:
            self._audit.append_event(
                event_type=event_type,
                source="strategy_governance_registry",
                actor=actor,
                correlation_id=correlation_id,
                payload=payload,
            )

    def get_version(self, version_id: str) -> StrategyVersionRecord:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM strategy_governance_versions WHERE version_id = ?",
                (version_id,),
            ).fetchone()
        if row is None:
            raise GovernanceError(f"version_not_found:{version_id}")
        return self._row_to_record(row)

    def list_versions(self, *, strategy_id: str | None = None) -> list[StrategyVersionRecord]:
        q = "SELECT * FROM strategy_governance_versions"
        params: list[Any] = []
        if strategy_id is not None:
            q += " WHERE strategy_id = ?"
            params.append(strategy_id)
        q += " ORDER BY created_at ASC"
        with closing(self._connect()) as conn:
            rows = conn.execute(q, tuple(params)).fetchall()
        return [self._row_to_record(r) for r in rows]

    def register_version(
        self,
        *,
        strategy_id: str,
        strategy_version: str,
        strategy_config: Mapping[str, Any],
        code_release_id: str,
        actor: str,
        ai_provider: str | None = None,
        model_id: str | None = None,
        prompt_or_policy_version: str | None = None,
    ) -> StrategyVersionRecord:
        if not strategy_id.strip() or not strategy_version.strip() or not code_release_id.strip():
            raise GovernanceError("strategy_id, strategy_version, and code_release_id are required")
        now_iso = datetime.now(timezone.utc).isoformat()
        vid = f"ver-{uuid.uuid4().hex[:12]}"
        fp = compute_config_fingerprint(strategy_config)
        with closing(self._connect()) as conn, conn:
            try:
                conn.execute(
                    """
                    INSERT INTO strategy_governance_versions (
                        version_id, strategy_id, strategy_version, ai_provider, model_id,
                        prompt_or_policy_version, config_fingerprint, code_release_id,
                        validation_status, validation_evidence_json, approval_actor,
                        approval_actor_type, approved_at, deployment_status,
                        rollback_from_version_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', '[]', NULL, NULL, NULL, 'DRAFT', NULL, ?, ?)
                    """,
                    (
                        vid,
                        strategy_id.strip(),
                        strategy_version.strip(),
                        ai_provider,
                        model_id,
                        prompt_or_policy_version,
                        fp,
                        code_release_id.strip(),
                        now_iso,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise GovernanceError(f"duplicate_strategy_version:{strategy_id}:{strategy_version}") from exc

        rec = self.get_version(vid)
        self._record_audit(
            event_type="STRATEGY_MODEL_VERSION_CHANGE",
            actor=actor,
            correlation_id=vid,
            payload={
                "action": "REGISTER_DRAFT",
                "strategy_id": rec.strategy_id,
                "strategy_version": rec.strategy_version,
                "config_fingerprint": rec.config_fingerprint,
                "code_release_id": rec.code_release_id,
                "ai_provider": rec.ai_provider,
                "model_id": rec.model_id,
            },
        )
        return rec

    def start_validation(self, version_id: str, *, actor: str) -> StrategyVersionRecord:
        rec = self.get_version(version_id)
        if rec.deployment_status != "DRAFT":
            raise GovernanceError(f"start_validation_requires_DRAFT:current={rec.deployment_status}")
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE strategy_governance_versions
                SET deployment_status = 'VALIDATING', validation_status = 'PENDING', updated_at = ?
                WHERE version_id = ?
                """,
                (now_iso, version_id),
            )
        self._record_audit(
            event_type="DEPLOYMENT_LIFECYCLE",
            actor=actor,
            correlation_id=version_id,
            payload={"from": "DRAFT", "to": "VALIDATING"},
        )
        return self.get_version(version_id)

    def record_validation_result(
        self,
        version_id: str,
        *,
        passed: bool,
        evidence_refs: Sequence[str],
        actor: str,
    ) -> StrategyVersionRecord:
        rec = self.get_version(version_id)
        if rec.deployment_status != "VALIDATING":
            raise GovernanceError(f"record_validation_requires_VALIDATING:current={rec.deployment_status}")
        if passed and not evidence_refs:
            raise GovernanceError("validation_evidence_refs_required_when_passed")
        now_iso = datetime.now(timezone.utc).isoformat()
        v_status = "PASSED" if passed else "FAILED"
        d_status = "VALIDATED" if passed else "DRAFT"
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE strategy_governance_versions
                SET validation_status = ?, validation_evidence_json = ?, deployment_status = ?, updated_at = ?
                WHERE version_id = ?
                """,
                (v_status, canonical_json(list(evidence_refs)), d_status, now_iso, version_id),
            )
        self._record_audit(
            event_type="DEPLOYMENT_LIFECYCLE",
            actor=actor,
            correlation_id=version_id,
            payload={"validation_status": v_status, "to": d_status, "evidence_refs": list(evidence_refs)},
        )
        return self.get_version(version_id)

    def approve_version(
        self,
        version_id: str,
        *,
        actor: str,
        actor_type: str,
    ) -> StrategyVersionRecord:
        norm_type = actor_type.strip().upper()
        if norm_type in _DISALLOWED_APPROVAL_ACTOR_TYPES or norm_type not in _ALLOWED_HUMAN_ACTOR_TYPES:
            raise GovernanceError(f"ai_or_non_human_cannot_approve_release:{actor_type}")
        rec = self.get_version(version_id)
        if rec.model_id and actor.strip().lower() == rec.model_id.strip().lower():
            raise GovernanceError("ai_cannot_approve_its_own_model_release")
        if rec.deployment_status != "VALIDATED" or rec.validation_status != "PASSED":
            raise GovernanceError(
                f"approval_requires_VALIDATED_and_PASSED:status={rec.deployment_status}:val={rec.validation_status}"
            )
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE strategy_governance_versions
                SET approval_actor = ?, approval_actor_type = ?, approved_at = ?,
                    deployment_status = 'APPROVED', updated_at = ?
                WHERE version_id = ?
                """,
                (actor.strip(), norm_type, now_iso, now_iso, version_id),
            )
        self._record_audit(
            event_type="OPERATOR_APPROVAL",
            actor=actor.strip(),
            correlation_id=version_id,
            payload={"action": "APPROVE_STRATEGY_VERSION", "actor_type": norm_type, "approved_at": now_iso},
        )
        return self.get_version(version_id)

    def deploy_version(self, version_id: str, *, actor: str) -> StrategyVersionRecord:
        rec = self.get_version(version_id)
        if rec.deployment_status != "APPROVED" or rec.validation_status != "PASSED":
            raise GovernanceError(
                f"cannot_deploy_unapproved_version:status={rec.deployment_status}:val={rec.validation_status}"
            )
        if not rec.approval_actor or (rec.approval_actor_type or "") not in _ALLOWED_HUMAN_ACTOR_TYPES:
            raise GovernanceError("human_approval_required_before_deploy")
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE strategy_governance_versions
                SET deployment_status = 'RETIRED', updated_at = ?
                WHERE strategy_id = ? AND deployment_status = 'DEPLOYED' AND version_id != ?
                """,
                (now_iso, rec.strategy_id, version_id),
            )
            conn.execute(
                """
                UPDATE strategy_governance_versions
                SET deployment_status = 'DEPLOYED', updated_at = ?
                WHERE version_id = ?
                """,
                (now_iso, version_id),
            )
        self._record_audit(
            event_type="DEPLOYMENT_LIFECYCLE",
            actor=actor,
            correlation_id=version_id,
            payload={"action": "DEPLOY", "strategy_id": rec.strategy_id, "strategy_version": rec.strategy_version},
        )
        return self.get_version(version_id)

    def rollback_to_version(
        self,
        target_version_id: str,
        *,
        actor: str,
        actor_type: str,
    ) -> StrategyVersionRecord:
        norm_type = actor_type.strip().upper()
        if norm_type not in _ALLOWED_HUMAN_ACTOR_TYPES:
            raise GovernanceError(f"human_actor_required_for_rollback:{actor_type}")
        target = self.get_version(target_version_id)
        if target.validation_status != "PASSED" or not target.approval_actor:
            raise GovernanceError("rollback_target_must_be_previously_validated_and_approved")
        if target.deployment_status not in ("APPROVED", "RETIRED"):
            raise GovernanceError(f"rollback_target_invalid_state:{target.deployment_status}")

        now_iso = datetime.now(timezone.utc).isoformat()
        previous_deployed_id: str | None = None
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                SELECT version_id FROM strategy_governance_versions
                WHERE strategy_id = ? AND deployment_status = 'DEPLOYED'
                LIMIT 1
                """,
                (target.strategy_id,),
            ).fetchone()
            if cur is not None:
                previous_deployed_id = str(cur["version_id"])
                conn.execute(
                    """
                    UPDATE strategy_governance_versions
                    SET deployment_status = 'RETIRED', updated_at = ?
                    WHERE version_id = ?
                    """,
                    (now_iso, previous_deployed_id),
                )
            conn.execute(
                """
                UPDATE strategy_governance_versions
                SET deployment_status = 'DEPLOYED', rollback_from_version_id = ?, updated_at = ?
                WHERE version_id = ?
                """,
                (previous_deployed_id, now_iso, target_version_id),
            )
        self._record_audit(
            event_type="DEPLOYMENT_LIFECYCLE",
            actor=actor.strip(),
            correlation_id=target_version_id,
            payload={
                "action": "ROLLBACK",
                "restored_version_id": target_version_id,
                "retired_version_id": previous_deployed_id,
            },
        )
        return self.get_version(target_version_id)

    def assert_live_eligible(self, version_id: str) -> StrategyVersionRecord:
        rec = self.get_version(version_id)
        if rec.deployment_status != "DEPLOYED" or rec.validation_status != "PASSED":
            raise GovernanceError(f"version_not_live_eligible:{version_id}:{rec.deployment_status}")
        if not rec.approval_actor or (rec.approval_actor_type or "") not in _ALLOWED_HUMAN_ACTOR_TYPES:
            raise GovernanceError(f"version_missing_human_approval:{version_id}")
        return rec
