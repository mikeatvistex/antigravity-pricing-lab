"""Unit tests for governed Price Optimization analytics (analytics/METRICS.md)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from analytics.price_optimization import (
    compute_use_case_4_bridge,
    compute_use_cases_1_to_3,
    main as price_opt_main,
)
from datagen.__main__ import main as datagen_main

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def test_governed_use_cases_and_exact_bridge_reconciliation(tmp_path: Path):
    db_path = tmp_path / "price_opt_test.db"
    rc = datagen_main(["--db", str(db_path), "--seed", "20261129", "--scale", "0.005"])
    assert rc == 0

    conn = sqlite3.connect(db_path)
    try:
        opt_rows = compute_use_cases_1_to_3(conn)
        assert len(opt_rows) == 50

        # Empirical PED tracks ground-truth true_ped
        avg_err = sum(abs(r.estimated_ped - r.true_ped) for r in opt_rows) / len(opt_rows)
        assert avg_err < 0.35

        # Every constrained price respects [eff_min, eff_max] and escalation flag matches sign
        for r in opt_rows:
            assert r.eff_min_cents <= r.constrained_price_cents <= r.eff_max_cents
            assert r.negative_margin_escalation == (r.constrained_margin_pct < 0)

        # Exact cent-accurate bridge reconciliation
        bridge = compute_use_case_4_bridge(conn)
        assert (
            bridge.y1_revenue_cents
            + bridge.rev_volume_effect_cents
            + bridge.rev_price_effect_cents
            == bridge.y2_revenue_cents
        )
        assert (
            bridge.y1_margin_cents
            + bridge.margin_volume_effect_cents
            + bridge.margin_price_effect_cents
            + bridge.margin_cost_inflation_cents
            + bridge.margin_cts_effect_cents
            == bridge.y2_margin_cents
        )
        assert bridge.rev_volume_effect_cents > 0
        assert bridge.margin_cost_inflation_cents < 0
        assert bridge.y1_contracted_lines >= 0
        assert bridge.y2_contracted_lines >= 0
        assert 0 <= bridge.y1_contracted_rev_cents <= bridge.y1_revenue_cents
        assert 0 <= bridge.y2_contracted_rev_cents <= bridge.y2_revenue_cents
    finally:
        conn.close()


def test_bridge_contracted_lines_flag_explicit(tmp_path: Path, capsys):
    db_path = tmp_path / "contracted_bridge.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO products VALUES ('P-00001', 'Widget A', 'EA', 'USD', 6000, 10000, -1.2, 'High', 'Premium')"
        )
        conn.execute(
            "INSERT INTO customers VALUES ('C-000001', 'Acme Corp', 5.0, 'Loyal Customer')"
        )
        conn.execute(
            "INSERT INTO competitor_prices VALUES ('P-00001', 'RivalCo', 9500, 9800)"
        )
        conn.execute("INSERT INTO margin_constraints VALUES ('Premium', 20.0)")
        conn.execute("INSERT INTO revenue_constraints VALUES ('High', 5.0)")
        conn.execute("INSERT INTO competitor_constraints VALUES ('Premium', 'High', 2.0)")
        conn.execute("INSERT INTO orders VALUES ('O-0000001', '2025-03-10', 'C-000001')")
        conn.execute("INSERT INTO orders VALUES ('O-0000002', '2026-04-15', 'C-000001')")
        # Year 1: 1 contracted line ($90.00 net) + 1 non-contracted line ($100.00 net)
        conn.execute(
            "INSERT INTO order_lines VALUES (1, 'O-0000001', 1, 'P-00001', 2, 'EA', 'USD', 6000, 10000, 11000, 9000, 5000, 400, 1)"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (2, 'O-0000001', 2, 'P-00001', 1, 'EA', 'USD', 6000, 10000, 0, 10000, 6000, 300, 0)"
        )
        # Year 2: 2 contracted lines ($95.00 + $85.00 = $180.00 net) + 1 non-contracted line ($120.00 net)
        conn.execute(
            "INSERT INTO order_lines VALUES (3, 'O-0000002', 1, 'P-00001', 2, 'EA', 'USD', 6200, 10500, 11500, 9500, 5200, 450, 1)"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (4, 'O-0000002', 2, 'P-00001', 2, 'EA', 'USD', 6200, 10500, 12500, 8500, 5200, 450, 1)"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (5, 'O-0000002', 3, 'P-00001', 1, 'EA', 'USD', 6200, 10500, 0, 12000, 6200, 350, 0)"
        )
        conn.commit()

        bridge = compute_use_case_4_bridge(conn)
        assert bridge.y1_revenue_cents == 19000
        assert bridge.y2_revenue_cents == 30000
        assert bridge.y1_contracted_lines == 1
        assert bridge.y1_contracted_rev_cents == 9000
        assert bridge.y2_contracted_lines == 2
        assert bridge.y2_contracted_rev_cents == 18000
        assert (
            bridge.y1_revenue_cents
            + bridge.rev_volume_effect_cents
            + bridge.rev_price_effect_cents
            == bridge.y2_revenue_cents
        )
        assert (
            bridge.y1_margin_cents
            + bridge.margin_volume_effect_cents
            + bridge.margin_price_effect_cents
            + bridge.margin_cost_inflation_cents
            + bridge.margin_cts_effect_cents
            == bridge.y2_margin_cents
        )
    finally:
        conn.close()

    rc = price_opt_main(["--db", str(db_path), "--top", "1"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Contracted Lines Flag:" in out
    assert "1 lines | $90.00 (47.37% of net revenue)" in out
    assert "2 lines | $180.00 (60.00% of net revenue)" in out
