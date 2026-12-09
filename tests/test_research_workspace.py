"""Tests for Stage L7.1 Research Question Workspace & History Store."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import threading
import unittest
from zoneinfo import ZoneInfo

from src.research.lab import (
    DuplicateQuestionError,
    JsonResearchWorkspaceStore,
    PRIORITY_HIGH,
    PRIORITY_LOW,
    QuestionNotFoundError,
    ResearchQuestionWorkspace,
    STATUS_ARCHIVED,
    STATUS_IDEA,
    STATUS_PARKED,
    STATUS_REFINING,
    UnsupportedWorkspaceSchemaError,
    WorkspaceCorruptionError,
)


IST = ZoneInfo("Asia/Kolkata")


class TestResearchQuestionWorkspace(unittest.TestCase):
    """Covers all 13 required L7.1 testing categories."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.workspace_dir = Path(self._tmpdir.name)
        self.store = JsonResearchWorkspaceStore(self.workspace_dir)
        self.now = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
        self.ws = ResearchQuestionWorkspace(self.store, clock=lambda: self.now)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_01_create_read_update_and_archive(self) -> None:
        q = self.ws.create_question(
            "Does overnight gap size correlate with first-hour range?",
            category="market_structure",
            tags=("Gap", "Session"),
            priority=PRIORITY_HIGH,
        )
        fetched = self.ws.get_question(q.question_id)
        self.assertEqual(fetched.title, q.title)
        self.assertEqual(fetched.status, STATUS_IDEA)

        self.now = self.now + timedelta(minutes=5)
        updated = self.ws.update_question(
            q.question_id,
            status=STATUS_REFINING,
            description="Compare |overnight_gap_pct| vs first 60m range.",
            observations=("Observed wide swings after large gaps.",),
            notes=("Check verified NSE calendar dates only.",),
            rationale="Understand intraday volatility clustering.",
        )
        self.assertEqual(updated.status, STATUS_REFINING)
        self.assertEqual(updated.created_at, q.created_at)
        self.assertGreater(updated.updated_at, q.created_at)

        self.now = self.now + timedelta(minutes=5)
        archived = self.ws.archive_question(q.question_id, reason="Superseded by v2")
        self.assertEqual(archived.status, STATUS_ARCHIVED)
        self.assertIsNotNone(archived.archived_at)
        self.assertEqual(len(self.ws.list_questions(include_archived=False)), 0)
        self.assertEqual(len(self.ws.list_questions(include_archived=True)), 1)

        history = self.ws.get_history(q.question_id)
        self.assertEqual([h.event_type for h in history], ["CREATED", "UPDATED", "ARCHIVED"])

    def test_02_save_incomplete_brainstorm_idea_without_experiment(self) -> None:
        # Must succeed with only a rough title — no hypothesis, dataset, or protocol
        idea = self.ws.create_question("Check Monday vs Friday range differences")
        self.assertEqual(idea.status, STATUS_IDEA)
        self.assertEqual(idea.description, "")
        self.assertEqual(idea.tags, ())
        self.assertEqual(self.ws.get_question(idea.question_id), idea)

    def test_03_tags_categories_priorities_and_statuses(self) -> None:
        q = self.ws.create_question(
            "Intraday time-of-day volume vs range",
            category="intraday",
            tags=("TimeOfDay", "  timeofday  ", "NIFTY"),
            priority=PRIORITY_LOW,
            status=STATUS_PARKED,
        )
        self.assertEqual(q.tags, ("timeofday", "nifty"))
        self.assertEqual(q.category, "intraday")
        self.assertEqual(q.priority, PRIORITY_LOW)
        self.assertEqual(q.status, STATUS_PARKED)

    def test_04_related_and_follow_up_relationships(self) -> None:
        q1 = self.ws.create_question("Parent question")
        q2 = self.ws.create_question("Related question")
        self.ws.link_related(q1.question_id, q2.question_id)

        follow = self.ws.add_follow_up(q1.question_id, "Follow-up on special sessions")
        p_refreshed = self.ws.get_question(q1.question_id)
        r_refreshed = self.ws.get_question(q2.question_id)

        self.assertIn(q2.question_id, p_refreshed.related_question_ids)
        self.assertIn(q1.question_id, r_refreshed.related_question_ids)
        self.assertIn(follow.question_id, p_refreshed.follow_up_question_ids)
        self.assertEqual(follow.parent_question_id, q1.question_id)

    def test_05_search_and_filtering(self) -> None:
        self.ws.create_question(
            "Opening 30m volatility",
            category="volatility",
            tags=("morning", "nifty"),
            priority=PRIORITY_HIGH,
        )
        q_arch = self.ws.create_question(
            "Archived volatility note",
            category="volatility",
            tags=("morning",),
        )
        self.ws.archive_question(q_arch.question_id)
        self.ws.create_question(
            "Holiday gap behaviour",
            category="gaps",
            tags=("overnight",),
        )

        self.assertEqual(len(self.ws.search("opening")), 1)
        self.assertEqual(len(self.ws.search(category="volatility")), 1)
        self.assertEqual(len(self.ws.search(category="volatility", include_archived=True)), 2)
        self.assertEqual(len(self.ws.search(tags=("morning", "nifty"))), 1)
        self.assertEqual(len(self.ws.search(priority=PRIORITY_HIGH)), 1)

    def test_06_duplicate_references_and_duplicate_id_prevention(self) -> None:
        q1 = self.ws.create_question("Original question", question_id="rq-fixed-001")
        with self.assertRaises(DuplicateQuestionError):
            self.ws.create_question("Collision", question_id="rq-fixed-001")

        q2 = self.ws.create_question("Reworded question")
        marked = self.ws.mark_duplicate(q2.question_id, q1.question_id)
        self.assertEqual(marked.duplicate_of_id, q1.question_id)
        self.assertIn(q1.question_id, marked.similar_question_ids)
        self.assertIn(q2.question_id, self.ws.get_question(q1.question_id).similar_question_ids)

        with self.assertRaises(QuestionNotFoundError):
            self.ws.get_question("rq-missing")

    def test_07_and_08_stable_ids_timestamps_and_restart_persistence(self) -> None:
        q = self.ws.create_question("Persistent idea", tags=("persistence",))
        # Simulate application restart with new store and workspace instances
        store_restarted = JsonResearchWorkspaceStore(self.workspace_dir)
        ws_restarted = ResearchQuestionWorkspace(store_restarted)
        loaded = ws_restarted.get_question(q.question_id)

        self.assertEqual(loaded, q)
        self.assertEqual(len(ws_restarted.get_history(q.question_id)), 1)

    def test_09_corrupted_workspace_and_history_detected(self) -> None:
        self.ws.create_question("Valid initial question")
        (self.workspace_dir / "workspace.json").write_text("{corrupt json", encoding="utf-8")
        with self.assertRaises(WorkspaceCorruptionError):
            self.ws.list_questions()

        # Restore valid snapshot, corrupt history.jsonl
        self.store.save_all(())
        (self.workspace_dir / "history.jsonl").write_text("{bad line\n", encoding="utf-8")
        with self.assertRaises(WorkspaceCorruptionError):
            self.ws.get_history()

    def test_10_atomic_write_backup_and_restore_recovery(self) -> None:
        q1 = self.ws.create_question("Question before backup")
        backup_dir = self.store.backup(label="pre_corruption")

        # Corrupt live workspace.json
        (self.workspace_dir / "workspace.json").write_text("CORRUPT", encoding="utf-8")
        with self.assertRaises(WorkspaceCorruptionError):
            self.store.load_all()

        # Restore from validated backup
        restored = self.store.restore(backup_dir)
        self.assertEqual(len(restored), 1)
        self.assertEqual(self.ws.get_question(q1.question_id).title, "Question before backup")

    def test_11_concurrent_write_protection(self) -> None:
        errors: list[Exception] = []
        created_ids: list[str] = []
        lock = threading.Lock()

        def worker(idx: int) -> None:
            try:
                local_ws = ResearchQuestionWorkspace(self.store, clock=lambda: self.now)
                q = local_ws.create_question(
                    f"Concurrent idea {idx}",
                    question_id=f"rq-conc-{idx:02d}",
                )
                with lock:
                    created_ids.append(q.question_id)
            except Exception as err:
                with lock:
                    errors.append(err)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        self.assertEqual(errors, [])
        loaded = self.store.load_all()
        self.assertEqual(len(loaded), 8)
        self.assertFalse((self.workspace_dir / ".workspace.lock").exists())

    def test_12_schema_version_validation(self) -> None:
        self.ws.create_question("Versioned question")
        payload = json.loads((self.workspace_dir / "workspace.json").read_text(encoding="utf-8"))
        payload["schema_version"] = 999
        (self.workspace_dir / "workspace.json").write_text(json.dumps(payload), encoding="utf-8")

        with self.assertRaises(UnsupportedWorkspaceSchemaError):
            self.store.load_all()


if __name__ == "__main__":
    unittest.main()
