"""Fixed scenario parameters for the synthetic Atlas Retail world (docs/06 section 1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from retail_bi.contracts import Category, Segment


@dataclass(frozen=True, slots=True)
class StoreSpec:
    store_id: str
    store_name: str
    city: str
    region: str
    weight: float  # share of demand
    growth_2026: float  # yearly demand multiplier applied in 2026


STORES: Final[tuple[StoreSpec, ...]] = (
    StoreSpec("S01", "Atlas Agadir Talborjt", "Agadir", "Souss-Massa", 0.10, 1.25),
    StoreSpec("S02", "Atlas Agadir Marina", "Agadir", "Souss-Massa", 0.08, 1.25),
    StoreSpec("S03", "Atlas Casablanca Maarif", "Casablanca", "Casablanca-Settat", 0.19, 1.05),
    StoreSpec("S04", "Atlas Casablanca Sidi Maarouf", "Casablanca", "Casablanca-Settat", 0.16, 1.05),
    StoreSpec("S05", "Atlas Marrakech Gueliz", "Marrakech", "Marrakech-Safi", 0.13, 1.02),
    StoreSpec("S06", "Atlas Marrakech Daoudiate", "Marrakech", "Marrakech-Safi", 0.10, 1.02),
    StoreSpec("S07", "Atlas Rabat Agdal", "Rabat", "Rabat-Salé-Kénitra", 0.13, 1.03),
    StoreSpec("S08", "Atlas Rabat Hay Riad", "Rabat", "Rabat-Salé-Kénitra", 0.11, 1.03),
)


@dataclass(frozen=True, slots=True)
class CategorySpec:
    category: Category
    product_types: tuple[str, ...]
    models_per_type: int
    price_range_mad: tuple[int, int]


CATEGORIES: Final[tuple[CategorySpec, ...]] = (
    CategorySpec(
        Category.ELECTRONICS,
        ("Smartphone", "Laptop", "Tablet", "Headphones", "Smart Watch",
         "Bluetooth Speaker", "Monitor", "Camera", "Power Bank", "Charger"),
        3,
        (150, 15000),
    ),
    CategorySpec(
        Category.FURNITURE,
        ("Desk", "Office Chair", "Sofa", "Bookshelf", "Dining Table",
         "Wardrobe", "Bed Frame", "Coffee Table", "Armchair", "TV Stand"),
        2,
        (600, 12000),
    ),
    CategorySpec(
        Category.CLOTHING,
        ("Shirt", "Jeans", "Dress", "Jacket", "Djellaba",
         "Kaftan", "Sneakers", "Sweater", "T-Shirt", "Coat"),
        3,
        (80, 1800),
    ),
    CategorySpec(
        Category.ACCESSORIES,
        ("Phone Case", "USB Cable", "Backpack", "Sunglasses", "Wallet",
         "Belt", "Watch Strap", "Scarf", "Keychain", "Umbrella"),
        2,
        (30, 700),
    ),
)

MODEL_NAMES: Final[tuple[str, ...]] = ("Atlas", "Nova", "Sahara", "Argan", "Oasis", "Medina")

#: Planted pattern P4: names of product types that become low-margin or loss-making.
LOW_MARGIN_PRODUCTS: Final[tuple[str, ...]] = ("Phone Case Atlas", "Phone Case Nova", "USB Cable Atlas")
LOSS_MAKING_PRODUCTS: Final[tuple[str, ...]] = ("Power Bank Atlas", "Charger Atlas")
NORMAL_MARGIN_RANGE: Final[tuple[float, float]] = (0.22, 0.45)
LOW_MARGIN_RANGE: Final[tuple[float, float]] = (0.02, 0.04)
LOSS_COST_FACTOR: Final[float] = 1.06  # cost = list price x 1.06

# --- customers ---------------------------------------------------------------------------------
SEGMENT_SHARES: Final[dict[Segment, float]] = {
    Segment.CONSUMER: 0.70,
    Segment.SMALL_BUSINESS: 0.20,
    Segment.CORPORATE: 0.10,
}
#: Residence cities and weights. Store cities dominate (pattern P7: most people shop at home).
CUSTOMER_CITIES: Final[dict[str, float]] = {
    "Casablanca": 0.28, "Rabat": 0.17, "Marrakech": 0.17, "Agadir": 0.18,
    "Fès": 0.05, "Tanger": 0.05, "Meknès": 0.03, "Kénitra": 0.03,
    "Essaouira": 0.02, "Tiznit": 0.02,
}
FIRST_NAMES: Final[tuple[str, ...]] = (
    "Yasmine", "Karim", "Salma", "Omar", "Imane", "Youssef", "Hajar", "Mehdi", "Khadija", "Anas",
    "Nadia", "Rachid", "Meryem", "Hamza", "Laila", "Ayoub", "Zineb", "Soufiane", "Houda", "Amine",
    "Ghita", "Ilyas", "Siham", "Reda", "Najat", "Walid", "Asmae", "Tarik", "Rim", "Bilal",
)
LAST_NAMES: Final[tuple[str, ...]] = (
    "Alaoui", "Bennani", "Idrissi", "Tazi", "Berrada", "El Amrani", "Chraibi", "Fassi", "Lahlou",
    "Benjelloun", "Ouazzani", "Kettani", "Sefrioui", "Bouzid", "Naciri", "Hassani", "Zaki",
    "Mansouri", "Rami", "Amrani", "Saadi", "Filali", "Haddad", "Belkadi", "Ziani",
)

N_PRODUCTS: Final[int] = 100
N_CUSTOMERS: Final[int] = 1000
N_STORES: Final[int] = 8
