"""Adapters for official publishers: Wisconsin LRB and the Minnesota Revisor.

Each adapter reads a publisher's chapter pages, where every section or rule
part becomes one provision revision with its own deep link, pinpoint
anchors, history, and the effective dates the publisher states. See
``wisconsin`` and ``minnesota`` for how each publisher marks dates.
"""

from backend.ingestion.adapters import SourceAdapter
from backend.ingestion.publishers.minnesota import MinnesotaRulesAdapter, MinnesotaStatutesAdapter
from backend.ingestion.publishers.wisconsin import WisconsinAdminCodeAdapter, WisconsinStatutesAdapter

__all__ = [
    "PUBLISHER_ADAPTERS",
    "MinnesotaRulesAdapter",
    "MinnesotaStatutesAdapter",
    "WisconsinAdminCodeAdapter",
    "WisconsinStatutesAdapter",
]

# Adapters for the registry's official sources, by source_id.
PUBLISHER_ADAPTERS: dict[str, SourceAdapter] = {
    "wi-statutes": WisconsinStatutesAdapter(),
    "mn-statutes": MinnesotaStatutesAdapter(),
    "wi-admin-code": WisconsinAdminCodeAdapter(),
    "mn-rules": MinnesotaRulesAdapter(),
}
