"""CLI entrypoint for generating the PricingLab synthetic SQLite database."""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import time

from datagen.customers import generate_customers
from datagen.orders import generate_orders_and_lines
from datagen.products import generate_products_and_tiers

_BASE_CUSTOMERS = 50_000
_BASE_PRODUCTS = 5_000
_BASE_ORDERS = 250_000


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m datagen",
        description="Generate deterministic PricingLab synthetic SQLite database.",
    )
    parser.add_argument(
        "--db",
        default="data/pricinglab.db",
        help="Output SQLite database path (default: data/pricinglab.db)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20261129,
        help="Master integer RNG seed (default: 20261129)",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help="Scale factor for row counts (default: 1.0)",
    )
    parser.add_argument(
        "--signal",
        choices=("uniform", "seasonal"),
        default="uniform",
        help="Order date distribution: uniform (default) or seasonal (trend + B2B seasonality)",
    )
    args = parser.parse_args(argv)
    if args.scale <= 0:
        parser.error("--scale must be greater than 0")
    return args


def _schema_path() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    start_time = time.perf_counter()

    customer_count = max(1, round(_BASE_CUSTOMERS * args.scale))
    product_count = max(12, round(_BASE_PRODUCTS * args.scale))
    order_count = max(1, round(_BASE_ORDERS * args.scale))

    customers = generate_customers(seed=args.seed, count=customer_count)
    products, discount_tiers = generate_products_and_tiers(
        seed=args.seed,
        product_count=product_count,
    )
    customer_ids = [row[0] for row in customers]
    orders, order_lines = generate_orders_and_lines(
        seed=args.seed,
        customer_ids=customer_ids,
        products=products,
        discount_tiers=discount_tiers,
        order_count=order_count,
        signal=args.signal,
    )

    db_path = pathlib.Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = pathlib.Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()

    schema_sql = _schema_path().read_text(encoding="utf-8")

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_sql)
        conn.execute("PRAGMA foreign_keys = ON;")
        with conn:
            conn.executemany(
                "INSERT INTO customers "
                "(customer_id, name, segment, country_code, parent_customer_id) "
                "VALUES (?, ?, ?, ?, ?)",
                customers,
            )
            conn.executemany(
                "INSERT INTO products "
                "(sku, name, category, list_price_cents) "
                "VALUES (?, ?, ?, ?)",
                products,
            )
            conn.executemany(
                "INSERT INTO discount_tiers "
                "(tier_id, category, min_quantity, discount_percent) "
                "VALUES (?, ?, ?, ?)",
                discount_tiers,
            )
            conn.executemany(
                "INSERT INTO orders "
                "(order_id, customer_id, order_date) "
                "VALUES (?, ?, ?)",
                orders,
            )
            conn.executemany(
                "INSERT INTO order_lines "
                "(line_id, order_id, line_number, sku, quantity) "
                "VALUES (?, ?, ?, ?, ?)",
                order_lines,
            )
    finally:
        conn.close()

    elapsed = time.perf_counter() - start_time
    print(f"Database:       {db_path}")
    print(f"Seed:           {args.seed} (scale={args.scale})")
    print(f"customers:      {len(customers):,}")
    print(f"products:       {len(products):,}")
    print(f"discount_tiers: {len(discount_tiers):,}")
    print(f"orders:         {len(orders):,}")
    print(f"order_lines:    {len(order_lines):,}")
    print(f"Elapsed:        {elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
