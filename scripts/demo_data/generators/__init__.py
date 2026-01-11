"""
Data Generator Modules for BigQuery Demo Tables

Each module provides a generator class that creates DataFrames
for loading into BigQuery tables.

Generator Categories:
    Core Generators:
        - CustomerGenerator: Customer master data
        - ProductGenerator: Product catalog
        - OrderGenerator, OrderItemGenerator, PaymentGenerator: Order data
        - SubscriptionGenerator: SaaS subscription data

    Support Generators:
        - TicketGenerator: Support tickets
        - TicketEventGenerator: Ticket lifecycle events (tbl_ticket_ev)
        - NPSResponseGenerator: NPS survey responses
        - SubscriptionEventGenerator: Subscription events (tbl_sub_evt)

    Bridge/Crossref Generators:
        - ProductCategoryBridgeGenerator: Product-category mapping (xref_p2c)
        - CustomerSegmentBridgeGenerator: Customer-segment mapping (xref_cust_seg)
        - SubscriptionPlanBridgeGenerator: Subscription-plan history (xref_sub_plan)

    Lookup Generators:
        - CategoryGenerator: Product categories (lkp_categories)
        - CountryGenerator: Country reference (lkp_countries)
        - SegmentGenerator: Customer segments (lkp_segments)
        - PlanGenerator: Subscription plans (raw_plans)

    Red Herring Generators:
        - DeprecatedLTVGenerator: Deprecated LTV calc (dm_ltv_calc_v2)
        - CustomerBackupGenerator: Old customer backup (tmp_cust_bkup)
        - ArchivedCustomerGenerator: Archived customers (raw_customers_archive)
"""

# Core generators
from .customers import CustomerGenerator
from .products import ProductGenerator
from .orders import OrderGenerator, OrderItemGenerator, PaymentGenerator
from .subscriptions import SubscriptionGenerator

# Support generators
from .support import (
    TicketGenerator,
    TicketEventGenerator,
    NPSResponseGenerator,
    SubscriptionEventGenerator,
)

# Bridge/crossref generators
from .bridge import (
    ProductCategoryBridgeGenerator,
    CustomerSegmentBridgeGenerator,
    SubscriptionPlanBridgeGenerator,
)

# Lookup generators
from .lookup import (
    CategoryGenerator,
    CountryGenerator,
    SegmentGenerator,
    PlanGenerator,
)

# Red herring generators
from .red_herrings import (
    DeprecatedLTVGenerator,
    CustomerBackupGenerator,
    ArchivedCustomerGenerator,
)

__all__ = [
    # Core
    "CustomerGenerator",
    "ProductGenerator",
    "OrderGenerator",
    "OrderItemGenerator",
    "PaymentGenerator",
    "SubscriptionGenerator",
    # Support
    "TicketGenerator",
    "TicketEventGenerator",
    "NPSResponseGenerator",
    "SubscriptionEventGenerator",
    # Bridge
    "ProductCategoryBridgeGenerator",
    "CustomerSegmentBridgeGenerator",
    "SubscriptionPlanBridgeGenerator",
    # Lookup
    "CategoryGenerator",
    "CountryGenerator",
    "SegmentGenerator",
    "PlanGenerator",
    # Red herrings
    "DeprecatedLTVGenerator",
    "CustomerBackupGenerator",
    "ArchivedCustomerGenerator",
]
