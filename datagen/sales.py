"""Streaming generator for 1M orders (~4M order lines) and derived classifications."""

from __future__ import annotations

import datetime
import math
import sqlite3

from datagen.masters import (
    SENSITIVITY_PED_MULTIPLIER,
    make_rng,
)

# 2-year timeline: Year 1 = 2025, Year 2 = 2026
_START_DATE = datetime.date(2025, 1, 1)
_END_DATE = datetime.date(2026, 12, 31)
_ALL_DATES: tuple[str, ...] = tuple(
    (_START_DATE + datetime.timedelta(days=offset)).isoformat()
    for offset in range((_END_DATE - _START_DATE).days + 1)
)
_IS_YEAR2: tuple[bool, ...] = tuple(d.startswith("2026-") for d in _ALL_DATES)

_MONTHLY_SEASONALITY: dict[int, int] = {
    1: 90, 2: 93, 3: 112, 4: 96, 5: 99, 6: 114,
    7: 92, 8: 94, 9: 113, 10: 105, 11: 114, 12: 132,
}


def _build_date_cum_weights() -> tuple[int, ...]:
    cum: list[int] = []
    running = 0
    for iso in _ALL_DATES:
        d = datetime.date.fromisoformat(iso)
        month_idx = (d.year - 2025) * 12 + (d.month - 1)  # 0..23
        trend = 100 + month_idx  # ~+12% YoY organic order volume growth
        seas = _MONTHLY_SEASONALITY[d.month]
        dow = 10 if d.weekday() < 5 else 3
        running += trend * seas * dow
        cum.append(running)
    return tuple(cum)


_DATE_CUM_WEIGHTS: tuple[int, ...] = _build_date_cum_weights()

# Discrete price multiplier table (in basis points around list price: 0.85x .. 1.15x)
# Provides clean historical price variation so Use Case 2 PED regression recovers true_ped.
_PRICE_SHOCKS_BP: tuple[int, ...] = (8500, 9000, 9500, 10000, 10000, 10000, 10500, 11000, 11500)


