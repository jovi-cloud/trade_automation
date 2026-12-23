"""P7 Workstream B & C: Provider-neutral off-host encrypted backup target & DR restore.

Provides an isolated local test target implementing OffHostBackupTarget with
AES-256-GCM encryption, versioned non-overwriting uploads, retry handling,
five-year retention metadata (without falsely claiming storage-side WORM), and
safe staged restore verification.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import uuid

from src.compliance.audit_trail import (
    Aes256GcmBackupEncryptor,
    AuditBackupError,
    AuditIntegrityReport,
    AuditRetentionPolicy,
    AuditTrailStore,
    OffHostEncryptionPolicy,
    canonical_json,
)
from src.compliance.kms import KeyManagementProvider


@dataclass(frozen=True)
class OffHostUploadRecord:
    backup_version_id: str
    created_at: str
    key_id: str
    key_version: str
    retention_days: int
    worm_enforced: bool
    storage_mode: str
    bundle_path: str
    metadata_path: str
    backup_sha256: str
    ciphertext_sha256: str


class LocalIsolatedOffHostTarget:
    """Isolated local test off-host target (not a production WORM store)."""

    def __init__(
        self,
        storage_dir: Path,
        *,
        kms: KeyManagementProvider,
        retention_policy: AuditRetentionPolicy | None = None,
        audit_store: AuditTrailStore | None = None,
        available: bool = True,
        max_retries: int = 2,
        fail_first_n_attempts: int = 0,
    ) -> None:
        self._root = Path(storage_dir)
        self._kms = kms
        self._retention = retention_policy or AuditRetentionPolicy()
        self._audit = audit_store
        self.available = available
        self._max_retries = max(0, int(max_retries))
        self._fail_remaining = max(0, int(fail_first_n_attempts))
        self.upload_attempts = 0

    def _record_audit(self, action: str, payload: dict, correlation_id: str) -> None:
        if self._audit is not None:
            self._audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="local_isolated_offhost_target",
                actor="SYSTEM",
                correlation_id=correlation_id,
                payload={"control": "OFF_HOST_BACKUP", "action": action, **payload},
            )

    def upload_encrypted_bundle(
        self,
        backup_db: Path,
        manifest_path: Path,
        *,
        backup_version_id: str | None = None,
    ) -> dict:
        if not self.available:
            raise AuditBackupError("off_host_storage_unavailable")
        if not self._kms.is_available():
            raise AuditBackupError("kms_unavailable_for_off_host_upload")

        ver_id = backup_version_id or f"bkp-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
        ver_dir = self._root / ver_id
        if ver_dir.exists():
            raise AuditBackupError(f"duplicate_backup_version_refused:{ver_id}")

        raw_key, key_meta = self._kms.get_active_key(correlation_id=ver_id)
        policy = OffHostEncryptionPolicy(
            require_encryption=True,
            algorithm="AES-256-GCM",
            key_id=key_meta.key_id,
        )
        encryptor = Aes256GcmBackupEncryptor(policy)

        staging_dir = self._root / f".staging_{ver_id}"
        staging_bundle = staging_dir / "audit_backup.sqlite.enc"
        try:
            enc_bundle = encryptor.encrypt_backup(
                Path(backup_db),
                Path(manifest_path),
                staging_bundle,
                key=raw_key,
            )
            last_exc: Exception | None = None
            uploaded = False
            for _attempt in range(self._max_retries + 1):
                self.upload_attempts += 1
                if self._fail_remaining > 0:
                    self._fail_remaining -= 1
                    last_exc = AuditBackupError("simulated_interrupted_upload")
                    continue
                if ver_dir.exists():
                    raise AuditBackupError(f"duplicate_backup_version_refused:{ver_id}")
                self._root.mkdir(parents=True, exist_ok=True)
                shutil.move(str(staging_dir), str(ver_dir))
                uploaded = True
                break
            if not uploaded:
                raise AuditBackupError(f"upload_failed_after_retries:{last_exc}")
        finally:
            if staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)

        final_bundle = ver_dir / "audit_backup.sqlite.enc"
        final_meta = final_bundle.with_suffix(".enc.meta.json")
        if hashlib.sha256(final_bundle.read_bytes()).hexdigest() != enc_bundle.ciphertext_sha256:
            raise AuditBackupError("uploaded_ciphertext_verification_failed")

        record = {
            "backup_version_id": ver_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "key_id": key_meta.key_id,
            "key_version": key_meta.version,
            "retention_days": self._retention.retention_days,
            "worm_enforced": False,  # Local test target does NOT provide cloud WORM immutability
            "storage_mode": "LOCAL_ISOLATED_TEST_TARGET",
            "bundle_path": str(final_bundle),
            "metadata_path": str(final_meta),
            "backup_sha256": enc_bundle.backup_sha256,
            "ciphertext_sha256": enc_bundle.ciphertext_sha256,
        }
        (ver_dir / "offhost_record.json").write_text(canonical_json(record) + "\n", encoding="utf-8")
        self._record_audit("UPLOAD_ENCRYPTED_BACKUP", {"backup_version_id": ver_id, "key_id": key_meta.key_id, "key_version": key_meta.version}, ver_id)
        return record

    def download_and_restore(
        self,
        backup_version_id: str,
        dest_db_path: Path,
        *,
        kms: KeyManagementProvider | None = None,
        overwrite: bool = False,
    ) -> AuditIntegrityReport:
        if not self.available:
            raise AuditBackupError("off_host_storage_unavailable")
        ver_dir = self._root / backup_version_id
        rec_path = ver_dir / "offhost_record.json"
        if not rec_path.exists():
            raise AuditBackupError(f"backup_version_not_found:{backup_version_id}")

        dest_db_path = Path(dest_db_path)
        if dest_db_path.exists() and not overwrite:
            raise AuditBackupError(f"restore_destination_already_exists:{dest_db_path}")

        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        kms_use = kms or self._kms
        raw_key, _meta = kms_use.get_key(
            str(rec["key_id"]),
            str(rec["key_version"]),
            correlation_id=f"restore-{backup_version_id}",
        )
        policy = OffHostEncryptionPolicy(
            require_encryption=True,
            algorithm="AES-256-GCM",
            key_id=str(rec["key_id"]),
        )
        encryptor = Aes256GcmBackupEncryptor(policy)

        # Stage decryption & integrity check BEFORE touching dest_db_path
        staged_db = dest_db_path.parent / f".staged_restore_{uuid.uuid4().hex}.sqlite"
        try:
            report = encryptor.decrypt_and_verify_backup(
                Path(rec["bundle_path"]),
                Path(rec["metadata_path"]),
                staged_db,
                key=raw_key,
            )
            dest_db_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(staged_db), str(dest_db_path))
        finally:
            if staged_db.exists():
                staged_db.unlink(missing_ok=True)

        self._record_audit(
            "RESTORE_VERIFIED_BACKUP",
            {"backup_version_id": backup_version_id, "event_count": report.event_count},
            f"restore-{backup_version_id}",
        )
        return report
