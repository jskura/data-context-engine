"""Column pattern tagger for automatic tag detection from column names."""

import re
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..storage.neo4j_adapter import Neo4jAdapter
from .models import TagAssignment, TagCategory


class ColumnPatternTagger:
    """
    Scans column entities in the knowledge graph and assigns classification
    tags based on column name pattern matching.

    Usage:
        tagger = ColumnPatternTagger(storage)
        tags = tagger.scan_and_tag()
        # Feed into PropagationEngine.ingest_tags(tags)
    """

    # Pattern registry: TagCategory -> list of (regex_pattern, infotype_name, confidence)
    # Patterns use (?:^|_) and (?:_|$) as word boundaries since column names
    # use underscores as separators (standard \b treats _ as a word character).
    PATTERNS: Dict[TagCategory, List[Tuple[str, str, float]]] = {
        TagCategory.PII: [
            (r"(?:^|_)(email|e_mail|email_address)(?:_|$)", "EMAIL_ADDRESS", 0.95),
            (r"(?:^|_)(phone|phone_number|mobile|telephone)(?:_|$)", "PHONE_NUMBER", 0.90),
            (r"(?:^|_)(ssn|social_security|national_id)(?:_|$)", "SOCIAL_SECURITY", 0.95),
            (r"(?:^|_)(address|street_address|mailing_address)(?:_|$)", "STREET_ADDRESS", 0.85),
            (r"(?:^|_)(first_name|last_name|full_name|person_name)(?:_|$)", "PERSON_NAME", 0.85),
            (r"(?:^|_)(user_id|customer_id|employee_id|member_id)(?:_|$)", "IDENTIFIER", 0.75),
            (r"(?:^|_)(ip_address|ip_addr)(?:_|$)", "IP_ADDRESS", 0.90),
            (r"(?:^|_)(dob|date_of_birth|birth_date|birthdate)(?:_|$)", "DATE_OF_BIRTH", 0.90),
            (r"(?:^|_)(passport|drivers_license|license_number)(?:_|$)", "GOVERNMENT_ID", 0.90),
        ],
        TagCategory.FINANCIAL: [
            (r"(?:^|_)(revenue|total_revenue|gross_revenue|net_revenue)(?:_|$)", "REVENUE", 0.90),
            (r"(?:^|_)(price|unit_price|list_price|sale_price)(?:_|$)", "PRICE", 0.85),
            (r"(?:^|_)(cost|unit_cost|total_cost)(?:_|$)", "COST", 0.85),
            (r"(?:^|_)(amount|payment_amount|transaction_amount|balance)(?:_|$)", "FINANCIAL_AMOUNT", 0.85),
            (r"(?:^|_)(salary|wage|compensation|bonus)(?:_|$)", "COMPENSATION", 0.90),
            (r"(?:^|_)(budget|forecast|estimate)(?:_|$)", "BUDGET", 0.80),
            (r"(?:^|_)(profit|margin|gross_margin|net_margin)(?:_|$)", "PROFIT_MARGIN", 0.85),
            (r"(?:^|_)(invoice|billing|charge)(?:_|$)", "BILLING", 0.80),
            (r"(?:^|_)(arr|mrr|acv|ltv|cac)(?:_|$)", "SAAS_METRIC", 0.85),
        ],
        TagCategory.COMPLIANCE: [
            (r"(?:^|_)(gdpr|consent|opt_in|opt_out)(?:_|$)", "GDPR_RELATED", 0.85),
            (r"(?:^|_)(hipaa|medical|health|diagnosis)(?:_|$)", "HIPAA_RELATED", 0.80),
            (r"(?:^|_)(sox|audit_trail|internal_control)(?:_|$)", "SOX_RELATED", 0.80),
            (r"(?:^|_)(retention|expiry|purge_date|delete_after)(?:_|$)", "RETENTION_POLICY", 0.75),
        ],
        TagCategory.SENSITIVITY: [
            (r"(?:^|_)(password|passwd|pwd|secret)(?:_|$)", "CREDENTIAL", 0.95),
            (r"(?:^|_)(token|api_key|access_key|auth_token)(?:_|$)", "API_TOKEN", 0.90),
            (r"(?:^|_)(credit_card|card_number|cvv|expiration)(?:_|$)", "CREDIT_CARD", 0.95),
            (r"(?:^|_)(bank_account|routing_number|iban|swift)(?:_|$)", "BANK_ACCOUNT", 0.90),
        ],
        TagCategory.DOMAIN: [
            (r"(?:^|_)(customer|client|account_name)(?:_|$)", "CUSTOMER_DOMAIN", 0.70),
            (r"(?:^|_)(product|sku|item|catalog)(?:_|$)", "PRODUCT_DOMAIN", 0.70),
            (r"(?:^|_)(order|purchase|transaction)(?:_|$)", "ORDER_DOMAIN", 0.70),
            (r"(?:^|_)(campaign|channel|utm|marketing)(?:_|$)", "MARKETING_DOMAIN", 0.70),
        ],
    }

    # Pre-compile all patterns
    _compiled: Dict[TagCategory, List[Tuple[re.Pattern, str, float]]] = {}

    def __init__(self, storage: Neo4jAdapter) -> None:
        self._storage = storage
        if not ColumnPatternTagger._compiled:
            for category, patterns in self.PATTERNS.items():
                ColumnPatternTagger._compiled[category] = [
                    (re.compile(pattern, re.IGNORECASE), infotype, confidence)
                    for pattern, infotype, confidence in patterns
                ]

    def scan_and_tag(self) -> List[TagAssignment]:
        """
        Main entry point. Scans all column entities and returns tag assignments.

        Returns:
            List of TagAssignment objects ready for PropagationEngine.ingest_tags()
        """
        columns = self._get_column_entities()
        assignments: List[TagAssignment] = []

        for col in columns:
            col_name = col.get("name", "")
            entity_id = col.get("id", "")

            if not col_name or not entity_id:
                continue

            matches = self._match_patterns(col_name)
            for category, infotype, confidence in matches:
                assignments.append(
                    self._create_tag_assignment(entity_id, category, infotype, confidence)
                )

        return assignments

    def _get_column_entities(self) -> List[Dict[str, Any]]:
        """Query Neo4j for all column entities that don't already have tags."""
        query = """
            MATCH (c:Entity)
            WHERE c.type = 'column'
              AND NOT (c)-[:HAS_TAG]->()
            RETURN c.canonical_id AS id, c.name AS name, c.description AS description
        """
        return self._storage.query(query, {})

    def _match_patterns(self, column_name: str) -> List[Tuple[TagCategory, str, float]]:
        """
        Match column name against all patterns.

        Args:
            column_name: The column name to check (will be lowercased)

        Returns:
            List of (category, infotype, confidence) tuples for all matches.
        """
        matches: List[Tuple[TagCategory, str, float]] = []
        name_lower = column_name.lower()

        for category, compiled_patterns in self._compiled.items():
            for pattern, infotype, confidence in compiled_patterns:
                if pattern.search(name_lower):
                    matches.append((category, infotype, confidence))

        return matches

    def _create_tag_assignment(
        self,
        entity_id: str,
        category: TagCategory,
        infotype: str,
        confidence: float,
    ) -> TagAssignment:
        """Create a TagAssignment with proper ID format."""
        return TagAssignment(
            id=f"tag:{entity_id}:{category.value}:{infotype}",
            entity_id=entity_id,
            infotype=infotype,
            category=category,
            confidence=confidence,
            source="column_pattern_tagger",
            is_propagated=False,
        )
