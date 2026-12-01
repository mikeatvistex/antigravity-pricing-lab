"""Customer order summary and database health CLI.

Note: `get_customer_summary` intentionally uses a per-order / per-line query
pattern (seeded for Lab 3 Option A performance diagnosis at 1M rows).
"""

from __future__ import annotations

import argparse
import sqlite3
import time
from dataclasses import dataclass

from pricing.rules import DiscountTier, Product, price_line
from pricing.sample_data import ensure_sample_db


@dataclass(frozen=True)
class CustomerSummary:
    customer_id: str
    order_count: int
    total_cents: int


def get_table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = ("customers", "products", "discount_tiers", "orders", "order_lines")
    return {
        table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in tables
    }


def get_customer_summary(
    conn: sqlite3.Connection,
    customer_id: str,
) -> CustomerSummary:
    """Compute total net order value for a customer across all their orders."""
    order_rows = conn.execute(
        "SELECT order_id FROM orders WHERE customer_id = ?",
        (customer_id,),
    ).fetchall()

    total_cents = 0
    for (order_id,) in order_rows:
        line_rows = conn.execute(
            "SELECT sku, quantity FROM order_lines WHERE order_id = ? ORDER BY line_number",
            (order_id,),
        ).fetchall()

        for sku, quantity in line_rows:
            prod_row = conn.execute(
                "SELECT sku, name, category, list_price_cents FROM products WHERE sku = ?",
                (sku,),
            ).fetchone()
            if prod_row is None:
                continue

            product = Product(
                sku=str(prod_row[0]),
                name=str(prod_row[1]),
                category=str(prod_row[2]),
                list_price_cents=int(prod_row[3]),
            )
            tier_rows = conn.execute(
                "SELECT category, min_quantity, discount_percent FROM discount_tiers WHERE category = ?",
                (product.category,),
            ).fetchall()
            tiers = [
                DiscountTier(str(r[0]), int(r[1]), int(r[2]))
                for r in tier_rows
            ]
            priced = price_line(product, int(quantity), tiers)
            total_cents += priced.net_cents

    return CustomerSummary(
        customer_id=customer_id,
        order_count=len(order_rows),
        total_cents=total_cents,
    )


def format_dollars(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    abs_cents = abs(cents)
    return f"{sign}${abs_cents // 100:,}.{abs_cents % 100:02d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PricingLab database health and customer summary CLI.")
    parser.add_argument("--db", default="data/pricinglab.db", help="Path to SQLite database")
    parser.add_argument("--customer", help="Customer ID to summarize (e.g. C-000002)")
    parser.add_argument("--health", action="store_true", help="Print table row counts")
    args = parser.parse_args(argv)

    ensure_sample_db(args.db)
    conn = sqlite3.connect(args.db)
    try:
        if args.health or not args.customer:
            counts = get_table_counts(conn)
            print(f"Database: {args.db}")
            for table, count in counts.items():
                print(f"  {table:<15} {count:,}")

        if args.customer:
            start = time.perf_counter()
            summary = get_customer_summary(conn, args.customer)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            print(
                f"Customer {summary.customer_id}: "
                f"{summary.order_count:,} orders, "
                f"total = {format_dollars(summary.total_cents)} "
                f"({summary.total_cents:,} cents) "
                f"in {elapsed_ms:.1f} ms"
            )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
