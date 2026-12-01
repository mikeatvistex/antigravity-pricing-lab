"""Governed financial metrics matching PricingLab.Core (QuoteCalculator.cs)."""

from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass

# Canonical SQL CTE for governed net line pricing (no row fan-out, exact integer
# half-away-from-zero rounding matching QuoteCalculator.PriceLine).
GOVERNED_LINE_CTE = """
WITH priced_lines AS (
    SELECT
        ol.line_id,
        ol.order_id,
        o.customer_id,
        o.order_date,
        substr(o.order_date, 1, 7) AS order_month,
        p.category,
        ol.quantity,
        p.list_price_cents,
        (p.list_price_cents * ol.quantity) AS gross_cents,
        COALESCE(
            (
                SELECT dt.discount_percent
                FROM discount_tiers dt
                WHERE dt.category = p.category
                  AND ol.quantity >= dt.min_quantity
                ORDER BY dt.min_quantity DESC
                LIMIT 1
            ),
            0
        ) AS discount_percent
    FROM order_lines ol
    JOIN orders o ON o.order_id = ol.order_id
    JOIN products p ON p.sku = ol.sku
),
net_lines AS (
    SELECT
        *,
        ((gross_cents * (100 - discount_percent) + 50) / 100) AS net_cents
    FROM priced_lines
)
"""


@dataclass(frozen=True)
class CustomerRevenueReport:
    customer_id: str
    year: int
    direct_order_count: int
    direct_gross_cents: int
    direct_net_cents: int
    household_member_count: int
    household_order_count: int
    household_gross_cents: int
    household_net_cents: int


@dataclass(frozen=True)
class CategoryLeakage:
    category: str
    gross_cents: int
    net_cents: int
    discount_cents: int
    line_count: int


def price_line_cents(
    list_price_cents: int,
    quantity: int,
    discount_percent: int,
) -> tuple[int, int, int]:
    """Return (gross_cents, net_cents, discount_cents) matching QuoteCalculator.cs."""
    gross = list_price_cents * quantity
    net = (gross * (100 - discount_percent) + 50) // 100
    return gross, net, gross - net


