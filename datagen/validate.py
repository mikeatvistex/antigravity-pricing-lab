"""Validator and canonical checksum calculator for PricingLab SQLite databases."""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata

CATEGORIES: tuple[str, ...] = (
    "Hardware",
    "Software",
    "Services",
    "Supplies",
    "Networking",
    "Storage",
    "Security",
    "Cloud",
    "Peripherals",
    "Accessories",
    "Training",
    "Support",
)

TARGET_COUNTS: dict[str, int] = {
    "customers": 50_000,
    "products": 5_000,
    "orders": 250_000,
    "order_lines": 1_000_000,
}

CHECKSUM_TABLES: tuple[tuple[str, str, str], ...] = (
    (
        "customers",
        "customer_id, name, segment, country_code, parent_customer_id",
        "customer_id",
    ),
    (
        "products",
        "sku, name, category, list_price_cents",
        "sku",
    ),
    (
        "discount_tiers",
        "tier_id, category, min_quantity, discount_percent",
        "tier_id",
    ),
    (
        "orders",
        "order_id, customer_id, order_date",
        "order_id",
    ),
    (
        "order_lines",
        "line_id, order_id, line_number, sku, quantity",
        "line_id",
    ),
)

MIN_ORDER_DATE = date(2024, 1, 1)
MAX_ORDER_DATE = date(2026, 12, 31)
LEAP_DAY = "2024-02-29"
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def compute_checksum(db_path: str) -> str:
    """Return a 64-char lowercase hex SHA-256 over all table rows in canonical order."""
    hasher = hashlib.sha256()
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        for table_name, columns, order_col in CHECKSUM_TABLES:
            hasher.update(f"TABLE:{table_name}\n".encode("utf-8"))
            cursor.execute(f"SELECT {columns} FROM {table_name} ORDER BY {order_col}")
            while True:
                batch = cursor.fetchmany(20_000)
                if not batch:
                    break
                chunk = "".join(
                    "\t".join("" if val is None else str(val) for val in row) + "\n"
                    for row in batch
                )
                hasher.update(chunk.encode("utf-8"))
    return hasher.hexdigest()


def _check_row_counts(conn: sqlite3.Connection, scale: float) -> tuple[str, bool, str]:
    cur = conn.cursor()
    issues: list[str] = []
    counts: dict[str, int] = {}

    for table, base_target in TARGET_COUNTS.items():
        actual = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        counts[table] = actual
        target = max(1, round(base_target * scale))
        tolerance = target * 0.01
        if abs(actual - target) > tolerance:
            issues.append(f"{table}={actual} (target {target} +/- 1%)")

    tier_rows = cur.execute(
        "SELECT category, COUNT(*) FROM discount_tiers GROUP BY category"
    ).fetchall()
    tier_counts = {cat: cnt for cat, cnt in tier_rows}
    expected_categories = set(CATEGORIES)
    missing_cats = sorted(expected_categories - set(tier_counts))
    extra_cats = sorted(set(tier_counts) - expected_categories)
    bad_tier_cats = sorted(
        f"{cat}={cnt}"
        for cat, cnt in tier_counts.items()
        if cat in expected_categories and not (2 <= cnt <= 4)
    )
    if missing_cats:
        issues.append(f"missing discount_tiers categories: {', '.join(missing_cats)}")
    if extra_cats:
        issues.append(f"unexpected discount_tiers categories: {', '.join(extra_cats)}")
    if bad_tier_cats:
        issues.append(f"categories outside 2..4 tiers: {', '.join(bad_tier_cats)}")

    summary = (
        f"customers={counts['customers']}, products={counts['products']}, "
        f"orders={counts['orders']}, order_lines={counts['order_lines']}, "
        f"tier_categories={len(tier_counts)}"
    )
    if issues:
        return ("row_counts", False, f"{summary}; issues: {'; '.join(issues)}")
    return ("row_counts", True, summary)


