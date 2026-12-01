"""Deterministic generator for the `customers` table."""

from __future__ import annotations

import hashlib
import random

_SEGMENTS: tuple[str, ...] = ("Enterprise", "MidMarket", "SMB")

# Weighted ISO 3166-1 alpha-2 country codes (total weight = 100).
_COUNTRY_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("US", 30),
    ("DE", 10),
    ("GB", 10),
    ("CA", 8),
    ("FR", 7),
    ("JP", 6),
    ("BR", 5),
    ("AU", 5),
    ("NL", 4),
    ("SE", 4),
    ("MX", 4),
    ("IN", 4),
    ("ES", 1),
    ("GR", 1),
    ("AE", 1),
)

_COUNTRY_TABLE: tuple[str, ...] = tuple(
    code for code, weight in _COUNTRY_WEIGHTS for _ in range(weight)
)

_NAME_PREFIXES: tuple[str, ...] = (
    "Acme",
    "Apex",
    "Atlas",
    "Aurora",
    "Beacon",
    "BlueRidge",
    "Cascade",
    "Cedar",
    "Cobalt",
    "Crestview",
    "Delta",
    "Emerald",
    "Evergreen",
    "Falcon",
    "Frontier",
    "Granite",
    "Harbor",
    "Helios",
    "Horizon",
    "Ironwood",
    "Keystone",
    "Lakeview",
    "Meridian",
    "Monarch",
    "Nimbus",
    "Nordic",
    "Northstar",
    "Oakridge",
    "Orion",
    "Pacific",
    "Pinnacle",
    "Pioneer",
    "Polaris",
    "Quantum",
    "Redwood",
    "Riverbend",
    "Silverline",
    "Solstice",
    "Sterling",
    "Summit",
    "Timberline",
    "Trident",
    "Vanguard",
    "Vector",
    "Veridian",
    "Vertex",
    "Westbridge",
    "Zenith",
)

_NAME_MIDDLES: tuple[str, ...] = (
    "Advanced",
    "Allied",
    "Commercial",
    "Continental",
    "Digital",
    "Dynamic",
    "Enterprise",
    "Federal",
    "Global",
    "Industrial",
    "Integrated",
    "International",
    "Logistics",
    "Manufacturing",
    "Metropolitan",
    "National",
    "Network",
    "Operations",
    "Precision",
    "Regional",
    "Scientific",
    "Solutions",
    "Strategic",
    "Supply",
    "Systems",
    "Technical",
    "Technologies",
    "Unified",
)

_NAME_SUFFIXES: tuple[str, ...] = (
    "Inc.",
    "LLC",
    "Corp.",
    "Ltd.",
    "Group",
    "Holdings",
    "Partners",
    "Industries",
    "Enterprises",
    "Associates",
    "Co.",
    "GmbH",
    "SAS",
    "BV",
    "AB",
    "AG",
)

_ACCENTED_NAMES: tuple[str, ...] = (
    "Société Générale Électrique",
    "Müller & Söhne GmbH",
    "José García Logística",
    "Björk & Söner AB",
    "Château Réseau SARL",
    "Übersee Handel AG",
    "François Lefèvre Conseil",
    "São Paulo Engenharia Ltda.",
)

_APOSTROPHE_NAMES: tuple[str, ...] = (
    "O'Connor Supply Co.",
    "D'Angelo Industrial",
    "L'Atelier Numérique",
    "St. John's Systems Ltd.",
    "O'Sullivan Freight Partners",
    "D'Amico Precision Corp.",
)

_NON_LATIN_NAMES: tuple[str, ...] = (
    "東京テクノロジー株式会社",
    "大阪システムズ合同会社",
    "شركة النور للتجارة",
    "مجموعة الأفق للتقنية",
    "Αθηνά Τεχνολογίες",
    "Όλυμπος Εφοδιαστική",
    "СеверТех Групп",
    "ВостокИнвест Холдинг",
)


def _exact_len_name(prefix: str, target_length: int = 200) -> str:
    """Build a deterministic ASCII company name of exact character length."""
    filler = " International Enterprise Supply Chain and Infrastructure Solutions"
    suffix = " Holdings Corp."
    body = prefix
    while len(body) + len(suffix) < target_length:
        body += filler
    max_body = target_length - len(suffix)
    trimmed = body[:max_body].rstrip()
    if len(trimmed) < max_body:
        trimmed = trimmed + ("X" * (max_body - len(trimmed)))
    result = trimmed + suffix
    if len(result) != target_length:
        raise ValueError(f"Expected name length {target_length}, got {len(result)}")
    return result


