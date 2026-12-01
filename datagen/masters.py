"""Master data generators and business constraint definitions for Price Optimization.

Generates deterministic, schema-compliant rows for:
- products (5,000 rows at scale 1.0)
- customers (50,000 rows at scale 1.0)
- margin_constraints, revenue_constraints, competitor_constraints, constraint_priorities

Uses only the Python 3.12+ standard library.
"""

from __future__ import annotations

import hashlib
import math
import random


def make_rng(seed: int, namespace: str) -> random.Random:
    """Derive an isolated deterministic Random instance from (seed, namespace)."""
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


SENSITIVITY_CLASSES: tuple[str, ...] = (
    "Loyal Customer",
    "Friendly Customer",
    "Stable Customer",
    "Watchful Customer",
    "Fast Reactive Customer",
)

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

_PRODUCT_UOMS: tuple[str, ...] = ("EA", "CS", "BX")

# 25 x 25 x 20 x 8 = 100,000 unique industrial SKU names.
_PRODUCT_PREFIXES: tuple[str, ...] = (
    "Apex",
    "Titan",
    "Vanguard",
    "ProLine",
    "DuraMax",
    "Hyperion",
    "Kinetix",
    "Magna",
    "Omni",
    "Stratos",
    "Vectra",
    "Cryo",
    "Aero",
    "Hydro",
    "Thermo",
    "Electro",
    "Flexi",
    "Ultra",
    "Precision",
    "HeavyDuty",
    "Industrial",
    "Commercial",
    "Modular",
    "Quantum",
    "Sterling",
)

_PRODUCT_MODIFIERS: tuple[str, ...] = (
    "Titanium",
    "Carbide",
    "Polymer",
    "Ceramic",
    "Alloy",
    "Composite",
    "Stainless",
    "Galvanized",
    "Anodized",
    "Reinforced",
    "Insulated",
    "Sealed",
    "Hydraulic",
    "Pneumatic",
    "Magnetic",
    "Optical",
    "Thermal",
    "Acoustic",
    "Digital",
    "Automated",
    "Rotary",
    "Linear",
    "High-Torque",
    "Low-Friction",
    "Corrosion-Proof",
)

_PRODUCT_NOUNS: tuple[str, ...] = (
    "Valve",
    "Actuator",
    "Compressor",
    "Bearing",
    "Manifold",
    "Regulator",
    "Transducer",
    "Coupling",
    "Gasket",
    "Filter",
    "Sensor",
    "Pump",
    "Relay",
    "Inverter",
    "Conveyor",
    "Fastener",
    "Bushing",
    "Solenoid",
    "Turbine",
    "Gearbox",
)

_PRODUCT_SERIES: tuple[str, ...] = (
    "Series-A",
    "Series-B",
    "Series-C",
    "Series-X",
    "Mark-II",
    "Mark-IV",
    "Gen-3",
    "Pro-V",
)

# 60 x 45 x 25 x 15 = 1,012,500 unique B2B customer names, including
# deterministic accented, apostrophe, and non-Latin international names.
_CUSTOMER_BRANDS: tuple[str, ...] = (
    "Meridian",
    "Northstar",
    "Summit",
    "Vanguard",
    "Ironclad",
    "Cascade",
    "Pinnacle",
    "Keystone",
    "Redwood",
    "Silverline",
    "Bluewater",
    "Crestview",
    "Horizon",
    "Atlas",
    "Sterling",
    "Granite",
    "Beacon",
    "Foundry",
    "Aegis",
    "Cobalt",
    "Vortex",
    "Solstice",
    "Harbor",
    "Catalyst",
    "Strata",
    "Boreal",
    "Caliber",
    "Zephyr",
    "Kestrel",
    "Monarch",
    "Orchard",
    "Ridgeline",
    "Timberline",
    "Clearwater",
    "Bridgeport",
    "Ashford",
    "Kensington",
    "Alder",
    "Cypress",
    "Falcon",
    "Nexus",
    "Vertex",
    "Béranger",
    "Müller",
    "Sánchez",
    "Sørensen",
    "Dvořák",
    "Château",
    "Kraków",
    "O'Connor",
    "D'Angelo",
    "L'Étoile",
    "MacAllister's",
    "O'Sullivan",
    "D'Artagnan",
    "富士通商",
    "大和工業",
    "한빛물산",
    "Αθηνά",
    "Восток",
)

