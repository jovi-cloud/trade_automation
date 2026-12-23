"""HistoricalIntelligenceService: the single facade used by the Lab UI and tests.

Research only. This service has no access to live trading, risk, broker or
execution state and writes only to its own SQLite database.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from src.market_data.calendar import NseMarketCalendar

from . import analytics as an
from .experiments import ExperimentResult, ExperimentSpec, run_experiment, spec_from_json
from .fixtures import FixtureSpec, generate_fixture
from .ingestion import DatasetIngestionService, IngestionResult
from .journal import ResearchJournal
from .models import (
    PARTITION_GENUINE,
    REQUIRED_INGESTION_USES,
    DatasetInfo,
    DatasetStatus,
    HistoricalLabError,
)
from .permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission
from .quality import QualityAssessment, assess_quality
from .query import chart_series, filter_range
from .store import DEFAULT_DB_RELATIVE, HistoricalLabStore
from .timeutil import load_calendar

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / DEFAULT_DB_RELATIVE
ENGINEERING_FIXTURE_NAME = "SYN-ENGINEERING-FIXTURE"


class HistoricalIntelligenceService:
    def __init__(self, db_path: Path | str | None = None, *, calendar: NseMarketCalendar | None = None,
                 store: HistoricalLabStore | None = None) -> None:
        self.store = store or HistoricalLabStore(db_path or DEFAULT_DB_PATH)
        self.calendar = calendar or load_calendar()
        self.ingestion = DatasetIngestionService(self.store)
        self.journal = ResearchJournal(self.store)
        self._assessments: dict[str, QualityAssessment] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ datasets and permission

    def dataset_status(self) -> DatasetStatus:
        decision = evaluate_permission(self.store.latest_permission(HISTORICAL_CSV_SOURCE_ID), HISTORICAL_CSV_SOURCE_ID)
        datasets = self.store.datasets()
        genuine = any(d.partition == PARTITION_GENUINE for d in datasets)
        blocker = None
        if not decision.allowed:
            blocker = (f"GENUINE DATA BLOCKED - {HISTORICAL_CSV_SOURCE_ID} permission is {decision.status}. "
                       f"Required uses not granted: {', '.join(decision.missing_uses) or 'none'}. "
                       "The historical CSV has not been read, copied, hashed or analysed. "
                       "Only SYNTHETIC TEST FIXTURES are available for engineering verification.")
        elif not genuine:
            blocker = "Permission recorded, but no genuine dataset has been ingested yet."
        return DatasetStatus(genuine, blocker, HISTORICAL_CSV_SOURCE_ID, decision.status, decision.missing_uses,
                             datasets)

    def ingest_csv(self, path: Path | str, *, name: str, source_id: str = HISTORICAL_CSV_SOURCE_ID) -> IngestionResult:
        return self.ingestion.ingest_csv(path, source_id=source_id, name=name)

    def ensure_engineering_fixture(self, spec: FixtureSpec = FixtureSpec()) -> DatasetInfo:
        """Return the stored engineering fixture for `spec`, creating a new version only when none matches."""
        with self._lock:
            wanted = json.loads(json.dumps(spec.describe()))
            for d in reversed(self.store.datasets()):
                if d.name == ENGINEERING_FIXTURE_NAME and dict(d.generator) == wanted:
                    return d
            result = self.ingestion.ingest_synthetic(generate_fixture(spec, self.calendar),
                                                     name=ENGINEERING_FIXTURE_NAME, generator=wanted)
            if result.dataset is None:
                raise HistoricalLabError(f"fixture ingestion failed: {result.reasons}")
            return result.dataset

    def _dataset(self, dataset_id: str) -> DatasetInfo:
        info = self.store.dataset(dataset_id)
        if info is None:
            raise HistoricalLabError(f"dataset {dataset_id} not found")
        return info

    # ------------------------------------------------------------------ quality

    def assess(self, dataset_id: str) -> QualityAssessment:
        with self._lock:
            cached = self._assessments.get(dataset_id)
            if cached is not None:
                return cached
            info = self._dataset(dataset_id)
            qa = assess_quality(info, self.store.raw_records(dataset_id), self.calendar, timeframe=info.timeframe)
            if qa.report.report_hash not in {h for h, _ in self.store.quality_reports(dataset_id)}:
                self.store.save_quality_report(dataset_id, qa.report.report_hash,
                                               json.dumps(asdict(qa.report), sort_keys=True, default=str))
            self._assessments[dataset_id] = qa
            return qa

    # ------------------------------------------------------------------ query and analytics

    def candles(self, dataset_id: str, *, start: date | None = None, end: date | None = None, clean_only: bool = True):
        qa = self.assess(dataset_id)
        return filter_range(qa.clean_candles if clean_only else qa.valid_candles, start, end)

    def chart(self, dataset_id: str, *, timeframe: str = "5m", start: date | None = None, end: date | None = None,
              clean_only: bool = True):
        info = self._dataset(dataset_id)
        qa = self.assess(dataset_id)
        bars = self.candles(dataset_id, start=start, end=end, clean_only=clean_only)
        excluded = qa.report.record_count - len(qa.clean_candles if clean_only else qa.valid_candles)
        return chart_series(bars, dataset_id=dataset_id, partition=info.partition, label=info.label,
                            timeframe=timeframe, excluded_record_count=excluded,
                            session_close=lambda d: self.calendar.get_session(d).close_at)

    def analysis(self, dataset_id: str, *, start: date | None = None, end: date | None = None) -> dict[str, Any]:
        info = self._dataset(dataset_id)
        out = an.analysis_summary(self.candles(dataset_id, start=start, end=end))
        out.update({"dataset_id": dataset_id, "partition": info.partition, "label": info.label,
                    "evidence_class": "SYNTHETIC_FIXTURE" if info.is_synthetic else "DERIVED_MEASUREMENT",
                    "volume_analytics": "UNAVAILABLE: volume is zero or missing; no volume indicators or VWAP"})
        return out

    @staticmethod
    def metric_specs():
        return an.METRIC_SPECS

    # ------------------------------------------------------------------ experiments

    def run_experiment(self, dataset_id: str, spec: ExperimentSpec, *, experiment_id: str | None = None,
                       save: bool = True) -> tuple[str, int | None, ExperimentResult]:
        info = self._dataset(dataset_id)
        qa = self.assess(dataset_id)
        start = date.fromisoformat(spec.period_start) if spec.period_start else None
        end = date.fromisoformat(spec.period_end) if spec.period_end else None
        bars = filter_range(qa.clean_candles, start, end)
        if len(bars) < 50:
            raise HistoricalLabError(f"only {len(bars)} clean candles in the selected period")
        limitations = list(qa.report.limitations)
        result = run_experiment(bars, spec, dataset_id=dataset_id, partition=info.partition,
                                content_hash=info.content_hash, quality_report_hash=qa.report.report_hash,
                                limitations=limitations)
        exp_id = experiment_id or f"E-{uuid.uuid4().hex[:12]}"
        version = None
        if save:
            version = self.store.save_experiment(exp_id, spec.title, dataset_id, spec.canonical(),
                                                 result.reproducibility_hash, result.to_json(), result.result_hash)
        return exp_id, version, result

    def verify_reproducibility(self, experiment_id: str, version: int | None = None) -> dict[str, Any]:
        versions = self.store.experiment_versions(experiment_id)
        if not versions:
            raise HistoricalLabError(f"experiment {experiment_id} not found")
        row = versions[-1] if version is None else next(v for v in versions if v["version"] == version)
        spec = spec_from_json(row["spec_json"])
        _, _, rerun = self.run_experiment(row["dataset_id"], spec, save=False)
        return {"experiment_id": experiment_id, "version": row["version"],
                "reproducibility_hash_match": rerun.reproducibility_hash == row["reproducibility_hash"],
                "result_hash_match": rerun.result_hash == row["result_hash"],
                "stored_result_hash": row["result_hash"], "recomputed_result_hash": rerun.result_hash}

    def experiments(self) -> Sequence[dict[str, Any]]:
        return self.store.experiments()

    def experiment_versions(self, experiment_id: str) -> Sequence[dict[str, Any]]:
        return self.store.experiment_versions(experiment_id)

    def comparison_rows(self) -> list[dict[str, Any]]:
        rows = []
        for e in self.store.experiments():
            latest = self.store.experiment_versions(e["experiment_id"])[-1]
            res = json.loads(latest["result_json"])
            gross = res["overall"]["gross"]
            net = res["overall"]["net"]
            rows.append({
                "experiment_id": e["experiment_id"], "version": latest["version"], "title": latest["title"],
                "rule": res["spec"]["entry_rule"], "dataset_id": latest["dataset_id"],
                "partition": res["dataset_partition"], "trades": gross["sample_size"],
                "win_rate": gross["win_rate"], "avg_gross_pct": gross["average_return_pct"],
                "profit_factor": gross["profit_factor"], "max_dd": gross["max_drawdown_pct_points"],
                "net": net if isinstance(net, str) else net.get("average_return_pct"),
                "sample_warning": gross.get("sample_warning"), "repro_hash": latest["reproducibility_hash"][:12],
            })
        return rows


__all__ = ["DEFAULT_DB_PATH", "ENGINEERING_FIXTURE_NAME", "HistoricalIntelligenceService", "REQUIRED_INGESTION_USES"]
