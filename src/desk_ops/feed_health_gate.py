"""Engine-side live feed health for PAPER admission (M2 admission safety closure).

The engine enforces feed health itself, independent of the supervisor, using the same contract
(``src.monitoring.feed_admission``) and the same M2 assessment (``OperationalFeedHealthMonitor``
with ``OperationalHealthThresholds``) the supervisor's paper feed gate uses.

Evidence is the collector status record dated by ``CollectorStatusSource`` (the time the engine
first saw it appended), so a record that pre-dates the engine, a stale record or an exited
collector is never evidence of a healthy feed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.desk_ops.health import FINAL_EVENT, CollectorStatusSource
from src.integrations.kite.feed_health import OperationalFeedHealthMonitor
from src.market_data.calendar import NseMarketCalendar
from src.monitoring.feed_admission import (
    REASON_ASSESSMENT_FAILED,
    REASON_EVIDENCE_MISSING,
    FeedAdmissionGuard,
    FeedHealthAssessment,
    classify_feed_health,
    evidence_from_report,
    unknown_assessment,
)
from src.monitoring.health import OperationalHealthThresholds

FEED_SYMBOL = "NIFTY"


class CollectorFeedHealthSource:
    """``assess(now, max_evidence_age_seconds=...)`` -> guarded ``FeedHealthAssessment``."""

    def __init__(
        self,
        collector: CollectorStatusSource,
        *,
        calendar: NseMarketCalendar,
        monitor: OperationalFeedHealthMonitor | None = None,
        guard: FeedAdmissionGuard | None = None,
        thresholds: OperationalHealthThresholds | None = None,
    ) -> None:
        if collector is None or not callable(getattr(collector, "latest_record", None)):
            raise ValueError("collector must provide latest_record(now)")
        self._collector = collector
        self._monitor = monitor or OperationalFeedHealthMonitor(
            calendar, config=(thresholds or OperationalHealthThresholds()).to_feed_health_config())
        self._guard = guard or FeedAdmissionGuard()
        self._last: FeedHealthAssessment | None = None

    @property
    def last(self) -> FeedHealthAssessment | None:
        return self._last

    def assess(self, now: datetime, *, max_evidence_age_seconds: int | None) -> FeedHealthAssessment:
        assessment, token = self._classify(now, max_evidence_age_seconds)
        result = self._guard.evaluate(assessment, evidence_token=token)
        self._last = result
        return result

    def _classify(self, now: datetime, max_age: int | None) -> tuple[FeedHealthAssessment, Any]:
        try:
            record = self._collector.latest_record(now)
        except Exception as exc:  # noqa: BLE001 - unreadable evidence is UNKNOWN
            return unknown_assessment(REASON_ASSESSMENT_FAILED,
                                      f"collector evidence unreadable ({type(exc).__name__})",
                                      assessed_at=now), None
        process = record.process
        alive = True if process == "ALIVE" else False if process == "DOWN" else None
        if record.event == FINAL_EVENT:
            alive = False
        age = None
        if record.observed_at is not None:
            age = round((now - record.observed_at).total_seconds(), 3)
            if age < 0:
                age = None
        fresh = None if (age is None or max_age is None) else age <= max_age
        if record.status is None:
            if alive is False:
                return classify_feed_health(evidence_from_report(
                    None, collector_alive=False, evidence_fresh=fresh, evidence_age_seconds=age)), None
            detail = ("collector status log not found" if record.missing else
                      "no collector status has been written since the engine started watching; "
                      "earlier records are not evidence")
            return unknown_assessment(REASON_EVIDENCE_MISSING, detail, assessed_at=now), None
        try:
            report = self._monitor.assess(symbol=FEED_SYMBOL, as_of=now, collector_summary=record.status)
        except Exception as exc:  # noqa: BLE001 - a failed assessment is UNKNOWN, never HEALTHY
            return unknown_assessment(REASON_ASSESSMENT_FAILED,
                                      f"feed health assessment failed ({type(exc).__name__})",
                                      assessed_at=now), None
        evidence = evidence_from_report(report, collector_alive=alive, evidence_fresh=fresh,
                                        evidence_age_seconds=age)
        return classify_feed_health(evidence), record.observed_at