_CUSTOMER_DOMAINS: tuple[str, ...] = (
    "Logistics",
    "Manufacturing",
    "Aerospace",
    "Supply",
    "Distribution",
    "Robotics",
    "Energy",
    "Materials",
    "Engineering",
    "Systems",
    "Automation",
    "Packaging",
    "Freight",
    "Construction",
    "Metallurgy",
    "Chemicals",
    "Electronics",
    "Photonics",
    "Hydraulics",
    "Marine",
    "Mining",
    "Textiles",
    "AgriTech",
    "Biotech",
    "Pharma",
    "Semiconductor",
    "Telecom",
    "Infrastructure",
    "Mobility",
    "Machinery",
    "Tooling",
    "Fabrication",
    "Foundries",
    "Polymers",
    "Composites",
    "Filtration",
    "Instrumentation",
    "PowerGrid",
    "Railways",
    "Aviation",
    "Defense",
    "Utilities",
    "Precision",
    "Equipment",
    "Industrial",
)

_CUSTOMER_REGIONS: tuple[str, ...] = (
    "Midwest",
    "Pacific",
    "Atlantic",
    "Nordic",
    "Alpine",
    "Iberia",
    "Baltic",
    "Benelux",
    "Bavaria",
    "Lombardy",
    "Catalonia",
    "Ontario",
    "Québec",
    "Zürich",
    "Montréal",
    "Kansai",
    "Kanto",
    "Busan",
    "Andes",
    "Levant",
    "Thames",
    "Rhine",
    "Danube",
    "GreatLakes",
    "Southwest",
)

_CUSTOMER_SUFFIXES: tuple[str, ...] = (
    "Corp",
    "LLC",
    "Inc.",
    "Ltd.",
    "GmbH",
    "S.A.",
    "AG",
    "B.V.",
    "PLC",
    "K.K.",
    "Group",
    "Holdings",
    "Partners",
    "Industries",
    "Enterprises",
)


def _pick_coprime_stride(rng: random.Random, pool_size: int) -> int:
    """Choose a deterministic stride in [1, pool_size) coprime with pool_size."""
    stride = rng.randrange(1, pool_size)
    while math.gcd(stride, pool_size) != 1:
        stride += 1
        if stride >= pool_size:
            stride = 1
    return stride


def generate_products(
    seed: int,
    count: int = 5_000,
) -> list[tuple[str, str, str, str, int, int, float, None, None]]:
    """Generate deterministic product master rows matching db/schema.sql."""
    n_prefixes = len(_PRODUCT_PREFIXES)
    n_modifiers = len(_PRODUCT_MODIFIERS)
    n_nouns = len(_PRODUCT_NOUNS)
    n_series = len(_PRODUCT_SERIES)
    pool_size = n_prefixes * n_modifiers * n_nouns * n_series

    if count < 0 or count > pool_size:
        raise ValueError(f"count must be in 0..{pool_size}, got {count}")

    rng = make_rng(seed, "products")
    offset = rng.randrange(pool_size)
    stride = _pick_coprime_stride(rng, pool_size)

    products: list[tuple[str, str, str, str, int, int, float, None, None]] = []
    for i in range(count):
        pos = (offset + i * stride) % pool_size
        s_idx = pos % n_series
        pos //= n_series
        n_idx = pos % n_nouns
        pos //= n_nouns
        m_idx = pos % n_modifiers
        p_idx = pos // n_modifiers

        material_id = f"P-{i + 1:05d}"
        name = (
            f"{_PRODUCT_PREFIXES[p_idx]} "
            f"{_PRODUCT_MODIFIERS[m_idx]} "
            f"{_PRODUCT_NOUNS[n_idx]} "
            f"{_PRODUCT_SERIES[s_idx]}"
        )
        uom = rng.choice(_PRODUCT_UOMS)
        currency = "USD"
        base_cost_cents = rng.randint(5000, 10000)
        markup_bp = rng.randint(2000, 4000)
        list_price_cents = (base_cost_cents * (10000 + markup_bp) + 5000) // 10000
        if list_price_cents * 100 < base_cost_cents * 120:
            list_price_cents += 1
        elif list_price_cents * 100 > base_cost_cents * 140:
            list_price_cents -= 1
        true_ped = -rng.randint(45, 240) / 100.0

        products.append(
            (
                material_id,
                name,
                uom,
                currency,
                base_cost_cents,
                list_price_cents,
                true_ped,
                None,
                None,
            )
        )

    return products


