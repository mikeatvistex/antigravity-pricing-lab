"""Database validator and deterministic checksum for synthetic price optimization data."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import sqlite3
import sys

EXPECTED_SENSITIVITY_CLASSES: frozenset[str] = frozenset(
    {
        "Loyal Customer",
        "Friendly Customer",
        "Stable Customer",
        "Watchful Customer",
        "Fast Reactive Customer",
    }
)

EXPECTED_REVENUE_CLASSES: frozenset[str] = frozenset(
    {"Very High", "High", "Average", "Medium", "Low"}
)

EXPECTED_MARGIN_CLASSES: frozenset[str] = frozenset(
    {"Premium", "Superior", "Luxury", "Standard", "Value"}
)

HEX_CHARS: frozenset[str] = frozenset("0123456789abcdef")


def _hash_rows(hasher: "hashlib._Hash", section: str, cursor: sqlite3.Cursor) -> None:
    hasher.update(f"[{section}]\n".encode("utf-8"))
    for row in cursor:
        line = "\t".join("" if value is None else str(value) for value in row) + "\n"
        hasher.update(line.encode("utf-8"))


def compute_checksum(db_path: str) -> str:
    """Compute a fast, OS-independent SHA-256 hex digest of the database contents."""
    hasher = hashlib.sha256()
    with closing(sqlite3.connect(str(db_path))) as conn:
        cur = conn.cursor()

        cur.execute(
            """
            SELECT material_id, name, uom, currency, base_cost_cents,
                   list_price_cents, true_ped, revenue_class, margin_class
            FROM products
            ORDER BY material_id
            """
        )
        _hash_rows(hasher, "products", cur)

        cur.execute(
            """
            SELECT customer_id, name, discount_percent, sensitivity_class
            FROM customers
            ORDER BY customer_id
            """
        )
        _hash_rows(hasher, "customers", cur)

        cur.execute(
            """
            SELECT material_id, competitor_name, last_net_price_cents,
                   competitor_price_cents
            FROM competitor_prices
            ORDER BY material_id
            """
        )
        _hash_rows(hasher, "competitor_prices", cur)

        cur.execute(
            """
            SELECT contract_id, customer_id, material_id,
                   contract_price_cents, start_date, end_date
            FROM customer_contracts
            ORDER BY contract_id
            """
        )
        _hash_rows(hasher, "customer_contracts", cur)

        cur.execute(
            """
            SELECT ol.material_id,
                   substr(o.order_date, 1, 4) AS yr,
                   COUNT(*),
                   SUM(ol.qty),
                   SUM(ol.net_sale_amount_cents),
                   SUM(ol.cogs_cents),
                   SUM(ol.cts_cents)
            FROM order_lines AS ol
            JOIN orders AS o ON o.order_id = ol.order_id
            GROUP BY ol.material_id, yr
            ORDER BY ol.material_id, yr
            """
        )
        _hash_rows(hasher, "sales_agg", cur)

        cur.execute("SELECT COUNT(*), MIN(order_date), MAX(order_date) FROM orders")
        _hash_rows(hasher, "orders_summary", cur)

    return hasher.hexdigest()


def validate_database(db_path: str, scale: float = 1.0) -> list[tuple[str, bool, str]]:
    """Run all 11 contract validation checks against db_path at the given scale."""
    if scale <= 0:
        raise ValueError(f"scale must be > 0, got {scale}")

    target_products = max(50, round(5_000 * scale))
    target_customers = max(20, round(50_000 * scale))
    target_orders = max(100, round(1_000_000 * scale))
    target_lines = 4 * target_orders
    line_tolerance = max(500, target_lines * 0.01)

    results: list[tuple[str, bool, str]] = []

    with closing(sqlite3.connect(str(db_path))) as conn:
        cur = conn.cursor()

        # 1. Row counts
        prod_count = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        cust_count = cur.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        comp_count = cur.execute("SELECT COUNT(*) FROM competitor_prices").fetchone()[0]
        ord_count = cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        line_count = cur.execute("SELECT COUNT(*) FROM order_lines").fetchone()[0]

        lines_ok = abs(line_count - target_lines) <= line_tolerance
        counts_ok = (
            prod_count == target_products
            and cust_count == target_customers
            and comp_count == target_products
            and ord_count == target_orders
            and lines_ok
        )
        results.append(
            (
                "row_counts",
                counts_ok,
                (
                    f"products={prod_count}/{target_products}, "
                    f"customers={cust_count}/{target_customers}, "
                    f"competitor_prices={comp_count}/{target_products}, "
                    f"orders={ord_count}/{target_orders}, "
                    f"order_lines={line_count} (target {target_lines} +/- {int(line_tolerance)})"
                ),
            )
        )

        # 2. Foreign keys
        fk_violations = cur.execute("PRAGMA foreign_key_check").fetchall()
        fk_ok = len(fk_violations) == 0
        fk_detail = (
            "0 violations"
            if fk_ok
            else f"{len(fk_violations)} violations (first: {fk_violations[0]})"
        )
        results.append(("foreign_keys", fk_ok, fk_detail))

        # 3. Product cost & list bounds
        bad_products = cur.execute(
            """
            SELECT COUNT(*) FROM products
            WHERE base_cost_cents < 5000
               OR base_cost_cents > 10000
               OR list_price_cents < (base_cost_cents * 12000 + 5000) / 10000
               OR list_price_cents > (base_cost_cents * 14000 + 5000) / 10000
            """
        ).fetchone()[0]
        results.append(
            (
                "product_price_bounds",
                bad_products == 0,
                f"{bad_products} out-of-bounds products",
            )
        )

        # 4. Customer discounts & sensitivity
        bad_discounts = cur.execute(
            """
            SELECT COUNT(*) FROM customers
            WHERE discount_percent < 5.0 OR discount_percent > 8.0
            """
        ).fetchone()[0]
        present_sensitivity = frozenset(
            row[0]
            for row in cur.execute("SELECT DISTINCT sensitivity_class FROM customers")
        )
        sensitivity_ok = (
            bad_discounts == 0 and present_sensitivity == EXPECTED_SENSITIVITY_CLASSES
        )
        missing_sens = sorted(EXPECTED_SENSITIVITY_CLASSES - present_sensitivity)
        results.append(
            (
                "customer_discounts_sensitivity",
                sensitivity_ok,
                (
                    f"bad_discounts={bad_discounts}, "
                    f"sensitivity_classes={len(present_sensitivity)}/5"
                    + (f", missing={missing_sens}" if missing_sens else "")
                ),
            )
        )

        # 5. Unique combinatorial names (no duplicates, no '#' fallback suffixes)
        prod_distinct = cur.execute("SELECT COUNT(DISTINCT name) FROM products").fetchone()[0]
        cust_distinct = cur.execute("SELECT COUNT(DISTINCT name) FROM customers").fetchone()[0]
        prod_hash = cur.execute(
            "SELECT COUNT(*) FROM products WHERE instr(name, '#') > 0"
        ).fetchone()[0]
        cust_hash = cur.execute(
            "SELECT COUNT(*) FROM customers WHERE instr(name, '#') > 0"
        ).fetchone()[0]
        names_ok = (
            prod_distinct == prod_count
            and cust_distinct == cust_count
            and prod_hash == 0
            and cust_hash == 0
        )
        results.append(
            (
                "unique_names",
                names_ok,
                (
                    f"products_unique={prod_distinct}/{prod_count} (hash_suffix={prod_hash}), "
                    f"customers_unique={cust_distinct}/{cust_count} (hash_suffix={cust_hash})"
                ),
            )
        )

        # 6. Derived classifications
        null_classes = cur.execute(
            """
            SELECT COUNT(*) FROM products
            WHERE revenue_class IS NULL OR margin_class IS NULL
            """
        ).fetchone()[0]
        present_rev = frozenset(
            row[0]
            for row in cur.execute(
                "SELECT DISTINCT revenue_class FROM products WHERE revenue_class IS NOT NULL"
            )
        )
        present_margin = frozenset(
            row[0]
            for row in cur.execute(
                "SELECT DISTINCT margin_class FROM products WHERE margin_class IS NOT NULL"
            )
        )
        classes_ok = (
            null_classes == 0
            and present_rev == EXPECTED_REVENUE_CLASSES
            and present_margin == EXPECTED_MARGIN_CLASSES
        )
        results.append(
            (
                "derived_classifications",
                classes_ok,
                (
                    f"nulls={null_classes}, "
                    f"revenue_classes={len(present_rev)}/5, "
                    f"margin_classes={len(present_margin)}/5"
                ),
            )
        )

        # 7. Competitor price bounds
        bad_comp = cur.execute(
            """
            SELECT COUNT(*) FROM competitor_prices
            WHERE ABS(competitor_price_cents - last_net_price_cents) < 200
               OR ABS(competitor_price_cents - last_net_price_cents) > 500
            """
        ).fetchone()[0]
        results.append(
            (
                "competitor_price_bounds",
                bad_comp == 0,
                f"{bad_comp} out-of-bounds competitor prices",
            )
        )

        # 8. Two-year coverage
        out_of_range_dates = cur.execute(
            """
            SELECT COUNT(*) FROM orders
            WHERE order_date < '2025-01-01' OR order_date > '2026-12-31'
            """
        ).fetchone()[0]
        years_present = frozenset(
            row[0]
            for row in cur.execute(
                "SELECT DISTINCT substr(order_date, 1, 4) FROM orders"
            )
        )
        coverage_ok = out_of_range_dates == 0 and years_present == frozenset({"2025", "2026"})
        results.append(
            (
                "two_year_coverage",
                coverage_ok,
                (
                    f"out_of_range={out_of_range_dates}, "
                    f"years={sorted(years_present)}"
                ),
            )
        )

        # 9. Line accounting identity
        bad_accounting = cur.execute(
            """
            SELECT COUNT(*) FROM order_lines
            WHERE net_sale_amount_cents != list_price_cents * qty - discount_amount_cents
               OR cogs_cents != unit_cost_cents * qty
            """
        ).fetchone()[0]
        results.append(
            (
                "line_accounting",
                bad_accounting == 0,
                f"{bad_accounting} accounting mismatches",
            )
        )

        # 10. Contract pricing integrity
        contract_count = cur.execute(
            "SELECT COUNT(*) FROM customer_contracts"
        ).fetchone()[0]
        bad_contract_dates = cur.execute(
            "SELECT COUNT(*) FROM customer_contracts WHERE start_date > end_date"
        ).fetchone()[0]
        contracted_lines = cur.execute(
            "SELECT COUNT(*) FROM order_lines WHERE is_contracted = 1"
        ).fetchone()[0]
        bad_contract_discounts = cur.execute(
            """
            SELECT COUNT(*) FROM order_lines
            WHERE is_contracted = 1 AND discount_amount_cents > 0
            """
        ).fetchone()[0]
        contracts_ok = (
            contract_count > 0
            and bad_contract_dates == 0
            and contracted_lines > 0
            and bad_contract_discounts == 0
        )
        results.append(
            (
                "contract_pricing",
                contracts_ok,
                (
                    f"contracts={contract_count}, "
                    f"bad_dates={bad_contract_dates}, "
                    f"contracted_lines={contracted_lines}, "
                    f"bad_discounts={bad_contract_discounts}"
                ),
            )
        )

    # 11. Deterministic checksum
    checksum = compute_checksum(db_path)
    checksum_ok = len(checksum) == 64 and all(ch in HEX_CHARS for ch in checksum)
    results.append(("checksum", checksum_ok, checksum))

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a synthetic Price Optimization SQLite database."
    )
    parser.add_argument(
        "--db",
        default="data/price_opt.db",
        help="Path to the SQLite database (default: data/price_opt.db).",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help="Scale factor used during generation (default: 1.0).",
    )
    args = parser.parse_args(argv)

    results = validate_database(args.db, scale=args.scale)
    checksum = ""
    all_passed = True

    for name, passed, detail in results:
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {name}: {detail}")
        if name == "checksum":
            checksum = detail
        if not passed:
            all_passed = False

    print(f"CHECKSUM: {checksum}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
