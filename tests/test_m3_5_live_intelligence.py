"""M3.5 live volatility and PDH/PDL intelligence: shared definitions, evidence pack, live service, store and UI.

Synthetic data only. The evidence pack is built from a small synthetic M3.5 engine run in a temporary
directory; nothing under data/, logs/, research/ or config/ is written.
"""

from __future__ import annotations

import ast
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from src.historical_intelligence.cost_model import ApprovedCostModel
from src.historical_intelligence.discovery import breakouts as BO
from src.historical_intelligence.discovery.engine import DiscoveryEngine
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods
from src.historical_intelligence.discovery.library import Context
from src.historical_intelligence.discovery.m35 import M35Program, build_live_evidence_pack
from src.historical_intelligence.discovery.store import DiscoveryStore
from src.live_intelligence import core as K
from src.live_intelligence import presentation as P
from src.live_intelligence.evidence import PACK_SCHEMA, EvidenceUnavailable, load_pack
from src.live_intelligence.service import SOURCE_REPLAY, LiveIntelligenceService, research_summary
from src.live_intelligence.store import TABLES, LiveIntelligenceStore
from tests import isolation
from tests.test_m3_3_discovery import synth_frame

REPO = Path(__file__).resolve().parents[1]
IST = ZoneInfo("Asia/Kolkata")
SYNTH_DATASET = {"dataset_id": "SYNTHETIC_M35_TEST:v0001", "partition": "SYNTHETIC", "file_sha256": "0" * 64,
                 "content_hash": "1" * 64}
M35_IDS = ("PX01", "PX02", "PK01", "PT01", "Q01")
U = 1.0
LEVEL = 100.0

_FIX: dict = {}


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def tearDownModule() -> None:
    tmp = _FIX.pop("tmp", None)
    if tmp is not None:
        tmp.cleanup()


def fixture() -> dict:
    """Synthetic frame, M3.5 engine run and live evidence pack (built once per module)."""
    if "pack_path" in _FIX:
        return _FIX
    tmp = tempfile.TemporaryDirectory()
    d = Path(tmp.name)
    f = synth_frame(360, seed=21)
    model = ApprovedCostModel(order_value_inr=10_000.0, order_value_basis="unit test")
    store = DiscoveryStore(d / "historical_m35_research.sqlite")
    rep = DiscoveryEngine(store).run(f, dataset=SYNTH_DATASET, cost_model=model,
                                     program=M35Program(abnormal_dates=(), include_autonomous=False, only_ids=M35_IDS))
    pack = build_live_evidence_pack(descriptive=rep.descriptive, results=rep.results,
                                    specs=store.registrations(rep.run_id),
                                    run={"run_id": rep.run_id, "results_hash": rep.results_hash,
                                         "dataset_id": SYNTH_DATASET["dataset_id"],
                                         "content_hash": SYNTH_DATASET["content_hash"]},
                                    m34={"run_id": "D-synthetic", "results_hash": "2" * 64, "volatility_statuses": {}},
                                    cost=model.describe())
    pack_path = d / "pack.json"
    pack_path.write_text(json.dumps(pack, sort_keys=True), encoding="utf-8")
    ctx = Context(discovery_end=Periods.for_sessions(f.S, DiscoveryValidationConfig()).discovery_end)
    ctx.cache["abnormal_dates"] = ()
    _FIX.update(tmp=tmp, dir=d, frame=f, rep=rep, pack=pack, pack_path=pack_path, ctx=ctx)
    return _FIX


def bar_items(f, sessions) -> list[dict]:
    out = []
    for s in sessions:
        d0 = f.dates[s]
        for b in range(f.B):
            ts = datetime(d0.year, d0.month, d0.day, 9, 15, tzinfo=IST) + timedelta(minutes=5 * b)
            out.append({"timestamp": ts.isoformat(), "open": float(f.o[s, b]), "high": float(f.h[s, b]),
                        "low": float(f.l[s, b]), "close": float(f.c[s, b])})
    return out


