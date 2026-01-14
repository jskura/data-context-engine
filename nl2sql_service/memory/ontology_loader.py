"""
Ontology Loader - Load ontology from Neo4j knowledge graph.

Phase 16.6.4: Loads canonical ontology and merges learned synonyms.
"""

from typing import Dict, Optional
import logging

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from nl2sql_service.memory.behavioral_store import BehavioralStore

logger = logging.getLogger(__name__)


class OntologyLoader:
    """
    Load ontology from Neo4j knowledge graph.

    Combines canonical ontology (GlossaryTerms) with learned synonyms
    from user interactions (LearnedSynonyms).
    """

    def __init__(self, neo4j_client: Neo4jAdapter, behavioral_store: BehavioralStore):
        """
        Initialize ontology loader.

        Args:
            neo4j_client: Neo4j adapter for graph operations
            behavioral_store: Store for user preferences and learned synonyms
        """
        self.neo4j = neo4j_client
        self.behavioral_store = behavioral_store

    async def load_ontology(
        self,
        include_learned_synonyms: bool = True,
        min_synonym_confidence: float = 0.60,
    ) -> Dict:
        """
        Load ontology from knowledge graph.

        Loads canonical glossary terms with their synonyms, interpretations,
        and role defaults. Optionally merges in learned synonyms from user
        interactions.

        Args:
            include_learned_synonyms: Whether to include learned synonyms
            min_synonym_confidence: Minimum confidence for learned synonyms (default 0.60)

        Returns:
            Dictionary with structure:
            {
                "terms": {
                    "revenue": {
                        "term": "revenue",
                        "definition": "...",
                        "synonyms": ["sales", "income"],  # Includes learned
                        "interpretations": ["fct_revenue.gross_amount", ...],
                        "role_defaults": {"FINANCE": "fct_revenue.net_amount"}
                    },
                    ...
                }
            }
        """
        logger.info("Loading ontology from knowledge graph...")

        # Load canonical ontology
        ontology = await self._load_canonical_ontology()

        # Merge learned synonyms
        if include_learned_synonyms:
            await self._merge_learned_synonyms(ontology, min_synonym_confidence)

        logger.info(
            f"Loaded ontology with {len(ontology['terms'])} terms, "
            f"learned synonyms: {include_learned_synonyms}"
        )

        return ontology

    async def _load_canonical_ontology(self) -> Dict:
        """
        Load canonical ontology from GlossaryTerm nodes.

        Returns:
            Ontology dictionary with terms
        """
        query = """
        MATCH (term:GlossaryTerm)
        OPTIONAL MATCH (term)-[:HAS_SYNONYM]->(syn:Synonym)
        OPTIONAL MATCH (term)-[:HAS_INTERPRETATION]->(interp:Interpretation)
        OPTIONAL MATCH (term)-[:HAS_ROLE_DEFAULT]->(role:RoleDefault)

        RETURN
            term,
            collect(DISTINCT syn.text) as synonyms,
            collect(DISTINCT interp.value) as interpretations,
            collect(DISTINCT {
                role: role.role,
                interpretation: role.interpretation
            }) as role_defaults
        """

        try:
            results = await self.neo4j.execute_read(query)

            # Build ontology structure
            ontology = {"terms": {}}

            for row in results:
                term_data = row["term"]
                term_name = term_data["term"]

                # Filter out empty role defaults
                role_defaults = {
                    rd["role"]: rd["interpretation"]
                    for rd in row["role_defaults"]
                    if rd["role"] is not None
                }

                ontology["terms"][term_name] = {
                    "term": term_name,
                    "definition": term_data.get("definition", ""),
                    "synonyms": [s for s in row["synonyms"] if s],  # Filter None
                    "interpretations": [i for i in row["interpretations"] if i],
                    "role_defaults": role_defaults,
                }

            logger.debug(f"Loaded {len(ontology['terms'])} canonical terms")
            return ontology

        except Exception as e:
            logger.error(f"Error loading canonical ontology: {e}")
            # Return empty ontology on error
            return {"terms": {}}

    async def _merge_learned_synonyms(
        self, ontology: Dict, min_confidence: float
    ) -> None:
        """
        Merge learned synonyms into ontology.

        Adds learned synonyms to canonical terms' synonym lists if they
        meet the minimum confidence threshold.

        Args:
            ontology: Ontology dictionary to modify in-place
            min_confidence: Minimum confidence to include (default 0.60)
        """
        try:
            # Get all learned synonyms
            learned = await self.behavioral_store.get_learned_synonyms()

            added_count = 0
            skipped_low_confidence = 0
            skipped_missing_canonical = 0

            for from_term, syn in learned.items():
                # Skip if below confidence threshold
                if syn.confidence < min_confidence:
                    skipped_low_confidence += 1
                    continue

                # Check if canonical term exists in ontology
                if syn.to_term not in ontology["terms"]:
                    logger.warning(
                        f"Learned synonym '{from_term}' → '{syn.to_term}' "
                        f"but canonical term not in ontology"
                    )
                    skipped_missing_canonical += 1
                    continue

                # Add to canonical term's synonyms if not already present
                existing_synonyms = ontology["terms"][syn.to_term]["synonyms"]
                if from_term.lower() not in [s.lower() for s in existing_synonyms]:
                    existing_synonyms.append(from_term)
                    added_count += 1
                    logger.debug(
                        f"Added learned synonym: '{from_term}' → '{syn.to_term}' "
                        f"(confidence: {syn.confidence:.2f}, users: {syn.user_count})"
                    )

            logger.info(
                f"Merged learned synonyms: {added_count} added, "
                f"{skipped_low_confidence} skipped (low confidence), "
                f"{skipped_missing_canonical} skipped (missing canonical)"
            )

        except Exception as e:
            logger.error(f"Error merging learned synonyms: {e}")
            # Don't fail the entire load, just skip learned synonyms

    async def get_term_definition(self, term: str) -> Optional[Dict]:
        """
        Get definition for a specific term.

        Args:
            term: Term to look up

        Returns:
            Term definition dictionary or None if not found
        """
        ontology = await self.load_ontology()
        return ontology["terms"].get(term.lower())

    async def get_all_terms(self) -> list:
        """
        Get list of all canonical terms.

        Returns:
            List of term names
        """
        ontology = await self.load_ontology(include_learned_synonyms=False)
        return list(ontology["terms"].keys())

    async def get_all_synonyms(self, include_learned: bool = True) -> Dict[str, str]:
        """
        Get mapping of all synonyms to canonical terms.

        Args:
            include_learned: Whether to include learned synonyms

        Returns:
            Dictionary mapping synonym → canonical term
        """
        ontology = await self.load_ontology(include_learned_synonyms=include_learned)

        synonym_map = {}
        for canonical_term, term_data in ontology["terms"].items():
            for synonym in term_data["synonyms"]:
                synonym_map[synonym.lower()] = canonical_term

        return synonym_map
