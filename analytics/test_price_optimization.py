"""Unit tests for governed Price Optimization analytics (analytics/METRICS.md)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from analytics.price_optimization import (
    compute_use_case_4_bridge,
    compute_use_cases_1_to_3,
)
from datagen.__main__ import main as datagen_main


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
    finally:
        conn.close()
