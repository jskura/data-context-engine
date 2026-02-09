"""
Similarity algorithms for entity comparison.

This module provides multiple algorithms for calculating similarity between entities:
- Jaccard column overlap
- Name similarity (Levenshtein, Jaro-Winkler, Token-based)
- Schema structure similarity
- Statistical similarity
- Composite similarity combining all algorithms
"""

import math
import re
from typing import Dict, List, Optional, Set

from .models import (
    ColumnOverlapConfig,
    ColumnSchema,
    EntityData,
    SimilarityResult,
    SimilarityScore,
    SimilarityWeights,
    StatisticalProfile,
)


# Default columns to ignore in comparisons
DEFAULT_IGNORE_COLUMNS = {
    "_metadata", "_ingested_at", "_loaded_at", "_row_id",
    "created_at", "updated_at", "etl_timestamp",
    "load_timestamp", "dw_insert_timestamp", "dw_update_timestamp",
}


def normalize_column_name(name: str, strip_suffixes: Optional[List[str]] = None) -> str:
    """
    Normalize a column name for comparison.

    Args:
        name: Original column name
        strip_suffixes: Optional list of suffixes to strip

    Returns:
        Normalized column name
    """
    normalized = name.lower().strip()

    if strip_suffixes:
        for suffix in strip_suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
                break

    return normalized


def jaccard_column_overlap(
    columns_a: Set[str],
    columns_b: Set[str],
    ignore_columns: Optional[Set[str]] = None,
    normalize: bool = True
) -> float:
    """
    Calculate Jaccard similarity on column names.

    Args:
        columns_a: Column names from entity A
        columns_b: Column names from entity B
        ignore_columns: Columns to exclude from comparison
        normalize: Apply column name normalization

    Returns:
        Jaccard similarity (0.0 to 1.0)

    Examples:
        >>> jaccard_column_overlap(
        ...     {"user_id", "email", "name"},
        ...     {"user_id", "email", "age"}
        ... )
        0.5  # {user_id, email} / {user_id, email, name, age}
    """
    ignore = ignore_columns or DEFAULT_IGNORE_COLUMNS

    # Filter ignored columns
    set_a = {c for c in columns_a if c.lower() not in {i.lower() for i in ignore}}
    set_b = {c for c in columns_b if c.lower() not in {i.lower() for i in ignore}}

    # Normalize if requested
    if normalize:
        set_a = {normalize_column_name(c) for c in set_a}
        set_b = {normalize_column_name(c) for c in set_b}

    if not set_a or not set_b:
        return 0.0

    intersection = set_a & set_b
    union = set_a | set_b

    return len(intersection) / len(union) if union else 0.0


def get_matching_columns(
    columns_a: Set[str],
    columns_b: Set[str],
    ignore_columns: Optional[Set[str]] = None
) -> List[str]:
    """
    Get list of matching columns between two sets.

    Args:
        columns_a: Column names from entity A
        columns_b: Column names from entity B
        ignore_columns: Columns to exclude

    Returns:
        List of matching column names
    """
    ignore = ignore_columns or DEFAULT_IGNORE_COLUMNS

    set_a = {c.lower() for c in columns_a if c.lower() not in {i.lower() for i in ignore}}
    set_b = {c.lower() for c in columns_b if c.lower() not in {i.lower() for i in ignore}}

    return sorted(set_a & set_b)


def levenshtein_distance(s1: str, s2: str) -> int:
    """
    Calculate Levenshtein edit distance between two strings.

    Args:
        s1: First string
        s2: Second string

    Returns:
        Edit distance (number of single-character edits)
    """
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)

    if len(s2) == 0:
        return len(s1)

    previous_row = range(len(s2) + 1)

    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row

    return previous_row[-1]


def levenshtein_similarity(name_a: str, name_b: str) -> float:
    """
    Calculate Levenshtein-based similarity.

    Args:
        name_a: First entity name
        name_b: Second entity name

    Returns:
        Similarity score (0.0 to 1.0)

    Examples:
        >>> levenshtein_similarity("users", "user")
        0.8  # 1 edit, max_len=5, 1 - 1/5 = 0.8
    """
    if not name_a or not name_b:
        return 0.0

    name_a = name_a.lower()
    name_b = name_b.lower()

    if name_a == name_b:
        return 1.0

    distance = levenshtein_distance(name_a, name_b)
    max_len = max(len(name_a), len(name_b))

    return 1 - (distance / max_len) if max_len > 0 else 0.0


