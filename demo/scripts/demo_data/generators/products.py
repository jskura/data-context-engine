"""
Product Data Generator

Generates product catalog data with categories, pricing, and attributes.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker


class ProductGenerator:
    """Generates product data for the demo_raw.products table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
    ):
        """
        Initialize the product generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary from bigquery_config.yaml
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        # Default configuration
        self.config = config or {}
        constants = self.config.get("constants", {})

        self.categories = constants.get(
            "product_categories",
            {
                "Electronics": ["Laptops", "Phones", "Tablets", "Accessories", "Audio", "Smart Home"],
                "Software": ["Productivity", "Security", "Design", "Development", "Analytics"],
                "Services": ["Consulting", "Training", "Support", "Implementation"],
                "Hardware": ["Servers", "Networking", "Storage", "Peripherals"],
            },
        )

        # Brand prefixes for product naming
        self.brand_prefixes = [
            "Tech", "Pro", "Ultra", "Smart", "Cloud", "Data", "Cyber",
            "Digital", "Nexus", "Prime", "Elite", "Core", "Flex", "Max",
        ]

        # Data quality settings
        data_quality = self.config.get("data_quality", {})
        null_pcts = data_quality.get("null_percentages", {})
        self.null_weight_pct = null_pcts.get("product_weight", 0.30)

        status_pcts = data_quality.get("status_percentages", {})
        self.inactive_pct = status_pcts.get("product_inactive", 0.10)

    def _generate_product_name(self, category: str, subcategory: str) -> str:
        """Generate a realistic product name."""
        prefix = random.choice(self.brand_prefixes)
        adjective = self.fake.word().capitalize()
        # Use category context for more realistic names
        base_names = {
            "Electronics": ["Device", "System", "Hub", "Unit", "Station"],
            "Software": ["Suite", "Platform", "Tool", "Manager", "Engine"],
            "Services": ["Package", "Plan", "Solution", "Program", "Bundle"],
            "Hardware": ["Module", "Array", "Rack", "Node", "Cluster"],
        }
        suffix = random.choice(base_names.get(category, ["Pro", "Plus", "X"]))
        return f"{prefix} {adjective} {suffix}"[:100]

    def _generate_sku(self) -> str:
        """Generate a product SKU."""
        return f"SKU-{self.fake.bothify(text='????-####').upper()}"

    def _generate_price(self, category: str) -> tuple:
        """Generate price and cost based on category."""
        price_ranges = {
            "Electronics": (100, 3000),
            "Software": (29, 999),
            "Services": (500, 10000),
            "Hardware": (200, 5000),
        }
        min_price, max_price = price_ranges.get(category, (10, 1000))
        price = round(random.uniform(min_price, max_price), 2)
        # Cost is 30-70% of price
        cost = round(price * random.uniform(0.30, 0.70), 2)
        return price, cost

    def _generate_product(self, index: int) -> Dict:
        """Generate a single product record."""
        category = random.choice(list(self.categories.keys()))
        subcategory = random.choice(self.categories[category])

        price, cost = self._generate_price(category)

        # Digital products have no weight
        is_digital = category == "Software" or random.random() > 0.90
        weight_kg = None
        if not is_digital and random.random() > self.null_weight_pct:
            weight_kg = round(random.uniform(0.1, 50), 2)

        # Launch date (products launched in last 3 years)
        launch_date = datetime.now() - timedelta(days=random.randint(0, 1095))

        # Is product active?
        is_active = random.random() > self.inactive_pct

        return {
            "product_id": self._generate_sku(),
            "product_name": self._generate_product_name(category, subcategory),
            "description": self.fake.paragraph(nb_sentences=3)[:500],
            "category_id": f"CAT-{category[:3].upper()}",
            "category_name": category,
            "subcategory_name": subcategory,
            "brand": f"{random.choice(self.brand_prefixes)} {self.fake.company().split()[0]}"[:50],
            "price": price,
            "cost": cost,
            "weight_kg": weight_kg,
            "is_active": is_active,
            "is_digital": is_digital,
            "launch_date": launch_date.date(),
            "created_at": launch_date,
            "updated_at": datetime.now() - timedelta(days=random.randint(0, 30)),
        }

    def generate(self, count: int = 500, batch_size: int = 100) -> Iterator[pd.DataFrame]:
        """
        Generate product data in batches.

        Args:
            count: Total number of products to generate
            batch_size: Number of records per batch

        Yields:
            DataFrame batches of product records
        """
        products = []
        for i in range(count):
            products.append(self._generate_product(i))

            if len(products) >= batch_size:
                yield pd.DataFrame(products)
                products = []

        if products:
            yield pd.DataFrame(products)

    def generate_all(self, count: int = 500) -> pd.DataFrame:
        """
        Generate all product data at once.

        Args:
            count: Number of products to generate

        Returns:
            DataFrame with all product records
        """
        return pd.concat(list(self.generate(count)), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition for products table."""
        return [
            {"name": "product_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique product identifier (SKU)"},
            {"name": "product_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Product display name"},
            {"name": "description", "type": "STRING", "mode": "NULLABLE",
             "description": "Product description text"},
            {"name": "category_id", "type": "STRING", "mode": "NULLABLE",
             "description": "Primary category identifier"},
            {"name": "category_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Primary category name"},
            {"name": "subcategory_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Subcategory name"},
            {"name": "brand", "type": "STRING", "mode": "NULLABLE",
             "description": "Product brand"},
            {"name": "price", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Current list price in USD"},
            {"name": "cost", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Product cost (COGS) in USD"},
            {"name": "weight_kg", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Product weight in kilograms"},
            {"name": "is_active", "type": "BOOL", "mode": "NULLABLE",
             "description": "Whether product is currently available"},
            {"name": "is_digital", "type": "BOOL", "mode": "NULLABLE",
             "description": "Whether product is digital/downloadable"},
            {"name": "launch_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Date product was first available"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record creation timestamp"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Product catalog with categories and pricing.",
            "labels": {"layer": "raw", "domain": "product"},
        }
