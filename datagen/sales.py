"""Streaming batch generator for orders and order_lines."""

from __future__ import annotations

import datetime
import hashlib
import random
import sqlite3

try:
    from datagen.masters import SENSITIVITY_PED_MULTIPLIER, make_rng
except ImportError:
    SENSITIVITY_PED_MULTIPLIER: dict[str, float] = {
        "Loyal Customer": 0.40,
        "Friendly Customer": 0.70,
        "Stable Customer": 1.00,
        "Watchful Customer": 1.35,
        "Fast Reactive Customer": 1.75,
    }

    def make_rng(seed: int, namespace: str) -> random.Random:
        digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
        return random.Random(int.from_bytes(digest[:8], "big"))


# B2B monthly seasonality multipliers (quarter-end and Q4 spikes).
_MONTHLY_SEASONALITY: dict[int, float] = {
    1: 0.88,
    2: 0.90,
    3: 1.12,
    4: 0.95,
    5: 0.98,
    6: 1.15,
    7: 0.92,
    8: 0.94,
    9: 1.14,
    10: 1.08,
    11: 1.18,
    12: 1.25,
}

# Discrete transaction list-price shock multipliers in basis points (0.85x..1.15x).
_SHOCK_BP: tuple[int, ...] = (
    8500,
    9000,
    9500,
    9800,
    10000,
    10000,
    10000,
    10200,
    10500,
    11000,
    11500,
)

_INSERT_ORDER_SQL = (
    "INSERT INTO orders (order_id, order_date, customer_id) VALUES (?, ?, ?)"
)

