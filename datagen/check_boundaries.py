"""Part E: Verify tier-boundary order lines against the running PricingLab API."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class BoundaryLine:
    line_id: int
    order_id: str
    customer_id: str
    sku: str
    category: str
    quantity: int
    boundary_kind: str  # "exact", "below", or "above"
    expected_discount_percent: int


def expected_discount(
    quantity: int,
    tiers: list[tuple[int, int]],
) -> int:
    """Return the highest tier discount_percent whose min_quantity <= quantity."""
    best_percent = 0
    best_min = 0
    for min_qty, pct in tiers:
        if quantity >= min_qty and min_qty >= best_min:
            best_percent = pct
            best_min = min_qty
    return best_percent


def load_tiers_by_category(
    conn: sqlite3.Connection,
) -> dict[str, list[tuple[int, int]]]:
    rows = conn.execute(
        "SELECT category, min_quantity, discount_percent "
        "FROM discount_tiers ORDER BY category, min_quantity"
    ).fetchall()
    tiers: dict[str, list[tuple[int, int]]] = {}
    for category, min_qty, pct in rows:
        tiers.setdefault(category, []).append((int(min_qty), int(pct)))
    return tiers


def sample_boundary_lines(db_path: str, limit: int = 200) -> list[BoundaryLine]:
    """Deterministically sample up to `limit` order lines at tier boundaries.

    Splits the sample across exact tier minimums (~50%), one-below (~25%),
    and one-above (~25%) so both inclusive-boundary and off-by-one bugs show up.
    """
    conn = sqlite3.connect(db_path)
    try:
        tiers_by_cat = load_tiers_by_category(conn)

        exact_target = (limit + 1) // 2
        below_target = (limit - exact_target) // 2
        above_target = limit - exact_target - below_target

        queries = [
            (
                "exact",
                exact_target,
                """
                SELECT DISTINCT ol.line_id, ol.order_id, o.customer_id,
                                ol.sku, p.category, ol.quantity
                FROM order_lines ol
                JOIN orders o ON o.order_id = ol.order_id
                JOIN products p ON p.sku = ol.sku
                JOIN discount_tiers dt
                  ON dt.category = p.category AND ol.quantity = dt.min_quantity
                ORDER BY ol.line_id
                LIMIT ?
                """,
            ),
            (
                "below",
                below_target,
                """
                SELECT DISTINCT ol.line_id, ol.order_id, o.customer_id,
                                ol.sku, p.category, ol.quantity
                FROM order_lines ol
                JOIN orders o ON o.order_id = ol.order_id
                JOIN products p ON p.sku = ol.sku
                JOIN discount_tiers dt
                  ON dt.category = p.category AND ol.quantity = dt.min_quantity - 1
                ORDER BY ol.line_id
                LIMIT ?
                """,
            ),
            (
                "above",
                above_target,
                """
                SELECT DISTINCT ol.line_id, ol.order_id, o.customer_id,
                                ol.sku, p.category, ol.quantity
                FROM order_lines ol
                JOIN orders o ON o.order_id = ol.order_id
                JOIN products p ON p.sku = ol.sku
                JOIN discount_tiers dt
                  ON dt.category = p.category AND ol.quantity = dt.min_quantity + 1
                ORDER BY ol.line_id
                LIMIT ?
                """,
            ),
        ]

        selected: list[BoundaryLine] = []
        seen_ids: set[int] = set()
        for kind, quota, sql in queries:
            if quota <= 0:
                continue
            for line_id, order_id, customer_id, sku, category, quantity in conn.execute(
                sql, (quota,)
            ):
                if line_id in seen_ids:
                    continue
                seen_ids.add(line_id)
                exp = expected_discount(int(quantity), tiers_by_cat.get(category, []))
                selected.append(
                    BoundaryLine(
                        line_id=int(line_id),
                        order_id=str(order_id),
                        customer_id=str(customer_id),
                        sku=str(sku),
                        category=str(category),
                        quantity=int(quantity),
                        boundary_kind=kind,
                        expected_discount_percent=exp,
                    )
                )
        return selected
    finally:
        conn.close()


def fetch_quote_discount(
    api_base: str,
    customer_id: str,
    sku: str,
    quantity: int,
    timeout: float = 10.0,
) -> int:
    url = api_base.rstrip("/") + "/quotes"
    payload = json.dumps(
        {
            "customerId": customer_id,
            "lines": [{"sku": sku, "quantity": quantity}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    lines = body.get("lines") or []
    if len(lines) != 1:
        raise ValueError(f"Expected 1 quote line from {url}, got {len(lines)}")
    return int(lines[0]["discountPercent"])


def check_boundaries(
    db_path: str,
    api_base: str,
    limit: int = 200,
    timeout: float = 10.0,
) -> tuple[int, int, list[tuple[BoundaryLine, int]]]:
    """Check `limit` tier-boundary lines against `POST /quotes`.

    Returns (total_checked, passed_count, mismatches) where each mismatch is
    (BoundaryLine, actual_discount_percent).
    """
    lines = sample_boundary_lines(db_path, limit=limit)
    mismatches: list[tuple[BoundaryLine, int]] = []
    for line in lines:
        actual = fetch_quote_discount(
            api_base=api_base,
            customer_id=line.customer_id,
            sku=line.sku,
            quantity=line.quantity,
            timeout=timeout,
        )
        if actual != line.expected_discount_percent:
            mismatches.append((line, actual))
    passed = len(lines) - len(mismatches)
    return len(lines), passed, mismatches


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify tier-boundary order lines against the running PricingLab API."
    )
    parser.add_argument(
        "--db",
        default="data/pricinglab.db",
        help="Path to the generated SQLite database (default: data/pricinglab.db)",
    )
    parser.add_argument(
        "--api",
        default="http://localhost:5080",
        help="Base URL of the running PricingLab API (default: http://localhost:5080)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=200,
        help="Number of tier-boundary order lines to check (default: 200)",
    )
    args = parser.parse_args(argv)

    try:
        total, passed, mismatches = check_boundaries(
            db_path=args.db,
            api_base=args.api,
            limit=args.limit,
        )
    except urllib.error.URLError as exc:
        print(f"[ERROR] Could not reach PricingLab API at {args.api}: {exc}", file=sys.stderr)
        return 1

    print(f"Checked {total} tier-boundary lines against {args.api}: {passed} passed, {len(mismatches)} failed")

    if mismatches:
        by_kind: dict[str, int] = {}
        for line, _ in mismatches:
            by_kind[line.boundary_kind] = by_kind.get(line.boundary_kind, 0) + 1
        print(f"Failures by boundary kind: {by_kind}")
        print("Sample mismatches (first 10):")
        for line, actual in mismatches[:10]:
            print(
                f"  [{line.boundary_kind}] order={line.order_id} sku={line.sku} "
                f"category={line.category} qty={line.quantity}: "
                f"expected={line.expected_discount_percent}% actual={actual}%"
            )
        if set(by_kind.keys()) == {"exact"}:
            print(
                "Hint: All failures are at exact tier minimums. "
                "Check that the Lab 1 fix (`quantity >= tier.MinQuantity`) is merged."
            )
        return 1

    print("[PASS] All tier-boundary quotes match the contract.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
