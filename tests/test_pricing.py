"""Unit tests for the starter Price Optimization rules and summary CLI."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from pricing.rules import price_line
from pricing.sample_data import ensure_sample_db
from pricing.summary import get_customer_summary, get_table_counts


def test_price_line_accounting_identities():
    pl = price_line(
        material_id="P-00001",
        qty=20,
        unit_cost_cents=8767,
        list_price_cents=11054,
        customer_discount_percent=6.4,
    )
    gross = 11054 * 20
    assert pl.discount_amount_cents == (gross * 640 + 5000) // 10000
    assert pl.net_sale_amount_cents == gross - pl.discount_amount_cents
    assert pl.cogs_cents == 8767 * 20
    assert pl.cts_cents == (pl.cogs_cents * 3 + 50) // 100 + 150
    assert pl.net_margin_cents == pl.net_sale_amount_cents - pl.cogs_cents - pl.cts_cents


def test_price_line_rejects_non_positive_quantity():
    with pytest.raises(ValueError):
        price_line("P-00001", 0, 5000, 7000, 5.0)


def test_sample_db_and_customer_summary(tmp_path: Path):
    db_path = ensure_sample_db(tmp_path / "sample.db")
    conn = sqlite3.connect(db_path)
    try:
        counts = get_table_counts(conn)
        assert counts == {
            "products": 5,
            "customers": 5,
            "competitor_prices": 5,
            "orders": 3,
            "order_lines": 5,
        }
        summary = get_customer_summary(conn, "C-000001")
        assert summary.order_count == 2
        assert summary.net_revenue_cents > 0
        assert summary.net_margin_cents < summary.net_revenue_cents
    finally:
        conn.close()


def test_customer_summary_uses_single_indexed_query(tmp_path: Path):
    db_path = ensure_sample_db(tmp_path / "sample.db")
    conn = sqlite3.connect(db_path)
    try:
        executed: list[str] = []
        conn.set_trace_callback(executed.append)
        get_customer_summary(conn, "C-000001")
        conn.set_trace_callback(None)
        assert len(executed) == 1

        plan = " | ".join(
            r[3]
            for r in conn.execute("EXPLAIN QUERY PLAN " + executed[0]).fetchall()
        )
        assert "idx_orders_customer_id" in plan
        assert "idx_order_lines_order_id" in plan
    finally:
        conn.close()
