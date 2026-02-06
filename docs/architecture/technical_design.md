# Context Curator Platform - Technical Design Specification

## Executive Summary

This document provides detailed technical specifications addressing the core algorithmic and architectural challenges identified in the platform design. It focuses on concrete implementations rather than abstract concepts.

---

## 1. Graph Traversal Architecture

### 1.1 Traversal Algorithm Specification

```python
# Core traversal algorithm with performance bounds
class ContextTraversal:
    """
    Bounded-depth graph traversal with early termination and relevance scoring.
    """

    def traverse_with_bounds(self, start_nodes, max_depth=3, max_paths=1000,
                            time_budget_ms=200, min_relevance=0.3):
        """
        Performance-bounded traversal with multiple optimization strategies.

        Args:
            start_nodes: Initial nodes from entity recognition
            max_depth: Maximum hops from start (hard limit: 3)
            max_paths: Maximum paths to explore (default: 1000)
            time_budget_ms: Time budget in milliseconds (default: 200ms)
            min_relevance: Minimum relevance score to continue traversal

        Returns:
            Context subgraph with relevance scores
        """

        # Priority queue ordered by relevance score
        # Structure: (relevance_score, depth, node, path)
        queue = PriorityQueue()
        visited = set()
        context_graph = Graph()
        start_time = time.now()

        # Initialize with start nodes
        for node in start_nodes:
            queue.put((-1.0, 0, node, [node]))  # -1.0 for max heap

        paths_explored = 0

        while not queue.empty() and paths_explored < max_paths:
            # Check time budget
            if (time.now() - start_time) > time_budget_ms:
                break

            relevance, depth, current_node, path = queue.get()
            relevance = -relevance  # Convert back from max heap

            # Skip if already visited or relevance too low
            if current_node in visited or relevance < min_relevance:
                continue

            visited.add(current_node)
            context_graph.add_node(current_node, relevance=relevance)

            # Early termination at max depth
            if depth >= max_depth:
                continue

            # Explore edges with relationship-aware scoring
            for edge in self.get_edges(current_node):
                next_node = edge.target
                edge_weight = self.get_edge_weight(edge.type)
                next_relevance = relevance * edge_weight * self.decay_factor(depth)

                # Prune low relevance paths early
                if next_relevance >= min_relevance:
                    new_path = path + [next_node]
                    queue.put((-next_relevance, depth + 1, next_node, new_path))
                    context_graph.add_edge(current_node, next_node, edge)

            paths_explored += 1

        return context_graph

    def get_edge_weight(self, edge_type):
        """
        Relationship-specific weights based on empirical testing.
        """
        weights = {
            'EXACT_COPY': 0.95,
            'TRANSFORMED': 0.85,
            'AGGREGATED': 0.80,
            'JOINED': 0.75,
            'FILTERED': 0.70,
            'DERIVED_THROUGH': 0.60,
            'QUERIED_TOGETHER': 0.65,
            'IMPLEMENTS': 0.90,
            'DOCUMENTS': 0.50,
            'OWNED_BY': 0.30
        }
        return weights.get(edge_type, 0.40)

    def decay_factor(self, depth):
        """
        Exponential decay to prefer closer nodes.
        """
        return 0.7 ** depth
```

### 1.2 Graph Partitioning Strategy

```yaml
Hierarchical Graph Structure:

  Level 1 - Domain Graphs:
    - Sales (50K nodes, 200K edges)
    - Marketing (30K nodes, 150K edges)
    - Finance (40K nodes, 180K edges)
    - Operations (60K nodes, 250K edges)

  Level 2 - Cross-Domain Index:
    - Sparse graph connecting domains
    - Only high-value relationships
    - ~10K nodes, 20K edges

  Level 3 - Hot Cache:
    - Frequently accessed subgraphs
    - Last 1000 queries' context
    - Pre-computed common paths
    - ~5K nodes, 50K edges

Partitioning Rules:
  - Tables belong to primary domain based on owner
  - Cross-domain edges indexed separately
  - Hot cache refreshed hourly
  - Domain graphs can be queried in parallel
```

