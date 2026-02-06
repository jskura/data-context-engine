"""
Support Data Generators

Generates customer support data including tickets, ticket events, and NPS responses.
These tables are critical for customer health scoring and churn analysis.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker


class TicketGenerator:
    """Generates support ticket data for the demo_raw.raw_tickets table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_ids: Optional[List[str]] = None,
        subscription_data: Optional[pd.DataFrame] = None,
    ):
        """
        Initialize the ticket generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            customer_ids: List of customer IDs to reference
            subscription_data: DataFrame with subscription data for churn correlation
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_ids = customer_ids or []
        self.subscription_data = subscription_data
        self.config = config or {}

        self.categories = [
            {"name": "billing", "weight": 25},
            {"name": "technical", "weight": 35},
            {"name": "general", "weight": 20},
            {"name": "cancellation", "weight": 15},
            {"name": "feature_request", "weight": 5},
        ]

        self.priorities = [
            {"name": "low", "weight": 30},
            {"name": "medium", "weight": 40},
            {"name": "high", "weight": 20},
            {"name": "urgent", "weight": 10},
        ]

        self.statuses = [
            {"name": "open", "weight": 10},
            {"name": "pending", "weight": 15},
            {"name": "resolved", "weight": 55},
            {"name": "closed", "weight": 20},
        ]

        # Build churned customer set for correlation
        self.churned_customers = set()
        if subscription_data is not None and not subscription_data.empty:
            churned = subscription_data[
                subscription_data["status"].isin(["cancelled", "churned"])
            ]
            self.churned_customers = set(churned["customer_id"].tolist())

        # Date range
        date_ranges = self.config.get("date_ranges", {})
        ticket_range = date_ranges.get(
            "tickets", {"start": "2022-01-01", "end": "2024-12-31"}
        )
        self.ticket_start = datetime.strptime(ticket_range["start"], "%Y-%m-%d")
        self.ticket_end = datetime.strptime(ticket_range["end"], "%Y-%m-%d")

    def _select_weighted(self, items: List[Dict]) -> str:
        """Select an item based on weights."""
        names = [item["name"] for item in items]
        weights = [item["weight"] for item in items]
        return random.choices(names, weights=weights)[0]

    def _generate_ticket(self, index: int) -> Dict:
        """Generate a single ticket record."""
        # Select customer - churned customers more likely to have tickets
        if self.customer_ids:
            if random.random() < 0.4 and self.churned_customers:
                customer_id = random.choice(list(self.churned_customers))
            else:
                customer_id = random.choice(self.customer_ids)
        else:
            customer_id = str(uuid.uuid4())

        # Churned customers more likely to have cancellation/billing tickets
        is_churned = customer_id in self.churned_customers
        if is_churned and random.random() < 0.6:
            category = random.choice(["cancellation", "billing"])
        else:
            category = self._select_weighted(self.categories)

        priority = self._select_weighted(self.priorities)
        status = self._select_weighted(self.statuses)

        # Ticket dates
        days_range = (self.ticket_end - self.ticket_start).days
        created_at = self.ticket_start + timedelta(days=random.randint(0, days_range))

        # Resolution time based on priority
        resolved_at = None
        if status in ["resolved", "closed"]:
            if priority == "urgent":
                resolution_hours = random.randint(1, 24)
            elif priority == "high":
                resolution_hours = random.randint(4, 72)
            elif priority == "medium":
                resolution_hours = random.randint(24, 168)
            else:
                resolution_hours = random.randint(48, 336)
            resolved_at = created_at + timedelta(hours=resolution_hours)

        # Satisfaction rating - lower for churned customers
        satisfaction_rating = None
        if status in ["resolved", "closed"] and random.random() < 0.7:
            if is_churned:
                satisfaction_rating = random.choices([1, 2, 3, 4, 5], weights=[30, 30, 20, 15, 5])[0]
            else:
                satisfaction_rating = random.choices([1, 2, 3, 4, 5], weights=[5, 10, 20, 35, 30])[0]

        # Generate subject based on category
        subjects = {
            "billing": [
                "Invoice question", "Payment failed", "Refund request",
                "Billing cycle change", "Price inquiry", "Charge dispute"
            ],
            "technical": [
                "Feature not working", "Integration issue", "Performance problem",
                "Login issues", "API error", "Data sync problem"
            ],
            "general": [
                "Account update", "General inquiry", "Product question",
                "Upgrade options", "Contact request", "How to use feature"
            ],
            "cancellation": [
                "Cancel subscription", "Account closure", "Downgrade request",
                "Pause subscription", "End service", "Cancel renewal"
            ],
            "feature_request": [
                "New feature idea", "Enhancement suggestion", "Integration request",
                "UI improvement", "Mobile feature", "Automation request"
            ],
        }
        subject = random.choice(subjects.get(category, ["General inquiry"]))

        return {
            "ticket_id": f"TKT-{uuid.uuid4().hex[:10].upper()}",
            "customer_id": customer_id,
            "subject": subject,
            "category": category,
            "priority": priority,
            "status": status,
            "created_at": created_at,
            "resolved_at": resolved_at,
            "satisfaction_rating": satisfaction_rating,
            "_loaded_at": datetime.now(),
        }

    def generate_all(self, count: int = 100000) -> pd.DataFrame:
        """Generate all ticket data."""
        tickets = [self._generate_ticket(i) for i in range(count)]
        return pd.DataFrame(tickets)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "ticket_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique ticket identifier"},
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to customers table"},
            {"name": "subject", "type": "STRING", "mode": "NULLABLE",
             "description": "Ticket subject line"},
            {"name": "category", "type": "STRING", "mode": "NULLABLE",
             "description": "Ticket category: billing, technical, general, cancellation, feature_request"},
            {"name": "priority", "type": "STRING", "mode": "NULLABLE",
             "description": "Priority level: low, medium, high, urgent"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE",
             "description": "Status: open, pending, resolved, closed"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Ticket creation timestamp"},
            {"name": "resolved_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Ticket resolution timestamp"},
            {"name": "satisfaction_rating", "type": "INT64", "mode": "NULLABLE",
             "description": "Customer satisfaction rating 1-5"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Customer support tickets for service quality analysis.",
            "labels": {"layer": "raw", "domain": "support"},
        }


class TicketEventGenerator:
    """Generates ticket event data for the demo_raw.tbl_ticket_ev table (non-obvious naming)."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        tickets_data: Optional[pd.DataFrame] = None,
    ):
        """
        Initialize the ticket event generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            tickets_data: DataFrame with ticket data for correlation
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.tickets_data = tickets_data
        self.config = config or {}

        self.event_types = [
            "created", "assigned", "updated", "escalated",
            "resolved", "reopened", "closed"
        ]

        self.agent_ids = [f"AGT-{i:04d}" for i in range(1, 51)]

    def generate_all(self, tickets_data: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Generate all ticket event data based on tickets."""
        tickets = tickets_data if tickets_data is not None else self.tickets_data
        if tickets is None or tickets.empty:
            return pd.DataFrame()

        events = []
        for _, ticket in tickets.iterrows():
            ticket_events = self._generate_ticket_events(ticket)
            events.extend(ticket_events)

        return pd.DataFrame(events)

    def _generate_ticket_events(self, ticket: pd.Series) -> List[Dict]:
        """Generate events for a single ticket."""
        events = []
        ticket_id = ticket["ticket_id"]
        created_at = ticket["created_at"]
        resolved_at = ticket.get("resolved_at")
        status = ticket["status"]

        # Always create "created" event
        events.append({
            "event_id": f"EVT-{uuid.uuid4().hex[:10].upper()}",
            "ticket_id": ticket_id,
            "event_type": "created",
            "event_timestamp": created_at,
            "agent_id": None,
            "notes": "Ticket created by customer",
            "_loaded_at": datetime.now(),
        })

        # Assigned event (usually within minutes to hours)
        assign_time = created_at + timedelta(minutes=random.randint(5, 120))
        agent_id = random.choice(self.agent_ids)
        events.append({
            "event_id": f"EVT-{uuid.uuid4().hex[:10].upper()}",
            "ticket_id": ticket_id,
            "event_type": "assigned",
            "event_timestamp": assign_time,
            "agent_id": agent_id,
            "notes": f"Assigned to agent {agent_id}",
            "_loaded_at": datetime.now(),
        })

        # Random number of updates
        num_updates = random.randint(0, 5)
        current_time = assign_time
        for _ in range(num_updates):
            current_time = current_time + timedelta(hours=random.randint(1, 48))
            if resolved_at and current_time > resolved_at:
                break
            events.append({
                "event_id": f"EVT-{uuid.uuid4().hex[:10].upper()}",
                "ticket_id": ticket_id,
                "event_type": "updated",
                "event_timestamp": current_time,
                "agent_id": agent_id,
                "notes": self.fake.sentence(nb_words=6),
                "_loaded_at": datetime.now(),
            })

        # Escalation (10% chance)
        if random.random() < 0.1:
            escalate_time = assign_time + timedelta(hours=random.randint(4, 24))
            events.append({
                "event_id": f"EVT-{uuid.uuid4().hex[:10].upper()}",
                "ticket_id": ticket_id,
                "event_type": "escalated",
                "event_timestamp": escalate_time,
                "agent_id": random.choice(self.agent_ids),
                "notes": "Escalated to senior support",
                "_loaded_at": datetime.now(),
            })

        # Resolution event
        if status in ["resolved", "closed"] and resolved_at:
            events.append({
                "event_id": f"EVT-{uuid.uuid4().hex[:10].upper()}",
                "ticket_id": ticket_id,
                "event_type": "resolved",
                "event_timestamp": resolved_at,
                "agent_id": agent_id,
                "notes": "Issue resolved",
                "_loaded_at": datetime.now(),
            })

            if status == "closed":
                close_time = resolved_at + timedelta(hours=random.randint(1, 72))
                events.append({
                    "event_id": f"EVT-{uuid.uuid4().hex[:10].upper()}",
                    "ticket_id": ticket_id,
                    "event_type": "closed",
                    "event_timestamp": close_time,
                    "agent_id": agent_id,
                    "notes": "Ticket closed",
                    "_loaded_at": datetime.now(),
                })

        return events

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "event_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique event identifier"},
            {"name": "ticket_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to tickets table"},
            {"name": "event_type", "type": "STRING", "mode": "NULLABLE",
             "description": "Event type: created, assigned, updated, escalated, resolved, reopened, closed"},
            {"name": "event_timestamp", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Event timestamp"},
            {"name": "agent_id", "type": "STRING", "mode": "NULLABLE",
             "description": "Support agent identifier"},
            {"name": "notes", "type": "STRING", "mode": "NULLABLE",
             "description": "Event notes or comments"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Ticket event log. Tracks full ticket lifecycle for resolution time analysis.",
            "labels": {"layer": "raw", "domain": "support", "naming": "abbreviated"},
        }


class NPSResponseGenerator:
    """Generates NPS survey response data for the demo_raw.raw_nps_responses table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_ids: Optional[List[str]] = None,
        subscription_data: Optional[pd.DataFrame] = None,
        ticket_data: Optional[pd.DataFrame] = None,
    ):
        """
        Initialize the NPS response generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            customer_ids: List of customer IDs to reference
            subscription_data: DataFrame with subscription data for correlation
            ticket_data: DataFrame with ticket data for correlation
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_ids = customer_ids or []
        self.subscription_data = subscription_data
        self.ticket_data = ticket_data
        self.config = config or {}

        # Build correlation sets
        self.churned_customers = set()
        self.high_ticket_customers = set()

        if subscription_data is not None and not subscription_data.empty:
            churned = subscription_data[
                subscription_data["status"].isin(["cancelled", "churned"])
            ]
            self.churned_customers = set(churned["customer_id"].tolist())

        if ticket_data is not None and not ticket_data.empty:
            ticket_counts = ticket_data.groupby("customer_id").size()
            high_ticket = ticket_counts[ticket_counts > 3].index.tolist()
            self.high_ticket_customers = set(high_ticket)

        # Date range
        date_ranges = self.config.get("date_ranges", {})
        nps_range = date_ranges.get(
            "nps", {"start": "2022-01-01", "end": "2024-12-31"}
        )
        self.nps_start = datetime.strptime(nps_range["start"], "%Y-%m-%d")
        self.nps_end = datetime.strptime(nps_range["end"], "%Y-%m-%d")

        # NPS feedback templates
        self.promoter_feedback = [
            "Great product, love it!",
            "Excellent support team",
            "Has transformed our workflow",
            "Would recommend to anyone",
            "Best in class solution",
            None,  # Some don't provide feedback
        ]

        self.passive_feedback = [
            "Good but could be better",
            "Does the job",
            "Waiting for more features",
            "Some room for improvement",
            None,
        ]

        self.detractor_feedback = [
            "Too expensive for what it offers",
            "Missing critical features",
            "Support response too slow",
            "Difficult to use",
            "Considering alternatives",
            "Not worth the price",
            None,
        ]

    def _generate_response(self, index: int) -> Dict:
        """Generate a single NPS response."""
        if not self.customer_ids:
            customer_id = str(uuid.uuid4())
        else:
            customer_id = random.choice(self.customer_ids)

        # Score influenced by customer status
        is_churned = customer_id in self.churned_customers
        high_tickets = customer_id in self.high_ticket_customers

        if is_churned:
            # Detractors more likely (0-6)
            score = random.choices(
                list(range(11)),
                weights=[8, 10, 12, 10, 8, 6, 6, 5, 5, 15, 15]
            )[0]
        elif high_tickets:
            # Mixed, slightly negative
            score = random.choices(
                list(range(11)),
                weights=[5, 6, 8, 8, 8, 10, 10, 12, 12, 11, 10]
            )[0]
        else:
            # Normal distribution, slightly positive
            score = random.choices(
                list(range(11)),
                weights=[2, 2, 3, 4, 5, 8, 10, 15, 18, 18, 15]
            )[0]

        # Select feedback based on score
        if score >= 9:
            feedback = random.choice(self.promoter_feedback)
        elif score >= 7:
            feedback = random.choice(self.passive_feedback)
        else:
            feedback = random.choice(self.detractor_feedback)

        # Survey date
        days_range = (self.nps_end - self.nps_start).days
        survey_date = self.nps_start + timedelta(days=random.randint(0, days_range))

        return {
            "response_id": f"NPS-{uuid.uuid4().hex[:10].upper()}",
            "customer_id": customer_id,
            "score": score,
            "feedback": feedback,
            "survey_date": survey_date,
            "_loaded_at": datetime.now(),
        }

    def generate_all(self, count: int = 25000) -> pd.DataFrame:
        """Generate all NPS response data."""
        responses = [self._generate_response(i) for i in range(count)]
        return pd.DataFrame(responses)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "response_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique response identifier"},
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to customers table"},
            {"name": "score", "type": "INT64", "mode": "NULLABLE",
             "description": "NPS score 0-10 (9-10: Promoter, 7-8: Passive, 0-6: Detractor)"},
            {"name": "feedback", "type": "STRING", "mode": "NULLABLE",
             "description": "Optional feedback text"},
            {"name": "survey_date", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Survey response date"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "NPS survey responses. Score 0-10 with optional feedback.",
            "labels": {"layer": "raw", "domain": "support"},
        }