def session(bars: dict[int, tuple[float, float, float, float]], base: float = 98.0, n: int = 75):
    o, h, lo, c = [], [], [], []
    last = base
    for b in range(n):
        if b in bars:
            bo, bh, bl, bc = bars[b]
        else:
            bo = bc = last
            bh, bl = last + 0.01, last - 0.01
        o.append(bo), h.append(bh), lo.append(bl), c.append(bc)
        last = bc
    return o, h, lo, c


def scan(arrs, orient: int = 1, level: float = LEVEL):
    return K.scan_crossings(*arrs, level, orient, U)


def mirror(arrs, axis: float = 200.0):
    o, h, lo, c = arrs
    return [axis - x for x in o], [axis - x for x in lo], [axis - x for x in h], [axis - x for x in c]


# ---------------------------------------------------------------------- shared definitions


class CrossingDefinitionTests(unittest.TestCase):
    def test_wick_cross_is_not_a_close_breakout(self) -> None:
        ev = scan(session({10: (99.5, 100.5, 99.4, 99.8)}))
        self.assertEqual([(e.kind, e.bar, e.confirm, e.k) for e in ev], [("CROSS", 10, "WICK", 1)])

    def test_penetration_below_threshold_is_not_a_cross(self) -> None:
        self.assertEqual(scan(session({10: (99.5, 100.04, 99.4, 99.8)})), [])

    def test_close_breakout_and_failure(self) -> None:
        ev = scan(session({10: (99.5, 100.6, 99.4, 100.4), 11: (100.4, 100.5, 100.1, 100.3),
                           12: (100.3, 100.35, 99.8, 99.9)}))
        self.assertEqual([(e.kind, e.bar, e.confirm) for e in ev],
                         [("CROSS", 10, "CLOSE"), ("CLOSE_BREAK", 10, "CLOSE"), ("FAILED", 12, "FAILED")])

    def test_failure_outside_window_is_not_counted(self) -> None:
        bars = {10: (99.5, 100.6, 99.4, 100.4)}
        for b in range(11, 18):
            bars[b] = (100.4, 100.5, 100.3, 100.4)
        bars[18] = (100.4, 100.45, 99.8, 99.9)
        self.assertNotIn("FAILED", [e.kind for e in scan(session(bars))])

    def test_no_duplicate_until_reset_then_second_crossing(self) -> None:
        bars = {10: (99.5, 100.5, 99.4, 99.8), 11: (99.8, 100.5, 99.7, 99.9),
                14: (99.9, 99.95, 99.5, 99.6), 20: (99.6, 100.5, 99.5, 99.8)}
        ev = scan(session(bars))
        self.assertEqual([(e.kind, e.bar, e.k) for e in ev], [("CROSS", 10, 1), ("CROSS", 20, 2)])

    def test_session_opening_beyond_level_is_not_armed(self) -> None:
        bars = {0: (100.5, 100.8, 100.4, 100.6), 1: (100.6, 100.9, 100.5, 100.7)}
        self.assertEqual(scan(session(bars, base=100.7)), [])

    def test_pdl_is_the_mirror_of_pdh(self) -> None:
        arrs = session({10: (99.5, 100.6, 99.4, 100.4), 12: (100.3, 100.35, 99.8, 99.9)})
        up = [(e.kind, e.bar, e.k, e.confirm) for e in scan(arrs)]
        down = [(e.kind, e.bar, e.k, e.confirm) for e in scan(mirror(arrs), orient=-1, level=100.0)]
        self.assertEqual(up, down)

    def test_scan_is_causal(self) -> None:
        b = np.arange(75)
        c = 99.6 + 1.2 * np.sin(b / 4.0)
        o = np.r_[99.0, c[:-1]]
        h = np.maximum(o, c) + 0.2
        lo = np.minimum(o, c) - 0.2
        full = scan((o, h, lo, c))
        self.assertTrue(full)
        for j in range(75):
            part = scan((o[:j + 1], h[:j + 1], lo[:j + 1], c[:j + 1]))
            self.assertEqual(part, [e for e in full if e.bar <= j])