### 1.3 Caching Architecture

```python
class ContextCache:
    """
    Multi-level caching for context generation performance.
    """

    def __init__(self):
        # L1: Query fingerprint → full context (TTL: 1 hour)
        self.l1_query_cache = LRUCache(max_size=10000)

        # L2: Entity set → subgraph (TTL: 6 hours)
        self.l2_entity_cache = LRUCache(max_size=5000)

        # L3: Common paths between popular nodes (TTL: 24 hours)
        self.l3_path_cache = PathCache(max_paths=50000)

        # L4: Materialized views for common patterns (TTL: 1 week)
        self.l4_pattern_cache = PatternCache()

    def get_context(self, query):
        # Try L1: Exact query match
        fingerprint = self.compute_fingerprint(query)
        if context := self.l1_query_cache.get(fingerprint):
            return context

        # Try L2: Entity match
        entities = self.extract_entities(query)
        if subgraph := self.l2_entity_cache.get(entities):
            context = self.build_context_from_subgraph(subgraph, query)
            self.l1_query_cache.put(fingerprint, context)
            return context

        # Try L3: Path assembly
        if paths := self.l3_path_cache.get_paths(entities):
            subgraph = self.assemble_subgraph(paths)
            context = self.build_context_from_subgraph(subgraph, query)
            self.l1_query_cache.put(fingerprint, context)
            self.l2_entity_cache.put(entities, subgraph)
            return context

        # L4: Check materialized patterns
        if pattern := self.l4_pattern_cache.match(query):
            return self.apply_pattern(pattern, entities)

        # Cache miss: Generate from scratch
        return None
```

---

## 2. Parser Architecture

### 2.1 Layered Parser Design

```python
class ParserPipeline:
    """
    Fault-tolerant parsing pipeline with fallback strategies.
    """

    def __init__(self):
        # Primary parsers (high confidence)
        self.primary_parsers = {
            'sql': SQLGlotParser(),      # Uses sqlglot library
            'dbt': DBTParser(),          # Custom YAML + Jinja parser
            'lookml': LookMLParser(),    # LookML specific parser
        }

        # Fallback parsers (lower confidence)
        self.fallback_parsers = {
            'sql': RegexSQLParser(),     # Regex-based extraction
            'dbt': SimpleDBTParser(),    # YAML only, ignore Jinja
            'lookml': RegexLookMLParser(), # Basic pattern matching
        }

        # Information extractors (always run)
        self.extractors = {
            'comments': CommentExtractor(),
            'naming': NamingPatternExtractor(),
            'statistics': StatisticsExtractor(),
        }

    def parse(self, content, content_type):
        """
        Multi-stage parsing with confidence scoring.
        """
        result = ParsingResult()

        # Stage 1: Try primary parser
        try:
            primary_result = self.primary_parsers[content_type].parse(content)
            result.merge(primary_result, confidence=0.9)
        except ParsingError as e:
            result.add_error(e)

            # Stage 2: Try fallback parser
            try:
                fallback_result = self.fallback_parsers[content_type].parse(content)
                result.merge(fallback_result, confidence=0.6)
            except ParsingError as e2:
                result.add_error(e2)

        # Stage 3: Always run extractors
        for extractor in self.extractors.values():
            try:
                extracted = extractor.extract(content)
                result.merge(extracted, confidence=0.7)
            except:
                pass  # Extractors are best-effort

        # Stage 4: Confidence scoring
        result.overall_confidence = self.calculate_confidence(result)

        return result

    def calculate_confidence(self, result):
        """
        Calculate overall parsing confidence.
        """
        factors = {
            'parsed_successfully': 0.4,
            'lineage_extracted': 0.3,
            'schema_complete': 0.2,
            'documentation_found': 0.1
        }

        score = 0.0
        if not result.errors:
            score += factors['parsed_successfully']
        if result.lineage:
            score += factors['lineage_extracted']
        if result.schema and len(result.schema.columns) > 0:
            score += factors['schema_complete']
        if result.documentation:
            score += factors['documentation_found']

        return min(score, 1.0)
```

