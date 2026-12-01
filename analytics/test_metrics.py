"""Unit tests for governed analytics metrics (analytics/metrics.py & forecast.py)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from analytics.forecast import run_forecast
from analytics.metrics import (
    get_customer_revenue,
    get_naive_fanout_revenue,
    get_top_discount_leakage,
    price_line_cents,
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def _make_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def test_half_away_from_zero_rounding_matches_quote_calculator():
    # 101 cents * 1 qty at 5% discount -> gross=101, net=95.95 -> rounds to 96
    assert price_line_cents(101, 1, 5) == (101, 96, 5)
    # 10 cents * 1 qty at 5% discount -> gross=10, net=9.5 -> half away from zero = 10 (NOT 10 vs 9!)
    assert price_line_cents(10, 1, 5) == (10, 10, 0)
    # 30 cents * 1 qty at 5% discount -> gross=30, net=28.5 -> half away from zero = 29 (banker's round() gives 28!)
    assert price_line_cents(30, 1, 5) == (30, 29, 1)
    assert round(30 * 0.95) == 28  # proves Python round() would drift by 1 cent!


def test_no_sql_join_fanout_and_exact_tier_boundary():
    conn = _make_db()
    conn.execute("INSERT INTO customers VALUES ('C-000001', 'Parent', 'Enterprise', 'US', NULL)")
    conn.execute("INSERT INTO products VALUES ('P-00001', 'Widget', 'Hardware', 1000)")
    # Qualifying for qty=100 matches ALL THREE tiers (10, 50, 100)!
    conn.executemany(
        "INSERT INTO discount_tiers (tier_id, category, min_quantity, discount_percent) VALUES (?, ?, ?, ?)",
        [(1, "Hardware", 10, 5), (2, "Hardware", 50, 10), (3, "Hardware", 100, 15)],
    )
    conn.execute("INSERT INTO orders VALUES ('O-0000001', 'C-000001', '2025-05-01')")
    conn.execute("INSERT INTO order_lines VALUES (1, 'O-0000001', 1, 'P-00001', 100)")

    rev = get_customer_revenue(conn, "C-000001", 2025)
    # Gross = 100 * 1000 = 100_000; 15% discount -> Net = 85_000
    assert rev.direct_gross_cents == 100_000
    assert rev.direct_net_cents == 85_000

    # Naive JOIN fan-out produces 3 rows (95_000 + 90_000 + 85_000 = 270_000)!
    naive = get_naive_fanout_revenue(conn, "C-000001", 2025)
    assert naive == 270_000
    assert naive > rev.direct_net_cents * 3

    leakage = get_top_discount_leakage(conn, 2025, top_n=3)
    assert len(leakage) == 1
    assert leakage[0].discount_cents == 15_000


def test_direct_vs_household_3_level_rollup():
    conn = _make_db()
    conn.executemany(
        "INSERT INTO customers VALUES (?, ?, ?, ?, ?)",
        [
            ("C-000001", "Root Co", "Enterprise", "US", None),
            ("C-000002", "Child Co", "MidMarket", "US", "C-000001"),
            ("C-000003", "Grandchild Co", "SMB", "US", "C-000002"),
            ("C-000004", "Unrelated Co", "SMB", "US", None),
        ],
    )
    conn.execute("INSERT INTO products VALUES ('P-00001', 'Widget', 'Hardware', 30)")
    conn.execute("INSERT INTO discount_tiers VALUES (1, 'Hardware', 1, 5)")
    conn.executemany(
        "INSERT INTO orders VALUES (?, ?, ?)",
        [
            ("O-0000001", "C-000001", "2025-01-10"),
            ("O-0000002", "C-000002", "2025-02-10"),
            ("O-0000003", "C-000003", "2025-03-10"),
            ("O-0000004", "C-000004", "2025-04-10"),
        ],
    )
    conn.executemany(
        "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?)",
        [
            (1, "O-0000001", 1, "P-00001", 1),
            (2, "O-0000002", 1, "P-00001", 1),
            (3, "O-0000003", 1, "P-00001", 1),
            (4, "O-0000004", 1, "P-00001", 1),
        ],
    )

    rev = get_customer_revenue(conn, "C-000001", 2025)
    # Each line: 30 cents at 5% off -> 28.5 -> rounds half-away-from-zero to 29 cents
    assert rev.direct_order_count == 1
    assert rev.direct_net_cents == 29
    assert rev.household_member_count == 3
    assert rev.household_order_count == 3
    assert rev.household_net_cents == 87


def test_forecast_selects_trend_seasonal_on_synthetic_signal():
    # Build a clean 36-month series with strong linear trend + Q4 spike
    series: list[tuple[str, int]] = []
    idx = 0
    for yr in (2024, 2025, 2026):
        for mo in range(1, 13):
            seasonal = 50_000 if mo == 12 else (20_000 if mo in (3, 6, 9) else 0)
            val = 100_000 + 5_000 * idx + seasonal
            series.append((f"{yr:04d}-{mo:02d}", val))
            idx += 1

    scores, winner, q1 = run_forecast(series)
    assert winner == "linear_trend_seasonal"
    ts_score = next(s for s in scores if s.model_name == "linear_trend_seasonal")
    naive_score = next(s for s in scores if s.model_name == "seasonal_naive")
    assert ts_score.wape_percent < 2.0
    assert ts_score.wape_percent < naive_score.wape_percent / 5
    assert len(q1) == 3
    assert q1[0][0] == "2027-01"
