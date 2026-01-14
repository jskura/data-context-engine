"""
Ontology Hierarchy Structure for Rich Test Dataset.

This module defines the 3+ level hierarchy for all business terms:
- Level 0: Business Domain (root)
- Level 1: Major Category
- Level 2: Subcategory
- Level 3: Specific Term/Variant

The hierarchy enables:
- Hierarchical navigation (drill down from domain to specific term)
- Parent-child relationship traversal
- Ontology exploration and discovery
"""

from typing import Dict, List, Optional
from .models import Domain


# =============================================================================
# HIERARCHY STRUCTURE
# =============================================================================

ONTOLOGY_HIERARCHY = {
    "FINANCE": {
        "level": 0,
        "name": "Finance",
        "description": "Financial metrics, accounting, and business performance",
        "children": {
            "Revenue": {
                "level": 1,
                "description": "Income and revenue metrics",
                "children": {
                    "Gross Revenue": {
                        "level": 2,
                        "term_id": "term:revenue",
                        "interpretation": "Gross Revenue"
                    },
                    "Net Revenue": {
                        "level": 2,
                        "term_id": "term:revenue",
                        "interpretation": "Net Revenue"
                    },
                    "Recurring Revenue": {
                        "level": 2,
                        "description": "Subscription-based predictable revenue",
                        "children": {
                            "MRR": {
                                "level": 3,
                                "term_id": "term:revenue",
                                "interpretation": "Monthly Recurring Revenue (MRR)"
                            },
                            "ARR": {
                                "level": 3,
                                "term_id": "term:revenue",
                                "interpretation": "Annual Recurring Revenue (ARR)"
                            }
                        }
                    },
                    "Recognized Revenue": {
                        "level": 2,
                        "term_id": "term:revenue",
                        "interpretation": "Recognized Revenue",
                        "description": "GAAP/IFRS compliant revenue recognition"
                    },
                    "One-time Revenue": {
                        "level": 2,
                        "description": "Non-recurring revenue"
                    }
                }
            },
            "Cost": {
                "level": 1,
                "description": "Business expenses and costs",
                "children": {
                    "COGS": {
                        "level": 2,
                        "term_id": "term:cost",
                        "interpretation": "Cost of Goods Sold (COGS)"
                    },
                    "Operating Expenses": {
                        "level": 2,
                        "term_id": "term:cost",
                        "interpretation": "Operating Expenses (OPEX)",
                        "children": {
                            "Salaries": {"level": 3},
                            "Infrastructure": {"level": 3},
                            "Marketing": {"level": 3}
                        }
                    },
                    "Customer Acquisition": {
                        "level": 2,
                        "term_id": "term:cost",
                        "interpretation": "Customer Acquisition Cost (CAC)"
                    },
                    "Fully Loaded Cost": {
                        "level": 2,
                        "term_id": "term:cost",
                        "interpretation": "Fully Loaded Cost"
                    }
                }
            },
            "Margin": {
                "level": 1,
                "description": "Profitability ratios",
                "children": {
                    "Gross Margin": {
                        "level": 2,
                        "term_id": "term:margin",
                        "interpretation": "Gross Margin"
                    },
                    "Net Margin": {
                        "level": 2,
                        "term_id": "term:margin",
                        "interpretation": "Net Margin"
                    },
                    "Contribution Margin": {
                        "level": 2,
                        "term_id": "term:margin",
                        "interpretation": "Contribution Margin"
                    },
                    "EBITDA Margin": {
                        "level": 2,
                        "term_id": "term:margin",
                        "interpretation": "EBITDA Margin"
                    }
                }
            },
            "Profit": {
                "level": 1,
                "description": "Profit and earnings metrics",
                "children": {
                    "Gross Profit": {
                        "level": 2,
                        "term_id": "term:profit",
                        "interpretation": "Gross Profit"
                    },
                    "Operating Profit": {
                        "level": 2,
                        "term_id": "term:profit",
                        "interpretation": "Operating Profit (EBIT)"
                    },
                    "Net Income": {
                        "level": 2,
                        "term_id": "term:profit",
                        "interpretation": "Net Income"
                    },
                    "EBITDA": {
                        "level": 2,
                        "term_id": "term:profit",
                        "interpretation": "EBITDA"
                    }
                }
            },
            "Cash Flow": {
                "level": 1,
                "description": "Cash management metrics",
                "children": {
                    "Gross Burn": {
                        "level": 2,
                        "term_id": "term:burn",
                        "interpretation": "Gross Burn"
                    },
                    "Net Burn": {
                        "level": 2,
                        "term_id": "term:burn",
                        "interpretation": "Net Burn"
                    },
                    "Cash Burn Rate": {
                        "level": 2,
                        "term_id": "term:burn",
                        "interpretation": "Cash Burn Rate"
                    },
                    "Runway": {
                        "level": 2,
                        "description": "Months of cash remaining"
                    }
                }
            },
            "Bookings": {
                "level": 1,
                "description": "Contract value metrics",
                "children": {
                    "New Bookings": {
                        "level": 2,
                        "term_id": "term:bookings",
                        "interpretation": "New Bookings"
                    },
                    "TCV": {
                        "level": 2,
                        "term_id": "term:bookings",
                        "interpretation": "Total Contract Value (TCV)"
                    },
                    "ACV": {
                        "level": 2,
                        "term_id": "term:bookings",
                        "interpretation": "Annual Contract Value (ACV)"
                    }
                }
            }
        }
    },

    "CUSTOMER": {
        "level": 0,
        "name": "Customer",
        "description": "Customer identity, lifecycle, segmentation, and health",
        "children": {
            "Identity": {
                "level": 1,
                "description": "Customer identification and entities",
                "children": {
                    "Billing Account": {
                        "level": 2,
                        "term_id": "term:customer",
                        "interpretation": "Billing Account"
                    },
                    "Organization": {
                        "level": 2,
                        "term_id": "term:customer",
                        "interpretation": "Organization"
                    },
                    "User": {
                        "level": 2,
                        "term_id": "term:customer",
                        "interpretation": "Active User"
                    },
                    "Contact": {
                        "level": 2,
                        "description": "Individual contact person"
                    }
                }
            },
            "Lifecycle": {
                "level": 1,
                "description": "Customer journey stages",
                "children": {
                    "Lead": {
                        "level": 2,
                        "description": "Prospective customer"
                    },
                    "Opportunity": {
                        "level": 2,
                        "description": "Qualified sales opportunity"
                    },
                    "New Customer": {
                        "level": 2,
                        "term_id": "term:new_customer",
                        "children": {
                            "New This Period": {
                                "level": 3,
                                "interpretation": "New This Period"
                            },
                            "First-time Purchaser": {
                                "level": 3,
                                "interpretation": "First-time Purchaser"
                            },
                            "Reactivated": {
                                "level": 3,
                                "interpretation": "Reactivated"
                            }
                        }
                    },
                    "Active Customer": {
                        "level": 2,
                        "term_id": "term:active",
                        "children": {
                            "Has Subscription": {
                                "level": 3,
                                "interpretation": "Has Active Subscription"
                            },
                            "Recent Login": {
                                "level": 3,
                                "interpretation": "Recent Login (30 days)"
                            },
                            "Recent Purchase": {
                                "level": 3,
                                "interpretation": "Recent Purchase (90 days)"
                            }
                        }
                    },
                    "Churned": {
                        "level": 2,
                        "description": "Lost customer"
                    }
                }
            },
            "Retention": {
                "level": 1,
                "description": "Customer retention and churn metrics",
                "children": {
                    "Churn": {
                        "level": 2,
                        "term_id": "term:churn",
                        "children": {
                            "Logo Churn": {
                                "level": 3,
                                "interpretation": "Logo Churn"
                            },
                            "Revenue Churn": {
                                "level": 3,
                                "interpretation": "Revenue Churn (Gross)"
                            },
                            "Net Revenue Churn": {
                                "level": 3,
                                "interpretation": "Net Revenue Churn"
                            }
                        }
                    },
                    "Retention Rate": {
                        "level": 2,
                        "term_id": "term:retention",
                        "children": {
                            "Logo Retention": {
                                "level": 3,
                                "interpretation": "Logo Retention"
                            },
                            "Gross Revenue Retention": {
                                "level": 3,
                                "interpretation": "Gross Revenue Retention"
                            },
                            "Net Dollar Retention": {
                                "level": 3,
                                "interpretation": "Net Dollar Retention (NDR)"
                            }
                        }
                    }
                }
            },
            "Segmentation": {
                "level": 1,
                "description": "Customer grouping and classification",
                "children": {
                    "By Size": {
                        "level": 2,
                        "term_id": "term:segment",
                        "interpretation": "By Size (SMB/Enterprise)",
                        "children": {
                            "Startup": {"level": 3},
                            "SMB": {"level": 3},
                            "Mid-Market": {"level": 3},
                            "Enterprise": {"level": 3}
                        }
                    },
                    "By Industry": {
                        "level": 2,
                        "term_id": "term:segment",
                        "interpretation": "By Industry"
                    },
                    "By Geography": {
                        "level": 2,
                        "term_id": "term:segment",
                        "interpretation": "By Geography"
                    },
                    "By Value": {
                        "level": 2,
                        "term_id": "term:segment",
                        "interpretation": "By Value (High/Med/Low)",
                        "children": {
                            "High Value": {"level": 3},
                            "Medium Value": {"level": 3},
                            "Low Value": {"level": 3}
                        }
                    }
                }
            },
            "Health": {
                "level": 1,
                "description": "Customer health and satisfaction",
                "children": {
                    "Lifetime Value": {
                        "level": 2,
                        "term_id": "term:ltv",
                        "children": {
                            "Simple LTV": {
                                "level": 3,
                                "interpretation": "Simple LTV"
                            },
                            "Predicted LTV": {
                                "level": 3,
                                "interpretation": "Predicted LTV"
                            },
                            "Cohort LTV": {
                                "level": 3,
                                "interpretation": "Cohort LTV"
                            }
                        }
                    },
                    "Health Score": {
                        "level": 2,
                        "description": "Composite health indicator"
                    },
                    "Risk Score": {
                        "level": 2,
                        "description": "Churn risk prediction"
                    }
                }
            }
        }
    },

    "PRODUCT": {
        "level": 0,
        "name": "Product",
        "description": "Product catalog, usage, adoption, and engagement",
        "children": {
            "Catalog": {
                "level": 1,
                "description": "Product inventory and offerings",
                "children": {
                    "Product Line": {
                        "level": 2,
                        "term_id": "term:product",
                        "interpretation": "Product Line"
                    },
                    "SKU": {
                        "level": 2,
                        "term_id": "term:product",
                        "interpretation": "SKU (Product)"
                    },
                    "Plan/Tier": {
                        "level": 2,
                        "term_id": "term:product",
                        "interpretation": "Plan/Tier"
                    },
                    "Module": {
                        "level": 2,
                        "term_id": "term:product",
                        "interpretation": "Module/Add-on"
                    }
                }
            },
            "Features": {
                "level": 1,
                "description": "Product features and capabilities",
                "children": {
                    "Core Features": {
                        "level": 2,
                        "description": "Essential product functionality"
                    },
                    "Add-ons": {
                        "level": 2,
                        "description": "Optional feature modules"
                    }
                }
            },
            "Usage": {
                "level": 1,
                "description": "Product usage patterns",
                "children": {
                    "API Usage": {
                        "level": 2,
                        "term_id": "term:usage",
                        "interpretation": "API Calls"
                    },
                    "Feature Usage": {
                        "level": 2,
                        "term_id": "term:usage",
                        "interpretation": "Feature Usage"
                    },
                    "Sessions": {
                        "level": 2,
                        "term_id": "term:usage",
                        "interpretation": "Session Count"
                    },
                    "Storage": {
                        "level": 2,
                        "term_id": "term:usage",
                        "interpretation": "Storage"
                    },
                    "Seat Utilization": {
                        "level": 2,
                        "term_id": "term:usage",
                        "interpretation": "Seat Utilization"
                    }
                }
            },
            "Adoption": {
                "level": 1,
                "description": "Product and feature adoption metrics",
                "children": {
                    "Feature Adoption": {
                        "level": 2,
                        "term_id": "term:adoption",
                        "interpretation": "Feature Adoption"
                    },
                    "Product Adoption": {
                        "level": 2,
                        "term_id": "term:adoption",
                        "interpretation": "Product Adoption"
                    },
                    "Plan Adoption": {
                        "level": 2,
                        "term_id": "term:adoption",
                        "interpretation": "Plan Adoption"
                    }
                }
            },
            "Engagement": {
                "level": 1,
                "description": "User engagement and activity",
                "children": {
                    "Login Frequency": {
                        "level": 2,
                        "term_id": "term:engagement",
                        "interpretation": "Login Frequency"
                    },
                    "Feature Touches": {
                        "level": 2,
                        "term_id": "term:engagement",
                        "interpretation": "Feature Touches"
                    },
                    "Time Spent": {
                        "level": 2,
                        "term_id": "term:engagement",
                        "interpretation": "Time Spent"
                    },
                    "Actions Per Session": {
                        "level": 2,
                        "term_id": "term:engagement",
                        "interpretation": "Actions Per Session"
                    }
                }
            },
            "Conversion": {
                "level": 1,
                "description": "User conversion and upgrades",
                "children": {
                    "Free to Paid": {
                        "level": 2,
                        "term_id": "term:conversion",
                        "interpretation": "Free to Paid"
                    },
                    "Trial to Paid": {
                        "level": 2,
                        "term_id": "term:conversion",
                        "interpretation": "Trial to Paid"
                    },
                    "Tier Upgrade": {
                        "level": 2,
                        "term_id": "term:conversion",
                        "interpretation": "Tier Upgrade"
                    }
                }
            }
        }
    },

    "OPERATIONS": {
        "level": 0,
        "name": "Operations",
        "description": "Support, fulfillment, and operational metrics",
        "children": {
            "Support": {
                "level": 1,
                "description": "Customer support metrics",
                "children": {
                    "Tickets": {
                        "level": 2,
                        "term_id": "term:ticket",
                        "children": {
                            "All Tickets": {
                                "level": 3,
                                "interpretation": "All Tickets"
                            },
                            "Open Tickets": {
                                "level": 3,
                                "interpretation": "Open Tickets"
                            },
                            "Resolved Tickets": {
                                "level": 3,
                                "interpretation": "Resolved Tickets"
                            }
                        }
                    },
                    "Response Time": {
                        "level": 2,
                        "term_id": "term:response_time",
                        "children": {
                            "First Response": {
                                "level": 3,
                                "interpretation": "First Response Time"
                            },
                            "Average Response": {
                                "level": 3,
                                "interpretation": "Average Response Time"
                            },
                            "Time to Resolution": {
                                "level": 3,
                                "interpretation": "Time to Resolution"
                            }
                        }
                    },
                    "Satisfaction": {
                        "level": 2,
                        "term_id": "term:satisfaction",
                        "children": {
                            "CSAT": {
                                "level": 3,
                                "interpretation": "CSAT Score"
                            },
                            "NPS": {
                                "level": 3,
                                "interpretation": "Net Promoter Score (NPS)"
                            },
                            "CES": {
                                "level": 3,
                                "interpretation": "Customer Effort Score (CES)"
                            }
                        }
                    }
                }
            },
            "Fulfillment": {
                "level": 1,
                "description": "Order and delivery operations",
                "children": {
                    "Orders": {
                        "level": 2,
                        "description": "Order processing"
                    },
                    "Shipping": {
                        "level": 2,
                        "description": "Delivery logistics"
                    },
                    "Returns": {
                        "level": 2,
                        "description": "Return processing"
                    }
                }
            },
            "Infrastructure": {
                "level": 1,
                "description": "System performance and reliability",
                "children": {
                    "Uptime": {
                        "level": 2,
                        "description": "System availability percentage"
                    },
                    "Latency": {
                        "level": 2,
                        "description": "Response time performance"
                    },
                    "Capacity": {
                        "level": 2,
                        "description": "System capacity utilization"
                    }
                }
            }
        }
    },

    "TEMPORAL": {
        "level": 0,
        "name": "Temporal",
        "description": "Time periods and temporal concepts",
        "children": {
            "Absolute Periods": {
                "level": 1,
                "description": "Fixed time periods",
                "children": {
                    "Year": {
                        "level": 2,
                        "term_id": "term:year",
                        "children": {
                            "Calendar Year": {
                                "level": 3,
                                "interpretation": "Calendar Year"
                            },
                            "Fiscal Year": {
                                "level": 3,
                                "interpretation": "Fiscal Year"
                            }
                        }
                    },
                    "Quarter": {
                        "level": 2,
                        "term_id": "term:quarter",
                        "children": {
                            "Calendar Quarter": {
                                "level": 3,
                                "interpretation": "Calendar Quarter"
                            },
                            "Fiscal Quarter": {
                                "level": 3,
                                "interpretation": "Fiscal Quarter"
                            }
                        }
                    },
                    "Month": {
                        "level": 2,
                        "term_id": "term:month",
                        "children": {
                            "Calendar Month": {
                                "level": 3,
                                "interpretation": "Previous Calendar Month"
                            },
                            "Closed Month": {
                                "level": 3,
                                "interpretation": "Closed Month"
                            }
                        }
                    }
                }
            },
            "Relative Periods": {
                "level": 1,
                "description": "Relative time references",
                "children": {
                    "Current": {
                        "level": 2,
                        "term_id": "term:current",
                        "children": {
                            "Period-to-Date": {
                                "level": 3,
                                "interpretation": "Period-to-Date"
                            },
                            "Rolling Window": {
                                "level": 3,
                                "interpretation": "Rolling Window"
                            }
                        }
                    },
                    "Last": {
                        "level": 2,
                        "term_id": "term:last",
                        "children": {
                            "Complete Period": {
                                "level": 3,
                                "interpretation": "Most Recent Complete Period"
                            },
                            "Trailing N Days": {
                                "level": 3,
                                "interpretation": "Trailing N Days"
                            }
                        }
                    }
                }
            },
            "Rolling Windows": {
                "level": 1,
                "description": "Trailing time periods",
                "children": {
                    "Trailing 12 Months": {
                        "level": 2,
                        "description": "Last 12 months"
                    },
                    "Trailing Quarter": {
                        "level": 2,
                        "description": "Last 90 days"
                    },
                    "Last 30 Days": {
                        "level": 2,
                        "description": "Rolling 30-day window"
                    }
                }
            }
        }
    }
}