### 2.2 SQL Dialect Handling

```python
class SQLDialectHandler:
    """
    Handle SQL dialect variations with confidence scoring.
    """

    def __init__(self):
        self.dialect_detectors = {
            'bigquery': BigQueryDetector(),
            'snowflake': SnowflakeDetector(),
            'postgres': PostgresDetector(),
            'redshift': RedshiftDetector(),
            'mysql': MySQLDetector(),
        }

    def detect_dialect(self, sql_content):
        """
        Detect SQL dialect with confidence scores.
        """
        scores = {}
        for dialect, detector in self.dialect_detectors.items():
            scores[dialect] = detector.score(sql_content)

        # Return best match if confident enough
        best_dialect = max(scores, key=scores.get)
        confidence = scores[best_dialect]

        if confidence > 0.7:
            return best_dialect, confidence
        else:
            return 'generic', 0.5

    def parse_with_dialect(self, sql_content):
        """
        Parse SQL with dialect-specific handling.
        """
        dialect, confidence = self.detect_dialect(sql_content)

        # Use sqlglot with detected dialect
        try:
            parsed = sqlglot.parse(sql_content, dialect=dialect)
            return {
                'ast': parsed,
                'dialect': dialect,
                'confidence': confidence,
                'tables': self.extract_tables(parsed),
                'columns': self.extract_columns(parsed),
                'lineage': self.extract_lineage(parsed)
            }
        except Exception as e:
            # Fallback to regex extraction
            return self.fallback_extraction(sql_content)
```

### 2.3 Error Recovery Strategy

```python
class ParserErrorRecovery:
    """
    Strategies for handling parsing failures gracefully.
    """

    def recover_from_parse_error(self, content, error):
        """
        Multiple recovery strategies in order of preference.
        """
        recovery_result = RecoveryResult()

        # Strategy 1: Partial parsing - extract what we can
        if partial := self.try_partial_parsing(content, error):
            recovery_result.add(partial, strategy='partial')

        # Strategy 2: Pattern matching - use regex for common patterns
        if patterns := self.extract_patterns(content):
            recovery_result.add(patterns, strategy='patterns')

        # Strategy 3: Metadata inference - infer from naming conventions
        if inferred := self.infer_from_naming(content):
            recovery_result.add(inferred, strategy='inference')

        # Strategy 4: Historical data - use previous successful parse if similar
        if historical := self.find_similar_successful_parse(content):
            recovery_result.add(historical, strategy='historical')

        # Strategy 5: Manual annotation request
        recovery_result.requires_manual = len(recovery_result.data) == 0

        return recovery_result

    def try_partial_parsing(self, content, error):
        """
        Parse content in chunks, skipping problematic sections.
        """
        lines = content.split('\n')
        chunks = self.split_into_chunks(lines, error.line_number)

        partial_results = []
        for chunk in chunks:
            try:
                # Try to parse each chunk independently
                result = self.parse_chunk(chunk)
                if result:
                    partial_results.append(result)
            except:
                continue

        return self.merge_partial_results(partial_results)
```

---

## 3. Context Assembly Algorithm

### 3.1 Formal Context Assembly Specification

