"""
Salesforce CRM data generators.

4 generators: Accounts, Contacts, Opportunities, Activities.
All draw from the SharedIdentityPool for cross-system consistency.
"""

import random
import uuid
from datetime import datetime, timedelta, date
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker

from .base import SaasSourceGenerator
from .shared_identity import SharedIdentityPool


class SfdcAccountGenerator(SaasSourceGenerator):
    """Generates salesforce.accounts — one row per identity pool company."""

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 100)
        random.seed(seed + 100)

    def _generate_record(self, idx: int) -> Dict:
        company = self.identity_pool.companies[idx]
        created = date(2020, 1, 1) + timedelta(days=random.randint(0, 1800))
        updated = datetime.combine(created, datetime.min.time()) + timedelta(
            days=random.randint(1, 365), hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )
        return {
            "id": company.sfdc_account_id,
            "name": company.canonical_name,
            "industry": company.industry,
            "annual_revenue": company.annual_revenue,
            "employee_count": company.employee_count,
            "created_date": created,
            "updated_at": updated,
        }

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        for i in range(len(self.identity_pool.companies)):
            records.append(self._generate_record(i))
            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []
        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Salesforce account ID"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE", "description": "Account/company name"},
            {"name": "industry", "type": "STRING", "mode": "NULLABLE", "description": "Industry classification"},
            {"name": "annual_revenue", "type": "FLOAT64", "mode": "NULLABLE", "description": "Estimated annual revenue"},
            {"name": "employee_count", "type": "INT64", "mode": "NULLABLE", "description": "Number of employees"},
            {"name": "created_date", "type": "DATE", "mode": "NULLABLE", "description": "Account creation date"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last modified timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Salesforce accounts (organizations/companies)",
            "labels": {"source_system": "salesforce", "entity": "account"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "salesforce"

    @staticmethod
    def table_name() -> str:
        return "accounts"


class SfdcContactGenerator(SaasSourceGenerator):
    """Generates salesforce.contacts — one row per identity pool person."""

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 200)
        random.seed(seed + 200)

    def _generate_record(self, idx: int) -> Dict:
        person = self.identity_pool.people[idx]
        created = date(2020, 3, 1) + timedelta(days=random.randint(0, 1800))
        updated = datetime.combine(created, datetime.min.time()) + timedelta(
            days=random.randint(1, 365), hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )
        return {
            "id": person.sfdc_contact_id,
            "account_id": person.company.sfdc_account_id,
            "email": person.email,
            "first_name": person.first_name,
            "last_name": person.last_name,
            "title": person.title,
            "created_date": created,
            "updated_at": updated,
        }

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        for i in range(len(self.identity_pool.people)):
            records.append(self._generate_record(i))
            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []
        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Contact ID"},
            {"name": "account_id", "type": "STRING", "mode": "NULLABLE", "description": "Parent account ID"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE", "description": "Contact email address"},
            {"name": "first_name", "type": "STRING", "mode": "NULLABLE", "description": "First name"},
            {"name": "last_name", "type": "STRING", "mode": "NULLABLE", "description": "Last name"},
            {"name": "title", "type": "STRING", "mode": "NULLABLE", "description": "Job title"},
            {"name": "created_date", "type": "DATE", "mode": "NULLABLE", "description": "Contact creation date"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last modified timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Individual contacts within Salesforce accounts",
            "labels": {"source_system": "salesforce", "entity": "contact"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "salesforce"

    @staticmethod
    def table_name() -> str:
        return "contacts"


class SfdcOpportunityGenerator(SaasSourceGenerator):
    """Generates salesforce.opportunities — multiple per account."""

    STAGES = ["Prospecting", "Qualification", "Proposal", "Negotiation", "Closed Won", "Closed Lost"]
    STAGE_WEIGHTS = [15, 20, 20, 15, 20, 10]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None, num_rows: int = 3000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 300)
        random.seed(seed + 300)
        self.num_rows = num_rows

    def _generate_record(self, idx: int) -> Dict:
        company = random.choice(self.identity_pool.companies)
        stage = random.choices(self.STAGES, weights=self.STAGE_WEIGHTS)[0]
        is_won = stage == "Closed Won"

        created = date(2021, 1, 1) + timedelta(days=random.randint(0, 1700))
        close_date = created + timedelta(days=random.randint(14, 180))
        updated = datetime.combine(
            min(close_date, date.today()),
            datetime.min.time()
        ) + timedelta(hours=random.randint(0, 23), minutes=random.randint(0, 59))

        amount = round(random.uniform(5000, 500000), 2)
        opp_name = f"{company.canonical_name} - {self.fake.bs().title()}"

        return {
            "id": f"OPP-{uuid.uuid4().hex[:12].upper()}",
            "account_id": company.sfdc_account_id,
            "name": opp_name[:200],
            "stage": stage,
            "amount": amount,
            "close_date": close_date,
            "is_won": is_won,
            "created_date": created,
            "updated_at": updated,
        }

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        for i in range(self.num_rows):
            records.append(self._generate_record(i))
            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []
        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Opportunity ID"},
            {"name": "account_id", "type": "STRING", "mode": "NULLABLE", "description": "Related account"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE", "description": "Opportunity name"},
            {"name": "stage", "type": "STRING", "mode": "NULLABLE", "description": "Sales stage"},
            {"name": "amount", "type": "FLOAT64", "mode": "NULLABLE", "description": "Deal amount"},
            {"name": "close_date", "type": "DATE", "mode": "NULLABLE", "description": "Expected/actual close date"},
            {"name": "is_won", "type": "BOOL", "mode": "NULLABLE", "description": "Whether opportunity was won"},
            {"name": "created_date", "type": "DATE", "mode": "NULLABLE", "description": "Creation date"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last modified timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Sales opportunities/deals in Salesforce",
            "labels": {"source_system": "salesforce", "entity": "opportunity"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "salesforce"

    @staticmethod
    def table_name() -> str:
        return "opportunities"


class SfdcActivityGenerator(SaasSourceGenerator):
    """Generates salesforce.activities — sales activities linked to accounts/contacts."""

    ACTIVITY_TYPES = ["call", "email", "meeting", "demo", "task"]
    ACTIVITY_WEIGHTS = [30, 35, 15, 10, 10]

    SUBJECTS = {
        "call": ["Discovery call", "Follow-up call", "Quarterly review", "Check-in call", "Demo prep call"],
        "email": ["Introduction email", "Proposal follow-up", "Contract details", "Meeting notes", "Thank you"],
        "meeting": ["Kickoff meeting", "Strategy session", "QBR", "Product roadmap review", "Executive alignment"],
        "demo": ["Product demo", "Technical deep-dive", "POC walkthrough", "Feature preview", "Platform overview"],
        "task": ["Update CRM", "Send proposal", "Schedule follow-up", "Review contract", "Prepare deck"],
    }

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None, num_rows: int = 10000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 400)
        random.seed(seed + 400)
        self.num_rows = num_rows

    def _generate_record(self, idx: int) -> Dict:
        person = random.choice(self.identity_pool.people)
        activity_type = random.choices(self.ACTIVITY_TYPES, weights=self.ACTIVITY_WEIGHTS)[0]
        subject = random.choice(self.SUBJECTS[activity_type])

        activity_date = date(2022, 1, 1) + timedelta(days=random.randint(0, 1400))
        created_at = datetime.combine(activity_date, datetime.min.time()) + timedelta(
            hours=random.randint(8, 18), minutes=random.randint(0, 59)
        )

        return {
            "id": f"ACT-{uuid.uuid4().hex[:12].upper()}",
            "account_id": person.company.sfdc_account_id,
            "contact_id": person.sfdc_contact_id,
            "activity_type": activity_type,
            "subject": subject,
            "activity_date": activity_date,
            "created_at": created_at,
        }

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        for i in range(self.num_rows):
            records.append(self._generate_record(i))
            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []
        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Activity ID"},
            {"name": "account_id", "type": "STRING", "mode": "NULLABLE", "description": "Related account"},
            {"name": "contact_id", "type": "STRING", "mode": "NULLABLE", "description": "Related contact"},
            {"name": "activity_type", "type": "STRING", "mode": "NULLABLE", "description": "Activity type: call, email, meeting, demo, task"},
            {"name": "subject", "type": "STRING", "mode": "NULLABLE", "description": "Activity subject line"},
            {"name": "activity_date", "type": "DATE", "mode": "NULLABLE", "description": "When the activity occurred"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Record creation timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Sales activities (calls, emails, meetings) in Salesforce",
            "labels": {"source_system": "salesforce", "entity": "activity"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "salesforce"

    @staticmethod
    def table_name() -> str:
        return "activities"
