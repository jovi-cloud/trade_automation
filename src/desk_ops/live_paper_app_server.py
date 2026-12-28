"""Stdlib local HTTP UI for the live-data PAPER application (M16.3 / M16.6).

Serves a single-page operator dashboard and control API over the authoritative
``LivePaperApplication``. No Flask/Streamlit dependency. Never prints secrets.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import OrderedDict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from src.desk_ops.live_paper_app import LivePaperAppError, LivePaperApplication
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence, list_analysis_history
from src.desk_ops.ops_bars_reader import read_ops_completed_bars
from src.desk_ops.settled_qualification import qualify_engine_decision
from src.desk_ops.trade_decision_engine import run_trade_decision_cycle
from src.settlement.display import display_state
from src.settlement.lifecycle import CandleKey
from src.settlement.pg import settlement_provider_from_env
from src.desk_ops.risk_profile import RISK_SETTING_FIELDS, validate_profile_dict
from src.desk_ops.engine_observation import collect_engine_observation, default_account_service
from src.execution.account_snapshot_service import AccountSnapshotService
from src.execution.execution_readiness import default_offline_readiness
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.operations.log_redaction import redact

_LOG = logging.getLogger(__name__)
_DOMAIN_REFUSALS = (ValueError, RuntimeError, PermissionError, LookupError, LivePaperAppError)
_MAX_REFUSAL_TEXT = 200


def _safe_refusal(exc: BaseException) -> str:
    """Client-facing refusal text. Domain refusals keep a redacted, bounded reason; any other exception
    (OS, database, programming errors) is reported by type only and logged server-side."""
    if isinstance(exc, _DOMAIN_REFUSALS) and not isinstance(exc, (KeyError, OSError)):
        return redact(str(exc))[:_MAX_REFUSAL_TEXT]
    _LOG.warning("engine command failed: %s", type(exc).__name__, exc_info=exc)
    return f"{type(exc).__name__} (details withheld; see engine log)"

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>NIFTY PAPER Desk</title>
<style>
:root { --bg:#0f1419; --panel:#1a2332; --text:#e7ecf3; --muted:#8b9bb4; --ok:#3ddc97; --warn:#f0b429; --bad:#f07178; --line:#2a3548; }
* { box-sizing:border-box; }
body { margin:0; font-family:"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--text); }
header { padding:1rem 1.25rem; border-bottom:1px solid var(--line); display:flex; gap:1rem; align-items:center; flex-wrap:wrap; }
header h1 { margin:0; font-size:1.15rem; letter-spacing:.04em; }
.badge { padding:.2rem .55rem; border:1px solid var(--line); border-radius:4px; font-size:.75rem; color:var(--muted); }
.controls button { margin-right:.4rem; margin-top:.35rem; padding:.45rem .9rem; border:1px solid var(--line); background:#243044; color:var(--text); cursor:pointer; }
.controls button:hover { background:#2e3d56; }
main { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:1rem; padding:1rem 1.25rem 2rem; }
section { background:var(--panel); border:1px solid var(--line); border-radius:6px; padding:.9rem 1rem; }
section h2 { margin:0 0 .6rem; font-size:.85rem; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); }
.kv { display:grid; grid-template-columns:1fr 1fr; gap:.25rem .75rem; font-size:.9rem; }
.kv span:nth-child(odd) { color:var(--muted); }
table { width:100%; border-collapse:collapse; font-size:.82rem; }
td,th { border-bottom:1px solid var(--line); padding:.3rem .2rem; text-align:left; }
.ok { color:var(--ok); } .warn { color:var(--warn); } .bad { color:var(--bad); }
#msg { min-height:1.2rem; color:var(--warn); font-size:.85rem; width:100%; }
ul.activity { list-style:none; margin:0; padding:0; max-height:220px; overflow:auto; font-size:.8rem; }
ul.activity li { padding:.25rem 0; border-bottom:1px solid var(--line); color:var(--muted); }
.risk-grid { display:grid; grid-template-columns:1.2fr 1fr 1fr; gap:.35rem; font-size:.8rem; align-items:center; }
.risk-grid input { width:100%; background:#101822; color:var(--text); border:1px solid var(--line); padding:.25rem .35rem; }
.risk-wide { grid-column:1 / -1; }
.note { color:var(--muted); font-size:.75rem; margin:.4rem 0 .6rem; }
</style>
</head>
<body>
<header>
  <h1>NIFTY PAPER Desk</h1>
  <span class="badge" id="app_state">IDLE</span>
  <span class="badge">execution=PAPER</span>
  <span class="badge">orders_placed=0</span>
  <span class="badge" id="risk_badge">risk=unconfirmed</span>
  <div class="controls">
    <button onclick="ctrl('start')">START</button>
    <button onclick="ctrl('pause')">PAUSE</button>
    <button onclick="ctrl('resume')">RESUME</button>
    <button onclick="ctrl('stop')">STOP</button>
    <button onclick="confirmRisk()">CONFIRM RISK PROFILE</button>
  </div>
  <div id="msg"></div>
</header>
<main>
  <section class="risk-wide">
    <h2>Owner Risk Settings</h2>
    <p class="note">Enter owner-approved values only. Empty fields are refused — no silent monetary defaults. Save while IDLE or PAUSED. Confirm the active profile before START.</p>
    <div class="kv" id="risk_meta"></div>
    <div class="risk-grid" id="risk_form"></div>
    <div class="controls" style="margin-top:.6rem">
      <button onclick="saveRisk()">SAVE RISK SETTINGS</button>
      <button onclick="loadRisk()">RELOAD</button>
    </div>
    <div id="risk_errors" class="bad" style="font-size:.8rem;margin-top:.4rem"></div>
  </section>
  <section>
    <h2>Dashboard</h2>
    <div class="kv" id="dash"></div>
  </section>
  <section>
    <h2>Market Analysis</h2>
    <div class="kv" id="market"></div>
  </section>
  <section>
    <h2>Trade Signal</h2>
    <div class="kv" id="signal"></div>
  </section>
  <section>
    <h2>PAPER Position</h2>
    <div class="kv" id="position"></div>
  </section>
  <section>
    <h2>Closed PAPER Trades</h2>
    <table><thead><tr><th>ID</th><th>Symbol</th><th>Net</th><th>Exit</th></tr></thead><tbody id="closed"></tbody></table>
  </section>
  <section>
    <h2>Candidates</h2>
    <table><thead><tr><th>Status</th><th>Symbol</th><th>Reason</th></tr></thead><tbody id="cands"></tbody></table>
  </section>
  <section>
    <h2>Alerts</h2>
    <ul class="activity" id="alerts"></ul>
  </section>
  <section>
    <h2>Activity</h2>
    <ul class="activity" id="activity"></ul>
  </section>
</main>
<script>
const RISK_FIELDS = __RISK_FIELDS__;
let riskState = null;
function txt(v){ if(v===null||v===undefined) return '—'; return String(v); }
function esc(v){ return txt(v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function kv(el, rows){
  el.innerHTML = rows.map(([k,v]) => `<span>${esc(k)}</span><span>${esc(v)}</span>`).join('');
}
function fieldVal(id){
  const el = document.getElementById(id);
  if(!el) return null;
  const v = el.value.trim();
  return v === '' ? null : v;
}
function renderRiskForm(p){
  riskState = p;
  const conf = (p && p.confirmation) || {};
  kv(document.getElementById('risk_meta'), [
    ['active', p && p.active],
    ['complete', p && p.complete],
    ['profile_id', p && p.risk_profile_id],
    ['approved_at', p && p.risk_profile_approved_at],
    ['confirmed', conf.confirmed],
    ['confirm_stale', conf.stale],
    ['confirmed_at', conf.confirmed_at],
  ]);
  document.getElementById('risk_badge').textContent = conf.confirmed && !conf.stale
    ? ('risk=confirmed:' + txt(p.risk_profile_id))
    : 'risk=unconfirmed';
  const errs = (p && p.validation_errors) || [];
  document.getElementById('risk_errors').textContent = errs.length ? errs.join(' | ') : '';
  const rs = (p && p.risk_settings) || {};
  const rb = (p && p.risk_bounds) || {};
  const costs = (p && p.cost_per_lot) || {};
  let html = '<span>Setting</span><span>Value</span><span>Bounds min / max</span>';
  RISK_FIELDS.forEach(name => {
    const bounds = rb[name] || [null, null];
    html += `<label for="rs_${name}">${name}</label>`;
    html += `<input id="rs_${name}" value="${esc(rs[name]===null||rs[name]===undefined?'':rs[name])}" placeholder="owner value"/>`;
    html += `<div style="display:flex;gap:.25rem">
      <input id="rbmin_${name}" value="${esc(bounds[0]===null||bounds[0]===undefined?'':bounds[0])}" placeholder="min"/>
      <input id="rbmax_${name}" value="${esc(bounds[1]===null||bounds[1]===undefined?'':bounds[1])}" placeholder="max"/>
    </div>`;
  });
  html += `<label>transaction_costs</label><input id="cost_tx" value="${esc(costs.transaction_costs||'')}" placeholder="owner value"/><span></span>`;
  html += `<label>slippage</label><input id="cost_slip" value="${esc(costs.slippage||'')}" placeholder="owner value"/><span></span>`;
  html += `<label>stop_freshness_seconds</label><input id="stop_fresh" value="${esc(p && p.stop_freshness_seconds != null ? p.stop_freshness_seconds : '')}"/><span></span>`;
  html += `<label>max_underlying_age_seconds</label><input id="max_und" value="${esc(p && p.max_underlying_age_seconds != null ? p.max_underlying_age_seconds : '')}"/><span></span>`;
  html += `<label>max_quote_age_seconds</label><input id="max_quote" value="${esc(p && p.max_quote_age_seconds != null ? p.max_quote_age_seconds : '')}"/><span></span>`;
  html += `<label>max_collector_evidence_age_seconds</label><input id="max_coll" value="${esc(p && p.max_collector_evidence_age_seconds != null ? p.max_collector_evidence_age_seconds : '')}"/><span></span>`;
  document.getElementById('risk_form').innerHTML = html;
}
function collectRiskPayload(){
  const risk_settings = {};
  const risk_bounds = {};
  RISK_FIELDS.forEach(name => {
    risk_settings[name] = fieldVal('rs_' + name);
    risk_bounds[name] = [fieldVal('rbmin_' + name), fieldVal('rbmax_' + name)];
  });
  return {
    environment: 'PAPER_LIVE_DATA',
    risk_settings,
    risk_bounds,
    cost_per_lot: {
      transaction_costs: fieldVal('cost_tx'),
      slippage: fieldVal('cost_slip'),
    },
    stop_freshness_seconds: fieldVal('stop_fresh'),
    max_underlying_age_seconds: fieldVal('max_und'),
    max_quote_age_seconds: fieldVal('max_quote'),
    max_collector_evidence_age_seconds: fieldVal('max_coll'),
  };
}
async function loadRisk(){
  const r = await fetch('/api/risk');
  const p = await r.json();
  if (p.error) { document.getElementById('msg').textContent = p.error; return; }
  renderRiskForm(p);
}
async function saveRisk(){
  document.getElementById('msg').textContent = '';
  const r = await fetch('/api/risk', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify(collectRiskPayload()),
  });
  const p = await r.json();
  if (p.error) { document.getElementById('msg').textContent = p.error; document.getElementById('risk_errors').textContent = p.error; return; }
  document.getElementById('msg').textContent = 'Risk settings saved. Confirm profile before START.';
  renderRiskForm(p);
}
async function confirmRisk(){
  document.getElementById('msg').textContent = '';
  const r = await fetch('/api/risk/confirm', {method:'POST'});
  const p = await r.json();
  if (p.error) { document.getElementById('msg').textContent = p.error; return; }
  document.getElementById('msg').textContent = 'Risk profile confirmed for START.';
  renderRiskForm(p);
  await refresh();
}
async function refresh(){
  try {
    const r = await fetch('/api/snapshot');
    const s = await r.json();
    document.getElementById('app_state').textContent = s.app_state || '—';
    kv(document.getElementById('dash'), [
      ['controller', s.controller_state],
      ['runtime', s.runtime_state],
      ['admits_allowed', s.admits_allowed],
      ['paper_admission', s.paper_admission ? (s.paper_admission.state + (s.paper_admission.reason ? ' — ' + s.paper_admission.reason : '')) : '—'],
      ['feed_health', s.feed_health ? (s.feed_health.state + ' ' + s.feed_health.reason_code + ' (recovery ' + s.feed_health.recovery + ')') : 'not reported'],
      ['live_quotes', s.live_quotes_reached_paper],
      ['overall', s.dashboard && s.dashboard.overall],
      ['collector', s.dashboard && s.dashboard.collector],
      ['reconciliation', s.dashboard && s.dashboard.reconciliation],
      ['trades_today', s.pnl && s.pnl.trades_today],
      ['realised_pnl', s.pnl && s.pnl.realised],
      ['unrealised_pnl', s.pnl && s.pnl.unrealised],
      ['active_risk_profile', s.active_risk_profile_id],
      ['risk_confirmed', s.risk_confirmation && s.risk_confirmation.confirmed],
      ['reason', s.reason],
      ['missing', (s.missing_dependencies||[]).join(',') || 'none'],
    ]);
    const u = s.underlying || {};
    const o = s.options_market || {};
    kv(document.getElementById('market'), [
      ['underlying_state', u.state],
      ['nifty_last', u.last_close],
      ['bar_at', u.last_bar_at],
      ['bar_source', u.source],
      ['options_allowed', o.allowed],
      ['options_reason', o.reason_code],
      ['ce_fresh', o.ce_fresh],
      ['pe_fresh', o.pe_fresh],
      ['last_eval', s.last_evaluation_at],
      ['sentiment/bias', s.trade_signal && s.trade_signal.bias],
    ]);
    const sig = s.trade_signal || {};
    kv(document.getElementById('signal'), [
      ['status', sig.status],
      ['contract', sig.selected_symbol],
      ['reason', sig.reason_code],
      ['detail', sig.reason_detail],
      ['evaluated_at', sig.evaluated_at],
    ]);
    const p = s.open_position || {};
    kv(document.getElementById('position'), [
      ['trade_id', p.trade_id],
      ['symbol', p.symbol],
      ['type', p.option_type],
      ['qty', p.quantity],
      ['entry', p.entry_premium],
      ['mark', p.current_premium],
      ['stop', p.stop_premium],
      ['target', p.target_premium],
      ['unrealised', p.unrealised_pnl],
      ['entry_time', p.entry_time],
    ]);
    document.getElementById('closed').innerHTML = (s.closed_trades||[]).map(t =>
      `<tr><td>${esc(t.trade_id)}</td><td>${esc(t.symbol)}</td><td>${esc(t.net_pnl)}</td><td>${esc(t.exit_reason)}</td></tr>`
    ).join('');
    document.getElementById('cands').innerHTML = (s.candidates||[]).map(c =>
      `<tr><td>${esc(c.status)}</td><td>${esc(c.selected_symbol)}</td><td>${esc(c.reason_code)}</td></tr>`
    ).join('');
    document.getElementById('alerts').innerHTML = (s.alerts||[]).map(a =>
      `<li class="${a.severity==='CRITICAL'?'bad':(a.severity==='WARNING'?'warn':'')}">${esc(a.severity)} ${esc(a.code)} — ${esc(a.detail)}</li>`
    ).join('');
    document.getElementById('activity').innerHTML = (s.activity||[]).map(a =>
      `<li>${esc(a.at)} · ${esc(a.kind)} · ${esc(a.detail)}</li>`
    ).join('');
  } catch (e) {
    document.getElementById('msg').textContent = 'UI refresh failed: ' + e;
  }
}
async function ctrl(action){
  document.getElementById('msg').textContent = '';
  try {
    const r = await fetch('/api/control/' + action, {method:'POST'});
    const s = await r.json();
    if (s.error) document.getElementById('msg').textContent = s.error;
    await refresh();
    await loadRisk();
  } catch (e) {
    document.getElementById('msg').textContent = String(e);
  }
}
loadRisk();
refresh();
setInterval(refresh, 2000);
</script>
</body>
</html>
""".replace("__RISK_FIELDS__", json.dumps(list(RISK_SETTING_FIELDS)))


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, default=str).encode("utf-8")


