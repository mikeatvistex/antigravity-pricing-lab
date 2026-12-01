# Price Optimization Synthetic Data Contract (`datagen/CONTRACT.md`)

This contract is the single interface specification for all Lab 1 generator and
validator modules under `datagen/`. Every module must conform to `db/schema.sql`
and this document.

---

## 1. Global Rules & Determinism

- **Schema authority:** `db/schema.sql` is the single source of truth. Never alter table or column definitions.
- **Standard library only:** All generator modules (`masters.py`, `sales.py`, `derived.py`, `__main__.py`, `validate.py`) must use **only the Python 3.12+ standard library** (`sqlite3`, `random`, `hashlib`, `math`, `datetime`, `argparse`, `pathlib`). Do **not** use `Faker` or third-party data libraries. (`pytest` is used only in `test_validate.py`.)
- **Whole-cent money:** All monetary columns are `INTEGER` cents. Never use floating-point `ROUND()` for money.
- **Deterministic ordering:** Never iterate over Python `set`s without sorting first. Never use Python's salted built-in `hash()`.
- **Per-module SHA-256 RNG derivation:** Given `--seed` (int, default `20261129`), every module derives its isolated `random.Random` instance using:

  ```python
  import hashlib
  import random

  def make_rng(seed: int, namespace: str) -> random.Random:
      digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
      return random.Random(int.from_bytes(digest[:8], "big"))
  ```

  Namespaces: `"products"`, `"customers"`, `"sales"`, `"derived"`.

- **Batched streaming & single transaction:** `__main__.py` replaces any existing output DB, applies `db/schema.sql`, enables `PRAGMA foreign_keys = ON;`, and loads all tables inside one transaction, streaming `orders` and `order_lines` in batches of `50_000` orders so 1M orders / ~4M lines loads cleanly in ~1 minute with low memory.

---

## 2. File Ownership

Each agent edits **only** its assigned files:

| Agent | Branch | Owned Files | Responsibility |
| --- | --- | --- | --- |
| A | `datagen-masters` | `datagen/masters.py` | 5,000 products, 50,000 customers (combinatorial names), and prioritized business constraint tables |
| B | `datagen-sales` | `datagen/sales.py` | Streaming batch generator for 1,000,000 orders and ~4,000,000 order lines with PED response, seasonality, and Year-2 inflation |
| C | `datagen-cli` | `datagen/derived.py`, `datagen/__main__.py`, `datagen/__init__.py` | Post-load derivation of 5-tier Revenue/Margin classifications and ±$2–$5 competitor prices, plus CLI entrypoint |
| D | `datagen-validate` | `datagen/validate.py`, `datagen/test_validate.py` | Database validator, deterministic checksum, and pytest unit tests |

---

## 3. Command-Line Interfaces

### Generator (`datagen/__main__.py`)
```text
python -m datagen --db data/price_opt.db --seed 20261129 [--scale 1.0]
```
- `--db`: Output SQLite path (default `data/price_opt.db`). Creates parent dirs; deletes existing `.db`/`.db-wal`/`.db-shm` before recreating cleanly.
- `--seed`: Master integer seed (default `20261129`).
- `--scale`: Scale factor `> 0` (default `1.0`). Scaling rules:
  - `product_count = max(50, round(5_000 * scale))`
  - `customer_count = max(20, round(50_000 * scale))`
  - `order_count = max(100, round(1_000_000 * scale))`
- Prints row counts and elapsed time; exits `0` on success.

### Validator (`datagen/validate.py`)
```text
python -m datagen.validate --db data/price_opt.db [--scale 1.0]
```
- Runs all contract checks, prints `[PASS]` / `[FAIL]` per check and `CHECKSUM: <64-hex>`, exits `0` if all pass else `1`.

---

## 4. Table Specifications (at `scale = 1.0`)

