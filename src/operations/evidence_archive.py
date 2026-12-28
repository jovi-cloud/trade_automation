"""Tamper-evident archive of execution evidence, with restore verification and a report-only retention view.

One archive holds:
* the compliance audit trail, via ``AuditBackupManager`` (refuses a corrupt source; SHA-256 manifest);
* the OMS evidence stores (order event chain, reconciliation chain, admitted decisions, PAPER venue book, rate
  counters), via ``db_backup.create_backup_set`` (SHA-256 manifest and SQLite integrity check per file).

After writing, every file is verified against its manifest and restored into a scratch directory, where the audit
hash chain, the OMS event chain and the reconciliation chain are re-verified. Operational stores are never modified
and nothing is ever deleted: retention only reports which records are past the configured period. A local archive
is evidence preservation, not proof of regulatory compliance; off-host copies use ``Aes256GcmBackupEncryptor``.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.compliance.audit_trail import AuditBackupError, AuditBackupManager, AuditRetentionPolicy, AuditTrailStore
from src.operations.db_backup import BackupError, create_backup_set, restore_backup_set, verify_backup_set

OMS_EVIDENCE_FILES = {
    "oms": "oms.sqlite",
    "reconciliation": "reconciliation.sqlite",
    "decisions": "decisions.sqlite",
    "paper_venue": "paper_venue.sqlite",
    "rate": "rate.sqlite",
}
RECORD_NAME = "archive_record.json"


@dataclass
class ArchiveResult:
    archive_dir: Path
    ok: bool
    audit_event_count: int | None = None
    oms_files: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _restore_check(archive: Path, audit_backup: Path, oms_names: list[str]) -> list[str]:
    from src.execution.oms.reconciliation_store import ReconciliationStore
    from src.execution.oms.store import OmsStore

    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="qorvex_restore_check_", ignore_cleanup_errors=True) as tmp:
        scratch = Path(tmp)
        try:
            AuditBackupManager().restore_backup(audit_backup, scratch / "audit.sqlite")
        except AuditBackupError as exc:
            problems.append(f"audit_restore:{exc}")
        if oms_names:
            targets = {name: scratch / f"{name}.sqlite" for name in oms_names}
            try:
                restore_backup_set(archive / "oms", targets)
            except (BackupError, OSError) as exc:
                problems.append(f"oms_restore:{type(exc).__name__}")
                return problems
            if "oms" in targets:
                problems += [f"oms_chain:{i}" for i in OmsStore(targets["oms"]).verify_event_chain()]
            if "reconciliation" in targets:
                problems += [f"recon_chain:{i}" for i in ReconciliationStore(targets["reconciliation"]).verify_chain()]
    return problems


def archive_evidence(*, audit_store: AuditTrailStore, oms_dir: Path | None, archive_root: Path,
                     clock: Callable[[], datetime] | None = None) -> ArchiveResult:
    clock = clock or (lambda: datetime.now(timezone.utc))
    stamp = clock().strftime("%Y%m%dT%H%M%S%fZ")
    archive = Path(archive_root) / f"evidence_{stamp}"
    if archive.exists():
        raise BackupError("archive_destination_exists")
    archive.mkdir(parents=True)
    result = ArchiveResult(archive_dir=archive, ok=False)

    try:
        manifest = AuditBackupManager().create_backup(audit_store, archive / "audit", label="audit")
        audit_backup = Path(manifest["backup_file"])
        result.audit_event_count = int(manifest["event_count"])
    except AuditBackupError as exc:
        result.problems.append(f"audit_backup:{exc}")
        audit_backup = None

    sources = {}
    if oms_dir is not None:
        sources = {n: Path(oms_dir) / f for n, f in OMS_EVIDENCE_FILES.items() if (Path(oms_dir) / f).is_file()}
    if sources:
        create_backup_set(sources, archive / "oms", clock=clock)
        result.oms_files = sorted(sources)
        result.problems += [f"oms_manifest:{p}" for p in verify_backup_set(archive / "oms")]

    if audit_backup is not None:
        try:
            AuditBackupManager().verify_backup(audit_backup)
        except AuditBackupError as exc:
            result.problems.append(f"audit_verify:{exc}")
        result.problems += _restore_check(archive, audit_backup, result.oms_files)

    result.ok = not result.problems
    record = {"created_at": clock().isoformat(), "ok": result.ok, "audit_event_count": result.audit_event_count,
              "oms_files": result.oms_files, "problems": result.problems}
    (archive / RECORD_NAME).write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return result


def verify_archive(archive: Path) -> list[str]:
    """Re-verify an existing archive (manifests, hashes, restore and chains). Empty means intact."""
    archive = Path(archive)
    backups = sorted((archive / "audit").glob("audit_*.sqlite"))
    if not backups:
        return ["audit_backup_missing"]
    problems: list[str] = []
    try:
        AuditBackupManager().verify_backup(backups[-1])
    except AuditBackupError as exc:
        problems.append(f"audit_verify:{exc}")
    names: list[str] = []
    if (archive / "oms").is_dir():
        problems += [f"oms_manifest:{p}" for p in verify_backup_set(archive / "oms")]
        manifest = json.loads((archive / "oms" / "manifest.json").read_text(encoding="utf-8"))
        names = sorted(manifest.get("files", {}))
    return problems + _restore_check(archive, backups[-1], names)


def retention_report(audit_store: AuditTrailStore, policy: AuditRetentionPolicy, *,
                     as_of: datetime | None = None) -> dict[str, Any]:
    """Report-only: how many audit records are past the configured retention period. Never deletes."""
    report = dict(policy.evaluate_records(audit_store.list_events(), as_of=as_of))
    report.pop("expired_seqs", None)
    report["action"] = "REPORT_ONLY_NO_DELETION"
    return report
