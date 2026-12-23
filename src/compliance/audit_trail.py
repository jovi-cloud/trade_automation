"""Durable, tamper-evident append-only audit infrastructure (Task 09B).

Stores operational, decision, risk, compliance, governance, and (when enabled)
execution audit events in an append-only SQLite store with SHA-256 hash chaining,
online SQLite backup, manifest integrity verification, and a configurable
five-year retention policy (1,825 days per Kite Connect API terms).

Note: Hash chaining + SQLite triggers detect local tampering, missing rows, or
reordered records, but do not by themselves prevent an offline root-access
attacker from rewriting an entire local file; off-host/WORM backup copies are
required for full non-repudiation.

Audit records are strictly separated from Kite-originated market-data content
(ticks/candles); do not store bulk Kite market-data payloads here.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Callable, Mapping, Protocol
import uuid

AUDIT_EVENT_TYPES = frozenset(
    {
        "DECISION_GENERATED",
        "DECISION_ACCEPTED_OR_REJECTED",
        "RISK_DECISION",
        "COMPLIANCE_DECISION",
        "OPERATOR_APPROVAL",
        "EXECUTION_AUTHORISATION",
        "BROKER_EXCHANGE_EVENT",
        "ORDER_TRADE_LIFECYCLE",
        "RECONCILIATION_RESULT",
        "CONFIGURATION_CHANGE",
        "STRATEGY_MODEL_VERSION_CHANGE",
        "DEPLOYMENT_LIFECYCLE",
        "EMERGENCY_CONTROL",
    }
)

_DEFAULT_RETENTION_DAYS = 1825  # 5 years per Kite Connect API Terms & Conditions

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS compliance_audit_meta (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        schema_version INTEGER NOT NULL,
        retention_days INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS compliance_audit_events (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        occurred_at TEXT NOT NULL,
        source TEXT NOT NULL,
        event_type TEXT NOT NULL,
        actor TEXT NOT NULL,
        correlation_id TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        payload_hash TEXT NOT NULL,
        prev_hash TEXT NOT NULL,
        event_hash TEXT NOT NULL UNIQUE
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
    BEFORE UPDATE ON compliance_audit_events
    BEGIN
        SELECT RAISE(ABORT, 'compliance_audit_events is append-only: UPDATE forbidden');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
    BEFORE DELETE ON compliance_audit_events
    BEGIN
        SELECT RAISE(ABORT, 'compliance_audit_events is append-only: DELETE forbidden');
    END
    """,
)


class AuditTrailError(RuntimeError):
    """Raised on invalid audit inputs or persistence errors."""


class AuditBackupError(RuntimeError):
    """Raised on audit backup or recovery failure."""


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _require_aware_iso(dt: datetime | None) -> str:
    val = dt if dt is not None else datetime.now(timezone.utc)
    if val.tzinfo is None or val.utcoffset() is None:
        raise AuditTrailError("occurred_at must be timezone-aware")
    return val.isoformat()


def _compute_event_hash(
    *,
    seq: int,
    event_id: str,
    occurred_at: str,
    source: str,
    event_type: str,
    actor: str,
    correlation_id: str,
    payload_hash: str,
    prev_hash: str,
) -> str:
    material = canonical_json(
        {
            "seq": seq,
            "event_id": event_id,
            "occurred_at": occurred_at,
            "source": source,
            "event_type": event_type,
            "actor": actor,
            "correlation_id": correlation_id,
            "payload_hash": payload_hash,
            "prev_hash": prev_hash,
        }
    )
    return sha256_hex(material)


@dataclass(frozen=True)
class AuditEventRecord:
    seq: int
    event_id: str
    occurred_at: str
    source: str
    event_type: str
    actor: str
    correlation_id: str
    payload: dict[str, Any]
    payload_hash: str
    prev_hash: str
    event_hash: str


@dataclass(frozen=True)
class AuditIntegrityReport:
    valid: bool
    event_count: int
    latest_hash: str
    issues: tuple[str, ...]


