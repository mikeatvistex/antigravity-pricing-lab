"""Canonical volume-discount and line-pricing rules (whole cents, integer math)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class DiscountTier:
    category: str
    min_quantity: int
    discount_percent: int


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    category: str
    list_price_cents: int


@dataclass(frozen=True)
class PricedLine:
    sku: str
    quantity: int
    unit_price_cents: int
    discount_percent: int
    gross_cents: int
    net_cents: int


def get_discount_percent(
    category: str,
    quantity: int,
    tiers: Iterable[DiscountTier],
) -> int:
    """Return the discount percent of the highest tier whose min_quantity <= quantity."""
    if quantity <= 0:
        raise ValueError("quantity must be greater than zero")

    best_percent = 0
    best_min_quantity = 0
    category_lower = category.lower()

    for tier in tiers:
        if tier.category.lower() != category_lower:
            continue
        if quantity >= tier.min_quantity and tier.min_quantity >= best_min_quantity:
            best_percent = tier.discount_percent
            best_min_quantity = tier.min_quantity

    return best_percent


def price_line(
    product: Product,
    quantity: int,
    tiers: Iterable[DiscountTier],
) -> PricedLine:
    """Price one order line using integer half-away-from-zero cent rounding."""
    if quantity <= 0:
        raise ValueError(f"Quantity for {product.sku} must be greater than zero.")

    percent = get_discount_percent(product.category, quantity, tiers)
    gross = product.list_price_cents * quantity
    net = (gross * (100 - percent) + 50) // 100
    return PricedLine(
        sku=product.sku,
        quantity=quantity,
        unit_price_cents=product.list_price_cents,
        discount_percent=percent,
        gross_cents=gross,
        net_cents=net,
    )
