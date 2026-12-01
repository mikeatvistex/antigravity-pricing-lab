"""Customer order summary and database health CLI.

Note: `get_customer_summary` intentionally uses an N+1 per-order query pattern
without indexes (seeded for Lab 3 Option A performance diagnosis at 1M orders / ~4M lines).
"""

from __future__ import annotations

import argparse
import sqlite3
import time
from dataclasses import dataclass

from pricing.sample_data import ensure_sample_db


@dataclass(frozen=True)
class CustomerSummary:
    customer_id: str
    order_count: int
    net_revenue_cents: int
    net_margin_cents: int


def get_table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = ("products", "customers", "competitor_prices", "orders", "order_lines")
    return {
        table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in tables
    }


def get_customer_summary(
    conn: sqlite3.Connection,
    customer_id: str,
) -> CustomerSummary:
    """Compute total net revenue and net margin (Net - COGS - CTS) for a customer."""
    order_rows = conn.execute(
        "SELECT order_id FROM orders WHERE customer_id = ?",
        (customer_id,),
    ).fetchall()

    net_revenue = 0
    net_margin = 0
    for (order_id,) in order_rows:
        line_rows = conn.execute(
            "SELECT net_sale_amount_cents, cogs_cents, cts_cents "
            "FROM order_lines WHERE order_id = ? ORDER BY line_number",
            (order_id,),
        ).fetchall()
        for net_sale, cogs, cts in line_rows:
            net_revenue += int(net_sale)
            net_margin += int(net_sale) - int(cogs) - int(cts)

    return CustomerSummary(
        customer_id=customer_id,
        order_count=len(order_rows),
        net_revenue_cents=net_revenue,
        net_margin_cents=net_margin,
    )


def format_dollars(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    abs_cents = abs(cents)
    return f"{sign}${abs_cents // 100:,}.{abs_cents % 100:02d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PricingLab database health and customer summary CLI.")
    parser.add_argument("--db", default="data/price_opt.db", help="Path to SQLite database")
    parser.add_argument("--customer", help="Customer ID to summarize (e.g. C-000001)")
    parser.add_argument("--health", action="store_true", help="Print table row counts")
    args = parser.parse_args(argv)

    ensure_sample_db(args.db)
    conn = sqlite3.connect(args.db)
    try:
        if args.health or not args.customer:
            counts = get_table_counts(conn)
            print(f"Database: {args.db}")
            for table, count in counts.items():
                print(f"  {table:<18} {count:,}")

        if args.customer:
            start = time.perf_counter()
            summary = get_customer_summary(conn, args.customer)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            print(
                f"Customer {summary.customer_id}: "
                f"{summary.order_count:,} orders, "
                f"net revenue = {format_dollars(summary.net_revenue_cents)}, "
                f"net margin = {format_dollars(summary.net_margin_cents)} "
                f"in {elapsed_ms:,.1f} ms"
            )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
