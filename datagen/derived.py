"""Post-load derivation of product classifications and competitor prices."""

from __future__ import annotations

import hashlib
import math
import random
import sqlite3


def make_rng(seed: int, namespace: str) -> random.Random:
    """Derive a deterministic, isolated RNG from master seed and namespace."""
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile on an ascending sorted list."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    k = (pct / 100.0) * (n - 1)
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def _classify_revenue(value: float, p50: float, p75: float, p85: float, p95: float) -> str:
    if value >= p95:
        return "Very High"
    if value >= p85:
        return "High"
    if value >= p75:
        return "Average"
    if value >= p50:
        return "Medium"
    return "Low"


def _classify_margin(value: float, p50: float, p75: float, p85: float, p95: float) -> str:
    if value >= p95:
        return "Premium"
    if value >= p85:
        return "Superior"
    if value >= p75:
        return "Luxury"
    if value >= p50:
        return "Standard"
    return "Value"


def derive_classifications_and_competitors(conn: sqlite3.Connection, seed: int) -> None:
    """Populate products.revenue_class, products.margin_class, and competitor_prices from sales."""
    rng = make_rng(seed, "derived")

    # 1. Aggregate 2-year net revenue and net margin % per product.
    rows = conn.execute(
        """
        SELECT
            p.material_id,
            p.list_price_cents,
            COALESCE(SUM(ol.net_sale_amount_cents), 0) AS total_net,
            COALESCE(SUM(ol.cogs_cents), 0) AS total_cogs,
            COALESCE(SUM(ol.cts_cents), 0) AS total_cts
        FROM products AS p
        LEFT JOIN order_lines AS ol ON ol.material_id = p.material_id
        GROUP BY p.material_id, p.list_price_cents
        ORDER BY p.material_id ASC
        """
    ).fetchall()

    if not rows:
        return

    metrics: list[tuple[str, int, float, float]] = []
    revenues: list[float] = []
    margins: list[float] = []

    for material_id, list_price_cents, total_net, total_cogs, total_cts in rows:
        net_rev = float(total_net)
        net_margin_pct = (
            ((total_net - total_cogs - total_cts) / total_net) * 100.0
            if total_net > 0
            else 0.0
        )
        metrics.append((material_id, list_price_cents, net_rev, net_margin_pct))
        revenues.append(net_rev)
        margins.append(net_margin_pct)

    revenues.sort()
    margins.sort()

    rev_p50 = _percentile(revenues, 50.0)
    rev_p75 = _percentile(revenues, 75.0)
    rev_p85 = _percentile(revenues, 85.0)
    rev_p95 = _percentile(revenues, 95.0)

    mar_p50 = _percentile(margins, 50.0)
    mar_p75 = _percentile(margins, 75.0)
    mar_p85 = _percentile(margins, 85.0)
    mar_p95 = _percentile(margins, 95.0)

    product_updates = [
        (
            _classify_revenue(net_rev, rev_p50, rev_p75, rev_p85, rev_p95),
            _classify_margin(net_margin_pct, mar_p50, mar_p75, mar_p85, mar_p95),
            material_id,
        )
        for material_id, _list_price, net_rev, net_margin_pct in metrics
    ]

    conn.executemany(
        """
        UPDATE products
        SET revenue_class = ?, margin_class = ?
        WHERE material_id = ?
        """,
        product_updates,
    )

    # 2. Compute each product's latest unit net price (ORDER BY order_date DESC, line_id DESC)
    #    using a fixed-width sortable key so SQLite computes MAX in O(products) memory.
    latest_rows = conn.execute(
        """
        SELECT
            ol.material_id,
            MAX(
                o.order_date
                || ':' || printf('%012d', ol.line_id)
                || ':' || (ol.net_sale_amount_cents / ol.qty)
            ) AS latest_key
        FROM order_lines AS ol
        JOIN orders AS o ON o.order_id = ol.order_id
        GROUP BY ol.material_id
        """
    ).fetchall()

    latest_price_by_material: dict[str, int] = {
        material_id: int(latest_key.rsplit(":", 1)[1])
        for material_id, latest_key in latest_rows
        if latest_key is not None
    }

    competitor_rows: list[tuple[str, str, int, int]] = []
    for material_id, list_price_cents, _net_rev, _net_margin_pct in metrics:
        last_net_price_cents = latest_price_by_material.get(material_id, list_price_cents)
        delta = rng.randint(200, 500)
        sign = rng.choice((-1, 1))
        competitor_price_cents = max(100, last_net_price_cents + sign * delta)
        competitor_rows.append(
            (
                material_id,
                "Primary Competitor",
                last_net_price_cents,
                competitor_price_cents,
            )
        )

    conn.executemany(
        """
        INSERT OR REPLACE INTO competitor_prices (
            material_id,
            competitor_name,
            last_net_price_cents,
            competitor_price_cents
        )
        VALUES (?, ?, ?, ?)
        """,
        competitor_rows,
    )
