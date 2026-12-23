"""L10.4.4 controlled NIFTY index-point paper-session dry run (SIMULATED, disposable database only).

What is real here:
- the production feed gate builder (src.monitoring.paper_health_providers.build_paper_feed_gate);
- the production NSE calendar (config/nse_calendar.json, loaded read-only);
- the existing L10.3 monitor, the paper runner, the paper persistence tables and the daily report.

What is simulated, and labelled in the output:
- the collector status file is written by this script (no collector process runs);
- Kite authentication is a labelled stub (no Kite call is made);
- the market observations are deterministic test bars (no live market data is read or used).

Index points only. No broker order, no rupee figure, no lot size, no options data. Writes only to the
disposable paper_test database, which is checked before anything is written.

Usage:
    PAPER_L11_TEST_DSN="host=127.0.0.1 port=55432 dbname=paper_test user=paper_test_admin" \
        python -B scripts/paper_l1044/dry_run.py <scratch_dir>
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.backtest.costs import PointCostModel  # noqa: E402
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar  # noqa: E402
from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar  # noqa: E402
from src.market_data.session import IST  # noqa: E402
from src.monitoring.alerts import AlertManager  # noqa: E402
from src.monitoring.db_target import DbTargetError  # noqa: E402
from src.monitoring.paper_health_providers import build_paper_feed_gate  # noqa: E402
from src.monitoring.paper_test_connection import connect_paper_test  # noqa: E402
from src.paper_trading.daily_report import build_report, format_report, persist_final_report  # noqa: E402
from src.paper_trading.models import PaperSignal  # noqa: E402
from src.paper_trading.runner import PostgresPaperRunner  # noqa: E402
from tests.test_paper_health_providers import _production_shape  # noqa: E402

SESSION = date(2026, 12, 7)  # verified REGULAR session in config/nse_calendar.json
D = Decimal


class _StubKiteAuth:
    """LABELLED TEST STUB. Stands in for the Kite session check. Makes no network call."""

    def __init__(self):
        self.ok = True

    def verify_stored_session(self):
        if not self.ok:
            raise RuntimeError("stub: session invalid")


class _Clock:
    def __init__(self):
        self.now = None

    def __call__(self):
        return self.now


def _ts(minute):
    return datetime(SESSION.year, SESSION.month, SESSION.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)


def _bar(minute, o, h, l, c):
    return MarketBar(
        symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=_ts(minute),
        open=D(str(o)), high=D(str(h)), low=D(str(l)), close=D(str(c)),
        volume=0, source="DETERMINISTIC_TEST_DATA", is_complete=True, volume_status=VOLUME_UNAVAILABLE,
    )


def _bars():
    out = [_bar(m, 100, 101, 99, 100) for m in range(0, 5)]
    out.append(_bar(5, 100, 101, 99, 100))  # 09:20 entry bar
    out.append(_bar(6, 100, 101, 99, 100))  # 09:21 (feed outage in the dry run)
    out.append(_bar(7, 100, 101, 99, 100))  # 09:22
    out.append(_bar(8, 100, 101, 99, 100))  # 09:23
    out.append(_bar(9, 100, 100, 80, 85))   # 09:24 stop (low 80 <= stop 90)
    return out


def _banner(title):
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def _connect():
    """The only approved target: connect_paper_test (PAPER_L11_TEST_DSN, identity-verified, paper_test only)."""
    try:
        return connect_paper_test(connect_timeout_seconds=10)
    except DbTargetError as error:
        raise SystemExit(f"refusing: {error}") from None


def main(scratch: str) -> int:
    conn = _connect()
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM paper_runner_state WHERE session_date = %s", (SESSION,))
        if cur.fetchone()[0]:
            raise SystemExit(f"session {SESSION} already exists in paper_test; rebuild the disposable database")

    status_path = Path(scratch) / "nifty_collector_status.jsonl"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    if status_path.exists():
        status_path.unlink()
    auth = _StubKiteAuth()
    clock = _Clock()
    calendar = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
    gate = build_paper_feed_gate(
        connection=conn, status_log_path=status_path, auth_service=auth,
        calendar_path=DEFAULT_CALENDAR_PATH, alert_manager=AlertManager(sinks=[]),
    )
    runner = PostgresPaperRunner(conn, cost_model=PointCostModel(), feed_gate=gate, clock=clock)

    tick_age = {"s": 2}

    def publish(at):
        summary = _production_shape(at, tick_age=tick_age["s"], caught_up=True)
        status_path.write_text(json.dumps({"event": "status", "status": summary}) + "\n", encoding="utf-8")
        os.utime(status_path, (at.timestamp(), at.timestamp()))

    def observe(bar):
        clock.now = bar.timestamp + timedelta(seconds=1)
        publish(clock.now)
        return runner.process_observation(bar)

    print("SIMULATED TEST SESSION - NOT A MARKET-HOURS PAPER SESSION")
    print("Observations: DETERMINISTIC TEST DATA (no live feed). Auth: labelled stub (no Kite call).")
    print("Calendar: production config/nse_calendar.json. Units: NIFTY INDEX POINTS only.")
    print(f"Session: {SESSION.isoformat()} ({calendar.get_session(SESSION).session_type})")

    _banner("1. Startup and health assessment")
    clock.now = _ts(5) + timedelta(seconds=1)
    publish(clock.now)
    startup = gate.assess(observation_time=_ts(5), now=clock.now)
    print(f"gate decision at 09:20:01 (observation 09:20): healthy={startup.healthy} "
          f"feed_state={startup.feed_state} reason={startup.reason_code}")
    print(f"collector status file age: 0s (written by this script); auth: stub; db: real paper_test probe")

    _banner("2. Healthy observation processing and signal decision")
    signal = PaperSignal(
        signal_id="DRYRUN-L1044-0001", session_date=SESSION, direction="LONG", signal_time=_ts(5),
        stop_distance_points=D("10"), target_distance_points=D("50"),
    )
    print("register signal:", "accepted" if runner.register_signal(signal) else "already present")
    for bar in _bars()[:6]:
        outcome = observe(bar)
        print(f"  bar {bar.timestamp.strftime('%H:%M')} -> {type(outcome).__name__} "
              f"{getattr(outcome, 'status', '')}".rstrip())
    with conn.cursor() as cur:
        cur.execute("SELECT state, entry_price, stop_price, target_price FROM paper_positions WHERE session_date = %s",
                    (SESSION,))
        print("position after healthy bars:", cur.fetchall())

    _banner("3. Feed failure blocks observations")
    tick_age["s"] = 60
    blocked = observe(_bars()[6])
    print(f"bar 09:21 -> {blocked.status} reason={blocked.reason_code}")
    with conn.cursor() as cur:
        cur.execute("SELECT incident_type, status FROM paper_feed_incidents WHERE session_date = %s", (SESSION,))
        print("incidents:", cur.fetchall())
        cur.execute("SELECT state FROM paper_positions WHERE session_date = %s", (SESSION,))
        print("position state (preserved, no exit invented):", cur.fetchall())
        cur.execute("SELECT count(*) FROM paper_shadow_trades WHERE session_date = %s", (SESSION,))
        print("completed trades:", cur.fetchone()[0])

    _banner("4. Recovery and reconciliation")
    tick_age["s"] = 2
    print("healthy evidence returns; reconciled bars 09:21 to 09:24 re-delivered in order")
    for bar in _bars()[6:]:
        outcome = observe(bar)
        print(f"  bar {bar.timestamp.strftime('%H:%M')} -> {getattr(outcome, 'status', type(outcome).__name__)}")
    with conn.cursor() as cur:
        cur.execute("SELECT incident_type, status FROM paper_feed_incidents WHERE session_date = %s", (SESSION,))
        print("incidents:", cur.fetchall())
        cur.execute("SELECT event_type FROM paper_trade_events e JOIN paper_positions p ON p.signal_key = e.signal_key "
                    "WHERE p.session_date = %s ORDER BY e.event_id", (SESSION,))
        print("events:", [r[0] for r in cur.fetchall()])

    _banner("5. Session finalisation")
    final = runner.finalize_session(SESSION, _bars()[-1])
    print(f"finalise -> {type(final).__name__} {getattr(final, 'status', '')}".rstrip())
    with conn.cursor() as cur:
        cur.execute("SELECT run_status, feed_state, reconciliation_state FROM paper_runner_state WHERE session_date = %s",
                    (SESSION,))
        print("runner state:", cur.fetchone())

    _banner("6. Daily report (index points)")
    report = build_report(conn, SESSION)
    print(format_report(report))

    _banner("7. Daily report persisted as FINAL (disposable database only)")
    if report.is_final:
        stored, written = persist_final_report(conn, report)
        print(f"persisted FINAL report: newly_written={written} status={stored.status}")
        again, written2 = persist_final_report(conn, build_report(conn, SESSION))
        print(f"repeat generation: newly_written={written2} (idempotent)")
    else:
        print(f"not persisted: status is {report.status}")

    _banner("Dry-run summary")
    print("Simulated only. Not a market-hours session. No live collector, no Kite session, no live market data.")
    print("No broker order placed. No rupee figure. No lot size. Index points only.")
    conn.close()
    return 0


if __name__ == "__main__":
    scratch = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="l1044_dry_run_")
    raise SystemExit(main(scratch))