def jaro_similarity(s1: str, s2: str) -> float:
    """
    Calculate Jaro similarity between two strings.

    Args:
        s1: First string
        s2: Second string

    Returns:
        Jaro similarity (0.0 to 1.0)
    """
    if not s1 or not s2:
        return 0.0

    if s1 == s2:
        return 1.0

    len1, len2 = len(s1), len(s2)
    match_distance = max(len1, len2) // 2 - 1
    match_distance = max(0, match_distance)

    s1_matches = [False] * len1
    s2_matches = [False] * len2

    matches = 0
    transpositions = 0

    for i in range(len1):
        start = max(0, i - match_distance)
        end = min(i + match_distance + 1, len2)

        for j in range(start, end):
            if s2_matches[j] or s1[i] != s2[j]:
                continue
            s1_matches[i] = True
            s2_matches[j] = True
            matches += 1
            break

    if matches == 0:
        return 0.0

    k = 0
    for i in range(len1):
        if not s1_matches[i]:
            continue
        while not s2_matches[k]:
            k += 1
        if s1[i] != s2[k]:
            transpositions += 1
        k += 1

    transpositions //= 2

    return (matches / len1 + matches / len2 +
            (matches - transpositions) / matches) / 3


def jaro_winkler_similarity(
    name_a: str,
    name_b: str,
    prefix_weight: float = 0.1
) -> float:
    """
    Calculate Jaro-Winkler similarity.

    Better for short strings; gives higher scores to strings that match
    from the beginning.

    Args:
        name_a: First entity name
        name_b: Second entity name
        prefix_weight: Weight for common prefix bonus (default 0.1)

    Returns:
        Similarity score (0.0 to 1.0)

    Examples:
        >>> jaro_winkler_similarity("stg_users", "stg_customers")
        # Higher score due to common "stg_" prefix
    """
    if not name_a or not name_b:
        return 0.0

    name_a = name_a.lower()
    name_b = name_b.lower()

    if name_a == name_b:
        return 1.0

    jaro = jaro_similarity(name_a, name_b)

    # Find common prefix length (max 4 chars)
    prefix_len = 0
    for i in range(min(4, len(name_a), len(name_b))):
        if name_a[i] == name_b[i]:
            prefix_len += 1
        else:
            break

    return jaro + (prefix_len * prefix_weight * (1 - jaro))


def tokenize(name: str) -> List[str]:
    """
    Split name into tokens.

    Handles underscores, camelCase, and numbers.

    Args:
        name: Entity name

    Returns:
        List of tokens
    """
    # Split on underscores and spaces
    parts = re.split(r'[_\s]+', name)

    tokens = []
    for part in parts:
        # Split camelCase
        camel_parts = re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\W|$)|\d+', part)
        if camel_parts:
            tokens.extend([t.lower() for t in camel_parts if t])
        elif part:
            tokens.append(part.lower())

    return tokens


def token_similarity(name_a: str, name_b: str) -> float:
    """
    Token-based similarity using set operations.

    Handles word reordering and common abbreviations.

    Args:
        name_a: First entity name
        name_b: Second entity name

    Returns:
        Similarity score (0.0 to 1.0)

    Examples:
        >>> token_similarity("user_order_details", "order_user_details")
        1.0  # Same tokens, different order
    """
    if not name_a or not name_b:
        return 0.0

    tokens_a = set(tokenize(name_a))
    tokens_b = set(tokenize(name_b))

    if not tokens_a or not tokens_b:
        return 0.0

    # Exact match tokens
    exact_matches = tokens_a & tokens_b

    # Fuzzy match remaining tokens
    remaining_a = tokens_a - exact_matches
    remaining_b = tokens_b - exact_matches

    fuzzy_matches = 0
    for token_a in remaining_a:
        for token_b in remaining_b:
            if levenshtein_similarity(token_a, token_b) >= 0.8:
                fuzzy_matches += 0.5  # Partial credit for fuzzy matches
                break

    total_matches = len(exact_matches) + fuzzy_matches
    total_tokens = len(tokens_a | tokens_b)

    return total_matches / total_tokens if total_tokens > 0 else 0.0


