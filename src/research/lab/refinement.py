"""Stage L7.2 Question Refinement & Feasibility Engine."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Callable
import uuid

from src.market_data.models import VOLUME_AVAILABLE, VOLUME_UNAVAILABLE
from src.market_data.session import IST, require_aware
from src.research.coverage import (
    HistoricalCoverageAnalyzer,
    HistoricalCoverageReport,
    READINESS_NOT_READY,
    READINESS_READY,
    READINESS_READY_WITH_LIMITATIONS,
    READINESS_UNVERIFIED,
    assess_dataset_readiness,
)
from src.research.lab.models import QuestionHistoryEvent, ResearchQuestion
from src.research.lab.refinement_models import (
    DATA_STATUS_AVAILABLE,
    DATA_STATUS_NOT_ESTABLISHED,
    DATA_STATUS_PARTIALLY_AVAILABLE,
    DATA_STATUS_UNAVAILABLE,
    FEASIBILITY_DATA_UNAVAILABLE,
    FEASIBILITY_FEASIBLE,
    FEASIBILITY_FEASIBLE_WITH_LIMITATIONS,
    FEASIBILITY_INSUFFICIENT_SAMPLE,
    FEASIBILITY_NEEDS_REFINEMENT,
    FEASIBILITY_NOT_ASSESSABLE,
    QuestionClarificationSpec,
    RefinementAssessment,
)
from src.research.models import ResearchDataset


_VAGUE_PHRASES = (
    "behave differently",
    "behaves differently",
    "better",
    "worse",
    "effective",
    "works",
    "matters",
    "stronger",
    "weaker",
    "unusual",
    "different",
    "predict",
)
_VOLUME_TERMS = ("volume", "turnover", "vwap", "liquidity")
_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
        "from", "how", "in", "is", "it", "of", "on", "or", "the", "to", "vs",
        "what", "when", "where", "which", "with",
    }
)


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in _STOP_WORDS}


class QuestionRefinementEngine:
    """Analyzes rough ideas for ambiguities, overlaps, and L6 data feasibility."""

    def __init__(
        self,
        *,
        coverage_analyzer: HistoricalCoverageAnalyzer | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._coverage_analyzer = coverage_analyzer
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    def assess(
        self,
        question: ResearchQuestion,
        *,
        spec: QuestionClarificationSpec | None = None,
        existing_questions: tuple[ResearchQuestion, ...] = (),
        dataset: ResearchDataset | None = None,
        coverage_report: HistoricalCoverageReport | None = None,
        workspace_store=None,
    ) -> RefinementAssessment:
        """Assess ambiguities, overlaps, and feasibility without altering question."""
        now_ist = require_aware(self._clock(), "assessed_at").astimezone(IST)
        eff_spec = spec if spec is not None else QuestionClarificationSpec()

        combined_text = " ".join(
            [question.title, question.description, question.rationale]
            + list(question.observations)
            + list(question.notes)
        ).lower()

        ambiguities: list[str] = []
        missing_defs: list[str] = []
        prompts: list[str] = []

        # 1. Ambiguity & operational definition checks
        vague_hits = [p for p in _VAGUE_PHRASES if p in combined_text]
        if vague_hits and not eff_spec.metric_definition:
            ambiguities.append(
                f"Vague phrasing without operational metric: {', '.join(vague_hits)}"
            )
            missing_defs.append("operational_metric_definition")
            prompts.append(
                "Specify the exact measurable variable (e.g., session return %, high-low range %, overnight gap %)."
            )
        elif not eff_spec.metric_definition and not question.description.strip():
            missing_defs.append("operational_metric_definition")
            prompts.append("Define the measurable outcome variable in description or clarification spec.")

        eff_timeframe = eff_spec.timeframe or (dataset.timeframe if dataset is not None else None)
        if not eff_timeframe:
            if "1m" in combined_text or "1-minute" in combined_text or "1 minute" in combined_text:
                eff_timeframe = "1m"
            elif "5m" in combined_text or "5-minute" in combined_text or "5 minute" in combined_text:
                eff_timeframe = "5m"
        if not eff_timeframe:
            missing_defs.append("timeframe")
            prompts.append("Specify the target candle timeframe ('1m' or '5m').")

        has_period = (
            (eff_spec.start_date is not None and eff_spec.end_date is not None)
            or dataset is not None
            or coverage_report is not None
        )
        if not has_period:
            missing_defs.append("measurement_period")
            prompts.append("Specify the historical start_date and end_date (Asia/Kolkata).")

        if not eff_spec.population_definition and not eff_spec.comparison_groups:
            missing_defs.append("population_or_session_scope")
            prompts.append(
                "Clarify which sessions/observations belong to the sample (e.g., all verified regular sessions)."
            )

        if not eff_spec.incomplete_session_policy:
            missing_defs.append("incomplete_session_handling")
            prompts.append(
                "Specify how incomplete or partial sessions should be handled (e.g., exclude vs warn)."
            )

        # 2. Overlapping / similar question detection
        q_tokens = _tokenize(question.title + " " + question.description)
        overlaps: list[str] = list(
            dict.fromkeys(
                ([question.duplicate_of_id] if question.duplicate_of_id else [])
                + list(question.similar_question_ids)
            )
        )
        for other in existing_questions:
            if other.question_id == question.question_id or other.status == "ARCHIVED":
                continue
            other_tokens = _tokenize(other.title + " " + other.description)
            if q_tokens and other_tokens:
                union = q_tokens | other_tokens
                jaccard = len(q_tokens & other_tokens) / len(union)
                if jaccard >= 0.45 and other.question_id not in overlaps:
                    overlaps.append(other.question_id)

        # 3. Suggested formulations (non-destructive)
        suggestions: list[str] = []
        if missing_defs:
            tf_hint = eff_timeframe or "<1m|5m>"
            metric_hint = eff_spec.metric_definition or "<measurable_metric>"
            pop_hint = eff_spec.population_definition or "<verified_session_population>"
            suggestions.append(
                f"Over {pop_hint} using {tf_hint} NIFTY candles, measure {metric_hint} "
                f"for '{question.title}' (excluding unverified/incomplete sessions)."
            )

        # 4. Volume & data availability checks (reusing L6 metadata)
        requires_volume = ("volume" in eff_spec.required_fields) or any(
            term in combined_text for term in _VOLUME_TERMS
        )
        data_limitations: list[str] = []
        data_avail = DATA_STATUS_NOT_ESTABLISHED
        readiness_status: str | None = None
        dataset_id: str | None = None
        dataset_fp: str | None = None
        verified_sessions: int | None = None

        if dataset is not None:
            dataset_id = dataset.dataset_id
            dataset_fp = dataset.sha256_fingerprint
            readiness = assess_dataset_readiness(dataset, clock=lambda: now_ist)
            readiness_status = readiness.status
            verified_sessions = sum(
                1
                for r in dataset.manifest.session_integrity_reports
                if r.verification_status == "VERIFIED" and r.expected_count > 0
            )
            complete_sessions = sum(
                1
                for r in dataset.manifest.session_integrity_reports
                if r.status == "COMPLETE"
            )

            if requires_volume:
                avail_vol_bars = sum(
                    1 for b in dataset.bars if b.volume_status == VOLUME_AVAILABLE
                )
                if avail_vol_bars == 0:
                    data_avail = DATA_STATUS_UNAVAILABLE
                    data_limitations.append(
                        "NIFTY 50 index volume is UNAVAILABLE across all dataset bars; volume-based analysis cannot run."
                    )
                elif avail_vol_bars < len(dataset.bars):
                    data_avail = DATA_STATUS_PARTIALLY_AVAILABLE
                    data_limitations.append(
                        "Volume is only partially available in the dataset."
                    )

            if data_avail != DATA_STATUS_UNAVAILABLE:
                if readiness.status == READINESS_UNVERIFIED:
                    data_avail = DATA_STATUS_NOT_ESTABLISHED
                    data_limitations.append(
                        "Calendar dates in dataset are UNVERIFIED; session boundaries cannot be confirmed."
                    )
                elif readiness.status == READINESS_NOT_READY:
                    data_avail = (
                        DATA_STATUS_UNAVAILABLE
                        if dataset.record_count == 0 or not dataset.manifest.quality_is_valid
                        else DATA_STATUS_PARTIALLY_AVAILABLE
                    )
                    data_limitations.extend(readiness.reasons)
                elif readiness.status == READINESS_READY_WITH_LIMITATIONS:
                    data_avail = DATA_STATUS_PARTIALLY_AVAILABLE
                    data_limitations.extend(readiness.reasons)
                else:
                    data_avail = DATA_STATUS_AVAILABLE

        else:
            eff_cov = coverage_report
            if (
                eff_cov is None
                and self._coverage_analyzer is not None
                and eff_spec.start_date is not None
                and eff_spec.end_date is not None
                and eff_timeframe is not None
            ):
                eff_cov = self._coverage_analyzer.analyze(
                    symbol="NIFTY",
                    start_date=eff_spec.start_date,
                    end_date=eff_spec.end_date,
                    timeframes=(eff_timeframe,),
                )

            if eff_cov is not None and eff_timeframe is not None:
                readiness_map = dict(eff_cov.readiness_by_timeframe)
                summary_map = dict(eff_cov.summaries_by_timeframe)
                if eff_timeframe in readiness_map:
                    r_ass = readiness_map[eff_timeframe]
                    cov_sum = summary_map[eff_timeframe]
                    readiness_status = r_ass.status
                    verified_sessions = cov_sum.verified_trading_sessions
                    complete_sessions = cov_sum.complete_sessions
                    if r_ass.status == READINESS_UNVERIFIED:
                        data_avail = DATA_STATUS_NOT_ESTABLISHED
                        data_limitations.append(
                            "Calendar dates in coverage range are UNVERIFIED."
                        )
                    elif r_ass.status == READINESS_NOT_READY:
                        data_avail = DATA_STATUS_UNAVAILABLE
                        data_limitations.extend(r_ass.reasons)
                    elif r_ass.status == READINESS_READY_WITH_LIMITATIONS:
                        data_avail = DATA_STATUS_PARTIALLY_AVAILABLE
                        data_limitations.extend(r_ass.reasons)
                    else:
                        data_avail = DATA_STATUS_AVAILABLE
            else:
                complete_sessions = 0

            if requires_volume:
                data_avail = DATA_STATUS_UNAVAILABLE
                data_limitations.append(
                    "NIFTY 50 index volume is UNAVAILABLE in Kite index feeds and market_bars."
                )

        # 5. Final Feasibility Classification
        core_missing = bool(
            {"operational_metric_definition", "timeframe", "population_or_session_scope"}
            & set(missing_defs)
        )
        if data_avail == DATA_STATUS_UNAVAILABLE:
            feasibility = FEASIBILITY_DATA_UNAVAILABLE
        elif core_missing:
            feasibility = FEASIBILITY_NEEDS_REFINEMENT
        elif readiness_status is None or readiness_status == READINESS_UNVERIFIED:
            feasibility = FEASIBILITY_NOT_ASSESSABLE
            if not data_limitations:
                data_limitations.append(
                    "No verified dataset or coverage report supplied to establish data availability."
                )
        elif verified_sessions is not None and (
            verified_sessions < eff_spec.min_sample_sessions
            or complete_sessions < eff_spec.min_sample_sessions
        ):
            feasibility = FEASIBILITY_INSUFFICIENT_SAMPLE
            data_limitations.append(
                f"Complete verified sessions ({complete_sessions}) < required min_sample_sessions ({eff_spec.min_sample_sessions})."
            )
        elif readiness_status == READINESS_READY_WITH_LIMITATIONS or missing_defs:
            feasibility = FEASIBILITY_FEASIBLE_WITH_LIMITATIONS
        elif readiness_status == READINESS_READY:
            feasibility = FEASIBILITY_FEASIBLE
        else:
            feasibility = FEASIBILITY_NOT_ASSESSABLE

        assessment = RefinementAssessment(
            assessment_id=f"ra-{uuid.uuid4().hex[:12]}",
            question_id=question.question_id,
            original_title=question.title,
            ambiguities=tuple(ambiguities),
            missing_definitions=tuple(missing_defs),
            suggested_formulations=tuple(suggestions),
            clarification_prompts=tuple(prompts),
            overlapping_question_ids=tuple(overlaps),
            feasibility_status=feasibility,
            data_availability_status=data_avail,
            data_limitations=tuple(dict.fromkeys(data_limitations)),
            readiness_status=readiness_status,
            dataset_id=dataset_id,
            dataset_fingerprint=dataset_fp,
            verified_session_count=verified_sessions,
            assessed_at=now_ist,
        )

        if workspace_store is not None and hasattr(workspace_store, "save_refinement"):
            event = QuestionHistoryEvent(
                event_id=f"ev-{uuid.uuid4().hex[:12]}",
                question_id=question.question_id,
                event_type="REFINED",
                timestamp=now_ist,
                summary=f"Refinement assessment: {assessment.feasibility_status} ({assessment.data_availability_status})",
                changed_fields=(),
            )
            workspace_store.save_refinement(assessment, event=event)

        return assessment
