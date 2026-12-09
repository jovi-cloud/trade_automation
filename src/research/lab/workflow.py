"""Integrated L7 Research Lab application service and structured dossier presentation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Sequence
from uuid import uuid4
from zoneinfo import ZoneInfo

from src.research.lab.execution_models import (
    ExecutionEligibilityReport,
    ExecutionResourceLimits,
    ExperimentExecutionResult,
)
from src.research.lab.executor import ExperimentExecutionEngine
from src.research.lab.hypothesis import (
    HYPOTHESIS_DIRECTION_NON_DIRECTIONAL,
    HYPOTHESIS_STATUS_DRAFT,
    Hypothesis,
    HypothesisManager,
)
from src.research.lab.models import (
    PRIORITY_MEDIUM,
    QuestionHistoryEvent,
    ResearchQuestion,
    STATUS_IDEA,
)
from src.research.lab.protocol import (
    ExperimentProtocol,
    ExperimentProtocolManager,
)
from src.research.lab.refinement import QuestionRefinementEngine
from src.research.lab.refinement_models import (
    QuestionClarificationSpec,
    RefinementAssessment,
)
from src.research.lab.stats_engine import StatisticalEvaluationEngine
from src.research.lab.stats_models import (
    MultipleTestingResult,
    StatisticalEvaluationConfig,
    StatisticalEvaluationReport,
)
from src.research.lab.store import JsonResearchWorkspaceStore
from src.research.lab.workspace import ResearchQuestionWorkspace
from src.research.models import ResearchDataset

IST = ZoneInfo("Asia/Kolkata")


def _now_ist() -> datetime:
    return datetime.now(IST)


@dataclass(frozen=True)
class ResearchDossier:
    """Structured research summary separating observed data, estimates, uncertainty, and interpretation."""

    question: ResearchQuestion
    refinements: tuple[RefinementAssessment, ...]
    hypotheses: tuple[Hypothesis, ...]
    protocols: tuple[ExperimentProtocol, ...]
    executions: tuple[ExperimentExecutionResult, ...]
    statistical_evaluations: tuple[StatisticalEvaluationReport, ...]
    follow_up_questions: tuple[ResearchQuestion, ...]
    related_questions: tuple[ResearchQuestion, ...]
    history: tuple[QuestionHistoryEvent, ...]
    observed_data_summary: dict[str, Any]
    statistical_estimates_summary: dict[str, Any]
    statistical_uncertainty_summary: dict[str, Any]
    researcher_interpretation: dict[str, Any]
    unresolved_questions: tuple[str, ...]


class ResearchLabService:
    """Cohesive L7 Research Lab workflow facade connecting L7.1 through L7.5."""

    def __init__(
        self,
        workspace_dir: str | Path,
        *,
        clock: Any = _now_ist,
        resource_limits: ExecutionResourceLimits | None = None,
    ) -> None:
        self._store = JsonResearchWorkspaceStore(workspace_dir)
        self._clock = clock
        self.workspace = ResearchQuestionWorkspace(self._store, clock=clock)
        self.refinement = QuestionRefinementEngine(clock=clock)
        self.hypotheses = HypothesisManager(self._store, clock=clock)
        self.protocols = ExperimentProtocolManager(self._store, clock=clock)
        self.executor = ExperimentExecutionEngine(
            self._store, clock=clock, resource_limits=resource_limits
        )
        self.statistics = StatisticalEvaluationEngine(self._store, clock=clock)

    @property
    def store(self) -> JsonResearchWorkspaceStore:
        return self._store

    # --- L7.1 Question Workspace ---
    def create_idea(
        self,
        *,
        title: str,
        description: str = "",
        notes: Sequence[str] = (),
        rationale: str = "",
        category: str = "general",
        tags: Sequence[str] = (),
        priority: str = PRIORITY_MEDIUM,
        status: str = STATUS_IDEA,
        question_id: str | None = None,
    ) -> ResearchQuestion:
        return self.workspace.create_question(
            title=title,
            description=description,
            notes=notes,
            rationale=rationale,
            category=category,
            tags=tags,
            priority=priority,
            status=status,
            question_id=question_id,
        )

    def create_follow_up_question(
        self,
        parent_question_id: str,
        *,
        title: str,
        description: str = "",
        rationale: str = "",
        tags: Sequence[str] = (),
    ) -> ResearchQuestion:
        follow_up = self.workspace.create_question(
            title=title,
            description=description,
            rationale=rationale,
            tags=tags,
        )
        parent = self.workspace.get_question(parent_question_id)
        self.workspace.update_question(
            parent_question_id,
            follow_up_question_ids=tuple(parent.follow_up_question_ids)
            + (follow_up.question_id,),
        )
        return follow_up

    def search_questions(self, **kwargs: Any) -> list[ResearchQuestion]:
        return self.workspace.search(**kwargs)

    # --- L7.2 Refinement & Feasibility ---
    def refine_question(
        self,
        question_id: str,
        *,
        clarification: QuestionClarificationSpec | None = None,
        dataset: ResearchDataset | None = None,
        persist: bool = True,
    ) -> RefinementAssessment:
        question = self.workspace.get_question(question_id)
        all_questions = tuple(self._store.load_all())
        return self.refinement.assess(
            question,
            spec=clarification,
            existing_questions=all_questions,
            dataset=dataset,
            workspace_store=self._store if persist else None,
        )

    # --- L7.3 Hypotheses & Protocols ---
    def create_hypothesis(
        self,
        *,
        question_id: str,
        null_hypothesis: str,
        alternative_hypothesis: str,
        direction: str = HYPOTHESIS_DIRECTION_NON_DIRECTIONAL,
        rationale: str = "",
        expected_relationship: str = "",
        status: str = HYPOTHESIS_STATUS_DRAFT,
        user_approved: bool = True,
    ) -> Hypothesis:
        return self.hypotheses.create_hypothesis(
            question_id=question_id,
            null_hypothesis=null_hypothesis,
            alternative_hypothesis=alternative_hypothesis,
            direction=direction,
            rationale=rationale,
            expected_relationship=expected_relationship,
            status=status,
            user_approved=user_approved,
        )

    def create_protocol(self, **kwargs: Any) -> ExperimentProtocol:
        return self.protocols.create_protocol(**kwargs)

    def freeze_protocol(
        self,
        protocol_id: str,
        *,
        version: int | None = None,
        dataset: ResearchDataset | None = None,
    ) -> ExperimentProtocol:
        return self.protocols.freeze_protocol(
            protocol_id, version=version, dataset=dataset
        )

    def revise_protocol(self, protocol_id: str, **kwargs: Any) -> ExperimentProtocol:
        return self.protocols.revise_protocol(protocol_id, **kwargs)

    # --- L7.4 Execution ---
    def check_execution_eligibility(
        self,
        protocol_id: str,
        dataset: ResearchDataset,
        *,
        version: int | None = None,
    ) -> ExecutionEligibilityReport:
        return self.executor.check_eligibility(protocol_id, dataset, version=version)

    def execute_protocol(
        self,
        protocol_id: str,
        dataset: ResearchDataset,
        *,
        version: int | None = None,
        persist: bool = True,
    ) -> ExperimentExecutionResult:
        try:
            return self.executor.execute(
                protocol_id, dataset, version=version, persist=persist
            )
        except Exception as error:
            if persist:
                try:
                    proto = self.protocols.get_protocol(protocol_id, version=version)
                    self._store.append_history(
                        QuestionHistoryEvent(
                            event_id=f"evt_{uuid4().hex[:12]}",
                            question_id=proto.question_id,
                            event_type="experiment_execution_blocked",
                            timestamp=self._clock(),
                            summary=f"Execution blocked/failed for {protocol_id}: {error}",
                            changed_fields=("protocol_id",),
                        )
                    )
                except Exception:
                    pass
            raise

    # --- L7.5 Statistical Evaluation ---
    def evaluate_execution(
        self,
        execution_id: str,
        *,
        config: StatisticalEvaluationConfig | None = None,
        overlapping_windows: bool = False,
        persist: bool = True,
        **kwargs: Any,
    ) -> StatisticalEvaluationReport:
        return self.statistics.evaluate_execution(
            execution_id,
            config=config,
            overlapping_windows=overlapping_windows,
            persist=persist,
            **kwargs,
        )

    def evaluate_test_family(
        self,
        *,
        family_name: str,
        family_rationale: str,
        test_names: Sequence[str],
        p_values: Sequence[Decimal | float | str],
        method: str = "holm",
        alpha: Decimal = Decimal("0.05"),
    ) -> MultipleTestingResult:
        return self.statistics.evaluate_family(
            family_name=family_name,
            family_rationale=family_rationale,
            test_names=test_names,
            p_values=p_values,
            method=method,
            alpha=alpha,
        )

    # --- Traceable Dossier & Backup ---
    def get_research_dossier(self, question_id: str) -> ResearchDossier:
        question = self.workspace.get_question(question_id)
        refinements = self.workspace.get_refinements(question_id)
        hyps = tuple(self.hypotheses.list_hypotheses(question_id=question_id))
        protos = tuple(self.protocols.list_protocols(question_id=question_id))
        execs = tuple(self.executor.list_executions(question_id=question_id))
        evals: list[StatisticalEvaluationReport] = []
        for ex in execs:
            evals.extend(self.statistics.list_evaluations(execution_id=ex.execution_id))

        all_questions = {q.question_id: q for q in self._store.load_all()}
        follow_ups = tuple(
            all_questions[fid]
            for fid in question.follow_up_question_ids
            if fid in all_questions
        )
        related = tuple(
            all_questions[rid]
            for rid in question.related_question_ids
            if rid in all_questions
        )
        history = self.workspace.get_history(question_id)

        latest_ref = refinements[-1] if refinements else None
        latest_proto = protos[-1] if protos else None
        latest_exec = execs[-1] if execs else None
        latest_eval = evals[-1] if evals else None

        observed_data_summary = {
            "original_question": question.title,
            "refined_formulations": latest_ref.suggested_formulations if latest_ref else (),
            "dataset_id": latest_exec.dataset_id if latest_exec else None,
            "dataset_fingerprint": latest_exec.dataset_fingerprint if latest_exec else None,
            "input_sample_count": latest_exec.input_sample_count if latest_exec else 0,
            "eligible_sample_count": latest_exec.eligible_sample_count if latest_exec else 0,
            "evaluated_sample_count": latest_exec.evaluated_sample_count if latest_exec else 0,
            "excluded_sample_count": latest_exec.excluded_sample_count if latest_exec else 0,
            "exclusion_counts": latest_exec.exclusion_counts if latest_exec else {},
            "data_quality_limitations": latest_exec.warnings if latest_exec else (),
        }
        statistical_estimates_summary = {
            "protocol_id": latest_proto.protocol_id if latest_proto else None,
            "protocol_version": latest_proto.version if latest_proto else None,
            "protocol_fingerprint": latest_proto.protocol_fingerprint if latest_proto else None,
            "group_summaries": (
                [g.to_dict() for g in latest_eval.group_summaries] if latest_eval else []
            ),
            "effect_sizes": (
                [e.to_dict() for e in latest_eval.effect_sizes] if latest_eval else []
            ),
        }
        statistical_uncertainty_summary = {
            "confidence_intervals": (
                [c.to_dict() for c in latest_eval.confidence_intervals]
                if latest_eval
                else []
            ),
            "hypothesis_tests": (
                [h.to_dict() for h in latest_eval.hypothesis_tests] if latest_eval else []
            ),
            "multiple_testing": (
                latest_eval.multiple_testing.to_dict()
                if latest_eval and latest_eval.multiple_testing
                else None
            ),
            "dependence_warnings": (
                latest_eval.dependence_diagnostics.flags
                if latest_eval and latest_eval.dependence_diagnostics
                else ()
            ),
            "interpretation_restrictions": (
                latest_eval.interpretation_boundaries if latest_eval else ()
            ),
        }
        researcher_interpretation = {
            "notes": question.notes,
            "rationale": question.rationale,
            "automated_verdict": "none_by_design",
        }
        unresolved = tuple(
            fq.title for fq in follow_ups
        ) + (
            tuple(latest_ref.ambiguities) if latest_ref else ()
        )

        return ResearchDossier(
            question=question,
            refinements=refinements,
            hypotheses=hyps,
            protocols=protos,
            executions=execs,
            statistical_evaluations=tuple(evals),
            follow_up_questions=follow_ups,
            related_questions=related,
            history=history,
            observed_data_summary=observed_data_summary,
            statistical_estimates_summary=statistical_estimates_summary,
            statistical_uncertainty_summary=statistical_uncertainty_summary,
            researcher_interpretation=researcher_interpretation,
            unresolved_questions=unresolved,
        )

    def backup_workspace(self, label: str | None = None) -> Path:
        return self._store.backup(label=label)

    def restore_workspace(self, backup_dir: str | Path) -> tuple[ResearchQuestion, ...]:
        return self._store.restore(backup_dir)


__all__ = [
    "ResearchDossier",
    "ResearchLabService",
]
