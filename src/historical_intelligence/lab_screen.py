"""PySide6 Historical Intelligence Lab screen (research only).

All dataset, analytics and experiment work runs on a background QThreadPool so
the terminal never freezes. The lab database is opened lazily on first display.
Nothing on this screen can reach live trading, risk or execution state.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QDate, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.desktop_app.models import CompletedBarItem
from src.qorvex_ui.theme import QORVEX_COLORS
from src.qorvex_ui.widgets import FinancialCandlestickChart, InstitutionalTable, KeyValueMatrix, QorvexPanel, StatusBadge

from .discovery.hypotheses import DOMAINS, STATUS_TIER
from .discovery.store import DEFAULT_DISCOVERY_DB_RELATIVE, DEFAULT_M34_DB_RELATIVE, load_artifacts, load_catalogue
from .experiments import (
    ENTRY_RULES,
    NET_UNAVAILABLE,
    RULE_DESCRIPTIONS,
    SPLIT_IS_OOS,
    SPLIT_NONE,
    SPLIT_WALK_FORWARD,
    ExperimentSpec,
)
from .models import RESEARCH_DISCLAIMER, SUPPORTED_TIMEFRAMES, ChartSeries

HISTORICAL_LAB_SECTION = "Historical Intelligence Lab"

_RULE_DEFAULT_PARAMS = {
    "TREND_CONTINUATION": {"lookback": 12},
    "BREAKOUT": {},
    "MEAN_REVERSION": {"lookback": 20, "z": 2.0},
    "MOMENTUM_EXHAUSTION": {"p_min": 6, "lookback": 12},
    "TIME_OF_DAY": {"entry_time": "10:00", "direction": "LONG"},
}


def _fmt(v: Any, digits: int = 4) -> str:
    if v is None:
        return "--"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


class _Signals(QObject):
    finished = Signal(str, int, object, object)


class _Task(QRunnable):
    def __init__(self, kind: str, seq: int, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self.kind, self.seq, self.fn = kind, seq, fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001
            self.signals.finished.emit(self.kind, self.seq, None, exc)
            return
        self.signals.finished.emit(self.kind, self.seq, result, None)


# ---------------------------------------------------------------------- M3.3 discovery catalogue (read-only)

DISCOVERY_RESEARCH_BANNER = (
    "RESEARCH ONLY — historical discovery catalogue on NIFTY 50 index candles. Not a trading signal, forecast or "
    "recommendation, and not connected to the engine or execution. VALIDATED means the historical evidence passed "
    "every pre-registered check; PROMISING and EXPLORATORY are not established. Net figures use the approved INR "
    "10,000 research cost model on the index, not options.")
DISCOVERY_COLUMNS = ["Rank", "ID", "Domain", "Hypothesis", "Origin", "Status", "Holdout n", "Holdout effect",
                     "Holdout p", "Holdout net % (events)", "Economic verdict"]


def _dfmt(v: Any, digits: int = 4) -> str:
    if v is None:
        return "--"
    if isinstance(v, float):
        return f"{v:.{digits}g}" if abs(v) < 1e-3 and v != 0 else f"{v:.{digits}f}"
    return str(v)


def discovery_rows(results: list[dict[str, Any]], domain: str | None = None, status: str | None = None,
                   text: str = "") -> list[dict[str, Any]]:
    t = text.strip().lower()
    out = [r for r in results
           if (not domain or r["domain"] == domain)
           and (not status or r.get("current_status", r["status"]) == status)
           and (not t or t in (r["hypothesis_id"] + " " + r["title"]).lower())]
    return sorted(out, key=lambda r: r.get("rank", 10 ** 6))


def discovery_row_cells(r: dict[str, Any]) -> list[str]:
    h = ((r.get("raw") or {}).get("blocks") or {}).get("HOLDOUT") or {}
    eff = h.get("mean") if r["kind"] == "EVENT" else h.get("effect")
    return [str(r.get("rank", "")), r["hypothesis_id"], r["domain"], r["title"],
            "AUTONOMOUS" if r["origin"] != "PRE_SPECIFIED" else "PRE-SPECIFIED", r.get("current_status", r["status"]),
            _dfmt(h.get("n")), _dfmt(eff), _dfmt(h.get("p")),
            _dfmt(h.get("net_mean")) if r["kind"] == "EVENT" else "n/a", r["economic_verdict"]]


def discovery_detail_text(r: dict[str, Any], run: dict[str, Any] | None) -> str:
    s = r.get("spec") or {}
    rk = r.get("ranking") or {}
    checks = "; ".join(f"{c['name']} {'PASS' if c['passed'] else 'FAIL'}" for c in r.get("checks") or []) or "--"
    lines = [f"{r['hypothesis_id']} — {r['title']}",
             f"Status: {r.get('current_status', r['status'])} (published {r['status']}); economic verdict: "
             f"{r['economic_verdict']}; domain {r['domain']} {DOMAINS.get(r['domain'], '')}; origin {r['origin']}",
             "", "What it means:", r.get("explanation", ""), "",
             f"Hypothesis: {s.get('statement', '--')}", f"Null hypothesis: {s.get('null_hypothesis', '--')}",
             f"Measurement: {s.get('measurement', '--')}", f"Motivation: {s.get('motivation', '--')}",
             f"Tested direction: {r.get('tested_direction') or '--'} (source: {r.get('direction_source') or '--'})",
             f"Parameters: {json.dumps(s.get('params'), sort_keys=True)}", "",
             "Status reasons: " + "; ".join(r.get("reasons") or ["--"]), f"Checks: {checks}", ""]
    if rk:
        se = rk.get("statistical_evidence") or {}
        lines += ["Ranking dimensions (shown separately; no combined score):",
                  f"  holdout p {_dfmt(se.get('holdout_p'))}, z {_dfmt(se.get('holdout_z'))}, BH q "
                  f"{_dfmt(se.get('bh_q'))}; retention {_dfmt(rk.get('oos_retention'))}; samples "
                  f"{rk.get('sample_size')}; stability {rk.get('stability')}; robustness {rk.get('robustness')}; "
                  f"net value {rk.get('net_economic_value')}; drawdown {_dfmt(rk.get('drawdown'))}", ""]
    if run:
        lines.append(f"Provenance: run {run['run_id']} ({run['partition']}) on {run['dataset_id']}; results hash "
                     f"{run['results_hash']}; hypothesis fingerprint {r.get('fingerprint')}")
    return "\n".join(lines)


class DiscoveryCatalogueWidget(QWidget):
    """Read-only view of the latest published discovery run (SQLite mode=ro, background load)."""

    def __init__(self, db_path: Path | str | None = None, parent: QWidget | None = None, *,
                 domains: str | None = None, banner: str = DISCOVERY_RESEARCH_BANNER,
                 script_hint: str = "scripts/run_m3_3_discovery_research.py") -> None:
        super().__init__(parent)
        self.db_path = Path(db_path) if db_path else Path(__file__).resolve().parents[2] / DEFAULT_DISCOVERY_DB_RELATIVE
        self.domains = domains
        self.script_hint = script_hint
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._seq = 0
        self._loaded = False
        self.catalogue: dict[str, Any] | None = None
        self._rows: list[dict[str, Any]] = []
        self.last_error: str | None = None
        lay = QVBoxLayout(self)
        self.banner = QLabel(banner)
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(f"background-color: {QORVEX_COLORS['crimson_bg']}; color: {QORVEX_COLORS['crimson']};"
                                  " padding: 6px; font-weight: 700;")
        lay.addWidget(self.banner)
        bar = QHBoxLayout()
        self.partition_badge = StatusBadge("NOT LOADED", "NEUTRAL")
        bar.addWidget(self.partition_badge)
        self.run_lbl = QLabel("Discovery catalogue not loaded.")
        self.run_lbl.setWordWrap(True)
        bar.addWidget(self.run_lbl, 1)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        bar.addWidget(self.refresh_btn)
        lay.addLayout(bar)
        filt = QHBoxLayout()
        filt.addWidget(QLabel("Domain"))
        self.domain_combo = QComboBox()
        self.domain_combo.addItem("All domains", None)
        for k, v in DOMAINS.items():
            if not domains or k in domains:
                self.domain_combo.addItem(f"{k} — {v}", k)
        filt.addWidget(self.domain_combo)
        filt.addWidget(QLabel("Status"))
        self.status_combo = QComboBox()
        self.status_combo.addItem("All statuses", None)
        for s in sorted(STATUS_TIER, key=STATUS_TIER.get):
            self.status_combo.addItem(s, s)
        filt.addWidget(self.status_combo)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search ID or title")
        filt.addWidget(self.search, 1)
        for w in (self.domain_combo, self.status_combo):
            w.currentIndexChanged.connect(lambda *_: self.apply_filters())
        self.search.textChanged.connect(lambda *_: self.apply_filters())
        lay.addLayout(filt)
        split = QSplitter(Qt.Orientation.Vertical)
        self.table = InstitutionalTable(DISCOVERY_COLUMNS)
        self.table.itemSelectionChanged.connect(self._on_selected)
        split.addWidget(self.table)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlainText("Select a hypothesis to see its plain-language explanation, definition, checks and "
                                 "provenance.")
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._loaded:
            self.refresh()

    def refresh(self) -> None:
        self._loaded = True
        self._seq += 1
        self.run_lbl.setText("Loading discovery catalogue ...")
        path = self.db_path
        task = _Task("discovery", self._seq, lambda: load_catalogue(path))
        task.signals.finished.connect(self._on_loaded)
        self._pool.start(task)

    def wait_idle(self, timeout_ms: int = 30000) -> None:
        from PySide6.QtCore import QCoreApplication

        for _ in range(4):
            self._pool.waitForDone(timeout_ms)
            QCoreApplication.processEvents()

    def _on_loaded(self, _kind: str, seq: int, result: object, err: object) -> None:
        if seq != self._seq:
            return
        if err is not None:
            self.last_error = f"{type(err).__name__}: {err}"
            self.run_lbl.setText(f"Discovery catalogue unavailable — {self.last_error}")
            return
        self.catalogue = result  # type: ignore[assignment]
        run = result.get("run") if isinstance(result, dict) else None
        if not run:
            self.partition_badge.set_status("NO RUN", "NEUTRAL")
            self.run_lbl.setText(f"No discovery run has been published yet ({self.script_hint}).")
            self._rows = []
            self.table.set_rows([])
            return
        tag = "GENUINE" if run["partition"] == "GENUINE" else "SYNTHETIC"
        self.partition_badge.set_status(tag, "NEUTRAL")
        sm = run.get("summary") or {}
        self.run_lbl.setText(f"Run {run['run_id']} on {run['dataset_id']} [{tag}] — {len(result['results'])} "
                             f"hypotheses (m={sm.get('m')}, Bonferroni alpha/m={_dfmt(sm.get('adjusted_alpha'))}); "
                             f"statuses {sm.get('status_counts')}; published {str(run['created_at'])[:19]}")
        self.apply_filters()

    def apply_filters(self) -> None:
        results = (self.catalogue or {}).get("results") or []
        if self.domains:
            results = [r for r in results if r["domain"] in self.domains]
        self._rows = discovery_rows(results, self.domain_combo.currentData(), self.status_combo.currentData(),
                                    self.search.text())
        self.table.set_rows([discovery_row_cells(r) for r in self._rows], numeric_cols={0, 6, 7, 8, 9})

    def _on_selected(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        row = items[0].row()
        if 0 <= row < len(self._rows):
            self.detail.setPlainText(discovery_detail_text(self._rows[row], (self.catalogue or {}).get("run")))


# ---------------------------------------------------------------------- M3.4 levels / volatility / forward (read-only)

M34_RESEARCH_BANNER = (
    "RESEARCH ONLY — M3.4 previous-session levels, volatility forecasting and forward validation on NIFTY 50 index "
    "candles. Not a trading signal, forecast or recommendation; nothing here changes risk, stops, sizing or "
    "qualification. The previous-range midpoint is an arithmetic midpoint, not VWAP or POC. Sweeps are price-action "
    "proxies, not evidence of stop orders or institutional activity.")
M34_DOMAINS = "LM"
M34_VOL_DOMAINS = "V"
M34_SCRIPT = "scripts/run_m3_4_research.py"


def _r(v: Any, digits: int = 3) -> str:
    return "--" if v is None else (f"{v:.{digits}f}" if isinstance(v, float) else str(v))


def m34_levels_summary(desc: dict[str, Any] | None) -> str:
    if not desc or "levels" not in desc:
        return f"No M3.4 level research published yet ({M34_SCRIPT})."
    m = desc.get("level_methodology") or {}
    lines = ["PREVIOUS-SESSION LEVELS (PDH / PDL / previous-range midpoint) — observed vs placebo-level expectation",
             f"Eligibility: {m.get('eligibility')}", f"Opening classes: {m.get('open_classes')}",
             f"Previous-range classes: {m.get('range_classes')}", ""]
    for ap, t in desc["levels"].items():
        lines.append(f"{ap}:")
        for q, v in (t.get("placebo_adjusted") or {}).items():
            h = v.get("HOLDOUT") or {}
            lines.append(f"  {q:<13} holdout {_r(h.get('observed'))} vs placebo {_r(h.get('placebo_expected'))} "
                         f"(n {h.get('n')})")
    oc = (desc.get("opening_classes") or {}).get("classes") or {}
    if oc:
        lines += ["", "Opening class (all sessions): sessions, reach PDH / MID / PDL, mean open-to-close %"]
        for cls, v in oc.items():
            a = v.get("ALL") or {}
            if a.get("sessions"):
                lines.append(f"  {cls:<26} {a['sessions']:>5}  {_r(a.get('reach_PDH'))} / {_r(a.get('reach_MID'))} / "
                             f"{_r(a.get('reach_PDL'))}  {_r(a.get('oc_return_mean_pct'), 4)}")
    return "\n".join(lines)


def m34_volatility_summary(desc: dict[str, Any] | None) -> str:
    if not desc or "volatility_forecasts" not in desc:
        return f"No M3.4 volatility research published yet ({M34_SCRIPT})."
    lines = ["VOLATILITY FORECASTING — holdout out-of-sample R² of the log forward range versus baselines", ""]
    for w, res in desc["volatility_forecasts"].items():
        parts = []
        for name, mm in res.get("models", {}).items():
            h = (mm.get("periods") or {}).get("HOLDOUT") or {}
            parts.append(f"{name} {_r(h.get('oos_r2_vs_seasonal'))}")
        lines.append(f"  {w:<5} vs SEASONAL: " + ", ".join(parts))
    ap = desc.get("volatility_applications") or {}
    cc = (ap.get("cost_coverage_by_forecast_quintile") or {}).get("probability_range_at_least_cost") or {}
    if cc.get("HOLDOUT"):
        lines += ["", "P(next 60-minute range >= 0.60% round-trip cost) by forecast quintile (holdout): "
                  + ", ".join(f"{q} {_r(p)}" for q, p in cc["HOLDOUT"].items())]
    vc = (desc.get("volatility_conditions") or {}).get("conditions") or {}
    if vc:
        lines += ["", "Realised minus HAR-forecast log range after conditions (holdout):"]
        lines += [f"  {c:<22} {_r((v.get('HOLDOUT') or {}).get('resid_vs_har_mean'))} (n {(v.get('HOLDOUT') or {}).get('n')})"
                  for c, v in vc.items()]
    return "\n".join(lines)


def m34_forward_summary(fw: dict[str, Any] | None, repro: list[dict[str, Any]] | None) -> str:
    if not fw:
        return f"No forward-validation record published yet ({M34_SCRIPT})."
    rp = {r["hypothesis_id"]: r for r in repro or []}
    head = ("FORWARD VALIDATION — BLOCKED (NOT_TESTED)" if fw.get("blocked")
            else f"FORWARD VALIDATION — {fw.get('status_counts')}")
    lines = [head, fw.get("reason", ""), "",
             "Historical VALIDATED status (M3.3) is kept separate from forward confirmation.", "",
             f"{'ID':<12} {'fingerprint':<12} {'holdout reproduced':<19} forward status"]
    for r in fw.get("results") or []:
        lines.append(f"{r['hypothesis_id']:<12} {'verified' if r.get('fingerprint_verified') else 'MISMATCH':<12} "
                     f"{'yes' if rp.get(r['hypothesis_id'], {}).get('match') else 'no':<19} {r['forward_status']}")
    return "\n".join(lines)


class M34ResearchWidget(QWidget):
    """M3.4 research section: level and volatility catalogues plus summaries (read-only, background load)."""

    def __init__(self, db_path: Path | str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_path = Path(db_path) if db_path else Path(__file__).resolve().parents[2] / DEFAULT_M34_DB_RELATIVE
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._seq = 0
        self._loaded = False
        self.artifacts: dict[str, Any] | None = None
        self.last_error: str | None = None
        lay = QVBoxLayout(self)
        self.banner = QLabel(M34_RESEARCH_BANNER)
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(f"background-color: {QORVEX_COLORS['crimson_bg']}; color: {QORVEX_COLORS['crimson']};"
                                  " padding: 6px; font-weight: 700;")
        lay.addWidget(self.banner)
        self.tabs = QTabWidget()
        self.levels_catalogue = DiscoveryCatalogueWidget(self.db_path, domains=M34_DOMAINS, banner="Levels and "
                                                         "level-context hypotheses (domains L, M).",
                                                         script_hint=M34_SCRIPT)
        self.vol_catalogue = DiscoveryCatalogueWidget(self.db_path, domains=M34_VOL_DOMAINS, banner="Volatility "
                                                      "forecasting and expansion / contraction hypotheses (domain V).",
                                                      script_hint=M34_SCRIPT)
        self.levels_text, self.vol_text, self.forward_text = QPlainTextEdit(), QPlainTextEdit(), QPlainTextEdit()
        for w in (self.levels_text, self.vol_text, self.forward_text):
            w.setReadOnly(True)
            w.setPlainText("Not loaded.")
        self.tabs.addTab(self._pair(self.levels_catalogue, self.levels_text), "Previous Session Levels")
        self.tabs.addTab(self._pair(self.vol_catalogue, self.vol_text), "Volatility Forecasting")
        self.tabs.addTab(self.forward_text, "Forward Validation")
        lay.addWidget(self.tabs, 1)

    @staticmethod
    def _pair(top: QWidget, bottom: QWidget) -> QSplitter:
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(top)
        split.addWidget(bottom)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        return split

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._loaded:
            self.refresh()

    def refresh(self) -> None:
        self._loaded = True
        self._seq += 1
        path = self.db_path
        task = _Task("m34", self._seq, lambda: load_artifacts(path))
        task.signals.finished.connect(self._on_loaded)
        self._pool.start(task)

    def wait_idle(self, timeout_ms: int = 30000) -> None:
        from PySide6.QtCore import QCoreApplication

        for _ in range(4):
            self._pool.waitForDone(timeout_ms)
            QCoreApplication.processEvents()
        for w in (self.levels_catalogue, self.vol_catalogue):
            w.wait_idle(timeout_ms)

    def _on_loaded(self, _kind: str, seq: int, result: object, err: object) -> None:
        if seq != self._seq:
            return
        if err is not None:
            self.last_error = f"{type(err).__name__}: {err}"
            self.forward_text.setPlainText(f"M3.4 research unavailable — {self.last_error}")
            return
        arts = (result or {}).get("artifacts") or {} if isinstance(result, dict) else {}
        self.artifacts = arts
        desc = arts.get("descriptive")
        self.levels_text.setPlainText(m34_levels_summary(desc))
        self.vol_text.setPlainText(m34_volatility_summary(desc))
        self.forward_text.setPlainText(m34_forward_summary(arts.get("forward_validation"),
                                                           arts.get("frozen_reproduction")))


# ---------------------------------------------------------------------- M3.5 PDH/PDL breakouts and live model (read-only)

M35_RESEARCH_BANNER = (
    "RESEARCH ONLY — M3.5 post-crossing behaviour at the previous session's high and low, conditional scenarios with "
    "placebo controls, and the frozen live volatility model. Historical conditional frequencies, not probabilities "
    "and not trading signals; nothing here changes risk, stops, sizing or qualification. Forward validation is "
    "deferred.")
M35_SCRIPT = "scripts/run_m3_5_research.py"
M35_DB_NAME = "historical_m35_research.sqlite"
_PERIODS = ("DISCOVERY", "CONFIRMATION", "HOLDOUT")


def m35_breakout_summary(desc: dict[str, Any] | None) -> str:
    bo = (desc or {}).get("breakouts")
    if not bo:
        return f"No M3.5 breakout research published yet ({M35_SCRIPT})."
    counts = bo.get("counts") or {}
    lines = [f"PDH / PDL CROSSING EVENTS — eligible sessions {counts.get('eligible_sessions')}", "",
             f"{'Family':<22} {'all':>6} {'disc':>6} {'conf':>6} {'hold':>6}  confirmation"]
    for fam, row in (counts.get("families") or {}).items():
        ev = row.get("events") or {}
        lines.append(f"{fam:<22} {ev.get('ALL', 0):>6} {ev.get('DISCOVERY', 0):>6} {ev.get('CONFIRMATION', 0):>6} "
                     f"{ev.get('HOLDOUT', 0):>6}  {row.get('confirmation')}")
    lines += ["", "OBSERVED vs PLACEBO-LEVEL EXPECTATION (continuation frequency / net move in ATR units), by period"]
    for fam, by_h in (bo.get("placebo_comparison") or {}).items():
        for h, cell in by_h.items():
            parts = []
            for mt in ("CONTINUATION", "NET_UNITS"):
                for p in _PERIODS:
                    c = (cell.get(mt) or {}).get(p) or {}
                    parts.append(f"{mt[:4]} {p[:4]} {_r(c.get('observed'))}/{_r(c.get('placebo_expected'))} "
                                 f"(n {c.get('n')})")
            lines.append(f"  {fam:<22} {h:>3} bars: " + "; ".join(parts))
    lines += ["", "PDH vs PDL (placebo-adjusted, all periods)"]
    for kind, by_h in (bo.get("symmetry") or {}).items():
        for h, cell in by_h.items():
            c = cell.get("CONTINUATION") or {}
            lines.append(f"  {kind:<12} {h:>3} bars: PDH {_r((c.get('PDH') or {}).get('placebo_adjusted'))} "
                         f"(n {(c.get('PDH') or {}).get('n')}) vs PDL {_r((c.get('PDL') or {}).get('placebo_adjusted'))} "
                         f"(n {(c.get('PDL') or {}).get('n')})")
    cal = (bo.get("calibration") or {}).get("families") or {}
    if cal:
        lines += ["", "CALIBRATION — pre-holdout frequency vs holdout (continuation)", (bo.get("calibration") or {})
                  .get("rule", "")]
        for fam, by_h in cal.items():
            for h, cell in by_h.items():
                c = cell.get("CONTINUATION") or {}
                lines.append(f"  {fam:<22} {h:>3} bars: pre {_r(c.get('pre_holdout_frequency'))} holdout "
                             f"{_r(c.get('holdout_frequency'))} (n {c.get('n_holdout')}) {c.get('status')}")
    return "\n".join(lines)


def m35_scenario_summary(desc: dict[str, Any] | None) -> str:
    sc = (desc or {}).get("scenario_screen")
    if not sc:
        return f"No M3.5 scenario screen published yet ({M35_SCRIPT})."
    lines = ["AUTONOMOUS SCENARIO SCREEN (discovery sessions only; promoted cells are tested like every other "
             "hypothesis and corrected for multiple testing)", ""]
    summ = sc.get("summary") if isinstance(sc, dict) else None
    if summ:
        lines += [f"  {k}: {v}" for k, v in summ.items()]
    for e in (sc.get("log") or [])[:60] if isinstance(sc, dict) else []:
        lines.append(f"  {e.get('family', ''):<22} {str(e.get('where', '')):<46} {e.get('metric', ''):<13} "
                     f"z {_r(e.get('z'), 2)} n {e.get('n')} {'PROMOTED' if e.get('promoted') else ''}")
    return "\n".join(lines)


def m35_volatility_summary(desc: dict[str, Any] | None) -> str:
    vl = (desc or {}).get("volatility_live")
    if not vl:
        return f"No M3.5 live volatility evidence published yet ({M35_SCRIPT})."
    lines = [f"LIVE VOLATILITY MODEL — {vl.get('model')} ({vl.get('source')})", "",
             f"{'Window':<6} {'cov80 hold':>10} {'cov50 hold':>10} {'OOS R2 vs seasonal (hold)':>26}"]
    for w, d in (vl.get("windows") or {}).items():
        cov = ((d.get("coverage") or {}).get("ALL") or {}).get("HOLDOUT") or {}
        err = (d.get("errors") or {}).get("HOLDOUT") or {}
        lines.append(f"{w:<6} {_r(cov.get('inside_80')):>10} {_r(cov.get('inside_50')):>10} "
                     f"{_r(err.get('oos_r2_vs_seasonal')):>26}")
    cv = vl.get("classification_validation") or {}
    if cv:
        lines += ["", "Classification validation (realised next-60m range by class):"]
        lines += [f"  {k}: {v}" for k, v in cv.items()]
    ca = vl.get("condition_adjustments_60m") or {}
    if ca:
        lines += ["", "Mean ATR-model residual after conditions (60m):"]
        lines += [f"  {k}: {v}" for k, v in ca.items()]
    return "\n".join(lines)


def m35_runs_summary(arts: dict[str, Any] | None, catalogue: dict[str, Any] | None) -> str:
    if not arts:
        return f"No M3.5 run published yet ({M35_SCRIPT})."
    run = (catalogue or {}).get("run") or {}
    lines = ["RUNS AND HASHES", f"Run: {arts.get('run_id')}", f"Results hash: {run.get('results_hash')}",
             f"Dataset: {run.get('dataset_id')}", f"Completed: {run.get('created_at')}",
             f"Summary: {run.get('summary')}",
             f"M3.4 inputs: {arts.get('artifacts', {}).get('m34_inputs')}",
             f"Cost model: {arts.get('artifacts', {}).get('cost_model')}"]
    return "\n".join(lines)


class M35ResearchWidget(QWidget):
    """M3.5 research section: breakout and scenario catalogues, live model evidence and provenance (read-only)."""

    def __init__(self, db_path: Path | str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_path = (Path(db_path) if db_path else
                        Path(__file__).resolve().parents[2] / DEFAULT_M34_DB_RELATIVE.with_name(M35_DB_NAME))
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._seq = 0
        self._loaded = False
        self.artifacts: dict[str, Any] | None = None
        self.last_error: str | None = None
        lay = QVBoxLayout(self)
        self.banner = QLabel(M35_RESEARCH_BANNER)
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(f"background-color: {QORVEX_COLORS['crimson_bg']}; color: {QORVEX_COLORS['crimson']};"
                                  " padding: 6px; font-weight: 700;")
        lay.addWidget(self.banner)
        self.tabs = QTabWidget()
        self.breakout_catalogue = DiscoveryCatalogueWidget(self.db_path, domains="P", banner="Post-crossing "
                                                           "behaviour at PDH / PDL (domain P).", script_hint=M35_SCRIPT)
        self.scenario_catalogue = DiscoveryCatalogueWidget(self.db_path, domains="Q", banner="Conditional PDH / PDL "
                                                           "crossing scenarios (domain Q).", script_hint=M35_SCRIPT)
        self.breakout_text, self.scenario_text = QPlainTextEdit(), QPlainTextEdit()
        self.vol_text, self.runs_text = QPlainTextEdit(), QPlainTextEdit()
        for w in (self.breakout_text, self.scenario_text, self.vol_text, self.runs_text):
            w.setReadOnly(True)
            w.setPlainText("Not loaded.")
        self.tabs.addTab(M34ResearchWidget._pair(self.breakout_catalogue, self.breakout_text), "PDH/PDL Breakouts")
        self.tabs.addTab(M34ResearchWidget._pair(self.scenario_catalogue, self.scenario_text), "Scenarios && Placebo")
        self.tabs.addTab(self.vol_text, "Live Volatility Model")
        self.tabs.addTab(self.runs_text, "Runs && Hashes")
        lay.addWidget(self.tabs, 1)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._loaded:
            self.refresh()

    def refresh(self) -> None:
        self._loaded = True
        self._seq += 1
        path = self.db_path
        task = _Task("m35", self._seq, lambda: (load_artifacts(path), load_catalogue(path)))
        task.signals.finished.connect(self._on_loaded)
        self._pool.start(task)

    def wait_idle(self, timeout_ms: int = 30000) -> None:
        from PySide6.QtCore import QCoreApplication

        for _ in range(4):
            self._pool.waitForDone(timeout_ms)
            QCoreApplication.processEvents()
        for w in (self.breakout_catalogue, self.scenario_catalogue):
            w.wait_idle(timeout_ms)

    def _on_loaded(self, _kind: str, seq: int, result: object, err: object) -> None:
        if seq != self._seq:
            return
        if err is not None:
            self.last_error = f"{type(err).__name__}: {err}"
            self.runs_text.setPlainText(f"M3.5 research unavailable — {self.last_error}")
            return
        loaded, catalogue = result if isinstance(result, tuple) else (None, None)
        arts = (loaded or {}).get("artifacts") or {} if isinstance(loaded, dict) else {}
        self.artifacts = arts
        desc = arts.get("descriptive")
        self.breakout_text.setPlainText(m35_breakout_summary(desc))
        self.scenario_text.setPlainText(m35_scenario_summary(desc))
        self.vol_text.setPlainText(m35_volatility_summary(desc))
        self.runs_text.setPlainText(m35_runs_summary(loaded if isinstance(loaded, dict) else None, catalogue))


class LabCandlestickChart(FinancialCandlestickChart):
    """Existing QORVEX candlestick chart plus session-boundary and missing-data markers."""

    def __init__(self, empty_message: str, parent: QWidget | None = None) -> None:
        super().__init__(empty_message, parent=parent)
        self._session_starts: tuple[int, ...] = ()
        self._gap_text: dict[int, str] = {}

    def set_series(self, series: ChartSeries | None) -> None:
        if series is None:
            self._session_starts, self._gap_text = (), {}
            self.set_bars([], label="UNAVAILABLE", force_fit=True)
            return
        self._session_starts = series.session_start_indices
        self._gap_text = {}
        for i, text in series.gap_markers:
            self._gap_text[i] = (self._gap_text[i] + "; " + text) if i in self._gap_text else text
        bars = [CompletedBarItem(timestamp=c.timestamp.isoformat(), open=c.open, high=c.high, low=c.low, close=c.close,
                                 volume=0, source=series.partition, timeframe=series.timeframe)
                for c in series.candles]
        tag = "SYNTHETIC" if series.partition != "GENUINE" else "GENUINE"
        self.set_bars(bars, label=f"{series.dataset_id} {series.timeframe} [{tag}]", force_fit=True)

    def _render_bars(self, bars, *, label, preserve_range=None) -> None:  # type: ignore[override]
        super()._render_bars(bars, label=label, preserve_range=preserve_range)
        if not self._bars:
            return
        lo = min(b.low for b in self._bars)
        hi = max(b.high for b in self._bars)
        for idxs, color, style in ((self._session_starts[1:], QORVEX_COLORS["silver"], Qt.PenStyle.DotLine),
                                   (tuple(self._gap_text), QORVEX_COLORS["crimson"], Qt.PenStyle.DashLine)):
            if not idxs:
                continue
            xs = np.repeat(np.asarray(idxs, dtype=float) - 0.5, 3)
            ys = np.tile(np.array([lo, hi, np.nan]), len(idxs))
            xs[2::3] = np.nan
            curve = pg.PlotCurveItem(xs, ys, connect="finite", pen=pg.mkPen(color, width=1, style=style))
            curve.setOpacity(0.55)
            self._plot.addItem(curve, ignoreBounds=True)

    def _on_mouse_moved(self, pos) -> None:  # type: ignore[override]
        super()._on_mouse_moved(pos)
        if not self._bars or not self._plot.sceneBoundingRect().contains(pos):
            return
        idx = int(round(self._plot.getPlotItem().vb.mapSceneToView(pos).x()))
        if idx in self._gap_text:
            self._readout.setText(self._readout.text() + f"  |  DATA GAP: {self._gap_text[idx]}")

    @property
    def marker_counts(self) -> tuple[int, int]:
        return max(0, len(self._session_starts) - 1), len(self._gap_text)


class HistoricalIntelligenceLabScreen(QWidget):
    def __init__(self, db_path: Path | str | None = None, *, service_factory: Callable[[], Any] | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db_path = db_path
        self._service_factory = service_factory
        self._service: Any = None
        self._started = False
        self._seq: dict[str, int] = {}
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._dataset_id: str | None = None
        self._dataset_range: tuple[date, date] | None = None
        self._last_result: Any = None
        self._journal_selected: str | None = None
        self._journal_revision: int | None = None
        self.last_error: str | None = None
        self._build()

    # ------------------------------------------------------------------ construction

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        self.banner = QLabel("Historical Intelligence Lab — dataset status not yet loaded.")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(f"background-color: {QORVEX_COLORS['crimson_bg']}; color: {QORVEX_COLORS['crimson']};"
                                  " padding: 6px; font-weight: 700;")
        root.addWidget(self.banner)

        bar = QHBoxLayout()
        self.partition_badge = StatusBadge("NO DATASET", "NEUTRAL")
        bar.addWidget(self.partition_badge)
        bar.addWidget(QLabel("Dataset"))
        self.dataset_combo = QComboBox()
        self.dataset_combo.setMinimumWidth(260)
        self.dataset_combo.currentIndexChanged.connect(self._on_dataset_changed)
        bar.addWidget(self.dataset_combo)
        self.fixture_btn = QPushButton("Load engineering fixture (SYNTHETIC)")
        self.fixture_btn.clicked.connect(self.load_engineering_fixture)
        bar.addWidget(self.fixture_btn)
        bar.addWidget(QLabel("Timeframe"))
        self.tf_combo = QComboBox()
        self.tf_combo.addItems(list(SUPPORTED_TIMEFRAMES))
        self.tf_combo.currentIndexChanged.connect(lambda *_: self.reload_view())
        bar.addWidget(self.tf_combo)
        self.all_dates = QCheckBox("All dates")
        self.all_dates.setChecked(True)
        self.all_dates.toggled.connect(self._on_all_dates)
        bar.addWidget(self.all_dates)
        self.date_from = QDateEdit()
        self.date_to = QDateEdit()
        for w in (self.date_from, self.date_to):
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd")
            w.setEnabled(False)
        bar.addWidget(QLabel("From"))
        bar.addWidget(self.date_from)
        bar.addWidget(QLabel("To"))
        bar.addWidget(self.date_to)
        self.include_excluded = QCheckBox("Include excluded sessions")
        self.include_excluded.toggled.connect(lambda *_: self.reload_view())
        bar.addWidget(self.include_excluded)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.clicked.connect(self.reload_view)
        bar.addWidget(self.apply_btn)
        self.fit_btn = QPushButton("Fit")
        bar.addWidget(self.fit_btn)
        bar.addStretch(1)
        root.addLayout(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        chart_panel = QorvexPanel("HISTORICAL PRICE CHART (bar-open IST, read-only)", "NEUTRAL")
        self.chart = LabCandlestickChart("No dataset loaded. Genuine data is blocked pending permission; "
                                         "load the SYNTHETIC engineering fixture to verify the lab.")
        self.fit_btn.clicked.connect(self.chart.fit_view)
        chart_panel.body_layout.addWidget(self.chart, 1)
        self.chart_legend = QLabel("Dotted: session boundary  •  Dashed red: missing or incomplete data")
        self.chart_legend.setObjectName("MutedText")
        chart_panel.body_layout.addWidget(self.chart_legend)
        split.addWidget(chart_panel)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_dataset_tab(), "Dataset && Quality")
        self.tabs.addTab(self._build_structure_tab(), "Structure")
        self.tabs.addTab(self._build_volatility_tab(), "Volatility && Regime")
        self.tabs.addTab(self._build_experiment_tab(), "Experiment")
        self.tabs.addTab(self._build_results_tab(), "Results")
        self.tabs.addTab(self._build_journal_tab(), "Journal")
        self._evidence_tab_index = self.tabs.addTab(self._build_evidence_tab(), "Evidence")
        self.discovery_tab = DiscoveryCatalogueWidget(
            Path(self._db_path).with_name("historical_discovery.sqlite") if self._db_path else None,
            domains="ABCDEFGHIJ")
        self.tabs.addTab(self.discovery_tab, "Discovery")
        self.m34_tab = M34ResearchWidget(
            Path(self._db_path).with_name("historical_m34_research.sqlite") if self._db_path else None)
        self.tabs.addTab(self.m34_tab, "Levels && Volatility (M3.4)")
        self.m35_tab = M35ResearchWidget(Path(self._db_path).with_name(M35_DB_NAME) if self._db_path else None)
        self.tabs.addTab(self.m35_tab, "PDH/PDL Breakouts && Live Model (M3.5)")
        self.tabs.currentChanged.connect(
            lambda i: self.refresh_evidence() if i == self._evidence_tab_index and self._started else None)
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        root.addWidget(split, 1)

        self.status_lbl = QLabel(f"{RESEARCH_DISCLAIMER}. Research results never connect to execution.")
        self.status_lbl.setObjectName("MutedText")
        root.addWidget(self.status_lbl)

    def _build_dataset_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.dataset_kv = KeyValueMatrix(columns=2)
        self.dataset_kv.set_entries([(k, "--", None) for k in (
            "Dataset", "Version", "Source", "Partition", "Permission", "Label", "Content hash", "Report hash",
            "First bar", "Last bar", "Records", "Valid records", "Sessions", "Clean sessions")])
        lay.addWidget(self.dataset_kv)
        self.findings_table = InstitutionalTable(["Finding", "Severity", "Count"])
        lay.addWidget(self.findings_table, 2)
        self.excl_table = InstitutionalTable(["Excluded session", "Reason"])
        lay.addWidget(self.excl_table, 1)
        self.purpose_table = InstitutionalTable(["Purpose", "Supported / rejected"])
        lay.addWidget(self.purpose_table, 1)
        self.limitations_lbl = QLabel("--")
        self.limitations_lbl.setWordWrap(True)
        lay.addWidget(self.limitations_lbl)
        self.deferred_lbl = QLabel("UNAVAILABLE: genuine CSV ingestion (permission not confirmed)  •  "
                                   "UNAVAILABLE: volume, VWAP and participation analytics (volume is zero)")
        self.deferred_lbl.setWordWrap(True)
        self.deferred_lbl.setStyleSheet(f"color: {QORVEX_COLORS['amber']};")
        lay.addWidget(self.deferred_lbl)
        return w

    def _build_structure_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.structure_kv = KeyValueMatrix(columns=2)
        self.structure_kv.set_entries([(k, "--", None) for k in (
            "As of", "Structure", "Behaviour", "Breakouts resolved", "Breakouts failed", "Breakouts pending")])
        lay.addWidget(self.structure_kv)
        self.swings_table = InstitutionalTable(["Swing", "Label", "Price", "Bar (confirmed later)"])
        lay.addWidget(self.swings_table, 1)
        self.levels_table = InstitutionalTable(["Level", "Price", "Touches"])
        lay.addWidget(self.levels_table, 1)
        self.share_table = InstitutionalTable(["Structure state", "Share of bars"])
        lay.addWidget(self.share_table, 1)
        self.metrics_table = InstitutionalTable(["Metric", "Formula", "Parameters", "Lookback"])
        lay.addWidget(self.metrics_table, 2)
        return w

    def _build_volatility_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.vol_kv = KeyValueMatrix(columns=2)
        self.vol_kv.set_entries([(k, "--", None) for k in (
            "ATR % (14)", "Realised vol % (ann.)", "Vol state", "Vol regime", "Regime transitions", "Volume analytics")])
        lay.addWidget(self.vol_kv)
        self.regime_table = InstitutionalTable(["Vol regime", "Bars", "Mean |ret| %", "Median |ret| %"])
        lay.addWidget(self.regime_table, 1)
        note = QLabel("Regimes use a trailing percentile of ATR% (causal; no future bars).")
        note.setObjectName("MutedText")
        lay.addWidget(note)
        return w

    def _build_experiment_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.exp_title = QLineEdit("Trend continuation after confirmed structure")
        self.exp_hypothesis = QPlainTextEdit("Bars in a confirmed HH/HL uptrend continue in the trend direction "
                                             "over the next hour more often than not.")
        self.exp_hypothesis.setMaximumHeight(60)
        self.exp_question = QLineEdit("Does confirmed swing structure carry short-horizon directional information?")
        self.exp_rule = QComboBox()
        self.exp_rule.addItems(list(ENTRY_RULES))
        self.exp_rule.currentTextChanged.connect(self._on_rule_changed)
        self.exp_rule_desc = QLabel(RULE_DESCRIPTIONS[ENTRY_RULES[0]])
        self.exp_rule_desc.setWordWrap(True)
        self.exp_rule_desc.setObjectName("MutedText")
        self.exp_params = QLineEdit(json.dumps(_RULE_DEFAULT_PARAMS[ENTRY_RULES[0]]))
        self.exp_stop = QDoubleSpinBox()
        self.exp_stop.setRange(0.0, 10.0)
        self.exp_stop.setSingleStep(0.25)
        self.exp_stop.setValue(1.5)
        self.exp_stop.setSpecialValueText("none")
        self.exp_target = QDoubleSpinBox()
        self.exp_target.setRange(0.0, 20.0)
        self.exp_target.setSingleStep(0.25)
        self.exp_target.setValue(2.0)
        self.exp_target.setSpecialValueText("none")
        self.exp_hold = QSpinBox()
        self.exp_hold.setRange(1, 75)
        self.exp_hold.setValue(12)
        self.exp_cost = QLineEdit()
        self.exp_cost.setPlaceholderText("unknown (leave blank) or bps per side")
        self.exp_slip = QLineEdit()
        self.exp_slip.setPlaceholderText("unknown (leave blank) or bps per side")
        self.exp_split = QComboBox()
        self.exp_split.addItems([SPLIT_IS_OOS, SPLIT_WALK_FORWARD, SPLIT_NONE])
        self.exp_regime = QComboBox()
        self.exp_regime.addItems(["ANY", "LOW", "NORMAL", "HIGH"])
        self.exp_use_dates = QCheckBox("Restrict to chart date range")
        self.run_btn = QPushButton("Run experiment (background)")
        self.run_btn.clicked.connect(self.run_experiment)
        self.exp_status = QLabel("Fixed parameters; the engine does not optimise. Net results require both cost "
                                 "and slippage assumptions.")
        self.exp_status.setWordWrap(True)
        for label, widget in (("Title", self.exp_title), ("Hypothesis", self.exp_hypothesis),
                              ("Research question", self.exp_question), ("Entry rule", self.exp_rule),
                              ("", self.exp_rule_desc), ("Rule parameters (JSON)", self.exp_params),
                              ("Stop (ATR x)", self.exp_stop), ("Target (ATR x)", self.exp_target),
                              ("Max hold (bars)", self.exp_hold), ("Cost (bps/side)", self.exp_cost),
                              ("Slippage (bps/side)", self.exp_slip), ("Validation split", self.exp_split),
                              ("Regime filter", self.exp_regime), ("", self.exp_use_dates), ("", self.run_btn),
                              ("", self.exp_status)):
            form.addRow(label, widget)
        return w

    def _build_results_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.result_kv = KeyValueMatrix(columns=2)
        self.result_kv.set_entries([(k, "--", None) for k in (
            "Experiment", "Partition", "Observations", "Trades", "Win rate", "Avg gross %", "Median gross %",
            "Max DD (pct pts)", "Profit factor", "Expectancy %", "Realised R:R", "Net", "Sample", "Reproducibility")])
        lay.addWidget(self.result_kv)
        self.split_table = InstitutionalTable(["Split", "Sessions", "Trades", "Win rate", "Avg gross %", "Net"])
        lay.addWidget(self.split_table, 1)
        self.result_regime_table = InstitutionalTable(["Regime", "Trades", "Win rate", "Avg gross %", "PF"])
        lay.addWidget(self.result_regime_table, 1)
        self.compare_table = InstitutionalTable(["Experiment", "v", "Rule", "Partition", "Trades", "Win", "Avg gross %",
                                                 "PF", "Net", "Repro"])
        lay.addWidget(self.compare_table, 2)
        btns = QHBoxLayout()
        self.verify_btn = QPushButton("Verify reproducibility of selected")
        self.verify_btn.clicked.connect(self.verify_selected)
        self.to_journal_btn = QPushButton("Record latest result in journal")
        self.to_journal_btn.clicked.connect(self.journal_from_result)
        btns.addWidget(self.verify_btn)
        btns.addWidget(self.to_journal_btn)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.result_note = QLabel(f"{RESEARCH_DISCLAIMER}. Synthetic-fixture results verify engineering only.")
        self.result_note.setWordWrap(True)
        lay.addWidget(self.result_note)
        return w

    def _build_journal_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.journal_table = InstitutionalTable(["Entry", "Title", "Revision", "Created", "Updated"])
        self.journal_table.itemSelectionChanged.connect(self._on_journal_selected)
        lay.addWidget(self.journal_table, 1)
        form = QFormLayout()
        self.j_title = QLineEdit()
        self.j_hypothesis = QLineEdit()
        self.j_question = QLineEdit()
        self.j_results = QPlainTextEdit()
        self.j_results.setMaximumHeight(50)
        self.j_interpretation = QPlainTextEdit()
        self.j_interpretation.setMaximumHeight(50)
        self.j_limitations = QLineEdit()
        self.j_next = QLineEdit()
        for label, widget in (("Title", self.j_title), ("Hypothesis", self.j_hypothesis),
                              ("Research question", self.j_question), ("Results", self.j_results),
                              ("Interpretation", self.j_interpretation), ("Limitations", self.j_limitations),
                              ("Next step", self.j_next)):
            form.addRow(label, widget)
        lay.addLayout(form)
        btns = QHBoxLayout()
        self.j_new_btn = QPushButton("Create new entry")
        self.j_new_btn.clicked.connect(lambda *_: self.journal_create())
        self.j_save_btn = QPushButton("Save as new revision")
        self.j_save_btn.clicked.connect(self.journal_revise)
        btns.addWidget(self.j_new_btn)
        btns.addWidget(self.j_save_btn)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.j_history = InstitutionalTable(["Revision", "Saved at", "Title", "Interpretation"])
        lay.addWidget(self.j_history, 1)
        self.j_status = QLabel("Revisions are append-only; nothing is overwritten.")
        self.j_status.setObjectName("MutedText")
        lay.addWidget(self.j_status)
        return w

    def _build_evidence_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.ev_banner = QLabel("Historical evidence: not loaded. Evidence from SYNTHETIC fixtures verifies engineering "
                                "only and is never used as live evidence.")
        self.ev_banner.setWordWrap(True)
        lay.addWidget(self.ev_banner)
        row = QHBoxLayout()
        self.ev_costs_known = QCheckBox("Costs known")
        self.ev_costs_known.setChecked(False)
        self.ev_cost = QDoubleSpinBox()
        self.ev_slip = QDoubleSpinBox()
        for box in (self.ev_cost, self.ev_slip):
            box.setRange(0.0, 100.0)
            box.setDecimals(2)
            box.setSuffix(" bps")
            box.setEnabled(False)
        self.ev_costs_known.toggled.connect(lambda on: (self.ev_cost.setEnabled(on), self.ev_slip.setEnabled(on)))
        row.addWidget(self.ev_costs_known)
        row.addWidget(QLabel("Cost/side"))
        row.addWidget(self.ev_cost)
        row.addWidget(QLabel("Slippage/side"))
        row.addWidget(self.ev_slip)
        self.ev_run_btn = QPushButton("Run evidence pipeline on selected dataset")
        self.ev_run_btn.clicked.connect(self.run_evidence_pipeline)
        row.addWidget(self.ev_run_btn)
        self.ev_refresh_btn = QPushButton("Refresh evidence")
        self.ev_refresh_btn.clicked.connect(self.refresh_evidence)
        row.addWidget(self.ev_refresh_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.ev_pattern_table = InstitutionalTable(["Pattern", "Ver", "Family", "Definition"])
        lay.addWidget(self.ev_pattern_table, 1)
        self.ev_run_table = InstitutionalTable(["Run", "Dataset", "Partition", "Cells", "Statuses", "Created"])
        lay.addWidget(self.ev_run_table, 1)
        self.ev_table = InstitutionalTable(["Evidence", "v", "Pattern", "Dir", "Regime", "ToD", "H", "n", "Status",
                                            "MFE med %", "MAE med %", "Fwd med %", "IS n", "OOS n", "WF", "Partition"],
                                           sortable=True)
        self.ev_table.itemSelectionChanged.connect(self._on_evidence_selected)
        lay.addWidget(self.ev_table, 3)
        self.ev_detail = QPlainTextEdit()
        self.ev_detail.setReadOnly(True)
        self.ev_detail.setMaximumHeight(160)
        lay.addWidget(self.ev_detail)
        self._ev_rows: list[dict[str, Any]] = []
        return w

    def _evidence_svc(self):
        if getattr(self, "_ev_service", None) is None:
            from .evidence_service import HistoricalEvidenceService

            self._ev_service = HistoricalEvidenceService(self._svc())
        return self._ev_service

    def refresh_evidence(self) -> None:
        def work():
            svc = self._evidence_svc()
            return {"patterns": svc.patterns(), "runs": svc.runs(), "rows": svc.rows(), "exists": svc.exists,
                    "status": self._svc().dataset_status()}

        self._set_busy("historical evidence")
        self._submit("evidence", work)

    def run_evidence_pipeline(self) -> None:
        if not self._dataset_id:
            self.ev_banner.setText("Select or load a dataset first (genuine data remains blocked pending permission).")
            return
        known = self.ev_costs_known.isChecked()
        cost = self.ev_cost.value() if known else None
        slip = self.ev_slip.value() if known else None
        dataset_id = self._dataset_id
        self.ev_run_btn.setEnabled(False)

        def work():
            svc = self._evidence_svc()
            report = svc.run(dataset_id, cost_bps=cost, slippage_bps=slip)
            return {"report": report, "patterns": svc.patterns(), "runs": svc.runs(), "rows": svc.rows(),
                    "exists": svc.exists, "status": self._svc().dataset_status()}

        self._set_busy("evidence pipeline")
        self._submit("evidence", work)

    def _apply_evidence(self, payload) -> None:
        self.ev_run_btn.setEnabled(True)
        status = payload["status"]
        report = payload.get("report")
        prov = (f"Genuine data: {status.csv_source_id} permission {status.csv_permission_status}"
                + (f" — BLOCKED ({', '.join(status.csv_missing_uses)})" if status.blocker else ""))
        head = "Evidence store present" if payload["exists"] else "No evidence published yet"
        text = f"{head}. {prov}."
        if report is not None:
            tag = "SYNTHETIC — engineering verification only" if report.partition != "GENUINE" else "GENUINE"
            text += (f" Run {report.run_id} on {report.dataset_id} [{tag}]: {report.cells_evaluated} cells; "
                     f"statuses {dict(report.status_counts)}.")
        self.ev_banner.setText(text)
        self.ev_pattern_table.set_rows([(p["pattern_id"], p["version"], p["family"], p["description"])
                                        for p in payload["patterns"]])
        self.ev_run_table.set_rows([(r["run_id"], r["dataset_id"], r["dataset_partition"],
                                     str(r["summary"].get("cells")), json.dumps(r["summary"].get("status_counts")),
                                     r["created_at"][:19]) for r in payload["runs"]] or [("none",) + ("--",) * 5])
        self._ev_rows = payload["rows"]
        self.ev_table.set_rows([(r["evidence_id"], str(r["version"]), r["pattern_id"], r["direction"], r["regime_key"],
                                 r["tod_segment"], str(r["horizon"]), str(r["sample_count"]), r["status"],
                                 _fmt(r["mfe_median"]), _fmt(r["mae_median"]), _fmt(r["fwd_median"]),
                                 _fmt(r["is_n"]), _fmt(r["oos_n"]), r["wf"],
                                 "SYNTHETIC" if r["partition"] != "GENUINE" else "GENUINE")
                                for r in self._ev_rows])

    def _on_evidence_selected(self) -> None:
        items = self.ev_table.selectedItems()
        if not items:
            return
        evidence_id = self.ev_table.item(items[0].row(), 0).text()
        detail = self._evidence_svc().detail(evidence_id)
        if detail is None:
            return
        rec = detail["record"]
        lines = [f"{rec['evidence_id']} v{rec['version']} (parent {rec['lineage_parent']}) — "
                 f"{rec['dataset_partition']} dataset {rec['dataset_id']}",
                 f"Pattern {rec['pattern_id']} v{rec['pattern_version']} | regime def {rec['regime_definition_version']}"
                 f" | ToD def {rec['tod_definition_version']} | costs {rec['cost_assumptions']}",
                 f"Validation: {rec['validation'].get('status')} — {'; '.join(rec['validation'].get('reasons', []))}",
                 "Failure conditions: " + " | ".join(rec["failure_conditions"]),
                 "Status history: " + " -> ".join(f"{to} ({why})" for _, to, why, _ in detail["status_history"]),
                 "Limitations: " + " | ".join(rec["limitations"])]
        self.ev_detail.setPlainText("\n".join(lines))

    # ------------------------------------------------------------------ service and threading

    def _svc(self):
        if self._service is None:
            if self._service_factory is not None:
                self._service = self._service_factory()
            else:
                from .service import HistoricalIntelligenceService

                self._service = HistoricalIntelligenceService(self._db_path)
        return self._service

    def _submit(self, kind: str, fn: Callable[[], Any]) -> None:
        seq = self._seq.get(kind, 0) + 1
        self._seq[kind] = seq
        task = _Task(kind, seq, fn)
        task.signals.finished.connect(self._on_task_done)
        self._pool.start(task)

    def wait_idle(self, timeout_ms: int = 30000) -> None:
        from PySide6.QtCore import QCoreApplication

        for _ in range(6):
            self._pool.waitForDone(timeout_ms)
            QCoreApplication.processEvents()
        QCoreApplication.processEvents()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.activate()

    def activate(self) -> None:
        if not self._started:
            self._started = True
            self.refresh_status()

    def _set_busy(self, text: str) -> None:
        self.status_lbl.setText(f"Loading: {text} ...")

    def _on_task_done(self, kind: str, seq: int, result: object, err: object) -> None:
        if seq != self._seq.get(kind):
            return
        if err is not None:
            self.last_error = f"{kind}: {type(err).__name__}: {err}"
            self.status_lbl.setText(f"Error — {self.last_error}")
            self.status_lbl.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            if kind == "experiment":
                self.run_btn.setEnabled(True)
                self.exp_status.setText(f"Experiment failed: {err}")
            if kind == "evidence":
                self.ev_run_btn.setEnabled(True)
                self.ev_banner.setText(f"Evidence operation failed: {err}")
            return
        self.status_lbl.setStyleSheet("")
        self.status_lbl.setText(f"{RESEARCH_DISCLAIMER}. Research results never connect to execution.")
        getattr(self, f"_apply_{kind}")(result)

    # ------------------------------------------------------------------ dataset status

    def refresh_status(self) -> None:
        self._set_busy("dataset status")
        self._submit("status", lambda: self._svc().dataset_status())

    def load_engineering_fixture(self) -> None:
        self._set_busy("synthetic engineering fixture")
        self.fixture_btn.setEnabled(False)

        def work():
            svc = self._svc()
            info = svc.ensure_engineering_fixture()
            return svc.dataset_status(), info.dataset_id

        self._submit("fixture", work)

    def _apply_status(self, status, select: str | None = None) -> None:
        if status.blocker:
            self.banner.setText(status.blocker)
            self.banner.setStyleSheet(f"background-color: {QORVEX_COLORS['crimson_bg']}; color: "
                                      f"{QORVEX_COLORS['crimson']}; padding: 6px; font-weight: 700;")
        else:
            self.banner.setText(f"Genuine data authorised: {status.csv_source_id}")
            self.banner.setStyleSheet(f"background-color: {QORVEX_COLORS['emerald_bg']}; color: "
                                      f"{QORVEX_COLORS['emerald']}; padding: 6px; font-weight: 700;")
        self.dataset_combo.blockSignals(True)
        self.dataset_combo.clear()
        for d in status.datasets:
            tag = "SYNTHETIC" if d.is_synthetic else "GENUINE"
            self.dataset_combo.addItem(f"{d.dataset_id}  [{tag}]", d.dataset_id)
        self.dataset_combo.blockSignals(False)
        if not status.datasets:
            self.partition_badge.set_status("NO DATASET", "NEUTRAL")
            self.chart.set_series(None)
            self.status_lbl.setText("No datasets. Genuine data is blocked; use the SYNTHETIC engineering fixture.")
            return
        target = select or self._dataset_id or status.datasets[-1].dataset_id
        idx = max(0, self.dataset_combo.findData(target))
        self.dataset_combo.setCurrentIndex(idx)
        self._on_dataset_changed(idx)

    def _apply_fixture(self, result) -> None:
        self.fixture_btn.setEnabled(True)
        status, dataset_id = result
        self._apply_status(status, select=dataset_id)

    def _on_dataset_changed(self, idx: int) -> None:
        dataset_id = self.dataset_combo.itemData(idx)
        if not dataset_id:
            return
        changed = dataset_id != self._dataset_id
        self._dataset_id = dataset_id
        if changed:
            self._dataset_range = None
        self.reload_view()

    def _on_all_dates(self, checked: bool) -> None:
        self.date_from.setEnabled(not checked)
        self.date_to.setEnabled(not checked)
        if checked:
            self.reload_view()

    def _date_filter(self) -> tuple[date | None, date | None]:
        if self.all_dates.isChecked():
            return None, None
        return self.date_from.date().toPython(), self.date_to.date().toPython()

    # ------------------------------------------------------------------ dataset view

    def reload_view(self) -> None:
        if not self._dataset_id:
            return
        dataset_id = self._dataset_id
        tf = self.tf_combo.currentText()
        start, end = self._date_filter()
        clean = not self.include_excluded.isChecked()
        self._set_busy(f"{dataset_id} {tf}")

        def work():
            svc = self._svc()
            info = svc.store.dataset(dataset_id)
            qa = svc.assess(dataset_id)
            return {"info": info, "report": qa.report,
                    "chart": svc.chart(dataset_id, timeframe=tf, start=start, end=end, clean_only=clean),
                    "analysis": svc.analysis(dataset_id, start=start, end=end),
                    "specs": svc.metric_specs(), "compare": svc.comparison_rows(),
                    "journal": svc.journal.entries()}

        self._submit("view", work)

    def _apply_view(self, b: dict[str, Any]) -> None:
        info, rep, series, a = b["info"], b["report"], b["chart"], b["analysis"]
        self.partition_badge.set_status("SYNTHETIC TEST FIXTURE" if info.is_synthetic else "GENUINE DATA",
                                        "AMBER" if info.is_synthetic else "OK")
        if self._dataset_range is None and rep.first_timestamp:
            first = date.fromisoformat(rep.first_timestamp[:10])
            last = date.fromisoformat(rep.last_timestamp[:10])
            self._dataset_range = (first, last)
            for w in (self.date_from, self.date_to):
                w.setDateRange(QDate(first.year, first.month, first.day), QDate(last.year, last.month, last.day))
            self.date_from.setDate(QDate(first.year, first.month, first.day))
            self.date_to.setDate(QDate(last.year, last.month, last.day))
        self.chart.set_series(series)
        sessions, gaps = self.chart.marker_counts
        self.chart_legend.setText(
            f"{info.label}  •  {len(series.candles)} bars  •  dotted: {sessions} session boundaries  •  "
            f"dashed red: {gaps} missing/incomplete markers  •  records excluded from view: "
            f"{series.excluded_record_count}{'  •  TRUNCATED to latest bars' if series.truncated else ''}")

        self.dataset_kv.set_entries([
            ("Dataset", info.dataset_id, None), ("Version", str(info.version), None),
            ("Source", info.source_id, None), ("Partition", info.partition, "AMBER" if info.is_synthetic else "OK"),
            ("Permission", info.permission_status, None), ("Label", info.label, "AMBER" if info.is_synthetic else None),
            ("Content hash", info.content_hash[:16], None), ("Report hash", rep.report_hash[:16], None),
            ("First bar", rep.first_timestamp or "--", None), ("Last bar", rep.last_timestamp or "--", None),
            ("Records", str(rep.record_count), None), ("Valid records", str(rep.valid_record_count), None),
            ("Sessions", str(rep.session_count), None), ("Clean sessions", str(rep.clean_session_count), None)])
        sev = {}
        for f in rep.findings:
            sev.setdefault(f.code, f.severity)
        self.findings_table.set_rows([(k, sev.get(k, "--"), str(v)) for k, v in rep.finding_counts.items()],
                                     numeric_cols={2})
        self.excl_table.set_rows(list(rep.excluded_sessions.items()) or [("none", "--")])
        self.purpose_table.set_rows(list(rep.purposes.items()))
        self.limitations_lbl.setText("Limitations: " + " | ".join(rep.limitations))

        if a.get("available"):
            self.structure_kv.set_entries([
                ("As of", a["as_of_bar"], None), ("Structure", a["structure"], None),
                ("Behaviour", _fmt(a["behaviour"]), None), ("Breakouts resolved", str(a["breakouts_resolved"]), None),
                ("Breakouts failed", str(a["breakouts_failed"]), None),
                ("Breakouts pending", str(a["breakouts_pending"]), None)])
            self.swings_table.set_rows([(k, lab, f"{p:,.2f}", ts) for k, lab, p, ts in a["recent_swings"]])
            self.levels_table.set_rows([(k, f"{p:,.2f}", str(t)) for k, p, t in a["levels"]] or [("none", "--", "--")])
            self.share_table.set_rows([(k, f"{v:.1%}") for k, v in a["structure_share"].items()])
            self.vol_kv.set_entries([
                ("ATR % (14)", _fmt(a["atr_pct"]), None), ("Realised vol % (ann.)", _fmt(a["realised_vol_pct"], 2), None),
                ("Vol state", _fmt(a["vol_state"]), None), ("Vol regime", _fmt(a["vol_regime"]), None),
                ("Regime transitions", str(a["vol_regime_transitions"]), None),
                ("Volume analytics", "UNAVAILABLE (zero volume)", "AMBER")])
            self.regime_table.set_rows([(k, str(v["bars"]), _fmt(v["mean_abs_return_pct"], 5),
                                         _fmt(v["median_abs_return_pct"], 5)) for k, v in a["by_vol_regime"].items()])
        self.metrics_table.set_rows([(s.name, s.formula, s.parameters, s.lookback) for s in b["specs"].values()])
        self._apply_compare(b["compare"])
        self._apply_journal_list(b["journal"])

    # ------------------------------------------------------------------ experiments

    def _on_rule_changed(self, rule: str) -> None:
        self.exp_rule_desc.setText(RULE_DESCRIPTIONS.get(rule, ""))
        self.exp_params.setText(json.dumps(_RULE_DEFAULT_PARAMS.get(rule, {})))

    @staticmethod
    def _optional_bps(text: str) -> float | None:
        text = text.strip()
        return None if not text else float(text)

    def build_spec(self) -> ExperimentSpec:
        start, end = self._date_filter() if self.exp_use_dates.isChecked() else (None, None)
        return ExperimentSpec(
            title=self.exp_title.text().strip(), hypothesis=self.exp_hypothesis.toPlainText().strip(),
            research_question=self.exp_question.text().strip(), entry_rule=self.exp_rule.currentText(),
            rule_params=json.loads(self.exp_params.text() or "{}"),
            stop_atr=self.exp_stop.value() or None, target_atr=self.exp_target.value() or None,
            max_hold_bars=self.exp_hold.value(), cost_bps=self._optional_bps(self.exp_cost.text()),
            slippage_bps=self._optional_bps(self.exp_slip.text()),
            period_start=start.isoformat() if start else None, period_end=end.isoformat() if end else None,
            split=self.exp_split.currentText(),
            regime_filter=None if self.exp_regime.currentText() == "ANY" else self.exp_regime.currentText())

    def run_experiment(self) -> None:
        if not self._dataset_id:
            self.exp_status.setText("No dataset selected.")
            return
        try:
            spec = self.build_spec()
            spec.validate()
        except Exception as exc:  # noqa: BLE001
            self.exp_status.setText(f"Invalid experiment: {exc}")
            return
        dataset_id = self._dataset_id
        self.run_btn.setEnabled(False)
        self.exp_status.setText("Running in background ...")

        def work():
            svc = self._svc()
            exp_id, version, result = svc.run_experiment(dataset_id, spec)
            return exp_id, version, result, svc.comparison_rows()

        self._submit("experiment", work)

    def _apply_experiment(self, payload) -> None:
        exp_id, version, res, rows = payload
        self._last_result = (exp_id, version, res)
        self.run_btn.setEnabled(True)
        g = res.overall["gross"]
        net = res.overall["net"]
        net_txt = NET_UNAVAILABLE if isinstance(net, str) else f"avg {_fmt(net['average_return_pct'])} %"
        self.result_kv.set_entries([
            ("Experiment", f"{exp_id} v{version}", None),
            ("Partition", res.dataset_partition, "AMBER" if res.dataset_partition != "GENUINE" else "OK"),
            ("Observations", str(res.observation_count), None), ("Trades", str(g["sample_size"]), None),
            ("Win rate", _fmt(g["win_rate"]), None), ("Avg gross %", _fmt(g["average_return_pct"]), None),
            ("Median gross %", _fmt(g["median_return_pct"]), None),
            ("Max DD (pct pts)", _fmt(g["max_drawdown_pct_points"]), None),
            ("Profit factor", _fmt(g["profit_factor"]), None), ("Expectancy %", _fmt(g["expectancy_pct"]), None),
            ("Realised R:R", _fmt(g["realised_risk_reward"]), None),
            ("Net", net_txt, "AMBER" if isinstance(net, str) else None),
            ("Sample", g.get("sample_warning") or "n >= 30", "AMBER" if g.get("sample_warning") else None),
            ("Reproducibility", res.reproducibility_hash[:16], None)])

        def net_cell(block):
            n = block["net"]
            return n if isinstance(n, str) else _fmt(n["average_return_pct"])

        self.split_table.set_rows([(s["name"], str(s["session_count"]), str(s["gross"]["sample_size"]),
                                    _fmt(s["gross"]["win_rate"]), _fmt(s["gross"]["average_return_pct"]), net_cell(s))
                                   for s in res.splits] or [("NONE", "--", "--", "--", "--", "--")])
        self.result_regime_table.set_rows([(k, str(v["gross"]["sample_size"]), _fmt(v["gross"]["win_rate"]),
                                            _fmt(v["gross"]["average_return_pct"]), _fmt(v["gross"]["profit_factor"]))
                                           for k, v in res.by_regime.items()])
        self.exp_status.setText(f"Saved {exp_id} v{version}. " + " ".join(res.limitations[-3:]))
        self._apply_compare(rows)
        self.tabs.setCurrentIndex(4)

    def _apply_compare(self, rows) -> None:
        self._compare_ids = [r["experiment_id"] for r in rows]
        self.compare_table.set_rows([(r["experiment_id"], str(r["version"]), r["rule"],
                                      "SYN" if r["partition"] != "GENUINE" else "GEN", str(r["trades"]),
                                      _fmt(r["win_rate"]), _fmt(r["avg_gross_pct"]), _fmt(r["profit_factor"]),
                                      r["net"] if isinstance(r["net"], str) else _fmt(r["net"]), r["repro_hash"])
                                     for r in rows])

    def verify_selected(self) -> None:
        row = self.compare_table.currentRow()
        ids = getattr(self, "_compare_ids", [])
        if not ids:
            self.result_note.setText("No saved experiments to verify.")
            return
        exp_id = ids[row] if 0 <= row < len(ids) else ids[-1]
        self.result_note.setText(f"Verifying {exp_id} ...")
        self._submit("verify", lambda: self._svc().verify_reproducibility(exp_id))

    def _apply_verify(self, v: dict[str, Any]) -> None:
        ok = v["reproducibility_hash_match"] and v["result_hash_match"]
        self.result_note.setText(f"{v['experiment_id']} v{v['version']}: "
                                 f"{'REPRODUCED — identical result hash' if ok else 'MISMATCH — results differ'} "
                                 f"({v['recomputed_result_hash'][:16]})")

    # ------------------------------------------------------------------ journal

    def _apply_journal_list(self, entries) -> None:
        self._journal_entries = list(entries)
        self.journal_table.blockSignals(True)
        self.journal_table.set_rows([(e.entry_id, e.title, str(e.revision), e.created_at[:19], e.updated_at[:19])
                                     for e in entries])
        self.journal_table.blockSignals(False)

    def _on_journal_selected(self) -> None:
        row = self.journal_table.currentRow()
        entries = getattr(self, "_journal_entries", [])
        if not (0 <= row < len(entries)):
            return
        e = self._svc().journal.get(entries[row].entry_id)
        self._journal_selected, self._journal_revision = e.entry_id, e.revision
        self.j_title.setText(e.title)
        self.j_hypothesis.setText(e.hypothesis)
        self.j_question.setText(e.research_question)
        self.j_results.setPlainText(e.results)
        self.j_interpretation.setPlainText(e.interpretation)
        self.j_limitations.setText(e.limitations)
        self.j_next.setText(e.next_step)
        self._show_history(e.entry_id)

    def _show_history(self, entry_id: str) -> None:
        self.j_history.set_rows([(str(h.revision), h.updated_at[:19], h.title, h.interpretation[:80])
                                 for h in self._svc().journal.history(entry_id)])

    def _journal_fields(self) -> dict[str, Any]:
        info = self._svc().store.dataset(self._dataset_id) if self._dataset_id else None
        return {"title": self.j_title.text(), "hypothesis": self.j_hypothesis.text(),
                "research_question": self.j_question.text(), "results": self.j_results.toPlainText(),
                "interpretation": self.j_interpretation.toPlainText(), "limitations": self.j_limitations.text(),
                "next_step": self.j_next.text(), "dataset_id": self._dataset_id or "",
                "dataset_version": info.version if info else None,
                "evidence_class": "SYNTHETIC_FIXTURE" if info is not None and info.is_synthetic else "INTERPRETATION"}

    def journal_create(self, extra: dict[str, Any] | None = None) -> None:
        try:
            e = self._svc().journal.create(**{**self._journal_fields(), **(extra or {})})
        except Exception as exc:  # noqa: BLE001
            self.j_status.setText(f"Not saved: {exc}")
            return
        self._journal_selected, self._journal_revision = e.entry_id, e.revision
        self.j_status.setText(f"Created {e.entry_id} revision {e.revision}")
        self._apply_journal_list(self._svc().journal.entries())
        self._show_history(e.entry_id)

    def journal_revise(self) -> None:
        if not self._journal_selected or self._journal_revision is None:
            self.j_status.setText("Select an entry first (or create a new one).")
            return
        try:
            e = self._svc().journal.revise(self._journal_selected, based_on_revision=self._journal_revision,
                                           **self._journal_fields())
        except Exception as exc:  # noqa: BLE001
            self.j_status.setText(f"Not saved: {exc}")
            return
        self._journal_revision = e.revision
        self.j_status.setText(f"Saved {e.entry_id} as revision {e.revision}; earlier revisions retained")
        self._apply_journal_list(self._svc().journal.entries())
        self._show_history(e.entry_id)

    def journal_from_result(self) -> None:
        if self._last_result is None:
            self.result_note.setText("Run an experiment first.")
            return
        exp_id, version, res = self._last_result
        g = res.overall["gross"]
        net = res.overall["net"]
        self._journal_selected = self._journal_revision = None
        self.j_title.setText(res.spec.title)
        self.j_hypothesis.setText(res.spec.hypothesis)
        self.j_question.setText(res.spec.research_question)
        self.j_results.setPlainText(
            f"{exp_id} v{version} on {res.dataset_id} ({res.dataset_partition}): trades={g['sample_size']} "
            f"win_rate={_fmt(g['win_rate'])} avg_gross%={_fmt(g['average_return_pct'])} "
            f"net={'UNAVAILABLE' if isinstance(net, str) else _fmt(net['average_return_pct'])} "
            f"repro={res.reproducibility_hash[:16]}")
        self.j_interpretation.setPlainText("Engineering verification only (synthetic fixture); no market conclusion."
                                           if res.dataset_partition != "GENUINE" else "")
        self.j_limitations.setText(" ".join(res.limitations))
        self.j_next.setText("")
        self.tabs.setCurrentIndex(5)
        spec = res.spec
        self.journal_create({"experiment_id": f"{exp_id}:v{version}", "parameters": {
            "entry_rule": spec.entry_rule, "rule_params": spec.rule_params, "stop_atr": spec.stop_atr,
            "target_atr": spec.target_atr, "max_hold_bars": spec.max_hold_bars, "cost_bps": spec.cost_bps,
            "slippage_bps": spec.slippage_bps, "split": spec.split, "regime_filter": spec.regime_filter,
            "reproducibility_hash": res.reproducibility_hash}})
