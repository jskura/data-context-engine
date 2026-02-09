"""
Shared Identity Pool for Cross-System Consistent Demo Data

Pre-generates a canonical set of companies, people, and support agents
that are distributed across Salesforce, Stripe, Segment, and Zendesk
with consistent linking attributes (email as golden join key).
"""

import random
import string
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from faker import Faker


@dataclass
class Company:
    """A canonical company that appears across all 4 systems."""
    canonical_name: str
    domain: str
    industry: str
    employee_count: int
    annual_revenue: float
    # System-specific IDs
    sfdc_account_id: str = ""
    stripe_customer_id: str = ""  # ALSO used as segment user_id
    zendesk_org_name: str = ""

    def __post_init__(self):
        if not self.zendesk_org_name:
            self.zendesk_org_name = self.canonical_name


@dataclass
class Person:
    """A canonical person that appears across multiple systems."""
    email: str  # THE golden join key
    first_name: str
    last_name: str
    title: str
    company: Company
    # System-specific IDs
    sfdc_contact_id: str = ""
    zendesk_user_id: int = 0


@dataclass
class Agent:
    """A Zendesk support agent."""
    email: str
    first_name: str
    last_name: str
    name: str = ""
    zendesk_user_id: int = 0

    def __post_init__(self):
        if not self.name:
            self.name = f"{self.first_name} {self.last_name}"


class SharedIdentityPool:
    """
    Pre-generates cross-system-consistent identities.

    500 companies, 2000 people, 200 agents — all with deterministic IDs
    so that the same entity has the same email/ID in every system.

    Critical invariant: company.stripe_customer_id == segment user_id
    for the first 500 Stripe customers (company billing accounts).
    """

    INDUSTRIES = [
        "Technology", "Healthcare", "Finance", "Retail",
        "Manufacturing", "Education", "Media", "Real Estate",
        "Energy", "Transportation", "Telecommunications", "Consulting",
    ]

    TITLES = [
        "CEO", "CTO", "CFO", "VP Engineering", "VP Sales",
        "VP Marketing", "Director of Product", "Director of Engineering",
        "Senior Engineer", "Product Manager", "Data Analyst",
        "Account Executive", "Customer Success Manager", "Operations Manager",
        "Head of Growth", "Chief Data Officer",
    ]

    # Company size tiers for weighted people distribution
    SIZE_TIERS = [
        {"min_emp": 10, "max_emp": 50, "weight": 30, "people_per": 2},
        {"min_emp": 51, "max_emp": 200, "weight": 25, "people_per": 3},
        {"min_emp": 201, "max_emp": 1000, "weight": 25, "people_per": 5},
        {"min_emp": 1001, "max_emp": 10000, "weight": 15, "people_per": 7},
        {"min_emp": 10001, "max_emp": 50000, "weight": 5, "people_per": 10},
    ]

    def __init__(self, seed: int = 42, num_companies: int = 500,
                 num_people: int = 2000, num_agents: int = 200):
        self.seed = seed
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.companies: List[Company] = []
        self.people: List[Person] = []
        self.agents: List[Agent] = []

        self._generate_companies(num_companies)
        self._generate_people(num_people)
        self._generate_agents(num_agents)

    @staticmethod
    def _random_stripe_id() -> str:
        """Generate a Stripe-style customer ID: cus_ + 14 alphanumeric chars."""
        chars = string.ascii_letters + string.digits
        return "cus_" + "".join(random.choices(chars, k=14))

    def _generate_companies(self, count: int) -> None:
        """Generate canonical companies with cross-system IDs."""
        used_domains = set()
        for i in range(count):
            name = self.fake.company()
            # Create unique domain from company name
            base_domain = name.lower().replace(" ", "").replace(",", "").replace(".", "")[:15]
            domain = f"{base_domain}.com"
            # Ensure unique domains
            while domain in used_domains:
                domain = f"{base_domain}{random.randint(1,999)}.com"
            used_domains.add(domain)

            tier = random.choices(
                self.SIZE_TIERS,
                weights=[t["weight"] for t in self.SIZE_TIERS],
            )[0]

            company = Company(
                canonical_name=name,
                domain=domain,
                industry=random.choice(self.INDUSTRIES),
                employee_count=random.randint(tier["min_emp"], tier["max_emp"]),
                annual_revenue=round(random.uniform(100000, 50000000), 2),
                sfdc_account_id=f"ACCT-{uuid.uuid4().hex[:12].upper()}",
                stripe_customer_id=self._random_stripe_id(),
            )
            self.companies.append(company)

    def _generate_people(self, count: int) -> None:
        """Generate people distributed across companies, weighted by size."""
        # Build weighted company list — bigger companies get more people
        company_weights = []
        for c in self.companies:
            # Weight by employee count bracket
            for tier in self.SIZE_TIERS:
                if tier["min_emp"] <= c.employee_count <= tier["max_emp"]:
                    company_weights.append(tier["people_per"])
                    break
            else:
                company_weights.append(2)

        used_emails = set()
        zendesk_uid = 1  # Sequential Zendesk user IDs

        for i in range(count):
            company = random.choices(self.companies, weights=company_weights)[0]
            first = self.fake.first_name()
            last = self.fake.last_name()
            # Build deterministic email using company domain
            base_email = f"{first.lower()}.{last.lower()}@{company.domain}"
            email = base_email
            suffix = 1
            while email in used_emails:
                email = f"{first.lower()}.{last.lower()}{suffix}@{company.domain}"
                suffix += 1
            used_emails.add(email)

            person = Person(
                email=email,
                first_name=first,
                last_name=last,
                title=random.choice(self.TITLES),
                company=company,
                sfdc_contact_id=f"CONT-{uuid.uuid4().hex[:12].upper()}",
                zendesk_user_id=zendesk_uid,
            )
            self.people.append(person)
            zendesk_uid += 1

        self._next_zendesk_uid = zendesk_uid

    def _generate_agents(self, count: int) -> None:
        """Generate Zendesk support agents."""
        # Use a different seed offset so agent names differ from people
        agent_fake = Faker()
        Faker.seed(self.seed + 1000)

        zendesk_uid = self._next_zendesk_uid
        used_emails = {p.email for p in self.people}

        for i in range(count):
            first = agent_fake.first_name()
            last = agent_fake.last_name()
            email = f"{first.lower()}.{last.lower()}@support.example.com"
            suffix = 1
            while email in used_emails:
                email = f"{first.lower()}.{last.lower()}{suffix}@support.example.com"
                suffix += 1
            used_emails.add(email)

            agent = Agent(
                email=email,
                first_name=first,
                last_name=last,
                zendesk_user_id=zendesk_uid,
            )
            self.agents.append(agent)
            zendesk_uid += 1

    def get_stripe_customer_ids(self) -> List[str]:
        """Get all company Stripe customer IDs (for Segment user_id linking)."""
        return [c.stripe_customer_id for c in self.companies]

    def get_company_by_stripe_id(self, stripe_id: str) -> Optional[Company]:
        """Look up company by Stripe customer ID."""
        for c in self.companies:
            if c.stripe_customer_id == stripe_id:
                return c
        return None

    def get_people_for_company(self, company: Company) -> List[Person]:
        """Get all people belonging to a company."""
        return [p for p in self.people if p.company is company]
