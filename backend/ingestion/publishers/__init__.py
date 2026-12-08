"""Adapters for official publishers: Wisconsin LRB, the Minnesota Revisor, the Illinois General Assembly,
and the Illinois courts.

Each adapter reads a publisher's chapter or section pages, where every section or rule
part becomes one provision revision with its own deep link, pinpoint
anchors, history, and the effective dates the publisher states. See
``wisconsin``, ``minnesota``, and ``illinois`` for how each publisher marks dates.
Court opinions are read one PDF per opinion instead; see ``illinois_courts``.
"""

from backend.ingestion.adapters import SourceAdapter
from backend.ingestion.publishers.illinois import IllinoisAdminCodeAdapter, IllinoisStatutesAdapter
from backend.ingestion.publishers.illinois_courts import IllinoisSupremeCourtAdapter
from backend.ingestion.publishers.minnesota import MinnesotaRulesAdapter, MinnesotaStatutesAdapter
from backend.ingestion.publishers.wisconsin import WisconsinAdminCodeAdapter, WisconsinStatutesAdapter

__all__ = [
    "PUBLISHER_ADAPTERS",
    "IllinoisAdminCodeAdapter",
    "IllinoisStatutesAdapter",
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
    "il-statutes": IllinoisStatutesAdapter(),
    "il-admin-code": IllinoisAdminCodeAdapter(),
    "il-supreme-court": IllinoisSupremeCourtAdapter(),
}
