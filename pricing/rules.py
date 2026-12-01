"""Canonical Price Optimization line-accounting rules (whole cents, integer math)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PricedLine:
    material_id: str
    qty: int
    unit_cost_cents: int
    list_price_cents: int
    discount_amount_cents: int
    net_sale_amount_cents: int
    cogs_cents: int
    cts_cents: int

    @property
    def gross_margin_cents(self) -> int:
        return self.net_sale_amount_cents - self.cogs_cents

    @property
    def net_margin_cents(self) -> int:
        return self.net_sale_amount_cents - self.cogs_cents - self.cts_cents


def price_line(
    material_id: str,
    qty: int,
    unit_cost_cents: int,
    list_price_cents: int,
    customer_discount_percent: float,
) -> PricedLine:
    """Compute exact integer-cent line accounting for a Price Optimization order line.

    - gross = list_price_cents * qty
    - discount_amount = round(gross * discount_bp / 10000) half-away-from-zero
    - net_sale = gross - discount_amount
    - cogs = unit_cost_cents * qty
    - cts (Cost-to-Serve) = 3% of cogs (half-away-from-zero) + $1.50 (150 cents) per line
    """
    if qty <= 0:
        raise ValueError(f"Quantity for {material_id} must be greater than zero.")
    if unit_cost_cents < 0 or list_price_cents < 0:
        raise ValueError("Prices and costs must be non-negative.")

    disc_bp = round(customer_discount_percent * 100)
    gross = list_price_cents * qty
    discount_amt = (gross * disc_bp + 5000) // 10000
    net_sale = gross - discount_amt
    cogs = unit_cost_cents * qty
    cts = (cogs * 3 + 50) // 100 + 150

    return PricedLine(
        material_id=material_id,
        qty=qty,
        unit_cost_cents=unit_cost_cents,
        list_price_cents=list_price_cents,
        discount_amount_cents=discount_amt,
        net_sale_amount_cents=net_sale,
        cogs_cents=cogs,
        cts_cents=cts,
    )
