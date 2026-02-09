"""
SaaS Source Data Generators

Generators for the 15 BigQuery source tables across 4 systems:
Salesforce (4), Stripe (4), Segment (4), Zendesk (3).

All generators share a common SharedIdentityPool for cross-system consistency.
"""

from .shared_identity import SharedIdentityPool, Company, Person, Agent

from .salesforce import (
    SfdcAccountGenerator,
    SfdcContactGenerator,
    SfdcOpportunityGenerator,
    SfdcActivityGenerator,
)

from .stripe import (
    StripeCustomerGenerator,
    StripeSubscriptionGenerator,
    StripeInvoiceGenerator,
    StripeChargeGenerator,
)

from .segment import (
    SegmentUserGenerator,
    SegmentIdentifyGenerator,
    SegmentTrackGenerator,
    SegmentPageGenerator,
)

from .zendesk import (
    ZendeskUserGenerator,
    ZendeskTicketGenerator,
    ZendeskSatisfactionGenerator,
)

__all__ = [
    # Identity
    "SharedIdentityPool", "Company", "Person", "Agent",
    # Salesforce
    "SfdcAccountGenerator", "SfdcContactGenerator",
    "SfdcOpportunityGenerator", "SfdcActivityGenerator",
    # Stripe
    "StripeCustomerGenerator", "StripeSubscriptionGenerator",
    "StripeInvoiceGenerator", "StripeChargeGenerator",
    # Segment
    "SegmentUserGenerator", "SegmentIdentifyGenerator",
    "SegmentTrackGenerator", "SegmentPageGenerator",
    # Zendesk
    "ZendeskUserGenerator", "ZendeskTicketGenerator",
    "ZendeskSatisfactionGenerator",
]
