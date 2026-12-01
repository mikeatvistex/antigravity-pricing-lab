"""Master data & business constraints generator for Price Optimization prototype."""

from __future__ import annotations

import hashlib
import math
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

# --- Product combinatorial pool: 25 x 25 x 20 x 8 = 100,000 unique SKU names ---
_PRODUCT_PREFIXES: tuple[str, ...] = (
    "Precision", "Industrial", "Modular", "Heavy-Duty", "Compact",
    "Enterprise", "Thermal", "Hydraulic", "Optical", "Automated",
    "High-Torque", "Pneumatic", "Cryogenic", "Digital", "Micro",
    "Reinforced", "Sealed", "Variable", "Multi-Stage", "Ultra-Pure",
    "Corrosion-Proof", "Smart", "Hybrid", "Zero-Leak", "High-Flow",
)
_PRODUCT_MODIFIERS: tuple[str, ...] = (
    "Titanium", "Stainless", "Carbon", "Ceramic", "Alloy",
    "Inline", "Rotary", "Axial", "Linear", "Proportional",
    "Servo", "Magnetic", "Ultrasonic", "Differential", "Flanged",
    "Threaded", "Submersible", "Cryo", "Vacuum", "Bi-Directional",
    "Tri-Clamp", "Explosion-Proof", "Low-Noise", "Dual-Channel", "Quick-Connect",
)
_PRODUCT_NOUNS: tuple[str, ...] = (
    "Valve", "Sensor", "Actuator", "Controller", "Manifold",
    "Coupling", "Transducer", "Filter", "Regulator", "Assembly",
    "Pump", "Compressor", "Switch", "Relay", "Encoder",
    "Bearing", "Gasket", "Nozzle", "Meter", "Converter",
)
_PRODUCT_SERIES: tuple[str, ...] = (
    "Pro", "Mark II", "Series X", "Plus", "HD", "Ultra", "Prime", "GT",
)

# --- Customer combinatorial pool: 60 x 45 x 25 x 15 = 1,012,500 unique B2B names ---
_CUST_ROOTS: tuple[str, ...] = (
    "Apex", "Beacon", "Crestline", "Delta", "Evergreen", "Frontier",
    "Horizon", "Ironclad", "Keystone", "Meridian", "Northstar", "OmniTech",
    "Pinnacle", "Quantum", "Redwood", "Summit", "Titan", "Vanguard",
    "Alder", "Boreal", "Cascadia", "Cobalt", "Cypress", "D'Angelo",
    "Echelon", "Falcon", "Granite", "Harborview", "Helios", "Ironwood",
    "Kestrel", "Lakefront", "Lumen", "Mariner", "Monarch", "Müller",
    "NexGen", "O'Connor", "Onyx", "Orion", "Palisade", "Polaris",
    "Quarry", "René", "Ridgeway", "Sequoia", "Silverline", "Solstice",
    "Sterling", "Stratos", "Timberline", "Trident", "Valiant", "Vector",
    "Veridian", "Westbridge", "Windward", "Zenith", "Björn", "Kovacs",
)
_CUST_DOMAINS: tuple[str, ...] = (
    "Manufacturing", "Industrial", "Supply", "Fabrication", "Logistics",
    "Components", "Precision", "Systems", "Equipment", "Distributors",
    "Packaging", "Automation", "Solutions", "Wholesale", "Materials",
    "Engineering", "Processing", "Machinery", "Aero Parts", "Robotics",
    "Hydraulics", "Controls", "Photonics", "Metallurgy", "Polymers",
    "Instruments", "Assemblies", "Fasteners", "Foundry", "Dynamics",
    "Energy", "Fluidics", "Mechatronics", "Semiconductors", "Tooling",
    "Avionics", "Electronics", "ChemTech", "BioSystems", "Infrastructure",
    "Freight", "Procurement", "Supply Chain", "Technologies", "Ventures",
)
_CUST_REGIONS: tuple[str, ...] = (
    "North", "South", "East", "West", "Midwest",
    "Pacific", "Atlantic", "Continental", "Global", "National",
    "Metro", "Coastal", "Alpine", "Nordic", "Heartland",
    "Great Lakes", "Gulf", "Mountain", "Valley", "Bay Area",
    "Tri-State", "Central", "Northwest", "Southwest", "Northeast",
)
_CUST_SUFFIXES: tuple[str, ...] = (
    "Inc.", "LLC", "Corp.", "Ltd.", "GmbH",
    "Group", "Holdings", "Partners", "Industries", "Enterprises",
    "Co.", "AG", "S.A.", "B.V.", "International",
)

