"""Exceptions for the L7 Research Question Workspace and History Store."""

from __future__ import annotations

from src.research.exceptions import ResearchError


class ResearchLabError(ResearchError):
    """Base error for L7 research workspace operations."""


class QuestionNotFoundError(ResearchLabError):
    """Raised when a referenced research question ID does not exist."""


class DuplicateQuestionError(ResearchLabError):
    """Raised when attempting to create a question with an existing ID."""


class WorkspaceCorruptionError(ResearchLabError):
    """Raised when workspace storage files are corrupted or invalid."""


class UnsupportedWorkspaceSchemaError(WorkspaceCorruptionError):
    """Raised when workspace storage has an unsupported schema_version."""


class WorkspaceLockError(ResearchLabError):
    """Raised when the workspace file lock cannot be acquired."""


class ExpressionValidationError(ResearchLabError):
    """Raised when a declarative expression AST is invalid or unsafe."""


class ProtocolValidationError(ResearchLabError):
    """Raised when an experiment protocol is invalid."""


class ImmutableProtocolError(ResearchLabError):
    """Raised when attempting to mutate a frozen experiment protocol."""


class HypothesisNotFoundError(ResearchLabError):
    """Raised when a referenced hypothesis ID does not exist."""


class ProtocolNotFoundError(ResearchLabError):
    """Raised when a referenced protocol ID or version does not exist."""


class ExecutionEligibilityError(ResearchLabError):
    """Raised when a protocol or dataset fails L7.4 execution eligibility checks."""


class ExpressionEvaluationError(ResearchLabError):
    """Raised when declarative expression evaluation fails safely."""


class ExecutionResourceLimitError(ResearchLabError):
    """Raised when execution exceeds configured resource or work-budget limits."""


class ExecutionNotFoundError(ResearchLabError):
    """Raised when a referenced execution ID does not exist."""


class StatisticalValidationError(ResearchLabError):
    """Raised when statistical evaluation inputs or configuration are invalid."""


class StatisticalEvaluationNotFoundError(ResearchLabError):
    """Raised when a referenced statistical evaluation ID does not exist."""