_INSERT_LINE_SQL = (
    "INSERT INTO order_lines ("
    "line_id, order_id, line_number, material_id, qty, uom, currency, "
    "unit_cost_cents, list_price_cents, discount_amount_cents, "
    "net_sale_amount_cents, cogs_cents, cts_cents, is_contracted"
    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def _build_alias_table(weights: list[float]) -> tuple[list[float], list[int]]:
    """Build a Vose alias table for deterministic O(1) discrete sampling."""
    n = len(weights)
    total = sum(weights)
    scaled = [w * n / total for w in weights]
    prob = [0.0] * n
    alias = [0] * n
    small: list[int] = []
    large: list[int] = []

    for i, p in enumerate(scaled):
        if p < 1.0:
            small.append(i)
        else:
            large.append(i)

    while small and large:
        s = small.pop()
        l = large.pop()
        prob[s] = scaled[s]
        alias[s] = l
        scaled[l] = (scaled[l] + scaled[s]) - 1.0
        if scaled[l] < 1.0:
            small.append(l)
        else:
            large.append(l)

    while large:
        prob[large.pop()] = 1.0
    while small:
        prob[small.pop()] = 1.0

    return prob, alias


def _build_calendar() -> tuple[tuple[str, ...], tuple[bool, ...], list[float]]:
    """Build 2025-01-01..2026-12-31 date strings, Year-2 flags, and B2B weights."""
    start = datetime.date(2025, 1, 1)
    end = datetime.date(2026, 12, 31)
    num_days = (end - start).days + 1

    dates: list[str] = []
    is_y2: list[bool] = []
    weights: list[float] = []

    for offset in range(num_days):
        d = start + datetime.timedelta(days=offset)
        month_idx = (d.year - 2025) * 12 + (d.month - 1)
        trend = 100.0 + month_idx
        season = _MONTHLY_SEASONALITY[d.month]
        dow_weight = 10.0 if d.weekday() < 5 else 3.0

        dates.append(d.isoformat())
        is_y2.append(d.year == 2026)
        weights.append(trend * season * dow_weight)

    return tuple(dates), tuple(is_y2), weights


def stream_orders_and_lines(
    conn: sqlite3.Connection,
    seed: int,
    products: list[tuple[str, str, str, str, int, int, float, None, None]],
    customers: list[tuple[str, str, float, str]],
    order_count: int = 1_000_000,
    batch_size: int = 50_000,
    contracts: list[tuple[int, str, str, int, str, str]] | None = None,
) -> tuple[int, int]:
    """Stream-insert orders and order_lines in batches; return (total_orders, total_lines)."""
    if order_count <= 0:
        return 0, 0
    if not products:
        raise ValueError("products must not be empty")
    if not customers:
        raise ValueError("customers must not be empty")
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")

    # Build fast O(1) lookup: (customer_id, material_id) -> [(start_date, end_date, contract_price_cents)].
    contract_map: dict[tuple[str, str], list[tuple[str, str, int]]] = {}
    if contracts:
        for _contract_id, c_id, m_id, c_price, s_date, e_date in contracts:
            contract_map.setdefault((c_id, m_id), []).append(
                (s_date, e_date, c_price)
            )

    rng = make_rng(seed, "sales")
    rand = rng.random

    # 1. Precompute 2-year calendar alias table (2025-01-01 .. 2026-12-31).
    dates, is_y2_flags, date_weights = _build_calendar()
    n_days = len(dates)
    date_prob, date_alias = _build_alias_table(date_weights)

    # 2. Precompute per-product arrays, Year-2 inflation/list adjustments, and
    #    smoothly skewed popularity weights for Revenue percentile separation.
    n_products = len(products)
    prod_ids: list[str] = []
    prod_uoms: list[str] = []
    prod_currencies: list[str] = []
    prod_y1_cost: list[int] = []
    prod_y2_cost: list[int] = []
    prod_y1_list: list[int] = []
    prod_y2_list: list[int] = []
    prod_ped: list[float] = []
    prod_base_qty: list[int] = []

    for row in products:
        material_id, _name, uom, currency, base_cost, base_list, true_ped = row[:7]

        # Year-2 per-product unit cost inflation (+3%..+6%) and list adjustment (+2%..+5%).
        cost_infl_bp = rng.randint(301, 599)
        y2_cost = (base_cost * (10000 + cost_infl_bp) + 5000) // 10000

        list_adj_bp = rng.randint(201, 499)
        y2_list = (base_list * (10000 + list_adj_bp) + 5000) // 10000
        if y2_list < y2_cost:
            y2_list = y2_cost

        prod_ids.append(material_id)
        prod_uoms.append(uom)
        prod_currencies.append(currency)
        prod_y1_cost.append(base_cost)
        prod_y2_cost.append(y2_cost)
        prod_y1_list.append(base_list)
        prod_y2_list.append(y2_list)
        prod_ped.append(true_ped)
        prod_base_qty.append(rng.randint(6, 24))

    # Assign shuffled popularity ranks so revenue tiers are independent of material_id order.
    # Scale the skew amplitude smoothly for very small --scale runs so every SKU gets coverage.
    ranks = list(range(n_products))
    rng.shuffle(ranks)
    avg_lines_per_prod = (4.0 * order_count) / n_products
    skew_amp = min(19.0, max(1.0, avg_lines_per_prod / 20.0))
    denom = max(1, n_products - 1)
    prod_weights = [
        1.0 + skew_amp * ((1.0 - (r / denom)) ** 3.0) for r in ranks
    ]
    prod_prob, prod_alias = _build_alias_table(prod_weights)

    # 3. Precompute per-customer arrays.
    n_customers = len(customers)
    cust_ids: list[str] = []
    cust_disc_bp: list[int] = []
    cust_ped_mult: list[float] = []

    for cust_id, _cname, disc_pct, sens_class in customers:
        cust_ids.append(cust_id)
        cust_disc_bp.append(round(disc_pct * 100))
        cust_ped_mult.append(SENSITIVITY_PED_MULTIPLIER[sens_class])

    # 4. Stream orders and order_lines in batches.
    shock_bp = _SHOCK_BP
    n_shocks = len(shock_bp)

    orders_batch: list[tuple[str, str, str]] = []
    lines_batch: list[
        tuple[int, str, int, str, int, str, str, int, int, int, int, int, int, int]
    ] = []
    append_order = orders_batch.append
    append_line = lines_batch.append
    get_contracts = contract_map.get

    line_id = 0
    total_orders = 0

    for order_idx in range(1, order_count + 1):
        order_id = f"O-{order_idx:07d}"

        # Sample order date via alias table.
        u = rand() * n_days
        d_idx = int(u)
        if u - d_idx >= date_prob[d_idx]:
            d_idx = date_alias[d_idx]
        order_date = dates[d_idx]
        is_y2 = is_y2_flags[d_idx]

        # Sample customer uniformly.
        c_idx = int(rand() * n_customers)
        cust_id = cust_ids[c_idx]
        disc_bp = cust_disc_bp[c_idx]
        ped_mult = cust_ped_mult[c_idx]

        append_order((order_id, order_date, cust_id))

        # Sample 1..7 lines per order (mean 4.0).
        n_lines = int(rand() * 7) + 1
        seen_prods: list[int] = []

        for line_number in range(1, n_lines + 1):
            line_id += 1

            # Sample product via alias table, avoiding duplicates within the same order.
            p_idx = 0
            for _ in range(8):
                up = rand() * n_products
                cand = int(up)
                if up - cand >= prod_prob[cand]:
                    cand = prod_alias[cand]
                if cand not in seen_prods:
                    p_idx = cand
                    break
                p_idx = cand
            seen_prods.append(p_idx)

            if is_y2:
                unit_cost = prod_y2_cost[p_idx]
                base_eff_list = prod_y2_list[p_idx]
            else:
                unit_cost = prod_y1_cost[p_idx]
                base_eff_list = prod_y1_list[p_idx]

            # Discrete list price shock (0.85x..1.15x), clamped >= unit_cost_cents.
            s_bp = shock_bp[int(rand() * n_shocks)]
            eff_list_price = (base_eff_list * s_bp + 5000) // 10000
            if eff_list_price < unit_cost:
                eff_list_price = unit_cost

            # Check for an active customer-product contract (inclusive date range).
            mat_id = prod_ids[p_idx]
            is_contracted = 0
            if contract_map:
                windows = get_contracts((cust_id, mat_id))
                if windows is not None:
                    for s_date, e_date, c_price in windows:
                        if s_date <= order_date <= e_date:
                            eff_list_price = c_price
                            is_contracted = 1
                            break

            # PED elasticity demand response with multiplicative noise in [0.88, 1.12).
            shock_ratio = eff_list_price / base_eff_list
            noise = 0.88 + rand() * 0.24
            raw_qty = prod_base_qty[p_idx] * (
                shock_ratio ** (prod_ped[p_idx] * ped_mult)
            ) * noise
            qty = int(raw_qty + 0.5)
            if qty < 1:
                qty = 1

            # Exact integer-cent accounting (customer discounts do not stack on contracts).
            gross = eff_list_price * qty
            if is_contracted:
                discount_amount = 0
                net_sale_amount = gross
            else:
                discount_amount = (gross * disc_bp + 5000) // 10000
                net_sale_amount = gross - discount_amount
            cogs = unit_cost * qty
            cts = (cogs * 3 + 50) // 100 + 150

            append_line(
                (
                    line_id,
                    order_id,
                    line_number,
                    mat_id,
                    qty,
                    prod_uoms[p_idx],
                    prod_currencies[p_idx],
                    unit_cost,
                    eff_list_price,
                    discount_amount,
                    net_sale_amount,
                    cogs,
                    cts,
                    is_contracted,
                )
            )

        total_orders += 1
        if len(orders_batch) >= batch_size:
            conn.executemany(_INSERT_ORDER_SQL, orders_batch)
            conn.executemany(_INSERT_LINE_SQL, lines_batch)
            orders_batch.clear()
            lines_batch.clear()

    if orders_batch:
        conn.executemany(_INSERT_ORDER_SQL, orders_batch)
        conn.executemany(_INSERT_LINE_SQL, lines_batch)
        orders_batch.clear()
        lines_batch.clear()

    return total_orders, line_id