class PathOutcomeTests(unittest.TestCase):
    def test_session_end_and_pending(self) -> None:
        o, h, lo, c = session({})
        self.assertEqual(K.measure_path(h, lo, c, 70, 6, LEVEL, 1, "CROSS", U, 2.0)["reason"],
                         "INCOMPLETE_SESSION_END")
        self.assertEqual(K.session_end_reason(70, 6), "INCOMPLETE_SESSION_END")
        self.assertIsNone(K.session_end_reason(68, 6))
        self.assertEqual(K.measure_path(h[:15], lo[:15], c[:15], 10, 12, LEVEL, 1, "CROSS", U, 2.0)["reason"],
                         "PENDING")

    def test_continuation_and_reversal(self) -> None:
        bars = {10: (99.5, 100.6, 99.4, 100.4)}
        for i, b in enumerate(range(11, 23)):
            p = 100.4 + 0.1 * (i + 1)
            bars[b] = (p - 0.1, p + 0.05, p - 0.15, p)
        o, h, lo, c = session(bars)
        r = K.measure_path(h, lo, c, 10, 12, LEVEL, 1, "CROSS", U, 2.0)
        self.assertEqual(r["outcome"], "CONTINUATION")
        self.assertAlmostEqual(r["net_units"], 1.2, places=6)
        self.assertFalse(r["crossed_back"])
        bars = {10: (99.5, 100.6, 99.4, 100.4), 11: (100.4, 100.45, 99.2, 99.3)}
        o, h, lo, c = session(bars)
        r = K.measure_path(h, lo, c, 10, 12, LEVEL, 1, "CROSS", U, 2.0)
        self.assertEqual(r["outcome"], "REVERSAL")
        self.assertTrue(r["crossed_back"])
        self.assertEqual(r["t_crossed_back_bars"], 1)
        self.assertTrue(r["retest"])

    def test_failed_events_are_favourable_back_inside(self) -> None:
        bars = {10: (99.5, 100.6, 99.4, 100.4), 12: (100.3, 100.35, 99.8, 99.9)}
        for i, b in enumerate(range(13, 25)):
            p = 99.9 - 0.1 * (i + 1)
            bars[b] = (p + 0.1, p + 0.15, p - 0.05, p)
        o, h, lo, c = session(bars)
        r = K.measure_path(h, lo, c, 12, 12, LEVEL, 1, "FAILED", U, 2.0)
        self.assertGreater(r["net_units"], 0)
        self.assertEqual(r["outcome"], "CONTINUATION")

    def test_volatility_classification(self) -> None:
        self.assertEqual(K.classify_vol_level(None), "UNAVAILABLE")
        self.assertEqual(K.classify_vol_level(1.0), "UNUSUAL")
        self.assertEqual(K.classify_vol_level(10.0), "LOW")
        self.assertEqual(K.classify_vol_level(50.0), "NORMAL")
        self.assertEqual(K.classify_vol_level(90.0), "ELEVATED")
        self.assertEqual(K.classify_vol_level(99.0), "UNUSUAL")
        self.assertEqual(K.classify_vol_trend(0.7), "CONTRACTING")
        self.assertEqual(K.classify_vol_trend(1.0), "STABLE")
        self.assertEqual(K.classify_vol_trend(1.3), "EXPANDING")

    def test_atr_matches_research_frame(self) -> None:
        f = synth_frame(20, seed=4)
        h, lo, c = f.h.ravel(), f.l.ravel(), f.c.ravel()
        np.testing.assert_allclose(K.wilder_atr(h, lo, c), f.atr.ravel(), equal_nan=True)


# ---------------------------------------------------------------------- evidence pack


class EvidencePackTests(unittest.TestCase):
    def test_pack_verifies_and_carries_provenance(self) -> None:
        fx = fixture()
        pack = load_pack(fx["pack_path"])
        self.assertEqual(pack.data["schema"], PACK_SCHEMA)
        self.assertEqual(pack.run_id, fx["rep"].run_id)
        prov = pack.provenance()
        self.assertEqual(prov["pack_hash"], fx["pack"]["content_hash"])
        self.assertEqual(pack.data["core_version"], K.CORE_VERSION)

    def test_tampered_or_foreign_pack_is_rejected(self) -> None:
        fx = fixture()
        data = json.loads(fx["pack_path"].read_text(encoding="utf-8"))
        data["policy"]["close_units"] = 0.3
        bad = fx["dir"] / "tampered.json"
        bad.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(EvidenceUnavailable):
            load_pack(bad)
        data = json.loads(fx["pack_path"].read_text(encoding="utf-8"))
        data["schema"] = "other.v0"
        bad.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(EvidenceUnavailable):
            load_pack(bad)

    def test_research_summary_is_derived_from_pack_only(self) -> None:
        rows = research_summary(load_pack(fixture()["pack_path"]))
        self.assertEqual(len(rows), len(K.FAMILIES) * len(K.HORIZON_BARS))
        px01 = next(r for r in rows if r["family"] == "PDH_UPWARD_CROSS" and r["horizon"] == "30m")
        self.assertIsNotNone(px01["status_continuation"])


