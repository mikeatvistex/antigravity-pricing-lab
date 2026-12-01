# PricingLab Synthetic Data Contract (`datagen/CONTRACT.md`)

This contract is the single interface specification for all Lab 2 generator and validator modules under `datagen/`. Every module must conform to `db/schema.sql` and this document.

---

## 1. Global Rules & Determinism

- **Schema authority:** `db/schema.sql` is the single source of truth. Never alter table or column definitions.
- **Standard library only:** All generator modules (`customers.py`, `products.py`, `orders.py`, `__main__.py`) must use **only the Python 3.12+ standard library** (`sqlite3`, `random`, `hashlib`, `datetime`, `argparse`, `pathlib`, `typing`). Do **not** use `Faker` or other third-party data libraries, so output is identical across machines regardless of package versions. (`pytest` is allowed only in `test_validate.py`.)
- **No floating-point money:** All prices are whole cents (`int`). Avoid floating-point arithmetic in deterministic selection where rounding could vary; prefer integer arithmetic and `random.Random` integer methods (`randint`, `randrange`, `choice`, `choices` with integer weights).
- **Deterministic ordering:** Never iterate over Python `set`s without sorting first. Never use Python's built-in `hash()` (it is randomized per process).
- **Per-module RNG derivation:** Given the integer CLI `--seed` (default `20261129`), each module derives its own isolated `random.Random` instance using SHA-256:

  ```python
  import hashlib
  import random

  def make_rng(seed: int, namespace: str) -> random.Random:
      digest = hashlib.sha256(f"{seed}:{namespace}".encode("utf-8")).digest()
      return random.Random(int.from_bytes(digest[:8], "big"))
  ```

  Module namespaces:
  - `"customers"` in `datagen/customers.py`
  - `"products"` in `datagen/products.py`
  - `"orders"` in `datagen/orders.py`

- **Single transaction & bulk insert:** `__main__.py` applies `db/schema.sql`, enables `PRAGMA foreign_keys = ON;`, and inserts all rows using `cursor.executemany(...)` inside a **single transaction**. Full-scale generation should complete in a few seconds.

---

## 2. File Ownership

Each agent edits **only** its assigned files:

| Agent | Branch | Owned Files | Responsibility |
| --- | --- | --- | --- |
| A | `datagen-customers` | `datagen/customers.py` | Generate `customers` rows with valid 1–3 level hierarchies and name edge cases |
| B | `datagen-products` | `datagen/products.py` | Generate `products` and `discount_tiers` rows across 12 categories with price edge cases |
| C | `datagen-orders` | `datagen/orders.py`, `datagen/__main__.py`, `datagen/__init__.py` | Generate `orders` and `order_lines` with skew & boundary edge cases; CLI orchestration & SQLite loading |
| D | `datagen-validate` | `datagen/validate.py`, `datagen/test_validate.py` | Validate any generated SQLite DB against this contract, compute deterministic checksum, and unit-test the validator |

---

## 3. Command-Line Interface

### Generator (`datagen/__main__.py`)

```text
python -m datagen --db data/pricinglab.db --seed 20261129 [--scale 1.0]
```

- `--db` (required or default `data/pricinglab.db`): Output SQLite file path. Parent directories are created automatically. If the file already exists, it is replaced cleanly (deleted and recreated from `db/schema.sql`) so re-runs are idempotent.
- `--seed` (int, default `20261129`): Master seed.
- `--scale` (float, default `1.0`): Optional scale factor for fast local tests (e.g. `--scale 0.01`). At `--scale 1.0`, full targets apply.
- Exit code `0` on success; prints row counts and elapsed time.

### Validator (`datagen/validate.py`)

```text
python -m datagen.validate --db data/pricinglab.db [--scale 1.0]
```

- Runs all contract checks against `--db`, prints a pass/fail summary per check, and prints the canonical SHA-256 database checksum (`CHECKSUM: <64-hex-chars>`).
- Exit code `0` if all checks pass; non-zero (`1`) if any check fails.

---

## 4. Table Specifications & Target Counts (at `scale = 1.0`)

All IDs are **1-based, contiguous, with no gaps**.

