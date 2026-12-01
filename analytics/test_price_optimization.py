"""Unit tests for the Price Optimization generator, validator, and Use Cases 1-4."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from analytics.price_optimization import (
    compute_use_case_4_bridge,
    compute_use_cases_1_to_3,
)
from datagen.__main__ import main as datagen_main
from datagen.validate import validate_database


def test_small_scale_pipeline_and_use_cases(tmp_path: Path):
    db_path = tmp_path / "price_opt_small.db"
    # 0.005 scale = 5,000 orders / ~20,000 order lines (fast unit test)
    rc = datagen_main(["--db", str(db_path), "--seed", "20261129", "--scale", "0.005"])
    assert rc == 0

    checks = validate_database(str(db_path), scale=0.005)
    assert all(passed for _, passed, _ in checks), f"Failed checks: {[c for c in checks if not c[1]]}"

    conn = sqlite3.connect(db_path)
    try:
        opt_rows = compute_use_cases_1_to_3(conn)
        assert len(opt_rows) == 50
        # Verify empirical PED has negative slope and tracks true_ped reasonably closely
        avg_abs_err = sum(abs(r.estimated_ped - r.true_ped) for r in opt_rows) / len(opt_rows)
        assert avg_abs_err < 0.35
        # Verify constrained price always respects the effective range
        for r in opt_rows:
            assert r.eff_min_cents <= r.constrained_price_cents <= r.eff_max_cents

        bridge = compute_use_case_4_bridge(conn)
        # Exact cent-accurate revenue bridge reconciliation
        assert (
            bridge.y1_revenue_cents
            + bridge.rev_volume_effect_cents
            + bridge.rev_price_effect_cents
            == bridge.y2_revenue_cents
        )
        # Exact cent-accurate margin bridge reconciliation
        assert (
            bridge.y1_margin_cents
            + bridge.margin_volume_effect_cents
            + bridge.margin_price_effect_cents
            + bridge.margin_cost_inflation_cents
            + bridge.margin_cts_effect_cents
            == bridge.y2_margin_cents
        )
        # Year 2 has real positive volume growth and negative cost inflation effect
        assert bridge.rev_volume_effect_cents > 0
        assert bridge.margin_cost_inflation_cents < 0
    finally:
        conn.close()