# ---------------------------------------------------------------------- live service and store


class LiveServiceTests(unittest.TestCase):
    def _service(self, store: Path, clock) -> LiveIntelligenceService:
        return LiveIntelligenceService(pack_path=fixture()["pack_path"], store_path=store, source=SOURCE_REPLAY,
                                       clock=clock)

    def test_bar_by_bar_replay_matches_research_events(self) -> None:
        fx = fixture()
        f = fx["frame"]
        et = BO.real_events(f, fx["ctx"])
        with tempfile.TemporaryDirectory() as td:
            clock = [datetime.now(timezone.utc)]
            for s in range(f.S - 4, f.S):
                svc = self._service(Path(td) / "replay.sqlite", lambda: clock[0])
                hist = bar_items(f, range(s - 13, s))
                cur = bar_items(f, [s])
                snap = None
                for i, item in enumerate(cur):
                    clock[0] = (datetime.fromisoformat(item["timestamp"]) + timedelta(minutes=5, seconds=5)
                                ).astimezone(timezone.utc)
                    snap = svc.update(hist + cur[:i + 1])
                    for e in snap["events"]:
                        self.assertLessEqual(e["slot"], i, "event reported before its bar completed")
                self.assertEqual(snap["status"], "OK", snap.get("reason"))
                live = sorted((e["family"], e["slot"], e["crossing_number"]) for e in snap["events"])
                m = et.s == s
                research = sorted(zip(et.family[m].tolist(), et.b[m].tolist(), et.k[m].tolist()))
                self.assertEqual(live, research)
                idx = {(et.family[i], int(et.b[i])): i for i in np.nonzero(m)[0].tolist()}
                for e in snap["events"]:
                    i = idx[(e["family"], e["slot"])]
                    self.assertEqual({n: et.cond[n][i] for n in K.CONDITION_NAMES}, e["conditions"])
            counts = LiveIntelligenceStore(Path(td) / "replay.sqlite").counts()
            self.assertGreater(counts["forecast_records"], 0)
            self.assertGreater(counts["forecast_outcomes"], 0)

    def test_store_is_append_only_and_idempotent(self) -> None:
        f = fixture()["frame"]
        items = bar_items(f, range(f.S - 14, f.S))
        last = datetime.fromisoformat(items[-1]["timestamp"]) + timedelta(minutes=5, seconds=2)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "live.sqlite"
            self._service(path, lambda: last.astimezone(timezone.utc)).update(items)
            first = LiveIntelligenceStore(path).counts()
            self._service(path, lambda: last.astimezone(timezone.utc)).update(items)
            self.assertEqual(LiveIntelligenceStore(path).counts(), first)
            conn = sqlite3.connect(str(path))
            try:
                for t in TABLES:
                    if first[t]:
                        with self.assertRaises(sqlite3.DatabaseError):
                            conn.execute(f"UPDATE {t} SET recorded_at = 'x'")
                        with self.assertRaises(sqlite3.DatabaseError):
                            conn.execute(f"DELETE FROM {t}")
            finally:
                conn.close()

    def test_outcomes_do_not_alter_recorded_forecasts(self) -> None:
        f = fixture()["frame"]
        s = f.S - 1
        hist = bar_items(f, range(s - 13, s))
        cur = bar_items(f, [s])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "live.sqlite"
            clock = [datetime.now(timezone.utc)]
            svc = self._service(path, lambda: clock[0])
            for i in range(30):
                clock[0] = (datetime.fromisoformat(cur[i]["timestamp"]) + timedelta(minutes=5, seconds=3)
                            ).astimezone(timezone.utc)
                svc.update(hist + cur[:i + 1])
            store = LiveIntelligenceStore(path)
            before = store.query("SELECT * FROM forecast_records WHERE slot < 10 ORDER BY forecast_id")
            for i in range(30, 75):
                clock[0] = (datetime.fromisoformat(cur[i]["timestamp"]) + timedelta(minutes=5, seconds=3)
                            ).astimezone(timezone.utc)
                svc.update(hist + cur[:i + 1])
            after = store.query("SELECT * FROM forecast_records WHERE slot < 10 ORDER BY forecast_id")
            self.assertEqual(before, after)
            self.assertTrue(store.query("SELECT 1 FROM forecast_outcomes o JOIN forecast_records f USING "
                                        "(forecast_id) WHERE f.slot < 10"))
            statuses = {r["status"] for r in store.query("SELECT status FROM event_outcomes")}
            self.assertTrue(statuses <= {"COMPLETE", "INCOMPLETE_SESSION_END", "DATA_GAP",
                                         "UNRESOLVABLE_BARS_UNAVAILABLE"})

    def test_stale_bars_record_no_forecasts_and_flag_late_events(self) -> None:
        f = fixture()["frame"]
        items = bar_items(f, range(f.S - 14, f.S))
        late = datetime.fromisoformat(items[-1]["timestamp"]) + timedelta(days=2)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "live.sqlite"
            snap = self._service(path, lambda: late.astimezone(timezone.utc)).update(items)
            store = LiveIntelligenceStore(path)
            self.assertEqual(store.counts()["forecast_records"], 0)
            rows = store.query("SELECT late_detection FROM event_records")
            self.assertEqual(len(rows), len(snap["events"]))
            self.assertTrue(all(r["late_detection"] == 1 for r in rows))

    def test_missing_pack_and_short_history_are_unavailable_not_errors(self) -> None:
        svc = LiveIntelligenceService(pack_path=fixture()["dir"] / "missing.json")
        snap = svc.update(bar_items(fixture()["frame"], [10, 11]))
        self.assertEqual(snap["status"], "UNAVAILABLE")
        svc = LiveIntelligenceService(pack_path=fixture()["pack_path"])
        snap = svc.update([])
        self.assertEqual(snap["status"], "UNAVAILABLE")
        with tempfile.TemporaryDirectory() as td:
            items = bar_items(fixture()["frame"], [10])
            clock = datetime.fromisoformat(items[-1]["timestamp"]) + timedelta(minutes=5, seconds=1)
            svc = LiveIntelligenceService(pack_path=fixture()["pack_path"], store_path=Path(td) / "s.sqlite",
                                          clock=lambda: clock.astimezone(timezone.utc))
            snap = svc.update(items)
            self.assertEqual((snap["status"], snap["reason"]), ("DEGRADED", "ATR_WARMUP"))
            self.assertFalse(snap["levels"]["available"])
            self.assertEqual(snap["events"], [])
            self.assertEqual(LiveIntelligenceStore(Path(td) / "s.sqlite").counts()["forecast_records"], 0)


