"""P7 Workstream A: Provider-neutral Key Management abstraction.

Supports secure key retrieval, key IDs & versioning, key rotation, availability
checks, and audit logging without plaintext key exposure or hardcoded secrets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from typing import Protocol

from src.compliance.audit_trail import AuditTrailStore


class KmsError(RuntimeError):
    """Raised when KMS is unconfigured, unavailable, or key retrieval fails."""


@dataclass(frozen=True)
class KeyMetadata:
    key_id: str
    version: str
    algorithm: str = "AES-256-GCM"
    is_test_key: bool = False
    active: bool = True
    created_at: str = ""


class KeyManagementProvider(Protocol):
    """Provider-neutral KMS interface for audit backup encryption/decryption."""

    def is_available(self) -> bool: ...

    def is_production_kms(self) -> bool: ...

    def verify_key_available(self, key_id: str, version: str | None = None) -> bool: ...

    def get_active_key(self, *, correlation_id: str = "kms-active") -> tuple[bytes, KeyMetadata]: ...

    def get_key(
        self, key_id: str, version: str | None = None, *, correlation_id: str = "kms-get"
    ) -> tuple[bytes, KeyMetadata]: ...


class UnconfiguredKmsProvider:
    """Fail-closed placeholder when no external production KMS is configured."""

    def is_available(self) -> bool:
        return False

    def is_production_kms(self) -> bool:
        return False

    def verify_key_available(self, key_id: str, version: str | None = None) -> bool:
        return False

    def get_active_key(self, *, correlation_id: str = "kms-active") -> tuple[bytes, KeyMetadata]:
        raise KmsError("external_kms_not_configured")

    def get_key(
        self, key_id: str, version: str | None = None, *, correlation_id: str = "kms-get"
    ) -> tuple[bytes, KeyMetadata]:
        raise KmsError("external_kms_not_configured")


class LocalTestKeyManager:
    """In-memory isolated test key manager with versioning and rotation.

    Uses freshly generated 256-bit random keys (never hardcoded, never stored
    alongside backups, and explicitly marked is_test_key=True).
    """

    def __init__(
        self,
        *,
        key_id: str = "test-kms-key",
        audit_store: AuditTrailStore | None = None,
    ) -> None:
        if not key_id or not key_id.strip():
            raise KmsError("invalid_key_id")
        self._key_id = key_id.strip()
        self._audit = audit_store
        self._keys: dict[str, tuple[bytes, KeyMetadata]] = {}
        self._active_version: str | None = None
        self._seq = 0
        self.rotate_key(correlation_id="kms-init")

    def is_available(self) -> bool:
        return self._active_version is not None

    def is_production_kms(self) -> bool:
        return False

    def _audit_event(self, *, action: str, version: str, correlation_id: str) -> None:
        if self._audit is not None:
            self._audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="local_test_key_manager",
                actor="SYSTEM",
                correlation_id=correlation_id,
                payload={
                    "control": "KEY_MANAGEMENT",
                    "action": action,
                    "key_id": self._key_id,
                    "key_version": version,
                    "is_test_key": True,
                },
            )

    def rotate_key(self, *, correlation_id: str = "kms-rotate") -> KeyMetadata:
        self._seq += 1
        new_ver = f"v{self._seq}"
        if self._active_version is not None and self._active_version in self._keys:
            old_raw, old_meta = self._keys[self._active_version]
            self._keys[self._active_version] = (
                old_raw,
                KeyMetadata(
                    key_id=old_meta.key_id,
                    version=old_meta.version,
                    algorithm=old_meta.algorithm,
                    is_test_key=True,
                    active=False,
                    created_at=old_meta.created_at,
                ),
            )
        meta = KeyMetadata(
            key_id=self._key_id,
            version=new_ver,
            algorithm="AES-256-GCM",
            is_test_key=True,
            active=True,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._keys[new_ver] = (os.urandom(32), meta)
        self._active_version = new_ver
        self._audit_event(action="ROTATE_TEST_KEY", version=new_ver, correlation_id=correlation_id)
        return meta

    def verify_key_available(self, key_id: str, version: str | None = None) -> bool:
        if key_id != self._key_id:
            return False
        ver = version or self._active_version
        return ver is not None and ver in self._keys

    def get_active_key(self, *, correlation_id: str = "kms-active") -> tuple[bytes, KeyMetadata]:
        if self._active_version is None or self._active_version not in self._keys:
            raise KmsError("active_test_key_unavailable")
        raw, meta = self._keys[self._active_version]
        self._audit_event(action="GET_ACTIVE_TEST_KEY", version=meta.version, correlation_id=correlation_id)
        return raw, meta

    def get_key(
        self, key_id: str, version: str | None = None, *, correlation_id: str = "kms-get"
    ) -> tuple[bytes, KeyMetadata]:
        if key_id != self._key_id:
            raise KmsError(f"unknown_key_id:{key_id}")
        ver = version or self._active_version
        if ver is None or ver not in self._keys:
            raise KmsError(f"unknown_key_version:{key_id}:{ver}")
        raw, meta = self._keys[ver]
        self._audit_event(action="GET_TEST_KEY", version=meta.version, correlation_id=correlation_id)
        return raw, meta
