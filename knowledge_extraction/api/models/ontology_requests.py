"""
Request models for the Ontology Editor API.

This module defines Pydantic models for validating and parsing API request
parameters for ontology CRUD and export operations.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
import re


# ID pattern: lowercase alphanumeric with hyphens
ID_PATTERN = re.compile(r'^[a-z0-9][a-z0-9-]*[a-z0-9]$|^[a-z0-9]$')


class CreateGlossaryRequest(BaseModel):
    """Request to create a new glossary."""

    id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique identifier (lowercase alphanumeric with hyphens)"
    )
    display_name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Human-readable name"
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Short description"
    )
    overview: Optional[str] = Field(
        None,
        max_length=122880,
        description="Rich text overview (max 120KB)"
    )

    @field_validator('id')
    @classmethod
    def validate_id(cls, v: str) -> str:
        v = v.lower()
        if not ID_PATTERN.match(v):
            raise ValueError('ID must be lowercase alphanumeric with hyphens, cannot start/end with hyphen')
        return v


class UpdateGlossaryRequest(BaseModel):
    """Request to update an existing glossary."""

    display_name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=200,
        description="New display name"
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="New description"
    )
    overview: Optional[str] = Field(
        None,
        max_length=122880,
        description="New overview"
    )
    expected_version: Optional[int] = Field(
        None,
        ge=1,
        description="Expected version for optimistic locking"
    )


class CreateCategoryRequest(BaseModel):
    """Request to create a new category."""

    id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique identifier"
    )
    display_name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Human-readable name"
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Short description"
    )
    overview: Optional[str] = Field(
        None,
        max_length=122880,
        description="Rich text overview"
    )
    parent_category_id: Optional[str] = Field(
        None,
        max_length=100,
        description="Parent category ID for nesting"
    )
    contacts: Optional[List[Dict[str, str]]] = Field(
        default_factory=list,
        description="Contact information"
    )

    @field_validator('id')
    @classmethod
    def validate_id(cls, v: str) -> str:
        v = v.lower()
        if not ID_PATTERN.match(v):
            raise ValueError('ID must be lowercase alphanumeric with hyphens')
        return v


class UpdateCategoryRequest(BaseModel):
    """Request to update an existing category."""

    display_name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=200
    )
    description: Optional[str] = Field(
        None,
        max_length=1000
    )
    overview: Optional[str] = Field(
        None,
        max_length=122880
    )
    contacts: Optional[List[Dict[str, str]]] = None
    expected_version: Optional[int] = Field(
        None,
        ge=1
    )


class MoveCategoryRequest(BaseModel):
    """Request to move a category to a new parent."""

    new_parent_id: Optional[str] = Field(
        None,
        max_length=100,
        description="New parent category ID (null = move to glossary root)"
    )


class CreateTermRequest(BaseModel):
    """Request to create a new term."""

    id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique identifier"
    )
    display_name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Human-readable name"
    )
    description: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Definition (required)"
    )
    abbreviation: Optional[str] = Field(
        None,
        max_length=50,
        description="Short form (e.g., 'CLV')"
    )
    overview: Optional[str] = Field(
        None,
        max_length=122880,
        description="Rich text overview"
    )
    category_id: Optional[str] = Field(
        None,
        max_length=100,
        description="Parent category ID"
    )
    contacts: Optional[List[Dict[str, str]]] = Field(
        default_factory=list,
        description="Contact information"
    )

    @field_validator('id')
    @classmethod
    def validate_id(cls, v: str) -> str:
        v = v.lower()
        if not ID_PATTERN.match(v):
            raise ValueError('ID must be lowercase alphanumeric with hyphens')
        return v


class UpdateTermRequest(BaseModel):
    """Request to update an existing term."""

    display_name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=200
    )
    description: Optional[str] = Field(
        None,
        min_length=1,
        max_length=5000
    )
    abbreviation: Optional[str] = Field(
        None,
        max_length=50
    )
    overview: Optional[str] = Field(
        None,
        max_length=122880
    )
    contacts: Optional[List[Dict[str, str]]] = None
    expected_version: Optional[int] = Field(
        None,
        ge=1
    )


class AddSynonymRequest(BaseModel):
    """Request to add a synonym relationship."""

    target_term_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="ID of the synonym term"
    )


class AddRelatedTermRequest(BaseModel):
    """Request to add a related term relationship."""

    target_term_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="ID of the related term"
    )


class AddDefinitionLinkRequest(BaseModel):
    """Request to link a term to a data asset."""

    asset_id: str = Field(
        ...,
        min_length=1,
        description="Canonical ID of the data asset"
    )


class ExportRequest(BaseModel):
    """Request to export a glossary."""

    format: str = Field(
        ...,
        pattern=r'^(yaml|json|dataplex|skos)$',
        description="Export format: yaml, json, dataplex, or skos"
    )
    options: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Format-specific export options"
    )

    # Format-specific options documented:
    # yaml/json:
    #   - include_relationships: bool (default: true)
    #   - include_definitions: bool (default: true)
    #   - include_metadata: bool (default: false)
    #   - flatten: bool (default: false)
    #
    # dataplex:
    #   - project_id: str (required)
    #   - location: str (required)
    #   - glossary_id: str (optional, uses source ID)
    #   - include_overview: bool (default: true)
    #   - include_contacts: bool (default: true)
    #
    # skos:
    #   - base_uri: str (required)
    #   - format: str (turtle, xml, json-ld, n3, nt) (default: turtle)
    #   - include_scheme: bool (default: true)
    #   - include_hierarchy: bool (default: true)
    #   - include_metadata: bool (default: false)
