"""Validator for the Price Optimization SQLite database."""

from __future__ import annotations

import argparse
import sqlite3


def validate_database(db_path: str, scale: float = 1.0) -> list[tuple[str, bool, str]]:
    conn = sqlite3.connect(db_path)
    results: list[tuple[str, bool, str]] = []
    try:
        # 1. Row counts
        target_products = max(50, round(5_000 * scale))
        target_customers = max(20, round(50_000 * scale))
        target_orders = max(100, round(1_000_000 * scale))
        target_lines = target_orders * 4
        p_cnt = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        c_cnt = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        o_cnt = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        l_cnt = conn.execute("SELECT COUNT(*) FROM order_lines").fetchone()[0]
        cp_cnt = conn.execute("SELECT COUNT(*) FROM competitor_prices").fetchone()[0]

        lines_ok = abs(l_cnt - target_lines) <= max(500, int(target_lines * 0.01))
        ok = (
            p_cnt == target_products
            and c_cnt == target_customers
            and cp_cnt == target_products
            and o_cnt == target_orders
            and lines_ok
        )
        results.append((
            "row_counts",
            ok,
            f"products={p_cnt}, customers={c_cnt}, competitor_prices={cp_cnt}, orders={o_cnt:,}, order_lines={l_cnt:,}",
        ))

        # 2. Foreign keys
        fk_bad = conn.execute("PRAGMA foreign_key_check").fetchall()
        results.append(("foreign_keys", len(fk_bad) == 0, f"{len(fk_bad)} violations"))

        # 3. Product cost ($50-$100) & list price (+20%..+40%)
        bad_prod = conn.execute(
            """
            SELECT COUNT(*) FROM products
            WHERE base_cost_cents < 5000 OR base_cost_cents > 10000
               OR list_price_cents * 100 < base_cost_cents * 120 - 50
               OR list_price_cents * 100 > base_cost_cents * 140 + 50
            """
        ).fetchone()[0]
        results.append(("product_cost_and_list_bounds", bad_prod == 0, f"{bad_prod} out-of-range products"))

        # 4. Customer discount (5%..8%) & all 5 sensitivity classes present
        bad_cust = conn.execute(
            "SELECT COUNT(*) FROM customers WHERE discount_percent < 5.0 OR discount_percent > 8.0"
        ).fetchone()[0]
        sens_cnt = conn.execute("SELECT COUNT(DISTINCT sensitivity_class) FROM customers").fetchone()[0]
        results.append((
            "customer_discounts_and_sensitivity",
            bad_cust == 0 and sens_cnt == 5,
            f"bad_discounts={bad_cust}, distinct_sensitivity_classes={sens_cnt}",
        ))

        # 5. Derived classifications populated across all 5 tiers
        rev_classes = conn.execute("SELECT COUNT(DISTINCT revenue_class) FROM products WHERE revenue_class IS NOT NULL").fetchone()[0]
        mar_classes = conn.execute("SELECT COUNT(DISTINCT margin_class) FROM products WHERE margin_class IS NOT NULL").fetchone()[0]
        null_cls = conn.execute("SELECT COUNT(*) FROM products WHERE revenue_class IS NULL OR margin_class IS NULL").fetchone()[0]
        results.append((
            "derived_classifications",
            null_cls == 0 and rev_classes == 5 and mar_classes == 5,
            f"rev_classes={rev_classes}, mar_classes={mar_classes}, nulls={null_cls}",
        ))

        # 6. Competitor prices within +/- $2..$5 of last net price
        bad_comp = conn.execute(
            """
            SELECT COUNT(*) FROM competitor_prices
            WHERE ABS(competitor_price_cents - last_net_price_cents) < 200
               OR ABS(competitor_price_cents - last_net_price_cents) > 500
            """
        ).fetchone()[0]
        results.append(("competitor_price_bounds", bad_comp == 0, f"{bad_comp} out-of-range competitor prices"))

        # 7. Two-year coverage (2025 & 2026)
        min_d, max_d, y1_cnt, y2_cnt = conn.execute(
            """
            SELECT
                MIN(order_date),
                MAX(order_date),
                SUM(CASE WHEN order_date LIKE '2025-%' THEN 1 ELSE 0 END),
                SUM(CASE WHEN order_date LIKE '2026-%' THEN 1 ELSE 0 END)
            FROM orders
            """
        ).fetchone()
        dates_ok = min_d >= "2025-01-01" and max_d <= "2026-12-31" and y1_cnt > 0 and y2_cnt > 0
        results.append((
            "two_year_coverage",
            dates_ok,
            f"range={min_d}..{max_d}, year1={y1_cnt:,}, year2={y2_cnt:,}",
        ))

        # 8. Accounting identity: net_sale = list * qty - discount_amount
        bad_acct = conn.execute(
            """
            SELECT COUNT(*) FROM order_lines
            WHERE net_sale_amount_cents != (list_price_cents * qty - discount_amount_cents)
               OR cogs_cents != (unit_cost_cents * qty)
            """
        ).fetchone()[0]
        results.append(("line_accounting_identity", bad_acct == 0, f"{bad_acct} mismatched lines"))
    finally:
        conn.close()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Price Optimization SQLite database.")
    parser.add_argument("--db", default="data/price_opt.db")
    parser.add_argument("--scale", type=float, default=1.0)
    args = parser.parse_args(argv)

    checks = validate_database(args.db, scale=args.scale)
    all_ok = True
    for name, passed, detail in checks:
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {name}: {detail}")
        if not passed:
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