def _read_json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or "0")
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise LivePaperAppError("json_body_must_be_object")
    return data


class EndpointResultCache:
    """Thread-safe input-versioned + TTL cache for read-only engine endpoints."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 4.0,
        stamp_ttl_seconds: float = 2.0,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = max(0.0, float(ttl_seconds))
        self._stamp_ttl = max(0.0, float(stamp_ttl_seconds))
        self._clock = clock_fn
        self._lock = threading.Lock()
        self._stamp_lock = threading.Lock()
        self._entries: dict[str, tuple[float, Any, dict[str, Any]]] = {}
        self._cached_db_stamp: tuple[float, Any] | None = None

    def get_db_stamp(self, db_stamp_fn: Callable[[], Any]) -> tuple[Any, bool]:
        """Return (db_stamp, stamp_cache_hit) with single-flight bounded TTL."""
        now = self._clock()
        with self._stamp_lock:
            if self._cached_db_stamp is not None:
                stored_at, cached_val = self._cached_db_stamp
                if (now - stored_at) < self._stamp_ttl:
                    return cached_val, True
            val = db_stamp_fn()
            self._cached_db_stamp = (self._clock(), val)
            return val, False

    def get_or_compute(
        self,
        key: str,
        *,
        input_stamp_fn: Callable[[], Any],
        compute_fn: Callable[[], dict[str, Any]],
        should_cache_fn: Callable[[dict[str, Any]], bool] | None = None,
        db_stamp_fn: Callable[[], Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Return (payload, cache_hit). Never caches errors or stale input stamps."""
        stamp_error = False
        if db_stamp_fn is not None:
            try:
                db_stamp, _ = self.get_db_stamp(db_stamp_fn)
                stamp = (db_stamp, input_stamp_fn())
            except Exception:  # noqa: BLE001
                with self._stamp_lock:
                    self._cached_db_stamp = None
                stamp_error = True
                stamp = None
        else:
            stamp = input_stamp_fn()

        if not stamp_error:
            now = self._clock()
            with self._lock:
                entry = self._entries.get(key)
                if entry is not None:
                    stored_at, cached_stamp, cached_payload = entry
                    if cached_stamp == stamp and (now - stored_at) < self._ttl:
                        return cached_payload, True

        payload = compute_fn()
        if not stamp_error and (should_cache_fn is None or should_cache_fn(payload)):
            with self._lock:
                self._entries[key] = (self._clock(), stamp, payload)
        return payload, False

    def invalidate(self) -> None:
        with self._lock:
            self._entries.clear()
        with self._stamp_lock:
            self._cached_db_stamp = None