# ---------------------------------------------------------------------- presentation and UI


def _live_snapshot() -> dict:
    f = fixture()["frame"]
    s = f.S - 1
    items = bar_items(f, range(s - 13, s)) + bar_items(f, [s])[:60]
    return LiveIntelligenceService(pack_path=fixture()["pack_path"]).update(items)


def _all_text(snap: dict) -> list[str]:
    out = [P.headline(snap)[0], P.regime_text(snap)[0], P.level_text(snap), P.event_text(snap)]
    out += [P.window_text(snap, w) for w in ("15m", "30m", "60m", "REST")]
    for ev in snap.get("events") or []:
        out += [P.context_text(ev, h) for h in K.HORIZON_BARS]
        out += [" ".join(r) for r in P.horizon_rows(ev)]
        out += [" ".join(r) for r in P.condition_rows(ev)]
    out += [" ".join(r) for r in P.forecast_rows(snap)]
    return out


class PresentationTests(unittest.TestCase):
    def test_live_text_never_says_probability(self) -> None:
        snap = _live_snapshot()
        self.assertEqual(snap["status"], "OK", snap.get("reason"))
        for t in _all_text(snap):
            self.assertNotIn("probab", t.lower())
            self.assertNotIn("guarantee", t.lower())

    def test_unavailable_snapshot_renders_unavailable(self) -> None:
        for snap in (None, {"status": "UNAVAILABLE", "reason": "x", "events": []}):
            self.assertEqual(P.regime_text(snap)[0], "UNAVAILABLE")
            self.assertEqual(P.window_text(snap, "60m"), "UNAVAILABLE")
            self.assertEqual(P.level_text(snap), "UNAVAILABLE")
            self.assertEqual(P.forecast_rows(snap), [])


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_panels_render_unavailable_and_live_snapshots(self) -> None:
        from src.qorvex_ui.live_intel_panels import BreakoutIntelPanel, LiveIntelDashboardPanel, StrategyIntelPanel

        snap = _live_snapshot()
        for cls_ in (LiveIntelDashboardPanel, BreakoutIntelPanel, StrategyIntelPanel):
            w = cls_()
            w.render(None)
            w.render({"status": "UNAVAILABLE", "reason": "evidence pack not found", "events": []})
            w.render(snap)
        bp = BreakoutIntelPanel()
        bp.render(snap)
        self.assertEqual(bp.events_table.rowCount(), len(snap["events"]))
        sp = StrategyIntelPanel()
        sp.render(snap)
        self.assertEqual(sp.research_table.rowCount(), len(K.FAMILIES) * len(K.HORIZON_BARS))

    def test_main_window_bundle_carries_live_intel_without_writing(self) -> None:
        from src.desktop_app.boundary import LocalDeskEngineBoundary
        from src.desktop_app.models import CompletedBarItem, CompletedBarsSnapshot
        from src.live_intelligence.evidence import PACK_RELATIVE
        from src.qorvex_ui.main_window import QorvexMainWindow

        f = fixture()["frame"]
        items = [CompletedBarItem(volume=0, source="SYNTHETIC", timeframe="5m", **d)
                 for d in bar_items(f, range(f.S - 14, f.S))]
        calls: list[int] = []

        def bars(timeframe="1m", *, limit=240, before=None):
            sel = tuple(items[-limit:]) if timeframe == "5m" else ()
            if timeframe == "5m" and limit in (1, 1000):
                calls.append(limit)
            return CompletedBarsSnapshot(symbol="NIFTY 50", timeframe=timeframe, bars=sel, source="SYNTHETIC",
                                         bar_source="SYNTHETIC", last_bar_at=sel[-1].timestamp if sel else "",
                                         age_seconds=None, freshness="STALE")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pack = root / PACK_RELATIVE
            pack.parent.mkdir(parents=True)
            pack.write_bytes(fixture()["pack_path"].read_bytes())
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(project_root=root, journal_path=jpath)
            boundary.read_completed_bars = bars  # type: ignore[method-assign]
            win = QorvexMainWindow(boundary=boundary, journal_path=jpath, preferences_path=root / "prefs.json",
                                   project_root=root)
            try:
                calls.clear()
                win._live_bars_key = None
                snap = win._read_live_intel()
                self.assertEqual(snap["status"], "OK", snap.get("reason"))
                self.assertEqual(calls, [1, 1000])
                win._read_live_intel()
                self.assertEqual(calls, [1, 1000, 1], "unchanged latest bar must not refetch history")
                bundle = win._fetch_cycle_bundle()
                self.assertEqual(bundle["live_intel"]["status"], "OK")
                for section in ("Dashboard", "Trading Workspace", "Strategies"):
                    win._render_section_from_bundle(section, bundle, refresh_age_s=0.0)
                self.assertEqual(win.strat_screen.strategy_intel_panel.research_table.rowCount(),
                                 len(K.FAMILIES) * len(K.HORIZON_BARS))
                self.assertTrue(snap["persistence"]["enabled"])
                # M3 data compliance: the UI keeps live intelligence in process memory only.
                self.assertEqual(snap["persistence"]["store"], ":memory:")
                self.assertFalse((root / "live_intelligence").exists())
            finally:
                win._closed = True
                win.close()


