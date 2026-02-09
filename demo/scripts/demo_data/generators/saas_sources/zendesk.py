"""
Zendesk support data generators.

3 generators: Users, Tickets, Satisfaction Ratings.
Satisfaction ratings ONLY for solved tickets. Score is ONLY 'good' or 'bad'.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker

from .base import SaasSourceGenerator
from .shared_identity import SharedIdentityPool


class ZendeskUserGenerator(SaasSourceGenerator):
    """
    Generates zendesk.users — 2,000 end-users (from pool) + 200 agents.
    """

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 1300)
        random.seed(seed + 1300)
        self.end_user_ids: List[int] = []
        self.agent_ids: List[int] = []

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        self.end_user_ids = []
        self.agent_ids = []

        # End-users from identity pool people
        for person in self.identity_pool.people:
            self.end_user_ids.append(person.zendesk_user_id)
            created = datetime(2020, 6, 1) + timedelta(
                days=random.randint(0, 1800),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            updated = created + timedelta(days=random.randint(1, 500))
            records.append({
                "id": str(person.zendesk_user_id),
                "email": person.email,
                "name": f"{person.first_name} {person.last_name}",
                "role": "end-user",
                "created_at": created,
                "updated_at": updated,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        # Support agents
        for agent in self.identity_pool.agents:
            self.agent_ids.append(agent.zendesk_user_id)
            created = datetime(2020, 1, 1) + timedelta(
                days=random.randint(0, 365),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            updated = created + timedelta(days=random.randint(1, 1000))
            records.append({
                "id": str(agent.zendesk_user_id),
                "email": agent.email,
                "name": agent.name,
                "role": "agent",
                "created_at": created,
                "updated_at": updated,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Zendesk user ID"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE", "description": "User email"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE", "description": "User full name"},
            {"name": "role", "type": "STRING", "mode": "NULLABLE", "description": "User role: end-user, agent, admin"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Creation timestamp"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Zendesk users (requesters and agents)",
            "labels": {"source_system": "zendesk", "entity": "user"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "zendesk"

    @staticmethod
    def table_name() -> str:
        return "users"


class ZendeskTicketGenerator(SaasSourceGenerator):
    """Generates zendesk.tickets with realistic lifecycle states."""

    STATUSES = ["new", "open", "pending", "solved", "closed"]
    STATUS_WEIGHTS = [5, 15, 10, 40, 30]
    PRIORITIES = ["low", "normal", "high", "urgent"]
    PRIORITY_WEIGHTS = [15, 50, 25, 10]
    TYPES = ["question", "incident", "problem", "task"]
    TYPE_WEIGHTS = [30, 35, 20, 15]

    SUBJECTS = [
        "Cannot login to my account",
        "How to export data?",
        "Billing issue with latest invoice",
        "Feature request: dark mode",
        "API rate limit exceeded",
        "Integration not syncing data",
        "Password reset not working",
        "Dashboard loading slowly",
        "Missing data in reports",
        "Error when creating project",
        "Permission denied on team settings",
        "Webhook notifications not firing",
        "Mobile app crashes on launch",
        "Need to upgrade subscription",
        "Data not appearing after import",
    ]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 end_user_ids: Optional[List[int]] = None,
                 agent_ids: Optional[List[int]] = None,
                 num_rows: int = 8000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 1400)
        random.seed(seed + 1400)
        self.end_user_ids = end_user_ids or []
        self.agent_ids = agent_ids or []
        self.num_rows = num_rows
        self.solved_ticket_ids: List[str] = []
        self.ticket_meta: Dict[str, Dict] = {}  # ticket_id -> {assignee_id, requester_id}

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        self.solved_ticket_ids = []
        self.ticket_meta = {}

        for i in range(self.num_rows):
            ticket_id = str(100000 + i)
            requester_id = str(random.choice(self.end_user_ids)) if self.end_user_ids else str(i)
            assignee_id = str(random.choice(self.agent_ids)) if self.agent_ids else str(i)
            status = random.choices(self.STATUSES, weights=self.STATUS_WEIGHTS)[0]
            priority = random.choices(self.PRIORITIES, weights=self.PRIORITY_WEIGHTS)[0]
            ticket_type = random.choices(self.TYPES, weights=self.TYPE_WEIGHTS)[0]

            created = datetime(2022, 1, 1) + timedelta(
                days=random.randint(0, 1400),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            updated = created + timedelta(
                hours=random.randint(1, 720),
                minutes=random.randint(0, 59),
            )

            solved_at = None
            closed_at = None
            if status in ("solved", "closed"):
                solved_at = created + timedelta(hours=random.randint(1, 168))
                self.solved_ticket_ids.append(ticket_id)
                if status == "closed":
                    closed_at = solved_at + timedelta(hours=random.randint(24, 720))

            self.ticket_meta[ticket_id] = {
                "assignee_id": assignee_id,
                "requester_id": requester_id,
            }

            subject = random.choice(self.SUBJECTS)
            description = self.fake.paragraph(nb_sentences=3)

            records.append({
                "id": ticket_id,
                "requester_id": requester_id,
                "assignee_id": assignee_id,
                "subject": subject,
                "description": description,
                "status": status,
                "priority": priority,
                "type": ticket_type,
                "created_at": created,
                "updated_at": updated,
                "solved_at": solved_at,
                "closed_at": closed_at,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Ticket ID"},
            {"name": "requester_id", "type": "STRING", "mode": "NULLABLE", "description": "Requester user ID"},
            {"name": "assignee_id", "type": "STRING", "mode": "NULLABLE", "description": "Assigned agent ID"},
            {"name": "subject", "type": "STRING", "mode": "NULLABLE", "description": "Ticket subject"},
            {"name": "description", "type": "STRING", "mode": "NULLABLE", "description": "Ticket description"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE", "description": "Ticket status"},
            {"name": "priority", "type": "STRING", "mode": "NULLABLE", "description": "Priority level"},
            {"name": "type", "type": "STRING", "mode": "NULLABLE", "description": "Ticket type"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Creation timestamp"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last update timestamp"},
            {"name": "solved_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Resolution timestamp"},
            {"name": "closed_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Closure timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Zendesk support tickets",
            "labels": {"source_system": "zendesk", "entity": "ticket"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "zendesk"

    @staticmethod
    def table_name() -> str:
        return "tickets"


class ZendeskSatisfactionGenerator(SaasSourceGenerator):
    """
    Generates zendesk.satisfaction_ratings — ONLY for solved tickets.
    Score is ONLY 'good' or 'bad' (string, not integer).
    """

    COMMENTS_GOOD = [
        "Great support, very helpful!",
        "Issue resolved quickly, thank you.",
        "Excellent service as always.",
        "Very knowledgeable agent.",
        "Fast and efficient resolution.",
        None, None, None,  # Many ratings have no comment
    ]

    COMMENTS_BAD = [
        "Took too long to resolve.",
        "Had to explain the issue multiple times.",
        "Issue not fully resolved.",
        "Poor communication.",
        None, None,
    ]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 solved_ticket_ids: Optional[List[str]] = None,
                 ticket_meta: Optional[Dict[str, Dict]] = None,
                 num_rows: int = 3000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 1500)
        random.seed(seed + 1500)
        self.solved_ticket_ids = solved_ticket_ids or []
        self.ticket_meta = ticket_meta or {}
        self.num_rows = num_rows

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []

        # Only rate solved tickets, up to num_rows
        tickets_to_rate = self.solved_ticket_ids[:self.num_rows]
        if len(tickets_to_rate) < self.num_rows:
            # If not enough solved tickets, sample with replacement
            tickets_to_rate = random.choices(self.solved_ticket_ids, k=self.num_rows) if self.solved_ticket_ids else []

        for i, ticket_id in enumerate(tickets_to_rate):
            meta = self.ticket_meta.get(ticket_id, {})
            # Score: 'good' (75%) or 'bad' (25%)
            score = "good" if random.random() < 0.75 else "bad"
            comment = random.choice(self.COMMENTS_GOOD if score == "good" else self.COMMENTS_BAD)

            created = datetime(2022, 6, 1) + timedelta(
                days=random.randint(0, 1200),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )

            records.append({
                "id": str(200000 + i),
                "ticket_id": ticket_id,
                "assignee_id": meta.get("assignee_id", "0"),
                "requester_id": meta.get("requester_id", "0"),
                "score": score,
                "comment": comment,
                "created_at": created,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Rating ID"},
            {"name": "ticket_id", "type": "STRING", "mode": "NULLABLE", "description": "Related ticket"},
            {"name": "assignee_id", "type": "STRING", "mode": "NULLABLE", "description": "Agent who handled ticket"},
            {"name": "requester_id", "type": "STRING", "mode": "NULLABLE", "description": "User who created ticket"},
            {"name": "score", "type": "STRING", "mode": "NULLABLE", "description": "CSAT score: good or bad"},
            {"name": "comment", "type": "STRING", "mode": "NULLABLE", "description": "Optional feedback text"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Rating timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Zendesk CSAT survey responses",
            "labels": {"source_system": "zendesk", "entity": "satisfaction_rating"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "zendesk"

    @staticmethod
    def table_name() -> str:
        return "satisfaction_ratings"
