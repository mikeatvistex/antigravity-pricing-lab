"""CLI entrypoint for generating the Price Optimization SQLite database."""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import time

from datagen.masters import (
    CONSTRAINT_PRIORITIES,
    MARGIN_CONSTRAINTS,
    REVENUE_CONSTRAINTS,
    generate_competitor_constraints,
    generate_customers,
    generate_products,
)
from datagen.sales import (
    derive_classifications_and_competitors,
    stream_orders_and_lines,
)

_BASE_PRODUCTS = 5_000
_BASE_CUSTOMERS = 50_000
_BASE_ORDERS = 1_000_000


def _schema_path() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m datagen",
        description="Generate deterministic Price Optimization SQLite database (1M orders / ~4M lines at scale 1.0).",
    )
    parser.add_argument("--db", default="data/price_opt.db", help="Output SQLite DB path")
    parser.add_argument("--seed", type=int, default=20261129, help="Master integer RNG seed")
    parser.add_argument("--scale", type=float, default=1.0, help="Order scale factor (1.0 = 1,000,000 orders)")
    args = parser.parse_args(argv)

    if args.scale <= 0:
        parser.error("--scale must be greater than 0")

    start = time.perf_counter()
    product_count = max(50, round(_BASE_PRODUCTS * args.scale))
    customer_count = max(20, round(_BASE_CUSTOMERS * args.scale))
    order_count = max(100, round(_BASE_ORDERS * args.scale))

    products = generate_products(seed=args.seed, count=product_count)
    customers = generate_customers(seed=args.seed, count=customer_count)
    comp_constraints = generate_competitor_constraints()

    db_path = pathlib.Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        p = pathlib.Path(f"{db_path}{suffix}")
        if p.exists():
            p.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA synchronous = OFF;")
        conn.execute("PRAGMA journal_mode = MEMORY;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.executescript(_schema_path().read_text(encoding="utf-8"))
        conn.execute("PRAGMA foreign_keys = ON;")

        with conn:
            conn.executemany(
                "INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                products,
            )
            conn.executemany(
                "INSERT INTO customers VALUES (?, ?, ?, ?)",
                customers,
            )
            conn.executemany(
                "INSERT INTO margin_constraints VALUES (?, ?)",
                MARGIN_CONSTRAINTS,
            )
            conn.executemany(
                "INSERT INTO revenue_constraints VALUES (?, ?)",
                REVENUE_CONSTRAINTS,
            )
            conn.executemany(
                "INSERT INTO competitor_constraints VALUES (?, ?, ?)",
                comp_constraints,
            )
            conn.executemany(
                "INSERT INTO constraint_priorities VALUES (?, ?)",
                CONSTRAINT_PRIORITIES,
            )

            total_orders, total_lines = stream_orders_and_lines(
                conn=conn,
                seed=args.seed,
                products=products,
                customers=customers,
                order_count=order_count,
            )

            derive_classifications_and_competitors(conn, seed=args.seed)

        conn.execute("PRAGMA synchronous = FULL;")
    finally:
        conn.close()

    elapsed = time.perf_counter() - start
    print(f"Database:          {db_path}")
    print(f"Seed:              {args.seed} (scale={args.scale})")
    print(f"products:          {len(products):,}")
    print(f"customers:         {len(customers):,}")
    print(f"orders:            {total_orders:,}")
    print(f"order_lines:       {total_lines:,}")
    print(f"competitor_prices: {len(products):,}")
    print(f"Elapsed:           {elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