def make_handler(
    app: LivePaperApplication,
    *,
    on_shutdown: Callable[[], None] | None = None,
    started_monotonic: float | None = None,
    account_service: AccountSnapshotService | None = None,
):
    account_service = account_service or default_account_service()
    cmd_lock = threading.Lock()
    cmd_cache: OrderedDict[str, tuple[int, dict[str, Any]]] = OrderedDict()
    endpoint_cache = EndpointResultCache(ttl_seconds=4.0, stamp_ttl_seconds=2.0)
    t0 = started_monotonic if started_monotonic is not None else time.monotonic()

    def _local_stamp() -> tuple[Any, ...]:
        paths_obj = getattr(app, "paths", None)
        jpath = getattr(paths_obj, "journal", None)
        dpath = getattr(paths_obj, "desk_config", None)
        j_mtime = jpath.stat().st_mtime if jpath and hasattr(jpath, "exists") and jpath.exists() else None
        d_mtime = dpath.stat().st_mtime if dpath and hasattr(dpath, "exists") and dpath.exists() else None
        return (j_mtime, d_mtime)

    def _db_stamp() -> tuple[str | None, str | None]:
        b1 = read_ops_completed_bars(timeframe="1m", limit=1)
        b5 = read_ops_completed_bars(timeframe="5m", limit=1)
        if getattr(b1, "error", None) or getattr(b5, "error", None):
            raise RuntimeError(b1.error or b5.error or "ops_bars_unavailable")
        ts1 = b1.bars[-1].timestamp.isoformat() if b1.bars else None
        ts5 = b5.bars[-1].timestamp.isoformat() if b5.bars else None
        return (ts1, ts5, settlement_provider_from_env().stamp())
    forbidden = frozenset(
        {
            "place_order",
            "submit_order",
            "submit_broker_order",
            "modify_order",
            "cancel_order",
            "enable_real_execution",
            "order_mutation",
        }
    )

    def _record_cache(req_id: str, code: int, payload: dict[str, Any]) -> None:
        if not req_id:
            return
        with cmd_lock:
            cmd_cache[req_id] = (code, payload)
            while len(cmd_cache) > 256:
                cmd_cache.popitem(last=False)

    def _execute_command(action: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        act = str(action or "").strip().lower()
        if not act:
            return 400, {"accepted": False, "status": "REJECTED", "message": "Command action must not be empty.", "data": {}}
        if act in forbidden:
            return 403, {
                "accepted": False,
                "status": "REFUSED",
                "message": (
                    f"Command '{act}' refused: REAL_EXECUTION_AVAILABLE={REAL_EXECUTION_AVAILABLE}, "
                    f"order_mutation_enabled={order_mutation_enabled()}."
                ),
                "data": {},
            }
        if act == "refresh":
            return 200, {"accepted": True, "status": "OK", "message": "Engine snapshot refreshed.", "data": app.snapshot()}
        if act == "validate_risk_draft":
            cfg, errors = validate_profile_dict(dict(payload))
            if errors:
                return 200, {
                    "accepted": False,
                    "status": "INVALID_RISK_CONFIG",
                    "message": f"Risk validation failed: {'; '.join(errors)}",
                    "data": {},
                }
            return 200, {
                "accepted": True,
                "status": "VALIDATED_NOT_SAVED",
                "message": "Risk draft passed deterministic engine validation (read-only: file not overwritten).",
                "data": {"environment": cfg.environment},
            }
        if act == "paper_save_risk_profile":
            if not payload:
                return 200, {"accepted": False, "status": "INVALID_RISK_CONFIG", "message": "Risk profile payload must be a non-empty object.", "data": {}}
            try:
                out = app.save_risk_profile(dict(payload))
            except Exception as exc:  # noqa: BLE001
                return 409, {"accepted": False, "status": "REFUSED", "message": f"PAPER save_risk_profile refused: {_safe_refusal(exc)}", "data": {}}
            return 200, {
                "accepted": True,
                "status": "SAVED_UNCONFIRMED",
                "message": f"Risk profile saved ({out.get('risk_profile_id', 'OK')}). Explicit Confirm / Activate Risk Profile is required before START.",
                "data": dict(out) if isinstance(out, dict) else {},
            }
        if act in ("paper_start", "paper_pause", "paper_resume", "paper_stop", "paper_confirm_risk"):
            method_name = "confirm_risk_profile" if act == "paper_confirm_risk" else act.split("_", 1)[1]
            fn = getattr(app, method_name, None)
            if not callable(fn):
                return 400, {"accepted": False, "status": "UNSUPPORTED", "message": f"Unsupported action: {act}", "data": {}}
            try:
                out = fn()
            except Exception as exc:  # noqa: BLE001
                return 409, {"accepted": False, "status": "REFUSED", "message": f"PAPER {method_name} refused: {_safe_refusal(exc)}", "data": {}}
            return 200, {
                "accepted": True,
                "status": "OK",
                "message": f"PAPER {method_name} executed.",
                "data": dict(out) if isinstance(out, dict) else {},
            }
        return 400, {"accepted": False, "status": "UNSUPPORTED", "message": f"Command '{act}' is not enabled.", "data": {}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep server quiet; activity belongs in the app snapshot.
            return

        def _local_names(self) -> set[str]:
            port = int(self.server.server_address[1])
            return {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

        def _refuse_foreign(self, *, state_changing: bool) -> bool:
            """403 for DNS-rebinding hosts and, on POST, cross-site browser requests."""
            host = (self.headers.get("Host") or "").strip().lower()
            reason = None
            if host and host not in self._local_names():
                reason = "host_not_loopback"
            elif state_changing:
                origin = (self.headers.get("Origin") or "").strip().lower()
                if origin and origin.removeprefix("http://") not in self._local_names():
                    reason = "cross_origin_request"
                elif (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site":
                    reason = "cross_site_request"
            if reason is None:
                return False
            self._send(403, _json_bytes({"error": "forbidden", "reason": reason}), "application/json")
            return True

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _decision_payload(self, *, record: bool) -> dict[str, Any]:
            paths_obj = getattr(app, "paths", None)
            journal_path = getattr(paths_obj, "journal", None)
            desk_cfg_path = getattr(paths_obj, "desk_config", None)
            intel: list[Any] = []
            now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
            dec, hist = run_trade_decision_cycle(
                journal_path=journal_path,
                desk_config_path=desk_cfg_path,
                now=now_ist,
                record=record,
                intel_sink=intel.append,
            )
            qualification = qualify_engine_decision(
                dec, intel[0] if intel else None, now=now_ist, desk_config_path=desk_cfg_path,
            )

            def _ser(r: Any) -> dict[str, Any]:
                return {
                    "decision_id": r.decision_id,
                    "evaluated_at": r.evaluated_at,
                    "candle_timestamp_1m": r.candle_timestamp_1m,
                    "candle_timestamp_5m": r.candle_timestamp_5m,
                    "market_bias": r.market_bias,
                    "regime": r.regime,
                    "setup_classification": r.setup_classification,
                    "confirmation_status": r.confirmation_status,
                    "passed_conditions": list(r.passed_conditions),
                    "failed_conditions": list(r.failed_conditions),
                    "invalidation_conditions": list(r.invalidation_conditions),
                    "risk_status": r.risk_status,
                    "risk_summary": r.risk_summary,
                    "final_decision": r.final_decision,
                    "explanation": r.explanation,
                    "executable_options_ready": r.executable_options_ready,
                }

            return {
                "current": _ser(dec),
                "history": [_ser(h) for h in hist],
                "qualification": qualification.to_payload(),
            }

        def do_GET(self) -> None:  # noqa: N802
            if self._refuse_foreign(state_changing=False):
                return
            parsed = urlparse(self.path)
            path = parsed.path
            if path in ("/", "/index.html"):
                data = _PAGE.encode("utf-8")
                self._send(200, data, "text/html; charset=utf-8")
                return
            if path == "/api/bars":
                qs = parse_qs(parsed.query)
                tf = str((qs.get("timeframe") or ["1m"])[0] or "1m")
                try:
                    limit = max(1, min(1000, int((qs.get("limit") or ["240"])[0])))
                except ValueError:
                    limit = 240
                raw_before = (qs.get("before") or [None])[0]
                before_dt: datetime | None = None
                if raw_before:
                    try:
                        before_dt = datetime.fromisoformat(str(raw_before))
                    except ValueError:
                        before_dt = None
                res = read_ops_completed_bars(timeframe=tf, limit=limit, before=before_dt)
                states = (
                    settlement_provider_from_env().bar_settlement(tf, res.bars[0].timestamp, res.bars[-1].timestamp)
                    if res.bars else None
                ) or {}
                now_bars = datetime.now().astimezone()

                def _settlement(b: Any) -> dict[str, Any]:
                    try:
                        key = CandleKey("NIFTY", str(b.timeframe), b.timestamp)
                    except ValueError:
                        return {"settlement_state": None, "settlement_age_s": None}
                    known = states.get(key.bar_time)
                    state, age = display_state(key, now=now_bars, known=known)
                    out: dict[str, Any] = {"settlement_state": state, "settlement_age_s": age}
                    version = getattr(known, "canonical_version", None)
                    canonical = getattr(known, "canonical", None)
                    if version is not None and canonical is not None:
                        out["canonical_version"] = int(version)
                        out["canonical_ohlc"] = [float(p) for p in canonical.prices()]
                    return out

                payload = {
                    "symbol": res.symbol,
                    "timeframe": res.timeframe,
                    "source": res.source,
                    "bar_source": res.bar_source,
                    "last_bar_at": res.last_bar_at.isoformat() if res.last_bar_at is not None else "NOT AVAILABLE",
                    "age_seconds": res.age_seconds,
                    "freshness": res.freshness,
                    "error": res.error,
                    "bars": [
                        {
                            "timestamp": b.timestamp.isoformat(),
                            "open": float(b.open),
                            "high": float(b.high),
                            "low": float(b.low),
                            "close": float(b.close),
                            "volume": int(b.volume or 0),
                            "source": str(b.source or "UNKNOWN"),
                            "timeframe": str(b.timeframe),
                            **_settlement(b),
                        }
                        for b in res.bars
                    ],
                }
                self._send(200, _json_bytes(payload), "application/json")
                return
            if path == "/api/decision":
                payload, _ = endpoint_cache.get_or_compute(
                    "decision",
                    input_stamp_fn=_local_stamp,
                    db_stamp_fn=_db_stamp,
                    compute_fn=lambda: self._decision_payload(record=False),
                    should_cache_fn=lambda p: not bool((p.get("current") or {}).get("final_decision") == "ERROR"),
                )
                self._send(200, _json_bytes(payload), "application/json")
                return
            if path == "/api/intelligence":
                qs = parse_qs(parsed.query)
                try:
                    h_limit = max(1, min(100, int((qs.get("history_limit") or ["25"])[0])))
                except ValueError:
                    h_limit = 25

                def _compute_intel() -> dict[str, Any]:
                    journal_path = getattr(getattr(app, "paths", None), "journal", None)
                    observed = collect_engine_observation(
                        account_service=account_service,
                        journal_path=journal_path,
                        record_history=True,
                    )
                    payload = dict(observed.get("intelligence") or {})
                    hist = list_analysis_history(journal_path, limit=h_limit)
                    payload["history"] = [
                            {
                                "recorded_at": h.recorded_at,
                                "candle_timestamp": h.candle_timestamp,
                                "timeframe": h.timeframe,
                                "source": h.source,
                                "freshness": h.freshness,
                                "last_close": h.last_close,
                                "bias": h.bias,
                                "trend": h.trend,
                                "momentum": h.momentum,
                                "volatility_pct": h.volatility_pct,
                                "strategy_assessment": h.strategy_assessment,
                                "candidate_status": h.candidate_status,
                                "rejection_reason": h.rejection_reason,
                                "warnings": h.warnings,
                            }
                            for h in hist
                        ]
                    return payload

                payload, _ = endpoint_cache.get_or_compute(
                    f"intelligence:{h_limit}",
                    input_stamp_fn=lambda: (),
                    db_stamp_fn=_db_stamp,
                    compute_fn=_compute_intel,
                    should_cache_fn=lambda p: bool(p.get("available")) and p.get("error") is None,
                )
                self._send(200, _json_bytes(payload), "application/json")
                return
            if path == "/api/health":
                snap = app.snapshot()
                try:
                    observed = collect_engine_observation(account_service=account_service)
                    readiness = observed.get("execution_readiness") or default_offline_readiness().to_dict()
                    account_observation = observed.get("account_observation")
                    unified_health = observed.get("unified_health")
                    m9_execution = observed.get("m9_execution")
                    m10_readiness = observed.get("m10_readiness")
                    m11_execution = observed.get("m11_execution")
                except Exception:  # noqa: BLE001
                    readiness = default_offline_readiness().to_dict()
                    account_observation = None
                    unified_health = None
                    m9_execution = None
                    m10_readiness = None
                    m11_execution = None
                self._send(
                    200,
                    _json_bytes(
                        {
                            "status": "OK",
                            "service": "qorvex_paper_engine",
                            "pid": os.getpid(),
                            "app_state": snap.get("app_state"),
                            "session_id": snap.get("session_id"),
                            "real_execution_available": REAL_EXECUTION_AVAILABLE,
                            "order_mutation_enabled": order_mutation_enabled(),
                            "execution_readiness": readiness,
                            "account_observation": account_observation,
                            "unified_health": unified_health,
                            "m9_execution": m9_execution,
                            "m10_readiness": m10_readiness,
                            "m11_execution": m11_execution,
                            "uptime_seconds": round(max(0.0, time.monotonic() - t0), 3),
                        }
                    ),
                    "application/json",
                )
                return
            if path == "/api/account":
                try:
                    observed = collect_engine_observation(account_service=account_service)
                    payload = observed.get("account_observation") or {
                        "freshness": "UNAVAILABLE",
                        "reason": observed.get("account_error") or "broker_account_unavailable",
                        "genuine": False,
                        "figures_display": "UNAVAILABLE",
                    }
                except Exception as exc:  # noqa: BLE001
                    payload = {
                        "freshness": "UNAVAILABLE",
                        "reason": f"account_observation_failed:{type(exc).__name__}",
                        "genuine": False,
                        "figures_display": "UNAVAILABLE",
                    }
                self._send(200, _json_bytes(payload), "application/json")
                return
            if path == "/api/unified":
                try:
                    observed = collect_engine_observation(account_service=account_service)
                    payload = observed.get("unified_health") or {"error": "unified_unavailable"}
                except Exception as exc:  # noqa: BLE001
                    payload = {"error": f"unified_observation_failed:{type(exc).__name__}"}
                self._send(200, _json_bytes(payload), "application/json")
                return
            if path == "/api/snapshot":
                self._send(200, _json_bytes(app.snapshot()), "application/json")
                return
            if path == "/api/risk":
                self._send(200, _json_bytes(app.get_risk_profile()), "application/json")
                return
            self._send(404, b'{"error":"not_found"}', "application/json")

        def do_POST(self) -> None:  # noqa: N802
            if self._refuse_foreign(state_changing=True):
                return
            path = urlparse(self.path).path
            try:
                if path == "/api/shutdown":
                    self._send(200, _json_bytes({"status": "SHUTTING_DOWN", "pid": os.getpid()}), "application/json")
                    if callable(on_shutdown):
                        threading.Thread(target=on_shutdown, daemon=True).start()
                    return
                if path == "/api/command":
                    body = _read_json_body(self)
                    req_id = str(body.get("request_id") or "").strip()
                    if req_id:
                        with cmd_lock:
                            cached = cmd_cache.get(req_id)
                        if cached is not None:
                            c_code, c_payload = cached
                            dedup = dict(c_payload)
                            dedup["deduplicated"] = True
                            self._send(c_code, _json_bytes(dedup), "application/json")
                            return
                    c_code, c_payload = _execute_command(
                        str(body.get("action") or ""),
                        dict(body.get("payload") or {}) if isinstance(body.get("payload"), dict) else {},
                    )
                    endpoint_cache.invalidate()
                    _record_cache(req_id, c_code, c_payload)
                    self._send(c_code, _json_bytes(c_payload), "application/json")
                    return
                if path == "/api/risk":
                    body = _read_json_body(self)
                    payload = app.save_risk_profile(body)
                    endpoint_cache.invalidate()
                    self._send(200, _json_bytes(payload), "application/json")
                    return
                if path == "/api/risk/confirm":
                    payload = app.confirm_risk_profile()
                    endpoint_cache.invalidate()
                    self._send(200, _json_bytes(payload), "application/json")
                    return
                if path == "/api/decision/evaluate":
                    endpoint_cache.invalidate()
                    self._send(200, _json_bytes(self._decision_payload(record=True)), "application/json")
                    return
                if not path.startswith("/api/control/"):
                    self._send(404, b'{"error":"not_found"}', "application/json")
                    return
                action = path.rsplit("/", 1)[-1]
                if action == "start":
                    payload = app.start()
                elif action == "pause":
                    payload = app.pause()
                elif action == "resume":
                    payload = app.resume()
                elif action == "stop":
                    payload = app.stop()
                else:
                    self._send(400, _json_bytes({"error": "unknown_action"}), "application/json")
                    return
                self._send(200, _json_bytes(payload), "application/json")
            except LivePaperAppError as error:
                body = app.snapshot()
                body["error"] = _safe_refusal(error)
                self._send(409, _json_bytes(body), "application/json")
            except json.JSONDecodeError:
                self._send(400, _json_bytes({"error": "invalid_json"}), "application/json")
            except Exception as error:  # noqa: BLE001 - class name only
                self._send(
                    500,
                    _json_bytes({"error": type(error).__name__}),
                    "application/json",
                )

    return Handler


LOOPBACK_BIND_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class LivePaperAppServer:
    def __init__(
        self,
        app: LivePaperApplication,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
        on_shutdown: Callable[[], None] | None = None,
        account_service: AccountSnapshotService | None = None,
    ) -> None:
        if host not in LOOPBACK_BIND_HOSTS:
            raise ValueError(f"non_loopback_bind_refused:{host}")
        self.app = app
        self.host = host
        self.port = port
        self._on_shutdown = on_shutdown
        self._account_service = account_service or default_account_service()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._bound_port: int = port

    @property
    def bound_port(self) -> int:
        return self._bound_port

    def start(self) -> str:
        handler = make_handler(self.app, on_shutdown=self._on_shutdown, account_service=self._account_service)
        self._httpd = ThreadingHTTPServer((self.host, self.port), handler)
        self._bound_port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="live-paper-ui", daemon=True)
        self._thread.start()
        return f"http://{self.host}:{self._bound_port}/"

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._httpd = None
        self._thread = None
