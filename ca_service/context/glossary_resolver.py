"""
Glossary resolver — fetches business glossary terms from the knowledge
graph and formats them for CA API system instructions.
"""

from __future__ import annotations

import logging

from ..clients.graph_client import GraphAPIClient

logger = logging.getLogger(__name__)


async def resolve_all(graph: GraphAPIClient) -> list[dict]:
    """
    Fetch all glossary/business terms from the knowledge graph.

    Returns a list of dicts with term, definition, synonyms.
    """
    terms = []
    try:
        raw = await graph.list_glossary_terms()
        for item in raw:
            metadata = item.get("metadata", {}) or {}
            term_name = item.get("name", "")
            definition = (
                item.get("description", "")
                or metadata.get("definition", "")
                or metadata.get("description", "")
            )
            synonyms = metadata.get("synonyms", []) or []
            if isinstance(synonyms, str):
                synonyms = [s.strip() for s in synonyms.split(",") if s.strip()]

            if term_name:
                terms.append({
                    "term": term_name,
                    "definition": definition,
                    "synonyms": synonyms,
                    "entity_id": item.get("entity_id", ""),
                })
    except Exception as e:
        logger.warning("Failed to fetch glossary terms: %s", e)

    return terms


async def resolve_terms_for_question(
    graph: GraphAPIClient, question: str
) -> list[dict]:
    """
    Resolve glossary terms relevant to a specific question.

    Uses the Graph API term lookup endpoint.
    """
    # Extract candidate terms (simple word-level extraction)
    words = set(question.lower().split())
    matched = []
    all_terms = await resolve_all(graph)
    for t in all_terms:
        term_lower = t["term"].lower()
        if term_lower in words or any(s.lower() in words for s in t.get("synonyms", [])):
            matched.append(t)
    return matched
