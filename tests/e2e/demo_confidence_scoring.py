"""
End-to-End Demonstration: Confidence Scoring System

This script demonstrates the complete confidence scoring workflow for NL2SQL disambiguation.
Shows how the system handles various scenarios from low to high confidence.
"""

import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tests.fixtures.confidence_scoring import (
    ConfidenceScorer,
    QueryContext,
)


def create_simple_ontology():
    """Create a simplified ontology for demonstration."""
    return {
        "terms": {
            "revenue": {
                "term": "revenue",
                "definition": "Money received from business activities",
                "synonyms": ["sales", "income", "top line"],
                "interpretations": [
                    "fct_revenue.gross_amount",
                    "fct_net_revenue.net_amount",
                    "fct_mrr.mrr_amount",
                    "fct_arr.arr_value",
                    "fct_revenue_recognition.recognized_amount",
                ],
                "role_defaults": {
                    "FINANCE": "fct_revenue_recognition.recognized_amount",
                    "SALES": "fct_arr.arr_value",
                    "PRODUCT": "fct_revenue.gross_amount",
                },
            },
            "customer": {
                "term": "customer",
                "definition": "Business or individual who purchases products",
                "synonyms": ["client", "account", "org", "organization"],
                "interpretations": [
                    "dim_customers.customer_id",
                    "dim_accounts.account_id",
                ],
                "role_defaults": {
                    "SALES": "dim_accounts.account_id",
                    "OPERATIONS": "dim_customers.customer_id",
                },
            },
        }
    }


def print_section(title):
    """Print a section header."""
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80)


def print_result(result, term):
    """Print a confidence scoring result in a readable format."""
    print(f"\nTerm: '{term}'")
    print(f"Overall Confidence: {result.overall_confidence:.2f} ({result.overall_confidence*100:.0f}%)")
    print(f"Threshold: {result.threshold:.2f}")
    print(f"Decision: {'[X] ASK FOR CLARIFICATION' if result.should_clarify else '[OK] PROCEED'}")

    if not result.should_clarify and result.best_interpretation:
        print(f"Best Interpretation: {result.best_interpretation}")

    print(f"\nComponent Breakdown:")
    print(f"  * Ontology Match (40%):  {result.ontology_score.score:.2f} -> weighted: {result.ontology_score.weighted_score:.2f}")
    print(f"       {result.ontology_score.explanation}")
    print(f"  * User History (30%):    {result.history_score.score:.2f} -> weighted: {result.history_score.weighted_score:.2f}")
    print(f"       {result.history_score.explanation}")
    print(f"  * Context Fit (20%):     {result.context_score.score:.2f} -> weighted: {result.context_score.weighted_score:.2f}")
    print(f"       {result.context_score.explanation}")
    print(f"  * Role Default (10%):    {result.role_score.score:.2f} -> weighted: {result.role_score.weighted_score:.2f}")
    print(f"       {result.role_score.explanation}")

    print(f"\nExplanation: {result.explanation}")