# =============================================================================
# HIERARCHY NAVIGATION FUNCTIONS
# =============================================================================

def get_domain_children(domain: str) -> Dict:
    """Get all children of a domain."""
    return ONTOLOGY_HIERARCHY.get(domain, {}).get("children", {})


def get_path_to_term(term_id: str) -> List[str]:
    """
    Get the hierarchical path to a specific term.

    Returns: List of names from domain to term (e.g., ['Finance', 'Revenue', 'Recurring Revenue', 'MRR'])
    """
    def search_hierarchy(node: Dict, path: List[str]) -> Optional[List[str]]:
        if isinstance(node, dict):
            if node.get("term_id") == term_id:
                return path

            children = node.get("children", {})
            for child_name, child_node in children.items():
                result = search_hierarchy(child_node, path + [child_name])
                if result:
                    return result
        return None

    for domain_name, domain_node in ONTOLOGY_HIERARCHY.items():
        result = search_hierarchy(domain_node, [domain_name])
        if result:
            return result

    return []


def get_siblings(term_id: str) -> List[Dict]:
    """Get all sibling terms at the same level."""
    path = get_path_to_term(term_id)
    if len(path) < 2:
        return []

    # Navigate to parent and get all children
    parent_path = path[:-1]
    current = ONTOLOGY_HIERARCHY
    for segment in parent_path:
        if isinstance(current, dict):
            current = current.get(segment, {}).get("children", {})

    siblings = []
    if isinstance(current, dict):
        for name, node in current.items():
            if isinstance(node, dict) and node.get("term_id"):
                siblings.append({
                    "name": name,
                    "term_id": node["term_id"],
                    "interpretation": node.get("interpretation")
                })

    return siblings


