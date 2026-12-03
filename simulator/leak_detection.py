"""
NETWATER Simulator - Intelligent Water Anomaly & Leak Detection Module
STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).

Exports:
- WaterLeakAnomalyEngine
- leak_detection_engine
- DEFAULT_DETECTION_RULES
- ensure_leak_detection_schema
"""

from backend.app.services.leak_detection_engine import (
    WaterLeakAnomalyEngine,
    leak_detection_engine,
    DEFAULT_DETECTION_RULES,
    ensure_leak_detection_schema
)

__all__ = [
    "WaterLeakAnomalyEngine",
    "leak_detection_engine",
    "DEFAULT_DETECTION_RULES",
    "ensure_leak_detection_schema"
]
