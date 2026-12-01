"""Deterministic synthetic generator for products and discount_tiers tables."""

from __future__ import annotations

import hashlib
import random

CATEGORIES: tuple[str, ...] = (
    "Hardware",
    "Software",
    "Services",
    "Supplies",
    "Networking",
    "Storage",
    "Security",
    "Cloud",
    "Peripherals",
    "Accessories",
    "Training",
    "Support",
)

_ADJECTIVES: tuple[str, ...] = (
    "Apex",
    "Core",
    "Enterprise",
    "Prime",
    "Pro",
    "Quantum",
    "Summit",
    "Titan",
    "Ultra",
    "Vanguard",
    "Vector",
    "Vertex",
)

_EDITIONS: tuple[str, ...] = (
    "Standard",
    "Plus",
    "Pro",
    "Business",
    "Enterprise",
    "Ultimate",
    "Compact",
    "Rackmount",
    "Series A",
    "Series X",
    "Gen 2",
    "Gen 3",
)

_CATEGORY_NOUNS: dict[str, tuple[str, ...]] = {
    "Hardware": (
        "Compute Blade",
        "Workstation",
        "Rack Server",
        "Edge Appliance",
        "Tower Chassis",
        "Power Supply Unit",
    ),
    "Software": (
        "Analytics Suite",
        "Database Engine",
        "Workflow Manager",
        "ERP License",
        "Compiler Toolkit",
        "Monitoring Console",
    ),
    "Services": (
        "Architecture Review",
        "Deployment Package",
        "Migration Engagement",
        "Performance Audit",
        "Managed Onboarding",
        "Integration Retainer",
    ),
    "Supplies": (
        "Thermal Label Roll",
        "Toner Cartridge",
        "Cable Management Kit",
        "Rack Mounting Rails",
        "Asset Tag Pack",
        "Maintenance Kit",
    ),
    "Networking": (
        "Managed Switch",
        "Core Router",
        "Access Point",
        "Fiber Transceiver",
        "Load Balancer",
        "SD-WAN Gateway",
    ),
    "Storage": (
        "NVMe Array",
        "SAN Enclosure",
        "Backup Appliance",
        "SSD Drive Pack",
        "Tape Archive Unit",
        "Object Storage Node",
    ),
    "Security": (
        "Next-Gen Firewall",
        "Hardware Security Module",
        "Endpoint Protection Seat",
        "SIEM Collector",
        "Identity Gateway",
        "Zero-Trust Proxy",
    ),
    "Cloud": (
        "Compute Reservation",
        "Kubernetes Cluster Pack",
        "Managed Database Tier",
        "Dedicated Interconnect",
        "CDN Bandwidth Bundle",
        "Serverless Capacity Unit",
    ),
    "Peripherals": (
        "Ultrawide Monitor",
        "Mechanical Keyboard",
        "Docking Station",
        "Conference Camera",
        "Noise-Canceling Headset",
        "Barcode Scanner",
    ),
    "Accessories": (
        "USB-C Hub",
        "Patch Cable Bundle",
        "Laptop Privacy Filter",
        "Surge Protector",
        "Travel Adapter",
        "Monitor Arm",
    ),
    "Training": (
        "Certification Bootcamp",
        "Admin Workshop",
        "Developer Lab Seat",
        "Security Readiness Course",
        "Architecture Masterclass",
        "On-Demand Learning Pass",
    ),
    "Support": (
        "24x7 SLA Plan",
        "Dedicated TAM Coverage",
        "Hardware Replacement Plan",
        "Priority Incident Pack",
        "Extended Warranty",
        "Mission-Critical Support",
    ),
}

# Realistic base list price ranges (inclusive, in whole cents) per category.
_CATEGORY_PRICE_RANGES_CENTS: dict[str, tuple[int, int]] = {
    "Hardware": (25_000, 1_500_000),
    "Software": (4_900, 500_000),
    "Services": (50_000, 2_500_000),
    "Supplies": (499, 25_000),
    "Networking": (15_000, 950_000),
    "Storage": (20_000, 1_800_000),
    "Security": (12_000, 1_200_000),
    "Cloud": (9_900, 800_000),
    "Peripherals": (3_500, 180_000),
    "Accessories": (799, 19_900),
    "Training": (19_900, 450_000),
    "Support": (15_000, 750_000),
}

_CENT_ENDINGS: tuple[int, ...] = (0, 0, 0, 50, 95, 99)


def make_rng(seed: int, namespace: str) -> random.Random:
    """Derive a deterministic isolated Random instance using SHA-256."""
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _generate_price_cents(rng: random.Random, category: str) -> int:
    """Generate a realistic non-negative whole-cent list price for a category."""
    low, high = _CATEGORY_PRICE_RANGES_CENTS[category]
    low_dollars = low // 100
    high_dollars = high // 100
    dollars = rng.randint(low_dollars, high_dollars)
    cents = rng.choice(_CENT_ENDINGS)
    price = dollars * 100 + cents
    if price < low:
        price = low
    elif price > high:
        price = high
    return price


def generate_products_and_tiers(
    seed: int,
    product_count: int = 5_000,
) -> tuple[
    list[tuple[str, str, str, int]],
    list[tuple[int, str, int, int]],
]:
    """Return (products, discount_tiers):
    - products: (sku, name, category, list_price_cents)
    - discount_tiers: (tier_id, category, min_quantity, discount_percent)
    """
    if product_count < 0:
        raise ValueError("product_count must be non-negative")

    rng = make_rng(seed, "products")

    # Determine edge-case counts: at least 5 free and 5 very expensive items
    # whenever product_count >= 10, scaling modestly up to 20 at full scale.
    if product_count >= 10:
        edge_count = max(5, min(20, product_count // 250))
        free_count = edge_count
        expensive_count = edge_count
    else:
        free_count = product_count // 2
        expensive_count = product_count - free_count

    products: list[tuple[str, str, str, int]] = []
    num_categories = len(CATEGORIES)

    for idx in range(product_count):
        sku_num = idx + 1
        sku = f"P-{sku_num:05d}"

        # Guarantee all 12 fixed categories are covered when product_count >= 12.
        if idx < num_categories:
            category = CATEGORIES[idx]
        else:
            category = rng.choice(CATEGORIES)

        adjective = rng.choice(_ADJECTIVES)
        noun = rng.choice(_CATEGORY_NOUNS[category])
        edition = rng.choice(_EDITIONS)
        model_code = rng.randint(100, 999)

        if idx < free_count:
            name = f"{adjective} {noun} {edition} Community Edition {model_code}"
            list_price_cents = 0
        elif idx < free_count + expensive_count:
            name = f"{adjective} {noun} {edition} Flagship Cluster {model_code}"
            # >= 10_000_000 cents ($100,000.00+)
            list_price_cents = rng.randint(100_000, 500_000) * 100
        else:
            name = f"{adjective} {noun} {edition} {model_code}"
            list_price_cents = _generate_price_cents(rng, category)

        products.append((sku, name, category, list_price_cents))

    discount_tiers: list[tuple[int, str, int, int]] = []
    tier_id = 1
    for category in CATEGORIES:
        num_tiers = rng.randint(2, 4)
        min_qty = rng.choice((2, 3, 5, 10))
        discount_pct = rng.randint(3, 10)

        for tier_idx in range(num_tiers):
            if tier_idx > 0:
                min_qty += rng.choice((5, 10, 15, 20, 25, 50))
                discount_pct += rng.randint(3, 10)
            discount_tiers.append((tier_id, category, min_qty, discount_pct))
            tier_id += 1

    return products, discount_tiers