def get_descendants(node_path: List[str]) -> List[Dict]:
    """Get all descendant terms from a node."""
    current = ONTOLOGY_HIERARCHY
    for segment in node_path:
        if isinstance(current, dict):
            current = current.get(segment, {})
            if "children" in current:
                current = current["children"]

    descendants = []

    def collect_terms(node: Dict, path: List[str]):
        if isinstance(node, dict):
            if node.get("term_id"):
                descendants.append({
                    "path": path,
                    "term_id": node["term_id"],
                    "interpretation": node.get("interpretation"),
                    "level": node.get("level")
                })

            children = node.get("children", {})
            for child_name, child_node in children.items():
                collect_terms(child_node, path + [child_name])

    collect_terms(current, node_path)
    return descendants


def get_hierarchy_depth() -> int:
    """Calculate maximum depth of hierarchy."""
    max_depth = 0

    def calculate_depth(node: Dict, current_depth: int):
        nonlocal max_depth
        if isinstance(node, dict):
            level = node.get("level", current_depth)
            max_depth = max(max_depth, level)

            children = node.get("children", {})
            for child in children.values():
                calculate_depth(child, current_depth + 1)

    for domain in ONTOLOGY_HIERARCHY.values():
        calculate_depth(domain, 0)

    return max_depth