def main():
    """Run the end-to-end demonstration."""
    print("""
================================================================================

                  CONFIDENCE SCORING SYSTEM
             End-to-End Demonstration for NL2SQL

  Algorithm: Confidence = (Ontology x 0.4) + (History x 0.3) +
                          (Context x 0.2) + (Role x 0.1)

  Threshold: >= 0.60 -> Proceed | < 0.60 -> Ask for Clarification

================================================================================
    """)

    # Setup
    ontology = create_simple_ontology()
    scorer = ConfidenceScorer(ontology, preferences={}, llm_client=None)

    # =========================================================================
    # SCENARIO 1: New User, No Context - LOW CONFIDENCE
    # =========================================================================
    print_section("SCENARIO 1: New User, No Context")
    print("User: 'What was our revenue last quarter?'")
    print("Context: New user, no role, no history, no table references")

    context1 = QueryContext(
        query="What was our revenue last quarter?",
        user_id="new_user_001",
    )

    result1 = scorer.score_term("revenue", context1, threshold=0.60)
    print_result(result1, "revenue")

    print(f"\n[*] Analysis:")
    print(f"   - Only ontology match provides signal (1.0 x 0.4 = 0.40)")
    print(f"   - No user preference, no context, no role information")
    print(f"   - Confidence: 0.40 < 0.60 threshold")
    print(f"   - Action: ASK USER which revenue type they mean")
    print(f"   - Options: Gross Revenue, Net Revenue, MRR, ARR, Recognized Revenue")

    # =========================================================================
    # SCENARIO 2: Finance User - MEDIUM CONFIDENCE
    # =========================================================================
    print_section("SCENARIO 2: Finance User with Role Default")
    print("User: 'What was our revenue last quarter?' [Role: FINANCE]")
    print("Context: Finance user, role provides default interpretation")

    context2 = QueryContext(
        query="What was our revenue last quarter?",
        user_id="finance_analyst",
        user_role="FINANCE",
    )

    result2 = scorer.score_term("revenue", context2, threshold=0.60)
    print_result(result2, "revenue")

    print(f"\n[*] Analysis:")
    print(f"   - Ontology match: 1.0 x 0.4 = 0.40")
    print(f"   - Role default (Finance -> Recognized Revenue): 0.75 x 0.1 = 0.08")
    print(f"   - Total: 0.48 < 0.60 threshold")
    print(f"   - Action: STILL ASK (but suggest Recognized Revenue as recommended option)")

    # =========================================================================
    # SCENARIO 3: User with Preference - HIGH CONFIDENCE
    # =========================================================================
    print_section("SCENARIO 3: User with Strong Preference")
    print("User: 'What was our revenue?' [Has previously chosen Net Revenue]")
    print("Context: User has used net_revenue 5 times before")

    # Store user preference
    for _ in range(5):
        scorer.history_scorer.store_preference(
            user_id="experienced_analyst",
            term="revenue",
            resolved_to="fct_net_revenue.net_amount",
            user_role="FINANCE",
        )

    context3 = QueryContext(
        query="What was our revenue?",
        user_id="experienced_analyst",
        user_role="FINANCE",
    )

    result3 = scorer.score_term("revenue", context3, threshold=0.60)
    print_result(result3, "revenue")

    print(f"\n[*] Analysis:")
    print(f"   - Ontology match: 1.0 x 0.4 = 0.40")
    print(f"   - User preference (5 uses): ~0.92 x 0.3 = 0.28")
    print(f"   - Role default: 0.75 x 0.1 = 0.08")
    print(f"   - Total: 0.76 > 0.60 threshold [OK]")
    print(f"   - Action: PROCEED with net_revenue (user's preference)")

    # =========================================================================
    # SCENARIO 4: All Signals Present - VERY HIGH CONFIDENCE
    # =========================================================================
    print_section("SCENARIO 4: All Signals Present")
    print("User: 'What was revenue from fct_revenue_recognition last quarter?'")
    print("Context: Finance user, strong preference, table reference, query history")

    # Additional uses to strengthen preference
    for _ in range(3):
        scorer.history_scorer.store_preference(
            user_id="power_user",
            term="revenue",
            resolved_to="fct_revenue_recognition.recognized_amount",
            user_role="FINANCE",
        )

    context4 = QueryContext(
        query="What was revenue from fct_revenue_recognition last quarter?",
        user_id="power_user",
        user_role="FINANCE",
        referenced_tables=["fct_revenue_recognition"],
        previous_queries=["Show me recognized revenue trends"],
    )

    result4 = scorer.score_term("revenue", context4, threshold=0.60)
    print_result(result4, "revenue")

    print(f"\n[*] Analysis:")
    print(f"   - Ontology match: 1.0 x 0.4 = 0.40")
    print(f"   - User preference (8 uses): ~0.96 x 0.3 = 0.29")
    print(f"   - Context (table + history): 0.55 x 0.2 = 0.11")
    print(f"   - Role default: 0.75 x 0.1 = 0.08")
    print(f"   - Total: 0.88 > 0.60 threshold [OK][OK]")
    print(f"   - Action: PROCEED with very high confidence")

    # =========================================================================
    # SCENARIO 5: Synonym Resolution
    # =========================================================================
    print_section("SCENARIO 5: Synonym Resolution")
    print("User: 'Show me sales' (using synonym)")
    print("Context: 'sales' is a synonym for 'revenue'")

    context5 = QueryContext(
        query="Show me sales",
        user_id="user_001",
    )

    result5 = scorer.score_term("sales", context5, threshold=0.60)
    print_result(result5, "sales")

    print(f"\n[*] Analysis:")
    print(f"   - Synonym match: 'sales' -> 'revenue' (0.95 x 0.4 = 0.38)")
    print(f"   - Total: 0.38 < 0.60 threshold")
    print(f"   - Action: ASK (but note that 'sales' means 'revenue')")

    # =========================================================================
    # SCENARIO 6: Multiple Ambiguous Terms
    # =========================================================================
    print_section("SCENARIO 6: Multiple Ambiguous Terms")
    print("User: 'Show me revenue by customer'")
    print("Context: Two ambiguous terms in one query")

    context6 = QueryContext(
        query="Show me revenue by customer",
        user_id="new_user",
    )

    results6 = scorer.score_multiple_terms(["revenue", "customer"], context6)

    print("\nScoring both terms independently:")
    for term, result in results6.items():
        print(f"\n  {term.upper()}:")
        print(f"    Confidence: {result.overall_confidence:.2f}")
        print(f"    Decision: {'ASK' if result.should_clarify else 'PROCEED'}")

    print(f"\n[*] Analysis:")
    print(f"   - Both terms need clarification")
    print(f"   - System should ask about both before generating SQL")
    print(f"   - Revenue: 5 options (Gross, Net, MRR, ARR, Recognized)")
    print(f"   - Customer: 2 options (Individual customers, Organizations/Accounts)")

    # =========================================================================
    # SCENARIO 7: Preference Invalidation
    # =========================================================================
    print_section("SCENARIO 7: Preference Invalidation")
    print("User corrects SQL: Changed gross_revenue -> net_revenue")
    print("Context: System learns from user corrections")

    # Store and invalidate
    scorer.history_scorer.store_preference(
        user_id="learning_user",
        term="revenue",
        resolved_to="fct_revenue.gross_amount",
    )

    print("\nInitial preference stored: gross_revenue")
    print("User edits SQL to use: net_revenue")
    print("System action: Invalidate gross_revenue preference\n")

    scorer.history_scorer.invalidate_preference("learning_user", "revenue")

    context7 = QueryContext(
        query="Show revenue",
        user_id="learning_user",
    )

    result7 = scorer.score_term("revenue", context7)
    print_result(result7, "revenue")

    print(f"\n[*] Analysis:")
    print(f"   - Previous preference was invalidated")
    print(f"   - System reverts to asking for clarification")
    print(f"   - Next clarification will store new preference")

    # =========================================================================
    # SUMMARY
    # =========================================================================
    print_section("SUMMARY")
    print("""
The Confidence Scoring System provides intelligent disambiguation for NL2SQL:

KEY FEATURES:
  [OK] 4-Component Algorithm: Ontology (40%), History (30%), Context (20%), Role (10%)
  [OK] 0.60 Threshold: Balanced between automation and user confirmation
  [OK] User Preference Memory: Learns from past clarifications
  [OK] Role-Based Defaults: Different teams get different defaults
  [OK] Context-Aware: Considers tables, filters, and query history
  [OK] Synonym Resolution: Matches variations of terms
  [OK] Multi-Term Support: Handles multiple ambiguous terms
  [OK] Self-Learning: Improves with usage and corrections

CONFIDENCE LEVELS:
  0.00 - 0.40: Low (only ontology match) -> Ask for clarification
  0.41 - 0.59: Medium (some signals) -> Ask with suggestions
  0.60 - 0.79: High (multiple signals) -> Proceed with explanation
  0.80 - 1.00: Very High (all signals) -> Proceed with confidence

USE CASES:
  * Prevent ambiguous SQL generation
  * Learn user preferences over time
  * Provide role-appropriate defaults
  * Respect user corrections and feedback
  * Support data exploration workflows

INTEGRATION:
  This system integrates into the NL2SQL pipeline at the parse step,
  before SQL generation, to ensure accurate query intent understanding.
    """)

    print("\n" + "=" * 80)
    print(" Demo Complete! See tests/integration/ for automated tests.")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