def _check_foreign_keys(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        sample = violations[:3]
        return (
            "foreign_keys",
            False,
            f"{len(violations)} violation(s); sample={sample}",
        )
    return ("foreign_keys", True, "0 foreign key violations")


def _check_id_formats_and_contiguity(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    cur = conn.cursor()
    issues: list[str] = []

    string_id_specs = (
        ("customers", "customer_id", "C-", 6),
        ("products", "sku", "P-", 5),
        ("orders", "order_id", "O-", 7),
    )
    for table, col, prefix, width in string_id_specs:
        cur.execute(f"SELECT {col} FROM {table} ORDER BY {col}")
        count = 0
        bad_example: str | None = None
        for idx, (val,) in enumerate(cur, start=1):
            count = idx
            expected = f"{prefix}{idx:0{width}d}"
            if val != expected:
                bad_example = f"expected {expected!r}, got {val!r}"
                break
        if count == 0:
            issues.append(f"{table}.{col}: table is empty")
        elif bad_example is not None:
            issues.append(f"{table}.{col}: {bad_example}")

    for table, col in (("discount_tiers", "tier_id"), ("order_lines", "line_id")):
        cnt, min_id, max_id = cur.execute(
            f"SELECT COUNT(*), MIN({col}), MAX({col}) FROM {table}"
        ).fetchone()
        if cnt == 0:
            issues.append(f"{table}.{col}: table is empty")
        elif min_id != 1 or max_id != cnt:
            issues.append(f"{table}.{col}: count={cnt}, min={min_id}, max={max_id}")

    if issues:
        return ("id_formats_and_contiguity", False, "; ".join(issues))
    return (
        "id_formats_and_contiguity",
        True,
        "all IDs match format and are 1-based contiguous",
    )


def _check_line_numbers(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    bad_orders = conn.execute(
        """
        SELECT order_id, COUNT(*) AS cnt, COUNT(DISTINCT line_number) AS distinct_cnt,
               MIN(line_number) AS min_ln, MAX(line_number) AS max_ln
        FROM order_lines
        GROUP BY order_id
        HAVING min_ln != 1 OR max_ln != cnt OR distinct_cnt != cnt
        LIMIT 5
        """
    ).fetchall()
    if bad_orders:
        return (
            "line_numbers",
            False,
            f"non-contiguous line numbers found; sample={bad_orders}",
        )
    return ("line_numbers", True, "contiguous 1..k line numbers per order")


def _check_customer_hierarchy(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    rows = conn.execute(
        "SELECT customer_id, parent_customer_id FROM customers"
    ).fetchall()
    parent_of: dict[str, str | None] = {cid: pid for cid, pid in rows}
    depth_cache: dict[str, int] = {}

    cycles = 0
    missing_parents = 0
    max_depth = 0
    level_counts: dict[int, int] = {1: 0, 2: 0, 3: 0}

    for cid in parent_of:
        if cid in depth_cache:
            continue
        path: list[str] = []
        path_index: dict[str, int] = {}
        curr: str | None = cid
        base_depth = 0
        hit_cycle = False
        hit_missing = False

        while curr is not None:
            if curr in depth_cache:
                if depth_cache[curr] < 0:
                    hit_cycle = True
                else:
                    base_depth = depth_cache[curr]
                break
            if curr in path_index:
                hit_cycle = True
                break
            if curr not in parent_of:
                hit_missing = True
                break
            path_index[curr] = len(path)
            path.append(curr)
            curr = parent_of[curr]

        if hit_cycle:
            cycles += 1
            for node in path:
                depth_cache[node] = -1
            continue
        if hit_missing:
            missing_parents += 1
            for node in path:
                depth_cache[node] = -1
            continue

        for offset, node in enumerate(reversed(path), start=1):
            d = base_depth + offset
            depth_cache[node] = d
            if d > max_depth:
                max_depth = d
            level_counts[d] = level_counts.get(d, 0) + 1

    issues: list[str] = []
    if cycles > 0:
        issues.append(f"{cycles} cycle(s) detected")
    if missing_parents > 0:
        issues.append(f"{missing_parents} missing parent reference(s)")
    if max_depth > 3:
        issues.append(f"max_depth={max_depth} (> 3)")
    if level_counts.get(2, 0) == 0:
        issues.append("no level-2 customers")
    if level_counts.get(3, 0) == 0:
        issues.append("no level-3 customers")

    detail = (
        f"max_depth={max_depth}, level1={level_counts.get(1, 0)}, "
        f"level2={level_counts.get(2, 0)}, level3={level_counts.get(3, 0)}"
    )
    if issues:
        return ("customer_hierarchy", False, f"{detail}; issues: {'; '.join(issues)}")
    return ("customer_hierarchy", True, detail)


def _check_discount_tier_monotonicity(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    rows = conn.execute(
        """
        SELECT category, tier_id, min_quantity, discount_percent
        FROM discount_tiers
        ORDER BY category, min_quantity, tier_id
        """
    ).fetchall()
    if not rows:
        return ("discount_tier_monotonicity", False, "discount_tiers table is empty")

    by_category: dict[str, list[tuple[int, int, int]]] = {}
    for cat, tier_id, min_qty, disc_pct in rows:
        by_category.setdefault(cat, []).append((tier_id, min_qty, disc_pct))

    issues: list[str] = []
    for cat, tiers in sorted(by_category.items()):
        prev_min = 0
        prev_disc = -1
        for tier_id, min_qty, disc_pct in tiers:
            if min_qty <= 0 or not (0 <= disc_pct <= 100):
                issues.append(
                    f"{cat} tier {tier_id}: out-of-range ({min_qty}, {disc_pct}%)"
                )
            elif min_qty <= prev_min or disc_pct <= prev_disc:
                issues.append(
                    f"{cat} tier {tier_id}: non-monotonic ({min_qty}, {disc_pct}%) "
                    f"after ({prev_min}, {prev_disc}%)"
                )
            prev_min = min_qty
            prev_disc = disc_pct

    if issues:
        return ("discount_tier_monotonicity", False, "; ".join(issues[:5]))
    return (
        "discount_tier_monotonicity",
        True,
        f"strictly increasing min_quantity and discount_percent across {len(by_category)} categories",
    )


def _check_order_distribution(
    conn: sqlite3.Connection, scale: float
) -> tuple[str, bool, str]:
    total_customers = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if total_customers == 0 or total_orders == 0:
        return (
            "order_distribution",
            False,
            f"customers={total_customers}, orders={total_orders}",
        )

    counts = [
        cnt
        for (cnt,) in conn.execute(
            "SELECT COUNT(*) AS cnt FROM orders GROUP BY customer_id ORDER BY cnt DESC"
        ).fetchall()
    ]
    top_n = max(1, round(total_customers * 0.01))
    top_orders = sum(counts[:top_n])
    top_share = top_orders / total_orders
    busiest = counts[0] if counts else 0
    zero_order_customers = total_customers - len(counts)
    busiest_threshold = max(1, int(500 * scale))

    issues: list[str] = []
    if not (0.25 <= top_share <= 0.35):
        issues.append(f"top 1% share={top_share:.2%} (expected 25%..35%)")
    if busiest <= busiest_threshold:
        issues.append(f"busiest={busiest} (expected > {busiest_threshold})")
    if zero_order_customers == 0:
        issues.append("0 zero-order customers")

    detail = (
        f"top_1pct_share={top_share:.2%} (top {top_n} customers), "
        f"busiest={busiest}, zero_order_customers={zero_order_customers}"
    )
    if issues:
        return ("order_distribution", False, f"{detail}; issues: {'; '.join(issues)}")
    return ("order_distribution", True, detail)


def _check_date_bounds_and_leap_day(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    rows = conn.execute(
        "SELECT order_date, COUNT(*) FROM orders GROUP BY order_date"
    ).fetchall()
    if not rows:
        return ("date_bounds_and_leap_day", False, "orders table is empty")

    invalid_dates: list[str] = []
    out_of_range: list[str] = []
    leap_day_count = 0

    for date_str, cnt in rows:
        if date_str == LEAP_DAY:
            leap_day_count += cnt
        if not isinstance(date_str, str) or not ISO_DATE_RE.match(date_str):
            invalid_dates.append(repr(date_str))
            continue
        try:
            parsed = date.fromisoformat(date_str)
        except ValueError:
            invalid_dates.append(repr(date_str))
            continue
        if parsed < MIN_ORDER_DATE or parsed > MAX_ORDER_DATE:
            out_of_range.append(date_str)

    issues: list[str] = []
    if invalid_dates:
        issues.append(f"invalid dates: {', '.join(invalid_dates[:5])}")
    if out_of_range:
        issues.append(f"out-of-range dates: {', '.join(out_of_range[:5])}")
    if leap_day_count == 0:
        issues.append(f"no orders on {LEAP_DAY}")

    detail = f"distinct_dates={len(rows)}, leap_day_orders={leap_day_count}"
    if issues:
        return (
            "date_bounds_and_leap_day",
            False,
            f"{detail}; issues: {'; '.join(issues)}",
        )
    return ("date_bounds_and_leap_day", True, detail)


def _check_product_price_edge_cases(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    free_cnt, expensive_cnt, negative_cnt = conn.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN list_price_cents = 0 THEN 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN list_price_cents >= 10000000 THEN 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN list_price_cents < 0 THEN 1 ELSE 0 END), 0)
        FROM products
        """
    ).fetchone()

    issues: list[str] = []
    if free_cnt == 0:
        issues.append("no free (0 cent) products")
    if expensive_cnt == 0:
        issues.append("no very expensive (>= 10,000,000 cent) products")
    if negative_cnt > 0:
        issues.append(f"{negative_cnt} negative-price products")

    detail = f"free={free_cnt}, expensive={expensive_cnt}"
    if issues:
        return (
            "product_price_edge_cases",
            False,
            f"{detail}; issues: {'; '.join(issues)}",
        )
    return ("product_price_edge_cases", True, detail)


def _has_accented_latin(text: str) -> bool:
    for ch in text:
        if ord(ch) > 127:
            name = unicodedata.name(ch, "")
            if "LATIN" in name:
                return True
    return False


def _has_non_latin_letter(text: str) -> bool:
    for ch in text:
        if ch.isalpha() and ord(ch) > 127:
            name = unicodedata.name(ch, "")
            if "LATIN" not in name:
                return True
    return False


def _check_customer_name_edge_cases(conn: sqlite3.Connection) -> tuple[str, bool, str]:
    cur = conn.execute("SELECT name FROM customers")
    accent_cnt = 0
    apostrophe_cnt = 0
    non_latin_cnt = 0
    len_200_cnt = 0
    empty_cnt = 0

    for (name,) in cur:
        if not name:
            empty_cnt += 1
            continue
        if "'" in name or "\u2019" in name:
            apostrophe_cnt += 1
        if len(name) == 200:
            len_200_cnt += 1
        if _has_accented_latin(name):
            accent_cnt += 1
        if _has_non_latin_letter(name):
            non_latin_cnt += 1

    issues: list[str] = []
    if empty_cnt > 0:
        issues.append(f"{empty_cnt} empty name(s)")
    if accent_cnt == 0:
        issues.append("no accented names")
    if apostrophe_cnt == 0:
        issues.append("no apostrophe names")
    if non_latin_cnt == 0:
        issues.append("no non-Latin names")
    if len_200_cnt == 0:
        issues.append("no 200-char names")

    detail = (
        f"accents={accent_cnt}, apostrophes={apostrophe_cnt}, "
        f"non_latin={non_latin_cnt}, len_200={len_200_cnt}"
    )
    if issues:
        return (
            "customer_name_edge_cases",
            False,
            f"{detail}; issues: {'; '.join(issues)}",
        )
    return ("customer_name_edge_cases", True, detail)


def _check_tier_boundary_quantities(
    conn: sqlite3.Connection, scale: float
) -> tuple[str, bool, str]:
    below_targets: dict[str, set[int]] = {}
    exact_targets: dict[str, set[int]] = {}
    above_targets: dict[str, set[int]] = {}

    for cat, min_qty in conn.execute(
        "SELECT category, min_quantity FROM discount_tiers"
    ).fetchall():
        below_targets.setdefault(cat, set()).add(min_qty - 1)
        exact_targets.setdefault(cat, set()).add(min_qty)
        above_targets.setdefault(cat, set()).add(min_qty + 1)

    below_cnt = 0
    exact_cnt = 0
    above_cnt = 0

    for cat, qty, cnt in conn.execute(
        """
        SELECT p.category, ol.quantity, COUNT(*)
        FROM order_lines ol
        JOIN products p ON p.sku = ol.sku
        GROUP BY p.category, ol.quantity
        """
    ).fetchall():
        if qty in below_targets.get(cat, ()):
            below_cnt += cnt
        if qty in exact_targets.get(cat, ()):
            exact_cnt += cnt
        if qty in above_targets.get(cat, ()):
            above_cnt += cnt

    exact_threshold = max(1, round(200 * scale))
    issues: list[str] = []
    if below_cnt == 0:
        issues.append("no lines at min_quantity - 1")
    if exact_cnt < exact_threshold:
        issues.append(f"exact min_quantity lines={exact_cnt} (< {exact_threshold})")
    if above_cnt == 0:
        issues.append("no lines at min_quantity + 1")

    detail = f"below={below_cnt}, exact={exact_cnt}, above={above_cnt}"
    if issues:
        return (
            "tier_boundary_quantities",
            False,
            f"{detail}; issues: {'; '.join(issues)}",
        )
    return ("tier_boundary_quantities", True, detail)


def validate_database(db_path: str, scale: float = 1.0) -> list[tuple[str, bool, str]]:
    """Return list of (check_name, passed, detail) results."""
    if scale <= 0:
        raise ValueError(f"scale must be positive, got {scale}")

    with sqlite3.connect(db_path) as conn:
        results: list[tuple[str, bool, str]] = [
            _check_row_counts(conn, scale),
            _check_foreign_keys(conn),
            _check_id_formats_and_contiguity(conn),
            _check_line_numbers(conn),
            _check_customer_hierarchy(conn),
            _check_discount_tier_monotonicity(conn),
            _check_order_distribution(conn, scale),
            _check_date_bounds_and_leap_day(conn),
            _check_product_price_edge_cases(conn),
            _check_customer_name_edge_cases(conn),
            _check_tier_boundary_quantities(conn, scale),
        ]

    checksum = compute_checksum(db_path)
    checksum_ok = bool(HEX64_RE.fullmatch(checksum))
    results.append(("checksum", checksum_ok, checksum))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a PricingLab SQLite database against datagen/CONTRACT.md."
    )
    parser.add_argument(
        "--db",
        default="data/pricinglab.db",
        help="Path to the SQLite database file (default: data/pricinglab.db).",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help="Scale factor used when generating the database (default: 1.0).",
    )
    args = parser.parse_args(argv)

    db_file = Path(args.db)
    if not db_file.is_file():
        print(f"ERROR: database file not found: {args.db}", file=sys.stderr)
        return 1

    results = validate_database(str(db_file), scale=args.scale)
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
    raise SystemExit(main())
