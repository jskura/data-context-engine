"""
Ontology Glossary Adapter for SQL Assistant.

This adapter bridges the Ontology Editor API to the SQL Assistant's expected
interpretation format. It transforms OntologyTerm data into SQL-ready interpretations.
"""

from dataclasses import dataclass
from typing import List, Optional, Dict, Any


@dataclass
class TermInterpretation:
    """An interpretation of a business term with SQL mapping."""

    id: str
    label: str
    description: str
    table: Optional[str]
    column: Optional[str]
    sql_expression: Optional[str]
    confidence: float
    preferred_by_roles: List[str]


# Default role preferences (can be overridden via config)
ROLE_PREFERENCES: Dict[str, Dict[str, str]] = {
    "SALES": {
        "revenue": "gross_revenue",
        "customer": "active_customer",
        "profit": "gross_profit",
        "sales": "total_sales",
    },
    "FINANCE": {
        "revenue": "net_revenue",
        "customer": "paying_customer",
        "profit": "net_profit",
        "sales": "recognized_revenue",
    },
    "MARKETING": {
        "revenue": "attributed_revenue",
        "customer": "acquired_customer",
        "profit": "campaign_roi",
        "sales": "marketing_sourced_revenue",
    },
    "OPERATIONS": {
        "revenue": "fulfilled_revenue",
        "customer": "serviced_customer",
        "sales": "shipped_orders_revenue",
    },
    "PRODUCT": {
        "revenue": "product_revenue",
        "customer": "active_user",
        "sales": "product_sales",
    },
    "ENGINEERING": {
        "customer": "user",
        "revenue": "transaction_value",
    },
    "EXECUTIVE": {
        "revenue": "total_revenue",
        "customer": "total_customers",
        "profit": "operating_profit",
        "sales": "company_wide_sales",
    },
    "ANALYST": {
        "revenue": "gross_revenue",
        "customer": "unique_customer",
        "profit": "gross_profit",
    },
}