def format_dollars(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    abs_cents = abs(cents)
    return f"{sign}${abs_cents // 100:,}.{abs_cents % 100:02d}"


def get_customer_revenue(
    conn: sqlite3.Connection,
    customer_id: str,
    year: int,
) -> CustomerRevenueReport:
    start_date = f"{year:04d}-01-01"
    end_date = f"{year:04d}-12-31"

    direct_row = conn.execute(
        GOVERNED_LINE_CTE
        + """
        SELECT
            COUNT(DISTINCT order_id),
            COALESCE(SUM(gross_cents), 0),
            COALESCE(SUM(net_cents), 0)
        FROM net_lines
        WHERE customer_id = ?
          AND order_date BETWEEN ? AND ?
        """,
        (customer_id, start_date, end_date),
    ).fetchone()

    household_sql = """
    WITH RECURSIVE household(customer_id, depth) AS (
        SELECT customer_id, 1
        FROM customers
        WHERE customer_id = ?
        UNION ALL
        SELECT c.customer_id, h.depth + 1
        FROM customers c
        JOIN household h ON c.parent_customer_id = h.customer_id
        WHERE h.depth < 3
    ),
    distinct_household AS (
        SELECT DISTINCT customer_id FROM household
    ),
    priced_lines AS (
        SELECT
            ol.order_id,
            (p.list_price_cents * ol.quantity) AS gross_cents,
            COALESCE(
                (
                    SELECT dt.discount_percent
                    FROM discount_tiers dt
                    WHERE dt.category = p.category
                      AND ol.quantity >= dt.min_quantity
                    ORDER BY dt.min_quantity DESC
                    LIMIT 1
                ),
                0
            ) AS discount_percent
        FROM order_lines ol
        JOIN orders o ON o.order_id = ol.order_id
        JOIN distinct_household dh ON dh.customer_id = o.customer_id
        JOIN products p ON p.sku = ol.sku
        WHERE o.order_date BETWEEN ? AND ?
    )
    SELECT
        (SELECT COUNT(*) FROM distinct_household),
        COUNT(DISTINCT order_id),
        COALESCE(SUM(gross_cents), 0),
        COALESCE(SUM((gross_cents * (100 - discount_percent) + 50) / 100), 0)
    FROM priced_lines
    """
    hh_row = conn.execute(household_sql, (customer_id, start_date, end_date)).fetchone()

    return CustomerRevenueReport(
        customer_id=customer_id,
        year=year,
        direct_order_count=int(direct_row[0]),
        direct_gross_cents=int(direct_row[1]),
        direct_net_cents=int(direct_row[2]),
        household_member_count=int(hh_row[0]),
        household_order_count=int(hh_row[1]),
        household_gross_cents=int(hh_row[2]),
        household_net_cents=int(hh_row[3]),
    )


def get_top_discount_leakage(
    conn: sqlite3.Connection,
    year: int,
    top_n: int = 3,
) -> list[CategoryLeakage]:
    start_date = f"{year:04d}-01-01"
    end_date = f"{year:04d}-12-31"
    rows = conn.execute(
        GOVERNED_LINE_CTE
        + """
        SELECT
            category,
            SUM(gross_cents) AS gross_total,
            SUM(net_cents) AS net_total,
            SUM(gross_cents - net_cents) AS discount_total,
            COUNT(*) AS line_count
        FROM net_lines
        WHERE order_date BETWEEN ? AND ?
        GROUP BY category
        ORDER BY discount_total DESC, category ASC
        LIMIT ?
        """,
        (start_date, end_date, top_n),
    ).fetchall()
    return [
        CategoryLeakage(
            category=str(r[0]),
            gross_cents=int(r[1]),
            net_cents=int(r[2]),
            discount_cents=int(r[3]),
            line_count=int(r[4]),
        )
        for r in rows
    ]


def get_naive_fanout_revenue(
    conn: sqlite3.Connection,
    customer_id: str,
    year: int,
) -> int:
    """Demonstrates the classic ungoverned SQL join fan-out bug for workshop comparison."""
    start_date = f"{year:04d}-01-01"
    end_date = f"{year:04d}-12-31"
    row = conn.execute(
        """
        SELECT COALESCE(
            SUM(CAST(ROUND(p.list_price_cents * ol.quantity * (100 - COALESCE(dt.discount_percent, 0)) / 100.0) AS INTEGER)),
            0
        )
        FROM order_lines ol
        JOIN orders o ON o.order_id = ol.order_id
        JOIN products p ON p.sku = ol.sku
        LEFT JOIN discount_tiers dt
          ON dt.category = p.category AND ol.quantity >= dt.min_quantity
        WHERE o.customer_id = ?
          AND o.order_date BETWEEN ? AND ?
        """,
        (customer_id, start_date, end_date),
    ).fetchone()
    return int(row[0])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run governed financial metrics report.")
    parser.add_argument("--db", default="data/pricinglab.db", help="Path to SQLite database")
    parser.add_argument("--customer", default="C-000001", help="Customer ID (default: C-000001)")
    parser.add_argument("--year", type=int, default=2025, help="Calendar year (default: 2025)")
    parser.add_argument(
        "--show-ungoverned-traps",
        action="store_true",
        help="Also print common ungoverned calculation traps for facilitator comparison",
    )
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        rev = get_customer_revenue(conn, args.customer, args.year)
        leakage = get_top_discount_leakage(conn, args.year, top_n=3)

        print(f"=== Governed Revenue Report: {rev.customer_id} ({rev.year}) ===")
        print(
            f"Direct Account ({rev.direct_order_count:,} orders):    "
            f"Net = {format_dollars(rev.direct_net_cents)}  "
            f"(Gross = {format_dollars(rev.direct_gross_cents)})"
        )
        print(
            f"Household Rollup ({rev.household_member_count:,} accounts, "
            f"{rev.household_order_count:,} orders): "
            f"Net = {format_dollars(rev.household_net_cents)}  "
            f"(Gross = {format_dollars(rev.household_gross_cents)})"
        )

        if args.show_ungoverned_traps:
            fanout = get_naive_fanout_revenue(conn, args.customer, args.year)
            print("--- Ungoverned Traps (for comparison) ---")
            print(f"Trap 1 (Gross only, no discounts):    {format_dollars(rev.direct_gross_cents)}")
            print(f"Trap 2 (Naive JOIN fan-out bug):      {format_dollars(fanout)}")

        print(f"\n=== Top 3 Categories by Discount Leakage ({args.year}) ===")
        for rank, item in enumerate(leakage, start=1):
            print(
                f"{rank}. {item.category:<12} Discount = {format_dollars(item.discount_cents)} "
                f"(Net = {format_dollars(item.net_cents)}, Lines = {item.line_count:,})"
            )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
