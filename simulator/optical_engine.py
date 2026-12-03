"""
NETWATER Simulator Subscriber Access & Optical Network Engine Module.
Provides software simulations of:
- FTTH (Fiber To The Home)
- GPON (Gigabit Passive Optical Network)
- OLT (Optical Line Terminal)
- ONU / ONT (Optical Network Unit / Terminal)
- Optical Distribution Network (ODN) link budgets & passive splitters
- Ethernet access (Gigabit Ethernet port mapping & VLAN tagging)
- Wi-Fi access (Dual-Band 2.4/5.0GHz Wi-Fi 6/5 subsystem)
"""
from backend.app.services.optical_service import (
    calculate_optical_budget,
    SPLITTER_LOSS_MAP,
    DEFAULT_FIBER_LOSS_PER_KM,
    DEFAULT_CONNECTOR_LOSS_DB,
    OpticalAccessService,
    SubscriberAccessEngine,
    optical_service
)

__all__ = [
    "calculate_optical_budget",
    "SPLITTER_LOSS_MAP",
    "DEFAULT_FIBER_LOSS_PER_KM",
    "DEFAULT_CONNECTOR_LOSS_DB",
    "OpticalAccessService",
    "SubscriberAccessEngine",
    "optical_service"
]
