"""Unit tests for the starter pricing rules and summary CLI."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from pricing.rules import DiscountTier, Product, get_discount_percent, price_line
from pricing.sample_data import ensure_sample_db
from pricing.summary import get_customer_summary, get_table_counts

HARDWARE_TIERS = [
    DiscountTier("Hardware", 10, 5),
    DiscountTier("Hardware", 50, 10),
    DiscountTier("Hardware", 100, 15),
]


def test_discount_tier_boundaries_are_inclusive():
    assert get_discount_percent("Hardware", 9, HARDWARE_TIERS) == 0
    assert get_discount_percent("Hardware", 10, HARDWARE_TIERS) == 5
    assert get_discount_percent("Hardware", 49, HARDWARE_TIERS) == 5
    assert get_discount_percent("Hardware", 50, HARDWARE_TIERS) == 10
    assert get_discount_percent("Hardware", 99, HARDWARE_TIERS) == 10
    assert get_discount_percent("Hardware", 100, HARDWARE_TIERS) == 15
    assert get_discount_percent("Hardware", 500, HARDWARE_TIERS) == 15


def test_price_line_uses_half_away_from_zero_rounding():
    # 30 cents * 1 qty at 5% off = 28.5 -> rounds half-away-from-zero to 29 cents
    item = Product("P-99999", "Tiny Item", "Hardware", 30)
    tiers = [DiscountTier("Hardware", 1, 5)]
    priced = price_line(item, 1, tiers)
    assert priced.gross_cents == 30
    assert priced.net_cents == 29


def test_price_line_rejects_non_positive_quantity():
    item = Product("P-00001", "Rack Server", "Hardware", 1000)
    with pytest.raises(ValueError):
        price_line(item, 0, HARDWARE_TIERS)


def test_sample_db_and_customer_summary(tmp_path: Path):
    db_path = ensure_sample_db(tmp_path / "sample.db")
    conn = sqlite3.connect(db_path)
    try:
        counts = get_table_counts(conn)
        assert counts == {
            "customers": 5,
            "products": 8,
            "discount_tiers": 9,
            "orders": 3,
            "order_lines": 6,
        }
        summary = get_customer_summary(conn, "C-000002")
        assert summary.order_count == 2
        # O-0000001: P-00003 (12999 * 25, 5% off -> 308726) + P-00008 (1899 * 40, 5% off -> 72162)
        # O-0000003: P-00002 (89900 * 75, 10% off -> 6068250)
        assert summary.total_cents == 308726 + 72162 + 6068250
    finally:
        conn.close()
