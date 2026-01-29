"""
Response models for the Ontology Editor API.

This module defines Pydantic models for API response serialization
for ontology entities and export operations.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class GlossaryResponse(BaseModel):
    """Response model for a glossary."""

    id: str = Field(..., description="Unique identifier")
    display_name: str = Field(..., description="Human-readable name")
    description: Optional[str] = Field(None, description="Short description")
    overview: Optional[str] = Field(None, description="Rich text overview")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    created_by: Optional[str] = Field(None, description="Creator user ID")
    version: int = Field(1, description="Version number")
    source_type: str = Field("created", description="How entity was created")

    # Computed counts
    category_count: Optional[int] = Field(None, description="Number of categories")
    term_count: Optional[int] = Field(None, description="Number of terms")

    class Config:
        from_attributes = True


class CategoryResponse(BaseModel):
    """Response model for a category."""

    id: str = Field(..., description="Unique identifier")
    glossary_id: str = Field(..., description="Parent glossary ID")
    display_name: str = Field(..., description="Human-readable name")
    description: Optional[str] = Field(None, description="Short description")
    overview: Optional[str] = Field(None, description="Rich text overview")
    parent_category_id: Optional[str] = Field(None, description="Parent category ID")
    nesting_level: int = Field(0, description="Hierarchy depth (0-2)")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    version: int = Field(1, description="Version number")
    contacts: List[Dict[str, str]] = Field(default_factory=list, description="Contact info")

    # Computed counts
    term_count: Optional[int] = Field(None, description="Number of terms in category")
    subcategory_count: Optional[int] = Field(None, description="Number of subcategories")

    class Config:
        from_attributes = True


class TermResponse(BaseModel):
    """Response model for a term."""

    id: str = Field(..., description="Unique identifier")
    glossary_id: str = Field(..., description="Parent glossary ID")
    display_name: str = Field(..., description="Human-readable name")
    description: str = Field(..., description="Definition")
    abbreviation: Optional[str] = Field(None, description="Short form")
    overview: Optional[str] = Field(None, description="Rich text overview")
    category_id: Optional[str] = Field(None, description="Parent category ID")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    version: int = Field(1, description="Version number")
    source_type: str = Field("created", description="How entity was created")
    contacts: List[Dict[str, str]] = Field(default_factory=list, description="Contact info")

    # Computed counts
    synonym_count: Optional[int] = Field(None, description="Number of synonyms")
    related_count: Optional[int] = Field(None, description="Number of related terms")
    definition_count: Optional[int] = Field(None, description="Number of definition links")

    class Config:
        from_attributes = True


class RelationshipResponse(BaseModel):
    """Response model for a relationship."""

    id: str = Field(..., description="Relationship identifier")
    source_id: str = Field(..., description="Source entity ID")
    target_id: str = Field(..., description="Target entity ID")
    relationship_type: str = Field(..., description="Type of relationship")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Properties")


class PaginatedGlossariesResponse(BaseModel):
    """Paginated list of glossaries."""

    items: List[GlossaryResponse] = Field(..., description="Glossary list")
    total: int = Field(..., description="Total count")
    offset: int = Field(..., description="Pagination offset")
    limit: int = Field(..., description="Page size")


class PaginatedCategoriesResponse(BaseModel):
    """Paginated list of categories."""

    items: List[CategoryResponse] = Field(..., description="Category list")
    total: int = Field(..., description="Total count")
    offset: int = Field(..., description="Pagination offset")
    limit: int = Field(..., description="Page size")


class PaginatedTermsResponse(BaseModel):
    """Paginated list of terms."""

    items: List[TermResponse] = Field(..., description="Term list")
    total: int = Field(..., description="Total count")
    offset: int = Field(..., description="Pagination offset")
    limit: int = Field(..., description="Page size")


class ExporterInfo(BaseModel):
    """Information about an exporter."""

    name: str = Field(..., description="Exporter name")
    version: str = Field(..., description="Exporter version")
    format: str = Field(..., description="Export format")
    description: str = Field(..., description="Description")
    supported_options: Dict[str, str] = Field(
        default_factory=dict,
        description="Option name -> description mapping"
    )


class ExportersListResponse(BaseModel):
    """List of available exporters."""

    exporters: List[ExporterInfo] = Field(..., description="Available exporters")


class ExportJobResponse(BaseModel):
    """Response for an export operation."""

    job_id: str = Field(..., description="Export job identifier")
    status: str = Field(..., description="Job status: pending, processing, completed, failed")
    format: str = Field(..., description="Export format")
    glossary_id: str = Field(..., description="Glossary being exported")
    created_at: datetime = Field(..., description="Job creation timestamp")
    completed_at: Optional[datetime] = Field(None, description="Completion timestamp")
    download_url: Optional[str] = Field(None, description="Download URL when completed")
    error: Optional[str] = Field(None, description="Error message if failed")


class ExportResultResponse(BaseModel):
    """Response with export result details."""

    success: bool = Field(..., description="Whether export succeeded")
    format: str = Field(..., description="Export format")
    content_type: str = Field(..., description="MIME type")
    filename: str = Field(..., description="Suggested filename")
    content_size: int = Field(..., description="Content size in bytes")
    errors: List[str] = Field(default_factory=list, description="Error messages")
    warnings: List[str] = Field(default_factory=list, description="Warning messages")
    stats: Dict[str, int] = Field(default_factory=dict, description="Export statistics")


class ValidationErrorResponse(BaseModel):
    """Response for validation errors."""

    detail: str = Field(..., description="Error summary")
    errors: List[Dict[str, str]] = Field(..., description="Validation errors")


class ErrorResponse(BaseModel):
    """Generic error response."""

    detail: str = Field(..., description="Error message")
    error_type: str = Field(..., description="Error type identifier")
