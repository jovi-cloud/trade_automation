"""Question-agnostic, versioned ExperimentProtocol model and validation for L7.3."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Mapping
from uuid import uuid4
from zoneinfo import ZoneInfo

from src.market_data.models import VOLUME_UNAVAILABLE
from src.research.models import (
    ResearchDataset,
    SUPPORTED_RESEARCH_SYMBOLS,
    SUPPORTED_RESEARCH_TIMEFRAMES,
)
from src.research.lab.exceptions import (
    HypothesisNotFoundError,
    ImmutableProtocolError,
    ProtocolNotFoundError,
    ProtocolValidationError,
    QuestionNotFoundError,
)
from src.research.lab.expressions import (
    EventConditionExpr,
    ExpressionNode,
    TYPE_NUMERIC,
    TimeWindowSpec,
    canonical_expression_dict,
    compute_expression_fingerprint,
    expression_from_dict,
    validate_expression,
)
from src.research.lab.models import QuestionHistoryEvent

IST = ZoneInfo("Asia/Kolkata")

PROTOCOL_STATUS_DRAFT = "DRAFT"
PROTOCOL_STATUS_INCOMPLETE = "INCOMPLETE"
PROTOCOL_STATUS_VALID = "VALID"
PROTOCOL_STATUS_INVALID = "INVALID"
VALID_PROTOCOL_STATUSES = frozenset({
    PROTOCOL_STATUS_DRAFT,
    PROTOCOL_STATUS_INCOMPLETE,
    PROTOCOL_STATUS_VALID,
    PROTOCOL_STATUS_INVALID,
})


def _now_ist() -> datetime:
    return datetime.now(IST)


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)
    parsed = datetime.fromisoformat(str(value))
    return parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)


@dataclass(frozen=True)
class VariableDefinition:
    """Declarative variable definition backed by an ExpressionNode."""

    name: str
    description: str
    expression: ExpressionNode
    value_type: str = TYPE_NUMERIC
    required_fields: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "expression": canonical_expression_dict(self.expression),
            "value_type": self.value_type,
            "required_fields": list(self.required_fields),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VariableDefinition":
        return cls(
            name=str(data["name"]),
            description=str(data.get("description", "")),
            expression=expression_from_dict(data["expression"]),
            value_type=str(data.get("value_type", TYPE_NUMERIC)),
            required_fields=tuple(str(item) for item in data.get("required_fields", ())),
        )


@dataclass(frozen=True)
class OperationalMetricDefinition:
    """Declarative operational metric definition."""

    name: str
    description: str
    expression: ExpressionNode
    unit: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "expression": canonical_expression_dict(self.expression),
            "unit": self.unit,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OperationalMetricDefinition":
        return cls(
            name=str(data["name"]),
            description=str(data.get("description", "")),
            expression=expression_from_dict(data["expression"]),
            unit=str(data.get("unit", "")),
        )


@dataclass(frozen=True)
class EventDefinition:
    """Declarative event definition."""

    name: str
    description: str
    condition: EventConditionExpr

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "condition": canonical_expression_dict(self.condition),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EventDefinition":
        cond = expression_from_dict(data["condition"])
        if not isinstance(cond, EventConditionExpr):
            raise ProtocolValidationError("EventDefinition.condition must be an event_condition node.")
        return cls(
            name=str(data["name"]),
            description=str(data.get("description", "")),
            condition=cond,
        )


@dataclass(frozen=True)
class MeasurementHorizon:
    """Declarative measurement horizon."""

    name: str
    window: TimeWindowSpec
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "window": canonical_expression_dict(self.window),
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MeasurementHorizon":
        win = expression_from_dict(data["window"])
        if not isinstance(win, TimeWindowSpec):
            raise ProtocolValidationError("MeasurementHorizon.window must be a time_window node.")
        return cls(
            name=str(data["name"]),
            window=win,
            description=str(data.get("description", "")),
        )


@dataclass(frozen=True)
class OutcomeDefinition:
    """Declarative outcome measurement definition."""

    name: str
    description: str
    expression: ExpressionNode
    comparison_basis: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "expression": canonical_expression_dict(self.expression),
            "comparison_basis": self.comparison_basis,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OutcomeDefinition":
        return cls(
            name=str(data["name"]),
            description=str(data.get("description", "")),
            expression=expression_from_dict(data["expression"]),
            comparison_basis=str(data.get("comparison_basis", "")),
        )


@dataclass(frozen=True)
class ProtocolVersionRecord:
    """Version audit entry for an ExperimentProtocol."""

    version: int
    created_at: datetime
    protocol_fingerprint: str
    validation_status: str
    change_summary: str
    frozen: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "protocol_fingerprint": self.protocol_fingerprint,
            "validation_status": self.validation_status,
            "change_summary": self.change_summary,
            "frozen": self.frozen,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtocolVersionRecord":
        return cls(
            version=int(data["version"]),
            created_at=_parse_dt(data["created_at"]),
            protocol_fingerprint=str(data["protocol_fingerprint"]),
            validation_status=str(data["validation_status"]),
            change_summary=str(data.get("change_summary", "")),
            frozen=bool(data.get("frozen", False)),
        )


@dataclass(frozen=True)
class ProtocolValidationResult:
    """Detailed validation report for an ExperimentProtocol."""

    status: str
    is_valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    missing_required_fields: tuple[str, ...]
    expression_fingerprints: dict[str, str]
    unavailable_data_issues: tuple[str, ...]


@dataclass(frozen=True)
class ExperimentProtocol:
    """Immutable, versioned, question-agnostic experiment protocol."""

    protocol_id: str
    version: int
    question_id: str
    hypothesis_id: str | None = None
    objective: str = ""
    dataset_requirements: dict[str, Any] = field(default_factory=dict)
    dataset_id: str | None = None
    dataset_fingerprint: str | None = None
    population_selection: str = ""
    timeframe: str | None = None
    variable_definitions: tuple[VariableDefinition, ...] = ()
    operational_metric_definitions: tuple[OperationalMetricDefinition, ...] = ()
    event_definitions: tuple[EventDefinition, ...] = ()
    measurement_horizons: tuple[MeasurementHorizon, ...] = ()
    outcome_definitions: tuple[OutcomeDefinition, ...] = ()
    comparison_groups: tuple[str, ...] = ()
    controls_and_stratification: tuple[str, ...] = ()
    exclusion_criteria: tuple[str, ...] = ()
    missing_data_handling: str = ""
    statistical_requirements: dict[str, Any] = field(default_factory=dict)
    multiple_testing_plan: str = ""
    limitations_and_assumptions: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=_now_ist)
    protocol_fingerprint: str = ""
    frozen: bool = False
    validation_status: str = PROTOCOL_STATUS_DRAFT
    validation_errors: tuple[str, ...] = ()
    validation_warnings: tuple[str, ...] = ()
    version_history: tuple[ProtocolVersionRecord, ...] = ()
    parent_version: int | None = None

    def __post_init__(self) -> None:
        if not self.protocol_id.strip():
            raise ProtocolValidationError("protocol_id must not be empty.")
        if not self.question_id.strip():
            raise ProtocolValidationError("question_id must not be empty.")
        if self.version < 1:
            raise ProtocolValidationError("protocol version must be >= 1.")
        if self.validation_status not in VALID_PROTOCOL_STATUSES:
            raise ProtocolValidationError(f"Unsupported validation_status: {self.validation_status!r}")

    def canonical_spec_dict(self) -> dict[str, Any]:
        """Return canonical specification fields used for deterministic fingerprinting."""
        return {
            "protocol_id": self.protocol_id,
            "version": self.version,
            "question_id": self.question_id,
            "hypothesis_id": self.hypothesis_id,
            "objective": self.objective,
            "dataset_requirements": self.dataset_requirements,
            "dataset_id": self.dataset_id,
            "dataset_fingerprint": self.dataset_fingerprint,
            "population_selection": self.population_selection,
            "timeframe": self.timeframe,
            "variable_definitions": [v.to_dict() for v in self.variable_definitions],
            "operational_metric_definitions": [
                m.to_dict() for m in self.operational_metric_definitions
            ],
            "event_definitions": [e.to_dict() for e in self.event_definitions],
            "measurement_horizons": [h.to_dict() for h in self.measurement_horizons],
            "outcome_definitions": [o.to_dict() for o in self.outcome_definitions],
            "comparison_groups": list(self.comparison_groups),
            "controls_and_stratification": list(self.controls_and_stratification),
            "exclusion_criteria": list(self.exclusion_criteria),
            "missing_data_handling": self.missing_data_handling,
            "statistical_requirements": self.statistical_requirements,
            "multiple_testing_plan": self.multiple_testing_plan,
            "limitations_and_assumptions": list(self.limitations_and_assumptions),
            "parent_version": self.parent_version,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.canonical_spec_dict()
        payload.update({
            "created_at": self.created_at.isoformat(),
            "protocol_fingerprint": self.protocol_fingerprint,
            "frozen": self.frozen,
            "validation_status": self.validation_status,
            "validation_errors": list(self.validation_errors),
            "validation_warnings": list(self.validation_warnings),
            "version_history": [item.to_dict() for item in self.version_history],
        })
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExperimentProtocol":
        return cls(
            protocol_id=str(data["protocol_id"]),
            version=int(data["version"]),
            question_id=str(data["question_id"]),
            hypothesis_id=data.get("hypothesis_id"),
            objective=str(data.get("objective", "")),
            dataset_requirements=dict(data.get("dataset_requirements", {})),
            dataset_id=data.get("dataset_id"),
            dataset_fingerprint=data.get("dataset_fingerprint"),
            population_selection=str(data.get("population_selection", "")),
            timeframe=data.get("timeframe"),
            variable_definitions=tuple(
                VariableDefinition.from_dict(item)
                for item in data.get("variable_definitions", ())
            ),
            operational_metric_definitions=tuple(
                OperationalMetricDefinition.from_dict(item)
                for item in data.get("operational_metric_definitions", ())
            ),
            event_definitions=tuple(
                EventDefinition.from_dict(item)
                for item in data.get("event_definitions", ())
            ),
            measurement_horizons=tuple(
                MeasurementHorizon.from_dict(item)
                for item in data.get("measurement_horizons", ())
            ),
            outcome_definitions=tuple(
                OutcomeDefinition.from_dict(item)
                for item in data.get("outcome_definitions", ())
            ),
            comparison_groups=tuple(str(item) for item in data.get("comparison_groups", ())),
            controls_and_stratification=tuple(
                str(item) for item in data.get("controls_and_stratification", ())
            ),
            exclusion_criteria=tuple(str(item) for item in data.get("exclusion_criteria", ())),
            missing_data_handling=str(data.get("missing_data_handling", "")),
            statistical_requirements=dict(data.get("statistical_requirements", {})),
            multiple_testing_plan=str(data.get("multiple_testing_plan", "")),
            limitations_and_assumptions=tuple(
                str(item) for item in data.get("limitations_and_assumptions", ())
            ),
            created_at=_parse_dt(data["created_at"]),
            protocol_fingerprint=str(data.get("protocol_fingerprint", "")),
            frozen=bool(data.get("frozen", False)),
            validation_status=str(data.get("validation_status", PROTOCOL_STATUS_DRAFT)),
            validation_errors=tuple(str(item) for item in data.get("validation_errors", ())),
            validation_warnings=tuple(str(item) for item in data.get("validation_warnings", ())),
            version_history=tuple(
                ProtocolVersionRecord.from_dict(item)
                for item in data.get("version_history", ())
            ),
            parent_version=data.get("parent_version"),
        )


def compute_protocol_fingerprint(protocol: ExperimentProtocol) -> str:
    """Compute a deterministic SHA-256 hex digest of an ExperimentProtocol specification."""
    encoded = json.dumps(
        protocol.canonical_spec_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_protocol(
    protocol: ExperimentProtocol,
    *,
    dataset: ResearchDataset | None = None,
    is_draft: bool = False,
) -> ProtocolValidationResult:
    """Validate an ExperimentProtocol against structural, expression, and dataset rules."""
    errors: list[str] = []
    warnings: list[str] = []
    missing_required: list[str] = []
    expression_fingerprints: dict[str, str] = {}
    unavailable_issues: list[str] = []

    symbol = str(protocol.dataset_requirements.get("symbol", "NIFTY")).upper()
    if symbol not in SUPPORTED_RESEARCH_SYMBOLS:
        errors.append(
            f"Unsupported symbol {symbol!r}; supported symbols: {SUPPORTED_RESEARCH_SYMBOLS}."
        )

    if protocol.timeframe is not None and protocol.timeframe not in SUPPORTED_RESEARCH_TIMEFRAMES:
        errors.append(
            f"Unsupported timeframe {protocol.timeframe!r}; supported: {SUPPORTED_RESEARCH_TIMEFRAMES}."
        )

    req_tf = protocol.dataset_requirements.get("timeframe")
    if req_tf is not None and protocol.timeframe is not None and req_tf != protocol.timeframe:
        errors.append(
            f"Contradictory timeframe: protocol.timeframe={protocol.timeframe!r} vs dataset_requirements.timeframe={req_tf!r}."
        )

    if dataset is not None:
        if protocol.dataset_id and dataset.dataset_id != protocol.dataset_id:
            errors.append(
                f"Dataset ID mismatch: protocol expects {protocol.dataset_id!r}, got {dataset.dataset_id!r}."
            )
        if protocol.dataset_fingerprint and dataset.sha256_fingerprint != protocol.dataset_fingerprint:
            errors.append("Dataset SHA-256 fingerprint does not match protocol.dataset_fingerprint.")
        if protocol.timeframe and dataset.timeframe != protocol.timeframe:
            errors.append(
                f"Dataset timeframe {dataset.timeframe!r} does not match protocol timeframe {protocol.timeframe!r}."
            )
        if dataset.symbol.upper() != symbol:
            errors.append(
                f"Dataset symbol {dataset.symbol!r} does not match protocol symbol {symbol!r}."
            )

    declared_vars: dict[str, str] = {}
    referenced_fields: set[str] = set()

    for var in protocol.variable_definitions:
        if var.name in declared_vars:
            errors.append(f"Duplicate variable definition: {var.name!r}.")
        res = validate_expression(var.expression, declared_variables=declared_vars)
        expression_fingerprints[f"variable:{var.name}"] = compute_expression_fingerprint(
            var.expression
        )
        errors.extend(f"variable[{var.name}]: {e}" for e in res.errors)
        warnings.extend(f"variable[{var.name}]: {w}" for w in res.warnings)
        referenced_fields.update(res.referenced_fields)
        referenced_fields.update(var.required_fields)
        declared_vars[var.name] = var.value_type

    for metric in protocol.operational_metric_definitions:
        res = validate_expression(metric.expression, declared_variables=declared_vars)
        expression_fingerprints[f"metric:{metric.name}"] = compute_expression_fingerprint(
            metric.expression
        )
        errors.extend(f"metric[{metric.name}]: {e}" for e in res.errors)
        warnings.extend(f"metric[{metric.name}]: {w}" for w in res.warnings)
        referenced_fields.update(res.referenced_fields)

    for event in protocol.event_definitions:
        res = validate_expression(event.condition, declared_variables=declared_vars)
        expression_fingerprints[f"event:{event.name}"] = compute_expression_fingerprint(
            event.condition
        )
        errors.extend(f"event[{event.name}]: {e}" for e in res.errors)
        warnings.extend(f"event[{event.name}]: {w}" for w in res.warnings)
        referenced_fields.update(res.referenced_fields)

    for horizon in protocol.measurement_horizons:
        res = validate_expression(horizon.window, declared_variables=declared_vars)
        expression_fingerprints[f"horizon:{horizon.name}"] = compute_expression_fingerprint(
            horizon.window
        )
        errors.extend(f"horizon[{horizon.name}]: {e}" for e in res.errors)
        warnings.extend(f"horizon[{horizon.name}]: {w}" for w in res.warnings)

    for outcome in protocol.outcome_definitions:
        res = validate_expression(outcome.expression, declared_variables=declared_vars)
        expression_fingerprints[f"outcome:{outcome.name}"] = compute_expression_fingerprint(
            outcome.expression
        )
        errors.extend(f"outcome[{outcome.name}]: {e}" for e in res.errors)
        warnings.extend(f"outcome[{outcome.name}]: {w}" for w in res.warnings)
        referenced_fields.update(res.referenced_fields)

    # Check NIFTY volume unavailability
    dataset_has_unavailable_volume = (
        dataset is not None
        and any(bar.volume_status == VOLUME_UNAVAILABLE for bar in dataset.bars)
    )
    requires_volume = (
        bool(protocol.dataset_requirements.get("require_volume"))
        or "volume" in referenced_fields
    )
    if requires_volume and (symbol == "NIFTY" or dataset_has_unavailable_volume):
        msg = (
            "Protocol requires 'volume', which is VOLUME_UNAVAILABLE for NIFTY index bars."
        )
        unavailable_issues.append(msg)
        errors.append(msg)

    # Check required fields for a complete, runnable protocol
    if not protocol.objective.strip():
        missing_required.append("objective")
    if not protocol.timeframe:
        missing_required.append("timeframe")
    if not protocol.population_selection.strip():
        missing_required.append("population_selection")
    if not protocol.missing_data_handling.strip():
        missing_required.append("missing_data_handling")
    if not protocol.operational_metric_definitions and not protocol.outcome_definitions:
        missing_required.append("operational_metric_definitions_or_outcome_definitions")
    if protocol.event_definitions and not protocol.measurement_horizons:
        missing_required.append("measurement_horizons")
    if not protocol.statistical_requirements:
        missing_required.append("statistical_requirements")

    if errors:
        status = PROTOCOL_STATUS_INVALID
    elif missing_required:
        status = PROTOCOL_STATUS_DRAFT if is_draft else PROTOCOL_STATUS_INCOMPLETE
    else:
        status = PROTOCOL_STATUS_VALID

    return ProtocolValidationResult(
        status=status,
        is_valid=(status == PROTOCOL_STATUS_VALID),
        errors=tuple(errors),
        warnings=tuple(warnings),
        missing_required_fields=tuple(missing_required),
        expression_fingerprints=expression_fingerprints,
        unavailable_data_issues=tuple(unavailable_issues),
    )


class ExperimentProtocolManager:
    """Manages versioned, immutable ExperimentProtocols in a workspace store."""

    def __init__(self, store: Any, *, clock: Any = _now_ist) -> None:
        self._store = store
        self._clock = clock

    def create_protocol(
        self,
        *,
        question_id: str,
        hypothesis_id: str | None = None,
        objective: str = "",
        dataset_requirements: Mapping[str, Any] | None = None,
        dataset_id: str | None = None,
        dataset_fingerprint: str | None = None,
        population_selection: str = "",
        timeframe: str | None = None,
        variable_definitions: tuple[VariableDefinition, ...] = (),
        operational_metric_definitions: tuple[OperationalMetricDefinition, ...] = (),
        event_definitions: tuple[EventDefinition, ...] = (),
        measurement_horizons: tuple[MeasurementHorizon, ...] = (),
        outcome_definitions: tuple[OutcomeDefinition, ...] = (),
        comparison_groups: tuple[str, ...] = (),
        controls_and_stratification: tuple[str, ...] = (),
        exclusion_criteria: tuple[str, ...] = (),
        missing_data_handling: str = "",
        statistical_requirements: Mapping[str, Any] | None = None,
        multiple_testing_plan: str = "",
        limitations_and_assumptions: tuple[str, ...] = (),
        protocol_id: str | None = None,
        is_draft: bool = True,
        freeze: bool = False,
        dataset: ResearchDataset | None = None,
    ) -> ExperimentProtocol:
        now = _parse_dt(self._clock())
        pid = protocol_id or f"proto_{uuid4().hex[:12]}"
        with self._store.transaction():
            questions = {q.question_id: q for q in self._store.load_all()}
            if question_id not in questions:
                raise QuestionNotFoundError(f"Unknown question_id: {question_id!r}")
            if hypothesis_id is not None:
                hyps = {h.hypothesis_id: h for h in self._store.load_hypotheses()}
                if hypothesis_id not in hyps:
                    raise HypothesisNotFoundError(f"Unknown hypothesis_id: {hypothesis_id!r}")
            all_protocols = self._store.load_protocols()
            if any(p.protocol_id == pid for p in all_protocols):
                raise ProtocolValidationError(f"Duplicate protocol_id: {pid!r}")

            draft = ExperimentProtocol(
                protocol_id=pid,
                version=1,
                question_id=question_id,
                hypothesis_id=hypothesis_id,
                objective=objective,
                dataset_requirements=dict(dataset_requirements or {}),
                dataset_id=dataset_id,
                dataset_fingerprint=dataset_fingerprint,
                population_selection=population_selection,
                timeframe=timeframe,
                variable_definitions=tuple(variable_definitions),
                operational_metric_definitions=tuple(operational_metric_definitions),
                event_definitions=tuple(event_definitions),
                measurement_horizons=tuple(measurement_horizons),
                outcome_definitions=tuple(outcome_definitions),
                comparison_groups=tuple(comparison_groups),
                controls_and_stratification=tuple(controls_and_stratification),
                exclusion_criteria=tuple(exclusion_criteria),
                missing_data_handling=missing_data_handling,
                statistical_requirements=dict(statistical_requirements or {}),
                multiple_testing_plan=multiple_testing_plan,
                limitations_and_assumptions=tuple(limitations_and_assumptions),
                created_at=now,
            )
            validation = validate_protocol(draft, dataset=dataset, is_draft=is_draft and not freeze)
            if freeze and not validation.is_valid:
                raise ProtocolValidationError(
                    f"Cannot freeze protocol with status {validation.status}: {validation.errors or validation.missing_required_fields}"
                )
            fingerprint = compute_protocol_fingerprint(draft)
            version_record = ProtocolVersionRecord(
                version=1,
                created_at=now,
                protocol_fingerprint=fingerprint,
                validation_status=validation.status,
                change_summary="Initial protocol created",
                frozen=freeze,
            )
            protocol = replace(
                draft,
                protocol_fingerprint=fingerprint,
                frozen=freeze,
                validation_status=validation.status,
                validation_errors=validation.errors,
                validation_warnings=validation.warnings,
                version_history=(version_record,),
            )
            all_protocols.append(protocol)
            self._store.save_protocols(all_protocols)
            self._store.append_history(
                QuestionHistoryEvent(
                    event_id=f"evt_{uuid4().hex[:12]}",
                    question_id=question_id,
                    event_type="protocol_created",
                    timestamp=now,
                    summary=f"Created protocol {pid} v1 (status={validation.status}, frozen={freeze})",
                    changed_fields=("protocol_id",),
                )
            )
            return protocol

    def freeze_protocol(
        self,
        protocol_id: str,
        *,
        version: int | None = None,
        dataset: ResearchDataset | None = None,
    ) -> ExperimentProtocol:
        now = _parse_dt(self._clock())
        with self._store.transaction():
            all_protocols = self._store.load_protocols()
            idx, target = self._find_protocol_index(all_protocols, protocol_id, version)
            if target.frozen:
                return target
            validation = validate_protocol(target, dataset=dataset, is_draft=False)
            if not validation.is_valid:
                raise ProtocolValidationError(
                    f"Cannot freeze protocol with status {validation.status}: "
                    f"errors={validation.errors}, missing={validation.missing_required_fields}"
                )
            fingerprint = compute_protocol_fingerprint(target)
            frozen_record = ProtocolVersionRecord(
                version=target.version,
                created_at=now,
                protocol_fingerprint=fingerprint,
                validation_status=validation.status,
                change_summary=f"Frozen version {target.version}",
                frozen=True,
            )
            updated = replace(
                target,
                protocol_fingerprint=fingerprint,
                frozen=True,
                validation_status=validation.status,
                validation_errors=validation.errors,
                validation_warnings=validation.warnings,
                version_history=target.version_history + (frozen_record,),
            )
            all_protocols[idx] = updated
            self._store.save_protocols(all_protocols)
            self._store.append_history(
                QuestionHistoryEvent(
                    event_id=f"evt_{uuid4().hex[:12]}",
                    question_id=updated.question_id,
                    event_type="protocol_frozen",
                    timestamp=now,
                    summary=f"Froze protocol {protocol_id} v{updated.version} ({fingerprint[:12]})",
                    changed_fields=("frozen",),
                )
            )
            return updated

    def revise_protocol(
        self,
        protocol_id: str,
        *,
        version: int | None = None,
        change_summary: str = "Revised protocol",
        allow_new_version: bool = False,
        dataset: ResearchDataset | None = None,
        is_draft: bool = True,
        **updates: Any,
    ) -> ExperimentProtocol:
        now = _parse_dt(self._clock())
        with self._store.transaction():
            all_protocols = self._store.load_protocols()
            idx, target = self._find_protocol_index(all_protocols, protocol_id, version)
            if target.frozen and not allow_new_version:
                raise ImmutableProtocolError(
                    f"Protocol {protocol_id!r} v{target.version} is frozen and immutable; "
                    "pass allow_new_version=True to create a new version."
                )

            if target.frozen:
                max_version = max(
                    p.version for p in all_protocols if p.protocol_id == protocol_id
                )
                new_version = max_version + 1
                candidate = replace(
                    target,
                    **updates,
                    version=new_version,
                    created_at=now,
                    frozen=False,
                    parent_version=target.version,
                )
                validation = validate_protocol(candidate, dataset=dataset, is_draft=is_draft)
                fingerprint = compute_protocol_fingerprint(candidate)
                record = ProtocolVersionRecord(
                    version=new_version,
                    created_at=now,
                    protocol_fingerprint=fingerprint,
                    validation_status=validation.status,
                    change_summary=change_summary,
                    frozen=False,
                )
                revised = replace(
                    candidate,
                    protocol_fingerprint=fingerprint,
                    validation_status=validation.status,
                    validation_errors=validation.errors,
                    validation_warnings=validation.warnings,
                    version_history=target.version_history + (record,),
                )
                all_protocols.append(revised)
                event_type = "protocol_version_created"
            else:
                candidate = replace(target, **updates)
                validation = validate_protocol(candidate, dataset=dataset, is_draft=is_draft)
                fingerprint = compute_protocol_fingerprint(candidate)
                record = ProtocolVersionRecord(
                    version=target.version,
                    created_at=now,
                    protocol_fingerprint=fingerprint,
                    validation_status=validation.status,
                    change_summary=change_summary,
                    frozen=False,
                )
                revised = replace(
                    candidate,
                    protocol_fingerprint=fingerprint,
                    validation_status=validation.status,
                    validation_errors=validation.errors,
                    validation_warnings=validation.warnings,
                    version_history=target.version_history + (record,),
                )
                all_protocols[idx] = revised
                event_type = "protocol_updated"

            self._store.save_protocols(all_protocols)
            self._store.append_history(
                QuestionHistoryEvent(
                    event_id=f"evt_{uuid4().hex[:12]}",
                    question_id=revised.question_id,
                    event_type=event_type,
                    timestamp=now,
                    summary=f"{event_type} {protocol_id} v{revised.version}: {change_summary}",
                    changed_fields=tuple(sorted(updates.keys())),
                )
            )
            return revised

    def get_protocol(
        self, protocol_id: str, *, version: int | None = None
    ) -> ExperimentProtocol:
        all_protocols = self._store.load_protocols()
        _, target = self._find_protocol_index(all_protocols, protocol_id, version)
        return target

    def list_protocols(
        self,
        *,
        question_id: str | None = None,
        hypothesis_id: str | None = None,
    ) -> list[ExperimentProtocol]:
        items = self._store.load_protocols()
        if question_id is not None:
            items = [p for p in items if p.question_id == question_id]
        if hypothesis_id is not None:
            items = [p for p in items if p.hypothesis_id == hypothesis_id]
        return sorted(items, key=lambda p: (p.protocol_id, p.version))

    @staticmethod
    def _find_protocol_index(
        protocols: list[ExperimentProtocol],
        protocol_id: str,
        version: int | None,
    ) -> tuple[int, ExperimentProtocol]:
        matches = [
            (idx, proto)
            for idx, proto in enumerate(protocols)
            if proto.protocol_id == protocol_id
        ]
        if not matches:
            raise ProtocolNotFoundError(f"Unknown protocol_id: {protocol_id!r}")
        if version is None:
            return max(matches, key=lambda pair: pair[1].version)
        for idx, proto in matches:
            if proto.version == version:
                return idx, proto
        raise ProtocolNotFoundError(f"Unknown protocol {protocol_id!r} version {version}.")


__all__ = [
    "EventDefinition",
    "ExperimentProtocol",
    "ExperimentProtocolManager",
    "MeasurementHorizon",
    "OperationalMetricDefinition",
    "PROTOCOL_STATUS_DRAFT",
    "PROTOCOL_STATUS_INCOMPLETE",
    "PROTOCOL_STATUS_INVALID",
    "PROTOCOL_STATUS_VALID",
    "OutcomeDefinition",
    "ProtocolValidationResult",
    "ProtocolVersionRecord",
    "VALID_PROTOCOL_STATUSES",
    "VariableDefinition",
    "compute_protocol_fingerprint",
    "validate_protocol",
]
