"""Unit tests for the governed semantic layer and runtime SQL guardrails."""

from __future__ import annotations

from pathlib import Path

import pytest

from analytics.governed_query import (
    GovernanceViolation,
    install_semantic_views,
    run_governed_bridge,
    run_governed_query,
    validate_governed_sql,
)
from datagen.__main__ import main as datagen_main


def test_guardrails_block_raw_table_and_writes():
    with pytest.raises(GovernanceViolation, match="raw table 'order_lines'"):
        validate_governed_sql("SELECT SUM(net_sale_amount_cents - cogs_cents) FROM order_lines")
    with pytest.raises(GovernanceViolation, match="Only read-only"):
        validate_governed_sql("DELETE FROM v_governed_sales")
    with pytest.raises(GovernanceViolation, match="governed"):
        validate_governed_sql("SELECT COUNT(*) FROM products")


def test_semantic_views_and_dynamic_bridge(tmp_path: Path):
    db_path = tmp_path / "gov_test.db"
    assert datagen_main(["--db", str(db_path), "--seed", "20261129", "--scale", "0.005"]) == 0
    install_semantic_views(str(db_path))

    cols, rows, _ = run_governed_query(
        str(db_path),
        "SELECT sensitivity_class, COUNT(*) AS lines, SUM(net_margin_cents) AS nm "
        "FROM v_governed_sales WHERE order_year = '2026' GROUP BY sensitivity_class ORDER BY sensitivity_class",
    )
    assert cols == ["sensitivity_class", "lines", "nm"]
    assert len(rows) == 5

    b = run_governed_bridge(str(db_path), where_clause="sensitivity_class = 'Watchful Customer'")
    assert b["y1_rev"] + b["rev_vol"] + b["rev_price"] == b["y2_rev"]
    assert b["y1_nm"] + b["mar_vol"] + b["mar_price"] + b["mar_cost"] + b["mar_cts"] == b["y2_nm"]
