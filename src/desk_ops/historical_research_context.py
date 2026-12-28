"""Provenance-aware historical research context (M8).

The licensed CSV remains on disk and is never merged with live Kite bars.
Live observations are never relabelled as historical research. Isolated tests
inject a fixture path; they do not read the licensed research dataset.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROVENANCE_HISTORICAL_RESEARCH = "HISTORICAL_RESEARCH"
PROVENANCE_UNAVAILABLE = "UNAVAILABLE"
LICENSING_BLOCKED = "LICENSING_BLOCKED"
DEFAULT_CSV = Path(__file__).resolve().parents[2] / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"


@dataclass(frozen=True)
class HistoricalResearchContext:
    available: bool
    provenance: str
    licensing_status: str
    path_present: bool
    used_in_live_intelligence: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "provenance": self.provenance,
            "licensing_status": self.licensing_status,
            "path_present": self.path_present,
            "used_in_live_intelligence": self.used_in_live_intelligence,
            "detail": self.detail,
        }


def observe_historical_research_context(
    *,
    csv_path: Path | None = None,
    allow_presence_check: bool = True,
) -> HistoricalResearchContext:
    path = csv_path or DEFAULT_CSV
    present = False
    if allow_presence_check:
        try:
            present = path.is_file()
        except Exception:  # noqa: BLE001
            present = False
    if not present:
        return HistoricalResearchContext(
            available=False,
            provenance=PROVENANCE_UNAVAILABLE,
            licensing_status=LICENSING_BLOCKED,
            path_present=False,
            used_in_live_intelligence=False,
            detail="historical_research_unavailable",
        )
    return HistoricalResearchContext(
        available=True,
        provenance=PROVENANCE_HISTORICAL_RESEARCH,
        licensing_status=LICENSING_BLOCKED,
        path_present=True,
        used_in_live_intelligence=False,
        detail="historical_csv_present_not_merged_with_live_kite_data",
    )