def stream_orders_and_lines(
    conn: sqlite3.Connection,
    seed: int,
    products: list[tuple[str, str, str, str, int, int, float, None, None]],
    customers: list[tuple[str, str, float, str]],
    order_count: int = 1_000_000,
    batch_size: int = 50_000,
) -> tuple[int, int]:
    """Stream-insert `order_count` orders and proportional (~4x) order_lines in batches.

    Returns (total_orders_inserted, total_lines_inserted).
    """
    rng = make_rng(seed, "sales")
    n_products = len(products)
    n_customers = len(customers)

    # Skew product demand weights so Revenue Classification percentiles separate cleanly
    # (top products generate much more revenue than bottom products).
    prod_cum_weights: list[int] = []
    w_sum = 0
    for idx in range(n_products):
        # Smooth Pareto-like integer weight: rank 1 highest, rank 50 lowest
        w = max(5, int(1000 // (idx + 3)))
        w_sum += w
        prod_cum_weights.append(w_sum)

    # Pre-unpack product tuples for tight loop speed
    mat_ids = [p[0] for p in products]
    uoms = [p[2] for p in products]
    currencies = [p[3] for p in products]
    base_costs = [p[4] for p in products]
    list_prices = [p[5] for p in products]
    true_peds = [p[6] for p in products]
    # Per-product deterministic Year-2 cost inflation (3%..6% -> 10300..10600 bp)
    y2_cost_bp = [10300 + (i * 61) % 301 for i in range(n_products)]
    # Per-product Year-2 list price adjustment (2%..5% -> 10200..10500 bp)
    y2_price_bp = [10200 + (i * 53) % 301 for i in range(n_products)]
    # Base demand per line by product (12..40 units)
    base_qtys = [12 + (i * 7) % 29 for i in range(n_products)]

    cust_ids = [c[0] for c in customers]
    # Store customer discount in basis points (e.g. 6.5% -> 650 bp) for exact integer math
    cust_disc_bp = [round(c[2] * 100) for c in customers]
    cust_ped_mult = [SENSITIVITY_PED_MULTIPLIER[c[3]] for c in customers]

    all_dates = _ALL_DATES
    is_year2_arr = _IS_YEAR2
    date_indices = list(range(len(all_dates)))
    price_shocks = _PRICE_SHOCKS_BP
    n_shocks = len(price_shocks)

    # Precompute exp lookup for speed? math.pow is fast enough per line, or log-linear
    randrange = rng.randrange
    randint = rng.randint
    choices = rng.choices

    order_id_num = 0
    line_id_num = 0

    insert_orders_sql = "INSERT INTO orders (order_id, order_date, customer_id) VALUES (?, ?, ?)"
    insert_lines_sql = (
        "INSERT INTO order_lines ("
        "line_id, order_id, line_number, material_id, qty, uom, currency, "
        "unit_cost_cents, list_price_cents, discount_amount_cents, "
        "net_sale_amount_cents, cogs_cents, cts_cents"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    )

    remaining = order_count
    while remaining > 0:
        cur_batch = min(batch_size, remaining)
        chosen_date_idxs = choices(date_indices, cum_weights=_DATE_CUM_WEIGHTS, k=cur_batch)
        chosen_cust_idxs = [randrange(n_customers) for _ in range(cur_batch)]
        line_counts = [randint(1, 7) for _ in range(cur_batch)]  # avg = 4.0 lines/order
        batch_total_lines = sum(line_counts)
        chosen_prod_idxs = choices(range(n_products), cum_weights=prod_cum_weights, k=batch_total_lines)

        orders_batch: list[tuple[str, str, str]] = []
        lines_batch: list[tuple[int, str, int, str, int, str, str, int, int, int, int, int, int]] = []
        append_order = orders_batch.append
        append_line = lines_batch.append

        p_cursor = 0
        for b_idx in range(cur_batch):
            order_id_num += 1
            oid = f"O-{order_id_num:07d}"
            d_idx = chosen_date_idxs[b_idx]
            c_idx = chosen_cust_idxs[b_idx]
            append_order((oid, all_dates[d_idx], cust_ids[c_idx]))

            is_y2 = is_year2_arr[d_idx]
            disc_bp = cust_disc_bp[c_idx]
            ped_mult = cust_ped_mult[c_idx]
            k_lines = line_counts[b_idx]

            for l_num in range(1, k_lines + 1):
                p_idx = chosen_prod_idxs[p_cursor]
                p_cursor += 1

                cost = base_costs[p_idx]
                l_price = list_prices[p_idx]
                if is_y2:
                    cost = (cost * y2_cost_bp[p_idx] + 5000) // 10000
                    l_price = (l_price * y2_price_bp[p_idx] + 5000) // 10000

                shock_bp = price_shocks[randrange(n_shocks)]
                eff_list_price = (l_price * shock_bp + 5000) // 10000
                # Ensure list price never drops below cost
                if eff_list_price < cost:
                    eff_list_price = cost

                # Demand response: qty = base_qty * (eff_net_price / baseline_net_price) ^ (ped * cust_mult) * noise
                # Since shock_bp / 10000 is the exact price ratio vs baseline:
                price_ratio = shock_bp / 10000.0
                eff_ped = true_peds[p_idx] * ped_mult
                noise = 0.88 + randrange(25) / 100.0  # 0.88 .. 1.12
                qty = max(1, int(round(base_qtys[p_idx] * math.pow(price_ratio, eff_ped) * noise)))

                gross = eff_list_price * qty
                discount_amt = (gross * disc_bp + 5000) // 10000
                net_sale = gross - discount_amt
                cogs = cost * qty
                # Governed CTS (Cost-to-Serve): 3% of COGS + $1.50 (150 cents) line handling
                cts = (cogs * 3 + 50) // 100 + 150

                line_id_num += 1
                append_line((
                    line_id_num,
                    oid,
                    l_num,
                    mat_ids[p_idx],
                    qty,
                    uoms[p_idx],
                    currencies[p_idx],
                    cost,
                    eff_list_price,
                    discount_amt,
                    net_sale,
                    cogs,
                    cts,
                ))

        conn.executemany(insert_orders_sql, orders_batch)
        conn.executemany(insert_lines_sql, lines_batch)
        remaining -= cur_batch

    return order_id_num, line_id_num


def derive_classifications_and_competitors(
    conn: sqlite3.Connection,
    seed: int,
) -> None:
    """Populate products.revenue_class, products.margin_class, and competitor_prices from sales."""
    rng = make_rng(seed, "derived")

    # Aggregate 2-year net revenue and gross margin % per product in a single scan
    rows = conn.execute(
        """
        SELECT
            material_id,
            SUM(net_sale_amount_cents) AS total_net,
            SUM(cogs_cents) AS total_cogs,
            SUM(cts_cents) AS total_cts
        FROM order_lines
        GROUP BY material_id
        ORDER BY material_id
        """
    ).fetchall()

    revenues: list[tuple[str, int]] = []
    margins: list[tuple[str, float]] = []
    for mat_id, total_net, total_cogs, total_cts in rows:
        net_val = int(total_net or 0)
        cogs_val = int(total_cogs or 0)
        cts_val = int(total_cts or 0)
        revenues.append((mat_id, net_val))
        margin_pct = ((net_val - cogs_val - cts_val) / net_val * 100.0) if net_val > 0 else 0.0
        margins.append((mat_id, margin_pct))

    def _percentile_threshold(sorted_vals: list[float], pct: float) -> float:
        idx = min(len(sorted_vals) - 1, max(0, int(math.floor((pct / 100.0) * (len(sorted_vals) - 1)))))
        return sorted_vals[idx]

    rev_vals = sorted(v for _, v in revenues)
    r95 = _percentile_threshold(rev_vals, 95)
    r85 = _percentile_threshold(rev_vals, 85)
    r75 = _percentile_threshold(rev_vals, 75)
    r50 = _percentile_threshold(rev_vals, 50)

    mar_vals = sorted(v for _, v in margins)
    m95 = _percentile_threshold(mar_vals, 95)
    m85 = _percentile_threshold(mar_vals, 85)
    m75 = _percentile_threshold(mar_vals, 75)
    m50 = _percentile_threshold(mar_vals, 50)

    rev_class_map: dict[str, str] = {}
    for mat_id, val in revenues:
        if val >= r95:
            cls = "Very High"
        elif val >= r85:
            cls = "High"
        elif val >= r75:
            cls = "Average"
        elif val >= r50:
            cls = "Medium"
        else:
            cls = "Low"
        rev_class_map[mat_id] = cls

    mar_class_map: dict[str, str] = {}
    for mat_id, val in margins:
        if val >= m95:
            cls = "Premium"
        elif val >= m85:
            cls = "Superior"
        elif val >= m75:
            cls = "Luxury"
        elif val >= m50:
            cls = "Standard"
        else:
            cls = "Value"
        mar_class_map[mat_id] = cls

    conn.executemany(
        "UPDATE products SET revenue_class = ?, margin_class = ? WHERE material_id = ?",
        [(rev_class_map[m], mar_class_map[m], m) for m in sorted(rev_class_map)],
    )

    # Last net sales unit price per product (by latest order_date, then line_id)
    last_price_rows = conn.execute(
        """
        WITH ranked AS (
            SELECT
                ol.material_id,
                (ol.net_sale_amount_cents / ol.qty) AS unit_net_cents,
                ROW_NUMBER() OVER (
                    PARTITION BY ol.material_id
                    ORDER BY o.order_date DESC, ol.line_id DESC
                ) AS rn
            FROM order_lines ol
            JOIN orders o ON o.order_id = ol.order_id
        )
        SELECT material_id, unit_net_cents
        FROM ranked
        WHERE rn = 1
        ORDER BY material_id
        """
    ).fetchall()

    comp_rows: list[tuple[str, str, int, int]] = []
    for mat_id, last_net in last_price_rows:
        last_net_i = int(last_net)
        delta_cents = rng.randint(200, 500)  # $2.00 .. $5.00
        if rng.randrange(2) == 0:
            delta_cents = -delta_cents
        comp_price = max(100, last_net_i + delta_cents)
        comp_rows.append((mat_id, "Primary Competitor", last_net_i, comp_price))

    conn.executemany(
        "INSERT INTO competitor_prices (material_id, competitor_name, last_net_price_cents, competitor_price_cents) "
        "VALUES (?, ?, ?, ?)",
        comp_rows,
    )