class OntologyGlossaryAdapter:
    """
    Adapter that transforms Ontology Editor data into SQL Assistant format.

    The Ontology Editor provides:
    - OntologyTerm: id, display_name, description, glossary_id, category_id
    - DEFINES relationships: term -> physical column/table
    - SYNONYM_OF relationships: term -> related terms

    SQL Assistant needs:
    - Interpretations with: table, column, sql_expression, preferred_by_roles

    This adapter bridges the gap by:
    1. Querying OntologyTerm from Ontology API
    2. Following DEFINES relationships to get physical mappings
    3. Inferring SQL expressions from column metadata
    4. Looking up role preferences from configuration
    """

    def __init__(
        self,
        ontology_client=None,
        graph_client=None,
        role_preferences: Optional[Dict[str, Dict[str, str]]] = None,
        logger=None,
    ):
        """
        Initialize the adapter.

        Args:
            ontology_client: Client for /api/v1/ontology/* endpoints
            graph_client: Client for graph queries (DEFINES relationships)
            role_preferences: Optional override for role preferences config
            logger: Optional logger instance
        """
        self._ontology_client = ontology_client
        self._graph_client = graph_client
        self._role_preferences = role_preferences or ROLE_PREFERENCES
        self._logger = logger

    async def get_term_interpretations(self, term: str) -> List[TermInterpretation]:
        """
        Get all interpretations for a business term.

        Steps:
        1. Search Ontology API for matching terms
        2. For each term, get DEFINES relationships
        3. Build interpretation with table/column from DEFINES target
        4. Infer SQL expression from column type
        5. Add role preferences from config

        Args:
            term: The business term to find interpretations for

        Returns:
            List of possible interpretations with SQL mappings
        """
        interpretations = []

        # Step 1: Search for matching terms in Ontology API
        matching_terms = await self._search_terms(term)

        for ont_term in matching_terms:
            # Step 2: Get DEFINES relationships (term -> physical asset)
            definitions = await self._get_term_definitions(ont_term["id"])

            if definitions:
                # Create interpretation for each definition
                for defn in definitions:
                    interp = await self._build_interpretation(ont_term, defn)
                    interpretations.append(interp)
            else:
                # Term exists but no physical mapping - still include it
                interpretations.append(TermInterpretation(
                    id=ont_term["id"],
                    label=ont_term.get("display_name", ont_term.get("name", term)),
                    description=ont_term.get("description", ""),
                    table=None,
                    column=None,
                    sql_expression=None,
                    confidence=0.5,  # Lower confidence without mapping
                    preferred_by_roles=self._get_role_prefs_for_term(ont_term["id"]),
                ))

        # If no terms found via ontology, create basic interpretations
        if not interpretations:
            interpretations = self._create_fallback_interpretations(term)

        return interpretations

    async def _search_terms(self, term: str) -> List[Dict[str, Any]]:
        """Search Ontology API for terms matching the search string."""
        if not self._ontology_client:
            return []

        try:
            response = await self._ontology_client.search_terms(
                name_contains=term,
                limit=20,
            )
            return response.get("items", [])
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to search ontology terms: {e}")
            return []

    async def _get_term_definitions(self, term_id: str) -> List[Dict[str, Any]]:
        """Get DEFINES relationships for a term (what physical assets it maps to)."""
        if not self._graph_client:
            return []

        query = """
        MATCH (term:Entity {canonical_id: $term_id})-[:DEFINES]->(asset:Entity)
        WHERE asset.entity_type IN ['column', 'table']
        OPTIONAL MATCH (asset)<-[:HAS_COLUMN]-(parent:Entity)
        RETURN asset.canonical_id AS asset_id,
               asset.name AS asset_name,
               asset.entity_type AS asset_type,
               asset.properties AS properties,
               parent.name AS parent_table
        """
        try:
            results = await self._graph_client.execute_query(
                query, {"term_id": term_id}
            )
            return results
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to get term definitions: {e}")
            return []

    async def _build_interpretation(
        self,
        ont_term: Dict[str, Any],
        definition: Dict[str, Any],
    ) -> TermInterpretation:
        """Build an interpretation from term and its definition."""
        asset_type = definition.get("asset_type", "column")
        props = definition.get("properties", {}) or {}

        # Determine table and column
        if asset_type == "column":
            table = definition.get("parent_table")
            column = definition.get("asset_name")
        else:
            table = definition.get("asset_name")
            column = None

        # Infer SQL expression from column data type
        sql_expression = self._infer_sql_expression(
            column_name=column,
            data_type=props.get("data_type"),
            term_name=ont_term.get("display_name", ont_term.get("name", "")),
        )

        # Create unique ID combining term and asset
        interp_id = f"{ont_term['id']}:{definition.get('asset_id', 'unknown')}"

        return TermInterpretation(
            id=interp_id,
            label=ont_term.get("display_name", ont_term.get("name", "")),
            description=ont_term.get("description", ""),
            table=table,
            column=column,
            sql_expression=sql_expression,
            confidence=0.8,
            preferred_by_roles=self._get_role_prefs_for_term(ont_term["id"]),
        )

    def _infer_sql_expression(
        self,
        column_name: Optional[str],
        data_type: Optional[str],
        term_name: str,
    ) -> Optional[str]:
        """
        Infer SQL expression based on column type and term semantics.

        Rules:
        - Numeric columns with metric-like names -> SUM(column)
        - Count-related terms -> COUNT(DISTINCT column)
        - String columns -> column (no aggregation)
        - Date columns -> column or DATE_TRUNC
        """
        if not column_name:
            return None

        term_lower = term_name.lower()

        # Check for explicit metric patterns
        if any(
            word in term_lower
            for word in ["revenue", "sales", "amount", "total", "sum", "value"]
        ):
            return f"SUM({column_name})"

        if any(
            word in term_lower
            for word in ["count", "number of", "quantity", "total customers"]
        ):
            return f"COUNT(DISTINCT {column_name})"

        if any(word in term_lower for word in ["average", "avg", "mean"]):
            return f"AVG({column_name})"

        if any(word in term_lower for word in ["max", "maximum", "highest"]):
            return f"MAX({column_name})"

        if any(word in term_lower for word in ["min", "minimum", "lowest"]):
            return f"MIN({column_name})"

        # Check data type for aggregation hints
        if data_type:
            data_type_upper = data_type.upper()
            if any(
                t in data_type_upper
                for t in ["INT", "FLOAT", "DECIMAL", "NUMERIC", "DOUBLE"]
            ):
                # Numeric type, might be a metric
                if any(
                    word in column_name.lower()
                    for word in ["amount", "value", "total", "price", "cost"]
                ):
                    return f"SUM({column_name})"

        # Default: just return column name
        return column_name

    def _get_role_prefs_for_term(self, term_id: str) -> List[str]:
        """Get list of roles that prefer this term interpretation."""
        roles = []
        # Extract base term name from ID
        term_key = term_id.lower().split(":")[-1] if ":" in term_id else term_id.lower()

        for role, prefs in self._role_preferences.items():
            if term_key in prefs.values():
                roles.append(role)

        return roles

    def _create_fallback_interpretations(self, term: str) -> List[TermInterpretation]:
        """Create fallback interpretations when ontology lookup fails."""
        interpretations = []
        term_lower = term.lower()

        # Create common interpretations for well-known business terms
        if term_lower == "revenue":
            interpretations.extend([
                TermInterpretation(
                    id="gross_revenue",
                    label="Gross Revenue",
                    description="Total revenue before any deductions",
                    table="orders",
                    column="revenue",
                    sql_expression="SUM(revenue)",
                    confidence=0.7,
                    preferred_by_roles=["SALES", "MARKETING"],
                ),
                TermInterpretation(
                    id="net_revenue",
                    label="Net Revenue",
                    description="Revenue after refunds and discounts",
                    table="orders",
                    column="net_revenue",
                    sql_expression="SUM(revenue - refunds - discounts)",
                    confidence=0.7,
                    preferred_by_roles=["FINANCE"],
                ),
            ])
        elif term_lower == "customer":
            interpretations.extend([
                TermInterpretation(
                    id="active_customer",
                    label="Active Customer",
                    description="Customer with recent activity",
                    table="customers",
                    column="customer_id",
                    sql_expression="customer_id",
                    confidence=0.7,
                    preferred_by_roles=["SALES", "MARKETING"],
                ),
                TermInterpretation(
                    id="paying_customer",
                    label="Paying Customer",
                    description="Customer with completed payment",
                    table="customers",
                    column="customer_id",
                    sql_expression="customer_id",
                    confidence=0.7,
                    preferred_by_roles=["FINANCE"],
                ),
            ])
        elif term_lower == "profit":
            interpretations.extend([
                TermInterpretation(
                    id="gross_profit",
                    label="Gross Profit",
                    description="Revenue minus cost of goods sold",
                    table="orders",
                    column="profit",
                    sql_expression="SUM(revenue - cogs)",
                    confidence=0.7,
                    preferred_by_roles=["SALES"],
                ),
                TermInterpretation(
                    id="net_profit",
                    label="Net Profit",
                    description="Profit after all expenses",
                    table="orders",
                    column="net_profit",
                    sql_expression="SUM(revenue - cogs - expenses)",
                    confidence=0.7,
                    preferred_by_roles=["FINANCE", "EXECUTIVE"],
                ),
            ])

        return interpretations

    def get_role_preference(self, term: str, role: str) -> Optional[str]:
        """Get the preferred interpretation ID for a term and role."""
        role_prefs = self._role_preferences.get(role, {})
        return role_prefs.get(term.lower())