def get_hierarchy_stats() -> Dict:
    """Get statistics about the hierarchy."""
    total_nodes = 0
    total_terms = 0
    max_depth = 0
    nodes_by_level = {0: 0, 1: 0, 2: 0, 3: 0}

    def count_nodes(node: Dict):
        nonlocal total_nodes, total_terms, max_depth
        if isinstance(node, dict):
            total_nodes += 1
            level = node.get("level", 0)
            max_depth = max(max_depth, level)
            nodes_by_level[level] = nodes_by_level.get(level, 0) + 1

            if node.get("term_id"):
                total_terms += 1

            children = node.get("children", {})
            for child in children.values():
                count_nodes(child)

    for domain in ONTOLOGY_HIERARCHY.values():
        count_nodes(domain)

    return {
        "total_nodes": total_nodes,
        "total_terms": total_terms,
        "max_depth": max_depth,
        "nodes_by_level": nodes_by_level,
        "domains": len(ONTOLOGY_HIERARCHY)
    }


# Print hierarchy statistics
if __name__ == "__main__":
    stats = get_hierarchy_stats()
    print("Ontology Hierarchy Statistics:")
    print(f"  Total nodes: {stats['total_nodes']}")
    print(f"  Total terms with mappings: {stats['total_terms']}")
    print(f"  Maximum depth: {stats['max_depth']}")
    print(f"  Domains (level 0): {stats['domains']}")
    print(f"  Categories (level 1): {stats['nodes_by_level'].get(1, 0)}")
    print(f"  Subcategories (level 2): {stats['nodes_by_level'].get(2, 0)}")
    print(f"  Variants (level 3): {stats['nodes_by_level'].get(3, 0)}")
