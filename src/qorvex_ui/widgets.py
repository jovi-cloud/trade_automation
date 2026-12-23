"""Reusable PySide6 institutional workstation widgets for QORVEX."""

from __future__ import annotations

from typing import Callable, Sequence

import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPicture
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.desktop_app.models import (
    CompletedBarItem,
    DATA_SOURCE_LIVE,
    DATA_SOURCE_MOCK,
    DATA_SOURCE_UNAVAILABLE,
)
from src.qorvex_ui.theme import QORVEX_COLORS


def badge_palette(kind: str) -> tuple[str, str, str]:
    norm = kind.upper()
    c = QORVEX_COLORS
    if norm in (DATA_SOURCE_MOCK, "PAPER_SIMULATED", "AMBER", "PAPER",
                "RECONCILING", "FEED_CONNECTING", "CONFIRMING"):
        return norm.replace("_", " "), c["amber_bg"], c["amber"]
    if norm in (DATA_SOURCE_LIVE, "HEALTHY", "OK", "RUNNING", "ACTIVE", "OPEN", "PASS", "TRUE"):
        return norm.replace("_", " "), c["emerald_bg"], c["emerald"]
    if norm in (
        DATA_SOURCE_UNAVAILABLE,
        "DEGRADED",
        "RECOVERY_FAILED",
        "STOPPED",
        "DISABLED",
        "CRITICAL",
        "ERROR",
        "CRIMSON",
        "FAIL",
        "FALSE",
        "DISCONNECTED",
        "FEED_DISCONNECTED",
        "FEED_STALE",
        "PERSISTENCE_DEGRADED",
        "RECONCILIATION_DEGRADED",
        "DATA_QUALITY_DEGRADED",
    ):
        return norm.replace("_", " "), c["crimson_bg"], c["crimson"]
    return norm.replace("_", " "), c["bg_surface_alt"], c["silver"]


class PrecisionQLogo(QWidget):
    """Refined Precision Q institutional emblem with architectural chamfered tail."""

    def __init__(self, size: int = 30, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self._size)
        stroke_w = max(2.1, s * 0.12)
        pad = s * 0.17
        ring_rect = QRectF(pad, pad, s - 2 * pad, s - 2 * pad)

        # Restrained champagne-gold outer ring
        gold = QColor(QORVEX_COLORS["gold"])
        pen = QPen(gold)
        pen.setWidthF(stroke_w)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.drawEllipse(ring_rect)

        # Subtle inner highlight arc for understated metallic depth
        hi = QColor(QORVEX_COLORS["gold_hover"])
        hi.setAlpha(95)
        hi_pen = QPen(hi)
        hi_pen.setWidthF(max(0.8, stroke_w * 0.25))
        painter.setPen(hi_pen)
        painter.drawArc(
            ring_rect.adjusted(stroke_w * 0.35, stroke_w * 0.35, -stroke_w * 0.35, -stroke_w * 0.35),
            40 * 16,
            130 * 16,
        )

        # Architectural chamfered Q tail cutting cleanly through lower-right quadrant
        cx = cy = s * 0.5
        t_w = stroke_w * 0.54
        ax, ay = cx + s * 0.07, cy + s * 0.07
        bx, by = cx + s * 0.33, cy + s * 0.33
        tail = QPainterPath()
        tail.moveTo(ax - t_w * 0.55, ay + t_w * 0.55)
        tail.lineTo(ax + t_w * 0.55, ay - t_w * 0.55)
        tail.lineTo(bx + t_w * 0.65, by - t_w * 0.15)
        tail.lineTo(bx + t_w * 0.05, by + t_w * 0.45)
        tail.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gold)
        painter.drawPath(tail)


