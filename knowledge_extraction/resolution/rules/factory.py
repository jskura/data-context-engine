"""
Resolution Rule Factory.

Provides factory functions for creating pre-configured resolution engines
and a base class for defining resolution rules.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, TYPE_CHECKING

from ..config import ResolutionConfig
from ..engine import EntityResolutionEngine
from ..blocking.base import BlockingStrategy
from ..matching.base import Matcher

if TYPE_CHECKING:
    from knowledge_extraction.storage.base import StorageAdapter


class ResolutionRule(ABC):
    """
    Abstract base class for resolution rules.

    A resolution rule defines a pre-configured combination of blocking
    strategies and matchers optimized for specific entity type pairs.

    Subclasses should implement:
    - get_blocking_strategies(): Return blocking strategies for this rule
    - get_matchers(): Return matchers for this rule
    - get_entity_types(): Return entity types this rule handles
    - get_config(): Return configuration for this rule

    Example:
        ```python
        class MyRule(ResolutionRule):
            def get_blocking_strategies(self):
                return [ProjectDatasetBlocking()]

            def get_matchers(self):
                return [ExactIdMatcher(), NameSimilarityMatcher()]

            def get_entity_types(self):
                return ["table", "my_model"]

            def get_config(self):
                return ResolutionConfig(
                    entity_type_pairs=[("table", "my_model")]
                )
        ```
    """

    @abstractmethod
    def get_blocking_strategies(self) -> List[BlockingStrategy]:
        """Return blocking strategies for this rule."""
        pass

    @abstractmethod
    def get_matchers(self) -> List[Matcher]:
        """Return matchers for this rule."""
        pass

    @abstractmethod
    def get_entity_types(self) -> List[str]:
        """Return entity types this rule handles."""
        pass

    @abstractmethod
    def get_config(self) -> ResolutionConfig:
        """Return configuration for this rule."""
        pass

    def get_rule_name(self) -> str:
        """Return the name of this rule."""
        return self.__class__.__name__

    def create_engine(
        self,
        storage: "StorageAdapter",
        config_override: Optional[ResolutionConfig] = None
    ) -> EntityResolutionEngine:
        """
        Create a configured EntityResolutionEngine for this rule.

        Args:
            storage: Storage adapter for database operations
            config_override: Optional config to override rule defaults

        Returns:
            Configured EntityResolutionEngine
        """
        config = config_override or self.get_config()
        engine = EntityResolutionEngine(storage=storage, config=config)

        for strategy in self.get_blocking_strategies():
            engine.add_blocking_strategy(strategy)

        for matcher in self.get_matchers():
            engine.add_matcher(matcher)

        return engine


def create_default_engine(
    storage: "StorageAdapter",
    config: Optional[ResolutionConfig] = None
) -> EntityResolutionEngine:
    """
    Create an EntityResolutionEngine with default rules for common use cases.

    This factory creates an engine configured for:
    - BigQuery <-> dbt model resolution
    - BigQuery <-> Dataplex catalog resolution
    - Glossary term linking

    Args:
        storage: Storage adapter for database operations
        config: Optional configuration (uses defaults if None)

    Returns:
        Fully configured EntityResolutionEngine

    Example:
        ```python
        engine = create_default_engine(neo4j_adapter)
        result = await engine.resolve()
        print(f"Resolved {result.matches_found} matches")
        ```
    """
    from .bigquery_dbt import BigQueryDbtRule
    from .bigquery_dataplex import BigQueryDataplexRule
    from .glossary import GlossaryRule

    # Use default config if not provided
    if config is None:
        config = ResolutionConfig()

    engine = EntityResolutionEngine(storage=storage, config=config)

    # Add blocking strategies from all rules
    rules = [
        BigQueryDbtRule(),
        BigQueryDataplexRule(),
        GlossaryRule(),
    ]

    # Collect unique strategies and matchers
    added_strategies = set()
    added_matchers = set()

    for rule in rules:
        for strategy in rule.get_blocking_strategies():
            strategy_name = strategy.get_strategy_name()
            if strategy_name not in added_strategies:
                engine.add_blocking_strategy(strategy)
                added_strategies.add(strategy_name)

        for matcher in rule.get_matchers():
            matcher_name = matcher.get_matcher_name()
            if matcher_name not in added_matchers:
                engine.add_matcher(matcher)
                added_matchers.add(matcher_name)

    return engine


def create_engine_for_rules(
    storage: "StorageAdapter",
    rules: List[ResolutionRule],
    config: Optional[ResolutionConfig] = None
) -> EntityResolutionEngine:
    """
    Create an EntityResolutionEngine from specific rules.

    Args:
        storage: Storage adapter for database operations
        rules: List of resolution rules to apply
        config: Optional configuration (uses defaults if None)

    Returns:
        Configured EntityResolutionEngine

    Example:
        ```python
        engine = create_engine_for_rules(
            storage,
            rules=[BigQueryDbtRule()]
        )
        ```
    """
    if config is None:
        config = ResolutionConfig()

    engine = EntityResolutionEngine(storage=storage, config=config)

    added_strategies = set()
    added_matchers = set()

    for rule in rules:
        for strategy in rule.get_blocking_strategies():
            strategy_name = strategy.get_strategy_name()
            if strategy_name not in added_strategies:
                engine.add_blocking_strategy(strategy)
                added_strategies.add(strategy_name)

        for matcher in rule.get_matchers():
            matcher_name = matcher.get_matcher_name()
            if matcher_name not in added_matchers:
                engine.add_matcher(matcher)
                added_matchers.add(matcher_name)

    return engine
