"""
Linked Resource matcher for Dataplex <-> BigQuery entity resolution.

Parses Dataplex linked_resource URLs like:
  //bigquery.googleapis.com/projects/{p}/datasets/{d}/tables/{t}

and compares against BigQuery entity properties.
"""

import re
from typing import List, Optional, Tuple

from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class LinkedResourceMatcher(Matcher):
    """
    Matches Dataplex catalog entries to BigQuery entities via linked_resource.

    The linked_resource property on Dataplex catalog entries contains a
    fully qualified resource path that can be parsed to extract project,
    dataset, and table identifiers.

    Attributes:
        resource_property: Property name containing the linked resource URL
        bigquery_properties: Property names for project, dataset, and table on the BigQuery entity
        confidence_on_match: Confidence score when the parsed URL matches BigQuery FQN

    Example:
        ```python
        matcher = LinkedResourceMatcher(
            resource_property="linked_resource",
            bigquery_properties=["project", "dataset", "table_id"],
            confidence_on_match=0.99,
        )
        ```
    """

    BIGQUERY_RESOURCE_PATTERN = re.compile(
        r"//bigquery\.googleapis\.com/projects/([^/]+)/datasets/([^/]+)/tables/([^/]+)"
    )

    def __init__(
        self,
        resource_property: str = "linked_resource",
        bigquery_properties: Optional[List[str]] = None,
        confidence_on_match: float = 0.99,
    ):
        """
        Initialize the linked resource matcher.

        Args:
            resource_property: Property name containing the linked resource URL
            bigquery_properties: Property names for [project, dataset, table] on
                the BigQuery entity (default: ["project", "dataset", "table_id"])
            confidence_on_match: Confidence score when parsed URL matches
        """
        self.resource_property = resource_property
        self.bigquery_properties = bigquery_properties or ["project_id", "dataset_id", "table_id"]
        self.confidence_on_match = confidence_on_match

    def can_match(self, pair: EntityPair) -> bool:
        """
        Check if one entity has linked_resource and the other has BigQuery properties.

        Args:
            pair: Entity pair to check

        Returns:
            True if the pair contains one Dataplex and one BigQuery entity
        """
        return self._get_roles(pair) is not None

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Parse linked_resource and compare with BigQuery FQN components.

        Args:
            pair: Entity pair to compare

        Returns:
            MatchResult with high confidence if linked resource matches BigQuery FQN
        """
        roles = self._get_roles(pair)
        if not roles:
            return self._no_match(pair)

        dataplex_entity, bigquery_entity = roles

        linked_resource = self._get_property(dataplex_entity, self.resource_property)
        if not linked_resource:
            return self._no_match(pair)

        parsed = self._parse_bigquery_resource(linked_resource)
        if not parsed:
            return self._no_match(
                pair,
                details=f"Could not parse linked_resource: {linked_resource}",
            )

        parsed_project, parsed_dataset, parsed_table = parsed

        bq_project = self._get_property(bigquery_entity, self.bigquery_properties[0])
        bq_dataset = self._get_property(bigquery_entity, self.bigquery_properties[1])
        bq_table = self._get_property(bigquery_entity, self.bigquery_properties[2])

        if not all([bq_project, bq_dataset, bq_table]):
            return self._no_match(pair, details="BigQuery entity missing FQN properties")

        # Compare case-insensitively
        if (
            parsed_project.lower() == str(bq_project).lower()
            and parsed_dataset.lower() == str(bq_dataset).lower()
            and parsed_table.lower() == str(bq_table).lower()
        ):
            fqn = f"{parsed_project}.{parsed_dataset}.{parsed_table}"
            evidence = MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="linked_resource_match",
                score=self.confidence_on_match,
                details=f"Linked resource matches BigQuery FQN: {fqn}",
                raw_data={
                    "linked_resource": linked_resource,
                    "parsed": {
                        "project": parsed_project,
                        "dataset": parsed_dataset,
                        "table": parsed_table,
                    },
                    "bigquery": {
                        "project": bq_project,
                        "dataset": bq_dataset,
                        "table": bq_table,
                    },
                },
            )
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=self.confidence_on_match,
                evidence=[evidence],
                metadata={"match_reason": "linked_resource_match"},
            )

        return self._no_match(pair, details="Linked resource FQN does not match BigQuery FQN")

    def _get_roles(self, pair: EntityPair) -> Optional[Tuple[dict, dict]]:
        """
        Determine which entity is Dataplex (has linked_resource) and which is BigQuery.

        Args:
            pair: Entity pair to inspect

        Returns:
            Tuple of (dataplex_entity, bigquery_entity) or None if roles
            cannot be determined
        """
        e1_has_resource = bool(self._get_property(pair.entity1, self.resource_property))
        e2_has_resource = bool(self._get_property(pair.entity2, self.resource_property))

        if e1_has_resource and not e2_has_resource:
            return (pair.entity1, pair.entity2)
        if e2_has_resource and not e1_has_resource:
            return (pair.entity2, pair.entity1)

        return None

    def _get_property(self, entity: dict, key: str) -> Optional[str]:
        """Get a property value from entity root or properties dict."""
        props = entity.get("properties", {})
        value = props.get(key) or entity.get(key)
        return str(value) if value else None

    def _parse_bigquery_resource(self, resource: str) -> Optional[Tuple[str, str, str]]:
        """
        Parse a BigQuery resource URL into (project, dataset, table).

        Args:
            resource: BigQuery resource URL

        Returns:
            Tuple of (project, dataset, table) or None if not parseable
        """
        match = self.BIGQUERY_RESOURCE_PATTERN.search(resource)
        if match:
            return (match.group(1), match.group(2), match.group(3))
        return None

    def _no_match(
        self, pair: EntityPair, details: str = "No linked resource match"
    ) -> MatchResult:
        """Build a no-match result."""
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=[MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_linked_resource_match",
                score=0.0,
                details=details,
            )],
        )

    def get_matcher_name(self) -> str:
        """Return matcher name."""
        return "LinkedResourceMatcher"