### 4.1 `products` (5,000 rows)
- `material_id`: `P-{i:05d}` (`P-00001` .. `P-05000`), 1-based contiguous.
- `name`: **100% unique** industrial SKU names generated from 4 stdlib word lists (`25` prefixes × `25` modifiers × `20` nouns × `8` series = `100,000` combinations) traversed with a seeded coprime stride (`gcd(stride, pool_size) == 1`). No `#` numeric fallbacks.
- `uom`: one of `'EA'`, `'CS'`, `'BX'`; `currency`: `'USD'`.
- `base_cost_cents`: integer `5000..10000` ($50.00–$100.00).
- `list_price_cents`: `20%–40%` above `base_cost_cents` (`(base_cost * (10000 + markup_bp) + 5000) // 10000`, `markup_bp` in `2000..4000`).
- `true_ped`: ground-truth Price Elasticity of Demand in `-0.45..-2.40` (2 decimal places).
- `revenue_class` & `margin_class`: initially `NULL` on insert, populated post-load by `datagen/derived.py` from 2-year net revenue and net margin % percentiles (`>=95th`, `>=85th`, `>=75th`, `>=50th`, `<50th`):
  - `revenue_class`: `'Very High'`, `'High'`, `'Average'`, `'Medium'`, `'Low'`
  - `margin_class`: `'Premium'`, `'Superior'`, `'Luxury'`, `'Standard'`, `'Value'`

### 4.2 `customers` (50,000 rows)
- `customer_id`: `C-{i:06d}` (`C-000001` .. `C-050000`), 1-based contiguous.
- `name`: **100% unique** B2B names generated from 4 stdlib word lists (`60` brand roots × `45` industry domains × `25` regions × `15` corporate suffixes = `1,012,500` combinations) traversed with a seeded coprime stride, with deterministic accented, apostrophe, and non-Latin international names mixed in. No `#` numeric fallbacks.
- `discount_percent`: `5.0..8.0` in `0.1` increments.
- `sensitivity_class`: evenly distributed across all 5 PED sensitivity tiers:
  - `'Loyal Customer'` (`0.40x`), `'Friendly Customer'` (`0.70x`), `'Stable Customer'` (`1.00x`), `'Watchful Customer'` (`1.35x`), `'Fast Reactive Customer'` (`1.75x`).

### 4.3 `competitor_prices` (5,000 rows — derived post-load)
- One row per product (`material_id`), `competitor_name = 'Primary Competitor'`.
- `last_net_price_cents`: unit net price (`net_sale_amount_cents // qty`) from the product's latest order line (`ORDER BY order_date DESC, line_id DESC`).
- `competitor_price_cents`: `last_net_price_cents ± delta` where `delta` is uniformly in `200..500` cents ($2.00–$5.00), clamped `>= 100`.

### 4.4 Business Constraint Tables
- `margin_constraints` (5 rows): `Premium: 25.0`, `Superior: 20.0`, `Luxury: 15.0`, `Standard: 10.0`, `Value: 8.0`.
- `revenue_constraints` (5 rows): `5.0` for all 5 revenue classes.
- `competitor_constraints` (25 rows): delta by `margin_class` across all 5 `revenue_class` values (`Premium: -1.0`, `Superior: -2.0`, `Luxury: -3.0`, `Standard: +4.0`, `Value: +5.0`).
- `constraint_priorities` (3 rows): `Competitor Constraint: 1`, `Margin Constraints: 2`, `Revenue Constraints: 3`.

### 4.5 `orders` (1,000,000 rows) & `order_lines` (~4,000,000 rows)
- `orders.order_id`: `O-{i:07d}` (`O-0000001` .. `O-1000000`), 1-based contiguous.
- `orders.order_date`: ISO `YYYY-MM-DD` across 2 years (`2025-01-01 .. 2026-12-31`), weighted by organic YoY growth (`trend = 100 + month_idx`), B2B monthly seasonality (quarter-end & Q4 spikes), and weekday (`10`) vs. weekend (`3`).
- `order_lines`: 1-based contiguous `line_id`, 1-based contiguous `line_number` per order (`1..7`, avg `4.0` lines/order; total within `max(500, 1%)` of `4 * order_count`).
- **Signals & exact line accounting:**
  - Year 2 (`2026`) applies per-product unit cost inflation (`+3%..+6%`) and list price adjustment (`+2%..+5%`).
  - Transaction list prices draw from discrete shocks (`0.85x..1.15x`), clamped `>= unit_cost_cents`.
  - `qty = max(1, round(base_qty * (shock_ratio ** (true_ped * cust_ped_mult)) * noise))` (`noise` in `0.88..1.12`).
  - `gross = eff_list_price * qty`
  - `discount_amount_cents = (gross * disc_bp + 5000) // 10000`
  - `net_sale_amount_cents = gross - discount_amount_cents`
  - `cogs_cents = unit_cost_cents * qty`
  - `cts_cents = (cogs_cents * 3 + 50) // 100 + 150` (3% of COGS + $1.50 per line).