```python
class ContextAssembler:
    """
    Formal algorithm for assembling relevant context from graph traversal.
    """

    def assemble_context(self, nl_query, user_context, graph):
        """
        Main context assembly algorithm.

        Args:
            nl_query: Natural language query
            user_context: User role, history, preferences
            graph: Knowledge graph

        Returns:
            Context package optimized for query answering
        """

        # Step 1: Query Understanding
        query_intent = self.understand_query(nl_query)
        entities = self.extract_entities(nl_query)

        # Step 2: Starting Node Selection
        start_nodes = self.select_start_nodes(entities, query_intent, graph)

        # Step 3: Graph Traversal with bounds
        subgraph = self.traverse_graph(
            start_nodes,
            max_depth=self.compute_max_depth(query_intent),
            relevance_threshold=self.compute_relevance_threshold(query_intent),
            time_budget_ms=200
        )

        # Step 4: Context Pruning
        pruned_context = self.prune_context(
            subgraph,
            max_size=self.compute_max_size(query_intent, user_context),
            strategy=self.select_pruning_strategy(query_intent)
        )

        # Step 5: Context Enrichment
        enriched_context = self.enrich_context(
            pruned_context,
            user_context,
            query_intent
        )

        # Step 6: Context Packaging
        return self.package_context(enriched_context, query_intent)

    def compute_max_depth(self, query_intent):
        """
        Determine traversal depth based on query complexity.
        """
        complexity_depth_map = {
            'simple_lookup': 1,      # "What is X?"
            'basic_aggregation': 2,  # "Sum of X by Y"
            'comparison': 2,         # "X vs Y"
            'trend_analysis': 3,     # "X over time with factors"
            'complex_join': 3,       # "X related to Y through Z"
        }
        return complexity_depth_map.get(query_intent.complexity, 2)

    def compute_relevance_threshold(self, query_intent):
        """
        Set minimum relevance based on query precision needs.
        """
        if query_intent.requires_exact_match:
            return 0.7  # High threshold for precise queries
        elif query_intent.is_exploratory:
            return 0.3  # Low threshold for exploration
        else:
            return 0.5  # Default threshold

    def select_pruning_strategy(self, query_intent):
        """
        Choose pruning strategy based on query type.
        """
        if query_intent.is_aggregation:
            return 'keep_measures_and_dimensions'
        elif query_intent.is_lookup:
            return 'keep_direct_relationships'
        elif query_intent.is_exploration:
            return 'keep_diverse_sample'
        else:
            return 'keep_highest_relevance'

    def prune_context(self, subgraph, max_size, strategy):
        """
        Prune context to manageable size while preserving critical information.
        """
        if len(subgraph.nodes) <= max_size:
            return subgraph

        pruned = Graph()

        if strategy == 'keep_measures_and_dimensions':
            # Keep all measures and their required dimensions
            measures = [n for n in subgraph.nodes if n.type == 'measure']
            dimensions = [n for n in subgraph.nodes if n.type == 'dimension']
            required = self.get_required_nodes(measures + dimensions, subgraph)
            pruned.add_nodes(required[:max_size])

        elif strategy == 'keep_direct_relationships':
            # Keep only directly connected nodes
            core_nodes = [n for n in subgraph.nodes if n.relevance > 0.7]
            for node in core_nodes[:max_size//2]:
                pruned.add_node(node)
                for neighbor in subgraph.get_neighbors(node)[:2]:
                    pruned.add_node(neighbor)

        elif strategy == 'keep_highest_relevance':
            # Simple relevance-based pruning
            sorted_nodes = sorted(subgraph.nodes, key=lambda n: n.relevance, reverse=True)
            pruned.add_nodes(sorted_nodes[:max_size])

        return pruned
```

### 3.2 Context Size Optimization

```python
class ContextSizeOptimizer:
    """
    Optimize context size for LLM token limits and performance.
    """

    def optimize_for_llm(self, context, token_limit=8000):
        """
        Optimize context for LLM token constraints.
        """
        current_tokens = self.estimate_tokens(context)

        if current_tokens <= token_limit:
            return context

        # Progressive reduction strategies
        optimized = context.copy()

        # Level 1: Remove low-relevance documentation
        if current_tokens > token_limit:
            optimized = self.remove_verbose_descriptions(optimized)
            current_tokens = self.estimate_tokens(optimized)

        # Level 2: Summarize similar tables
        if current_tokens > token_limit:
            optimized = self.group_similar_tables(optimized)
            current_tokens = self.estimate_tokens(optimized)

        # Level 3: Remove example queries
        if current_tokens > token_limit:
            optimized = self.remove_examples(optimized)
            current_tokens = self.estimate_tokens(optimized)

        # Level 4: Keep only essential schema
        if current_tokens > token_limit:
            optimized = self.keep_essential_only(optimized)

        return optimized

    def estimate_tokens(self, context):
        """
        Estimate token count for context.
        Rough approximation: 1 token ≈ 4 characters
        """
        text = json.dumps(context)
        return len(text) // 4
```