def name_similarity(
    name_a: str,
    name_b: str,
    algorithm: str = "ensemble",
    weights: Optional[Dict[str, float]] = None
) -> float:
    """
    Calculate name similarity using specified algorithm.

    Args:
        name_a: First entity name
        name_b: Second entity name
        algorithm: "levenshtein", "jaro_winkler", "token", or "ensemble"
        weights: Custom weights for ensemble (default: levenshtein=0.3, jaro_winkler=0.4, token=0.3)

    Returns:
        Similarity score (0.0 to 1.0)
    """
    if not name_a or not name_b:
        return 0.0

    if algorithm == "levenshtein":
        return levenshtein_similarity(name_a, name_b)
    elif algorithm == "jaro_winkler":
        return jaro_winkler_similarity(name_a, name_b)
    elif algorithm == "token":
        return token_similarity(name_a, name_b)
    elif algorithm == "ensemble":
        weights = weights or {
            "levenshtein": 0.3,
            "jaro_winkler": 0.4,
            "token": 0.3
        }

        scores = {
            "levenshtein": levenshtein_similarity(name_a, name_b),
            "jaro_winkler": jaro_winkler_similarity(name_a, name_b),
            "token": token_similarity(name_a, name_b)
        }

        return sum(scores[k] * weights[k] for k in weights)
    else:
        raise ValueError(f"Unknown algorithm: {algorithm}")


def normalize_type(data_type: str) -> str:
    """
    Normalize data types across different systems.

    Args:
        data_type: Original data type string

    Returns:
        Normalized type category
    """
    if not data_type:
        return "UNKNOWN"

    type_mapping = {
        # String types
        "STRING": "STRING", "VARCHAR": "STRING", "TEXT": "STRING",
        "CHAR": "STRING", "NVARCHAR": "STRING", "NCHAR": "STRING",
        "CHARACTER": "STRING", "VARYING": "STRING",
        # Integer types
        "INTEGER": "INTEGER", "INT64": "INTEGER", "BIGINT": "INTEGER",
        "INT": "INTEGER", "SMALLINT": "INTEGER", "TINYINT": "INTEGER",
        "INT32": "INTEGER", "INT16": "INTEGER",
        # Float types
        "FLOAT": "FLOAT", "FLOAT64": "FLOAT", "DOUBLE": "FLOAT",
        "DECIMAL": "FLOAT", "NUMERIC": "FLOAT", "REAL": "FLOAT",
        "NUMBER": "FLOAT", "BIGNUMERIC": "FLOAT",
        # Date/time types
        "DATE": "DATE", "DATETIME": "DATETIME", "TIMESTAMP": "TIMESTAMP",
        "TIME": "TIME", "DATETIME2": "DATETIME",
        # Boolean
        "BOOLEAN": "BOOLEAN", "BOOL": "BOOLEAN", "BIT": "BOOLEAN",
        # Binary
        "BYTES": "BYTES", "BLOB": "BYTES", "BINARY": "BYTES",
        "VARBINARY": "BYTES",
        # Structured
        "ARRAY": "ARRAY", "STRUCT": "STRUCT", "RECORD": "STRUCT",
        "JSON": "JSON", "MAP": "MAP",
        # Geography
        "GEOGRAPHY": "GEOGRAPHY", "GEOMETRY": "GEOGRAPHY",
    }

    upper_type = data_type.upper().strip()

    # Handle parameterized types like VARCHAR(255), DECIMAL(10,2)
    base_type = re.sub(r'\(.*\)', '', upper_type).strip()

    return type_mapping.get(base_type, upper_type)


def type_distribution_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """
    Compare column type distributions using cosine similarity.

    Args:
        schema_a: Schema of entity A
        schema_b: Schema of entity B

    Returns:
        Type distribution similarity (0.0 to 1.0)
    """
    if not schema_a or not schema_b:
        return 0.0

    def type_distribution(schema: List[ColumnSchema]) -> Dict[str, float]:
        types = [normalize_type(c.data_type) for c in schema]
        total = len(types)
        if total == 0:
            return {}
        return {t: types.count(t) / total for t in set(types)}

    dist_a = type_distribution(schema_a)
    dist_b = type_distribution(schema_b)

    if not dist_a or not dist_b:
        return 0.0

    all_types = set(dist_a.keys()) | set(dist_b.keys())

    # Cosine similarity of distributions
    dot_product = sum(dist_a.get(t, 0) * dist_b.get(t, 0) for t in all_types)
    norm_a = sum(v ** 2 for v in dist_a.values()) ** 0.5
    norm_b = sum(v ** 2 for v in dist_b.values()) ** 0.5

    return dot_product / (norm_a * norm_b) if norm_a * norm_b > 0 else 0.0


