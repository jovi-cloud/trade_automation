"""Online backup, verification and non-destructive restore of the operational SQLite stores.

A backup set is a directory holding one SQLite copy per store plus ``manifest.json`` (SHA-256 and
size per file, written last). Restore verifies the set first and only writes to paths that do not
exist yet: it never overwrites a live database. After a restore the reconciliation service must run
before admissions resume; a backup older than the broker's book is reported as discrepancies.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

MANIFEST_NAME = "manifest.json"
MANIFEST_VERSION = 1


class BackupError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _integrity_ok(path: Path) -> bool:
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as conn:
            return conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.Error:
        return False


def _copy(src: Path, dst: Path) -> None:
    with closing(sqlite3.connect(f"file:{src}?mode=ro", uri=True)) as s, closing(sqlite3.connect(dst)) as d:
        s.backup(d)


def create_backup_set(
    sources: Mapping[str, Path],
    dest_dir: Path,
    *,
    plain_files: Mapping[str, Path] | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> dict[str, Any]:
    """Copy each existing source store (and plain sidecar files such as anchors) into ``dest_dir``.

    ``dest_dir`` must be new or empty.
    """
    dest_dir = Path(dest_dir)
    if dest_dir.exists() and any(dest_dir.iterdir()):
        raise BackupError("backup_destination_not_empty")
    dest_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, Any] = {}
    for name in set(sources) | set(plain_files or {}):
        if not name.isidentifier():
            raise BackupError(f"invalid_store_name:{name}")
    if set(sources) & set(plain_files or {}):
        raise BackupError("duplicate_store_name")
    for name, src in sorted((plain_files or {}).items()):
        src = Path(src)
        if not src.exists():
            files[name] = {"status": "absent", "kind": "file"}
            continue
        dst = dest_dir / f"{name}.bin"
        shutil.copyfile(src, dst)
        files[name] = {"status": "copied", "kind": "file", "file": dst.name, "sha256": _sha256(dst),
                       "bytes": dst.stat().st_size}
    for name, src in sorted(sources.items()):
        src = Path(src)
        if not src.exists():
            files[name] = {"status": "absent"}
            continue
        if not _integrity_ok(src):
            raise BackupError(f"source_integrity_failed:{name}")
        dst = dest_dir / f"{name}.sqlite"
        try:
            _copy(src, dst)
        except sqlite3.Error as exc:
            raise BackupError(f"backup_failed:{name}:{type(exc).__name__}") from exc
        if not _integrity_ok(dst):
            raise BackupError(f"backup_integrity_failed:{name}")
        files[name] = {"status": "copied", "kind": "sqlite", "file": dst.name, "sha256": _sha256(dst),
                       "bytes": dst.stat().st_size}
    manifest = {"version": MANIFEST_VERSION, "created_at": clock().isoformat(), "files": files}
    tmp = dest_dir / (MANIFEST_NAME + ".tmp")
    tmp.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, dest_dir / MANIFEST_NAME)
    return manifest


def verify_backup_set(backup_dir: Path) -> list[str]:
    """Empty list when every copied file matches its manifest hash and passes integrity_check."""
    backup_dir = Path(backup_dir)
    try:
        manifest = json.loads((backup_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["manifest_missing_or_invalid"]
    if manifest.get("version") != MANIFEST_VERSION:
        return ["manifest_version_unsupported"]
    issues: list[str] = []
    for name, entry in sorted(manifest.get("files", {}).items()):
        if entry.get("status") != "copied":
            continue
        path = backup_dir / str(entry.get("file", ""))
        if not path.is_file():
            issues.append(f"missing:{name}")
        elif _sha256(path) != entry.get("sha256"):
            issues.append(f"sha256_mismatch:{name}")
        elif entry.get("kind") != "file" and not _integrity_ok(path):
            issues.append(f"integrity_failed:{name}")
    return issues


def restore_backup_set(backup_dir: Path, targets: Mapping[str, Path]) -> dict[str, str]:
    """Restore into paths that must not exist. Returns {name: "restored" | "absent_in_backup"}."""
    backup_dir = Path(backup_dir)
    issues = verify_backup_set(backup_dir)
    if issues:
        raise BackupError(f"backup_verification_failed:{','.join(issues)}")
    manifest = json.loads((backup_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    files = manifest["files"]
    occupied = [n for n, p in targets.items() if Path(p).exists()]
    if occupied:
        raise BackupError(f"restore_target_exists:{','.join(sorted(occupied))}")
    result: dict[str, str] = {}
    for name, target in sorted(targets.items()):
        entry = files.get(name)
        if not entry or entry.get("status") != "copied":
            result[name] = "absent_in_backup"
            continue
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if entry.get("kind") == "file":
            shutil.copyfile(backup_dir / entry["file"], target)
            result[name] = "restored"
            continue
        _copy(backup_dir / entry["file"], target)
        if not _integrity_ok(target):
            raise BackupError(f"restored_integrity_failed:{name}")
        result[name] = "restored"
    return result