class QorvexBrandLockup(QWidget):
    """Custom-kerned Manrope QORVEX wordmark + Precision Q + secondary descriptor."""

    _PAIR_KERN: dict[tuple[str, str], float] = {
        ("Q", "O"): -0.9,
        ("O", "R"): 0.35,
        ("R", "V"): -0.85,
        ("V", "E"): -0.55,
        ("E", "X"): 0.15,
    }

    def __init__(self, brand_font: str = "Manrope", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._brand_font = brand_font
        self.setFixedSize(216, 34)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # 1. Paint Precision Q mark on the left
        s = 28.0
        ox, oy = 1.0, 3.0
        stroke_w = s * 0.125
        pad = s * 0.16
        ring_rect = QRectF(ox + pad, oy + pad, s - 2 * pad, s - 2 * pad)
        gold = QColor(QORVEX_COLORS["gold"])
        pen = QPen(gold)
        pen.setWidthF(stroke_w)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.drawEllipse(ring_rect)

        hi = QColor(QORVEX_COLORS["gold_hover"])
        hi.setAlpha(90)
        hi_pen = QPen(hi)
        hi_pen.setWidthF(0.85)
        painter.setPen(hi_pen)
        painter.drawArc(
            ring_rect.adjusted(stroke_w * 0.35, stroke_w * 0.35, -stroke_w * 0.35, -stroke_w * 0.35),
            42 * 16,
            125 * 16,
        )

        cx = ox + s * 0.5
        cy = oy + s * 0.5
        t_w = stroke_w * 0.54
        ax, ay = cx + s * 0.07, cy + s * 0.07
        bx, by = cx + s * 0.34, cy + s * 0.34
        tail = QPainterPath()
        tail.moveTo(ax - t_w * 0.55, ay + t_w * 0.55)
        tail.lineTo(ax + t_w * 0.55, ay - t_w * 0.55)
        tail.lineTo(bx + t_w * 0.65, by - t_w * 0.15)
        tail.lineTo(bx + t_w * 0.05, by + t_w * 0.45)
        tail.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gold)
        painter.drawPath(tail)

        # 2. Paint QORVEX wordmark with optical pair kerning in Manrope SemiBold
        wm_font = QFont(self._brand_font)
        wm_font.setPixelSize(16)
        wm_font.setWeight(QFont.Weight.DemiBold)
        wm_font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        painter.setFont(wm_font)
        painter.setPen(gold)

        fm = QFontMetricsF(wm_font)
        x = ox + s + 8.0
        y_base = 16.5
        word = "QORVEX"
        base_tracking = 1.35
        for idx, ch in enumerate(word):
            painter.drawText(QPointF(x, y_base), ch)
            adv = fm.horizontalAdvance(ch) + base_tracking
            if idx + 1 < len(word):
                adv += self._PAIR_KERN.get((ch, word[idx + 1]), 0.0)
            x += adv

        # 3. Paint restrained secondary descriptor beneath wordmark
        sub_font = QFont(self._brand_font)
        sub_font.setPixelSize(8)
        sub_font.setWeight(QFont.Weight.Medium)
        sub_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.85)
        painter.setFont(sub_font)
        painter.setPen(QColor(QORVEX_COLORS["muted"]))
        painter.drawText(QPointF(ox + s + 8.5, 28.5), "AUTONOMOUS TRADING SYSTEM")


class StatusBadge(QLabel):
    """Compact semantic operational status or provenance pill."""

    def __init__(self, text: str, kind: str = "NEUTRAL", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(text, kind)

    def set_status(self, text: str, kind: str) -> None:
        _, bg, fg = badge_palette(kind)
        self.setText(text)
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; "
            f"border: 1px solid {QORVEX_COLORS['border_subtle']}; "
            f"border-radius: 2px; padding: 2px 6px; "
            f"font-size: 9px; font-weight: 700;"
        )


class QorvexPanel(QFrame):
    """Institutional workstation panel with compact header, inline tools slot, and provenance badge."""

    def __init__(
        self,
        title: str,
        source: str = "READ_ONLY_LOCAL",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("QorvexPanel")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 6, 8, 8)
        self._layout.setSpacing(4)

        self.header_layout = QHBoxLayout()
        self.header_layout.setContentsMargins(0, 0, 0, 0)
        self.header_layout.setSpacing(6)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("PanelTitle")
        self.header_layout.addWidget(self.title_lbl)
        self.header_layout.addStretch(1)
        label, _, _ = badge_palette(source)
        self.badge = StatusBadge(label, source)
        self.header_layout.addWidget(self.badge)
        self._layout.addLayout(self.header_layout)

        rule = QFrame()
        rule.setObjectName("Hairline")
        self._layout.addWidget(rule)

        self.body_layout = QVBoxLayout()
        self.body_layout.setContentsMargins(0, 2, 0, 0)
        self.body_layout.setSpacing(4)
        self._layout.addLayout(self.body_layout, 1)

    def set_source(self, source: str) -> None:
        label, _, _ = badge_palette(source)
        self.badge.set_status(label, source)


