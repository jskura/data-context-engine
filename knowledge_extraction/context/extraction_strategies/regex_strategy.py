"""Regex-based extraction strategy (wraps existing ConceptExtractor logic)."""

import time
from typing import Any, Dict, Optional

from .base import ExtractionResult, ExtractionStrategy


class RegexExtractionStrategy(ExtractionStrategy):
    """
    Regex-based concept extraction.

    Wraps the existing RegexConceptExtractor with 43 compiled patterns
    and 18 abbreviation expansions. Zero external dependencies.
    """

    strategy_name = "regex"

    def __init__(self):
        from ..extraction import RegexConceptExtractor
        self._legacy = RegexConceptExtractor()

    async def extract(
        self,
        question: str,
        graph_vocabulary=None,
        user_context=None,
    ) -> ExtractionResult:
        start = time.perf_counter()

        concepts = await self._legacy.extract(question)
        intents = self._legacy.detect_intents(question)

        # Tag extraction source on all concepts
        for c in concepts:
            c.extraction_source = "regex"

        elapsed_ms = (time.perf_counter() - start) * 1000

        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="regex",
            extraction_time_ms=elapsed_ms,
            metadata={},
        )
