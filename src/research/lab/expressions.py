"""Safe, declarative AST/operator expressions for L7.3 experiment protocols.

No eval(), exec(), or arbitrary Python code execution is ever permitted.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Union

from src.research.lab.exceptions import ExpressionValidationError

EXPRESSION_SCHEMA_VERSION = 1

TYPE_NUMERIC = "NUMERIC"
TYPE_BOOLEAN = "BOOLEAN"
TYPE_STRING = "STRING"
TYPE_TIMESTAMP = "TIMESTAMP"
TYPE_SERIES = "SERIES"
TYPE_ANY = "ANY"

VALID_EXPRESSION_TYPES = frozenset({
    TYPE_NUMERIC,
    TYPE_BOOLEAN,
    TYPE_STRING,
    TYPE_TIMESTAMP,
    TYPE_SERIES,
    TYPE_ANY,
})

ARITHMETIC_OPERATORS = frozenset({"add", "sub", "mul", "div", "abs", "neg", "pct_change"})
UNARY_ARITHMETIC_OPERATORS = frozenset({"abs", "neg"})
COMPARISON_OPERATORS = frozenset({"eq", "ne", "gt", "gte", "lt", "lte"})
ORDERED_COMPARISON_OPERATORS = frozenset({"gt", "gte", "lt", "lte"})
BOOLEAN_OPERATORS = frozenset({"and", "or", "not"})
AGGREGATION_OPERATORS = frozenset({
    "mean",
    "median",
    "sum",
    "min",
    "max",
    "std",
    "count",
    "first",
    "last",
})
MISSING_VALUE_POLICIES = frozenset({
    "drop",
    "propagate",
    "default",
    "error",
    "require_available",
})
TIME_WINDOW_UNITS = frozenset({"minutes", "bars", "session_clock", "sessions"})
FIELD_SOURCES = frozenset({"bar", "variable", "metric", "context"})

STANDARD_BAR_FIELD_TYPES: dict[str, str] = {
    "open": TYPE_NUMERIC,
    "high": TYPE_NUMERIC,
    "low": TYPE_NUMERIC,
    "close": TYPE_NUMERIC,
    "volume": TYPE_NUMERIC,
    "volume_status": TYPE_STRING,
    "bar_timestamp": TYPE_TIMESTAMP,
    "is_complete": TYPE_BOOLEAN,
    "symbol": TYPE_STRING,
    "timeframe": TYPE_STRING,
    "source": TYPE_STRING,
}


@dataclass(frozen=True)
class FieldRef:
    """Reference to a market-bar field, declared variable, or metric."""

    name: str
    source: str = "bar"
    value_type: str = TYPE_NUMERIC
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class LiteralValue:
    """Typed constant literal value."""

    value: int | float | Decimal | str | bool | None
    value_type: str = TYPE_NUMERIC
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class ArithmeticExpr:
    """Allowlisted arithmetic operation."""

    op: str
    operands: tuple["ExpressionNode", ...]
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class ComparisonExpr:
    """Allowlisted comparison operation producing a BOOLEAN."""

    op: str
    left: "ExpressionNode"
    right: "ExpressionNode"
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class BooleanExpr:
    """Allowlisted boolean logic operation."""

    op: str
    operands: tuple["ExpressionNode", ...]
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class ConditionalExpr:
    """Typed if/then/else conditional expression."""

    condition: "ExpressionNode"
    if_true: "ExpressionNode"
    if_false: "ExpressionNode"
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class AggregateExpr:
    """Allowlisted aggregation over a target expression."""

    op: str
    target: "ExpressionNode"
    group_by: tuple[str, ...] = ()
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class GroupingSpec:
    """Declarative grouping keys."""

    keys: tuple[str, ...]
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class TimeWindowSpec:
    """Declarative time-window specification."""

    unit: str
    length: int | None = None
    start_time: str | None = None
    end_time: str | None = None
    offset: int = 0
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class EventConditionExpr:
    """Declarative event condition with optional time window."""

    name: str
    predicate: "ExpressionNode"
    window: TimeWindowSpec | None = None
    expression_version: int = EXPRESSION_SCHEMA_VERSION


@dataclass(frozen=True)
class MissingValueExpr:
    """Explicit missing-value handling wrapper."""

    target: "ExpressionNode"
    policy: str = "drop"
    default_value: LiteralValue | None = None
    expression_version: int = EXPRESSION_SCHEMA_VERSION


ExpressionNode = Union[
    FieldRef,
    LiteralValue,
    ArithmeticExpr,
    ComparisonExpr,
    BooleanExpr,
    ConditionalExpr,
    AggregateExpr,
    GroupingSpec,
    TimeWindowSpec,
    EventConditionExpr,
    MissingValueExpr,
]


@dataclass(frozen=True)
class ExpressionValidationResult:
    """Structured result of validating a declarative expression."""

    is_valid: bool
    inferred_type: str | None
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    referenced_fields: tuple[str, ...]


def _serialize_literal(value: Any) -> Any:
    if isinstance(value, Decimal):
        return {"__decimal__": str(value)}
    return value


def _deserialize_literal(value: Any) -> Any:
    if isinstance(value, Mapping) and set(value.keys()) == {"__decimal__"}:
        return Decimal(str(value["__decimal__"]))
    return value


def canonical_expression_dict(node: ExpressionNode) -> dict[str, Any]:
    """Return a deterministic, JSON-serializable dictionary for an expression AST."""
    if isinstance(node, FieldRef):
        return {
            "node_type": "field_ref",
            "expression_version": node.expression_version,
            "name": node.name,
            "source": node.source,
            "value_type": node.value_type,
        }
    if isinstance(node, LiteralValue):
        return {
            "node_type": "literal",
            "expression_version": node.expression_version,
            "value": _serialize_literal(node.value),
            "value_type": node.value_type,
        }
    if isinstance(node, ArithmeticExpr):
        return {
            "node_type": "arithmetic",
            "expression_version": node.expression_version,
            "op": node.op,
            "operands": [canonical_expression_dict(op) for op in node.operands],
        }
    if isinstance(node, ComparisonExpr):
        return {
            "node_type": "comparison",
            "expression_version": node.expression_version,
            "op": node.op,
            "left": canonical_expression_dict(node.left),
            "right": canonical_expression_dict(node.right),
        }
    if isinstance(node, BooleanExpr):
        return {
            "node_type": "boolean",
            "expression_version": node.expression_version,
            "op": node.op,
            "operands": [canonical_expression_dict(op) for op in node.operands],
        }
    if isinstance(node, ConditionalExpr):
        return {
            "node_type": "conditional",
            "expression_version": node.expression_version,
            "condition": canonical_expression_dict(node.condition),
            "if_true": canonical_expression_dict(node.if_true),
            "if_false": canonical_expression_dict(node.if_false),
        }
    if isinstance(node, AggregateExpr):
        return {
            "node_type": "aggregate",
            "expression_version": node.expression_version,
            "op": node.op,
            "target": canonical_expression_dict(node.target),
            "group_by": list(node.group_by),
        }
    if isinstance(node, GroupingSpec):
        return {
            "node_type": "grouping",
            "expression_version": node.expression_version,
            "keys": list(node.keys),
        }
    if isinstance(node, TimeWindowSpec):
        return {
            "node_type": "time_window",
            "expression_version": node.expression_version,
            "unit": node.unit,
            "length": node.length,
            "start_time": node.start_time,
            "end_time": node.end_time,
            "offset": node.offset,
        }
    if isinstance(node, EventConditionExpr):
        return {
            "node_type": "event_condition",
            "expression_version": node.expression_version,
            "name": node.name,
            "predicate": canonical_expression_dict(node.predicate),
            "window": canonical_expression_dict(node.window) if node.window is not None else None,
        }
    if isinstance(node, MissingValueExpr):
        return {
            "node_type": "missing_value",
            "expression_version": node.expression_version,
            "target": canonical_expression_dict(node.target),
            "policy": node.policy,
            "default_value": (
                canonical_expression_dict(node.default_value)
                if node.default_value is not None
                else None
            ),
        }
    raise ExpressionValidationError(f"Unsupported expression node type: {type(node).__name__}")


def compute_expression_fingerprint(node: ExpressionNode) -> str:
    """Compute a deterministic SHA-256 hex fingerprint for an expression AST."""
    payload = canonical_expression_dict(node)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def expression_from_dict(data: Mapping[str, Any]) -> ExpressionNode:
    """Reconstruct a typed ExpressionNode from a serialized dictionary."""
    if not isinstance(data, Mapping):
        raise ExpressionValidationError("Expression payload must be a mapping; raw code strings are forbidden.")
    node_type = data.get("node_type")
    version = int(data.get("expression_version", EXPRESSION_SCHEMA_VERSION))
    if version != EXPRESSION_SCHEMA_VERSION:
        raise ExpressionValidationError(f"Unsupported expression_version: {version}")

    if node_type == "field_ref":
        return FieldRef(
            name=str(data["name"]),
            source=str(data.get("source", "bar")),
            value_type=str(data.get("value_type", TYPE_NUMERIC)),
            expression_version=version,
        )
    if node_type == "literal":
        return LiteralValue(
            value=_deserialize_literal(data.get("value")),
            value_type=str(data.get("value_type", TYPE_NUMERIC)),
            expression_version=version,
        )
    if node_type == "arithmetic":
        return ArithmeticExpr(
            op=str(data["op"]),
            operands=tuple(expression_from_dict(item) for item in data.get("operands", ())),
            expression_version=version,
        )
    if node_type == "comparison":
        return ComparisonExpr(
            op=str(data["op"]),
            left=expression_from_dict(data["left"]),
            right=expression_from_dict(data["right"]),
            expression_version=version,
        )
    if node_type == "boolean":
        return BooleanExpr(
            op=str(data["op"]),
            operands=tuple(expression_from_dict(item) for item in data.get("operands", ())),
            expression_version=version,
        )
    if node_type == "conditional":
        return ConditionalExpr(
            condition=expression_from_dict(data["condition"]),
            if_true=expression_from_dict(data["if_true"]),
            if_false=expression_from_dict(data["if_false"]),
            expression_version=version,
        )
    if node_type == "aggregate":
        return AggregateExpr(
            op=str(data["op"]),
            target=expression_from_dict(data["target"]),
            group_by=tuple(str(item) for item in data.get("group_by", ())),
            expression_version=version,
        )
    if node_type == "grouping":
        return GroupingSpec(
            keys=tuple(str(item) for item in data.get("keys", ())),
            expression_version=version,
        )
    if node_type == "time_window":
        return TimeWindowSpec(
            unit=str(data["unit"]),
            length=data.get("length"),
            start_time=data.get("start_time"),
            end_time=data.get("end_time"),
            offset=int(data.get("offset", 0)),
            expression_version=version,
        )
    if node_type == "event_condition":
        window_raw = data.get("window")
        window = expression_from_dict(window_raw) if window_raw is not None else None
        if window is not None and not isinstance(window, TimeWindowSpec):
            raise ExpressionValidationError("event_condition.window must be a time_window node")
        return EventConditionExpr(
            name=str(data["name"]),
            predicate=expression_from_dict(data["predicate"]),
            window=window,
            expression_version=version,
        )
    if node_type == "missing_value":
        default_raw = data.get("default_value")
        default_node = expression_from_dict(default_raw) if default_raw is not None else None
        if default_node is not None and not isinstance(default_node, LiteralValue):
            raise ExpressionValidationError("missing_value.default_value must be a literal node")
        return MissingValueExpr(
            target=expression_from_dict(data["target"]),
            policy=str(data.get("policy", "drop")),
            default_value=default_node,
            expression_version=version,
        )
    raise ExpressionValidationError(f"Unsupported or disallowed expression node_type: {node_type!r}")


def _validate_node(
    node: Any,
    *,
    allowed_fields: Mapping[str, str],
    declared_variables: Mapping[str, str],
    errors: list[str],
    warnings: list[str],
    referenced_fields: set[str],
) -> str | None:
    if isinstance(node, str):
        errors.append("Raw string expressions are forbidden; use declarative ExpressionNode ASTs.")
        return None
    if not isinstance(
        node,
        (
            FieldRef,
            LiteralValue,
            ArithmeticExpr,
            ComparisonExpr,
            BooleanExpr,
            ConditionalExpr,
            AggregateExpr,
            GroupingSpec,
            TimeWindowSpec,
            EventConditionExpr,
            MissingValueExpr,
        ),
    ):
        errors.append(f"Unsupported expression node type: {type(node).__name__}")
        return None

    if node.expression_version != EXPRESSION_SCHEMA_VERSION:
        errors.append(f"Unsupported expression_version: {node.expression_version}")

    if isinstance(node, FieldRef):
        if not node.name.strip():
            errors.append("FieldRef.name must not be empty.")
            return None
        if node.source not in FIELD_SOURCES:
            errors.append(f"Unsupported FieldRef.source: {node.source!r}")
            return None
        if node.value_type not in VALID_EXPRESSION_TYPES:
            errors.append(f"Unsupported FieldRef.value_type: {node.value_type!r}")
            return None
        referenced_fields.add(node.name)
        if node.source == "bar":
            expected_type = allowed_fields.get(node.name)
            if expected_type is None:
                errors.append(f"Unknown bar field referenced: {node.name!r}")
                return None
            if node.value_type != expected_type and node.value_type != TYPE_ANY:
                errors.append(
                    f"Field {node.name!r} has type {expected_type}, not {node.value_type}."
                )
            return expected_type
        if node.source == "variable":
            if node.name in declared_variables:
                return declared_variables[node.name]
            warnings.append(f"Variable {node.name!r} is not pre-declared in variable_definitions.")
        return node.value_type

    if isinstance(node, LiteralValue):
        if node.value_type not in VALID_EXPRESSION_TYPES:
            errors.append(f"Unsupported LiteralValue.value_type: {node.value_type!r}")
            return None
        if node.value_type == TYPE_NUMERIC:
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float, Decimal)):
                errors.append(f"LiteralValue expected numeric value, got {type(node.value).__name__}.")
            elif isinstance(node.value, float) and not math.isfinite(node.value):
                errors.append("LiteralValue numeric float must be finite.")
        elif node.value_type == TYPE_BOOLEAN and not isinstance(node.value, bool):
            errors.append("LiteralValue expected boolean value.")
        elif node.value_type == TYPE_STRING and not isinstance(node.value, str):
            errors.append("LiteralValue expected string value.")
        return node.value_type

    if isinstance(node, ArithmeticExpr):
        if node.op not in ARITHMETIC_OPERATORS:
            errors.append(f"Unsupported arithmetic operator: {node.op!r}")
            return None
        if node.op in UNARY_ARITHMETIC_OPERATORS:
            if len(node.operands) != 1:
                errors.append(f"Arithmetic operator {node.op!r} requires exactly 1 operand.")
        elif len(node.operands) < 2:
            errors.append(f"Arithmetic operator {node.op!r} requires at least 2 operands.")
        for idx, operand in enumerate(node.operands):
            op_type = _validate_node(
                operand,
                allowed_fields=allowed_fields,
                declared_variables=declared_variables,
                errors=errors,
                warnings=warnings,
                referenced_fields=referenced_fields,
            )
            if op_type is not None and op_type not in (TYPE_NUMERIC, TYPE_ANY):
                errors.append(
                    f"Arithmetic operator {node.op!r} operand {idx} must be NUMERIC, got {op_type}."
                )
            if (
                node.op == "div"
                and idx > 0
                and isinstance(operand, LiteralValue)
                and operand.value in (0, 0.0, Decimal("0"))
            ):
                errors.append("Division by literal zero is not allowed.")
        return TYPE_NUMERIC

    if isinstance(node, ComparisonExpr):
        if node.op not in COMPARISON_OPERATORS:
            errors.append(f"Unsupported comparison operator: {node.op!r}")
            return None
        left_type = _validate_node(
            node.left,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        right_type = _validate_node(
            node.right,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        if left_type and right_type and TYPE_ANY not in (left_type, right_type):
            if left_type != right_type:
                errors.append(
                    f"Comparison {node.op!r} type mismatch: {left_type} vs {right_type}."
                )
            elif node.op in ORDERED_COMPARISON_OPERATORS and left_type == TYPE_BOOLEAN:
                errors.append(f"Ordered comparison {node.op!r} is not valid for BOOLEAN values.")
        return TYPE_BOOLEAN

    if isinstance(node, BooleanExpr):
        if node.op not in BOOLEAN_OPERATORS:
            errors.append(f"Unsupported boolean operator: {node.op!r}")
            return None
        if node.op == "not" and len(node.operands) != 1:
            errors.append("Boolean operator 'not' requires exactly 1 operand.")
        elif node.op in ("and", "or") and len(node.operands) < 2:
            errors.append(f"Boolean operator {node.op!r} requires at least 2 operands.")
        for idx, operand in enumerate(node.operands):
            op_type = _validate_node(
                operand,
                allowed_fields=allowed_fields,
                declared_variables=declared_variables,
                errors=errors,
                warnings=warnings,
                referenced_fields=referenced_fields,
            )
            if op_type is not None and op_type not in (TYPE_BOOLEAN, TYPE_ANY):
                errors.append(
                    f"Boolean operator {node.op!r} operand {idx} must be BOOLEAN, got {op_type}."
                )
        return TYPE_BOOLEAN

    if isinstance(node, ConditionalExpr):
        cond_type = _validate_node(
            node.condition,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        true_type = _validate_node(
            node.if_true,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        false_type = _validate_node(
            node.if_false,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        if cond_type is not None and cond_type not in (TYPE_BOOLEAN, TYPE_ANY):
            errors.append(f"Conditional condition must be BOOLEAN, got {cond_type}.")
        if true_type and false_type and TYPE_ANY not in (true_type, false_type):
            if true_type != false_type:
                errors.append(
                    f"Conditional branches must have matching types, got {true_type} and {false_type}."
                )
        return true_type or false_type

    if isinstance(node, AggregateExpr):
        if node.op not in AGGREGATION_OPERATORS:
            errors.append(f"Unsupported aggregation operator: {node.op!r}")
            return None
        target_type = _validate_node(
            node.target,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        if node.op in {"mean", "median", "sum", "std"} and target_type not in (
            None,
            TYPE_NUMERIC,
            TYPE_ANY,
        ):
            errors.append(
                f"Numeric aggregation {node.op!r} requires NUMERIC target, got {target_type}."
            )
        return TYPE_NUMERIC if node.op in {"mean", "median", "sum", "std", "count"} else target_type

    if isinstance(node, GroupingSpec):
        if not node.keys:
            errors.append("GroupingSpec.keys must not be empty.")
        return TYPE_SERIES

    if isinstance(node, TimeWindowSpec):
        if node.unit not in TIME_WINDOW_UNITS:
            errors.append(f"Unsupported TimeWindowSpec.unit: {node.unit!r}")
        if node.unit in {"minutes", "bars", "sessions"}:
            if node.length is None or node.length <= 0:
                errors.append(f"TimeWindowSpec with unit {node.unit!r} requires positive length.")
        if node.unit == "session_clock" and (not node.start_time or not node.end_time):
            errors.append("TimeWindowSpec with unit 'session_clock' requires start_time and end_time.")
        return TYPE_SERIES

    if isinstance(node, EventConditionExpr):
        if not node.name.strip():
            errors.append("EventConditionExpr.name must not be empty.")
        pred_type = _validate_node(
            node.predicate,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        if pred_type is not None and pred_type not in (TYPE_BOOLEAN, TYPE_ANY):
            errors.append(f"EventConditionExpr.predicate must be BOOLEAN, got {pred_type}.")
        if node.window is not None:
            _validate_node(
                node.window,
                allowed_fields=allowed_fields,
                declared_variables=declared_variables,
                errors=errors,
                warnings=warnings,
                referenced_fields=referenced_fields,
            )
        return TYPE_BOOLEAN

    if isinstance(node, MissingValueExpr):
        if node.policy not in MISSING_VALUE_POLICIES:
            errors.append(f"Unsupported missing-value policy: {node.policy!r}")
        target_type = _validate_node(
            node.target,
            allowed_fields=allowed_fields,
            declared_variables=declared_variables,
            errors=errors,
            warnings=warnings,
            referenced_fields=referenced_fields,
        )
        if node.policy == "default":
            if node.default_value is None:
                errors.append("MissingValueExpr with policy 'default' requires default_value.")
            else:
                def_type = _validate_node(
                    node.default_value,
                    allowed_fields=allowed_fields,
                    declared_variables=declared_variables,
                    errors=errors,
                    warnings=warnings,
                    referenced_fields=referenced_fields,
                )
                if target_type and def_type and TYPE_ANY not in (target_type, def_type):
                    if target_type != def_type:
                        errors.append(
                            f"MissingValueExpr default_value type {def_type} does not match target {target_type}."
                        )
        return target_type

    return None


def validate_expression(
    node: ExpressionNode,
    *,
    allowed_fields: Mapping[str, str] | None = None,
    declared_variables: Mapping[str, str] | None = None,
) -> ExpressionValidationResult:
    """Validate an expression AST for allowlisted operators, types, and field safety."""
    fields_map = dict(STANDARD_BAR_FIELD_TYPES if allowed_fields is None else allowed_fields)
    vars_map = dict(declared_variables or {})
    errors: list[str] = []
    warnings: list[str] = []
    referenced_fields: set[str] = set()

    inferred = _validate_node(
        node,
        allowed_fields=fields_map,
        declared_variables=vars_map,
        errors=errors,
        warnings=warnings,
        referenced_fields=referenced_fields,
    )
    return ExpressionValidationResult(
        is_valid=len(errors) == 0,
        inferred_type=inferred,
        errors=tuple(errors),
        warnings=tuple(warnings),
        referenced_fields=tuple(sorted(referenced_fields)),
    )


__all__ = [
    "AGGREGATION_OPERATORS",
    "ARITHMETIC_OPERATORS",
    "AggregateExpr",
    "ArithmeticExpr",
    "BOOLEAN_OPERATORS",
    "BooleanExpr",
    "COMPARISON_OPERATORS",
    "ComparisonExpr",
    "ConditionalExpr",
    "EXPRESSION_SCHEMA_VERSION",
    "EventConditionExpr",
    "ExpressionNode",
    "ExpressionValidationResult",
    "FieldRef",
    "GroupingSpec",
    "LiteralValue",
    "MISSING_VALUE_POLICIES",
    "MissingValueExpr",
    "STANDARD_BAR_FIELD_TYPES",
    "TIME_WINDOW_UNITS",
    "TYPE_ANY",
    "TYPE_BOOLEAN",
    "TYPE_NUMERIC",
    "TYPE_SERIES",
    "TYPE_STRING",
    "TYPE_TIMESTAMP",
    "TimeWindowSpec",
    "canonical_expression_dict",
    "compute_expression_fingerprint",
    "expression_from_dict",
    "validate_expression",
]