class KpiCell(QWidget):
    """Compact high-density telemetry cell for the top workstation strip."""

    def __init__(self, label: str, value: str = "--", sub: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(0)
        self.lbl = QLabel(label.upper())
        self.lbl.setObjectName("KpiLabel")
        self.val = QLabel(value)
        self.val.setObjectName("KpiValue")
        self.sub = QLabel(sub)
        self.sub.setObjectName("MutedText")
        lay.addWidget(self.lbl)
        lay.addWidget(self.val)
        lay.addWidget(self.sub)


class KeyValueMatrix(QWidget):
    """Dense multi-column institutional key-value telemetry grid."""

    def __init__(self, columns: int = 2, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cols = max(1, columns)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(2, 2, 2, 2)
        self._grid.setHorizontalSpacing(10)
        self._grid.setVerticalSpacing(3)
        self._cells: dict[str, QLabel] = {}

    def set_entries(self, entries: Sequence[tuple[str, str, str | None]]) -> None:
        """Populate (key, value, optional_semantic_kind) tuples."""
        if not self._cells:
            for idx, (key, val, kind) in enumerate(entries):
                row = idx // self._cols
                col_base = (idx % self._cols) * 2
                k_lbl = QLabel(key.upper())
                k_lbl.setObjectName("KpiLabel")
                v_lbl = QLabel(val)
                v_lbl.setObjectName("MonoValue")
                v_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self._grid.addWidget(k_lbl, row, col_base)
                self._grid.addWidget(v_lbl, row, col_base + 1)
                self._cells[key] = v_lbl
                if kind:
                    _, _, fg = badge_palette(kind)
                    v_lbl.setStyleSheet(f"color: {fg}; font-weight: 700;")
            for c in range(self._cols):
                self._grid.setColumnStretch(c * 2, 1)
                self._grid.setColumnStretch(c * 2 + 1, 1)
            return

        for key, val, kind in entries:
            lbl = self._cells.get(key)
            if lbl is None:
                continue
            lbl.setText(val)
            if kind:
                _, _, fg = badge_palette(kind)
                lbl.setStyleSheet(f"color: {fg}; font-weight: 700;")
            else:
                lbl.setStyleSheet(f"color: {QORVEX_COLORS['silver']};")


class UtilizationMeter(QWidget):
    """Compact deterministic risk/exposure utilisation meter bar."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 1, 0, 1)
        lay.setSpacing(2)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.lbl_name = QLabel(label.upper())
        self.lbl_name.setObjectName("KpiLabel")
        self.lbl_val = QLabel("--")
        self.lbl_val.setObjectName("MonoValue")
        top.addWidget(self.lbl_name)
        top.addStretch(1)
        top.addWidget(self.lbl_val)
        lay.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        lay.addWidget(self.bar)

    def set_utilization(self, used_text: str, ratio: float, *, color: str | None = None) -> None:
        self.lbl_val.setText(used_text)
        pct = max(0, min(100, int(round(ratio * 100))))
        self.bar.setValue(pct)
        chunk_color = color or (
            QORVEX_COLORS["crimson"]
            if pct >= 85
            else (QORVEX_COLORS["amber"] if pct >= 55 else QORVEX_COLORS["gold"])
        )
        self.bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {chunk_color}; }}")


class InstitutionalTable(QTableWidget):
    """Dense read-only institutional financial blotter with 22px rows and tabular alignment."""

    def __init__(self, columns: Sequence[str], *, sortable: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(0, len(columns), parent)
        self._sortable = sortable
        self.setHorizontalHeaderLabels(list(columns))
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(22)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setShowGrid(True)
        if self._sortable:
            self.setSortingEnabled(True)

    def set_rows(self, rows: Sequence[Sequence[str]], *, numeric_cols: set[int] | None = None) -> None:
        num = numeric_cols or set()
        if self._sortable:
            self.setSortingEnabled(False)
        self.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                item = QTableWidgetItem(str(val))
                if c_idx in num:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(r_idx, c_idx, item)
        if self._sortable:
            self.setSortingEnabled(True)


class _BarTimeAxisItem(pg.AxisItem):
    """Bottom axis formatting integer bar indices as IST HH:MM timestamps."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._labels: list[str] = []

    def set_timestamps(self, timestamps: Sequence[str]) -> None:
        out: list[str] = []
        for ts in timestamps:
            s = str(ts)
            if "T" in s and len(s) >= 16:
                out.append(s[11:16])
            elif len(s) >= 10:
                out.append(s[:10])
            else:
                out.append(s)
        self._labels = out

    def tickStrings(self, values, scale, spacing):  # noqa: N802
        out: list[str] = []
        for v in values:
            idx = int(round(v))
            if 0 <= idx < len(self._labels) and abs(v - idx) < 0.25:
                out.append(self._labels[idx])
            else:
                out.append("")
        return out


def _settlement_suffix(bar: CompletedBarItem) -> str:
    state = getattr(bar, "settlement_state", None)
    if not state:
        return ""
    age = getattr(bar, "settlement_age_s", None)
    text = f"  |  {state}" + (f" (age {age:.0f}s)" if isinstance(age, (int, float)) else "")
    canonical = getattr(bar, "canonical_ohlc", None)
    if state == "SUPERSEDED" and canonical:
        o, h, l, c = canonical
        text += f"  |  canonical v{getattr(bar, 'canonical_version', '?')} O:{o:.2f} H:{h:.2f} L:{l:.2f} C:{c:.2f}"
    return text


# SUPERSEDED: shown value replaced by a verified canonical version. CORRECTED: a changed historical
# value awaiting re-confirmation (blocks qualification). UNSTABLE: repeated disagreement.
_SETTLEMENT_OUTLINES = {"SUPERSEDED": "gold", "CORRECTED": "amber", "SETTLEMENT_UNSTABLE": "amber"}


def candle_style(state: str | None) -> tuple[str | None, bool]:
    """(outline colour key or None for the bull/bear pen, hollow body) for a settlement state."""
    return _SETTLEMENT_OUTLINES.get(state or ""), state == "PROVISIONAL"


def _render_key(bar: CompletedBarItem) -> tuple:
    return (bar.timestamp, bar.open, bar.high, bar.low, bar.close, bar.volume, getattr(bar, "settlement_state", None),
            getattr(bar, "canonical_ohlc", None))


def settlement_summary(bars: Sequence[CompletedBarItem]) -> str:
    states = [getattr(b, "settlement_state", None) for b in bars]
    if not bars or not any(states):
        return "Settlement: NOT ANNOTATED"
    counts: dict[str, int] = {}
    for s in states:
        if s:
            counts[s] = counts.get(s, 0) + 1
    tally = "  ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    return f"Settlement: latest{_settlement_suffix(bars[-1]) or '  |  NOT ANNOTATED'}  |  {tally}"


class _CandlestickGraphicsItem(pg.GraphicsObject):
    """PyQtGraph OHLC candlestick graphics item using genuine persisted OHLC bars."""

    def __init__(self, bars: Sequence[CompletedBarItem]) -> None:
        super().__init__()
        self._bars = list(bars)
        self._picture = QPicture()
        self._bounds = QRectF()
        self._generate_picture()

    def _generate_picture(self) -> None:
        pic = QPicture()
        p = QPainter(pic)
        if not self._bars:
            p.end()
            self._picture = pic
            self._bounds = QRectF()
            return
        w = 0.34
        bull_pen = pg.mkPen(QORVEX_COLORS["emerald"], width=1.1)
        bear_pen = pg.mkPen(QORVEX_COLORS["crimson"], width=1.1)
        bull_brush = pg.mkBrush(QORVEX_COLORS["emerald"])
        bear_brush = pg.mkBrush(QORVEX_COLORS["crimson"])
        hollow_brush = pg.mkBrush(None)
        lo_all = min(b.low for b in self._bars)
        hi_all = max(b.high for b in self._bars)
        for i, b in enumerate(self._bars):
            is_bull = b.close >= b.open
            outline, hollow = candle_style(getattr(b, "settlement_state", None))
            p.setPen(pg.mkPen(QORVEX_COLORS[outline], width=1.6) if outline else (bull_pen if is_bull else bear_pen))
            p.setBrush(hollow_brush if hollow else (bull_brush if is_bull else bear_brush))
            p.drawLine(QPointF(i, b.low), QPointF(i, b.high))
            body_lo = min(b.open, b.close)
            body_hi = max(b.open, b.close)
            body_h = max(body_hi - body_lo, max(0.05, (hi_all - lo_all) * 0.002))
            p.drawRect(QRectF(i - w, body_lo, w * 2, body_h))
        p.end()
        self._picture = pic
        self._bounds = QRectF(-0.8, lo_all, max(1.6, len(self._bars) + 0.6), max(0.1, hi_all - lo_all))

    def paint(self, p, *args) -> None:
        p.drawPicture(0, 0, self._picture)

    def boundingRect(self) -> QRectF:
        return self._bounds


class _ResettablePlotWidget(pg.PlotWidget):
    """PlotWidget supporting double-click reset and cursor-centered X-axis wheel zoom."""

    def __init__(self, on_reset=None, on_wheel_zoom=None, **kwargs) -> None:
        super().__init__(**kwargs)
        self._on_reset = on_reset
        self._on_wheel_zoom = on_wheel_zoom

    def mouseDoubleClickEvent(self, ev) -> None:  # type: ignore[override]
        if callable(self._on_reset):
            self._on_reset()
            ev.accept()
            return
        super().mouseDoubleClickEvent(ev)

    def wheelEvent(self, ev) -> None:  # type: ignore[override]
        if callable(self._on_wheel_zoom):
            self._on_wheel_zoom(ev)
            return
        super().wheelEvent(ev)


class FinancialCandlestickChart(QWidget):
    """Interactive PyQtGraph OHLC candlestick chart with historical backfill, crosshair, zoom/pan, and fit."""

    def __init__(
        self,
        empty_message: str,
        *,
        load_older_fn: Callable[[str], object] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._empty_message = empty_message
        self._load_older_fn = load_older_fn
        self._bars: list[CompletedBarItem] = []
        self._ys: list[float] = []
        self._has_volume = False
        self._user_interacted = False
        self._suppress_range_hook = False
        self._loading_older = False
        self._earliest_exhausted = False
        self._last_requested_before: str | None = None
        self._last_label = "NIFTY"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        self._readout = QLabel("Crosshair: --")
        self._readout.setObjectName("MonoValue")
        lay.addWidget(self._readout)
        self._settlement_lbl = QLabel("Settlement: --")
        self._settlement_lbl.setObjectName("MonoValue")
        self._settlement_lbl.setToolTip(
            "Hollow = PROVISIONAL (live, under verification age). Filled = verified or awaiting "
            "verification. Gold outline = SUPERSEDED (shown value replaced by a verified canonical version; "
            "see the status line). Amber outline = CORRECTED (changed value awaiting re-confirmation) or "
            "SETTLEMENT_UNSTABLE."
        )
        lay.addWidget(self._settlement_lbl)

        pg.setConfigOptions(antialias=True)
        self._time_axis = _BarTimeAxisItem(orientation="bottom")
        self._plot = _ResettablePlotWidget(
            on_reset=self.fit_view,
            on_wheel_zoom=self._on_wheel_zoom,
            background=QORVEX_COLORS["bg_input"],
            axisItems={"bottom": self._time_axis},
        )
        self._plot.showGrid(x=True, y=True, alpha=0.14)
        self._plot.hideAxis("left")
        self._plot.showAxis("right")
        axis_pen = pg.mkPen(QORVEX_COLORS["border"])
        text_pen = pg.mkPen(QORVEX_COLORS["muted"])
        for side in ("bottom", "right"):
            ax = self._plot.getAxis(side)
            ax.setPen(axis_pen)
            ax.setTextPen(text_pen)
        self._plot.getAxis("right").setWidth(56)
        self._plot.setMenuEnabled(False)
        self._plot.setMouseEnabled(x=True, y=False)
        vb = self._plot.getPlotItem().getViewBox()
        vb.setDefaultPadding(0.0)
        vb.setMouseMode(pg.ViewBox.PanMode)
        vb.sigRangeChangedManually.connect(self._mark_user_interacted)
        vb.sigXRangeChanged.connect(self._on_x_range_changed)
        lay.addWidget(self._plot, 1)

        self._empty_lbl = QLabel(empty_message, self._plot)
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setWordWrap(True)
        self._empty_lbl.setStyleSheet(
            f"color: {QORVEX_COLORS['muted']}; background-color: transparent; font-size: 11px;"
        )

        self._vline = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(QORVEX_COLORS["gold_muted"], style=Qt.PenStyle.DashLine))
        self._hline = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen(QORVEX_COLORS["gold_muted"], style=Qt.PenStyle.DashLine))
        self._plot.scene().sigMouseMoved.connect(self._on_mouse_moved)

    def set_load_older_fn(self, fn: Callable[[str], object] | None) -> None:
        self._load_older_fn = fn

    def _mark_user_interacted(self, *_args) -> None:
        self._user_interacted = True

    def _fit_y_for_x_range(self, x0: float, x1: float) -> None:
        if not self._bars:
            return
        i0 = max(0, int(x0))
        i1 = min(len(self._bars) - 1, int(x1) + 1)
        if i1 < i0:
            i0, i1 = 0, len(self._bars) - 1
        visible = self._bars[i0 : i1 + 1]
        lo = min(b.low for b in visible)
        hi = max(b.high for b in visible)
        span = max(1.0, hi - lo)
        pad_y = span * 0.06
        bottom_pad = span * 0.22 if self._has_volume else pad_y
        self._plot.setYRange(lo - bottom_pad, hi + pad_y, padding=0.0)

    def _on_wheel_zoom(self, ev) -> None:
        if not self._bars:
            ev.ignore()
            return
        delta = ev.angleDelta().y()
        if delta == 0:
            ev.ignore()
            return
        vb = self._plot.getPlotItem().getViewBox()
        x0, x1 = vb.viewRange()[0]
        cur_span = max(1.0, x1 - x0)
        factor = 0.80 if delta > 0 else 1.25
        min_span = 10.0
        max_span = max(120.0, float(len(self._bars)) * 1.5)
        new_span = max(min_span, min(max_span, cur_span * factor))

        scene_pos = self._plot.mapToScene(ev.position().toPoint())
        anchor_x = vb.mapSceneToView(scene_pos).x()
        if not (x0 <= anchor_x <= x1):
            anchor_x = (x0 + x1) / 2.0
        rel = (anchor_x - x0) / cur_span
        new_x0 = anchor_x - rel * new_span
        new_x1 = new_x0 + new_span

        self._user_interacted = True
        self._suppress_range_hook = True
        try:
            self._plot.setXRange(new_x0, new_x1, padding=0.0)
            self._fit_y_for_x_range(new_x0, new_x1)
        finally:
            self._suppress_range_hook = False
        self._on_x_range_changed()
        ev.accept()

    def _on_x_range_changed(self, *_args) -> None:
        if (
            self._suppress_range_hook
            or not self._bars
        ):
            return
        self._user_interacted = True
        vb = self._plot.getPlotItem().getViewBox()
        x0, x1 = vb.viewRange()[0]
        self._suppress_range_hook = True
        try:
            self._fit_y_for_x_range(x0, x1)
        finally:
            self._suppress_range_hook = False
        if self._loading_older or self._earliest_exhausted or self._load_older_fn is None:
            return
        span = x1 - x0
        if x0 <= 5.0 or span > len(self._bars) * 1.05:
            self._request_older_bars()

    def _request_older_bars(self) -> None:
        if not self._bars or self._load_older_fn is None:
            return
        earliest_ts = self._bars[0].timestamp
        if earliest_ts == self._last_requested_before:
            return
        self._loading_older = True
        self._last_requested_before = earliest_ts
        try:
            snap = self._load_older_fn(earliest_ts)
        except Exception as exc:  # noqa: BLE001
            self._readout.setText(f"{self._last_label}  |  History load error: {type(exc).__name__}")
            self._loading_older = False
            return

        err = getattr(snap, "error", None)
        older_bars = list(getattr(snap, "bars", ()) or ())
        if err and not older_bars:
            self._readout.setText(f"{self._last_label}  |  History unavailable: {err}")
            self._loading_older = False
            return

        existing_ts = {b.timestamp for b in self._bars}
        new_older = [b for b in older_bars if b.timestamp not in existing_ts]
        if not new_older:
            self._earliest_exhausted = True
            self._loading_older = False
            return

        merged = sorted(new_older + self._bars, key=lambda b: b.timestamp)
        added = len(merged) - len(self._bars)
        vb = self._plot.getPlotItem().getViewBox()
        x0, x1 = vb.viewRange()[0]
        y0, y1 = vb.viewRange()[1]
        self._user_interacted = True
        self._render_bars(merged, label=self._last_label, preserve_range=(x0 + added, x1 + added, y0, y1))
        self._loading_older = False

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._empty_lbl.setGeometry(8, 0, max(1, self._plot.width() - 16), self._plot.height())

    def fit_view(self) -> None:
        self._user_interacted = False
        if not self._bars:
            return
        x0 = -0.6
        x1 = max(1.0, len(self._bars) - 0.4)
        self._suppress_range_hook = True
        try:
            self._plot.setXRange(x0, x1, padding=0.0)
            self._fit_y_for_x_range(x0, x1)
        finally:
            self._suppress_range_hook = False

    def _initial_view(self) -> None:
        self._user_interacted = False
        if not self._bars:
            return
        visible_count = min(len(self._bars), 80)
        x0 = max(-0.6, len(self._bars) - visible_count - 0.5)
        x1 = max(1.0, len(self._bars) - 0.4)
        self._suppress_range_hook = True
        try:
            self._plot.setXRange(x0, x1, padding=0.0)
            self._fit_y_for_x_range(x0, x1)
        finally:
            self._suppress_range_hook = False

    def _render_bars(
        self,
        bars: Sequence[CompletedBarItem],
        *,
        label: str,
        preserve_range: tuple[float, float, float, float] | None = None,
    ) -> None:
        self._suppress_range_hook = True
        try:
            self._plot.clear()
            self._bars = list(bars)
            self._ys = [float(b.close) for b in self._bars]
            self._time_axis.set_timestamps([b.timestamp for b in self._bars])

            if not self._bars:
                self._has_volume = False
                self._empty_lbl.setText(self._empty_message)
                self._empty_lbl.show()
                self._readout.setText(f"{label}: UNAVAILABLE")
                self._settlement_lbl.setText("Settlement: --")
                return

            self._empty_lbl.hide()
            self._has_volume = any(int(b.volume or 0) > 0 for b in self._bars)
            self._plot.addItem(_CandlestickGraphicsItem(self._bars))

            if self._has_volume:
                lo = min(b.low for b in self._bars)
                hi = max(b.high for b in self._bars)
                span = max(1.0, hi - lo)
                max_vol = max(int(b.volume or 0) for b in self._bars) or 1
                base_y = lo - span * 0.20
                heights = [(int(b.volume or 0) / max_vol) * (span * 0.16) for b in self._bars]
                colors = [
                    QColor(QORVEX_COLORS["emerald"] if b.close >= b.open else QORVEX_COLORS["crimson"])
                    for b in self._bars
                ]
                for c in colors:
                    c.setAlpha(95)
                vol_item = pg.BarGraphItem(
                    x=list(range(len(self._bars))),
                    y0=base_y,
                    height=heights,
                    width=0.55,
                    brushes=colors,
                    pen=pg.mkPen(None),
                )
                self._plot.addItem(vol_item)

            self._plot.addItem(self._vline, ignoreBounds=True)
            self._plot.addItem(self._hline, ignoreBounds=True)
            if preserve_range is not None:
                x0, x1, _y0, _y1 = preserve_range
                self._plot.setXRange(x0, x1, padding=0.0)
                self._fit_y_for_x_range(x0, x1)
            else:
                self._initial_view()
        finally:
            self._suppress_range_hook = False

        last = self._bars[-1]
        vol_txt = f"  V:{last.volume:,}" if self._has_volume else "  Vol:N/A(Idx)"
        ts_short = last.timestamp[11:19] + " IST" if "T" in last.timestamp and len(last.timestamp) >= 19 else last.timestamp
        self._readout.setText(
            f"{label} [{ts_short}]  O:{last.open:,.2f}  H:{last.high:,.2f}  L:{last.low:,.2f}  C:{last.close:,.2f}{vol_txt}  (loaded={len(self._bars)})"
        )
        self._settlement_lbl.setText(settlement_summary(self._bars))

    def set_bars(self, bars: Sequence[CompletedBarItem], *, label: str = "NIFTY", force_fit: bool = False) -> None:
        self._last_label = label
        incoming = list(bars)
        if force_fit:
            self._user_interacted = False
            self._earliest_exhausted = False
            self._last_requested_before = None
            self._render_bars(incoming, label=label, preserve_range=None)
            return

        if not incoming:
            if not self._bars:
                self._render_bars([], label=label, preserve_range=None)
            return

        if self._bars:
            by_ts = {b.timestamp: b for b in self._bars}
            for b in incoming:
                by_ts[b.timestamp] = b
            merged = sorted(by_ts.values(), key=lambda b: b.timestamp)
            if merged == self._bars:
                return
            if [_render_key(b) for b in merged] == [_render_key(b) for b in self._bars]:
                self._bars = merged
                self._settlement_lbl.setText(settlement_summary(self._bars))
                return
        else:
            merged = sorted(incoming, key=lambda b: b.timestamp)

        preserve: tuple[float, float, float, float] | None = None
        if self._user_interacted and self._bars:
            vb = self._plot.getPlotItem().getViewBox()
            x0, x1 = vb.viewRange()[0]
            y0, y1 = vb.viewRange()[1]
            preserve = (x0, x1, y0, y1)
        self._render_bars(merged, label=label, preserve_range=preserve)

    def _on_mouse_moved(self, pos) -> None:
        if not self._bars or not self._plot.sceneBoundingRect().contains(pos):
            return
        mouse_pt = self._plot.getPlotItem().vb.mapSceneToView(pos)
        idx = int(round(mouse_pt.x()))
        if 0 <= idx < len(self._bars):
            b = self._bars[idx]
            self._vline.setPos(idx)
            self._hline.setPos(b.close)
            ts_txt = b.timestamp.replace("T", " ")[:19] + " IST" if "T" in b.timestamp else b.timestamp
            vol_txt = f"  V:{b.volume:,}" if self._has_volume else ""
            self._readout.setText(
                f"{ts_txt}  |  O:{b.open:,.2f}  H:{b.high:,.2f}  L:{b.low:,.2f}  C:{b.close:,.2f}{vol_txt}"
                f"{_settlement_suffix(b)}"
            )


class FinancialLineChart(QWidget):
    """PyQtGraph institutional right-axis price/equity chart with crosshair, zoom/pan, reset, and empty state."""

    def __init__(self, empty_message: str, *, show_zero_line: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._empty_message = empty_message
        self._show_zero_line = show_zero_line
        self._user_interacted = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        self._readout = QLabel("Crosshair: --")
        self._readout.setObjectName("MonoValue")
        lay.addWidget(self._readout)

        pg.setConfigOptions(antialias=True)
        self._plot = _ResettablePlotWidget(on_reset=self.fit_view, background=QORVEX_COLORS["bg_input"])
        self._plot.showGrid(x=True, y=True, alpha=0.14)
        self._plot.hideAxis("left")
        self._plot.showAxis("right")
        axis_pen = pg.mkPen(QORVEX_COLORS["border"])
        text_pen = pg.mkPen(QORVEX_COLORS["muted"])
        for side in ("bottom", "right"):
            ax = self._plot.getAxis(side)
            ax.setPen(axis_pen)
            ax.setTextPen(text_pen)
        self._plot.setMenuEnabled(False)
        self._plot.setMouseEnabled(x=True, y=True)
        self._plot.getPlotItem().getViewBox().sigRangeChangedManually.connect(self._mark_user_interacted)
        lay.addWidget(self._plot, 1)

        self._empty_lbl = QLabel(empty_message, self._plot)
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setWordWrap(True)
        self._empty_lbl.setStyleSheet(
            f"color: {QORVEX_COLORS['muted']}; background-color: transparent; font-size: 11px;"
        )
        self._xs: list[float] = []
        self._ys: list[float] = []
        self._timestamps: list[str] = []

        self._vline = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(QORVEX_COLORS["gold_muted"], style=Qt.PenStyle.DashLine))
        self._hline = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen(QORVEX_COLORS["gold_muted"], style=Qt.PenStyle.DashLine))
        self._plot.scene().sigMouseMoved.connect(self._on_mouse_moved)

    def _mark_user_interacted(self, *_args) -> None:
        self._user_interacted = True

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._empty_lbl.setGeometry(8, 0, max(1, self._plot.width() - 16), self._plot.height())

    def fit_view(self) -> None:
        self._user_interacted = False
        if not self._ys:
            return
        self._plot.enableAutoRange()

    def set_series(
        self,
        values: Sequence[float],
        *,
        label: str = "Series",
        color: str | None = None,
        timestamps: Sequence[str] = (),
    ) -> None:
        prev_len = len(self._ys)
        self._plot.clear()
        self._xs = list(range(len(values)))
        self._ys = [float(v) for v in values]
        self._timestamps = [str(t) for t in timestamps]
        if not self._ys:
            self._empty_lbl.setText(self._empty_message)
            self._empty_lbl.show()
            self._readout.setText(f"{label}: UNAVAILABLE")
            return

        self._empty_lbl.hide()
        line_color = color or QORVEX_COLORS["gold"]
        pen = pg.mkPen(line_color, width=1.8)
        fill_color = QColor(line_color)
        fill_color.setAlpha(32)
        if self._show_zero_line:
            self._plot.addItem(
                pg.InfiniteLine(angle=0, pos=0.0, movable=False, pen=pg.mkPen(QORVEX_COLORS["border"], style=Qt.PenStyle.DotLine)),
                ignoreBounds=True,
            )
        self._plot.plot(
            self._xs,
            self._ys,
            pen=pen,
            fillLevel=0.0 if self._show_zero_line else min(self._ys),
            brush=fill_color,
        )
        self._plot.addItem(self._vline, ignoreBounds=True)
        self._plot.addItem(self._hline, ignoreBounds=True)
        if not self._user_interacted or prev_len == 0:
            self.fit_view()
        lo, hi = min(self._ys), max(self._ys)
        self._readout.setText(f"{label}  last={self._ys[-1]:,.2f}  hi={hi:,.2f}  lo={lo:,.2f}  n={len(self._ys)}")

    def _on_mouse_moved(self, pos) -> None:
        if not self._ys or not self._plot.sceneBoundingRect().contains(pos):
            return
        mouse_pt = self._plot.getPlotItem().vb.mapSceneToView(pos)
        idx = int(round(mouse_pt.x()))
        if 0 <= idx < len(self._ys):
            self._vline.setPos(idx)
            self._hline.setPos(self._ys[idx])
            ts_part = f" ({self._timestamps[idx]})" if idx < len(self._timestamps) else ""
            self._readout.setText(f"Point #{idx + 1}{ts_part}  |  Value: {self._ys[idx]:,.2f}")


