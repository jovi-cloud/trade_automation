"""Composition root for launching NIFTY Trading Desk with LivePaperApplication."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.paper_engine_service import read_running_engine_endpoint
from src.desktop_app.boundary import DeskEngineBoundary, LocalDeskEngineBoundary
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary


@dataclass(frozen=True)
class DesktopCompositionResult:
    """Outcome of composing the desktop boundary and PAPER application."""

    boundary: DeskEngineBoundary
    paper_attached: bool
    journal_path: Path | None
    composition_error: str | None = None
    remote_attached: bool = False
    engine_url: str | None = None


def _resolve_path(root: Path, raw: Any) -> Path | None:
    if raw in (None, ""):
        return None
    p = Path(str(raw))
    return p if p.is_absolute() else (root / p)


def compose_desktop_boundary(
    *,
    project_root: Path | None = None,
    paths_file: Path | None = None,
    order_ledger_path: Path | None = None,
    engine_url: str | None = None,
    allow_in_process_fallback: bool | None = None,
) -> DesktopCompositionResult:
    """Build DeskEngineBoundary, requiring an independent PaperEngineService by default.

    In-process ``LocalDeskEngineBoundary`` fallback is only enabled when explicitly
    requested via ``allow_in_process_fallback=True`` or ``QORVEX_IN_PROCESS=1``.
    """
    root = (
        Path(project_root)
        if project_root is not None
        else Path(__file__).resolve().parents[2]
    )
    cfg_paths_file = paths_file or (root / "config" / "operator" / "launch_paths.json")
    in_process_allowed = (
        allow_in_process_fallback
        if allow_in_process_fallback is not None
        else os.environ.get("QORVEX_IN_PROCESS", "").strip() == "1"
    )

    explicit_url = (engine_url or os.environ.get("QORVEX_ENGINE_URL") or "").strip() or None
    discovered_url: str | None = None
    discovered_pid: int | None = None
    if explicit_url is None and not in_process_allowed:
        endpoint = read_running_engine_endpoint(root)
        if isinstance(endpoint, dict) and endpoint.get("url"):
            discovered_url = str(endpoint["url"]).strip() or None
            if isinstance(endpoint.get("pid"), int):
                discovered_pid = endpoint["pid"]

    resolved_journal: Path | None = None
    app_paths: LivePaperAppPaths | None = None
    paths_error: str | None = None

    if not cfg_paths_file.exists():
        paths_error = f"launch_paths_missing: {cfg_paths_file}"
    else:
        try:
            payload = json.loads(cfg_paths_file.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("launch_paths_must_be_object")
            resolved_journal = _resolve_path(root, payload.get("paper_journal"))
            if resolved_journal is None:
                raise ValueError("paper_journal_required")
            app_paths = LivePaperAppPaths(
                journal=resolved_journal,
                desk_config=_resolve_path(root, payload.get("desk_config")),
                completed_bars=_resolve_path(root, payload.get("completed_bars")),
                manual_stop=_resolve_path(root, payload.get("manual_stop")),
                target=_resolve_path(root, payload.get("target")),
                collector_status_log=_resolve_path(root, payload.get("collector_status_log")),
            )
        except Exception as exc:  # noqa: BLE001 - surface composition failure visibly
            paths_error = f"{type(exc).__name__}: {exc}"

    target_url = explicit_url or discovered_url
    if target_url is not None or not in_process_allowed:
        local_ro = LocalDeskEngineBoundary(
            project_root=root,
            paper_app=None,
            journal_path=resolved_journal,
            order_ledger_path=order_ledger_path,
        )
        remote = RemoteDeskEngineBoundary(
            target_url or "http://127.0.0.1:8765",
            local_boundary=local_ro,
            expected_pid=None if explicit_url is not None else discovered_pid,
            discovery_root=None if explicit_url is not None else root,
        )
        healthy = remote.check_health() is not None
        if healthy or explicit_url is not None or not in_process_allowed:
            return DesktopCompositionResult(
                boundary=remote,
                paper_attached=healthy,
                journal_path=resolved_journal,
                composition_error=paths_error if healthy else (remote.last_error or paths_error or "PaperEngineService not running"),
                remote_attached=True,
                engine_url=remote.base_url,
            )

    if app_paths is None or resolved_journal is None:
        boundary = LocalDeskEngineBoundary(
            project_root=root,
            order_ledger_path=order_ledger_path,
        )
        return DesktopCompositionResult(
            boundary=boundary,
            paper_attached=False,
            journal_path=None,
            composition_error=paths_error,
        )

    try:
        paper_app = LivePaperApplication(
            paths=app_paths,
            confirm_live_market_data_paper=False,
            connect_on_start=False,
        )
    except Exception as exc:  # noqa: BLE001 - surface composition failure visibly
        boundary = LocalDeskEngineBoundary(
            project_root=root,
            order_ledger_path=order_ledger_path,
        )
        return DesktopCompositionResult(
            boundary=boundary,
            paper_attached=False,
            journal_path=None,
            composition_error=f"{type(exc).__name__}: {exc}",
        )

    boundary = LocalDeskEngineBoundary(
        project_root=root,
        paper_app=paper_app,
        journal_path=resolved_journal,
        order_ledger_path=order_ledger_path,
    )
    return DesktopCompositionResult(
        boundary=boundary,
        paper_attached=True,
        journal_path=resolved_journal,
        composition_error=None,
    )
