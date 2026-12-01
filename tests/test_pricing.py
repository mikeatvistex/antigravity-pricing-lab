"""Unit tests for the starter Price Optimization rules and summary CLI."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from pricing.rules import CustomerContract, find_active_contract, price_line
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
    assert pl.is_contracted == 0


def test_price_line_contract_replaces_list_and_does_not_stack_discount():
    pl = price_line(
        material_id="P-00001",
        qty=20,
        unit_cost_cents=8767,
        list_price_cents=11054,
        customer_discount_percent=6.4,
        contract_price_cents=9800,
    )
    assert pl.list_price_cents == 9800
    assert pl.discount_amount_cents == 0
    assert pl.net_sale_amount_cents == 9800 * 20
    assert pl.cogs_cents == 8767 * 20
    assert pl.cts_cents == (pl.cogs_cents * 3 + 50) // 100 + 150
    assert pl.net_margin_cents == pl.net_sale_amount_cents - pl.cogs_cents - pl.cts_cents
    assert pl.is_contracted == 1


def test_find_active_contract_inclusive_boundaries():
    contract = CustomerContract(
        customer_id="C-000001",
        material_id="P-00001",
        contract_price_cents=9800,
        start_date="2025-01-01",
        end_date="2025-12-31",
    )
    contracts = [contract]

    # Inclusive start and end dates match
    assert find_active_contract(contracts, "C-000001", "P-00001", "2025-01-01") == contract
    assert find_active_contract(contracts, "C-000001", "P-00001", "2025-06-15") == contract
    assert find_active_contract(contracts, "C-000001", "P-00001", "2025-12-31") == contract

    # Day before start_date and day after end_date are excluded
    assert find_active_contract(contracts, "C-000001", "P-00001", "2024-12-31") is None
    assert find_active_contract(contracts, "C-000001", "P-00001", "2026-01-01") is None

    # Non-matching customer or material are excluded
    assert find_active_contract(contracts, "C-000002", "P-00001", "2025-06-15") is None
    assert find_active_contract(contracts, "C-000001", "P-00002", "2025-06-15") is None


def test_price_line_rejects_non_positive_quantity():
    with pytest.raises(ValueError):
        price_line("P-00001", 0, 5000, 7000, 5.0)


def test_price_line_rejects_negative_contract_price():
    with pytest.raises(ValueError):
        price_line("P-00001", 5, 5000, 7000, 5.0, contract_price_cents=-1)


def test_sample_db_and_customer_summary(tmp_path: Path):
    db_path = ensure_sample_db(tmp_path / "sample.db")
    conn = sqlite3.connect(db_path)
    try:
        counts = get_table_counts(conn)
        assert counts == {
            "products": 5,
            "customers": 5,
            "competitor_prices": 5,
            "customer_contracts": 2,
            "orders": 3,
            "order_lines": 5,
        }
        summary = get_customer_summary(conn, "C-000001")
        assert summary.order_count == 2
        assert summary.net_revenue_cents > 0
        assert summary.net_margin_cents < summary.net_revenue_cents
        assert summary.contracted_line_count == 1

        summary_c2 = get_customer_summary(conn, "C-000002")
        assert summary_c2.order_count == 1
        assert summary_c2.contracted_line_count == 1

        summary_c3 = get_customer_summary(conn, "C-000003")
        assert summary_c3.order_count == 0
        assert summary_c3.contracted_line_count == 0
    finally:
        conn.close()


def test_customer_summary_uses_single_indexed_query(tmp_path: Path):
    db_path = ensure_sample_db(tmp_path / "sample.db")
    conn = sqlite3.connect(db_path)
    try:
        executed: list[str] = []
        conn.set_trace_callback(executed.append)
        summary = get_customer_summary(conn, "C-000001")
        conn.set_trace_callback(None)
        assert len(executed) == 1
        assert summary.contracted_line_count == 1

        plan = " | ".join(
            r[3]
            for r in conn.execute("EXPLAIN QUERY PLAN " + executed[0]).fetchall()
        )
        assert "idx_orders_customer_id" in plan
        assert "idx_order_lines_order_id" in plan
    finally:
        conn.close()
