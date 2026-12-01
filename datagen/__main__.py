"""CLI entrypoint for generating the Price Optimization synthetic SQLite database."""

from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import time

from datagen.derived import derive_classifications_and_competitors
from datagen.masters import (
    CONSTRAINT_PRIORITIES,
    MARGIN_CONSTRAINTS,
    REVENUE_CONSTRAINTS,
    generate_competitor_constraints,
    generate_customer_contracts,
    generate_customers,
    generate_products,
)
from datagen.sales import stream_orders_and_lines

DEFAULT_DB = "data/price_opt.db"
DEFAULT_SEED = 20261129
DEFAULT_SCALE = 1.0
ORDER_BATCH_SIZE = 50_000


def _positive_float(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid float value: {raw!r}") from exc
    if value <= 0.0:
        raise argparse.ArgumentTypeError("--scale must be greater than 0")
    return value


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m datagen",
        description="Generate the Price Optimization synthetic SQLite database.",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB,
        help=f"Output SQLite database path (default: {DEFAULT_DB}).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Master integer RNG seed (default: {DEFAULT_SEED}).",
    )
    parser.add_argument(
        "--scale",
        type=_positive_float,
        default=DEFAULT_SCALE,
        help=f"Scale factor > 0 (default: {DEFAULT_SCALE}).",
    )
    return parser


def _prepare_database_path(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    start_time = time.perf_counter()

    db_path = Path(args.db)
    seed: int = args.seed
    scale: float = args.scale

    product_count = max(50, round(5_000 * scale))
    customer_count = max(20, round(50_000 * scale))
    order_count = max(100, round(1_000_000 * scale))

    schema_path = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    _prepare_database_path(db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA synchronous = OFF;")
        conn.execute("PRAGMA journal_mode = MEMORY;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA foreign_keys = ON;")

        conn.executescript(schema_sql)
        conn.execute("PRAGMA foreign_keys = ON;")

        products = generate_products(seed, count=product_count)
        customers = generate_customers(seed, count=customer_count)
        customer_contracts = generate_customer_contracts(seed, products, customers)
        competitor_constraints = generate_competitor_constraints()

        with conn:
            conn.executemany(
                """
                INSERT INTO products (
                    material_id,
                    name,
                    uom,
                    currency,
                    base_cost_cents,
                    list_price_cents,
                    true_ped,
                    revenue_class,
                    margin_class
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                products,
            )

            conn.executemany(
                """
                INSERT INTO customers (
                    customer_id,
                    name,
                    discount_percent,
                    sensitivity_class
                )
                VALUES (?, ?, ?, ?)
                """,
                customers,
            )

            conn.executemany(
                """
                INSERT INTO margin_constraints (margin_class, min_margin_pct)
                VALUES (?, ?)
                """,
                MARGIN_CONSTRAINTS,
            )

            conn.executemany(
                """
                INSERT INTO revenue_constraints (revenue_class, min_growth_pct)
                VALUES (?, ?)
                """,
                REVENUE_CONSTRAINTS,
            )

            conn.executemany(
                """
                INSERT INTO competitor_constraints (margin_class, revenue_class, delta_pct)
                VALUES (?, ?, ?)
                """,
                competitor_constraints,
            )

            conn.executemany(
                """
                INSERT INTO constraint_priorities (constraint_name, priority)
                VALUES (?, ?)
                """,
                CONSTRAINT_PRIORITIES,
            )

            conn.executemany(
                """
                INSERT INTO customer_contracts (
                    contract_id,
                    customer_id,
                    material_id,
                    contract_price_cents,
                    start_date,
                    end_date
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                customer_contracts,
            )

            total_orders, total_lines = stream_orders_and_lines(
                conn,
                seed,
                products,
                customers,
                order_count=order_count,
                batch_size=ORDER_BATCH_SIZE,
                contracts=customer_contracts,
            )

            derive_classifications_and_competitors(conn, seed)

        conn.execute("PRAGMA synchronous = FULL;")

        counts = {
            "products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "customers": conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
            "customer_contracts": conn.execute("SELECT COUNT(*) FROM customer_contracts").fetchone()[0],
            "competitor_prices": conn.execute("SELECT COUNT(*) FROM competitor_prices").fetchone()[0],
            "margin_constraints": conn.execute("SELECT COUNT(*) FROM margin_constraints").fetchone()[0],
            "revenue_constraints": conn.execute("SELECT COUNT(*) FROM revenue_constraints").fetchone()[0],
            "competitor_constraints": conn.execute("SELECT COUNT(*) FROM competitor_constraints").fetchone()[0],
            "constraint_priorities": conn.execute("SELECT COUNT(*) FROM constraint_priorities").fetchone()[0],
            "orders": total_orders,
            "order_lines": total_lines,
        }
    finally:
        conn.close()

    elapsed = time.perf_counter() - start_time
    print(f"Generated {db_path} (seed={seed}, scale={scale}) in {elapsed:.2f}s")
    for table, count in counts.items():
        print(f"  {table}: {count:,}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
