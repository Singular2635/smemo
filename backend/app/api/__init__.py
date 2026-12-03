"""API-Router (alle Endpunkte unter ``/api``)."""

from . import (
    routes_analysis,
    routes_capture,
    routes_profiles,
    routes_sessions,
    routes_system,
    routes_ui,
)

__all__ = [
    "routes_analysis",
    "routes_capture",
    "routes_profiles",
    "routes_sessions",
    "routes_system",
    "routes_ui",
]