---

## 4. Security & Access Control

### 4.1 Row-Level Security Integration

```python
class SecurityFilter:
    """
    Apply security filters to generated queries and results.
    """

    def apply_security(self, query, user_context):
        """
        Inject security filters into generated SQL.
        """
        # Parse the generated query
        ast = sqlglot.parse_one(query)

        # Get user's security context
        security_rules = self.get_security_rules(user_context)

        # Apply rules to query
        for rule in security_rules:
            if rule.applies_to_table(ast):
                ast = self.inject_filter(ast, rule)

        # Rebuild SQL with security filters
        return ast.sql()

    def inject_filter(self, ast, rule):
        """
        Inject security filter into AST.
        """
        if rule.type == 'row_level':
            # Add WHERE clause for row filtering
            filter_expr = sqlglot.parse_one(rule.filter_expression)
            ast = ast.where(filter_expr)

        elif rule.type == 'column_level':
            # Remove or mask restricted columns
            for column in rule.restricted_columns:
                ast = self.handle_restricted_column(ast, column, rule.strategy)

        return ast

    def handle_restricted_column(self, ast, column, strategy):
        """
        Handle restricted columns based on strategy.
        """
        if strategy == 'remove':
            # Remove column from SELECT
            ast = self.remove_column_from_select(ast, column)
        elif strategy == 'mask':
            # Replace with masked version
            ast = self.replace_with_masked(ast, column)
        elif strategy == 'hash':
            # Replace with hashed version
            ast = self.replace_with_hash(ast, column)

        return ast
```

### 4.2 Permission Propagation

```python
class PermissionPropagation:
    """
    Propagate access permissions through lineage.
    """

    def propagate_permissions(self, source_node, transformation_type):
        """
        Determine permissions for derived objects.
        """
        source_permissions = source_node.permissions

        propagation_rules = {
            'EXACT_COPY': lambda p: p,  # 100% inheritance
            'AGGREGATED': lambda p: self.relax_permissions(p),  # May relax
            'FILTERED': lambda p: p,  # Maintain same level
            'JOINED': lambda p: self.most_restrictive(p),  # Most restrictive
            'TRANSFORMED': lambda p: self.evaluate_transformation(p),
        }

        rule = propagation_rules.get(transformation_type, lambda p: p)
        return rule(source_permissions)

    def relax_permissions(self, permissions):
        """
        Aggregation might remove PII, allowing relaxed permissions.
        """
        relaxed = permissions.copy()
        if self.aggregation_removes_pii():
            relaxed.remove_restriction('pii')
        return relaxed

    def most_restrictive(self, *permission_sets):
        """
        When joining, take most restrictive permissions.
        """
        combined = Permissions()
        for pset in permission_sets:
            combined.add_restrictions(pset.restrictions)
        return combined
```

---

## 5. Query Generation Engine

### 5.1 Progressive Query Building

