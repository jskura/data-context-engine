"""
Tag Propagation Engine.

Ingests externally-detected tags (from SDP/Gemini), maps them to categories,
stores them as TagAssignment nodes, and propagates them along lineage edges
using transformation-aware rules.
"""

from .models import TagCategory, TagAssignment, PropagationResult
from .taxonomy import SDP_INFOTYPE_MAPPING, map_infotype_to_categories
from .rules import get_propagation_rule, PROPAGATION_RULES
from .propagation import PropagationEngine
