"""
Segment product analytics data generators.

4 generators: Users, Identifies, Tracks, Pages.
CRITICAL: segment.users.id MUST equal stripe.customers.id for identity pool entries.
Event names and page paths must match dbt staging CASE patterns.
"""

import json
import random
import string
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker

from .base import SaasSourceGenerator
from .shared_identity import SharedIdentityPool


class SegmentUserGenerator(SaasSourceGenerator):
    """
    Generates segment.users — user profiles.

    CRITICAL INVARIANT: user.id == stripe.customers.id
    This is what makes cross-system dbt joins work.
    """

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 stripe_customer_ids: Optional[List[str]] = None):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 900)
        random.seed(seed + 900)
        self.stripe_customer_ids = stripe_customer_ids or []
        self.all_user_ids: List[str] = []

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        self.all_user_ids = []

        for cust_id in self.stripe_customer_ids:
            self.all_user_ids.append(cust_id)
            created = datetime(2020, 6, 1) + timedelta(
                days=random.randint(0, 1800),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            updated = created + timedelta(days=random.randint(1, 500))

            # Find matching company or person email
            company = self.identity_pool.get_company_by_stripe_id(cust_id)
            if company:
                email = f"billing@{company.domain}"
                traits = json.dumps({
                    "company": company.canonical_name,
                    "industry": company.industry,
                    "plan": random.choice(["starter", "professional", "enterprise"]),
                })
            else:
                email = self.fake.email()
                traits = json.dumps({
                    "plan": random.choice(["starter", "professional", "enterprise"]),
                    "signup_source": random.choice(["organic", "paid", "referral"]),
                })

            records.append({
                "id": cust_id,  # == stripe customer_id
                "email": email,
                "created_at": created,
                "traits": traits,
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
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "User ID (= Stripe customer ID)"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE", "description": "User email"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "First seen timestamp"},
            {"name": "traits", "type": "STRING", "mode": "NULLABLE", "description": "JSON user properties"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Segment user profiles (denormalized from identifies)",
            "labels": {"source_system": "segment", "entity": "user"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "segment"

    @staticmethod
    def table_name() -> str:
        return "users"


class SegmentIdentifyGenerator(SaasSourceGenerator):
    """Generates segment.identifies — user identification events."""

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 user_ids: Optional[List[str]] = None, num_rows: int = 15000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 1000)
        random.seed(seed + 1000)
        self.user_ids = user_ids or []
        self.num_rows = num_rows

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []

        for i in range(self.num_rows):
            user_id = random.choice(self.user_ids) if self.user_ids else f"user_{i}"
            anon_id = uuid.uuid4().hex
            ts = datetime(2022, 1, 1) + timedelta(
                days=random.randint(0, 1400),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
                seconds=random.randint(0, 59),
            )
            received = ts + timedelta(seconds=random.randint(1, 30))

            traits = json.dumps({
                "name": self.fake.name(),
                "email": self.fake.email(),
                "plan": random.choice(["starter", "professional", "enterprise"]),
                "logins": random.randint(1, 500),
            })

            records.append({
                "id": uuid.uuid4().hex,
                "user_id": user_id,
                "anonymous_id": anon_id,
                "email": self.fake.email(),
                "traits": traits,
                "timestamp": ts,
                "received_at": received,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Event ID"},
            {"name": "user_id", "type": "STRING", "mode": "NULLABLE", "description": "User identifier"},
            {"name": "anonymous_id", "type": "STRING", "mode": "NULLABLE", "description": "Anonymous user ID"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE", "description": "User email"},
            {"name": "traits", "type": "STRING", "mode": "NULLABLE", "description": "JSON user properties"},
            {"name": "timestamp", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Event timestamp"},
            {"name": "received_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Server receive timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Segment user identification events",
            "labels": {"source_system": "segment", "entity": "identify"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "segment"

    @staticmethod
    def table_name() -> str:
        return "identifies"


class SegmentTrackGenerator(SaasSourceGenerator):
    """
    Generates segment.tracks — event tracking.

    Event names MUST match dbt staging CASE patterns:
    - LIKE '%api%' -> api_call_made
    - LIKE '%report%' -> report_generated, report_viewed
    - LIKE '%time%track%' -> time_tracking_started, time_tracking_stopped
    - IN ('task_created', 'project_created', 'comment_added')
    - Also: feature_used, invite_sent, file_uploaded
    """

    EVENTS = [
        "task_created", "project_created", "comment_added",
        "api_call_made",
        "report_generated", "report_viewed",
        "time_tracking_started", "time_tracking_stopped",
        "feature_used", "invite_sent", "file_uploaded",
    ]
    EVENT_WEIGHTS = [
        15, 8, 12,   # Core Features
        15,           # API Usage
        8, 7,         # Reporting
        5, 5,         # Time Tracking
        12, 6, 7,     # Other
    ]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 user_ids: Optional[List[str]] = None, num_rows: int = 30000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 1100)
        random.seed(seed + 1100)
        self.user_ids = user_ids or []
        self.num_rows = num_rows

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []

        for i in range(self.num_rows):
            user_id = random.choice(self.user_ids) if self.user_ids else f"user_{i}"
            event = random.choices(self.EVENTS, weights=self.EVENT_WEIGHTS)[0]
            ts = datetime(2022, 1, 1) + timedelta(
                days=random.randint(0, 1400),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
                seconds=random.randint(0, 59),
            )
            received = ts + timedelta(seconds=random.randint(1, 30))

            properties = json.dumps({
                "source": random.choice(["web", "mobile", "api"]),
                "duration_ms": random.randint(100, 30000),
                "success": random.random() < 0.95,
            })

            records.append({
                "id": uuid.uuid4().hex,
                "user_id": user_id,
                "anonymous_id": uuid.uuid4().hex,
                "event": event,
                "properties": properties,
                "timestamp": ts,
                "received_at": received,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Event ID"},
            {"name": "user_id", "type": "STRING", "mode": "NULLABLE", "description": "User identifier"},
            {"name": "anonymous_id", "type": "STRING", "mode": "NULLABLE", "description": "Anonymous user ID"},
            {"name": "event", "type": "STRING", "mode": "NULLABLE", "description": "Event name"},
            {"name": "properties", "type": "STRING", "mode": "NULLABLE", "description": "JSON event properties"},
            {"name": "timestamp", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Event timestamp"},
            {"name": "received_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Server receive timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Segment event tracking (feature usage, actions)",
            "labels": {"source_system": "segment", "entity": "track"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "segment"

    @staticmethod
    def table_name() -> str:
        return "tracks"


class SegmentPageGenerator(SaasSourceGenerator):
    """
    Generates segment.pages — page view events.

    Paths MUST match dbt staging CASE patterns:
    - /dashboard*, /projects*, /tasks*, /reports*, /settings*
    """

    PATHS = [
        "/dashboard", "/dashboard/overview", "/dashboard/analytics",
        "/projects", "/projects/list", "/projects/123", "/projects/456/settings",
        "/tasks", "/tasks/list", "/tasks/789", "/tasks/board",
        "/reports", "/reports/weekly", "/reports/monthly", "/reports/custom",
        "/settings", "/settings/profile", "/settings/billing", "/settings/team",
    ]
    PATH_WEIGHTS = [
        12, 8, 6,     # Dashboard
        10, 6, 5, 3,  # Projects
        10, 6, 4, 3,  # Tasks
        7, 5, 4, 3,   # Reports
        4, 2, 2, 2,   # Settings (less frequent)
    ]

    TITLES = {
        "/dashboard": "Dashboard", "/dashboard/overview": "Dashboard Overview",
        "/dashboard/analytics": "Analytics Dashboard",
        "/projects": "Projects", "/projects/list": "All Projects",
        "/projects/123": "Project Alpha", "/projects/456/settings": "Project Settings",
        "/tasks": "Tasks", "/tasks/list": "Task List",
        "/tasks/789": "Task Detail", "/tasks/board": "Task Board",
        "/reports": "Reports", "/reports/weekly": "Weekly Report",
        "/reports/monthly": "Monthly Report", "/reports/custom": "Custom Report",
        "/settings": "Settings", "/settings/profile": "Profile Settings",
        "/settings/billing": "Billing Settings", "/settings/team": "Team Settings",
    }

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 user_ids: Optional[List[str]] = None, num_rows: int = 20000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 1200)
        random.seed(seed + 1200)
        self.user_ids = user_ids or []
        self.num_rows = num_rows

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []

        for i in range(self.num_rows):
            user_id = random.choice(self.user_ids) if self.user_ids else f"user_{i}"
            path = random.choices(self.PATHS, weights=self.PATH_WEIGHTS)[0]
            title = self.TITLES.get(path, "Page")
            ts = datetime(2022, 1, 1) + timedelta(
                days=random.randint(0, 1400),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
                seconds=random.randint(0, 59),
            )
            received = ts + timedelta(seconds=random.randint(1, 10))

            referrer = random.choice([
                None, "https://google.com", "https://app.example.com/dashboard",
                "https://app.example.com/projects", "",
            ])

            records.append({
                "id": uuid.uuid4().hex,
                "user_id": user_id,
                "anonymous_id": uuid.uuid4().hex,
                "path": path,
                "title": title,
                "referrer": referrer,
                "timestamp": ts,
                "received_at": received,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Event ID"},
            {"name": "user_id", "type": "STRING", "mode": "NULLABLE", "description": "User identifier"},
            {"name": "anonymous_id", "type": "STRING", "mode": "NULLABLE", "description": "Anonymous user ID"},
            {"name": "path", "type": "STRING", "mode": "NULLABLE", "description": "URL path viewed"},
            {"name": "title", "type": "STRING", "mode": "NULLABLE", "description": "Page title"},
            {"name": "referrer", "type": "STRING", "mode": "NULLABLE", "description": "Referrer URL"},
            {"name": "timestamp", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Event timestamp"},
            {"name": "received_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Server receive timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Segment page view events",
            "labels": {"source_system": "segment", "entity": "page"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "segment"

    @staticmethod
    def table_name() -> str:
        return "pages"
