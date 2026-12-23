"""Offline operator preflight for live-data PAPER readiness (M16.4 / M16.4.1).

Checks prerequisites that can be verified without connecting to Kite, starting
the continuous runtime, admitting trades, or reading secret material.

Results are PASS / FAIL / NOT_VERIFIED. Overall FAIL if any check is FAIL.

M16.4.1: placeholder / unmodified template inputs never PASS. Syntactic JSON
shape alone is not operational readiness.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from src.desk_ops.health import HEALTHY, CollectorStatusSource
from src.desk_ops.owner_inputs import (
    OwnerInputError,
    load_completed_bars_json,
    load_desk_config_json,
    load_manual_stop_json,
)
from src.operational_risk.option_sizing import validate_settings
from src.options_paper.sqlite_repository import PaperJournalError, SqliteOptionsPaperRepository

PASS = "PASS"
FAIL = "FAIL"
NOT_VERIFIED = "NOT_VERIFIED"


@dataclass(frozen=True)
class PreflightCheckResult:
    name: str
    status: str
    detail: str
    corrective: str


@dataclass(frozen=True)
class OperatorPreflightReport:
    overall: str
    checks: tuple[PreflightCheckResult, ...]
    as_of: datetime

    @property
    def ok(self) -> bool:
        return self.overall == PASS

    def to_status_lines(self) -> list[str]:
        lines = [
            "command=operator-preflight",
            "mode=OFFLINE",
            "kite_connect=false",
            "runtime_started=false",
            "orders_placed=0",
            "execution_mode=PAPER",
            f"preflight_overall={self.overall}",
            f"as_of={self.as_of.isoformat()}",
        ]
        for check in self.checks:
            lines.append(
                f"check={check.name} status={check.status} "
                f"detail={check.detail} fix={check.corrective}"
            )
        return lines


@dataclass(frozen=True)
class OperatorPreflightPaths:
    desk_config: Path | None = None
    completed_bars: Path | None = None
    manual_stop: Path | None = None
    collector_status_log: Path | None = None
    paper_journal: Path | None = None
    require_manual_stop: bool = True


def _check(
    name: str,
    status: str,
    detail: str,
    corrective: str,
) -> PreflightCheckResult:
    return PreflightCheckResult(name=name, status=status, detail=detail, corrective=corrective)


def _kite_session_path_exists() -> PreflightCheckResult:
    """Path existence only — never read session contents."""
    try:
        from src.integrations.kite.config import DEFAULT_TOKEN_STORE_PATH
        from src.integrations.kite.storage import LocalTokenStore

        store = LocalTokenStore(DEFAULT_TOKEN_STORE_PATH)
        present = store.path.is_file()
    except Exception as error:  # noqa: BLE001 - class name only
        return _check(
            "kite_session_file",
            FAIL,
            f"session_path_check_failed:{type(error).__name__}",
            "Ensure the project Kite integration is installed; do not paste tokens into chat.",
        )
    if not present:
        return _check(
            "kite_session_file",
            FAIL,
            "stored_session_file_missing",
            "Authenticate with the existing Kite login flow so a session file exists "
            "(offline preflight does not validate token contents).",
        )
    return _check(
        "kite_session_file",
        PASS,
        "session_file_present_contents_not_read",
        "Token validity remains NOT_VERIFIED until an approved live connect.",
    )


def run_operator_preflight(
    paths: OperatorPreflightPaths,
    *,
    now: datetime | None = None,
    process_alive: Callable[[], bool] | None = None,
) -> OperatorPreflightReport:
    """Run offline preflight. Never connects to Kite or starts the PAPER runtime."""
    if now is None:
        now = datetime.now().astimezone()
    if now.tzinfo is None:
        raise ValueError("preflight clock must be timezone-aware")

    checks: list[PreflightCheckResult] = []

    # --- Desk config + risk ---
    if paths.desk_config is None:
        checks.append(
            _check(
                "owner_desk_config",
                FAIL,
                "desk_config_path_missing",
                "Provide --desk-config pointing at a PAPER_LIVE_DATA JSON file "
                "(see config/operator_templates/desk_config.PAPER_LIVE_DATA.template.json).",
            )
        )
        config = None
    else:
        try:
            config = load_desk_config_json(paths.desk_config)
            checks.append(
                _check(
                    "owner_desk_config",
                    PASS,
                    f"environment={config.environment} complete=true owner_approved=true",
                    "Syntactic completeness is not enough alone; keep limits owner-approved.",
                )
            )
            ok, code, detail = validate_settings(config.risk_settings, config.risk_bounds)
            if ok:
                checks.append(
                    _check(
                        "owner_risk_settings",
                        PASS,
                        f"{code}: {detail}",
                        "Keep risk bounds owner-approved; do not widen them to force trades.",
                    )
                )
            else:
                checks.append(
                    _check(
                        "owner_risk_settings",
                        FAIL,
                        f"{code}: {detail}",
                        "Adjust risk_settings to lie inside risk_bounds in desk_config.json.",
                    )
                )
        except OwnerInputError as error:
            config = None
            checks.append(
                _check(
                    "owner_desk_config",
                    FAIL,
                    str(error),
                    "Replace TEMPLATE ONLY documentation, set owner_approved=true only after "
                    "owner-approved PAPER_LIVE_DATA limits are filled; never leave template placeholders.",
                )
            )

    # --- Completed bars ---
    if paths.completed_bars is None:
        checks.append(
            _check(
                "completed_underlying_bars",
                FAIL,
                "completed_bars_path_missing",
                "Provide --completed-bars JSON with genuine kite_historical or kite_websocket completed NIFTY bars.",
            )
        )
    else:
        try:
            bars = load_completed_bars_json(paths.completed_bars, now=now)
            last = bars[-1]
            age = (now - last.timestamp).total_seconds()
            if age < 0:
                checks.append(
                    _check(
                        "completed_underlying_bars",
                        FAIL,
                        f"bars_loaded={len(bars)} last_open={last.timestamp.isoformat()} future_timestamp",
                        "Completed bar timestamps must not be in the future.",
                    )
                )
            elif config is not None and config.max_underlying_age_seconds is not None:
                # Freshness from open time as a conservative offline signal.
                if age > config.max_underlying_age_seconds + 300:
                    checks.append(
                        _check(
                            "completed_underlying_bars",
                            FAIL,
                            f"bars_loaded={len(bars)} last_open_age_seconds={int(age)} possibly_stale",
                            "Refresh completed bars from kite_historical or kite_websocket before START.",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "completed_underlying_bars",
                            PASS,
                            f"bars_loaded={len(bars)} source={last.source} "
                            f"last_open={last.timestamp.isoformat()}",
                            "Live bar freshness during session is still enforced by DeskRuntime gates.",
                        )
                    )
            else:
                checks.append(
                    _check(
                        "completed_underlying_bars",
                        PASS,
                        f"bars_loaded={len(bars)} source={last.source}",
                        "Confirm bars remain fresh at session start.",
                    )
                )
        except OwnerInputError as error:
            checks.append(
                _check(
                    "completed_underlying_bars",
                    FAIL,
                    str(error),
                    "Use >=12 completed non-placeholder bars from kite_historical or "
                    "kite_websocket; refuse synthetic/template sources and future timestamps.",
                )
            )

    # --- Manual stop ---
    if not paths.require_manual_stop and paths.manual_stop is None:
        checks.append(
            _check(
                "manual_stop",
                NOT_VERIFIED,
                "manual_stop_not_required_for_this_preflight",
                "Supply --manual-stop before expecting PAPER admissions.",
            )
        )
    elif paths.manual_stop is None:
        checks.append(
            _check(
                "manual_stop",
                FAIL,
                "manual_stop_path_missing",
                "Provide --manual-stop JSON with contract_symbol and stop_premium "
                "(see config/operator_templates/manual_stop.template.json).",
            )
        )
    else:
        try:
            stop = load_manual_stop_json(paths.manual_stop, now=now)
            if stop.stop_premium is None or stop.contract_symbol is None or stop.set_at is None or not stop.source:
                checks.append(
                    _check(
                        "manual_stop",
                        FAIL,
                        "manual_stop_incomplete",
                        "All ManualStop fields are required: stop_premium, source, set_at, contract_symbol.",
                    )
                )
            else:
                checks.append(
                    _check(
                        "manual_stop",
                        PASS,
                        f"contract={stop.contract_symbol} source={stop.source}",
                        "Ensure the symbol matches the contract you intend to trade when the market is open.",
                    )
                )
        except OwnerInputError as error:
            checks.append(
                _check(
                    "manual_stop",
                    FAIL,
                    str(error),
                    "Fix manual_stop.json: timezone-aware set_at (not future), positive stop_premium, "
                    "and a real contract_symbol (never REPLACE_WITH_ placeholders).",
                )
            )

    # --- Collector ---
    if paths.collector_status_log is None:
        checks.append(
            _check(
                "collector_status",
                FAIL,
                "collector_status_log_path_missing",
                "Provide --collector-status-log path to the collector JSONL status file.",
            )
        )
    else:
        log_path = Path(paths.collector_status_log)
        if not log_path.is_file():
            checks.append(
                _check(
                    "collector_status",
                    FAIL,
                    f"collector_status_log_missing:{log_path}",
                    "Start/ensure the existing NIFTY collector writes status JSONL at this path.",
                )
            )
        else:
            try:
                max_age = (
                    None
                    if config is None
                    else config.max_collector_evidence_age_seconds
                )
                # Offline readiness: file must exist, be non-stale by mtime, contain a
                # readable status payload, and process_alive (when provided) must be true.
                # DeskRuntime still uses CollectorStatusSource.observe() dating at START.
                # Use wall-clock age for offline mtime freshness so fixture clocks
                # (e.g. synthetic NOW) do not false-fail. Runtime START still uses
                # CollectorStatusSource.observe() with the owner max-age bound.
                wall = datetime.now(tz=now.tzinfo)
                mtime = datetime.fromtimestamp(log_path.stat().st_mtime, tz=now.tzinfo)
                age = (wall - mtime).total_seconds()
                if max_age is not None and age > max_age:
                    checks.append(
                        _check(
                            "collector_status",
                            FAIL,
                            f"status_log_mtime_stale age_seconds={int(age)} max={max_age}",
                            "Ensure the collector is running and writing fresh status JSONL.",
                        )
                    )
                else:
                    alive_ok = True if process_alive is None else bool(process_alive())
                    text = log_path.read_text(encoding="utf-8", errors="replace").strip()
                    has_status = '"status"' in text
                    status_healthy_hint = (
                        '"persistence_healthy": true' in text
                        or '"persistence_healthy":true' in text
                    )
                    if alive_ok and has_status and status_healthy_hint:
                        checks.append(
                            _check(
                                "collector_status",
                                PASS,
                                f"status_log_present age_seconds={int(age)} alive={str(alive_ok).lower()}",
                                "At START, DeskRuntime still requires HEALTHY observe() evidence.",
                            )
                        )
                    else:
                        source = CollectorStatusSource(
                            status_log_path=log_path,
                            process_alive=process_alive,
                        )
                        view = source.observe(now, max_age_seconds=max_age)
                        checks.append(
                            _check(
                                "collector_status",
                                FAIL,
                                f"state={view.state} alive={str(alive_ok).lower()} "
                                f"has_status={has_status} healthy_hint={status_healthy_hint}",
                                "Restore collector health (process alive + valid status JSONL) before START.",
                            )
                        )
                        _ = HEALTHY
            except Exception as error:  # noqa: BLE001
                checks.append(
                    _check(
                        "collector_status",
                        FAIL,
                        f"collector_observe_failed:{type(error).__name__}",
                        "Verify the status log is readable JSONL from the existing collector.",
                    )
                )

    # --- Journal ---
    if paths.paper_journal is None:
        checks.append(
            _check(
                "paper_journal",
                FAIL,
                "paper_journal_path_missing",
                "Provide --paper-journal path for the SQLite PAPER ledger.",
            )
        )
    else:
        journal = Path(paths.paper_journal)
        try:
            journal.parent.mkdir(parents=True, exist_ok=True)
            repo = SqliteOptionsPaperRepository(journal)
            try:
                if not repo.ping():
                    raise PaperJournalError("paper journal ping failed")
                recovery = repo.inspect_session()
                detail = (
                    f"path={journal} resumed={str(recovery.resumed).lower()} "
                    f"open_positions={recovery.open_positions}"
                )
            finally:
                repo.close()
            checks.append(
                _check(
                    "paper_journal",
                    PASS,
                    detail,
                    "Use a dedicated journal file; do not point at production Postgres.",
                )
            )
        except PaperJournalError as error:
            checks.append(
                _check(
                    "paper_journal",
                    FAIL,
                    f"journal_error:{error}",
                    "Repair or choose a new SQLite journal path; do not delete an active session casually.",
                )
            )
        except Exception as error:  # noqa: BLE001
            checks.append(
                _check(
                    "paper_journal",
                    FAIL,
                    f"journal_error:{type(error).__name__}",
                    "Ensure the journal directory is writable and the file is a valid desk SQLite journal.",
                )
            )

    # --- Offline-unverifiable live concerns ---
    checks.append(_kite_session_path_exists())
    checks.append(
        _check(
            "kite_session_validity",
            NOT_VERIFIED,
            "token_contents_not_read_offline",
            "Session validity is proven only during an approved live connect / smoke — never paste tokens.",
        )
    )
    checks.append(
        _check(
            "live_options_feed",
            NOT_VERIFIED,
            "requires_approved_kite_connect",
            "After owner approval, use the existing live options path; transport connect stays gated.",
        )
    )
    checks.append(
        _check(
            "m13_options_freshness",
            NOT_VERIFIED,
            "requires_live_ce_pe_quotes",
            "M13 gate must PASS (fresh CE and PE, restored subscriptions) before admissions.",
        )
    )
    checks.append(
        _check(
            "reconciliation_live_status",
            NOT_VERIFIED,
            "live_reconciler_not_queried_offline",
            "Ensure collector/recon health is acceptable at START; CRITICAL/UNKNOWN blocks TRADING.",
        )
    )
    checks.append(
        _check(
            "transport_connect_gate",
            PASS,
            "connect_on_start_remains_false_by_design",
            "Do not enable automatic Kite transport connect without separate written approval.",
        )
    )
    checks.append(
        _check(
            "broker_live_execution",
            PASS,
            "broker_live_disabled_paper_only",
            "LIVE broker execution remains unavailable until separately authorised.",
        )
    )
    checks.append(
        _check(
            "owner_session_approval",
            NOT_VERIFIED,
            "calendar_session_approval_is_human",
            "Obtain written owner approval for the specific calendar session before live-data PAPER START.",
        )
    )
    checks.append(
        _check(
            "six_hour_endurance",
            NOT_VERIFIED,
            "endurance_not_proven",
            "Continuous ~6h operation remains unproven until an approved live session completes.",
        )
    )

    # Syntactic JSON presence is never enough: placeholder/template inputs must FAIL.
    input_names = (
        "owner_desk_config",
        "owner_risk_settings",
        "completed_underlying_bars",
        "manual_stop",
    )
    by_name = {c.name: c for c in checks}
    input_failed = any(
        by_name.get(name) is not None and by_name[name].status == FAIL for name in input_names
    )
    if input_failed:
        checks.append(
            _check(
                "operational_vs_syntactic",
                FAIL,
                "placeholder_or_unusable_owner_inputs_present",
                "A file that merely parses is not operationally ready. Replace every template "
                "placeholder with owner-supplied genuine values before overall PASS is possible.",
            )
        )
    else:
        checks.append(
            _check(
                "operational_vs_syntactic",
                PASS,
                "owner_inputs_passed_operational_offline_rules",
                "Offline operational rules passed for supplied owner inputs; live gates remain NOT_VERIFIED.",
            )
        )

    hard_fail = any(c.status == FAIL for c in checks)
    overall = FAIL if hard_fail else PASS
    return OperatorPreflightReport(overall=overall, checks=tuple(checks), as_of=now)


def preflight_exit_code(report: OperatorPreflightReport) -> int:
    """0 = no FAIL checks; 3 = refused / FAIL present."""
    return 0 if report.ok else 3
