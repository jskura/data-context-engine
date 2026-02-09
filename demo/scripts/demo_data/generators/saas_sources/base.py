"""
Abstract base class for SaaS source data generators.

All generators follow the same pattern: take an identity pool + config,
generate records in batches, and provide BigQuery schema metadata.
"""

from abc import ABC, abstractmethod
from typing import Dict, Iterator, List, Optional

import pandas as pd

from .shared_identity import SharedIdentityPool


class SaasSourceGenerator(ABC):
    """Abstract base for all SaaS source generators."""

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None):
        self.identity_pool = identity_pool
        self.seed = seed
        self.config = config or {}

    @abstractmethod
    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        """Generate records in batches. Yields DataFrames."""
        ...

    def generate_all(self) -> pd.DataFrame:
        """Generate all records at once."""
        frames = list(self.generate())
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True)

    @staticmethod
    @abstractmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        ...

    @staticmethod
    @abstractmethod
    def get_table_options() -> Dict:
        """Return BigQuery table metadata."""
        ...

    @staticmethod
    @abstractmethod
    def dataset_name() -> str:
        """Return the BigQuery dataset name (e.g. 'salesforce')."""
        ...

    @staticmethod
    @abstractmethod
    def table_name() -> str:
        """Return the BigQuery table name (e.g. 'accounts')."""
        ...
