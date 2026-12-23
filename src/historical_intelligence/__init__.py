"""QORVEX M3 Historical Intelligence Lab (research only; no execution or live-state access).

Core modules are Qt-free. The desktop screen lives in `lab_screen` and is imported
only by the UI.
"""

from .models import ENGINE_VERSION, PARTITION_GENUINE, PARTITION_SYNTHETIC, SYNTHETIC_LABEL

__all__ = ["ENGINE_VERSION", "PARTITION_GENUINE", "PARTITION_SYNTHETIC", "SYNTHETIC_LABEL"]
