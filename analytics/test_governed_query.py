"""Unit tests for the governed semantic layer and runtime SQL guardrails."""

from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from analytics.governed_query import (
    GovernanceViolation,
    install_semantic_views,
    main as governed_main,
    run_governed_bridge,
    run_governed_query,
    validate_governed_sql,
)
from datagen.__main__ import main as datagen_main

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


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
        "SELECT sensitivity_class, COUNT(*) AS lines, SUM(net_margin_cents) AS nm, SUM(is_contracted) AS c_lines "
        "FROM v_governed_sales WHERE order_year = '2026' GROUP BY sensitivity_class ORDER BY sensitivity_class",
    )
    assert cols == ["sensitivity_class", "lines", "nm", "c_lines"]
    assert len(rows) == 5

    b = run_governed_bridge(str(db_path), where_clause="sensitivity_class = 'Watchful Customer'")
    assert b["y1_rev"] + b["rev_vol"] + b["rev_price"] == b["y2_rev"]
    assert b["y1_nm"] + b["mar_vol"] + b["mar_price"] + b["mar_cost"] + b["mar_cts"] == b["y2_nm"]
    assert b["y1_contracted_lines"] >= 0
    assert b["y2_contracted_lines"] >= 0
    assert 0 <= b["y1_contracted_rev"] <= b["y1_rev"]
    assert 0 <= b["y2_contracted_rev"] <= b["y2_rev"]


def test_governed_bridge_contracted_lines_explicit(tmp_path: Path, capsys):
    db_path = tmp_path / "gov_contracted.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO products VALUES ('P-00001', 'Widget A', 'EA', 'USD', 6000, 10000, -1.2, 'High', 'Premium')"
        )
        conn.execute(
            "INSERT INTO customers VALUES ('C-000001', 'Acme Corp', 5.0, 'Loyal Customer')"
        )
        conn.execute("INSERT INTO orders VALUES ('O-0000001', '2025-05-01', 'C-000001')")
        conn.execute("INSERT INTO orders VALUES ('O-0000002', '2026-06-01', 'C-000001')")
        # Year 1: 1 contracted ($80.00) + 1 non-contracted ($120.00) -> 40.00%
        conn.execute(
            "INSERT INTO order_lines VALUES (1, 'O-0000001', 1, 'P-00001', 1, 'EA', 'USD', 6000, 10000, 2000, 8000, 6000, 300, 1)"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (2, 'O-0000001', 2, 'P-00001', 2, 'EA', 'USD', 6000, 10000, 8000, 12000, 12000, 500, 0)"
        )
        # Year 2: 2 contracted ($90.00 + $60.00 = $150.00) + 1 non-contracted ($50.00) -> 75.00%
        conn.execute(
            "INSERT INTO order_lines VALUES (3, 'O-0000002', 1, 'P-00001', 1, 'EA', 'USD', 6300, 10500, 1500, 9000, 6300, 350, 1)"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (4, 'O-0000002', 2, 'P-00001', 1, 'EA', 'USD', 6300, 10500, 4500, 6000, 6300, 350, 1)"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (5, 'O-0000002', 3, 'P-00001', 1, 'EA', 'USD', 6300, 10500, 5500, 5000, 6300, 350, 0)"
        )
        conn.commit()
    finally:
        conn.close()

    install_semantic_views(str(db_path))

    cols, rows, _ = run_governed_query(
        str(db_path),
        "SELECT order_year, is_contracted, COUNT(*) AS cnt, SUM(net_sale_amount_cents) AS rev "
        "FROM v_governed_sales GROUP BY order_year, is_contracted ORDER BY order_year, is_contracted",
    )
    assert cols == ["order_year", "is_contracted", "cnt", "rev"]
    assert rows == [
        ("2025", 0, 1, 12000),
        ("2025", 1, 1, 8000),
        ("2026", 0, 1, 5000),
        ("2026", 1, 2, 15000),
    ]

    b = run_governed_bridge(str(db_path), where_clause="sensitivity_class = 'Loyal Customer'")
    assert b["y1_rev"] == 20000
    assert b["y2_rev"] == 20000
    assert b["y1_rev"] + b["rev_vol"] + b["rev_price"] == b["y2_rev"]
    assert b["y1_nm"] + b["mar_vol"] + b["mar_price"] + b["mar_cost"] + b["mar_cts"] == b["y2_nm"]
    assert b["y1_contracted_lines"] == 1
    assert b["y1_contracted_rev"] == 8000
    assert b["y2_contracted_lines"] == 2
    assert b["y2_contracted_rev"] == 15000

    rc = governed_main(["--db", str(db_path), "--bridge", "--where", "sensitivity_class = 'Loyal Customer'"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Contracted: Y1 1 lines ($80.00, 40.00%) | Y2 2 lines ($150.00, 75.00%)" in out
