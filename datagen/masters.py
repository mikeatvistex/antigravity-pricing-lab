"""Master data & business constraints generator for Price Optimization prototype."""

from __future__ import annotations

import hashlib
import random

SENSITIVITY_CLASSES: tuple[str, ...] = (
    "Loyal Customer",
    "Friendly Customer",
    "Stable Customer",
    "Watchful Customer",
    "Fast Reactive Customer",
)

# Multipliers applied to product PED by customer sensitivity class
SENSITIVITY_PED_MULTIPLIER: dict[str, float] = {
    "Loyal Customer": 0.40,
    "Friendly Customer": 0.70,
    "Stable Customer": 1.00,
    "Watchful Customer": 1.35,
    "Fast Reactive Customer": 1.75,
}

MARGIN_CONSTRAINTS: tuple[tuple[str, float], ...] = (
    ("Premium", 25.0),
    ("Superior", 20.0),
    ("Luxury", 15.0),
    ("Standard", 10.0),
    ("Value", 8.0),
)

REVENUE_CONSTRAINTS: tuple[tuple[str, float], ...] = (
    ("Very High", 5.0),
    ("High", 5.0),
    ("Average", 5.0),
    ("Medium", 5.0),
    ("Low", 5.0),
)

# Exact mapping from Sheet 2 (plus default delta by margin_class for off-diagonal pairs)
COMPETITOR_CONSTRAINTS_BY_MARGIN: dict[str, float] = {
    "Premium": -1.0,
    "Superior": -2.0,
    "Luxury": -3.0,
    "Standard": 4.0,
    "Value": 5.0,
}

CONSTRAINT_PRIORITIES: tuple[tuple[str, int], ...] = (
    ("Competitor Constraint", 1),
    ("Margin Constraints", 2),
    ("Revenue Constraints", 3),
)

_UOMS = ("EA", "CS", "BX")
_PRODUCT_PREFIXES = (
    "Precision", "Industrial", "Modular", "Heavy-Duty", "Compact",
    "Enterprise", "Thermal", "Hydraulic", "Optical", "Automated",
)
_PRODUCT_NOUNS = (
    "Valve", "Sensor", "Actuator", "Controller", "Manifold",
    "Coupling", "Transducer", "Filter", "Regulator", "Assembly",
)
_CUSTOMER_NAMES = (
    "Apex Manufacturing", "Beacon Industrial", "Crestline Supply",
    "Delta Fabrication", "Evergreen Logistics", "Frontier Components",
    "Global Precision Co", "Horizon Systems", "Ironclad Equipment",
    "Keystone Distributors", "Meridian Packaging", "Northstar Automation",
    "OmniTech Solutions", "Pinnacle Wholesale", "Quantum Materials",
    "Redwood Engineering", "Summit Processing", "Titan Machinery",
    "United Aero Parts", "Vanguard Industrial",
)


def make_rng(seed: int, namespace: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def generate_products(
    seed: int,
    count: int = 5_000,
) -> list[tuple[str, str, str, str, int, int, float, None, None]]:
    """Generate products: cost $50-$100, list price +20%..+40% above cost, true_ped."""
    rng = make_rng(seed, "products")
    products: list[tuple[str, str, str, str, int, int, float, None, None]] = []
    n_pref = len(_PRODUCT_PREFIXES)
    n_noun = len(_PRODUCT_NOUNS)
    for i in range(1, count + 1):
        mat_id = f"P-{i:05d}"
        name = f"{_PRODUCT_PREFIXES[(i - 1) % n_pref]} {_PRODUCT_NOUNS[((i - 1) // n_pref) % n_noun]} {i:04d}"
        uom = _UOMS[rng.randrange(len(_UOMS))]
        base_cost = rng.randint(5000, 10000)  # $50.00 .. $100.00
        markup_bp = rng.randint(2000, 4000)   # 20.00% .. 40.00%
        list_price = (base_cost * (10000 + markup_bp) + 5000) // 10000
        # Spread true PED cleanly from inelastic (-0.45) to elastic (-2.40)
        true_ped = round(-0.45 - (rng.randint(0, 195) / 100.0), 2)
        products.append((mat_id, name, uom, "USD", base_cost, list_price, true_ped, None, None))
    return products


def generate_customers(
    seed: int,
    count: int = 50_000,
) -> list[tuple[str, str, float, str]]:
    """Generate customers with 5.0%-8.0% discount and balanced sensitivity classes."""
    rng = make_rng(seed, "customers")
    customers: list[tuple[str, str, float, str]] = []
    n_names = len(_CUSTOMER_NAMES)
    n_sens = len(SENSITIVITY_CLASSES)
    for i in range(1, count + 1):
        cust_id = f"C-{i:06d}"
        base_name = _CUSTOMER_NAMES[(i - 1) % n_names]
        name = base_name if i <= n_names else f"{base_name} #{i:05d}"
        # 5.0% .. 8.0% in 0.1% steps
        discount_pct = round(5.0 + rng.randint(0, 30) / 10.0, 1)
        sensitivity = SENSITIVITY_CLASSES[(i - 1) % n_sens]
        customers.append((cust_id, name, discount_pct, sensitivity))
    return customers


def generate_competitor_constraints() -> list[tuple[str, str, float]]:
    rows: list[tuple[str, str, float]] = []
    for m_cls, delta in COMPETITOR_CONSTRAINTS_BY_MARGIN.items():
        for r_cls, _ in REVENUE_CONSTRAINTS:
            rows.append((m_cls, r_cls, delta))
    return rows
