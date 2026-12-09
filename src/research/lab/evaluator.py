"""Safe, deterministic AST evaluator for L7.3/L7.4 declarative expressions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal
import math
import statistics
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.research.lab.exceptions import (
    ExecutionResourceLimitError,
    ExpressionEvaluationError,
)
from src.research.lab.execution_models import (
    EXCLUSION_INSUFFICIENT_LOOKAHEAD,
    EXCLUSION_MISSING_MEASUREMENT_WINDOW,
    ExecutionResourceLimits,
)
from src.research.lab.expressions import (
    AGGREGATION_OPERATORS,
    ARITHMETIC_OPERATORS,
    AggregateExpr,
    ArithmeticExpr,
    BOOLEAN_OPERATORS,
    BooleanExpr,
    COMPARISON_OPERATORS,
    ComparisonExpr,
    ConditionalExpr,
    EventConditionExpr,
    ExpressionNode,
    FieldRef,
    GroupingSpec,
    LiteralValue,
    MISSING_VALUE_POLICIES,
    MissingValueExpr,
    TYPE_NUMERIC,
    TimeWindowSpec,
    validate_expression,
)

IST = ZoneInfo("Asia/Kolkata")


class _MissingSentinel:
    """Explicit sentinel for missing/unavailable values (never substituted with 0)."""

    def __repr__(self) -> str:
        return "MISSING"


MISSING = _MissingSentinel()


@dataclass
class ExecutionBudget:
    """Deterministic work counter to prevent unbounded computation."""

    limits: ExecutionResourceLimits
    work_units: int = 0
    intermediate_records: int = 0

    def consume_work(self, units: int = 1) -> None:
        self.work_units += units
        if self.work_units > self.limits.max_work_units:
            raise ExecutionResourceLimitError(
                f"Execution work budget exceeded ({self.work_units} > {self.limits.max_work_units})."
            )

    def add_intermediate(self, count: int = 1) -> None:
        self.intermediate_records += count
        if self.intermediate_records > self.limits.max_intermediate_records:
            raise ExecutionResourceLimitError(
                f"Intermediate record limit exceeded ({self.intermediate_records} > {self.limits.max_intermediate_records})."
            )


def inspect_expression_complexity(node: ExpressionNode) -> tuple[int, int]:
    """Return (max_depth, total_ops) for an ExpressionNode AST."""
    if isinstance(node, (FieldRef, LiteralValue, GroupingSpec, TimeWindowSpec)):
        return 1, 1
    if isinstance(node, (ArithmeticExpr, BooleanExpr)):
        if not node.operands:
            return 1, 1
        children = [inspect_expression_complexity(op) for op in node.operands]
        return 1 + max(d for d, _ in children), 1 + sum(c for _, c in children)
    if isinstance(node, ComparisonExpr):
        ld, lc = inspect_expression_complexity(node.left)
        rd, rc = inspect_expression_complexity(node.right)
        return 1 + max(ld, rd), 1 + lc + rc
    if isinstance(node, ConditionalExpr):
        cd, cc = inspect_expression_complexity(node.condition)
        td, tc = inspect_expression_complexity(node.if_true)
        fd, fc = inspect_expression_complexity(node.if_false)
        return 1 + max(cd, td, fd), 1 + cc + tc + fc
    if isinstance(node, AggregateExpr):
        td, tc = inspect_expression_complexity(node.target)
        return 1 + td, 1 + tc
    if isinstance(node, EventConditionExpr):
        pd, pc = inspect_expression_complexity(node.predicate)
        if node.window is not None:
            wd, wc = inspect_expression_complexity(node.window)
            return 1 + max(pd, wd), 1 + pc + wc
        return 1 + pd, 1 + pc
    if isinstance(node, MissingValueExpr):
        td, tc = inspect_expression_complexity(node.target)
        if node.default_value is not None:
            dd, dc = inspect_expression_complexity(node.default_value)
            return 1 + max(td, dd), 1 + tc + dc
        return 1 + td, 1 + tc
    raise ExpressionEvaluationError(f"Unsupported expression node type: {type(node).__name__}")


def enforce_expression_limits(
    node: ExpressionNode, limits: ExecutionResourceLimits
) -> None:
    """Ensure expression depth and operator count stay within configured limits."""
    depth, ops = inspect_expression_complexity(node)
    if depth > limits.max_expression_depth:
        raise ExecutionResourceLimitError(
            f"Expression depth {depth} exceeds limit {limits.max_expression_depth}."
        )
    if ops > limits.max_expression_ops:
        raise ExecutionResourceLimitError(
            f"Expression op count {ops} exceeds limit {limits.max_expression_ops}."
        )


def _to_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ExpressionEvaluationError("Non-finite Decimal encountered during evaluation.")
        return value
    if isinstance(value, bool):
        raise ExpressionEvaluationError("Cannot coerce boolean to Decimal.")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ExpressionEvaluationError("Non-finite float encountered during evaluation.")
        return Decimal(str(value))
    if isinstance(value, str):
        return Decimal(value)
    raise ExpressionEvaluationError(f"Cannot convert {type(value).__name__} to Decimal.")


def _group_key_for_bar(
    bar: MarketBar,
    keys: Sequence[str],
    variables: Mapping[str, Any] | None = None,
) -> str:
    ts_ist = bar.timestamp.astimezone(IST)
    parts: list[str] = []
    for key in keys:
        if key == "session_date":
            parts.append(ts_ist.date().isoformat())
        elif key == "time_of_day":
            parts.append(ts_ist.strftime("%H:%M"))
        elif key == "hour":
            parts.append(ts_ist.strftime("%H"))
        elif key == "weekday":
            parts.append(str(ts_ist.weekday()))
        elif variables and key in variables:
            parts.append(str(variables[key]))
        elif hasattr(bar, key):
            parts.append(str(getattr(bar, key)))
        else:
            raise ExpressionEvaluationError(f"Unknown grouping key: {key!r}")
    return "|".join(parts)


def resolve_time_window(
    spec: TimeWindowSpec,
    bars: Sequence[MarketBar],
    anchor_index: int,
) -> tuple[tuple[MarketBar, ...], str | None]:
    """Resolve a TimeWindowSpec deterministically around anchor_index.

    Returns (window_bars, failure_reason).
    """
    if not bars or anchor_index < 0 or anchor_index >= len(bars):
        return (), EXCLUSION_MISSING_MEASUREMENT_WINDOW

    anchor_bar = bars[anchor_index]
    anchor_ts = anchor_bar.timestamp.astimezone(IST)
    anchor_date = anchor_ts.date()

    if spec.unit == "bars":
        length = int(spec.length or 0)
        start_idx = anchor_index + int(spec.offset)
        end_idx = start_idx + length
        if start_idx < 0:
            return (), EXCLUSION_MISSING_MEASUREMENT_WINDOW
        if end_idx > len(bars):
            return (), EXCLUSION_INSUFFICIENT_LOOKAHEAD
        window = tuple(bars[start_idx:end_idx])
        if len(window) < length:
            return (), EXCLUSION_INSUFFICIENT_LOOKAHEAD
        return window, None

    if spec.unit == "minutes":
        length_min = int(spec.length or 0)
        start_ts = anchor_ts + timedelta(minutes=int(spec.offset))
        end_ts = start_ts + timedelta(minutes=length_min)
        last_bar_ts = bars[-1].timestamp.astimezone(IST)
        if spec.offset >= 0 and last_bar_ts < end_ts - timedelta(minutes=1):
            return (), EXCLUSION_INSUFFICIENT_LOOKAHEAD
        selected = tuple(
            b
            for b in bars
            if b.timestamp.astimezone(IST).date() == anchor_date
            and start_ts <= b.timestamp.astimezone(IST) < end_ts
        )
        if not selected:
            return (), EXCLUSION_MISSING_MEASUREMENT_WINDOW
        return selected, None

    if spec.unit == "session_clock":
        assert spec.start_time and spec.end_time
        sh, sm = (int(x) for x in spec.start_time.split(":", 1))
        eh, em = (int(x) for x in spec.end_time.split(":", 1))
        t_start = time(sh, sm)
        t_end = time(eh, em)
        selected = tuple(
            b
            for b in bars
            if b.timestamp.astimezone(IST).date() == anchor_date
            and t_start <= b.timestamp.astimezone(IST).time() <= t_end
        )
        if not selected:
            return (), EXCLUSION_MISSING_MEASUREMENT_WINDOW
        return selected, None

    if spec.unit == "sessions":
        dates = sorted({b.timestamp.astimezone(IST).date() for b in bars})
        anchor_pos = dates.index(anchor_date)
        start_pos = anchor_pos + int(spec.offset)
        end_pos = start_pos + int(spec.length or 0)
        if start_pos < 0:
            return (), EXCLUSION_MISSING_MEASUREMENT_WINDOW
        if end_pos > len(dates):
            return (), EXCLUSION_INSUFFICIENT_LOOKAHEAD
        target_dates = set(dates[start_pos:end_pos])
        selected = tuple(
            b for b in bars if b.timestamp.astimezone(IST).date() in target_dates
        )
        if not selected:
            return (), EXCLUSION_MISSING_MEASUREMENT_WINDOW
        return selected, None

    raise ExpressionEvaluationError(f"Unsupported TimeWindowSpec.unit: {spec.unit!r}")


def _aggregate_values(op: str, values: list[Any]) -> Any:
    if op == "count":
        return len(values)
    if not values:
        return MISSING
    if op == "first":
        return values[0]
    if op == "last":
        return values[-1]
    decimals = [_to_decimal(v) for v in values]
    if op == "sum":
        return sum(decimals, Decimal("0"))
    if op == "min":
        return min(decimals)
    if op == "max":
        return max(decimals)
    if op == "mean":
        return sum(decimals, Decimal("0")) / Decimal(len(decimals))
    if op == "median":
        ordered = sorted(decimals)
        mid = len(ordered) // 2
        if len(ordered) % 2 == 1:
            return ordered[mid]
        return (ordered[mid - 1] + ordered[mid]) / Decimal("2")
    if op == "std":
        if len(decimals) < 2:
            return MISSING
        return Decimal(str(statistics.stdev([float(d) for d in decimals])))
    raise ExpressionEvaluationError(f"Unsupported aggregation operator: {op!r}")


def evaluate_expression(
    node: ExpressionNode,
    *,
    bar: MarketBar | None = None,
    bars: Sequence[MarketBar] = (),
    bar_index: int = 0,
    variables: Mapping[str, Any] | None = None,
    series_variables: Sequence[Mapping[str, Any]] | None = None,
    budget: ExecutionBudget | None = None,
    declared_variables: Mapping[str, str] | None = None,
) -> Any:
    """Safely evaluate a validated L7.3 ExpressionNode AST."""
    if isinstance(node, str):
        raise ExpressionEvaluationError(
            "Raw string expressions are forbidden; only declarative ExpressionNode ASTs are supported."
        )
    if budget is not None:
        budget.consume_work(1)

    if isinstance(node, LiteralValue):
        if node.value is None:
            return MISSING
        if node.value_type == TYPE_NUMERIC:
            return _to_decimal(node.value)
        return node.value

    if isinstance(node, FieldRef):
        if node.source == "variable":
            if variables is not None and node.name in variables:
                return variables[node.name]
            return MISSING
        if bar is None:
            return MISSING
        if node.source == "bar":
            if node.name == "volume":
                if bar.volume_status == VOLUME_UNAVAILABLE:
                    return MISSING
                return _to_decimal(bar.volume)
            if node.name in ("open", "high", "low", "close"):
                return _to_decimal(getattr(bar, node.name))
            if node.name in ("bar_timestamp", "timestamp"):
                return bar.timestamp.astimezone(IST)
            if node.name in ("volume_status", "is_complete", "symbol", "timeframe", "source"):
                return getattr(bar, node.name)
            raise ExpressionEvaluationError(f"Unsupported bar field: {node.name!r}")
        if node.source in ("metric", "context"):
            if variables is not None and node.name in variables:
                return variables[node.name]
            return MISSING
        raise ExpressionEvaluationError(f"Unsupported FieldRef.source: {node.source!r}")

    if isinstance(node, ArithmeticExpr):
        if node.op not in ARITHMETIC_OPERATORS:
            raise ExpressionEvaluationError(f"Unsupported arithmetic operator: {node.op!r}")
        vals = [
            evaluate_expression(
                op,
                bar=bar,
                bars=bars,
                bar_index=bar_index,
                variables=variables,
                series_variables=series_variables,
                budget=budget,
                declared_variables=declared_variables,
            )
            for op in node.operands
        ]
        if any(v is MISSING for v in vals):
            return MISSING
        decs = [_to_decimal(v) for v in vals]
        if node.op == "abs":
            return abs(decs[0])
        if node.op == "neg":
            return -decs[0]
        if node.op == "add":
            return sum(decs, Decimal("0"))
        if node.op == "sub":
            acc = decs[0]
            for item in decs[1:]:
                acc -= item
            return acc
        if node.op == "mul":
            acc = decs[0]
            for item in decs[1:]:
                acc *= item
            return acc
        if node.op == "div":
            acc = decs[0]
            for item in decs[1:]:
                if item == Decimal("0"):
                    return MISSING
                acc /= item
            return acc
        if node.op == "pct_change":
            base, current = decs[0], decs[1]
            if base == Decimal("0"):
                return MISSING
            return ((current - base) / base) * Decimal("100")

    if isinstance(node, ComparisonExpr):
        if node.op not in COMPARISON_OPERATORS:
            raise ExpressionEvaluationError(f"Unsupported comparison operator: {node.op!r}")
        left = evaluate_expression(
            node.left,
            bar=bar,
            bars=bars,
            bar_index=bar_index,
            variables=variables,
            series_variables=series_variables,
            budget=budget,
            declared_variables=declared_variables,
        )
        right = evaluate_expression(
            node.right,
            bar=bar,
            bars=bars,
            bar_index=bar_index,
            variables=variables,
            series_variables=series_variables,
            budget=budget,
            declared_variables=declared_variables,
        )
        if left is MISSING or right is MISSING:
            return MISSING
        if node.op == "eq":
            return bool(left == right)
        if node.op == "ne":
            return bool(left != right)
        if node.op == "gt":
            return bool(left > right)
        if node.op == "gte":
            return bool(left >= right)
        if node.op == "lt":
            return bool(left < right)
        if node.op == "lte":
            return bool(left <= right)

    if isinstance(node, BooleanExpr):
        if node.op not in BOOLEAN_OPERATORS:
            raise ExpressionEvaluationError(f"Unsupported boolean operator: {node.op!r}")
        vals = [
            evaluate_expression(
                op,
                bar=bar,
                bars=bars,
                bar_index=bar_index,
                variables=variables,
                series_variables=series_variables,
                budget=budget,
                declared_variables=declared_variables,
            )
            for op in node.operands
        ]
        if any(v is MISSING for v in vals):
            return MISSING
        bools = [bool(v) for v in vals]
        if node.op == "not":
            return not bools[0]
        if node.op == "and":
            return all(bools)
        if node.op == "or":
            return any(bools)

    if isinstance(node, ConditionalExpr):
        cond = evaluate_expression(
            node.condition,
            bar=bar,
            bars=bars,
            bar_index=bar_index,
            variables=variables,
            series_variables=series_variables,
            budget=budget,
            declared_variables=declared_variables,
        )
        if cond is MISSING:
            return MISSING
        branch = node.if_true if bool(cond) else node.if_false
        return evaluate_expression(
            branch,
            bar=bar,
            bars=bars,
            bar_index=bar_index,
            variables=variables,
            series_variables=series_variables,
            budget=budget,
            declared_variables=declared_variables,
        )

    if isinstance(node, EventConditionExpr):
        target_bars = bars
        if node.window is not None and bars:
            window_bars, failure = resolve_time_window(node.window, bars, bar_index)
            if failure is not None:
                return MISSING
            target_bars = window_bars
        eval_bar = bar if bar is not None else (target_bars[-1] if target_bars else None)
        return evaluate_expression(
            node.predicate,
            bar=eval_bar,
            bars=target_bars,
            bar_index=0,
            variables=variables,
            series_variables=series_variables,
            budget=budget,
            declared_variables=declared_variables,
        )

    if isinstance(node, AggregateExpr):
        if node.op not in AGGREGATION_OPERATORS:
            raise ExpressionEvaluationError(f"Unsupported aggregation operator: {node.op!r}")
        if not bars:
            return MISSING
        if node.group_by:
            grouped: dict[str, list[Any]] = {}
            for idx, item_bar in enumerate(bars):
                item_vars = (
                    series_variables[idx]
                    if series_variables is not None and idx < len(series_variables)
                    else variables
                )
                gkey = _group_key_for_bar(item_bar, node.group_by, item_vars)
                val = evaluate_expression(
                    node.target,
                    bar=item_bar,
                    bars=bars,
                    bar_index=idx,
                    variables=item_vars,
                    series_variables=series_variables,
                    budget=budget,
                    declared_variables=declared_variables,
                )
                if val is not MISSING:
                    grouped.setdefault(gkey, []).append(val)
            return {
                k: _aggregate_values(node.op, vals)
                for k, vals in sorted(grouped.items())
            }
        collected: list[Any] = []
        for idx, item_bar in enumerate(bars):
            item_vars = (
                series_variables[idx]
                if series_variables is not None and idx < len(series_variables)
                else variables
            )
            val = evaluate_expression(
                node.target,
                bar=item_bar,
                bars=bars,
                bar_index=idx,
                variables=item_vars,
                series_variables=series_variables,
                budget=budget,
                declared_variables=declared_variables,
            )
            if val is not MISSING:
                collected.append(val)
        return _aggregate_values(node.op, collected)

    if isinstance(node, MissingValueExpr):
        if node.policy not in MISSING_VALUE_POLICIES:
            raise ExpressionEvaluationError(f"Unsupported missing-value policy: {node.policy!r}")
        val = evaluate_expression(
            node.target,
            bar=bar,
            bars=bars,
            bar_index=bar_index,
            variables=variables,
            series_variables=series_variables,
            budget=budget,
            declared_variables=declared_variables,
        )
        if val is not MISSING:
            return val
        if node.policy in ("drop", "propagate"):
            return MISSING
        if node.policy == "default":
            if node.default_value is None:
                raise ExpressionEvaluationError("MissingValueExpr 'default' requires default_value.")
            return evaluate_expression(
                node.default_value,
                bar=bar,
                bars=bars,
                bar_index=bar_index,
                variables=variables,
                series_variables=series_variables,
                budget=budget,
                declared_variables=declared_variables,
            )
        if node.policy in ("error", "require_available"):
            raise ExpressionEvaluationError(
                f"Required value is missing/unavailable under policy {node.policy!r}."
            )

    if isinstance(node, TimeWindowSpec):
        window_bars, failure = resolve_time_window(node, bars, bar_index)
        if failure is not None:
            return MISSING
        return window_bars

    if isinstance(node, GroupingSpec):
        if bar is None:
            return MISSING
        return _group_key_for_bar(bar, node.keys, variables)

    # Fallback validation check
    check = validate_expression(node, declared_variables=declared_variables)
    raise ExpressionEvaluationError(
        f"Unsupported or invalid expression node: {check.errors or type(node).__name__}"
    )


__all__ = [
    "ExecutionBudget",
    "MISSING",
    "enforce_expression_limits",
    "evaluate_expression",
    "inspect_expression_complexity",
    "resolve_time_window",
]