```python
class ProgressiveQueryBuilder:
    """
    Build queries progressively with validation at each step.
    """

    def build_query(self, nl_query, context, user_approval_required=True):
        """
        Multi-stage query building with validation.
        """
        # Stage 1: Table selection
        tables = self.select_tables(nl_query, context)
        confidence_1 = self.validate_table_selection(tables, nl_query)

        if confidence_1 < 0.7:
            return self.request_user_clarification('table_selection', tables)

        # Stage 2: Join path determination
        join_path = self.determine_joins(tables, context)
        confidence_2 = self.validate_join_path(join_path)

        if confidence_2 < 0.7:
            alternatives = self.find_alternative_joins(tables, context)
            return self.present_join_options(alternatives)

        # Stage 3: Filter construction
        filters = self.build_filters(nl_query, tables, context)
        confidence_3 = self.validate_filters(filters, nl_query)

        # Stage 4: Aggregation and grouping
        aggregations = self.build_aggregations(nl_query, tables)

        # Stage 5: Query assembly
        query = self.assemble_query(tables, join_path, filters, aggregations)

        # Stage 6: Validation
        overall_confidence = (confidence_1 * 0.4 +
                             confidence_2 * 0.3 +
                             confidence_3 * 0.3)

        if user_approval_required and overall_confidence < 0.85:
            return self.request_approval(query, overall_confidence)

        return {
            'sql': query,
            'confidence': overall_confidence,
            'explanation': self.explain_query(query, nl_query)
        }

    def validate_table_selection(self, tables, nl_query):
        """
        Validate that selected tables can answer the question.
        """
        required_concepts = self.extract_concepts(nl_query)
        available_concepts = self.get_concepts_from_tables(tables)

        coverage = len(required_concepts.intersection(available_concepts)) / len(required_concepts)
        return coverage

    def explain_query(self, query, nl_query):
        """
        Generate human-readable explanation of query logic.
        """
        explanation = []
        explanation.append(f"To answer '{nl_query}':")
        explanation.append(f"1. Retrieving data from: {self.get_table_list(query)}")
        explanation.append(f"2. Joining tables on: {self.get_join_conditions(query)}")
        explanation.append(f"3. Filtering where: {self.get_filters(query)}")
        explanation.append(f"4. Grouping by: {self.get_grouping(query)}")
        explanation.append(f"5. Calculating: {self.get_aggregations(query)}")

        return '\n'.join(explanation)
```

### 5.2 Query Validation Framework

```python
class QueryValidator:
    """
    Validate generated queries for correctness and safety.
    """

    def validate_query(self, query, context):
        """
        Multi-level query validation.
        """
        validations = []

        # Syntax validation
        validations.append(self.validate_syntax(query))

        # Schema validation
        validations.append(self.validate_schema(query, context))

        # Business logic validation
        validations.append(self.validate_business_logic(query, context))

        # Performance validation
        validations.append(self.validate_performance(query, context))

        # Security validation
        validations.append(self.validate_security(query, context))

        # Aggregate results
        overall = ValidationResult()
        for v in validations:
            overall.merge(v)

        return overall

    def validate_syntax(self, query):
        """
        Ensure query is syntactically valid.
        """
        try:
            ast = sqlglot.parse_one(query)
            return ValidationResult(passed=True, confidence=1.0)
        except Exception as e:
            return ValidationResult(
                passed=False,
                confidence=0.0,
                errors=[f"Syntax error: {e}"]
            )

    def validate_schema(self, query, context):
        """
        Ensure all referenced objects exist and are accessible.
        """
        result = ValidationResult(passed=True, confidence=1.0)

        # Extract all table references
        tables = self.extract_tables(query)
        for table in tables:
            if not context.table_exists(table):
                result.add_error(f"Table {table} not found")
                result.passed = False

        # Extract all column references
        columns = self.extract_columns(query)
        for col in columns:
            if not context.column_exists(col):
                result.add_warning(f"Column {col} might not exist")
                result.confidence *= 0.9

        return result

    def validate_business_logic(self, query, context):
        """
        Check for common business logic errors.
        """
        result = ValidationResult(passed=True, confidence=1.0)

        # Check for missing time filters
        if self.requires_time_filter(query, context) and not self.has_time_filter(query):
            result.add_warning("Query might need time boundaries")
            result.confidence *= 0.8

        # Check for cartesian products
        if self.has_cartesian_product(query):
            result.add_error("Query produces cartesian product")
            result.passed = False

        # Check for missing GROUP BY with aggregation
        if self.has_aggregation(query) and not self.has_proper_groupby(query):
            result.add_error("Aggregation without proper GROUP BY")
            result.passed = False

        return result

    def validate_performance(self, query, context):
        """
        Estimate query performance and flag concerns.
        """
        result = ValidationResult(passed=True, confidence=1.0)

        estimated_rows = self.estimate_result_size(query, context)
        estimated_time = self.estimate_execution_time(query, context)

        if estimated_rows > 1_000_000:
            result.add_warning(f"Query might return {estimated_rows:,} rows")
            result.confidence *= 0.7

        if estimated_time > 30_000:  # 30 seconds
            result.add_warning(f"Query might take {estimated_time/1000:.1f} seconds")
            result.confidence *= 0.8

        return result
```

