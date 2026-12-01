"""Deterministic generator for PricingLab orders and order_lines tables."""

from __future__ import annotations

import datetime
import hashlib
import random

_START_DATE = datetime.date(2024, 1, 1)
_END_DATE = datetime.date(2026, 12, 31)
_LEAP_DAY = "2024-02-29"
_ALL_DATES: tuple[str, ...] = tuple(
    (_START_DATE + datetime.timedelta(days=offset)).isoformat()
    for offset in range((_END_DATE - _START_DATE).days + 1)
)


def make_rng(seed: int, namespace: str) -> random.Random:
    """Derive an isolated deterministic RNG for a generator module."""
    digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _assign_order_customers(
    rng: random.Random,
    customer_ids: list[str],
    order_count: int,
) -> list[str]:
    """Assign customer IDs to orders with skewed distribution and zero-order tail."""
    n_customers = len(customer_ids)
    top_count = max(1, n_customers // 100)

    if n_customers > top_count:
        zero_count = max((n_customers * 6) // 100, (n_customers + 19) // 20)
        zero_count = min(zero_count, n_customers - top_count)
    else:
        zero_count = 0
    active_end = n_customers - zero_count

    top_orders = (order_count * 30) // 100
    if top_orders == 0 and order_count > 0:
        top_orders = 1

    assigned: list[str] = []
    if top_count == 1:
        assigned.extend([customer_ids[0]] * top_orders)
    else:
        scaled_busiest = max(1, (order_count * 600 + 249_999) // 250_000)
        busiest_orders = min(
            top_orders,
            max(scaled_busiest, (top_orders * 2) // top_count),
        )
        assigned.extend([customer_ids[0]] * busiest_orders)
        remaining_top = top_orders - busiest_orders
        randrange = rng.randrange
        for _ in range(remaining_top):
            assigned.append(customer_ids[randrange(1, top_count)])

    remaining_orders = order_count - top_orders
    randrange = rng.randrange
    if active_end > top_count:
        for _ in range(remaining_orders):
            assigned.append(customer_ids[randrange(top_count, active_end)])
    else:
        for _ in range(remaining_orders):
            assigned.append(customer_ids[randrange(0, top_count)])

    rng.shuffle(assigned)
    return assigned


_MONTHLY_SEASONALITY: dict[int, int] = {
    1: 88,   # Post-holiday lull
    2: 92,
    3: 115,  # Q1 close
    4: 95,
    5: 98,
    6: 118,  # Q2 close
    7: 90,   # Summer dip
    8: 92,
    9: 116,  # Q3 close
    10: 105,
    11: 115,
    12: 145, # Q4 budget flush
}


def _build_seasonal_cum_weights() -> tuple[int, ...]:
    """Build deterministic integer cumulative weights with trend + B2B seasonality."""
    cum: list[int] = []
    running = 0
    for iso in _ALL_DATES:
        d = datetime.date.fromisoformat(iso)
        month_index = (d.year - 2024) * 12 + (d.month - 1)  # 0..35
        trend = 100 + month_index * 2  # ~+24% YoY steady growth
        seasonal = _MONTHLY_SEASONALITY[d.month]
        dow_mult = 10 if d.weekday() < 5 else 3  # B2B weekday vs weekend
        running += trend * seasonal * dow_mult
        cum.append(running)
    return tuple(cum)


_SEASONAL_CUM_WEIGHTS: tuple[int, ...] = _build_seasonal_cum_weights()


def _assign_order_dates(
    rng: random.Random,
    order_count: int,
    signal: str = "uniform",
) -> list[str]:
    """Assign ISO 8601 order dates in 2024-01-01..2026-12-31 with guaranteed leap-day orders."""
    all_dates = _ALL_DATES

    if signal == "uniform":
        n_dates = len(all_dates)
        randrange = rng.randrange
        dates = [all_dates[randrange(n_dates)] for _ in range(order_count)]
    elif signal == "seasonal":
        dates = rng.choices(
            all_dates,
            cum_weights=_SEASONAL_CUM_WEIGHTS,
            k=order_count,
        )
    else:
        raise ValueError(f"Unsupported signal mode: {signal!r}")

    leap_target = min(order_count, max(1, (order_count * 50 + 249_999) // 250_000))
    leap_count = dates.count(_LEAP_DAY)
    if leap_count < leap_target:
        needed = leap_target - leap_count
        for idx in range(order_count):
            if dates[idx] != _LEAP_DAY:
                dates[idx] = _LEAP_DAY
                needed -= 1
                if needed == 0:
                    break

    return dates


def _generate_line_counts(rng: random.Random, order_count: int) -> list[int]:
    """Generate 1..7 lines per order while keeping total lines within 0.5% of 4 * order_count."""
    randint = rng.randint
    counts = [randint(1, 7) for _ in range(order_count)]
    total = sum(counts)
    target = 4 * order_count
    tolerance = max(1, target // 200)

    if total > target + tolerance:
        excess = total - (target + tolerance)
        for idx in range(order_count):
            if excess == 0:
                break
            if counts[idx] > 1:
                delta = min(counts[idx] - 1, excess)
                counts[idx] -= delta
                excess -= delta
    elif total < target - tolerance:
        deficit = (target - tolerance) - total
        for idx in range(order_count):
            if deficit == 0:
                break
            if counts[idx] < 7:
                delta = min(7 - counts[idx], deficit)
                counts[idx] += delta
                deficit -= delta

    return counts


def generate_orders_and_lines(
    seed: int,
    customer_ids: list[str],
    products: list[tuple[str, str, str, int]],
    discount_tiers: list[tuple[int, str, int, int]],
    order_count: int = 250_000,
    signal: str = "uniform",
) -> tuple[
    list[tuple[str, str, str]],
    list[tuple[int, str, int, str, int]],
]:
    """Return (orders, order_lines):
    - orders: (order_id, customer_id, order_date)
    - order_lines: (line_id, order_id, line_number, sku, quantity)
    """
    if order_count < 0:
        raise ValueError("order_count must be non-negative")
    if order_count == 0:
        return [], []
    if not customer_ids:
        raise ValueError("customer_ids must not be empty")
    if not products:
        raise ValueError("products must not be empty")

    rng = make_rng(seed, "orders")

    order_customers = _assign_order_customers(rng, customer_ids, order_count)
    order_dates = _assign_order_dates(rng, order_count, signal=signal)
    line_counts = _generate_line_counts(rng, order_count)

    orders: list[tuple[str, str, str]] = [
        (f"O-{idx:07d}", order_customers[idx - 1], order_dates[idx - 1])
        for idx in range(1, order_count + 1)
    ]

    tiers_by_category: dict[str, list[int]] = {}
    for _, category, min_quantity, _ in discount_tiers:
        tiers_by_category.setdefault(category, []).append(min_quantity)
    sorted_tiers_by_category: dict[str, tuple[int, ...]] = {
        cat: tuple(sorted(min_qtys)) for cat, min_qtys in tiers_by_category.items()
    }

    product_skus: list[str] = [p[0] for p in products]
    product_tiers: list[tuple[int, ...]] = [
        sorted_tiers_by_category.get(p[2], ()) for p in products
    ]
    n_products = len(products)

    randrange = rng.randrange
    randint = rng.randint
    order_lines: list[tuple[int, str, int, str, int]] = []
    append_line = order_lines.append
    line_id = 0

    for order_idx in range(order_count):
        order_id = orders[order_idx][0]
        k = line_counts[order_idx]
        for line_num in range(1, k + 1):
            p_idx = randrange(n_products)
            tiers = product_tiers[p_idx]
            roll = randrange(100)
            if roll < 9 and tiers:
                # 3% each for min_quantity - 1, min_quantity, min_quantity + 1
                min_qty = tiers[randrange(len(tiers))]
                offset = (roll % 3) - 1
                qty = min_qty + offset
                if qty < 1:
                    qty = 1
            elif roll < 73:
                qty = randint(1, 20)
            elif roll < 93:
                qty = randint(21, 100)
            else:
                qty = randint(101, 500)

            line_id += 1
            append_line((line_id, order_id, line_num, product_skus[p_idx], qty))

    return orders, order_lines
