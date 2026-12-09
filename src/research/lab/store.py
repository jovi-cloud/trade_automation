"""Atomic, concurrency-safe local JSON/JSONL persistence for L7.1 workspace."""

from __future__ import annotations

import ctypes
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import threading
import time

from src.market_data.session import IST
from src.research.lab.exceptions import (
    DuplicateQuestionError,
    ResearchLabError,
    UnsupportedWorkspaceSchemaError,
    WorkspaceCorruptionError,
    WorkspaceLockError,
)
from src.research.lab.execution_models import ExperimentExecutionResult
from src.research.lab.hypothesis import Hypothesis
from src.research.lab.models import (
    QuestionHistoryEvent,
    ResearchQuestion,
    WORKSPACE_SCHEMA_VERSION,
)
from src.research.lab.protocol import ExperimentProtocol
from src.research.lab.refinement_models import RefinementAssessment
from src.research.lab.stats_models import StatisticalEvaluationReport


class JsonResearchWorkspaceStore:
    """Local JSON snapshot + JSONL history store with atomic writes and backups."""

    def __init__(
        self,
        workspace_dir: str | Path,
        *,
        lock_timeout_seconds: float = 5.0,
    ) -> None:
        self._dir = Path(workspace_dir)
        self._snapshot_path = self._dir / "workspace.json"
        self._history_path = self._dir / "history.jsonl"
        self._refinements_path = self._dir / "refinements.jsonl"
        self._hypotheses_path = self._dir / "hypotheses.json"
        self._protocols_path = self._dir / "protocols.json"
        self._executions_path = self._dir / "executions.json"
        self._evaluations_path = self._dir / "statistical_evaluations.json"
        self._backups_dir = self._dir / "backups"
        self._lock_path = self._dir / ".workspace.lock"
        self._lock_timeout = float(lock_timeout_seconds)
        self._thread_lock = threading.RLock()
        self._lock_depth = 0

    @property
    def workspace_dir(self) -> Path:
        return self._dir

    @contextmanager
    def _locked(self):
        with self._thread_lock:
            if self._lock_depth > 0:
                self._lock_depth += 1
                try:
                    yield
                finally:
                    self._lock_depth -= 1
                return

            self._dir.mkdir(parents=True, exist_ok=True)
            deadline = time.monotonic() + self._lock_timeout
            fd = None
            while True:
                try:
                    fd = os.open(
                        str(self._lock_path),
                        os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    )
                    os.write(fd, f"{os.getpid()}\n".encode("ascii"))
                    os.close(fd)
                    fd = None
                    break
                except FileExistsError:
                    if self._try_reclaim_dead_pid_lock():
                        continue
                    if time.monotonic() >= deadline:
                        raise WorkspaceLockError(
                            f"Timed out waiting for workspace lock: {self._lock_path}"
                        )
                    time.sleep(0.01)
                except OSError as error:
                    raise WorkspaceLockError(f"Failed to acquire workspace lock: {error}") from error
            self._lock_depth = 1
            try:
                yield
            finally:
                self._lock_depth = 0
                try:
                    self._lock_path.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _is_pid_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        if os.name == "nt":
            process_query_limited_info = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(process_query_limited_info, False, pid)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    still_active = 259
                    return exit_code.value == still_active
                return True
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True

    def _try_reclaim_dead_pid_lock(self) -> bool:
        """Reclaim lock ONLY if owning PID is confirmed dead; never based on age alone."""
        try:
            raw = self._lock_path.read_text(encoding="ascii").strip()
            pid = int(raw.splitlines()[0].strip())
        except (OSError, ValueError, IndexError):
            return False
        if pid == os.getpid() or self._is_pid_alive(pid):
            return False
        try:
            self._lock_path.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    @contextmanager
    def transaction(self):
        """Hold exclusive workspace lock across a read-modify-write operation."""
        with self._locked():
            yield

    def _atomic_write_text(self, target: Path, content: str) -> None:
        tmp_path = target.with_name(f".{target.name}.tmp.{os.getpid()}.{threading.get_ident()}")
        try:
            with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def _read_snapshot_unlocked(self) -> tuple[ResearchQuestion, ...]:
        if not self._snapshot_path.exists():
            return ()
        try:
            raw_text = self._snapshot_path.read_text(encoding="utf-8")
            payload = json.loads(raw_text)
        except (OSError, json.JSONDecodeError) as error:
            raise WorkspaceCorruptionError(
                f"Corrupted workspace snapshot {self._snapshot_path}: {error}"
            ) from error
        if not isinstance(payload, dict):
            raise WorkspaceCorruptionError("workspace.json must be a JSON object")

        version = payload.get("schema_version")
        if version != WORKSPACE_SCHEMA_VERSION:
            raise UnsupportedWorkspaceSchemaError(
                f"Unsupported workspace schema_version: {version!r} (expected {WORKSPACE_SCHEMA_VERSION})"
            )

        raw_questions = payload.get("questions")
        if not isinstance(raw_questions, list):
            raise WorkspaceCorruptionError("workspace.json 'questions' must be a list")

        seen_ids: set[str] = set()
        questions: list[ResearchQuestion] = []
        for item in raw_questions:
            try:
                q = ResearchQuestion.from_dict(item)
            except ResearchLabError as error:
                raise WorkspaceCorruptionError(str(error)) from error
            if q.question_id in seen_ids:
                raise WorkspaceCorruptionError(
                    f"Duplicate question_id in workspace.json: {q.question_id!r}"
                )
            seen_ids.add(q.question_id)
            questions.append(q)
        return tuple(questions)

    def load_all(self) -> tuple[ResearchQuestion, ...]:
        with self._locked():
            return self._read_snapshot_unlocked()

    def save_all(
        self,
        questions: tuple[ResearchQuestion, ...],
        *,
        events: tuple[QuestionHistoryEvent, ...] = (),
    ) -> None:
        ordered = tuple(sorted(questions, key=lambda q: (q.created_at, q.question_id)))
        seen: set[str] = set()
        for q in ordered:
            if q.question_id in seen:
                raise DuplicateQuestionError(f"Duplicate question_id: {q.question_id!r}")
            seen.add(q.question_id)

        snapshot_payload = {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "updated_at": datetime.now(IST).isoformat(),
            "questions": [q.to_dict() for q in ordered],
        }
        serialized = (
            json.dumps(snapshot_payload, indent=2, sort_keys=True, ensure_ascii=True)
            + "\n"
        )

        with self._locked():
            self._atomic_write_text(self._snapshot_path, serialized)
            if events:
                with self._history_path.open("a", encoding="utf-8", newline="\n") as handle:
                    for ev in events:
                        line = json.dumps(ev.to_dict(), sort_keys=True, ensure_ascii=True)
                        handle.write(line + "\n")
                    handle.flush()

    def load_history(self, question_id: str | None = None) -> tuple[QuestionHistoryEvent, ...]:
        with self._locked():
            if not self._history_path.exists():
                return ()
            events: list[QuestionHistoryEvent] = []
            try:
                with self._history_path.open("r", encoding="utf-8") as handle:
                    for line_num, raw_line in enumerate(handle, start=1):
                        line = raw_line.strip()
                        if not line:
                            continue
                        obj = json.loads(line)
                        if obj.get("schema_version") != WORKSPACE_SCHEMA_VERSION:
                            raise UnsupportedWorkspaceSchemaError(
                                f"Unsupported history schema_version at line {line_num}: {obj.get('schema_version')!r}"
                            )
                        ev = QuestionHistoryEvent.from_dict(obj)
                        if question_id is None or ev.question_id == question_id:
                            events.append(ev)
            except (OSError, json.JSONDecodeError, ResearchLabError) as error:
                if isinstance(error, UnsupportedWorkspaceSchemaError):
                    raise
                raise WorkspaceCorruptionError(
                    f"Corrupted history log {self._history_path}: {error}"
                ) from error
            return tuple(events)

    def save_refinement(
        self,
        assessment: RefinementAssessment,
        *,
        event: QuestionHistoryEvent | None = None,
    ) -> None:
        """Append a RefinementAssessment to refinements.jsonl and optional history event."""
        with self._locked():
            with self._refinements_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(
                    json.dumps(assessment.to_dict(), sort_keys=True, ensure_ascii=True)
                    + "\n"
                )
                handle.flush()
            if event is not None:
                with self._history_path.open("a", encoding="utf-8", newline="\n") as handle:
                    handle.write(
                        json.dumps(event.to_dict(), sort_keys=True, ensure_ascii=True)
                        + "\n"
                    )
                    handle.flush()

    def load_refinements(
        self,
        question_id: str | None = None,
    ) -> tuple[RefinementAssessment, ...]:
        """Load persisted refinement assessments, optionally filtered by question_id."""
        with self._locked():
            if not self._refinements_path.exists():
                return ()
            items: list[RefinementAssessment] = []
            try:
                with self._refinements_path.open("r", encoding="utf-8") as handle:
                    for line_num, raw_line in enumerate(handle, start=1):
                        line = raw_line.strip()
                        if not line:
                            continue
                        obj = json.loads(line)
                        if obj.get("schema_version") != WORKSPACE_SCHEMA_VERSION:
                            raise UnsupportedWorkspaceSchemaError(
                                f"Unsupported refinement schema_version at line {line_num}: "
                                f"{obj.get('schema_version')!r}"
                            )
                        rec = RefinementAssessment.from_dict(obj)
                        if question_id is None or rec.question_id == question_id:
                            items.append(rec)
            except (OSError, json.JSONDecodeError, ResearchLabError) as error:
                if isinstance(error, UnsupportedWorkspaceSchemaError):
                    raise
                raise WorkspaceCorruptionError(
                    f"Corrupted refinements log {self._refinements_path}: {error}"
                ) from error
            return tuple(items)

    def append_history(self, event: QuestionHistoryEvent) -> None:
        """Append a single QuestionHistoryEvent to history.jsonl."""
        with self._locked():
            with self._history_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(event.to_dict(), sort_keys=True, ensure_ascii=True) + "\n")
                handle.flush()

    def _read_hypotheses_unlocked(self) -> list[Hypothesis]:
        if not self._hypotheses_path.exists():
            return []
        try:
            raw = self._hypotheses_path.read_text(encoding="utf-8")
            payload = json.loads(raw)
        except (OSError, json.JSONDecodeError) as error:
            raise WorkspaceCorruptionError(
                f"Corrupted hypotheses file {self._hypotheses_path}: {error}"
            ) from error
        if not isinstance(payload, dict):
            raise WorkspaceCorruptionError("Hypotheses snapshot must be a JSON object.")
        if payload.get("schema_version") != WORKSPACE_SCHEMA_VERSION:
            raise UnsupportedWorkspaceSchemaError(
                f"Unsupported hypotheses schema_version: {payload.get('schema_version')!r}"
            )
        items = payload.get("hypotheses", [])
        if not isinstance(items, list):
            raise WorkspaceCorruptionError("Hypotheses snapshot 'hypotheses' must be a list.")
        try:
            return [Hypothesis.from_dict(item) for item in items]
        except Exception as error:
            raise WorkspaceCorruptionError(f"Invalid hypothesis record: {error}") from error

    def load_hypotheses(self) -> list[Hypothesis]:
        """Load all persisted hypotheses."""
        with self._locked():
            return self._read_hypotheses_unlocked()

    def save_hypotheses(self, hypotheses: list[Hypothesis]) -> None:
        """Atomically persist all hypotheses."""
        ordered = sorted(hypotheses, key=lambda h: (h.created_at, h.hypothesis_id))
        payload = {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "updated_at": datetime.now(IST).isoformat(),
            "hypotheses": [h.to_dict() for h in ordered],
        }
        serialized = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        with self._locked():
            self._atomic_write_text(self._hypotheses_path, serialized)

    def _read_protocols_unlocked(self) -> list[ExperimentProtocol]:
        if not self._protocols_path.exists():
            return []
        try:
            raw = self._protocols_path.read_text(encoding="utf-8")
            payload = json.loads(raw)
        except (OSError, json.JSONDecodeError) as error:
            raise WorkspaceCorruptionError(
                f"Corrupted protocols file {self._protocols_path}: {error}"
            ) from error
        if not isinstance(payload, dict):
            raise WorkspaceCorruptionError("Protocols snapshot must be a JSON object.")
        if payload.get("schema_version") != WORKSPACE_SCHEMA_VERSION:
            raise UnsupportedWorkspaceSchemaError(
                f"Unsupported protocols schema_version: {payload.get('schema_version')!r}"
            )
        items = payload.get("protocols", [])
        if not isinstance(items, list):
            raise WorkspaceCorruptionError("Protocols snapshot 'protocols' must be a list.")
        try:
            return [ExperimentProtocol.from_dict(item) for item in items]
        except Exception as error:
            raise WorkspaceCorruptionError(f"Invalid protocol record: {error}") from error

    def load_protocols(self) -> list[ExperimentProtocol]:
        """Load all persisted experiment protocols."""
        with self._locked():
            return self._read_protocols_unlocked()

    def save_protocols(self, protocols: list[ExperimentProtocol]) -> None:
        """Atomically persist all experiment protocols."""
        ordered = sorted(protocols, key=lambda p: (p.protocol_id, p.version))
        payload = {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "updated_at": datetime.now(IST).isoformat(),
            "protocols": [p.to_dict() for p in ordered],
        }
        serialized = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        with self._locked():
            self._atomic_write_text(self._protocols_path, serialized)

    def _read_executions_unlocked(self) -> list[ExperimentExecutionResult]:
        if not self._executions_path.exists():
            return []
        try:
            raw = self._executions_path.read_text(encoding="utf-8")
            payload = json.loads(raw)
        except (OSError, json.JSONDecodeError) as error:
            raise WorkspaceCorruptionError(
                f"Corrupted executions file {self._executions_path}: {error}"
            ) from error
        if not isinstance(payload, dict):
            raise WorkspaceCorruptionError("Executions snapshot must be a JSON object.")
        if payload.get("schema_version") != WORKSPACE_SCHEMA_VERSION:
            raise UnsupportedWorkspaceSchemaError(
                f"Unsupported executions schema_version: {payload.get('schema_version')!r}"
            )
        items = payload.get("executions", [])
        if not isinstance(items, list):
            raise WorkspaceCorruptionError("Executions snapshot 'executions' must be a list.")
        try:
            return [ExperimentExecutionResult.from_dict(item) for item in items]
        except Exception as error:
            raise WorkspaceCorruptionError(f"Invalid execution record: {error}") from error

    def load_executions(self) -> list[ExperimentExecutionResult]:
        """Load all persisted experiment execution records."""
        with self._locked():
            return self._read_executions_unlocked()

    def save_executions(self, executions: list[ExperimentExecutionResult]) -> None:
        """Atomically persist all experiment execution records."""
        ordered = sorted(executions, key=lambda e: (e.executed_at, e.execution_id))
        payload = {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "updated_at": datetime.now(IST).isoformat(),
            "executions": [e.to_dict() for e in ordered],
        }
        serialized = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        with self._locked():
            self._atomic_write_text(self._executions_path, serialized)

    def _read_evaluations_unlocked(self) -> list[StatisticalEvaluationReport]:
        if not self._evaluations_path.exists():
            return []
        try:
            raw = self._evaluations_path.read_text(encoding="utf-8")
            payload = json.loads(raw)
        except (OSError, json.JSONDecodeError) as error:
            raise WorkspaceCorruptionError(
                f"Corrupted statistical evaluations file {self._evaluations_path}: {error}"
            ) from error
        if not isinstance(payload, dict):
            raise WorkspaceCorruptionError("Statistical evaluations snapshot must be a JSON object.")
        if payload.get("schema_version") != WORKSPACE_SCHEMA_VERSION:
            raise UnsupportedWorkspaceSchemaError(
                f"Unsupported statistical evaluations schema_version: {payload.get('schema_version')!r}"
            )
        items = payload.get("evaluations", [])
        if not isinstance(items, list):
            raise WorkspaceCorruptionError("Statistical evaluations snapshot 'evaluations' must be a list.")
        try:
            return [StatisticalEvaluationReport.from_dict(item) for item in items]
        except Exception as error:
            raise WorkspaceCorruptionError(f"Invalid statistical evaluation record: {error}") from error

    def load_statistical_evaluations(self) -> list[StatisticalEvaluationReport]:
        """Load all persisted statistical evaluation reports."""
        with self._locked():
            return self._read_evaluations_unlocked()

    def save_statistical_evaluations(self, evaluations: list[StatisticalEvaluationReport]) -> None:
        """Atomically persist all statistical evaluation reports."""
        ordered = sorted(evaluations, key=lambda e: (e.evaluated_at, e.evaluation_id))
        payload = {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "updated_at": datetime.now(IST).isoformat(),
            "evaluations": [e.to_dict() for e in ordered],
        }
        serialized = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        with self._locked():
            self._atomic_write_text(self._evaluations_path, serialized)

    def backup(self, label: str | None = None) -> Path:
        """Create a validated point-in-time backup of all L7 workspace files."""
        with self._locked():
            questions = self._read_snapshot_unlocked()
            stamp = datetime.now(IST).strftime("%Y%m%dT%H%M%S%f")
            suffix = ""
            if label and label.strip():
                clean_label = label.strip()
                if not re.fullmatch(r"[A-Za-z0-9._-]+", clean_label) or ".." in clean_label:
                    raise WorkspaceCorruptionError(
                        f"Invalid backup label (path traversal or unsafe characters): {label!r}"
                    )
                suffix = f"_{clean_label}"
            backup_dir = self._backups_dir / f"backup_{stamp}{suffix}"
            if not backup_dir.resolve().is_relative_to(self._backups_dir.resolve()):
                raise WorkspaceCorruptionError(f"Unsafe backup path resolved outside backups dir: {backup_dir}")
            backup_dir.mkdir(parents=True, exist_ok=True)
            if self._snapshot_path.exists():
                self._atomic_write_text(
                    backup_dir / "workspace.json",
                    self._snapshot_path.read_text(encoding="utf-8"),
                )
            else:
                self.save_all(questions)
                self._atomic_write_text(
                    backup_dir / "workspace.json",
                    self._snapshot_path.read_text(encoding="utf-8"),
                )
            if self._history_path.exists():
                self._atomic_write_text(
                    backup_dir / "history.jsonl",
                    self._history_path.read_text(encoding="utf-8"),
                )
            if self._refinements_path.exists():
                self._atomic_write_text(
                    backup_dir / "refinements.jsonl",
                    self._refinements_path.read_text(encoding="utf-8"),
                )
            if self._hypotheses_path.exists():
                self._atomic_write_text(
                    backup_dir / "hypotheses.json",
                    self._hypotheses_path.read_text(encoding="utf-8"),
                )
            if self._protocols_path.exists():
                self._atomic_write_text(
                    backup_dir / "protocols.json",
                    self._protocols_path.read_text(encoding="utf-8"),
                )
            if self._executions_path.exists():
                self._atomic_write_text(
                    backup_dir / "executions.json",
                    self._executions_path.read_text(encoding="utf-8"),
                )
            if self._evaluations_path.exists():
                self._atomic_write_text(
                    backup_dir / "statistical_evaluations.json",
                    self._evaluations_path.read_text(encoding="utf-8"),
                )
            return backup_dir

    def restore(self, backup_dir: str | Path) -> tuple[ResearchQuestion, ...]:
        """Validate and restore workspace files from backup."""
        src_dir = Path(backup_dir)
        src_snapshot = src_dir / "workspace.json"
        if not src_snapshot.is_file():
            raise WorkspaceCorruptionError(f"Backup missing workspace.json: {src_dir}")

        # Validate backup content before replacing live files
        tmp_store = JsonResearchWorkspaceStore(src_dir)
        restored_questions = tmp_store._read_snapshot_unlocked()
        tmp_store._read_hypotheses_unlocked()
        tmp_store._read_protocols_unlocked()
        tmp_store._read_executions_unlocked()
        tmp_store._read_evaluations_unlocked()
        snapshot_text = src_snapshot.read_text(encoding="utf-8")
        src_history = src_dir / "history.jsonl"
        history_text = (
            src_history.read_text(encoding="utf-8") if src_history.is_file() else None
        )
        src_refinements = src_dir / "refinements.jsonl"
        refinements_text = (
            src_refinements.read_text(encoding="utf-8") if src_refinements.is_file() else None
        )
        src_hypotheses = src_dir / "hypotheses.json"
        hypotheses_text = (
            src_hypotheses.read_text(encoding="utf-8") if src_hypotheses.is_file() else None
        )
        src_protocols = src_dir / "protocols.json"
        protocols_text = (
            src_protocols.read_text(encoding="utf-8") if src_protocols.is_file() else None
        )
        src_executions = src_dir / "executions.json"
        executions_text = (
            src_executions.read_text(encoding="utf-8") if src_executions.is_file() else None
        )
        src_evaluations = src_dir / "statistical_evaluations.json"
        evaluations_text = (
            src_evaluations.read_text(encoding="utf-8") if src_evaluations.is_file() else None
        )

        with self._locked():
            self._atomic_write_text(self._snapshot_path, snapshot_text)
            if history_text is not None:
                self._atomic_write_text(self._history_path, history_text)
            if refinements_text is not None:
                self._atomic_write_text(self._refinements_path, refinements_text)
            if hypotheses_text is not None:
                self._atomic_write_text(self._hypotheses_path, hypotheses_text)
            if protocols_text is not None:
                self._atomic_write_text(self._protocols_path, protocols_text)
            if executions_text is not None:
                self._atomic_write_text(self._executions_path, executions_text)
            if evaluations_text is not None:
                self._atomic_write_text(self._evaluations_path, evaluations_text)
        return restored_questions