class FinancialBarChart(QWidget):
    """PyQtGraph institutional bar chart for Daily P&L and Drawdown distributions."""

    def __init__(self, empty_message: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._empty_message = empty_message
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        self._readout = QLabel("Distribution: --")
        self._readout.setObjectName("MonoValue")
        lay.addWidget(self._readout)

        self._plot = pg.PlotWidget(background=QORVEX_COLORS["bg_input"])
        self._plot.showGrid(x=True, y=True, alpha=0.14)
        self._plot.hideAxis("left")
        self._plot.showAxis("right")
        axis_pen = pg.mkPen(QORVEX_COLORS["border"])
        text_pen = pg.mkPen(QORVEX_COLORS["muted"])
        for side in ("bottom", "right"):
            ax = self._plot.getAxis(side)
            ax.setPen(axis_pen)
            ax.setTextPen(text_pen)
        self._plot.setMenuEnabled(False)
        lay.addWidget(self._plot, 1)

        self._empty_lbl = QLabel(empty_message, self._plot)
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setWordWrap(True)
        self._empty_lbl.setStyleSheet(
            f"color: {QORVEX_COLORS['muted']}; background-color: transparent; font-size: 11px;"
        )
        self._dates: list[str] = []
        self._ys: list[float] = []
        self._plot.scene().sigMouseMoved.connect(self._on_mouse_moved)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._empty_lbl.setGeometry(8, 0, max(1, self._plot.width() - 16), self._plot.height())

    def set_bars(
        self,
        values: Sequence[float],
        *,
        dates: Sequence[str] | None = None,
        label: str = "Daily Net P&L (IST)",
    ) -> None:
        self._plot.clear()
        ys = [float(v) for v in values]
        self._ys = ys
        self._dates = list(dates) if dates is not None else []
        bottom_ax = self._plot.getAxis("bottom")
        if not ys:
            bottom_ax.setTicks(None)
            self._empty_lbl.setText(self._empty_message)
            self._empty_lbl.show()
            self._readout.setText(f"{label}: UNAVAILABLE")
            return

        self._empty_lbl.hide()
        self._plot.addItem(
            pg.InfiniteLine(angle=0, pos=0.0, movable=False, pen=pg.mkPen(QORVEX_COLORS["border"], style=Qt.PenStyle.DotLine)),
            ignoreBounds=True,
        )
        xs = list(range(len(ys)))
        brushes = [
            pg.mkBrush(QORVEX_COLORS["emerald"] if v >= 0 else QORVEX_COLORS["crimson"])
            for v in ys
        ]
        bg = pg.BarGraphItem(x=xs, height=ys, width=0.62, brushes=brushes, pen=pg.mkPen(None))
        self._plot.addItem(bg)
        if self._dates and len(self._dates) == len(ys):
            step = max(1, len(self._dates) // 6)
            ticks = [(i, self._dates[i]) for i in range(0, len(self._dates), step)]
            bottom_ax.setTicks([ticks])
            self._readout.setText(f"{label}  days={len(ys)}  latest={self._dates[-1]} ({ys[-1]:+,.2f})")
        else:
            bottom_ax.setTicks(None)
            self._readout.setText(f"{label}  days={len(ys)}  latest={ys[-1]:+,.2f}")

    def _on_mouse_moved(self, pos) -> None:
        if not self._ys or not self._plot.sceneBoundingRect().contains(pos):
            return
        mouse_pt = self._plot.getPlotItem().vb.mapSceneToView(pos)
        idx = int(round(mouse_pt.x()))
        if 0 <= idx < len(self._ys):
            day = self._dates[idx] if idx < len(self._dates) else f"Day #{idx + 1}"
            self._readout.setText(f"IST Date: {day}  |  Daily Net P&L: ₹{self._ys[idx]:+,.2f}")
