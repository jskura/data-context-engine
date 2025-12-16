"""
Glossary Term Resolution Rule.

Provides pre-configured resolution for linking glossary terms to
data assets (tables, columns, dbt models).
"""

from typing import List, Any

from ..config import ResolutionConfig
from ..blocking.base import BlockingStrategy
from ..blocking.name_prefix import NamePrefixBlocking
from ..matching.base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair
from ..matching.name_similarity import NameSimilarityMatcher
from ..matching.property_matcher import PropertyMatcher, word_overlap
from .factory import ResolutionRule


class TermNameMatcher(Matcher):
    """
    Specialized matcher for glossary terms.

    Matches glossary terms to data assets based on:
    - Term name vs asset name similarity
    - Term name appearing in asset description
    - Term synonyms matching asset names

    Unlike SAME_AS resolution, this creates DEFINES relationships.
    """

    def __init__(
        self,
        name_threshold: float = 0.8,
        description_threshold: float = 0.3
    ):
        """
        Initialize the term name matcher.

        Args:
            name_threshold: Minimum name similarity for direct match
            description_threshold: Minimum score when term appears in description
        """
        self.name_threshold = name_threshold
        self.description_threshold = description_threshold

    def can_match(self, pair: EntityPair) -> bool:
        """Check if one entity is a glossary term."""
        type1 = pair.entity1.get("entity_type", "")
        type2 = pair.entity2.get("entity_type", "")
        return "glossary" in type1 or "glossary" in type2

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Match glossary term to data asset.

        Checks:
        1. Term name matches asset name
        2. Term name appears in asset description
        3. Term synonyms match asset name
        """
        # Identify which is the term
        if "glossary" in pair.entity1.get("entity_type", ""):
            term = pair.entity1
            asset = pair.entity2
        else:
            term = pair.entity2
            asset = pair.entity1

        term_name = term.get("name", "").lower()
        asset_name = asset.get("name", "").lower()

        if not term_name or not asset_name:
            return self._no_match(pair, "Missing term or asset name")

        # Check 1: Direct name match
        name_sim = self._compute_name_similarity(term_name, asset_name)
        if name_sim >= self.name_threshold:
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.DEFINES,
                confidence=name_sim,
                evidence=[MatchEvidence(
                    matcher_name=self.get_matcher_name(),
                    evidence_type="term_name_match",
                    score=name_sim,
                    details=f"Term '{term_name}' matches asset '{asset_name}'",
                    raw_data={"term": term_name, "asset": asset_name}
                )],
                metadata={"match_reason": "term_name_match"}
            )

        # Check 2: Term appears in asset description
        asset_desc = (
            asset.get("description", "") or
            asset.get("properties", {}).get("description", "")
        )
        if asset_desc and term_name in asset_desc.lower():
            confidence = self.description_threshold + 0.2
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.DEFINES,
                confidence=confidence,
                evidence=[MatchEvidence(
                    matcher_name=self.get_matcher_name(),
                    evidence_type="term_in_description",
                    score=confidence,
                    details=f"Term '{term_name}' found in asset description",
                    raw_data={"term": term_name, "description_snippet": asset_desc[:100]}
                )],
                metadata={"match_reason": "term_in_description"}
            )

        # Check 3: Term synonyms match asset name
        synonyms = term.get("synonyms", []) or term.get("properties", {}).get("synonyms", [])
        if isinstance(synonyms, str):
            synonyms = [s.strip() for s in synonyms.split(",")]

        for synonym in synonyms:
            syn_sim = self._compute_name_similarity(synonym.lower(), asset_name)
            if syn_sim >= self.name_threshold:
                return MatchResult(
                    entity1_id=pair.entity1_id,
                    entity2_id=pair.entity2_id,
                    match_type=MatchType.DEFINES,
                    confidence=syn_sim * 0.9,  # Slightly lower for synonym
                    evidence=[MatchEvidence(
                        matcher_name=self.get_matcher_name(),
                        evidence_type="synonym_match",
                        score=syn_sim,
                        details=f"Term synonym '{synonym}' matches asset '{asset_name}'",
                        raw_data={"synonym": synonym, "asset": asset_name}
                    )],
                    metadata={"match_reason": "synonym_match"}
                )

        return self._no_match(pair, f"No match between term '{term_name}' and asset '{asset_name}'")

    def _compute_name_similarity(self, name1: str, name2: str) -> float:
        """Compute similarity between two names."""
        # Exact match
        if name1 == name2:
            return 1.0

        # Handle underscores vs spaces
        name1_normalized = name1.replace("_", " ").replace("-", " ")
        name2_normalized = name2.replace("_", " ").replace("-", " ")

        if name1_normalized == name2_normalized:
            return 0.98

        # Check if one contains the other
        if name1 in name2 or name2 in name1:
            shorter = min(len(name1), len(name2))
            longer = max(len(name1), len(name2))
            return shorter / longer

        # Word overlap
        words1 = set(name1_normalized.split())
        words2 = set(name2_normalized.split())

        if not words1 or not words2:
            return 0.0

        intersection = words1.intersection(words2)
        union = words1.union(words2)

        return len(intersection) / len(union)

    def _no_match(self, pair: EntityPair, reason: str) -> MatchResult:
        """Create no-match result."""
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=[MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_match",
                score=0.0,
                details=reason,
                raw_data={}
            )]
        )

    def get_matcher_name(self) -> str:
        """Return matcher name."""
        return "TermNameMatcher"


class GlossaryRule(ResolutionRule):
    """
    Resolution rule for linking glossary terms to data assets.

    Unlike other resolution rules, glossary resolution creates DEFINES
    relationships rather than SAME_AS relationships. A glossary term
    DEFINES a data asset when the term describes what the asset represents.

    Key characteristics:
    - One glossary term can define multiple assets
    - Multiple terms can define the same asset
    - Matching is based on names, descriptions, and synonyms

    Blocking Strategies:
    - NamePrefixBlocking: Groups terms and assets by name prefix

    Matchers:
    - TermNameMatcher: Specialized matcher for term-to-asset linking
    - NameSimilarityMatcher: Fallback for fuzzy name matching

    Example:
        ```python
        rule = GlossaryRule()
        engine = rule.create_engine(storage)
        result = await engine.resolve()
        # Creates DEFINES relationships like:
        # (customer_glossary_term)-[:DEFINES]->(customers_table)
        ```
    """

    def __init__(
        self,
        name_threshold: float = 0.8,
        include_columns: bool = True
    ):
        """
        Initialize the glossary rule.

        Args:
            name_threshold: Minimum name similarity for matching
            include_columns: Whether to link terms to columns
        """
        self.name_threshold = name_threshold
        self.include_columns = include_columns

    def get_blocking_strategies(self) -> List[BlockingStrategy]:
        """
        Return blocking strategies for glossary resolution.

        Uses name prefix blocking since glossary terms and data assets
        often share common terms.
        """
        entity_types = ["glossary_term", "table", "view", "dbt_model"]
        if self.include_columns:
            entity_types.append("column")

        return [
            NamePrefixBlocking(
                prefix_length=4,
                include_entity_types=entity_types,
                # Don't strip prefixes for glossary matching
                strip_prefixes=[],
                min_name_length=3
            ),
        ]

    def get_matchers(self) -> List[Matcher]:
        """
        Return matchers for glossary resolution.
        """
        return [
            # Specialized term matcher
            TermNameMatcher(
                name_threshold=self.name_threshold,
                description_threshold=0.3
            ),

            # Fallback name similarity (with DEFINES type)
            NameSimilarityMatcher(
                threshold=self.name_threshold,
                strip_prefixes=[],
                strip_suffixes=[],
                normalize=True
            ),
        ]

    def get_entity_types(self) -> List[str]:
        """Return entity types handled by this rule."""
        types = ["glossary_term", "table", "view", "dbt_model"]
        if self.include_columns:
            types.append("column")
        return types

    def get_config(self) -> ResolutionConfig:
        """Return configuration for glossary resolution."""
        pairs = [
            ("glossary_term", "table"),
            ("glossary_term", "view"),
            ("glossary_term", "dbt_model"),
        ]
        if self.include_columns:
            pairs.append(("glossary_term", "column"))

        return ResolutionConfig(
            # Lower thresholds for glossary since semantic matching is fuzzy
            auto_merge_threshold=0.85,
            review_threshold=0.6,
            minimum_threshold=0.4,
            entity_type_pairs=pairs,
            source_priority=["glossary"],
            match_relationship_type="SAME_AS",  # Config default
            glossary_relationship_type="DEFINES",  # Used for glossary pairs
        )

    def get_rule_name(self) -> str:
        """Return rule name."""
        return "GlossaryRule"
