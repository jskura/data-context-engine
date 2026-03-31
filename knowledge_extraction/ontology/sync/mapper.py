"""
Maps Ontology Editor entities to Dataplex API request bodies.

Handles the description auto-split: if a description exceeds 1KB,
the first portion (split at sentence boundary) becomes the Dataplex
description ("gist"), and the full text goes into the overview aspect
("read more").
"""

from typing import Any, Dict, List, Optional, Tuple

from ..models import OntologyCategory, OntologyTerm
from .models import SyncConfig


# Dataplex entry type constants
GLOSSARY_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary"
CATEGORY_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary-category"
TERM_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary-term"

# Aspect type constants
GLOSSARY_ASPECT = "dataplex-types.global.glossary-aspect"
CATEGORY_ASPECT = "dataplex-types.global.glossary-category-aspect"
TERM_ASPECT = "dataplex-types.global.glossary-term-aspect"
OVERVIEW_ASPECT = "dataplex-types.global.overview"
CONTACTS_ASPECT = "dataplex-types.global.contacts"

MAX_DESCRIPTION_BYTES = 1000


def split_description(text: str, max_bytes: int = MAX_DESCRIPTION_BYTES) -> Tuple[str, Optional[str]]:
    """Split text at sentence boundary within max_bytes.

    Returns:
        (description, overview_or_none)
        - If text fits: (text, None)
        - If text > max_bytes: (gist, full_text)
    """
    if not text:
        return "", None

    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, None

    # Truncate at byte boundary safely
    truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")

    # Find last sentence boundary (". " pattern)
    last_period = truncated.rfind(". ")
    if last_period > 0:
        gist = truncated[: last_period + 1]
    else:
        # No sentence boundary — truncate with ellipsis
        gist = truncated.rstrip() + "\u2026"

    return gist, text


class DataplexMapper:
    """Maps Ontology Editor entities to Dataplex API request bodies."""

    def __init__(self, config: SyncConfig, dataplex_glossary_id: str):
        self._config = config
        self._dataplex_glossary_id = dataplex_glossary_id

    def term_to_entry(self, term: OntologyTerm) -> Tuple[str, str, Dict[str, Any]]:
        """Convert term to (entry_group, entry_id, entry_body).

        Returns:
            entry_group: Parent entry group path for POST URL
            entry_id: The entry ID suffix for the entryId query param
            entry_body: Full entry body dict for the API request
        """
        entry_name = self._config.build_entry_name(
            self._dataplex_glossary_id, "term", term.id
        )
        glossary_path = self._config.glossary_path(self._dataplex_glossary_id)

        # Description auto-split
        description_gist, overview_text = split_description(term.description or "")

        # Build parent entry reference
        if term.category_id:
            parent_entry = self._config.build_entry_name(
                self._dataplex_glossary_id, "category", term.category_id
            )
        else:
            parent_entry = self._config.build_entry_name(
                self._dataplex_glossary_id, "glossary", ""
            )

        aspects: Dict[str, Any] = {
            TERM_ASPECT: {"data": {}},
        }

        if term.abbreviation:
            aspects[TERM_ASPECT]["data"]["abbreviation"] = term.abbreviation

        # Use explicit overview if set, otherwise use auto-split overflow
        effective_overview = term.overview or overview_text
        if effective_overview:
            aspects[OVERVIEW_ASPECT] = {"data": {"content": effective_overview}}

        if term.contacts:
            aspects[CONTACTS_ASPECT] = {
                "data": {
                    "identities": [
                        {
                            "role": c.get("role", "steward"),
                            "name": c.get("name", ""),
                            "id": c.get("email", ""),
                        }
                        for c in term.contacts
                    ]
                }
            }

        entry_body = {
            "entryType": TERM_ENTRY_TYPE,
            "aspects": aspects,
            "parentEntry": parent_entry,
            "entrySource": {
                "resource": f"{glossary_path}/terms/{term.id}",
                "displayName": term.display_name,
                "description": description_gist,
            },
        }

        entry_group = self._config.entry_group_path()
        entry_id = f"{glossary_path}/terms/{term.id}"

        return entry_group, entry_id, entry_body

    def category_to_entry(self, category: OntologyCategory) -> Tuple[str, str, Dict[str, Any]]:
        """Convert category to (entry_group, entry_id, entry_body)."""
        glossary_path = self._config.glossary_path(self._dataplex_glossary_id)

        if category.parent_category_id:
            parent_entry = self._config.build_entry_name(
                self._dataplex_glossary_id, "category", category.parent_category_id
            )
        else:
            parent_entry = self._config.build_entry_name(
                self._dataplex_glossary_id, "glossary", ""
            )

        aspects: Dict[str, Any] = {
            CATEGORY_ASPECT: {"data": {}},
        }

        if category.overview:
            aspects[OVERVIEW_ASPECT] = {"data": {"content": category.overview}}

        if category.contacts:
            aspects[CONTACTS_ASPECT] = {
                "data": {
                    "identities": [
                        {
                            "role": c.get("role", "steward"),
                            "name": c.get("name", ""),
                            "id": c.get("email", ""),
                        }
                        for c in category.contacts
                    ]
                }
            }

        entry_body = {
            "entryType": CATEGORY_ENTRY_TYPE,
            "aspects": aspects,
            "parentEntry": parent_entry,
            "entrySource": {
                "resource": f"{glossary_path}/categories/{category.id}",
                "displayName": category.display_name,
                "description": category.description or "",
            },
        }

        entry_group = self._config.entry_group_path()
        entry_id = f"{glossary_path}/categories/{category.id}"

        return entry_group, entry_id, entry_body

    def term_update_fields(self, term: OntologyTerm) -> Tuple[Dict[str, Any], List[str]]:
        """Build update body and updateMask for a PATCH request.

        Returns:
            (partial_body, update_mask_fields)
        """
        description_gist, overview_text = split_description(term.description or "")

        body: Dict[str, Any] = {
            "entrySource": {
                "displayName": term.display_name,
                "description": description_gist,
            },
        }
        mask = ["entrySource.displayName", "entrySource.description"]

        effective_overview = term.overview or overview_text
        if effective_overview:
            body["aspects"] = {
                OVERVIEW_ASPECT: {"data": {"content": effective_overview}},
            }
            mask.append(f"aspects.{OVERVIEW_ASPECT}")

        if term.abbreviation:
            body.setdefault("aspects", {})[TERM_ASPECT] = {
                "data": {"abbreviation": term.abbreviation}
            }
            mask.append(f"aspects.{TERM_ASPECT}")

        return body, mask