_LONG_200_NAMES: tuple[str, ...] = (
    _exact_len_name("Northstar Consolidated Global Logistics"),
    _exact_len_name("Meridian Precision Manufacturing"),
    _exact_len_name("Pinnacle Integrated Cloud Networks"),
    _exact_len_name("Vanguard Continental Distribution"),
    _exact_len_name("Sterling Industrial Automation"),
    _exact_len_name("Horizon Strategic Procurement"),
)

# Guaranteed edge-case names placed in the earliest customer records so they are
# present at both full scale and reduced test scales.
_GUARANTEED_EDGE_NAMES: tuple[str, ...] = (
    _ACCENTED_NAMES[0],
    _ACCENTED_NAMES[1],
    _ACCENTED_NAMES[2],
    _APOSTROPHE_NAMES[0],
    _APOSTROPHE_NAMES[1],
    _NON_LATIN_NAMES[0],  # Japanese
    _NON_LATIN_NAMES[2],  # Arabic
    _NON_LATIN_NAMES[4],  # Greek
    _NON_LATIN_NAMES[6],  # Cyrillic
    _LONG_200_NAMES[0],
    _LONG_200_NAMES[1],
    _LONG_200_NAMES[2],
    _LONG_200_NAMES[3],
    _LONG_200_NAMES[4],
    _LONG_200_NAMES[5],
)


def make_rng(seed: int, namespace: str) -> random.Random:
    """Derive an isolated deterministic RNG for a module namespace."""
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _pick_segment(rng: random.Random) -> str:
    """Return a segment with roughly 15% Enterprise, 30% MidMarket, 55% SMB."""
    roll = rng.randrange(100)
    if roll < 15:
        return _SEGMENTS[0]
    if roll < 45:
        return _SEGMENTS[1]
    return _SEGMENTS[2]


def _pick_name(rng: random.Random, index: int) -> str:
    """Generate a deterministic customer name with realistic and edge-case variety."""
    if index < len(_GUARANTEED_EDGE_NAMES):
        return _GUARANTEED_EDGE_NAMES[index]

    style = rng.randrange(100)
    if style < 2:
        base = _ACCENTED_NAMES[rng.randrange(len(_ACCENTED_NAMES))]
        return f"{base} #{index + 1}"
    if style < 4:
        base = _APOSTROPHE_NAMES[rng.randrange(len(_APOSTROPHE_NAMES))]
        return f"{base} #{index + 1}"
    if style < 6:
        base = _NON_LATIN_NAMES[rng.randrange(len(_NON_LATIN_NAMES))]
        return f"{base} {index + 1}"

    prefix = _NAME_PREFIXES[rng.randrange(len(_NAME_PREFIXES))]
    middle = _NAME_MIDDLES[rng.randrange(len(_NAME_MIDDLES))]
    suffix = _NAME_SUFFIXES[rng.randrange(len(_NAME_SUFFIXES))]
    return f"{prefix} {middle} {suffix}"


def generate_customers(
    seed: int,
    count: int = 50_000,
) -> list[tuple[str, str, str, str, str | None]]:
    """Return rows as (customer_id, name, segment, country_code, parent_customer_id)."""
    if count < 0:
        raise ValueError(f"count must be non-negative, got {count}")

    rng = make_rng(seed, "customers")
    rows: list[tuple[str, str, str, str, str | None]] = []
    level1_ids: list[str] = []
    level2_ids: list[str] = []

    for index in range(count):
        customer_id = f"C-{index + 1:06d}"
        name = _pick_name(rng, index)
        segment = _pick_segment(rng)
        country_code = _COUNTRY_TABLE[rng.randrange(len(_COUNTRY_TABLE))]

        parent_customer_id: str | None
        if index == 0:
            parent_customer_id = None
            level1_ids.append(customer_id)
        elif index == 1:
            parent_customer_id = level1_ids[0]
            level2_ids.append(customer_id)
        elif index == 2:
            parent_customer_id = level2_ids[0]
        else:
            hierarchy_roll = rng.randrange(100)
            if hierarchy_roll < 80:
                parent_customer_id = None
                level1_ids.append(customer_id)
            elif hierarchy_roll < 94:
                parent_customer_id = level1_ids[rng.randrange(len(level1_ids))]
                level2_ids.append(customer_id)
            else:
                parent_customer_id = level2_ids[rng.randrange(len(level2_ids))]

        rows.append((customer_id, name, segment, country_code, parent_customer_id))

    return rows
