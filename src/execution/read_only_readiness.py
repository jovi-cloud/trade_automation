"""Production-shaped REAL read-only readiness assessment (R1.7).

Classifies each check as PASS / BLOCKED / UNKNOWN / NOT_TESTED.
Never reports an untested integration as PASS.
Never exposes credentials or token contents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.desk_ops.feeds import FEED_CONNECTED
from src.desk_ops.health import HEALTHY, collector_view_for
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.validation_sources import (
    RESULT_BLOCKED,
    RESULT_NOT_TESTED,
    RESULT_PASS,
    RESULT_UNKNOWN,
    require_result,
    require_source,
)


@dataclass(frozen=True)
class ReadinessCheck:
    name: str
    result: str
    detail: str
    corrective: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "result": self.result,
            "detail": self.detail,
            "corrective": self.corrective,
        }


@dataclass(frozen=True)
class ReadinessReport:
    """Honest readiness snapshot. ``data_source`` is mandatory and exclusive."""

    data_source: str
    as_of: datetime
    overall: str
    checks: tuple[ReadinessCheck, ...]
    order_mutation_enabled: bool = False
    real_execution_available: bool = False

    @property
    def ok(self) -> bool:
        return self.overall == RESULT_PASS

    def to_dict(self) -> dict[str, Any]:
        return {
            "data_source": self.data_source,
            "as_of": self.as_of.astimezone(timezone.utc).isoformat(),
            "overall": self.overall,
            "order_mutation_enabled": False,
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "checks": [c.to_dict() for c in self.checks],
        }

    def to_status_lines(self) -> list[str]:
        lines = [
            "command=real-read-only-readiness",
            f"data_source={self.data_source}",
            f"overall={self.overall}",
            f"as_of={self.as_of.astimezone(timezone.utc).isoformat()}",
            "order_mutation_enabled=false",
            f"real_execution_available={str(bool(REAL_EXECUTION_AVAILABLE)).lower()}",
        ]
        for check in self.checks:
            lines.append(
                f"check={check.name} result={check.result} detail={check.detail}"
            )
        return lines


def _check(name: str, result: str, detail: str, corrective: str = "") -> ReadinessCheck:
    return ReadinessCheck(
        name=name,
        result=require_result(result),
        detail=detail[:400],
        corrective=corrective[:400],
    )


def _overall(checks: tuple[ReadinessCheck, ...]) -> str:
    results = {c.result for c in checks}
    if RESULT_BLOCKED in results:
        return RESULT_BLOCKED
    if RESULT_UNKNOWN in results:
        return RESULT_UNKNOWN
    if RESULT_NOT_TESTED in results:
        return RESULT_NOT_TESTED
    if results and results <= {RESULT_PASS}:
        return RESULT_PASS
    return RESULT_UNKNOWN


def _safe_error_detail(error: BaseException, *, limit: int = 180) -> str:
    """Class name plus a short message. Owner/DSN helpers never embed secret values."""
    name = type(error).__name__
    text = str(error).strip().replace("\n", " ")
    if not text:
        return name
    return f"{name}:{text[:limit]}"


def assess_nifty_ops_dsn_offline(
    environ: Any | None = None,
) -> ReadinessCheck:
    """Presence + target-shape only. Never connects and never echoes the DSN value."""
    import os

    from src.monitoring.nifty_ops_connection import (
        NIFTY_OPS_DSN_ENV,
        check_nifty_ops_dsn_target,
        require_nifty_ops_dsn,
        NiftyOpsTargetError,
    )

    source = os.environ if environ is None else environ
    if not source.get(NIFTY_OPS_DSN_ENV):
        return _check(
            "nifty_ops_dsn",
            RESULT_BLOCKED,
            f"{NIFTY_OPS_DSN_ENV}_missing",
            f"Set {NIFTY_OPS_DSN_ENV} to libpq keyword=value naming nifty_market_ops "
            "on 127.0.0.1:5432 as nifty_collector (value never logged)",
        )
    try:
        dsn = require_nifty_ops_dsn(source)
        check_nifty_ops_dsn_target(dsn)
    except NiftyOpsTargetError as error:
        return _check(
            "nifty_ops_dsn",
            RESULT_BLOCKED,
            _safe_error_detail(error),
            "Fix DSN shape offline; do not paste the value into chat or logs",
        )
    except Exception as error:  # noqa: BLE001
        return _check(
            "nifty_ops_dsn",
            RESULT_UNKNOWN,
            _safe_error_detail(error),
        )
    return _check(
        "nifty_ops_dsn",
        RESULT_PASS,
        "env_present_target_shape_ok_not_connected",
    )


def assess_collector_status_log_path(
    collector_status_log_path: Path | str | None,
) -> ReadinessCheck:
    """Offline path configuration only — not process liveness or freshness."""
    if collector_status_log_path is None:
        return _check(
            "collector_status_log_path",
            RESULT_BLOCKED,
            "collector_status_log_path_missing",
            "Set collector_status_log in launch_paths.json",
        )
    path = Path(collector_status_log_path)
    if not path.parent.is_dir():
        return _check(
            "collector_status_log_path",
            RESULT_BLOCKED,
            "collector_status_log_parent_missing",
            f"Create parent directory for collector status JSONL: {path.parent.as_posix()}",
        )
    return _check(
        "collector_status_log_path",
        RESULT_PASS,
        "path_configured_parent_exists"
        + (" file_present" if path.is_file() else " file_absent_until_collector_runs"),
    )


def assess_read_only_readiness(
    *,
    data_source: str,
    now: datetime | None = None,
    desk_config_path: Path | str | None = None,
    risk_session_confirmed: bool | None = None,
    confirmed_risk_fingerprint: str | None = None,
    underlying_feed: Any | None = None,
    options_feed: Any | None = None,
    collector_source: Any | None = None,
    max_collector_evidence_age_seconds: int | None = None,
    collector_liveness_report: Any | None = None,
    kite_session_file_present: bool | None = None,
    broker_read: Any | None = None,
    provider: Any | None = None,
    host_state: str | None = None,
    session_real_enabled: bool | None = None,
    reconciliation_status: str | None = None,
    collector_status_log_path: Path | str | None = None,
    nifty_ops_environ: Any | None = None,
    test_feed_health: bool = True,
    test_collector: bool = True,
    test_broker_read: bool = True,
    test_kite_auth: bool = True,
    test_nifty_ops_dsn: bool = False,
    test_collector_status_log_path: bool = False,
) -> ReadinessReport:
    """Assess REAL read-only readiness.

    Untested dimensions must be passed as ``test_*=False`` (or leave inputs None
    with the matching test flag false) so they classify as NOT_TESTED — never PASS.
    """
    source = require_source(data_source)
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    checks: list[ReadinessCheck] = []

    # Global mutation gate — always evaluated.
    if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
        checks.append(
            _check(
                "order_mutation_gate",
                RESULT_BLOCKED,
                "order_mutation_unexpectedly_available",
                "Keep REAL_EXECUTION_AVAILABLE=False",
            )
        )
    else:
        checks.append(
            _check(
                "order_mutation_gate",
                RESULT_PASS,
                "order_mutation_disabled",
            )
        )

    # Application / path config
    if desk_config_path is None:
        checks.append(
            _check(
                "desk_config",
                RESULT_BLOCKED,
                "desk_config_path_missing",
                "Provide owner-approved desk_config.json",
            )
        )
    else:
        path = Path(desk_config_path)
        if not path.is_file():
            checks.append(
                _check(
                    "desk_config",
                    RESULT_BLOCKED,
                    "desk_config_file_missing",
                    "Create/approve desk_config via owner inputs",
                )
            )
        else:
            try:
                from src.desk_ops.owner_inputs import load_active_risk_profile

                profile = load_active_risk_profile(path)
                rid = profile.get("risk_profile_id")
                if not rid:
                    checks.append(
                        _check(
                            "owner_risk_profile",
                            RESULT_BLOCKED,
                            "risk_profile_id_missing",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "owner_risk_profile",
                            RESULT_PASS,
                            f"risk_profile_id_present fingerprint_present="
                            f"{bool(profile.get('fingerprint'))}",
                        )
                    )
                if risk_session_confirmed is None and confirmed_risk_fingerprint is None:
                    checks.append(
                        _check(
                            "risk_session_confirmation",
                            RESULT_NOT_TESTED,
                            "confirmation_state_not_supplied",
                        )
                    )
                elif risk_session_confirmed or (
                    confirmed_risk_fingerprint
                    and profile.get("fingerprint")
                    and str(confirmed_risk_fingerprint) == str(profile.get("fingerprint"))
                ):
                    checks.append(
                        _check(
                            "risk_session_confirmation",
                            RESULT_PASS,
                            "session_confirmed",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "risk_session_confirmation",
                            RESULT_BLOCKED,
                            "risk_session_confirmation_required",
                            "Call confirm_risk_profile before start",
                        )
                    )
            except Exception as error:  # noqa: BLE001
                checks.append(
                    _check(
                        "owner_risk_profile",
                        RESULT_BLOCKED,
                        f"risk_profile_unavailable:{_safe_error_detail(error)}",
                        "Replace TEMPLATE ONLY documentation and set owner_approved=true "
                        "only after owner-supplied PAPER_LIVE_DATA limits are confirmed",
                    )
                )

    if test_collector_status_log_path:
        checks.append(assess_collector_status_log_path(collector_status_log_path))

    if test_nifty_ops_dsn:
        checks.append(assess_nifty_ops_dsn_offline(nifty_ops_environ))

    # Underlying feed
    if not test_feed_health:
        checks.append(
            _check("underlying_feed", RESULT_NOT_TESTED, "feed_health_not_tested")
        )
        checks.append(
            _check("options_feed", RESULT_NOT_TESTED, "feed_health_not_tested")
        )
    elif underlying_feed is None:
        checks.append(
            _check(
                "underlying_feed",
                RESULT_BLOCKED,
                "underlying_feed_source_missing",
            )
        )
    else:
        try:
            status = underlying_feed.status(clock)
            state = getattr(status, "state", None)
            if state == FEED_CONNECTED:
                checks.append(_check("underlying_feed", RESULT_PASS, f"state={state}"))
            else:
                checks.append(
                    _check(
                        "underlying_feed",
                        RESULT_BLOCKED,
                        f"state={state}",
                    )
                )
        except Exception as error:  # noqa: BLE001
            checks.append(
                _check(
                    "underlying_feed",
                    RESULT_UNKNOWN,
                    f"status_error:{type(error).__name__}",
                )
            )

    if test_feed_health:
        if options_feed is None:
            checks.append(
                _check(
                    "options_feed",
                    RESULT_BLOCKED,
                    "options_feed_source_missing",
                )
            )
        else:
            try:
                assess = getattr(options_feed, "assess", None)
                if callable(assess):
                    allowed = bool(getattr(assess(clock), "allowed", False))
                    if allowed:
                        checks.append(
                            _check("options_feed", RESULT_PASS, "assess_allowed")
                        )
                    else:
                        checks.append(
                            _check("options_feed", RESULT_BLOCKED, "assess_not_allowed")
                        )
                else:
                    state = getattr(options_feed.status(clock), "state", None)
                    if state == FEED_CONNECTED:
                        checks.append(
                            _check("options_feed", RESULT_PASS, f"state={state}")
                        )
                    else:
                        checks.append(
                            _check("options_feed", RESULT_BLOCKED, f"state={state}")
                        )
            except Exception as error:  # noqa: BLE001
                checks.append(
                    _check(
                        "options_feed",
                        RESULT_UNKNOWN,
                        f"status_error:{type(error).__name__}",
                    )
                )

    # Collector liveness + freshness
    if not test_collector:
        checks.append(
            _check("collector_process", RESULT_NOT_TESTED, "collector_not_tested")
        )
        checks.append(
            _check("collector_freshness", RESULT_NOT_TESTED, "collector_not_tested")
        )
    else:
        if collector_liveness_report is None:
            checks.append(
                _check(
                    "collector_process",
                    RESULT_NOT_TESTED,
                    "liveness_report_not_supplied",
                )
            )
        else:
            alive = bool(getattr(collector_liveness_report, "process_alive", False))
            state = getattr(collector_liveness_report, "process_state", "UNKNOWN")
            reason = getattr(collector_liveness_report, "reason_code", "")
            if alive:
                checks.append(
                    _check(
                        "collector_process",
                        RESULT_PASS,
                        f"state={state} reason={reason}",
                    )
                )
            elif state in {"UNKNOWN"}:
                checks.append(
                    _check(
                        "collector_process",
                        RESULT_UNKNOWN,
                        f"state={state} reason={reason}",
                    )
                )
            else:
                checks.append(
                    _check(
                        "collector_process",
                        RESULT_BLOCKED,
                        f"state={state} reason={reason}",
                    )
                )

        if collector_source is None:
            checks.append(
                _check(
                    "collector_freshness",
                    RESULT_BLOCKED,
                    "collector_source_missing",
                )
            )
        else:
            try:
                view = collector_view_for(
                    collector_source,
                    clock,
                    max_age_seconds=max_collector_evidence_age_seconds,
                )
                if view.state == HEALTHY:
                    checks.append(
                        _check(
                            "collector_freshness",
                            RESULT_PASS,
                            f"state={view.state} evidence={view.evidence}",
                        )
                    )
                elif view.state == "UNKNOWN":
                    checks.append(
                        _check(
                            "collector_freshness",
                            RESULT_UNKNOWN,
                            f"state={view.state} evidence={view.evidence}",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "collector_freshness",
                            RESULT_BLOCKED,
                            f"state={view.state} evidence={view.evidence}",
                        )
                    )
            except Exception as error:  # noqa: BLE001
                checks.append(
                    _check(
                        "collector_freshness",
                        RESULT_UNKNOWN,
                        f"observe_error:{type(error).__name__}",
                    )
                )

    # Kite auth availability (path / session_present only — never read token value into report)
    if not test_kite_auth:
        checks.append(
            _check("kite_authentication", RESULT_NOT_TESTED, "kite_auth_not_tested")
        )
    elif provider is not None:
        try:
            present = bool(provider.session_present())
            state = provider.connection_state()
            if present and state == "session_ready":
                checks.append(
                    _check(
                        "kite_authentication",
                        RESULT_PASS,
                        f"connection_state={state}",
                    )
                )
            else:
                checks.append(
                    _check(
                        "kite_authentication",
                        RESULT_BLOCKED,
                        f"connection_state={state}",
                    )
                )
        except Exception as error:  # noqa: BLE001
            checks.append(
                _check(
                    "kite_authentication",
                    RESULT_UNKNOWN,
                    f"provider_error:{type(error).__name__}",
                )
            )
    elif kite_session_file_present is None:
        checks.append(
            _check(
                "kite_authentication",
                RESULT_NOT_TESTED,
                "session_presence_not_evaluated",
            )
        )
    elif kite_session_file_present:
        checks.append(
            _check(
                "kite_authentication",
                RESULT_PASS,
                "session_file_present_contents_not_read",
            )
        )
    else:
        checks.append(
            _check(
                "kite_authentication",
                RESULT_BLOCKED,
                "session_file_missing",
            )
        )

    # Broker read provider
    if not test_broker_read:
        checks.append(
            _check("broker_read_provider", RESULT_NOT_TESTED, "broker_read_not_tested")
        )
        checks.append(
            _check("reconciliation_readiness", RESULT_NOT_TESTED, "broker_read_not_tested")
        )
    elif broker_read is None and provider is None:
        checks.append(
            _check(
                "broker_read_provider",
                RESULT_BLOCKED,
                "broker_read_not_configured",
            )
        )
        checks.append(
            _check(
                "reconciliation_readiness",
                RESULT_BLOCKED,
                "broker_read_not_configured",
            )
        )
    else:
        name = getattr(broker_read, "name", None) or (
            "KiteBrokerReadClient" if provider is not None else "unknown"
        )
        checks.append(
            _check("broker_read_provider", RESULT_PASS, f"provider={name}")
        )
        if reconciliation_status is None:
            checks.append(
                _check(
                    "reconciliation_readiness",
                    RESULT_NOT_TESTED,
                    "reconciliation_not_run_in_this_assessment",
                )
            )
        elif reconciliation_status == "matched":
            checks.append(
                _check(
                    "reconciliation_readiness",
                    RESULT_PASS,
                    f"status={reconciliation_status}",
                )
            )
        elif reconciliation_status in {"blocked", "incomplete"}:
            checks.append(
                _check(
                    "reconciliation_readiness",
                    RESULT_BLOCKED,
                    f"status={reconciliation_status}",
                )
            )
        else:
            checks.append(
                _check(
                    "reconciliation_readiness",
                    RESULT_UNKNOWN,
                    f"status={reconciliation_status}",
                )
            )

    # Runtime session state
    if host_state is None and session_real_enabled is None:
        checks.append(
            _check("runtime_session_state", RESULT_NOT_TESTED, "host_state_not_supplied")
        )
    else:
        detail = f"host_state={host_state} session_enabled={session_real_enabled}"
        if host_state in {"REFUSED"} or session_real_enabled is False and host_state == "RUNNING":
            checks.append(_check("runtime_session_state", RESULT_BLOCKED, detail))
        elif host_state in {"RUNNING", "IDLE", "ENABLED", "STOPPED", None}:
            checks.append(_check("runtime_session_state", RESULT_PASS, detail))
        else:
            checks.append(_check("runtime_session_state", RESULT_UNKNOWN, detail))

    frozen = tuple(checks)
    return ReadinessReport(
        data_source=source,
        as_of=clock,
        overall=_overall(frozen),
        checks=frozen,
        order_mutation_enabled=False,
        real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
    )