---

## 5. Python Module Interfaces

### `datagen/masters.py` (Agent A)
```python
def make_rng(seed: int, namespace: str) -> random.Random: ...
SENSITIVITY_CLASSES: tuple[str, ...]
SENSITIVITY_PED_MULTIPLIER: dict[str, float]
MARGIN_CONSTRAINTS: tuple[tuple[str, float], ...]
REVENUE_CONSTRAINTS: tuple[tuple[str, float], ...]
COMPETITOR_CONSTRAINTS_BY_MARGIN: dict[str, float]
CONSTRAINT_PRIORITIES: tuple[tuple[str, int], ...]

def generate_products(seed: int, count: int = 5_000) -> list[tuple[str, str, str, str, int, int, float, None, None]]: ...
def generate_customers(seed: int, count: int = 50_000) -> list[tuple[str, str, float, str]]: ...
def generate_competitor_constraints() -> list[tuple[str, str, float]]: ...
```

### `datagen/sales.py` (Agent B)
```python
def stream_orders_and_lines(
    conn: sqlite3.Connection,
    seed: int,
    products: list[tuple[str, str, str, str, int, int, float, None, None]],
    customers: list[tuple[str, str, float, str]],
    order_count: int = 1_000_000,
    batch_size: int = 50_000,
) -> tuple[int, int]:
    """Stream-insert orders and order_lines in batches; return (total_orders, total_lines)."""
```

### `datagen/derived.py` (Agent C)
```python
def derive_classifications_and_competitors(conn: sqlite3.Connection, seed: int) -> None:
    """Populate products.revenue_class, products.margin_class, and competitor_prices from sales."""
```

### `datagen/validate.py` (Agent D)
```python
def compute_checksum(db_path: str) -> str: ...
def validate_database(db_path: str, scale: float = 1.0) -> list[tuple[str, bool, str]]: ...
```

---

## 6. Canonical Checksum Definition

`compute_checksum(db_path)` computes a fast, OS-independent SHA-256 hex digest:
1. Hash every row of `products` (`ORDER BY material_id`), `customers` (`ORDER BY customer_id`), and `competitor_prices` (`ORDER BY material_id`) as tab-joined UTF-8 lines.
2. Hash per-product sales aggregates from `order_lines JOIN orders` (`GROUP BY material_id, substr(order_date, 1, 4) ORDER BY material_id, yr`: `COUNT(*), SUM(qty), SUM(net_sale_amount_cents), SUM(cogs_cents), SUM(cts_cents)`) and total `orders` count + `MIN/MAX(order_date)`.

---

## 7. Required Validator Checks (`datagen/validate.py`)

1. **Row counts:** `products`, `customers`, `competitor_prices`, `orders` exact; `order_lines` within `max(500, 1%)` of `4 * target_orders`.
2. **Foreign keys:** `PRAGMA foreign_key_check` returns 0 violations.
3. **Product cost & list bounds:** `base_cost_cents` in `5000..10000`, `list_price_cents` within `+20%..+40%` of base cost.
4. **Customer discounts & sensitivity:** `discount_percent` in `5.0..8.0`, all 5 sensitivity classes present.
5. **Unique combinatorial names:** `COUNT(DISTINCT name) == COUNT(*)` for both `products` and `customers`, with no `#` numeric fallback suffixes.
6. **Derived classifications:** 0 `NULL`s, all 5 `revenue_class` and all 5 `margin_class` tiers represented.
7. **Competitor price bounds:** `ABS(competitor_price_cents - last_net_price_cents)` in `200..500`.
8. **Two-year coverage:** All `order_date` in `2025-01-01..2026-12-31`, both 2025 and 2026 populated.
9. **Line accounting identity:** `net_sale_amount_cents == list_price_cents * qty - discount_amount_cents` and `cogs_cents == unit_cost_cents * qty` on every row.
10. **Deterministic checksum:** Output `CHECKSUM: <64-hex>`.
