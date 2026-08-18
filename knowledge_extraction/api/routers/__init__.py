"""
API routers for the Graph Exploration REST API.

This package contains FastAPI router modules that define HTTP endpoints
and handle request/response processing.

Routers:
    - entities: Entity CRUD and relationship queries
    - lineage: Lineage traversal (upstream/downstream)
    - lineage_strength: Usage-based lineage strength (Phase 2.4)
    - search: Full-text and semantic search
    - statistics: Graph statistics and metrics
    - health: Health check endpoints
    - glossary: Business glossary operations (Phase 8)
    - usage: Usage statistics from query logs (Phase 2.3)
    - layers: Four-layer architecture overview and metrics
    - similarity: Entity similarity detection and comparison (Phase 14)
    - context: NL2SQL context generation and LLM integration (Phase 2.2)
    - fast: Fast API for SQL Assistant (<200ms target)
    - deep: Deep API for Talk-to-Data (128K+ token context)
    - tags: Tag propagation and ingestion (Phase 21.3)
    - feedback: Usage-based learning feedback (Phase 21.6)
    - patterns: Pattern template execution (Phase 21.8)
    - impact: Impact analysis (Phase 21.8)
    - export: Graph export in multiple formats (Phase 21.8)
    - learning: Query intent reconstruction and resolution learning (Phase 24)
"""

from .entities import router as entities_router
from .lineage import router as lineage_router
from .lineage_strength import router as lineage_strength_router
from .search import router as search_router
from .statistics import router as statistics_router
from .health import router as health_router
from .glossary import router as glossary_router
from .usage import router as usage_router
from .layers import router as layers_router
from .similarity import router as similarity_router
from .context import router as context_router
from .fast import router as fast_router
from .deep import router as deep_router
from .graph_health import router as graph_health_router
from .tags import router as tags_router
from .feedback import router as feedback_router
from .patterns import router as patterns_router
from .impact import router as impact_router
from .export import router as export_router
from .paths import router as paths_router
from .resolution import router as resolution_router
from .reasoning import router as reasoning_router
from .personalization import router as personalization_router
from .eval import router as eval_router
from .learning import router as learning_router
from .wizard import router as wizard_router
from .ontology import router as ontology_router
from .admin import router as admin_router
from .cypher import router as cypher_router
from .nl2metadata import router as nl2metadata_router

__all__ = [
    "entities_router",
    "lineage_router",
    "lineage_strength_router",
    "search_router",
    "statistics_router",
    "health_router",
    "glossary_router",
    "usage_router",
    "layers_router",
    "similarity_router",
    "context_router",
    "fast_router",
    "deep_router",
    "graph_health_router",
    "tags_router",
    "feedback_router",
    "patterns_router",
    "impact_router",
    "export_router",
    "paths_router",
    "resolution_router",
    "reasoning_router",
    "personalization_router",
    "eval_router",
    "learning_router",
    "wizard_router",
    "ontology_router",
    "admin_router",
    "cypher_router",
    "nl2metadata_router",
]