class LabM35Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_widget_loads_read_only(self) -> None:
        from src.historical_intelligence.lab_screen import M35ResearchWidget

        db = fixture()["dir"] / "historical_m35_research.sqlite"
        mtime = db.stat().st_mtime_ns
        w = M35ResearchWidget(db)
        w.refresh()
        w.breakout_catalogue.refresh()
        w.scenario_catalogue.refresh()
        w.wait_idle()
        self.assertIn("RESEARCH ONLY", w.banner.text())
        self.assertIn("not probabilities", w.banner.text())
        self.assertIn("PDH_UPWARD_CROSS", w.breakout_text.toPlainText())
        self.assertIn("LIVE VOLATILITY MODEL", w.vol_text.toPlainText())
        self.assertIn(fixture()["rep"].run_id, w.runs_text.toPlainText())
        self.assertEqual(w.breakout_catalogue.table.rowCount(), 4)
        self.assertEqual(w.scenario_catalogue.table.rowCount(), 1)
        self.assertEqual(db.stat().st_mtime_ns, mtime)
        w.deleteLater()

    def test_widget_without_store_and_lab_tab(self) -> None:
        from src.historical_intelligence.lab_screen import HistoricalIntelligenceLabScreen, M35ResearchWidget

        missing = fixture()["dir"] / "none" / "historical_m35_research.sqlite"
        w = M35ResearchWidget(missing)
        w.refresh()
        w.wait_idle()
        self.assertIn("No M3.5 run published", w.runs_text.toPlainText())
        self.assertFalse(missing.exists())
        w.deleteLater()
        lab = HistoricalIntelligenceLabScreen(fixture()["dir"] / "lab.sqlite")
        names = [lab.tabs.tabText(i) for i in range(lab.tabs.count())]
        self.assertTrue(any("M3.5" in n for n in names))
        self.assertTrue(any("M3.4" in n for n in names))
        self.assertEqual(lab.m35_tab.db_path, fixture()["dir"] / "historical_m35_research.sqlite")
        lab.deleteLater()


