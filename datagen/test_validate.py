"""Unit tests for datagen/validate.py."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sqlite3

import pytest

from datagen.validate import (
    CATEGORIES,
    compute_checksum,
    main,
    validate_database,
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
TEST_SCALE = 0.004


def _build_valid_db(db_path: Path, reverse_insert: bool = False) -> Path:
    """Create a small, contract-valid SQLite database at TEST_SCALE (0.004)."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    # 200 customers (50_000 * 0.004)
    customers: list[tuple[str, str, str, str, str | None]] = []
    for i in range(1, 201):
        cid = f"C-{i:06d}"
        if i == 1:
            name = "Société Générale Électrique"
        elif i == 2:
            name = "O'Connor Supply Co."
        elif i == 3:
            name = "東京テクノロジー株式会社"
        elif i == 4:
            name = "A" * 200
        else:
            name = f"Acme Corp {i}"

        if i <= 30:
            segment = "Enterprise"
        elif i <= 90:
            segment = "MidMarket"
        else:
            segment = "SMB"

        country = "US" if i % 2 == 0 else "DE"

        if 101 <= i <= 150:
            parent_id: str | None = f"C-{i - 100:06d}"  # level 2
        elif 151 <= i <= 180:
            parent_id = f"C-{i - 50:06d}"  # level 3
        else:
            parent_id = None  # level 1

        customers.append((cid, name, segment, country, parent_id))

    # 20 products (5_000 * 0.004) covering all 12 categories
    products: list[tuple[str, str, str, int]] = []
    for i in range(1, 21):
        sku = f"P-{i:05d}"
        category = CATEGORIES[(i - 1) % len(CATEGORIES)]
        if i == 1:
            price = 0
        elif i == 2:
            price = 10_000_000
        else:
            price = 1_500 * i
        products.append((sku, f"Product {i}", category, price))

    # 36 discount tiers: 3 per category across all 12 categories
    discount_tiers: list[tuple[int, str, int, int]] = []
    tier_id = 1
    for cat in CATEGORIES:
        for min_qty, disc_pct in ((10, 5), (50, 10), (100, 15)):
            discount_tiers.append((tier_id, cat, min_qty, disc_pct))
            tier_id += 1

    # 1,000 orders (250_000 * 0.004)
    # Top 1% = 2 customers -> 300 orders (30%): C-000001 gets 200 (> 2), C-000002 gets 100
    # Remaining 700 orders across C-000003..C-000180; C-000181..C-000200 have 0 orders.
    orders: list[tuple[str, str, str]] = []
    for i in range(1, 1001):
        oid = f"O-{i:07d}"
        if i <= 200:
            cid = "C-000001"
        elif i <= 300:
            cid = "C-000002"
        else:
            cid = f"C-{3 + ((i - 301) % 178):06d}"

        if i <= 10:
            order_date = "2024-02-29"
        elif i % 3 == 0:
            order_date = "2024-06-15"
        elif i % 3 == 1:
            order_date = "2025-07-20"
        else:
            order_date = "2026-11-30"

        orders.append((oid, cid, order_date))

    # 4,000 order_lines (1_000_000 * 0.004): 4 contiguous lines per order
    order_lines: list[tuple[int, str, int, str, int]] = []
    line_id = 1
    quantities = (9, 10, 11, 25)
    for order_idx, (oid, _, _) in enumerate(orders):
        for line_num in range(1, 5):
            sku = f"P-{1 + ((order_idx + line_num) % 20):05d}"
            qty = quantities[line_num - 1]
            order_lines.append((line_id, oid, line_num, sku, qty))
            line_id += 1

    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
        if reverse_insert:
            # Disable FK checks only to insert in reversed row order for checksum invariance test
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.executemany(
                "INSERT INTO customers VALUES (?, ?, ?, ?, ?)", reversed(customers)
            )
            conn.executemany(
                "INSERT INTO products VALUES (?, ?, ?, ?)", reversed(products)
            )
            conn.executemany(
                "INSERT INTO discount_tiers VALUES (?, ?, ?, ?)",
                reversed(discount_tiers),
            )
            conn.executemany(
                "INSERT INTO orders VALUES (?, ?, ?)", reversed(orders)
            )
            conn.executemany(
                "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?)", reversed(order_lines)
            )
        else:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers)
            conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)
            conn.executemany(
                "INSERT INTO discount_tiers VALUES (?, ?, ?, ?)", discount_tiers
            )
            conn.executemany("INSERT INTO orders VALUES (?, ?, ?)", orders)
            conn.executemany(
                "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?)", order_lines
            )
        conn.commit()

    return db_path