### 4.1 `customers` (50,000 rows)
- **`customer_id`**: `C-{i:06d}` for `i` in `1..50000` (`C-000001` .. `C-050000`).
- **`name`**: Non-empty UTF-8 string.
- **`segment`**: One of `'Enterprise'`, `'MidMarket'`, `'SMB'` (roughly 15% Enterprise, 30% MidMarket, 55% SMB).
- **`country_code`**: 2-letter uppercase ISO 3166-1 alpha-2 code (e.g., `US`, `DE`, `GB`, `CA`, `FR`, `JP`, `BR`, `AU`, `NL`, `SE`, `MX`, `IN`).
- **`parent_customer_id`**: `None` (root) or an earlier `customer_id` (`parent_index < child_index`, which guarantees both valid FK insertion order and **no cycles**).
  - Hierarchy depth: **1 to 3 levels** (root = level 1, child = level 2, grandchild = level 3; no level 4).
  - Include at least 1,000 level-2 customers and at least 500 level-3 customers.
- **Required edge cases in `customers`:**
  - Names with accents (e.g., `Société Générale Électrique`, `Müller & Söhne GmbH`, `José García Logística`)
  - Names with apostrophes (e.g., `O'Connor Supply Co.`, `D'Angelo Industrial`)
  - Names with non-Latin scripts (e.g., Japanese `東京テクノロジー株式会社`, Arabic `شركة النور للتجارة`, Greek `Αθηνά Τεχνολογίες`, Cyrillic `СеверТех Групп`)
  - At least 5 names of **exactly 200 characters** (`len(name) == 200`).

### 4.2 `products` (5,000 rows) & `discount_tiers` (2–4 per category)
- **Categories (12 fixed):**
  `Hardware`, `Software`, `Services`, `Supplies`, `Networking`, `Storage`, `Security`, `Cloud`, `Peripherals`, `Accessories`, `Training`, `Support`
- **`products.sku`**: `P-{i:05d}` for `i` in `1..5000` (`P-00001` .. `P-05000`).
- **`products.name`**: Non-empty product name.
- **`products.category`**: One of the 12 fixed categories (all 12 categories must have products).
- **`products.list_price_cents`**: Integer `>= 0`.
  - **Required edge cases:**
    - At least **5 free items** with `list_price_cents == 0`.
    - At least **5 very expensive items** with `list_price_cents >= 10_000_000` (\$100,000.00+).
- **`discount_tiers`**:
  - `tier_id`: 1-based contiguous integer (`1, 2, ...`).
  - **2 to 4 tiers per category** across all 12 categories.
  - Within each category, `min_quantity` (`> 0`) and `discount_percent` (`1..50`, within `0..100`) must be **strictly increasing**.
  - Every category's lowest `min_quantity` should be `>= 2` so `min_quantity - 1` is always a valid positive quantity (`>= 1`).

### 4.3 `orders` (250,000 rows) & `order_lines` (~1,000,000 rows)
- **`orders.order_id`**: `O-{i:07d}` for `i` in `1..250000` (`O-0000001` .. `O-0250000`).
- **`orders.customer_id`**: Valid `customer_id` from `customers`.
- **`orders.order_date`**: ISO 8601 `YYYY-MM-DD` between `2024-01-01` and `2026-12-31` inclusive.
- **Distribution & skew:**
  - **Top 1% of customers** (first 500 customers, `C-000001` .. `C-000500`) place **~30% of all orders** (~75,000 orders, within 28%–32%).
  - **Busiest customer (`C-000001`)** has **more than 500 orders** (target ~600 orders).
  - **Zero-order customers:** At least **5% of customers** (e.g., last 2,500+ customers) have **0 orders**.
  - **Leap-day edge case:** At least **50 orders** dated exactly `2024-02-29`.
- **`order_lines`**:
  - `line_id`: 1-based contiguous integer (`1, 2, ...`).
  - `order_id`: Valid `order_id` from `orders`.
  - `line_number`: 1-based contiguous integer per order (`1, 2, ..., k`).
  - `sku`: Valid `sku` from `products`.
  - `quantity`: Integer `>= 1`.
  - **Target row count:** ~1,000,000 lines (average 4 lines per order, e.g. uniform integer `1..7` lines per order; must be within **1%** of `1,000,000`, i.e. `990,000 .. 1,010,000`).
  - **Tier-boundary edge cases:** Deliberately inject quantities equal to `min_quantity`, `min_quantity - 1`, and `min_quantity + 1` for the line product's category tiers. Include **at least 500 lines** at each of `min_quantity`, `min_quantity - 1`, and `min_quantity + 1` (covering multiple categories so Part E can sample 200+ boundary lines).