def generate_customers(
    seed: int,
    count: int = 50_000,
) -> list[tuple[str, str, float, str]]:
    """Generate deterministic customer master rows matching db/schema.sql."""
    n_brands = len(_CUSTOMER_BRANDS)
    n_domains = len(_CUSTOMER_DOMAINS)
    n_regions = len(_CUSTOMER_REGIONS)
    n_suffixes = len(_CUSTOMER_SUFFIXES)
    pool_size = n_brands * n_domains * n_regions * n_suffixes

    if count < 0 or count > pool_size:
        raise ValueError(f"count must be in 0..{pool_size}, got {count}")

    rng = make_rng(seed, "customers")
    offset = rng.randrange(pool_size)
    stride = _pick_coprime_stride(rng, pool_size)

    n_classes = len(SENSITIVITY_CLASSES)
    sensitivity_pool = [SENSITIVITY_CLASSES[i % n_classes] for i in range(count)]
    rng.shuffle(sensitivity_pool)

    customers: list[tuple[str, str, float, str]] = []
    for i in range(count):
        pos = (offset + i * stride) % pool_size
        suf_idx = pos % n_suffixes
        pos //= n_suffixes
        reg_idx = pos % n_regions
        pos //= n_regions
        dom_idx = pos % n_domains
        br_idx = pos // n_domains

        customer_id = f"C-{i + 1:06d}"
        name = (
            f"{_CUSTOMER_BRANDS[br_idx]} "
            f"{_CUSTOMER_DOMAINS[dom_idx]} "
            f"{_CUSTOMER_REGIONS[reg_idx]} "
            f"{_CUSTOMER_SUFFIXES[suf_idx]}"
        )
        discount_percent = rng.randint(50, 80) / 10.0
        sensitivity_class = sensitivity_pool[i]

        customers.append((customer_id, name, discount_percent, sensitivity_class))

    return customers


def generate_competitor_constraints() -> list[tuple[str, str, float]]:
    """Generate the 25 (margin_class, revenue_class, delta_pct) rows."""
    return [
        (margin_class, revenue_class, COMPETITOR_CONSTRAINTS_BY_MARGIN[margin_class])
        for margin_class, _ in MARGIN_CONSTRAINTS
        for revenue_class, _ in REVENUE_CONSTRAINTS
    ]


_CONTRACT_DATE_WINDOWS: tuple[tuple[str, str], ...] = (
    ("2025-01-01", "2025-12-31"),
    ("2026-01-01", "2026-12-31"),
    ("2025-01-01", "2026-12-31"),
    ("2025-01-01", "2025-09-30"),
    ("2025-04-01", "2025-12-31"),
    ("2025-07-01", "2026-06-30"),
    ("2025-10-01", "2026-09-30"),
    ("2026-01-01", "2026-09-30"),
    ("2026-04-01", "2026-12-31"),
    ("2025-07-01", "2026-12-31"),
)


def generate_customer_contracts(
    seed: int,
    products: list[tuple[str, str, str, str, int, int, float, None, None]],
    customers: list[tuple[str, str, float, str]],
    contract_count: int | None = None,
) -> list[tuple[int, str, str, int, str, str]]:
    """Generate deterministic customer_contracts rows matching db/schema.sql.

    Returns rows of (contract_id, customer_id, material_id,
    contract_price_cents, start_date, end_date).
    """
    n_products = len(products)
    n_customers = len(customers)
    pool_size = n_customers * n_products

    if contract_count is None:
        target_count = min(pool_size, max(20, n_customers // 2)) if pool_size > 0 else 0
    else:
        if contract_count < 0:
            raise ValueError(f"contract_count must be >= 0, got {contract_count}")
        target_count = min(pool_size, contract_count)

    if target_count == 0 or pool_size == 0:
        return []

    rng = make_rng(seed, "contracts")
    offset = rng.randrange(pool_size)
    stride = _pick_coprime_stride(rng, pool_size) if pool_size > 1 else 1
    n_windows = len(_CONTRACT_DATE_WINDOWS)

    contracts: list[tuple[int, str, str, int, str, str]] = []
    for i in range(target_count):
        pos = (offset + i * stride) % pool_size
        c_idx = pos // n_products
        p_idx = pos % n_products

        customer_id = customers[c_idx][0]
        prod = products[p_idx]
        material_id = prod[0]
        base_cost_cents = prod[4]
        list_price_cents = prod[5]

        min_price = (base_cost_cents * 10800 + 5000) // 10000
        max_price = (list_price_cents * 9400 + 5000) // 10000
        if max_price < min_price:
            max_price = min_price
        contract_price_cents = rng.randint(min_price, max_price)

        start_date, end_date = _CONTRACT_DATE_WINDOWS[rng.randrange(n_windows)]
        contracts.append(
            (
                i + 1,
                customer_id,
                material_id,
                contract_price_cents,
                start_date,
                end_date,
            )
        )

    return contracts