def nullable_pattern_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """
    Compare nullable patterns between schemas.

    Args:
        schema_a: Schema of entity A
        schema_b: Schema of entity B

    Returns:
        Nullable pattern similarity (0.0 to 1.0)
    """
    if not schema_a or not schema_b:
        return 0.0

    nullable_ratio_a = sum(1 for c in schema_a if c.nullable) / len(schema_a)
    nullable_ratio_b = sum(1 for c in schema_b if c.nullable) / len(schema_b)

    return 1 - abs(nullable_ratio_a - nullable_ratio_b)


def key_pattern_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """
    Compare primary/foreign key patterns.

    Args:
        schema_a: Schema of entity A
        schema_b: Schema of entity B

    Returns:
        Key pattern similarity (0.0 to 1.0)
    """
    if not schema_a or not schema_b:
        return 0.5  # Neutral if no data

    pk_count_a = sum(1 for c in schema_a if c.is_primary_key)
    pk_count_b = sum(1 for c in schema_b if c.is_primary_key)
    fk_count_a = sum(1 for c in schema_a if c.is_foreign_key)
    fk_count_b = sum(1 for c in schema_b if c.is_foreign_key)

    # Compare key presence
    pk_sim = 1.0 if (pk_count_a > 0) == (pk_count_b > 0) else 0.5
    fk_sim = 1 - abs(fk_count_a - fk_count_b) / max(fk_count_a + fk_count_b, 1)

    return (pk_sim + fk_sim) / 2


def schema_structure_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """
    Calculate structural similarity based on schema patterns.

    Considers:
    - Column type distribution
    - Nullable patterns
    - Primary/foreign key positions
    - Column count similarity

    Args:
        schema_a: Schema of entity A
        schema_b: Schema of entity B

    Returns:
        Structural similarity (0.0 to 1.0)
    """
    if not schema_a or not schema_b:
        return 0.0

    # Component scores
    type_sim = type_distribution_similarity(schema_a, schema_b)
    nullable_sim = nullable_pattern_similarity(schema_a, schema_b)
    key_sim = key_pattern_similarity(schema_a, schema_b)

    # Size similarity
    size_ratio = min(len(schema_a), len(schema_b)) / max(len(schema_a), len(schema_b))

    # Weighted combination
    return (
        0.4 * type_sim +
        0.2 * nullable_sim +
        0.2 * key_sim +
        0.2 * size_ratio
    )


def statistical_similarity(
    profile_a: Optional[StatisticalProfile],
    profile_b: Optional[StatisticalProfile]
) -> float:
    """
    Calculate similarity based on statistical profiles.

    Uses log-scale for row counts and sizes to handle large differences.

    Args:
        profile_a: Statistical profile of entity A
        profile_b: Statistical profile of entity B

    Returns:
        Statistical similarity (0.0 to 1.0)
    """
    if not profile_a or not profile_b:
        return 0.5  # Neutral when no statistical data available

    scores = []

    # Row count similarity (log scale)
    if profile_a.row_count and profile_b.row_count:
        log_a = math.log10(max(profile_a.row_count, 1))
        log_b = math.log10(max(profile_b.row_count, 1))
        max_log = max(log_a, log_b, 1)
        row_sim = 1 - abs(log_a - log_b) / max_log
        scores.append(max(0, row_sim))

    # Size similarity (log scale)
    if profile_a.size_bytes and profile_b.size_bytes:
        log_a = math.log10(max(profile_a.size_bytes, 1))
        log_b = math.log10(max(profile_b.size_bytes, 1))
        max_log = max(log_a, log_b, 1)
        size_sim = 1 - abs(log_a - log_b) / max_log
        scores.append(max(0, size_sim))

    # Null percentage similarity
    if profile_a.null_percentage and profile_b.null_percentage:
        common_cols = set(profile_a.null_percentage.keys()) & set(profile_b.null_percentage.keys())
        if common_cols:
            null_diffs = [
                abs(profile_a.null_percentage[c] - profile_b.null_percentage[c])
                for c in common_cols
            ]
            null_sim = 1 - sum(null_diffs) / len(null_diffs)
            scores.append(max(0, null_sim))

    if not scores:
        return 0.5  # Neutral when no statistical data available

    return sum(scores) / len(scores)