---

## 6. Performance Monitoring & Optimization

### 6.1 Query Performance Tracking

```python
class PerformanceMonitor:
    """
    Track and optimize query performance.
    """

    def __init__(self):
        self.metrics_store = MetricsStore()
        self.optimization_engine = OptimizationEngine()

    def track_query(self, query, context, execution_result):
        """
        Track query performance for future optimization.
        """
        metrics = {
            'query_fingerprint': self.fingerprint(query),
            'context_size': len(context.nodes),
            'traversal_depth': context.max_depth,
            'execution_time_ms': execution_result.execution_time,
            'rows_returned': execution_result.row_count,
            'user_id': context.user_id,
            'timestamp': datetime.now(),
            'success': execution_result.success
        }

        self.metrics_store.record(metrics)

        # Check if optimization needed
        if self.needs_optimization(metrics):
            self.optimization_engine.schedule_optimization(query, metrics)

    def needs_optimization(self, metrics):
        """
        Determine if query needs optimization.
        """
        return (
            metrics['execution_time_ms'] > 5000 or  # Slow query
            metrics['context_size'] > 100 or        # Large context
            not metrics['success']                  # Failed query
        )
```

### 6.2 Adaptive Performance Tuning

```python
class AdaptiveOptimizer:
    """
    Automatically tune system parameters based on performance.
    """

    def __init__(self):
        self.current_parameters = {
            'max_traversal_depth': 3,
            'max_context_size': 50,
            'cache_ttl_seconds': 3600,
            'parallel_queries': 4
        }

        self.performance_history = []

    def adapt_parameters(self, performance_window_hours=24):
        """
        Adjust parameters based on recent performance.
        """
        recent_metrics = self.get_recent_metrics(performance_window_hours)

        # Analyze patterns
        avg_execution_time = self.calculate_avg_execution_time(recent_metrics)
        cache_hit_rate = self.calculate_cache_hit_rate(recent_metrics)
        error_rate = self.calculate_error_rate(recent_metrics)

        # Adjust parameters
        if avg_execution_time > 1000:  # Queries too slow
            self.current_parameters['max_traversal_depth'] = max(2,
                self.current_parameters['max_traversal_depth'] - 1)
            self.current_parameters['max_context_size'] = max(30,
                self.current_parameters['max_context_size'] - 10)

        if cache_hit_rate < 0.3:  # Poor cache performance
            self.current_parameters['cache_ttl_seconds'] = min(7200,
                self.current_parameters['cache_ttl_seconds'] + 600)

        if error_rate > 0.1:  # Too many errors
            self.current_parameters['parallel_queries'] = max(1,
                self.current_parameters['parallel_queries'] - 1)

        return self.current_parameters
```

---

## 7. Testing Framework

### 7.1 Golden Dataset for Validation

```python
class GoldenDataset:
    """
    Maintain golden dataset for query validation.
    """

    def __init__(self):
        self.test_cases = []

    def add_test_case(self, test_case):
        """
        Add validated test case to golden dataset.
        """
        validated_case = {
            'id': uuid.uuid4(),
            'nl_query': test_case['nl_query'],
            'expected_sql': test_case['expected_sql'],
            'expected_tables': test_case['expected_tables'],
            'expected_joins': test_case['expected_joins'],
            'expected_filters': test_case['expected_filters'],
            'context': test_case.get('context', {}),
            'metadata': {
                'created_by': test_case.get('created_by', 'unknown'),
                'created_at': datetime.now(),
                'category': test_case.get('category', 'general'),
                'difficulty': test_case.get('difficulty', 'medium')
            }
        }

        self.test_cases.append(validated_case)

    def validate_query_generation(self, nl_query, generated_sql):
        """
        Validate generated SQL against golden dataset.
        """
        # Find matching test case
        test_case = self.find_matching_case(nl_query)
        if not test_case:
            return ValidationResult(passed=None, message="No test case found")

        # Compare generated vs expected
        return self.compare_queries(generated_sql, test_case['expected_sql'])

    def compare_queries(self, generated, expected):
        """
        Smart comparison of SQL queries.
        """
        # Parse both queries
        gen_ast = sqlglot.parse_one(generated)
        exp_ast = sqlglot.parse_one(expected)

        # Compare structure
        tables_match = self.compare_tables(gen_ast, exp_ast)
        joins_match = self.compare_joins(gen_ast, exp_ast)
        filters_match = self.compare_filters(gen_ast, exp_ast)

        score = (tables_match * 0.4 + joins_match * 0.3 + filters_match * 0.3)

        return ValidationResult(
            passed=score > 0.8,
            score=score,
            details={
                'tables_match': tables_match,
                'joins_match': joins_match,
                'filters_match': filters_match
            }
        )
```