@dataclass(frozen=True)
class AuditRetentionPolicy:
    retention_days: int = _DEFAULT_RETENTION_DAYS
    excludes_kite_market_data: bool = True
    scope_note: str = (
        "Covers API/order/trade/decision/risk/compliance/governance/emergency audit "
        "records for 5 years (1825 days) per Kite Connect terms; excludes Kite "
        "market-data ticks/candles."
    )

    def __post_init__(self) -> None:
        if self.retention_days < 1:
            raise AuditTrailError("retention_days must be >= 1")
        if not self.excludes_kite_market_data:
            raise AuditTrailError("audit retention policy must exclude Kite market data")

    def evaluate_records(
        self,
        records: list[AuditEventRecord],
        *,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        now = as_of or datetime.now(timezone.utc)
        if now.tzinfo is None or now.utcoffset() is None:
            raise AuditTrailError("as_of must be timezone-aware")
        cutoff = now - timedelta(days=self.retention_days)
        expired_seqs: list[int] = []
        retained_count = 0
        for rec in records:
            dt = datetime.fromisoformat(rec.occurred_at)
            if dt < cutoff:
                expired_seqs.append(rec.seq)
            else:
                retained_count += 1
        return {
            "retention_days": self.retention_days,
            "cutoff_iso": cutoff.isoformat(),
            "total_events": len(records),
            "retained_events": retained_count,
            "eligible_for_archival_purge": len(expired_seqs),
            "expired_seqs": tuple(expired_seqs),
            "excludes_kite_market_data": self.excludes_kite_market_data,
        }


def default_audit_db_path(journal_path: Path | None) -> Path:
    """Return the canonical persistent audit DB path alongside the session journal."""
    if journal_path is not None:
        return Path(journal_path).parent / "compliance_audit.sqlite"
    return Path("data") / "compliance_audit.sqlite"


class AuditTrailStore:
    """Append-only SQLite audit event store with SHA-256 hash chaining."""

    def __init__(self, db_path: Path, *, retention_days: int = _DEFAULT_RETENTION_DAYS) -> None:
        self._db_path = Path(db_path)
        self._policy = AuditRetentionPolicy(retention_days=retention_days)
        self._init_db()

    @property
    def db_path(self) -> Path:
        return self._db_path

    @property
    def retention_policy(self) -> AuditRetentionPolicy:
        return self._policy

    def _connect(self, *, read_only: bool = False) -> sqlite3.Connection:
        if read_only:
            conn = sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True, timeout=10.0)
        else:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL")
            for stmt in _SCHEMA:
                conn.execute(stmt)
            conn.execute(
                """
                INSERT OR IGNORE INTO compliance_audit_meta (id, schema_version, retention_days)
                VALUES (1, 1, ?)
                """,
                (self._policy.retention_days,),
            )

    def append_event(
        self,
        *,
        event_type: str,
        source: str,
        actor: str,
        correlation_id: str,
        payload: Mapping[str, Any],
        occurred_at: datetime | None = None,
        event_id: str | None = None,
    ) -> AuditEventRecord:
        if event_type not in AUDIT_EVENT_TYPES:
            raise AuditTrailError(f"Unsupported audit event_type: {event_type!r}")
        if not source.strip() or not actor.strip() or not correlation_id.strip():
            raise AuditTrailError("source, actor, and correlation_id must be non-empty")
        if any(k in payload for k in ("ticks", "raw_ticks", "candles", "bars_payload")):
            raise AuditTrailError("Kite market-data payloads must not be stored in audit events")

        ts_iso = _require_aware_iso(occurred_at)
        eid = (event_id or str(uuid.uuid4())).strip()
        p_dict = dict(payload)
        p_json = canonical_json(p_dict)
        p_hash = sha256_hex(p_json)

        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT seq, event_hash FROM compliance_audit_events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            next_seq = (int(row["seq"]) + 1) if row is not None else 1
            prev_hash = str(row["event_hash"]) if row is not None else "GENESIS"
            ev_hash = _compute_event_hash(
                seq=next_seq,
                event_id=eid,
                occurred_at=ts_iso,
                source=source.strip(),
                event_type=event_type,
                actor=actor.strip(),
                correlation_id=correlation_id.strip(),
                payload_hash=p_hash,
                prev_hash=prev_hash,
            )
            conn.execute(
                """
                INSERT INTO compliance_audit_events (
                    seq, event_id, occurred_at, source, event_type,
                    actor, correlation_id, payload_json, payload_hash,
                    prev_hash, event_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    next_seq,
                    eid,
                    ts_iso,
                    source.strip(),
                    event_type,
                    actor.strip(),
                    correlation_id.strip(),
                    p_json,
                    p_hash,
                    prev_hash,
                    ev_hash,
                ),
            )
        return AuditEventRecord(
            seq=next_seq,
            event_id=eid,
            occurred_at=ts_iso,
            source=source.strip(),
            event_type=event_type,
            actor=actor.strip(),
            correlation_id=correlation_id.strip(),
            payload=p_dict,
            payload_hash=p_hash,
            prev_hash=prev_hash,
            event_hash=ev_hash,
        )

    def list_events(self, *, event_type: str | None = None, limit: int | None = None) -> list[AuditEventRecord]:
        if not self._db_path.exists():
            return []
        query = "SELECT * FROM compliance_audit_events"
        params: list[Any] = []
        if event_type is not None:
            query += " WHERE event_type = ?"
            params.append(event_type)
        query += " ORDER BY seq ASC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(int(limit))
        with closing(self._connect(read_only=True)) as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        out: list[AuditEventRecord] = []
        for r in rows:
            out.append(
                AuditEventRecord(
                    seq=int(r["seq"]),
                    event_id=str(r["event_id"]),
                    occurred_at=str(r["occurred_at"]),
                    source=str(r["source"]),
                    event_type=str(r["event_type"]),
                    actor=str(r["actor"]),
                    correlation_id=str(r["correlation_id"]),
                    payload=json.loads(str(r["payload_json"])),
                    payload_hash=str(r["payload_hash"]),
                    prev_hash=str(r["prev_hash"]),
                    event_hash=str(r["event_hash"]),
                )
            )
        return out

    def verify_integrity(self) -> AuditIntegrityReport:
        if not self._db_path.exists():
            return AuditIntegrityReport(valid=False, event_count=0, latest_hash="GENESIS", issues=("db_missing",))
        with closing(self._connect(read_only=True)) as conn:
            rows = conn.execute("SELECT * FROM compliance_audit_events ORDER BY seq ASC").fetchall()
        issues: list[str] = []
        expected_seq = 1
        expected_prev = "GENESIS"
        latest_hash = "GENESIS"
        for r in rows:
            seq = int(r["seq"])
            if seq != expected_seq:
                issues.append(f"seq_gap_or_reorder:expected={expected_seq}:actual={seq}")
            if str(r["prev_hash"]) != expected_prev:
                issues.append(f"prev_hash_mismatch:seq={seq}")
            p_json = str(r["payload_json"])
            calc_p_hash = sha256_hex(p_json)
            if calc_p_hash != str(r["payload_hash"]):
                issues.append(f"payload_tampered:seq={seq}")
            calc_ev_hash = _compute_event_hash(
                seq=seq,
                event_id=str(r["event_id"]),
                occurred_at=str(r["occurred_at"]),
                source=str(r["source"]),
                event_type=str(r["event_type"]),
                actor=str(r["actor"]),
                correlation_id=str(r["correlation_id"]),
                payload_hash=str(r["payload_hash"]),
                prev_hash=str(r["prev_hash"]),
            )
            if calc_ev_hash != str(r["event_hash"]):
                issues.append(f"event_hash_mismatch:seq={seq}")
            expected_seq = seq + 1
            expected_prev = str(r["event_hash"])
            latest_hash = expected_prev
        return AuditIntegrityReport(
            valid=len(issues) == 0,
            event_count=len(rows),
            latest_hash=latest_hash,
            issues=tuple(issues),
        )

    def export_audit_bundle(self, dest_jsonl: Path) -> dict[str, Any]:
        """Export read-only canonical JSONL + manifest preserving hashes and timestamps."""
        report = self.verify_integrity()
        if not report.valid:
            raise AuditTrailError(f"Refusing export of tampered audit trail: {report.issues}")
        events = self.list_events()
        dest_jsonl = Path(dest_jsonl)
        dest_jsonl.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            canonical_json(
                {
                    "seq": e.seq,
                    "event_id": e.event_id,
                    "occurred_at": e.occurred_at,
                    "source": e.source,
                    "event_type": e.event_type,
                    "actor": e.actor,
                    "correlation_id": e.correlation_id,
                    "payload": e.payload,
                    "payload_hash": e.payload_hash,
                    "prev_hash": e.prev_hash,
                    "event_hash": e.event_hash,
                }
            )
            for e in events
        ]
        content = ("\n".join(lines) + "\n") if lines else ""
        dest_jsonl.write_text(content, encoding="utf-8")
        manifest = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "event_count": len(events),
            "latest_hash": report.latest_hash,
            "sha256": sha256_hex(content),
            "excludes_kite_market_data": True,
        }
        dest_jsonl.with_suffix(dest_jsonl.suffix + ".manifest.json").write_text(
            canonical_json(manifest) + "\n", encoding="utf-8"
        )
        return manifest


class AuditBackupManager:
    """Online SQLite backup, manifest verification, and fail-closed recovery."""

    def __init__(self, on_failure: Callable[[str], None] | None = None) -> None:
        self._on_failure = on_failure

    def _fail(self, msg: str) -> None:
        if callable(self._on_failure):
            self._on_failure(msg)
        raise AuditBackupError(msg)

    @staticmethod
    def _file_sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    def create_backup(self, store: AuditTrailStore, dest_dir: Path, *, label: str = "audit") -> dict[str, Any]:
        report = store.verify_integrity()
        if not report.valid:
            self._fail(f"backup_refused_source_corrupt:{','.join(report.issues)}")
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_db = dest_dir / f"{label}_{stamp}.sqlite"
        try:
            with closing(sqlite3.connect(f"file:{store.db_path}?mode=ro", uri=True)) as src, closing(
                sqlite3.connect(backup_db)
            ) as dst:
                src.backup(dst)
        except Exception as exc:  # noqa: BLE001
            self._fail(f"backup_failed:{type(exc).__name__}:{exc}")

        digest = self._file_sha256(backup_db)
        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "backup_file": str(backup_db),
            "sha256": digest,
            "event_count": report.event_count,
            "latest_hash": report.latest_hash,
        }
        manifest_path = backup_db.with_suffix(".manifest.json")
        manifest_path.write_text(canonical_json(manifest) + "\n", encoding="utf-8")
        return manifest

    def verify_backup(self, backup_db: Path) -> AuditIntegrityReport:
        backup_db = Path(backup_db)
        manifest_path = backup_db.with_suffix(".manifest.json")
        if not backup_db.exists() or not manifest_path.exists():
            self._fail("backup_or_manifest_missing")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            self._fail(f"manifest_invalid:{exc}")
        actual_sha = self._file_sha256(backup_db)
        if actual_sha != manifest.get("sha256"):
            self._fail("backup_sha256_mismatch")
        report = AuditTrailStore(backup_db).verify_integrity()
        if not report.valid or report.event_count != int(manifest.get("event_count", -1)):
            self._fail(f"backup_integrity_failed:{report.issues}")
        return report

    def restore_backup(self, backup_db: Path, target_db: Path) -> AuditIntegrityReport:
        self.verify_backup(backup_db)
        target_db = Path(target_db)
        target_db.parent.mkdir(parents=True, exist_ok=True)
        try:
            with closing(sqlite3.connect(f"file:{backup_db}?mode=ro", uri=True)) as src, closing(
                sqlite3.connect(target_db)
            ) as dst:
                src.backup(dst)
        except Exception as exc:  # noqa: BLE001
            self._fail(f"restore_failed:{type(exc).__name__}:{exc}")
        restored_report = AuditTrailStore(target_db).verify_integrity()
        if not restored_report.valid:
            self._fail(f"restored_integrity_failed:{restored_report.issues}")
        return restored_report


@dataclass(frozen=True)
class OffHostEncryptionPolicy:
    require_encryption: bool = True
    algorithm: str = "AES-256-GCM"
    key_id: str | None = None

    def assert_configured(self) -> None:
        if self.require_encryption and (not self.key_id or not str(self.key_id).strip()):
            raise AuditBackupError("off_host_encryption_key_missing")


@dataclass(frozen=True)
class EncryptedBackupBundle:
    bundle_path: str
    metadata_path: str
    algorithm: str
    key_id: str
    nonce_hex: str
    backup_sha256: str
    manifest_sha256: str
    ciphertext_sha256: str


class Aes256GcmBackupEncryptor:
    """Real AES-256-GCM encryption/decryption for verified audit backups.

    Symmetric keys are caller-supplied (32 bytes) and are never persisted alongside
    encrypted backup bundles or metadata.
    """

    def __init__(self, policy: OffHostEncryptionPolicy) -> None:
        policy.assert_configured()
        if policy.algorithm != "AES-256-GCM":
            raise AuditBackupError(f"unsupported_encryption_algorithm:{policy.algorithm}")
        self._policy = policy

    @staticmethod
    def _validate_key(key: bytes | None) -> bytes:
        if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
            raise AuditBackupError("invalid_aes256_key_length:expected_32_bytes")
        return bytes(key)

    @staticmethod
    def _aad_bytes(
        *,
        algorithm: str,
        key_id: str,
        backup_sha256: str,
        manifest_sha256: str,
    ) -> bytes:
        return canonical_json(
            {
                "algorithm": algorithm,
                "key_id": key_id,
                "backup_sha256": backup_sha256,
                "manifest_sha256": manifest_sha256,
            }
        ).encode("utf-8")

    def encrypt_backup(
        self,
        backup_db: Path,
        manifest_path: Path,
        output_bundle_path: Path,
        *,
        key: bytes | None,
    ) -> EncryptedBackupBundle:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        raw_key = self._validate_key(key)
        backup_db = Path(backup_db)
        manifest_path = Path(manifest_path)
        output_bundle_path = Path(output_bundle_path)
        if not backup_db.exists() or not manifest_path.exists():
            raise AuditBackupError("backup_or_manifest_missing_for_encryption")

        AuditBackupManager().verify_backup(backup_db)
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes.decode("utf-8"))
        plaintext = backup_db.read_bytes()
        actual_sha = hashlib.sha256(plaintext).hexdigest()
        if manifest.get("sha256") != actual_sha:
            raise AuditBackupError("manifest_backup_sha256_mismatch_before_encryption")

        manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
        key_id = str(self._policy.key_id).strip()
        nonce = os.urandom(12)
        aad = self._aad_bytes(
            algorithm=self._policy.algorithm,
            key_id=key_id,
            backup_sha256=actual_sha,
            manifest_sha256=manifest_sha,
        )
        ciphertext = AESGCM(raw_key).encrypt(nonce, plaintext, aad)

        output_bundle_path.parent.mkdir(parents=True, exist_ok=True)
        output_bundle_path.write_bytes(ciphertext)
        ciphertext_sha = hashlib.sha256(ciphertext).hexdigest()
        metadata_path = output_bundle_path.with_suffix(".enc.meta.json")
        metadata = {
            "algorithm": self._policy.algorithm,
            "key_id": key_id,
            "nonce_hex": nonce.hex(),
            "aad_sha256": hashlib.sha256(aad).hexdigest(),
            "backup_sha256": actual_sha,
            "manifest_sha256": manifest_sha,
            "ciphertext_sha256": ciphertext_sha,
        }
        metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
        return EncryptedBackupBundle(
            bundle_path=str(output_bundle_path),
            metadata_path=str(metadata_path),
            algorithm=self._policy.algorithm,
            key_id=key_id,
            nonce_hex=nonce.hex(),
            backup_sha256=actual_sha,
            manifest_sha256=manifest_sha,
            ciphertext_sha256=ciphertext_sha,
        )

    def decrypt_and_verify_backup(
        self,
        bundle_path: Path,
        metadata_path: Path,
        output_db_path: Path,
        *,
        key: bytes | None,
    ) -> AuditIntegrityReport:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        raw_key = self._validate_key(key)
        bundle_path = Path(bundle_path)
        metadata_path = Path(metadata_path)
        output_db_path = Path(output_db_path)
        if not bundle_path.exists() or not metadata_path.exists():
            raise AuditBackupError("encrypted_bundle_or_metadata_missing")

        meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        if meta.get("algorithm") != "AES-256-GCM":
            raise AuditBackupError(f"unexpected_encryption_algorithm:{meta.get('algorithm')}")
        expected_key_id = str(self._policy.key_id).strip()
        if meta.get("key_id") != expected_key_id:
            raise AuditBackupError("encryption_key_id_mismatch")

        ciphertext = bundle_path.read_bytes()
        if hashlib.sha256(ciphertext).hexdigest() != meta.get("ciphertext_sha256"):
            raise AuditBackupError("encrypted_bundle_ciphertext_sha256_mismatch")

        aad = self._aad_bytes(
            algorithm="AES-256-GCM",
            key_id=expected_key_id,
            backup_sha256=str(meta["backup_sha256"]),
            manifest_sha256=str(meta["manifest_sha256"]),
        )
        if hashlib.sha256(aad).hexdigest() != meta.get("aad_sha256"):
            raise AuditBackupError("encrypted_bundle_aad_sha256_mismatch")

        nonce = bytes.fromhex(str(meta["nonce_hex"]))
        try:
            plaintext = AESGCM(raw_key).decrypt(nonce, ciphertext, aad)
        except Exception as exc:  # noqa: BLE001
            raise AuditBackupError(f"decryption_authentication_failed:{type(exc).__name__}") from exc

        if hashlib.sha256(plaintext).hexdigest() != meta.get("backup_sha256"):
            raise AuditBackupError("decrypted_backup_sha256_mismatch")

        output_db_path.parent.mkdir(parents=True, exist_ok=True)
        output_db_path.write_bytes(plaintext)
        report = AuditTrailStore(output_db_path).verify_integrity()
        if not report.valid:
            raise AuditBackupError(f"decrypted_backup_integrity_failed:{report.issues}")
        return report


class OffHostBackupTarget(Protocol):
    """Interface for future encrypted off-host audit archive replication."""

    def upload_encrypted_bundle(self, backup_db: Path, manifest_path: Path) -> dict[str, Any]:
        """Replicate verified backup + manifest to off-host immutable storage."""


class UnconfiguredOffHostBackupTarget:
    """Fail-closed placeholder when off-host storage credentials/infra are absent."""

    def __init__(self, encryption_policy: OffHostEncryptionPolicy | None = None) -> None:
        self._explicit_policy = encryption_policy is not None
        self._policy = encryption_policy or OffHostEncryptionPolicy()

    def upload_encrypted_bundle(self, backup_db: Path, manifest_path: Path) -> dict[str, Any]:
        if self._explicit_policy:
            self._policy.assert_configured()
        raise AuditBackupError(
            "off_host_backup_not_configured: external encrypted object storage credentials/endpoint required"
        )


class AuditBackupScheduler:
    """Controlled periodic audit backup scheduler with age monitoring and failure alerts."""

    def __init__(
        self,
        store: AuditTrailStore,
        dest_dir: Path,
        *,
        cadence_seconds: float = 3600.0,
        max_backup_age_seconds: float = 86400.0,
        on_failure: Callable[[str], None] | None = None,
        off_host_target: OffHostBackupTarget | None = None,
    ) -> None:
        if cadence_seconds <= 0 or max_backup_age_seconds <= 0:
            raise AuditBackupError("cadence_seconds and max_backup_age_seconds must be > 0")
        self._store = store
        self._dest_dir = Path(dest_dir)
        self._cadence = float(cadence_seconds)
        self._max_age = float(max_backup_age_seconds)
        self._on_failure = on_failure
        self._off_host = off_host_target
        self._manager = AuditBackupManager(on_failure=on_failure)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.latest_backup_at: datetime | None = None
        self.latest_manifest: dict[str, Any] | None = None
        self.last_error: str | None = None

    def run_once(self, *, now: datetime | None = None) -> dict[str, Any]:
        now_dt = now or datetime.now(timezone.utc)
        try:
            manifest = self._manager.create_backup(self._store, self._dest_dir)
            self._manager.verify_backup(Path(manifest["backup_file"]))
            if self._off_host is not None:
                manifest_path = Path(manifest["backup_file"]).with_suffix(".manifest.json")
                manifest["off_host"] = self._off_host.upload_encrypted_bundle(
                    Path(manifest["backup_file"]), manifest_path
                )
        except Exception as exc:  # noqa: BLE001
            msg = f"scheduled_backup_failed:{type(exc).__name__}:{exc}"
            with self._lock:
                self.last_error = msg
            if callable(self._on_failure):
                self._on_failure(msg)
            raise AuditBackupError(msg) from exc

        with self._lock:
            self.latest_backup_at = now_dt
            self.latest_manifest = manifest
            self.last_error = None
        return manifest

    def check_backup_health(self, *, now: datetime | None = None) -> dict[str, Any]:
        now_dt = now or datetime.now(timezone.utc)
        with self._lock:
            latest = self.latest_backup_at
            err = self.last_error
        if latest is None:
            msg = "backup_missing:no_completed_backup"
            if callable(self._on_failure):
                self._on_failure(msg)
            return {"healthy": False, "status": "MISSING", "age_seconds": None, "error": err or msg}
        age_s = max(0.0, (now_dt - latest).total_seconds())
        if age_s > self._max_age:
            msg = f"backup_stale:age_seconds={age_s:.1f}:max={self._max_age:.1f}"
            if callable(self._on_failure):
                self._on_failure(msg)
            return {"healthy": False, "status": "STALE", "age_seconds": age_s, "error": err or msg}
        if err is not None:
            return {"healthy": False, "status": "FAILED", "age_seconds": age_s, "error": err}
        return {"healthy": True, "status": "OK", "age_seconds": age_s, "error": None}

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.is_set():
                try:
                    self.run_once()
                except AuditBackupError:
                    pass
                if self._stop_event.wait(self._cadence):
                    break

        self._thread = threading.Thread(target=_loop, daemon=True, name="audit-backup-scheduler")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
