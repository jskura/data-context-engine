"""
Pytest configuration for discovery unit tests.

This conftest is self-contained and doesn't require google cloud dependencies.
"""

import pytest
from datetime import datetime

# Configure pytest-asyncio
pytest_plugins = ['pytest_asyncio']


def pytest_configure(config):
    """Configure pytest markers."""
    config.addinivalue_line(
        "markers", "asyncio: mark test as an async test"
    )
