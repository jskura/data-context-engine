"""
Plugin management and orchestration.

This module provides components for managing and orchestrating knowledge
extraction plugins, including configuration loading and plugin execution.
"""

from .plugin_manager import PluginManager, ManagerConfig
from .config_loader import ConfigLoader, PluginConfigEntry

__all__ = [
    "PluginManager",
    "ManagerConfig",
    "ConfigLoader",
    "PluginConfigEntry",
]