### 7.2 Regression Testing

```python
class RegressionTester:
    """
    Ensure changes don't break existing functionality.
    """

    def __init__(self, golden_dataset):
        self.golden_dataset = golden_dataset
        self.baseline_results = {}

    def create_baseline(self):
        """
        Create baseline results for all test cases.
        """
        for test_case in self.golden_dataset.test_cases:
            result = self.execute_test_case(test_case)
            self.baseline_results[test_case['id']] = result

    def run_regression_test(self):
        """
        Run all tests and compare with baseline.
        """
        regressions = []
        improvements = []
        unchanged = []

        for test_case in self.golden_dataset.test_cases:
            current_result = self.execute_test_case(test_case)
            baseline_result = self.baseline_results[test_case['id']]

            comparison = self.compare_results(current_result, baseline_result)

            if comparison['status'] == 'regression':
                regressions.append({
                    'test_case': test_case,
                    'baseline': baseline_result,
                    'current': current_result,
                    'diff': comparison['diff']
                })
            elif comparison['status'] == 'improvement':
                improvements.append({
                    'test_case': test_case,
                    'improvement': comparison['improvement']
                })
            else:
                unchanged.append(test_case['id'])

        return RegressionReport(
            regressions=regressions,
            improvements=improvements,
            unchanged=unchanged,
            summary=self.generate_summary(regressions, improvements, unchanged)
        )
```

---

## 8. Implementation Timeline

### Phase 1: Core Infrastructure (Month 1-2)
```yaml
Tasks:
  - Implement basic graph traversal algorithm
  - Build parser framework with SQL support only
  - Create simple context assembly
  - Set up testing framework

Deliverables:
  - Working traversal with 2-hop limit
  - SQL parser with 70% success rate
  - Basic context generation
  - 10 golden test cases
```

### Phase 2: Intelligence Layer (Month 3-4)
```yaml
Tasks:
  - Add caching architecture
  - Implement relevance scoring
  - Add dbt parser support
  - Expand test coverage

Deliverables:
  - 3-level cache implementation
  - Context pruning algorithm
  - dbt model import
  - 50 golden test cases
```

### Phase 3: Query Generation (Month 5-6)
```yaml
Tasks:
  - Progressive query builder
  - Query validation framework
  - Security filter injection
  - Performance monitoring

Deliverables:
  - Table recommendation engine
  - Query validation with 80% accuracy
  - Row-level security support
  - Performance baseline established
```

---

## Conclusion

This technical design provides concrete implementations for the platform's most challenging components. Key principles:

1. **Performance bounds everywhere** - Time budgets, depth limits, size constraints
2. **Graceful degradation** - Multiple fallback strategies for every component
3. **Progressive enhancement** - Start simple, add complexity based on success
4. **Measurable confidence** - Every decision has a confidence score
5. **Continuous learning** - Adapt based on actual usage patterns

The implementation focuses on pragmatic solutions that can be built incrementally while maintaining system stability and performance.

---

*Document Version: 1.0*
*Last Updated: November 2024*
*Status: Technical Specification Complete*
*Next: MVP Implementation*