class SubscriptionEventGenerator:
    """Generates subscription event data for the demo_raw.tbl_sub_evt table (non-obvious naming)."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        subscription_data: Optional[pd.DataFrame] = None,
    ):
        """
        Initialize the subscription event generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            subscription_data: DataFrame with subscription data
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.subscription_data = subscription_data
        self.config = config or {}

        self.event_types = [
            "created", "activated", "paused", "resumed",
            "upgraded", "downgraded", "cancelled", "expired"
        ]

        self.cancellation_reasons = [
            "price", "unused", "competitor", "support",
            "missing_features", "company_closed"
        ]

    def generate_all(self, subscription_data: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Generate all subscription event data."""
        subs = subscription_data if subscription_data is not None else self.subscription_data
        if subs is None or subs.empty:
            return pd.DataFrame()

        events = []
        for _, sub in subs.iterrows():
            sub_events = self._generate_subscription_events(sub)
            events.extend(sub_events)

        return pd.DataFrame(events)

    def _generate_subscription_events(self, sub: pd.Series) -> List[Dict]:
        """Generate events for a single subscription."""
        events = []
        subscription_id = sub["subscription_id"]
        status = sub["status"]

        # Handle different date field names
        start_date = sub.get("started_at") or sub.get("start_date")
        if start_date is None:
            start_date = datetime.now() - timedelta(days=random.randint(30, 365))

        # Convert to datetime if it's a date
        if hasattr(start_date, "to_pydatetime"):
            start_date = start_date.to_pydatetime()
        elif isinstance(start_date, str):
            start_date = datetime.fromisoformat(start_date)

        # Created event
        events.append({
            "event_id": f"SUB-EVT-{uuid.uuid4().hex[:10].upper()}",
            "subscription_id": subscription_id,
            "event_type": "created",
            "event_timestamp": start_date,
            "reason": None,
            "_loaded_at": datetime.now(),
        })

        # Activated event (shortly after creation)
        activate_time = start_date + timedelta(minutes=random.randint(1, 60))
        events.append({
            "event_id": f"SUB-EVT-{uuid.uuid4().hex[:10].upper()}",
            "subscription_id": subscription_id,
            "event_type": "activated",
            "event_timestamp": activate_time,
            "reason": None,
            "_loaded_at": datetime.now(),
        })

        # Pause/resume events (20% chance)
        if random.random() < 0.2:
            pause_time = start_date + timedelta(days=random.randint(30, 180))
            events.append({
                "event_id": f"SUB-EVT-{uuid.uuid4().hex[:10].upper()}",
                "subscription_id": subscription_id,
                "event_type": "paused",
                "event_timestamp": pause_time,
                "reason": "user_request",
                "_loaded_at": datetime.now(),
            })

            if random.random() < 0.7:  # 70% resume after pause
                resume_time = pause_time + timedelta(days=random.randint(7, 60))
                events.append({
                    "event_id": f"SUB-EVT-{uuid.uuid4().hex[:10].upper()}",
                    "subscription_id": subscription_id,
                    "event_type": "resumed",
                    "event_timestamp": resume_time,
                    "reason": None,
                    "_loaded_at": datetime.now(),
                })

        # Upgrade/downgrade events (15% chance)
        if random.random() < 0.15:
            change_type = random.choice(["upgraded", "downgraded"])
            change_time = start_date + timedelta(days=random.randint(60, 300))
            events.append({
                "event_id": f"SUB-EVT-{uuid.uuid4().hex[:10].upper()}",
                "subscription_id": subscription_id,
                "event_type": change_type,
                "event_timestamp": change_time,
                "reason": "user_request",
                "_loaded_at": datetime.now(),
            })

        # Cancellation event for cancelled/churned subscriptions
        if status in ["cancelled", "churned"]:
            cancelled_date = sub.get("cancelled_at") or sub.get("cancelled_date")
            if cancelled_date is None:
                cancelled_date = start_date + timedelta(days=random.randint(30, 365))

            if hasattr(cancelled_date, "to_pydatetime"):
                cancelled_date = cancelled_date.to_pydatetime()
            elif isinstance(cancelled_date, str):
                cancelled_date = datetime.fromisoformat(cancelled_date)

            reason = sub.get("cancellation_reason") or random.choice(self.cancellation_reasons)
            events.append({
                "event_id": f"SUB-EVT-{uuid.uuid4().hex[:10].upper()}",
                "subscription_id": subscription_id,
                "event_type": "cancelled",
                "event_timestamp": cancelled_date,
                "reason": reason,
                "_loaded_at": datetime.now(),
            })

        return events

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "event_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique event identifier"},
            {"name": "subscription_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to subscriptions table"},
            {"name": "event_type", "type": "STRING", "mode": "NULLABLE",
             "description": "Event type: created, activated, paused, resumed, upgraded, downgraded, cancelled, expired"},
            {"name": "event_timestamp", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Event timestamp"},
            {"name": "reason", "type": "STRING", "mode": "NULLABLE",
             "description": "Reason for event (e.g., cancellation reason)"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Subscription lifecycle events. Critical for churn analysis and customer journey tracking.",
            "labels": {"layer": "raw", "domain": "subscription", "naming": "abbreviated"},
        }
