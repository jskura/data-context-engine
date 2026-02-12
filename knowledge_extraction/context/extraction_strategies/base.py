"""Base class for extraction strategies."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..models import BusinessConcept, IntentType


@dataclass
class ExtractionResult:
    """Output from any extraction strategy."""
    concepts: List[BusinessConcept]
    intents: List[IntentType]
    extraction_strategy: str
    extraction_time_ms: float
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "extraction_strategy": self.extraction_strategy,
            "extraction_time_ms": self.extraction_time_ms,
            "concepts_count": len(self.concepts),
            "intents": [i.value for i in self.intents],
            "metadata": self.metadata,
        }


class ExtractionStrategy(ABC):
    """Abstract base class for concept extraction strategies."""

    strategy_name: str = "base"

    @abstractmethod
    async def extract(
        self,
        question: str,
        graph_vocabulary: Optional[Any] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> ExtractionResult:
        """
        Extract business concepts and intents from a question.

        Args:
            question: Natural language question
            graph_vocabulary: Pre-built vocabulary for grounding (used by llm_hybrid)
            user_context: Optional user context dict

        Returns:
            ExtractionResult with concepts, intents, and metadata
        """
        ...