def _results_by_name(db_path: Path, scale: float = TEST_SCALE) -> dict[str, tuple[bool, str]]:
    return {name: (passed, detail) for name, passed, detail in validate_database(str(db_path), scale=scale)}


def test_valid_database_passes_all_checks(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "valid.db")
    results = validate_database(str(db_path), scale=TEST_SCALE)

    assert len(results) == 12
    failures = [(name, detail) for name, passed, detail in results if not passed]
    assert failures == []


def test_checksum_determinism_and_sensitivity(tmp_path: Path) -> None:
    db1 = _build_valid_db(tmp_path / "db1.db", reverse_insert=False)
    db2 = _build_valid_db(tmp_path / "db2.db", reverse_insert=True)

    c1 = compute_checksum(str(db1))
    c2 = compute_checksum(str(db2))
    assert len(c1) == 64
    assert c1 == c2

    # Mutate a single row and confirm checksum changes
    with sqlite3.connect(db2) as conn:
        conn.execute("UPDATE customers SET name = 'Modified Name' WHERE customer_id = 'C-000010'")
        conn.commit()
    assert compute_checksum(str(db2)) != c1


def test_checksum_matches_contract_spec(tmp_path: Path) -> None:
    db_path = tmp_path / "tiny.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO customers VALUES ('C-000001', 'Alpha', 'SMB', 'US', NULL)"
        )
        conn.execute(
            "INSERT INTO products VALUES ('P-00001', 'Widget', 'Hardware', 500)"
        )
        conn.execute(
            "INSERT INTO discount_tiers VALUES (1, 'Hardware', 10, 5)"
        )
        conn.execute(
            "INSERT INTO orders VALUES ('O-0000001', 'C-000001', '2024-02-29')"
        )
        conn.execute(
            "INSERT INTO order_lines VALUES (1, 'O-0000001', 1, 'P-00001', 10)"
        )
        conn.commit()

    expected_payload = (
        "TABLE:customers\n"
        "C-000001\tAlpha\tSMB\tUS\t\n"
        "TABLE:products\n"
        "P-00001\tWidget\tHardware\t500\n"
        "TABLE:discount_tiers\n"
        "1\tHardware\t10\t5\n"
        "TABLE:orders\n"
        "O-0000001\tC-000001\t2024-02-29\n"
        "TABLE:order_lines\n"
        "1\tO-0000001\t1\tP-00001\t10\n"
    )
    expected_hex = hashlib.sha256(expected_payload.encode("utf-8")).hexdigest()
    assert compute_checksum(str(db_path)) == expected_hex


