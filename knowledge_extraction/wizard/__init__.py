"""
Metadata Wizard -- Graph-powered description generation and review.

This package provides LLM-driven metadata description generation using
rich graph context, draft management with version history, and publishing
to BigQuery and Dataplex Catalog.
"""

from .models import (
    GenerationStrategy,
    DraftStatus,
    PublishTarget,
    JobStatus,
    GenerationRequest,
    EditRequest,
    RegenerateRequest,
    RejectRequest,
    PublishRequest,
    DraftVersion,
    DraftSummary,
    GenerationResult,
    WizardJob,
    PublishResult,
    WizardStats,
    DatasetCoverage,
)
from .prompt_loader import PromptTemplateLoader

__all__ = [
    # Enums
    "GenerationStrategy",
    "DraftStatus",
    "PublishTarget",
    "JobStatus",
    # Request models
    "GenerationRequest",
    "EditRequest",
    "RegenerateRequest",
    "RejectRequest",
    "PublishRequest",
    # Response / internal models
    "DraftVersion",
    "DraftSummary",
    "GenerationResult",
    "WizardJob",
    "PublishResult",
    "WizardStats",
    "DatasetCoverage",
    # Prompt loader
    "PromptTemplateLoader",
]
