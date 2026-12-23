"""Targeted tests for QORVEX Task 02 UI & engine performance optimisations."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from src.desk_ops.live_paper_app_server import EndpointResultCache
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.models import NAV_SECTIONS
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.qorvex_ui.main_window import QorvexMainWindow


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


class CollectorLogTailReadTests(unittest.TestCase):
    def _make_boundary(self, root: Path) -> LocalDeskEngineBoundary:
        (root / "logs").mkdir(parents=True, exist_ok=True)
        return LocalDeskEngineBoundary(project_root=root)

    def test_missing_and_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            b = self._make_boundary(Path(td))
            self.assertEqual(b._read_last_status_record(), (None, "UNAVAILABLE"))
            b.collector_status_path.write_text("", encoding="utf-8")
            self.assertEqual(b._read_last_status_record(), (None, "UNAVAILABLE"))

    def test_small_file_and_malformed_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            b = self._make_boundary(Path(td))
            rec = {"event": "status", "status": {"latest_price": 25800.5, "connected": True}}
            b.collector_status_path.write_text(json.dumps(rec) + "\n", encoding="utf-8")
            status, state = b._read_last_status_record()
            self.assertEqual(state, "OK")
            self.assertEqual(status["latest_price"], 25800.5)

            b.collector_status_path.write_text(json.dumps(rec) + "\n{broken json\n", encoding="utf-8")
            self.assertEqual(b._read_last_status_record(), (None, "MALFORMED"))

    def test_large_file_tail_read_incomplete_leading_chunk_and_truncation_rotation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            b = self._make_boundary(Path(td))
            line = json.dumps({"event": "status", "status": {"latest_price": 25000.0, "seq": 1}}) + "\n"
            # Write > 200 KB so offset > 0 cuts mid-line on the 64 KB chunk boundary.
            chunk = line * 3000
            last = json.dumps({"event": "status", "status": {"latest_price": 25999.25, "seq": 9999}}) + "\n"
            b.collector_status_path.write_text(chunk + last, encoding="utf-8")

            t0 = time.perf_counter()
            status, state = b._read_last_status_record()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(state, "OK")
            self.assertEqual(status["seq"], 9999)
            self.assertLess(elapsed_ms, 50.0)

            # Truncation
            b.collector_status_path.write_text("", encoding="utf-8")
            self.assertEqual(b._read_last_status_record(), (None, "UNAVAILABLE"))

            # Rotation / replacement
            rotated = Path(td) / "logs" / "nifty_collector_status.jsonl.1"
            b.collector_status_path.write_text(
                json.dumps({"event": "status", "status": {"latest_price": 26100.0}}) + "\n",
                encoding="utf-8",
            )
            os.replace(b.collector_status_path, rotated)
            self.assertEqual(b._read_last_status_record(), (None, "UNAVAILABLE"))
            b.collector_status_path.write_text(
                json.dumps({"event": "status", "status": {"latest_price": 26150.0}}) + "\n",
                encoding="utf-8",
            )
            status2, state2 = b._read_last_status_record()
            self.assertEqual(state2, "OK")
            self.assertEqual(status2["latest_price"], 26150.0)


class RemoteBoundaryDedupTests(unittest.TestCase):
    def test_single_cycle_reuses_snapshot_and_dashboard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            local = LocalDeskEngineBoundary(project_root=root)
            remote = RemoteDeskEngineBoundary(base_url="http://127.0.0.1:8765", local_boundary=local)
            snap_calls = 0

            def fake_req(method: str, path: str, body=None, **kwargs):
                nonlocal snap_calls
                if path == "/api/snapshot":
                    snap_calls += 1
                    return 200, {"app_state": "IDLE", "pnl": {"trades_today": 0, "realised": "0.00"}}
                return 200, {"status": "OK", "service": "qorvex_paper_engine", "pid": 1234}

            with patch.object(remote, "_request_json", side_effect=fake_req):
                raw_snap = remote._fetch_engine_snapshot()
                dash = remote.read_dashboard(snap=raw_snap)
                risk = remote.read_risk_config()
                paper = remote.read_paper_workspace(dash=dash, risk_cfg=risk, snap=raw_snap)
                self.assertEqual(snap_calls, 1)
                self.assertIn("IDLE", dash.trading_engine_status)
                self.assertTrue(paper.paper_available)


class AsyncRefreshAndNavigationTests(unittest.TestCase):
    def test_async_single_flight_coalescing_stale_rejection_and_cached_nav(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "logs").mkdir(parents=True, exist_ok=True)
            b = LocalDeskEngineBoundary(project_root=root)
            win = QorvexMainWindow(
                boundary=b,
                journal_path=root / "paper.sqlite",
                preferences_path=root / "ui_prefs.json",
                project_root=root,
            )
            win._timer.stop()
            try:
                # 1. Cached navigation across all 10 pages makes 0 boundary calls and stays < 100ms
                with patch.object(b, "read_dashboard", side_effect=AssertionError("must not call boundary on cached nav")):
                    for sec in NAV_SECTIONS:
                        t0 = time.perf_counter()
                        win.select_section(sec)
                        dt_ms = (time.perf_counter() - t0) * 1000.0
                        self.assertLess(dt_ms, 100.0)

                # 2. Hidden-screen suppression on active_only bundle
                win.select_section("Settings")
                render_calls: list[str] = []
                orig_render = win._render_section_from_bundle

                def spy_render(section, bundle, *, refresh_age_s):
                    render_calls.append(section)
                    return orig_render(section, bundle, refresh_age_s=refresh_age_s)

                with patch.object(win, "_render_section_from_bundle", side_effect=spy_render):
                    win._apply_cycle_bundle(win._latest_bundle, active_only=True)
                self.assertEqual(render_calls, ["Settings"])
                self.assertIn("Dashboard", win._dirty_screens)
                self.assertNotIn("Settings", win._dirty_screens)

                # 3. Single-flight & coalescing + stale response rejection
                gate = threading.Event()
                fetch_count = 0
                orig_fetch = win._fetch_cycle_bundle

                def slow_fetch():
                    nonlocal fetch_count
                    fetch_count += 1
                    gate.wait(timeout=2.0)
                    return orig_fetch()

                with patch.object(win, "_fetch_cycle_bundle", side_effect=slow_fetch):
                    win.refresh_async()
                    win.refresh_async()
                    win.refresh_async()
                    self.assertTrue(win._refresh_in_flight)
                    self.assertTrue(win._refresh_pending)
                    # Simulate stale seq arrival
                    win._on_async_refresh_done(win._refresh_seq - 1, None, RuntimeError("stale"))
                    self.assertNotIn("stale", win.status_lbl.text())
                    gate.set()
                    win._thread_pool.waitForDone(3000)
                    QApplication.processEvents()
                self.assertGreaterEqual(fetch_count, 1)

                # 4. API timeout / error recovery
                with patch.object(win, "_fetch_cycle_bundle", side_effect=TimeoutError("simulated timeout")):
                    win.refresh_async()
                    win._thread_pool.waitForDone(3000)
                    QApplication.processEvents()
                self.assertIn("Refresh error (TimeoutError)", win.status_lbl.text())

                win.refresh_async()
                win._thread_pool.waitForDone(3000)
                QApplication.processEvents()
                self.assertIn("Telemetry:", win.status_lbl.text())
            finally:
                win.close()


class EngineCacheTests(unittest.TestCase):
    def test_hit_invalidation_ttl_and_error_skip(self) -> None:
        now = [100.0]
        stamp = [("t1", "t5")]
        calls = [0]
        cache = EndpointResultCache(ttl_seconds=4.0, clock_fn=lambda: now[0])

        def compute():
            calls[0] += 1
            return {"ok": True, "n": calls[0]}

        # First call: miss
        p1, hit1 = cache.get_or_compute("dec", input_stamp_fn=lambda: stamp[0], compute_fn=compute)
        self.assertFalse(hit1)
        self.assertEqual(p1["n"], 1)

        # Unchanged within TTL: hit
        now[0] = 102.0
        p2, hit2 = cache.get_or_compute("dec", input_stamp_fn=lambda: stamp[0], compute_fn=compute)
        self.assertTrue(hit2)
        self.assertEqual(p2["n"], 1)

        # New candle stamp: invalidated even within TTL
        stamp[0] = ("t2", "t5")
        p3, hit3 = cache.get_or_compute("dec", input_stamp_fn=lambda: stamp[0], compute_fn=compute)
        self.assertFalse(hit3)
        self.assertEqual(p3["n"], 2)

        # Expired TTL: recomputed
        now[0] = 107.0
        p4, hit4 = cache.get_or_compute("dec", input_stamp_fn=lambda: stamp[0], compute_fn=compute)
        self.assertFalse(hit4)
        self.assertEqual(p4["n"], 3)

        # Error result not cached
        p_err, _ = cache.get_or_compute(
            "intel",
            input_stamp_fn=lambda: stamp[0],
            compute_fn=lambda: {"available": False, "error": "db_down"},
            should_cache_fn=lambda p: bool(p.get("available")),
        )
        self.assertEqual(p_err["error"], "db_down")
        p_ok, hit_after_err = cache.get_or_compute(
            "intel",
            input_stamp_fn=lambda: stamp[0],
            compute_fn=lambda: {"available": True, "error": None},
            should_cache_fn=lambda p: bool(p.get("available")),
        )
        self.assertFalse(hit_after_err)
        self.assertTrue(p_ok["available"])

    def test_bounded_db_stamp_cache_concurrency_error_and_post_invalidation(self) -> None:
        now = [100.0]
        local_stamp = [(1.0, 1.0)]
        db_stamp = [("1m_a", "5m_a")]
        db_calls = [0]
        db_fail = [False]
        compute_calls = [0]
        cache = EndpointResultCache(ttl_seconds=4.0, stamp_ttl_seconds=2.0, clock_fn=lambda: now[0])

        def db_fn():
            db_calls[0] += 1
            if db_fail[0]:
                raise RuntimeError("pg_down")
            return db_stamp[0]

        def compute_fn():
            compute_calls[0] += 1
            return {"ok": True, "c": compute_calls[0], "db_err": db_fail[0]}

        # 1. First call: 1 DB stamp lookup + 1 compute
        p1, h1 = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertFalse(h1)
        self.assertEqual(db_calls[0], 1)

        # 2. Repeated call within stamp_ttl (2s): 0 DB lookups + cache hit
        now[0] = 101.0
        p2, h2 = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertTrue(h2)
        self.assertEqual(db_calls[0], 1)
        self.assertEqual(p2["c"], p1["c"])

        # 3. Local journal/config mtime change invalidates immediately even within stamp_ttl
        local_stamp[0] = (2.0, 1.0)
        p3, h3 = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertFalse(h3)
        self.assertEqual(db_calls[0], 1)
        self.assertEqual(p3["c"], 2)

        # 4. New 1m/5m candle invalidates once stamp_ttl elapses
        now[0] = 102.5
        db_stamp[0] = ("1m_b", "5m_a")
        p4, h4 = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertFalse(h4)
        self.assertEqual(db_calls[0], 2)
        db_stamp[0] = ("1m_b", "5m_b")
        now[0] = 104.6
        p5, h5 = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertFalse(h5)
        self.assertEqual(db_calls[0], 3)

        # 5. DB error clears cached stamp and bypasses cache (no stale hit)
        now[0] = 106.8
        db_fail[0] = True
        p_err, h_err = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertFalse(h_err)
        self.assertTrue(p_err["db_err"])

        # 6. POST invalidate() clears both entry and DB stamp caches
        db_fail[0] = False
        cache.invalidate()
        p6, h6 = cache.get_or_compute("dec", input_stamp_fn=lambda: local_stamp[0], db_stamp_fn=db_fn, compute_fn=compute_fn)
        self.assertFalse(h6)

        # 7. Concurrent stamp requests are serialized (only 1 DB call on stamp miss)
        cache.invalidate()
        db_calls[0] = 0
        barrier = threading.Barrier(4)
        results: list[tuple[Any, bool]] = []

        def worker():
            barrier.wait()
            results.append(cache.get_db_stamp(db_fn))

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(db_calls[0], 1)
        self.assertEqual(len(results), 4)

    def test_http_endpoint_cache_hit_under_10ms(self) -> None:
        import urllib.request
        from datetime import datetime, timezone
        from http.server import ThreadingHTTPServer
        from types import SimpleNamespace
        from src.desk_ops.live_paper_app_server import make_handler

        ts = datetime(2026, 12, 18, 15, 25, tzinfo=timezone.utc)
        bar = SimpleNamespace(timestamp=ts)
        bars_calls = [0]
        dec_calls = [0]
        intel_calls = [0]

        def fake_bars(**kwargs):
            bars_calls[0] += 1
            time.sleep(0.03)
            return SimpleNamespace(bars=(bar,), error=None)

        def fake_dec(**kwargs):
            dec_calls[0] += 1
            time.sleep(0.05)
            d = SimpleNamespace(
                decision_id="d1", evaluated_at=ts.isoformat(), candle_timestamp_1m=ts.isoformat(),
                candle_timestamp_5m=ts.isoformat(), market_bias="NEUTRAL", regime="RANGE",
                setup_classification="NONE", confirmation_status="PENDING", passed_conditions=[],
                failed_conditions=[], invalidation_conditions=[], risk_status="APPROVED",
                risk_summary="OK", final_decision="REJECTED", explanation="STALE",
                executable_options_ready=False,
            )
            return d, []

        def fake_intel(**kwargs):
            intel_calls[0] += 1
            time.sleep(0.05)
            return SimpleNamespace(
                assessed_at=ts, available=True, source="PG", freshness_1m="STALE", freshness_5m="STALE",
                last_1m_at=ts.isoformat(), last_5m_at=ts.isoformat(), last_close=25805.75,
                bias="NEUTRAL", strength="LOW", trend="FLAT", momentum="FLAT",
                momentum_pct=0.0, volatility_pct=0.1, support=25700.0, resistance=25900.0,
                vwap=None, sentiment="UNAVAILABLE", strategy_assessment="NONE",
                candidate_status="NONE", rejection_reason="STALE", warnings=[], quality="OK", error=None,
            )

        app = SimpleNamespace(paths=SimpleNamespace(journal=None, desk_config=None), snapshot=lambda: {})
        handler_cls = make_handler(app)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with patch("src.desk_ops.live_paper_app_server.read_ops_completed_bars", side_effect=fake_bars), \
                 patch("src.desk_ops.live_paper_app_server.run_trade_decision_cycle", side_effect=fake_dec), \
                 patch("src.desk_ops.live_paper_app_server.evaluate_live_nifty_intelligence", side_effect=fake_intel), \
                 patch("src.desk_ops.live_paper_app_server.list_analysis_history", return_value=[]):
                # Misses
                t0 = time.perf_counter()
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/decision", timeout=5).read()
                dec_miss_ms = (time.perf_counter() - t0) * 1000
                t0 = time.perf_counter()
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/intelligence", timeout=5).read()
                intel_miss_ms = (time.perf_counter() - t0) * 1000

                # Hits (0 extra DB stamp calls, < 10 ms!)
                t0 = time.perf_counter()
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/decision", timeout=5).read()
                dec_hit_ms = (time.perf_counter() - t0) * 1000
                t0 = time.perf_counter()
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/intelligence", timeout=5).read()
                intel_hit_ms = (time.perf_counter() - t0) * 1000

                self.assertEqual(bars_calls[0], 2)  # 1x 1m + 1x 5m across all 4 requests!
                self.assertEqual(dec_calls[0], 1)
                self.assertEqual(intel_calls[0], 1)
                self.assertLess(dec_hit_ms, 10.0)
                self.assertLess(intel_hit_ms, 10.0)
                self.assertGreater(dec_miss_ms, dec_hit_ms)
                self.assertGreater(intel_miss_ms, intel_hit_ms)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
