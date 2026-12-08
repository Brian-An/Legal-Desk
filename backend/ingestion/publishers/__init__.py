"""Adapters for official publishers: Wisconsin LRB, the Minnesota Revisor, and the Illinois courts.

Each adapter reads a publisher's chapter pages, where every section or rule
part becomes one provision revision with its own deep link, pinpoint
anchors, history, and the effective dates the publisher states. See
``wisconsin`` and ``minnesota`` for how each publisher marks dates.
Court opinions are read one PDF per opinion instead; see ``illinois_courts``.
"""

from backend.ingestion.adapters import SourceAdapter
from backend.ingestion.publishers.illinois_courts import IllinoisSupremeCourtAdapter
from backend.ingestion.publishers.minnesota import MinnesotaRulesAdapter, MinnesotaStatutesAdapter
from backend.ingestion.publishers.wisconsin import WisconsinAdminCodeAdapter, WisconsinStatutesAdapter

__all__ = [
    "PUBLISHER_ADAPTERS",
    "IllinoisSupremeCourtAdapter",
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
    "il-supreme-court": IllinoisSupremeCourtAdapter(),
}
