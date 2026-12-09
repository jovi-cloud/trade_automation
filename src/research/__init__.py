"""Stage L6: Market Data Intelligence and Research Foundation."""

from src.research.dataset_builder import ResearchDatasetBuilder
from src.research.exceptions import (
    InvalidResearchRangeError,
    ResearchError,
    ResearchExportError,
    ResearchImportError,
    UnsupportedResearchScopeError,
)
from src.research.export import (
    CSV_COLUMNS,
    DatasetExportResult,
    SUPPORTED_EXPORT_FORMATS,
    export_dataset,
)
from src.research.import_dataset import (
    LoadedDatasetPackage,
    load_candles_csv,
    load_candles_jsonl,
    load_exported_dataset,
    load_exported_manifest,
)
from src.research.manifest import (
    FINGERPRINT_ALGORITHM,
    FINGERPRINT_SCHEMA_VERSION,
    build_dataset_id,
    canonical_bar_tuple,
    canonical_decimal_str,
    compute_dataset_fingerprint,
)
from src.research.models import (
    ResearchDataset,
    ResearchDatasetManifest,
    SUPPORTED_RESEARCH_SYMBOLS,
    SUPPORTED_RESEARCH_TIMEFRAMES,
)
from src.research.verification import (
    DatasetVerificationReport,
    verify_exported_dataset,
)

__all__ = [
    "CSV_COLUMNS",
    "DatasetExportResult",
    "DatasetVerificationReport",
    "FINGERPRINT_ALGORITHM",
    "FINGERPRINT_SCHEMA_VERSION",
    "InvalidResearchRangeError",
    "LoadedDatasetPackage",
    "ResearchDataset",
    "ResearchDatasetBuilder",
    "ResearchDatasetManifest",
    "ResearchError",
    "ResearchExportError",
    "ResearchImportError",
    "SUPPORTED_EXPORT_FORMATS",
    "SUPPORTED_RESEARCH_SYMBOLS",
    "SUPPORTED_RESEARCH_TIMEFRAMES",
    "UnsupportedResearchScopeError",
    "build_dataset_id",
    "canonical_bar_tuple",
    "canonical_decimal_str",
    "compute_dataset_fingerprint",
    "export_dataset",
    "load_candles_csv",
    "load_candles_jsonl",
    "load_exported_dataset",
    "load_exported_manifest",
    "verify_exported_dataset",
]