# A handful of international non-Latin B2B names mixed deterministically into the pool
_INTERNATIONAL_CUSTOMERS: tuple[str, ...] = (
    "東京精密工業株式会社",
    "大阪オートメーション株式会社",
    "شركة النور للصناعات",
    "Αθηνά Τεχνολογίες Α.Ε.",
    "СеверТех Индастриз",
    "한빛정밀기계 주식회사",
)


def make_rng(seed: int, namespace: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _coprime_stride(rng: random.Random, modulus: int) -> tuple[int, int]:
    """Return (start, stride) with gcd(stride, modulus) == 1 for collision-free traversal."""
    start = rng.randrange(modulus)
    stride = rng.randrange(modulus // 3, (modulus * 2) // 3) | 1
    while math.gcd(stride, modulus) != 1:
        stride += 2
    return start, stride


def generate_products(
    seed: int,
    count: int = 5_000,
) -> list[tuple[str, str, str, str, int, int, float, None, None]]:
    """Generate unique products: cost $50-$100, list price +20%..+40% above cost, true_ped."""
    rng = make_rng(seed, "products")
    n_p = len(_PRODUCT_PREFIXES)
    n_m = len(_PRODUCT_MODIFIERS)
    n_n = len(_PRODUCT_NOUNS)
    n_s = len(_PRODUCT_SERIES)
    pool_size = n_p * n_m * n_n * n_s  # 100,000
    start, stride = _coprime_stride(rng, pool_size)

    products: list[tuple[str, str, str, str, int, int, float, None, None]] = []
    for i in range(1, count + 1):
        mat_id = f"P-{i:05d}"
        code = (start + (i - 1) * stride) % pool_size
        s_idx = code % n_s
        code //= n_s
        n_idx = code % n_n
        code //= n_n
        m_idx = code % n_m
        p_idx = code // n_m
        name = f"{_PRODUCT_PREFIXES[p_idx]} {_PRODUCT_MODIFIERS[m_idx]} {_PRODUCT_NOUNS[n_idx]} {_PRODUCT_SERIES[s_idx]}"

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
    """Generate unique B2B customers with 5.0%-8.0% discount and balanced sensitivity classes."""
    rng = make_rng(seed, "customers")
    n_r = len(_CUST_ROOTS)
    n_d = len(_CUST_DOMAINS)
    n_reg = len(_CUST_REGIONS)
    n_suf = len(_CUST_SUFFIXES)
    pool_size = n_r * n_d * n_reg * n_suf  # 1,012,500
    start, stride = _coprime_stride(rng, pool_size)
    n_sens = len(SENSITIVITY_CLASSES)

    # Place international names at deterministic early slots (e.g. 15, 30, 45, ...)
    intl_slots = {
        (idx + 1) * 15: name
        for idx, name in enumerate(_INTERNATIONAL_CUSTOMERS)
    }

    customers: list[tuple[str, str, float, str]] = []
    for i in range(1, count + 1):
        cust_id = f"C-{i:06d}"
        if i in intl_slots:
            name = intl_slots[i]
        else:
            code = (start + (i - 1) * stride) % pool_size
            suf_idx = code % n_suf
            code //= n_suf
            reg_idx = code % n_reg
            code //= n_reg
            dom_idx = code % n_d
            root_idx = code // n_d
            name = f"{_CUST_ROOTS[root_idx]} {_CUST_REGIONS[reg_idx]} {_CUST_DOMAINS[dom_idx]} {_CUST_SUFFIXES[suf_idx]}"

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
