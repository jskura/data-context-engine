"""
SDP Infotype to TagCategory taxonomy mapping.

Maps Google Cloud DLP/SDP infotype identifiers to our internal
TagCategory enum values. An infotype can map to multiple categories
(e.g., CREDIT_CARD_NUMBER maps to both PII and FINANCIAL).
"""

from typing import List
from .models import TagCategory

# SDP infotype -> list of TagCategory mappings
SDP_INFOTYPE_MAPPING: dict[str, List[TagCategory]] = {
    # PII - Directly identifiable
    "EMAIL_ADDRESS": [TagCategory.PII],
    "PHONE_NUMBER": [TagCategory.PII],
    "PERSON_NAME": [TagCategory.PII],
    "FIRST_NAME": [TagCategory.PII],
    "LAST_NAME": [TagCategory.PII],
    "STREET_ADDRESS": [TagCategory.PII],
    "IP_ADDRESS": [TagCategory.PII],
    "DATE_OF_BIRTH": [TagCategory.PII],
    "AGE": [TagCategory.PII],
    "GENDER": [TagCategory.PII],
    "ETHNIC_GROUP": [TagCategory.PII, TagCategory.SENSITIVITY],

    # PII + Financial
    "CREDIT_CARD_NUMBER": [TagCategory.PII, TagCategory.FINANCIAL],
    "CREDIT_CARD_TRACK_NUMBER": [TagCategory.PII, TagCategory.FINANCIAL],

    # PII + Compliance
    "US_SOCIAL_SECURITY_NUMBER": [TagCategory.PII, TagCategory.COMPLIANCE],
    "PASSPORT": [TagCategory.PII, TagCategory.COMPLIANCE],
    "DRIVER_LICENSE_NUMBER": [TagCategory.PII, TagCategory.COMPLIANCE],
    "MEDICAL_RECORD_NUMBER": [TagCategory.PII, TagCategory.COMPLIANCE],

    # Financial
    "IBAN_CODE": [TagCategory.FINANCIAL],
    "SWIFT_CODE": [TagCategory.FINANCIAL],
    "FINANCIAL_ACCOUNT_NUMBER": [TagCategory.FINANCIAL],

    # Financial + Compliance
    "US_EMPLOYER_IDENTIFICATION_NUMBER": [TagCategory.FINANCIAL, TagCategory.COMPLIANCE],
    "US_INDIVIDUAL_TAXPAYER_IDENTIFICATION_NUMBER": [TagCategory.FINANCIAL, TagCategory.COMPLIANCE],

    # Sensitivity catch-all
    "GENERIC_PII": [TagCategory.SENSITIVITY],
    "LOCATION": [TagCategory.SENSITIVITY],
}


def map_infotype_to_categories(infotype: str) -> List[TagCategory]:
    """
    Map an SDP infotype string to tag categories.

    Args:
        infotype: SDP infotype identifier (e.g., "EMAIL_ADDRESS")

    Returns:
        List of TagCategory values. Returns [SENSITIVITY] for unknown infotypes.
    """
    return SDP_INFOTYPE_MAPPING.get(
        infotype.upper(),
        [TagCategory.SENSITIVITY],  # Default for unknown infotypes
    )