def test_cli_pass_fail_and_missing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_path = _build_valid_db(tmp_path / "cli.db")
    rc = main(["--db", str(db_path), "--scale", str(TEST_SCALE)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "[PASS] row_counts:" in captured.out
    assert f"CHECKSUM: {compute_checksum(str(db_path))}" in captured.out

    # Break leap day and confirm CLI returns 1
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE orders SET order_date = '2024-03-01' WHERE order_date = '2024-02-29'")
        conn.commit()
    rc_fail = main(["--db", str(db_path), "--scale", str(TEST_SCALE)])
    captured_fail = capsys.readouterr()
    assert rc_fail == 1
    assert "[FAIL] date_bounds_and_leap_day:" in captured_fail.out

    # Missing file returns 1
    rc_missing = main(["--db", str(tmp_path / "does_not_exist.db")])
    assert rc_missing == 1


def test_row_counts_failure(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_counts.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM order_lines WHERE line_id > 3500")
        conn.commit()

    results = _results_by_name(db_path)
    assert results["row_counts"][0] is False
    assert "order_lines=3500" in results["row_counts"][1]


def test_discount_tier_category_count_failure(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_tier_count.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM discount_tiers WHERE category = 'Hardware' AND min_quantity > 10")
        conn.commit()

    results = _results_by_name(db_path)
    assert results["row_counts"][0] is False
    assert "Hardware=1" in results["row_counts"][1]


def test_foreign_key_violation_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_fk.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            "UPDATE orders SET customer_id = 'C-999999' WHERE order_id = 'O-0000001'"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["foreign_keys"][0] is False
    assert "violation" in results["foreign_keys"][1]


def test_id_contiguity_gap_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_ids.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            "UPDATE customers SET customer_id = 'C-000999' WHERE customer_id = 'C-000200'"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["id_formats_and_contiguity"][0] is False
    assert "customers.customer_id" in results["id_formats_and_contiguity"][1]


def test_non_contiguous_line_numbers_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_lines.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE order_lines SET line_number = 7 WHERE order_id = 'O-0000001' AND line_number = 2"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["line_numbers"][0] is False
    assert "O-0000001" in results["line_numbers"][1]


def test_hierarchy_cycle_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "cycle.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE customers SET parent_customer_id = 'C-000002' WHERE customer_id = 'C-000001'"
        )
        conn.execute(
            "UPDATE customers SET parent_customer_id = 'C-000001' WHERE customer_id = 'C-000002'"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["customer_hierarchy"][0] is False
    assert "cycle" in results["customer_hierarchy"][1]


def test_hierarchy_depth_exceeds_3_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "deep.db")
    with sqlite3.connect(db_path) as conn:
        # C-000151 is already level 3; making C-000199 its child creates level 4
        conn.execute(
            "UPDATE customers SET parent_customer_id = 'C-000151' WHERE customer_id = 'C-000199'"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["customer_hierarchy"][0] is False
    assert "max_depth=4" in results["customer_hierarchy"][1]


def test_non_monotonic_discount_tiers_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_tiers.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE discount_tiers SET discount_percent = 3 WHERE category = 'Cloud' AND min_quantity = 50"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["discount_tier_monotonicity"][0] is False
    assert "Cloud" in results["discount_tier_monotonicity"][1]


def test_order_distribution_failure_when_uniform(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "uniform_orders.db")
    with sqlite3.connect(db_path) as conn:
        # Spread 1,000 orders evenly across all 200 customers (5 each)
        rows = conn.execute("SELECT order_id FROM orders ORDER BY order_id").fetchall()
        updates = [
            (f"C-{1 + (idx % 200):06d}", oid) for idx, (oid,) in enumerate(rows)
        ]
        conn.executemany("UPDATE orders SET customer_id = ? WHERE order_id = ?", updates)
        conn.commit()

    results = _results_by_name(db_path)
    assert results["order_distribution"][0] is False
    assert "top 1% share" in results["order_distribution"][1]
    assert "zero-order" in results["order_distribution"][1]


def test_missing_leap_day_and_out_of_range_date_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_dates.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE orders SET order_date = '2023-12-31' WHERE order_date = '2024-02-29'"
        )
        conn.commit()

    results = _results_by_name(db_path)
    assert results["date_bounds_and_leap_day"][0] is False
    assert "2023-12-31" in results["date_bounds_and_leap_day"][1]
    assert "2024-02-29" in results["date_bounds_and_leap_day"][1]


def test_missing_price_edge_cases_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_prices.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE products SET list_price_cents = 500 WHERE list_price_cents = 0")
        conn.commit()

    results = _results_by_name(db_path)
    assert results["product_price_edge_cases"][0] is False
    assert "free" in results["product_price_edge_cases"][1]


def test_missing_customer_name_edge_cases_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_names.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE customers SET name = 'Plain Name' WHERE customer_id = 'C-000004'")
        conn.commit()

    results = _results_by_name(db_path)
    assert results["customer_name_edge_cases"][0] is False
    assert "200-char" in results["customer_name_edge_cases"][1]


def test_missing_tier_boundary_quantities_detected(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "bad_boundaries.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE order_lines SET quantity = 25 WHERE quantity = 9")
        conn.commit()

    results = _results_by_name(db_path)
    assert results["tier_boundary_quantities"][0] is False
    assert "min_quantity - 1" in results["tier_boundary_quantities"][1]