---

## 5. Python Module Interfaces

Each generator module exposes a pure function returning tuples ready for `sqlite3.Cursor.executemany(...)` in the exact column order of `db/schema.sql`:

### `datagen/customers.py` (Agent A)
```python
def generate_customers(
    seed: int,
    count: int = 50_000,
) -> list[tuple[str, str, str, str, str | None]]:
    """Return rows as (customer_id, name, segment, country_code, parent_customer_id)."""
```

### `datagen/products.py` (Agent B)
```python
def generate_products_and_tiers(
    seed: int,
    product_count: int = 5_000,
) -> tuple[
    list[tuple[str, str, str, int]],
    list[tuple[int, str, int, int]],
]:
    """Return (products, discount_tiers):
    - products: (sku, name, category, list_price_cents)
    - discount_tiers: (tier_id, category, min_quantity, discount_percent)
    """
```

### `datagen/orders.py` (Agent C)
```python
def generate_orders_and_lines(
    seed: int,
    customer_ids: list[str],
    products: list[tuple[str, str, str, int]],
    discount_tiers: list[tuple[int, str, int, int]],
    order_count: int = 250_000,
) -> tuple[
    list[tuple[str, str, str]],
    list[tuple[int, str, int, str, int]],
]:
    """Return (orders, order_lines):
    - orders: (order_id, customer_id, order_date)
    - order_lines: (line_id, order_id, line_number, sku, quantity)
    """
```

### `datagen/validate.py` (Agent D)
```python
def compute_checksum(db_path: str) -> str:
    """Return a 64-char lowercase hex SHA-256 over all table rows in canonical order."""

def validate_database(db_path: str, scale: float = 1.0) -> list[tuple[str, bool, str]]:
    """Return list of (check_name, passed, detail) results."""
```

---

## 6. Canonical Checksum Definition

Do **not** hash the raw `.db` file bytes (SQLite headers/page layout can vary by SQLite version). Instead, `compute_checksum(db_path)` must hash rows deterministically in UTF-8 using SHA-256:

1. Process tables in this fixed order:
   1. `customers` ordered by `customer_id`
   2. `products` ordered by `sku`
   3. `discount_tiers` ordered by `tier_id`
   4. `orders` ordered by `order_id`
   5. `order_lines` ordered by `line_id`
2. For each table, feed `f"TABLE:{table_name}\n".encode("utf-8")` into `hashlib.sha256()`.
3. For each row, convert each column value to `""` if `None` else `str(value)`, join with `"\t"`, append `"\n"`, and feed UTF-8 bytes into the hasher.
4. Return `hasher.hexdigest()`.

---

## 7. Required Validator Checks (`datagen/validate.py`)

`validate_database` must check at least:

1. **Row counts** within 1% of target (`customers`, `products`, `orders`, `order_lines`) and `2..4` `discount_tiers` per category across all 12 categories.
2. **Foreign keys:** `PRAGMA foreign_key_check` returns zero violations.
3. **ID formats & contiguity:** `C-\d{6}`, `P-\d{5}`, `O-\d{7}` with no gaps.
4. **Line numbers:** Contiguous `1..k` per `order_id` with no duplicates or gaps.
5. **Customer hierarchy:** No cycles, maximum depth `<= 3`, and both level-2 and level-3 hierarchies exist.
6. **Discount tier monotonicity:** Strictly increasing `min_quantity` and `discount_percent` within each category.
7. **Order distribution:** Top 1% of customers account for ~30% of orders (25%–35%), at least one customer has `> 500` orders, and some customers have `0` orders.
8. **Date bounds & leap day:** All `order_date` values in `2024-01-01..2026-12-31`, and at least one order on `2024-02-29`.
9. **Product price edge cases:** Free (`0` cents) and very expensive (`>= 10_000_000` cents) products exist.
10. **Customer name edge cases:** Accents, apostrophes, non-Latin characters, and `len(name) == 200` names exist.
11. **Tier-boundary quantities:** Lines exist at `min_quantity`, `min_quantity - 1`, and `min_quantity + 1` (with `>= 200` lines at exact `min_quantity`).
12. **Deterministic checksum:** Compute and output the canonical SHA-256 checksum.