# ---------------------------------------------------------------------- separation and safety


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                names.add("src.live_intelligence." + (n.module or ""))
            elif n.module:
                names.add(n.module)
    return names


class SeparationTests(unittest.TestCase):
    def test_live_package_imports_no_research_ui_broker_or_database_code(self) -> None:
        banned = ("src.historical_intelligence", "PySide6", "src.desk_ops", "src.integrations", "psycopg",
                  "src.desktop_app", "src.execution", "src.qorvex_ui", "src.monitoring")
        for path in (REPO / "src" / "live_intelligence").glob("*.py"):
            for name in _imports(path):
                self.assertFalse(name.startswith(banned), f"{path.name} imports {name}")

    def test_panels_hold_no_trading_logic(self) -> None:
        names = _imports(REPO / "src" / "qorvex_ui" / "live_intel_panels.py")
        self.assertEqual(names, {"__future__", "typing", "PySide6.QtWidgets", "src.live_intelligence",
                                 "src.qorvex_ui.widgets"})
        text = (REPO / "src" / "qorvex_ui" / "live_intel_panels.py").read_text(encoding="utf-8")
        for word in ("send_command", "place_order", "DeskCommand", "QUALIFIED"):
            self.assertNotIn(word, text)

    def test_collector_import_closure_excludes_new_modules(self) -> None:
        seen: set[str] = set()
        stack = ["src.integrations.kite.collector_cli"]
        while stack:
            mod = stack.pop()
            if mod in seen:
                continue
            seen.add(mod)
            base = REPO / Path(*mod.split("."))
            path = base.with_suffix(".py") if base.with_suffix(".py").exists() else base / "__init__.py"
            if not path.exists():
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("src"):
                    stack.append(n.module)
                    stack.extend(f"{n.module}.{a.name}" for a in n.names)
                elif isinstance(n, ast.Import):
                    stack.extend(a.name for a in n.names if a.name.startswith("src"))
        self.assertIn("src.integrations.kite.collector_cli", seen)
        self.assertFalse(any(m.startswith(("src.live_intelligence", "src.qorvex_ui", "src.historical_intelligence"))
                             for m in seen))

    def test_real_execution_and_order_mutation_stay_disabled(self) -> None:
        from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled

        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
