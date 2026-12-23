"""M3.5 live intelligence panels (display only).

The panels render a snapshot dict produced off the GUI thread by the live intelligence service. They
hold no trading logic, issue no commands and never compute numbers themselves: every value comes
from the snapshot, and absent values render as UNAVAILABLE. Historical frequencies are labelled as
such and kept apart from executable signals.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QLabel, QTabWidget, QWidget

from src.live_intelligence import presentation as P
from src.qorvex_ui.widgets import InstitutionalTable, KeyValueMatrix, QorvexPanel

SOURCE_OK = "LIVE_ANALYTICS"
SOURCE_NONE = "UNAVAILABLE"
SEPARATION_NOTE = ("Research context only: historical conditional frequencies with sample sizes, not calibrated "
                   "probabilities, not signals. Executable decisions come only from the engine.")


def _src(snap: dict[str, Any] | None) -> str:
    return SOURCE_OK if P.available(snap) else SOURCE_NONE


def live_regime_entry(snap: dict[str, Any] | None) -> tuple[str, str]:
    """(value, kind) for a "Vol Regime" key-value row."""
    if not P.available(snap):
        return "UNAVAILABLE", "UNAVAILABLE"
    return P.regime_text(snap)


def _muted(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("MutedText")
    lbl.setWordWrap(True)
    return lbl


class LiveIntelDashboardPanel(QorvexPanel):
    """Concise dashboard view: regime, range forecasts, PDH/PDL status, event and post-event context."""

    KEYS = ("Vol Regime", "Next 15m", "Next 30m", "Next 60m", "Rest of Session", "PDH / PDL", "Event",
            "Post-Event 60m")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("VOLATILITY & PDH/PDL INTELLIGENCE (M3.5)", SOURCE_NONE, parent)
        self.matrix = KeyValueMatrix(columns=2)
        self.matrix.set_entries([(k, "UNAVAILABLE", "UNAVAILABLE") for k in self.KEYS])
        self.body_layout.addWidget(self.matrix)
        self.lbl_note = _muted(P.RANGE_NOTE)
        self.body_layout.addWidget(self.lbl_note)

    def render(self, snap: dict[str, Any] | None) -> None:
        self.set_source(_src(snap))
        reg, kind = P.regime_text(snap)
        ev = P.last_event(snap)
        self.matrix.set_entries([
            ("Vol Regime", reg, kind),
            ("Next 15m", P.window_text(snap, "15m"), None),
            ("Next 30m", P.window_text(snap, "30m"), None),
            ("Next 60m", P.window_text(snap, "60m"), None),
            ("Rest of Session", P.window_text(snap, "REST"), None),
            ("PDH / PDL", P.level_text(snap), None),
            ("Event", P.event_text(snap), "AMBER" if ev else None),
            ("Post-Event 60m", P.context_text(ev, 12) if ev else "-", None),
        ])
        head, _k = P.headline(snap)
        self.lbl_note.setText(f"{head} · {P.RANGE_NOTE}")


class BreakoutIntelPanel(QorvexPanel):
    """Trading Workspace: previous-session breakout intelligence (separate from executable signals)."""

    LEVEL_KEYS = ("PDH", "PDL", "Previous Range", "Open Position", "Unit (ATR)", "Event Status")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("PREVIOUS-SESSION BREAKOUT INTELLIGENCE  •  RESEARCH CONTEXT", SOURCE_NONE, parent)
        self.lbl_head = QLabel("LIVE INTELLIGENCE: UNAVAILABLE")
        self.lbl_head.setObjectName("MonoValue")
        self.body_layout.addWidget(self.lbl_head)
        self.level_matrix = KeyValueMatrix(columns=3)
        self.level_matrix.set_entries([(k, "UNAVAILABLE", "UNAVAILABLE") for k in self.LEVEL_KEYS])
        self.body_layout.addWidget(self.level_matrix)
        self.tabs = QTabWidget()
        self.horizon_table = InstitutionalTable(P.HORIZON_HEADERS)
        self.condition_table = InstitutionalTable(P.CONDITION_HEADERS)
        self.events_table = InstitutionalTable(("Time", "Event", "Level", "Price", "Confirmation", "Crossing #"))
        self.tabs.addTab(self.horizon_table, "Post-Event 30/60/120m")
        self.tabs.addTab(self.condition_table, "Comparable Conditions (60m)")
        self.tabs.addTab(self.events_table, "Session Events")
        self.body_layout.addWidget(self.tabs, 1)
        self.lbl_note = _muted(SEPARATION_NOTE)
        self.body_layout.addWidget(self.lbl_note)

    def render(self, snap: dict[str, Any] | None) -> None:
        self.set_source(_src(snap))
        head, _k = P.headline(snap)
        self.lbl_head.setText(head)
        lv = (snap or {}).get("levels") or {}
        ev = P.last_event(snap)
        if P.available(snap) and lv.get("available"):
            h, l_ = lv["pdh"], lv["pdl"]
            self.level_matrix.set_entries([
                ("PDH", f"{h['level']:,.1f} ({h['distance_points']:+,.0f} pts, {h['distance_units']:+.1f}u, "
                        f"{h['position']})", None),
                ("PDL", f"{l_['level']:,.1f} ({l_['distance_points']:+,.0f} pts, {l_['distance_units']:+.1f}u, "
                        f"{l_['position']})", None),
                ("Previous Range", f"{lv['prev_range']:,.1f} pts ({lv.get('prev_day')})", None),
                ("Open Position", str(lv.get("open_position")), None),
                ("Unit (ATR)", f"{lv['unit_atr']:,.1f} pts", None),
                ("Event Status", P.event_text(snap), "AMBER" if ev else None),
            ])
        else:
            reason = lv.get("reason") or (snap or {}).get("reason") or "UNAVAILABLE"
            self.level_matrix.set_entries([(k, f"UNAVAILABLE ({reason})" if k == "PDH" else "UNAVAILABLE",
                                            "UNAVAILABLE") for k in self.LEVEL_KEYS])
        if ev is None:
            self.horizon_table.set_rows([])
            self.condition_table.set_rows([])
            self.lbl_note.setText("No crossing yet: levels and distances only, no directional prediction. "
                                  + SEPARATION_NOTE)
        else:
            self.horizon_table.set_rows(P.horizon_rows(ev), numeric_cols={2, 3, 4, 5, 6, 7, 8, 9})
            self.condition_table.set_rows(P.condition_rows(ev, 12), numeric_cols={2, 3, 4, 5})
            self.lbl_note.setText(f"{ev['family']} at {ev['time']}: {P.context_text(ev, 12)}. " + SEPARATION_NOTE)
        rows = [[e["time"], e["family"], f"{e['level_price']:,.1f}", f"{e['price']:,.1f}", e["confirmation"],
                 str(e["crossing_number"])] for e in ((snap or {}).get("events") or [])] if P.available(snap) else []
        self.events_table.set_rows(rows, numeric_cols={2, 3, 5})


class StrategyIntelPanel(QorvexPanel):
    """Strategy Intelligence: volatility forecast, PDH/PDL research evidence and live evaluation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("ZONE G • VOLATILITY & PDH/PDL RESEARCH INTELLIGENCE (M3.5)", SOURCE_NONE, parent)
        self.lbl_head = QLabel("LIVE INTELLIGENCE: UNAVAILABLE")
        self.lbl_head.setObjectName("MonoValue")
        self.body_layout.addWidget(self.lbl_head)
        self.tabs = QTabWidget()
        self.forecast_table = InstitutionalTable(P.FORECAST_HEADERS)
        self.research_table = InstitutionalTable(("Family", "Horizon", "n", "Continuation", "Reversal",
                                                  "Placebo continuation", "Vs placebo (cont.)", "Vs placebo (net)",
                                                  "After costs", "Net mean % after costs"))
        self.eval_table = InstitutionalTable(("Dimension", "Group", "n", "Realised", "Recorded freq / coverage",
                                              "Brier / error"))
        self.tabs.addTab(self.forecast_table, "Volatility Forecast")
        self.tabs.addTab(self.research_table, "PDH/PDL Evidence")
        self.tabs.addTab(self.eval_table, "Live Evaluation")
        self.body_layout.addWidget(self.tabs, 1)
        self.lbl_note = _muted("Forecasts use the frozen M3.4 ATR model; PDH/PDL evidence is from the M3.5 research run. "
                               "Forward validation is deferred: nothing here is claimed as forward-validated.")
        self.body_layout.addWidget(self.lbl_note)

    def render(self, snap: dict[str, Any] | None) -> None:
        self.set_source(_src(snap))
        head, _k = P.headline(snap)
        reg, _ = P.regime_text(snap)
        self.lbl_head.setText(f"{head} · regime {reg}")
        self.forecast_table.set_rows(P.forecast_rows(snap), numeric_cols={1, 3, 5})
        pct = lambda x: "-" if x is None else f"{x * 100:.0f}%"  # noqa: E731
        rows = [[r["family"], r["horizon"], f"{r['n']:,}", pct(r["continuation"]), pct(r["reversal"]),
                 pct(r["placebo_continuation"]), str(r["status_continuation"] or "-"), str(r["status_net"] or "-"),
                 str(r["status_trade_net"] or "-"),
                 "-" if r["net_mean_after_cost_pct"] is None else f"{r['net_mean_after_cost_pct']:+.3f}"]
                for r in ((snap or {}).get("research") or [])]
        self.research_table.set_rows(rows, numeric_cols={2, 3, 4, 5, 9})
        perf = (snap or {}).get("performance") or {}
        erows = []
        for dim, groups in (perf.get("events") or {}).items():
            for g, x in groups.items():
                erows.append([dim, g, f"{x['n']:,}", pct(x["realised_continuation_rate"]),
                              pct(x["mean_recorded_frequency"]), "-" if x["brier"] is None else f"{x['brier']:.3f}"])
        for dim, groups in (perf.get("forecasts") or {}).items():
            for g, x in groups.items():
                erows.append([f"forecast {dim}", g, f"{x['n']:,}", "-", f"80%: {pct(x['coverage_80'])}",
                              f"{x['mean_error_log']:+.3f}"])
        self.eval_table.set_rows(erows, numeric_cols={2})


__all__ = ["BreakoutIntelPanel", "LiveIntelDashboardPanel", "SEPARATION_NOTE", "StrategyIntelPanel",
           "live_regime_entry"]