def lineage_overlap_similarity(a: Set[str], b: Set[str]) -> float:
    """
    Calculate Jaccard similarity on lineage neighbors (upstream + downstream).

    Args:
        a: Lineage neighbor entity IDs for entity A
        b: Lineage neighbor entity IDs for entity B

    Returns:
        Jaccard similarity (0.0 to 1.0)
    """
    if not a and not b:
        return 0.0
    intersection = a & b
    union = a | b
    return len(intersection) / len(union) if union else 0.0


def neighbor_overlap_similarity(a: Set[str], b: Set[str]) -> float:
    """
    Calculate Jaccard similarity on 1-hop graph neighbors (excluding HAS_COLUMN).

    Args:
        a: Graph neighbor entity IDs for entity A
        b: Graph neighbor entity IDs for entity B

    Returns:
        Jaccard similarity (0.0 to 1.0)
    """
    if not a and not b:
        return 0.0
    intersection = a & b
    union = a | b
    return len(intersection) / len(union) if union else 0.0


def tag_overlap_similarity(a: Set[str], b: Set[str]) -> float:
    """
    Calculate Jaccard similarity on tag categories.

    Args:
        a: Tag categories for entity A
        b: Tag categories for entity B

    Returns:
        Jaccard similarity (0.0 to 1.0)
    """
    if not a and not b:
        return 0.0
    intersection = a & b
    union = a | b
    return len(intersection) / len(union) if union else 0.0


def composite_similarity(
    entity_a: EntityData,
    entity_b: EntityData,
    weights: Optional[SimilarityWeights] = None
) -> SimilarityScore:
    """
    Calculate composite similarity using all algorithms.

    Args:
        entity_a: Data for entity A
        entity_b: Data for entity B
        weights: Component weights (default: column_overlap=0.4, name=0.2, structure=0.25, stats=0.15)

    Returns:
        SimilarityScore with overall and component scores
    """
    weights = weights or SimilarityWeights()

    # Calculate each component
    column_overlap_score = jaccard_column_overlap(
        entity_a.column_names,
        entity_b.column_names
    )

    name_similarity_score = name_similarity(
        entity_a.name,
        entity_b.name
    )

    schema_structure_score = schema_structure_similarity(
        entity_a.schema,
        entity_b.schema
    )

    statistical_score = statistical_similarity(
        entity_a.stats,
        entity_b.stats
    )

    # Graph-aware signals
    lineage_score = lineage_overlap_similarity(
        entity_a.lineage_neighbors,
        entity_b.lineage_neighbors
    )

    neighbor_score = neighbor_overlap_similarity(
        entity_a.graph_neighbors,
        entity_b.graph_neighbors
    )

    tag_score = tag_overlap_similarity(
        entity_a.tag_categories,
        entity_b.tag_categories
    )

    # Get matching columns
    matching_cols = get_matching_columns(
        entity_a.column_names,
        entity_b.column_names
    )

    # Weighted sum
    overall_score = (
        weights.column_overlap * column_overlap_score +
        weights.name_similarity * name_similarity_score +
        weights.schema_structure * schema_structure_score +
        weights.statistical * statistical_score +
        weights.lineage_overlap * lineage_score +
        weights.neighbor_similarity * neighbor_score +
        weights.tag_overlap * tag_score
    )

    return SimilarityScore(
        entity_a_id=entity_a.entity_id,
        entity_b_id=entity_b.entity_id,
        overall_score=overall_score,
        column_overlap=column_overlap_score,
        name_similarity=name_similarity_score,
        schema_structure=schema_structure_score,
        statistical=statistical_score,
        lineage_overlap=lineage_score,
        neighbor_similarity=neighbor_score,
        tag_overlap=tag_score,
        matching_columns=matching_cols
    )
