"""
Adaptive Learning System for ContextEngine.

This module implements continuous improvement through:

1. QueryPatternTracker - Analyzes and optimizes hot paths
2. FeedbackProcessor - Learns from user corrections
3. PathExperiments - A/B testing for path selection

The system enables ContextEngine to improve over time based on usage patterns
and explicit user feedback.
"""

from .models import (
    # Pattern tracking
    PathPattern,
    QueryPattern,
    TraversalRecord,
    HotPathStats,
    # Feedback
    FeedbackRecord,
    DisambiguationChoice,
    QueryCorrection,
    FeedbackSummary,
    # Experiments
    Experiment,
    ExperimentVariant,
    ExperimentResult,
    # Configuration
    LearningConfig,
    PatternTrackerConfig,
    FeedbackConfig,
    ExperimentConfig,
    # Reasoning Events (Phase 23)
    ReasoningEvent,
    ReasoningEventType,
    ReasoningEventBatchResult,
    ReasoningConfig,
    ProcessingStatus,
)

from .pattern_tracker import QueryPatternTracker
from .feedback import FeedbackProcessor
from .experiments import PathExperiments

__all__ = [
    # Models
    "PathPattern",
    "QueryPattern",
    "TraversalRecord",
    "HotPathStats",
    "FeedbackRecord",
    "DisambiguationChoice",
    "QueryCorrection",
    "FeedbackSummary",
    "Experiment",
    "ExperimentVariant",
    "ExperimentResult",
    # Configuration
    "LearningConfig",
    "PatternTrackerConfig",
    "FeedbackConfig",
    "ExperimentConfig",
    # Components
    "QueryPatternTracker",
    "FeedbackProcessor",
    "PathExperiments",
    # Reasoning Events (Phase 23)
    "ReasoningEvent",
    "ReasoningEventType",
    "ReasoningEventBatchResult",
    "ReasoningConfig",
    "ProcessingStatus",
]
