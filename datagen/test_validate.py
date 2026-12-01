"""Unit tests for datagen.validate."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

import pytest

from datagen.validate import (
    EXPECTED_MARGIN_CLASSES,
    EXPECTED_REVENUE_CLASSES,
    EXPECTED_SENSITIVITY_CLASSES,
    compute_checksum,
    main,
    validate_database,
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
TEST_SCALE = 0.0001  # 50 products, 20 customers, 100 orders, 400 order_lines


def _build_valid_db(db_path: Path) -> Path:
    """Create a minimal valid database conforming to db/schema.sql and CONTRACT.md."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    rev_classes = sorted(EXPECTED_REVENUE_CLASSES)
    margin_classes = sorted(EXPECTED_MARGIN_CLASSES)
    sens_classes = sorted(EXPECTED_SENSITIVITY_CLASSES)

    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.executescript(schema_sql)
        conn.execute("PRAGMA foreign_keys = ON;")

        products = []
        for i in range(1, 51):
            base_cost = 5000 + (i - 1) * 100  # 5000..9900
            markup_bp = 2000 + (i % 21) * 100  # 2000..4000 (+20%..+40%)
            list_price = (base_cost * (10000 + markup_bp) + 5000) // 10000
            products.append(
                (
                    f"P-{i:05d}",
                    f"Alpha Heavy Valve Series-{i:02d}",
                    ("EA", "CS", "BX")[i % 3],
                    "USD",
                    base_cost,
                    list_price,
                    round(-0.45 - (i % 20) * 0.1, 2),
                    rev_classes[(i - 1) % 5],
                    margin_classes[(i - 1) % 5],
                )
            )
        conn.executemany(
            """
            INSERT INTO products (
                material_id, name, uom, currency, base_cost_cents,
                list_price_cents, true_ped, revenue_class, margin_class
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            products,
        )

        customers = []
        for i in range(1, 21):
            customers.append(
                (
                    f"C-{i:06d}",
                    f"Nordic Supply Group Region-{i:02d} LLC",
                    round(5.0 + (i % 31) * 0.1, 1),
                    sens_classes[(i - 1) % 5],
                )
            )
        conn.executemany(
            """
            INSERT INTO customers (
                customer_id, name, discount_percent, sensitivity_class
            ) VALUES (?, ?, ?, ?)
            """,
            customers,
        )

        contracts = [
            (1, "C-000001", "P-00001", 5600, "2025-01-01", "2025-12-31"),
            (2, "C-000011", "P-00005", 6000, "2026-01-01", "2026-12-31"),
        ]
        conn.executemany(
            """
            INSERT INTO customer_contracts (
                contract_id, customer_id, material_id,
                contract_price_cents, start_date, end_date
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            contracts,
        )
        contract_lookup: dict[tuple[str, str], tuple[str, str, int]] = {
            (c_id, m_id): (s_date, e_date, c_price)
            for _cid, c_id, m_id, c_price, s_date, e_date in contracts
        }

        orders = []
        order_lines = []
        line_id = 1
        last_net_unit_by_prod: dict[str, int] = {}

        for i in range(1, 101):
            order_id = f"O-{i:07d}"
            year = 2025 if i <= 50 else 2026
            month = ((i - 1) % 12) + 1
            day = ((i - 1) % 28) + 1
            order_date = f"{year}-{month:02d}-{day:02d}"
            cust_idx = (i - 1) % 20
            customer_id = customers[cust_idx][0]
            disc_bp = round(customers[cust_idx][2] * 100)
            orders.append((order_id, order_date, customer_id))

            for line_num in range(1, 5):
                prod_idx = (i * 4 + line_num - 5) % 50
                mat_id, _, uom, currency, base_cost, list_price, _, _, _ = products[prod_idx]
                qty = (line_num % 3) + 1
                contract = contract_lookup.get((customer_id, mat_id))
                if contract is not None and contract[0] <= order_date <= contract[1]:
                    eff_list = contract[2]
                    discount_cents = 0
                    net_sale_cents = eff_list * qty
                    is_contracted = 1
                else:
                    eff_list = list_price
                    gross = eff_list * qty
                    discount_cents = (gross * disc_bp + 5000) // 10000
                    net_sale_cents = gross - discount_cents
                    is_contracted = 0
                cogs_cents = base_cost * qty
                cts_cents = (cogs_cents * 3 + 50) // 100 + 150
                order_lines.append(
                    (
                        line_id,
                        order_id,
                        line_num,
                        mat_id,
                        qty,
                        uom,
                        currency,
                        base_cost,
                        eff_list,
                        discount_cents,
                        net_sale_cents,
                        cogs_cents,
                        cts_cents,
                        is_contracted,
                    )
                )
                last_net_unit_by_prod[mat_id] = net_sale_cents // qty
                line_id += 1

        conn.executemany(
            "INSERT INTO orders (order_id, order_date, customer_id) VALUES (?, ?, ?)",
            orders,
        )
        conn.executemany(
            """
            INSERT INTO order_lines (
                line_id, order_id, line_number, material_id, qty, uom, currency,
                unit_cost_cents, list_price_cents, discount_amount_cents,
                net_sale_amount_cents, cogs_cents, cts_cents, is_contracted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            order_lines,
        )

        competitor_rows = []
        for idx, prod in enumerate(products):
            mat_id = prod[0]
            last_net = last_net_unit_by_prod[mat_id]
            delta = 200 + (idx % 301)  # 200..500
            comp_price = last_net + delta if idx % 2 == 0 else last_net - delta
            competitor_rows.append((mat_id, "Primary Competitor", last_net, comp_price))

        conn.executemany(
            """
            INSERT INTO competitor_prices (
                material_id, competitor_name, last_net_price_cents, competitor_price_cents
            ) VALUES (?, ?, ?, ?)
            """,
            competitor_rows,
        )
        conn.commit()

    return db_path


def _check_map(db_path: Path, scale: float = TEST_SCALE) -> dict[str, tuple[bool, str]]:
    results = validate_database(str(db_path), scale=scale)
    return {name: (passed, detail) for name, passed, detail in results}


def test_valid_database_passes_all_checks(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "valid.db")
    results = validate_database(str(db_path), scale=TEST_SCALE)

    assert len(results) == 11
    for name, passed, detail in results:
        assert passed, f"Check {name} unexpectedly failed: {detail}"


def test_checksum_determinism_and_sensitivity(tmp_path: Path) -> None:
    db1 = _build_valid_db(tmp_path / "db1.db")
    db2 = _build_valid_db(tmp_path / "db2.db")

    cs1 = compute_checksum(str(db1))
    cs2 = compute_checksum(str(db2))
    assert len(cs1) == 64
    assert cs1 == cs2

    with closing(sqlite3.connect(str(db2))) as conn:
        conn.execute(
            "UPDATE products SET name = 'Modified Product Name' WHERE material_id = 'P-00001'"
        )
        conn.commit()

    assert compute_checksum(str(db2)) != cs1


def test_cli_exit_codes_and_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_path = _build_valid_db(tmp_path / "cli_valid.db")
    rc = main(["--db", str(db_path), "--scale", str(TEST_SCALE)])
    captured = capsys.readouterr().out

    assert rc == 0
    assert "[FAIL]" not in captured
    assert captured.count("[PASS]") == 11
    assert f"CHECKSUM: {compute_checksum(str(db_path))}" in captured

    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("UPDATE products SET revenue_class = NULL WHERE material_id = 'P-00001'")
        conn.commit()

    rc_fail = main(["--db", str(db_path), "--scale", str(TEST_SCALE)])
    captured_fail = capsys.readouterr().out
    assert rc_fail == 1
    assert "[FAIL] derived_classifications:" in captured_fail
    assert "CHECKSUM: " in captured_fail


def test_invalid_scale_raises(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "scale.db")
    with pytest.raises(ValueError, match="scale must be > 0"):
        validate_database(str(db_path), scale=0.0)


def test_fk_violation_fails(tmp_path: Path) -> None:
    db_path = _build_valid_db(tmp_path / "fk_bad.db")
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute(
            "UPDATE order_lines SET material_id = 'P-99999' WHERE line_id = 1"
        )
        conn.commit()

    checks = _check_map(db_path)
    assert checks["foreign_keys"][0] is False
    assert "1 violations" in checks["foreign_keys"][1]


def test_duplicate_name_and_hash_suffix_fail(tmp_path: Path) -> None:
    db_dup = _build_valid_db(tmp_path / "dup_name.db")
    with closing(sqlite3.connect(str(db_dup))) as conn:
        conn.execute(
            """
            UPDATE products
            SET name = (SELECT name FROM products WHERE material_id = 'P-00001')
            WHERE material_id = 'P-00002'
            """
        )
        conn.commit()

    checks_dup = _check_map(db_dup)
    assert checks_dup["unique_names"][0] is False

    db_hash = _build_valid_db(tmp_path / "hash_name.db")
    with closing(sqlite3.connect(str(db_hash))) as conn:
        conn.execute(
            "UPDATE customers SET name = 'Acme Industrial #42' WHERE customer_id = 'C-000001'"
        )
        conn.commit()

    checks_hash = _check_map(db_hash)
    assert checks_hash["unique_names"][0] is False
    assert "hash_suffix=1" in checks_hash["unique_names"][1]


def test_missing_classification_fails(tmp_path: Path) -> None:
    db_null = _build_valid_db(tmp_path / "null_class.db")
    with closing(sqlite3.connect(str(db_null))) as conn:
        conn.execute(
            "UPDATE products SET margin_class = NULL WHERE material_id = 'P-00005'"
        )
        conn.commit()

    checks_null = _check_map(db_null)
    assert checks_null["derived_classifications"][0] is False

    db_missing_tier = _build_valid_db(tmp_path / "missing_tier.db")
    with closing(sqlite3.connect(str(db_missing_tier))) as conn:
        conn.execute(
            "UPDATE products SET revenue_class = 'High' WHERE revenue_class = 'Very High'"
        )
        conn.commit()

    checks_tier = _check_map(db_missing_tier)
    assert checks_tier["derived_classifications"][0] is False
    assert "revenue_classes=4/5" in checks_tier["derived_classifications"][1]


def test_out_of_range_competitor_price_fails(tmp_path: Path) -> None:
    db_low = _build_valid_db(tmp_path / "comp_low.db")
    with closing(sqlite3.connect(str(db_low))) as conn:
        conn.execute(
            """
            UPDATE competitor_prices
            SET competitor_price_cents = last_net_price_cents + 150
            WHERE material_id = 'P-00001'
            """
        )
        conn.commit()

    checks_low = _check_map(db_low)
    assert checks_low["competitor_price_bounds"][0] is False

    db_high = _build_valid_db(tmp_path / "comp_high.db")
    with closing(sqlite3.connect(str(db_high))) as conn:
        conn.execute(
            """
            UPDATE competitor_prices
            SET competitor_price_cents = last_net_price_cents + 550
            WHERE material_id = 'P-00001'
            """
        )
        conn.commit()

    checks_high = _check_map(db_high)
    assert checks_high["competitor_price_bounds"][0] is False


def test_accounting_mismatch_fails(tmp_path: Path) -> None:
    db_net = _build_valid_db(tmp_path / "acct_net.db")
    with closing(sqlite3.connect(str(db_net))) as conn:
        conn.execute(
            "UPDATE order_lines SET net_sale_amount_cents = net_sale_amount_cents + 1 WHERE line_id = 1"
        )
        conn.commit()

    checks_net = _check_map(db_net)
    assert checks_net["line_accounting"][0] is False

    db_cogs = _build_valid_db(tmp_path / "acct_cogs.db")
    with closing(sqlite3.connect(str(db_cogs))) as conn:
        conn.execute(
            "UPDATE order_lines SET cogs_cents = cogs_cents + 1 WHERE line_id = 2"
        )
        conn.commit()

    checks_cogs = _check_map(db_cogs)
    assert checks_cogs["line_accounting"][0] is False


def test_product_price_bounds_and_two_year_coverage_fail(tmp_path: Path) -> None:
    db_price = _build_valid_db(tmp_path / "price_bad.db")
    with closing(sqlite3.connect(str(db_price))) as conn:
        conn.execute(
            "UPDATE products SET list_price_cents = base_cost_cents WHERE material_id = 'P-00001'"
        )
        conn.commit()

    checks_price = _check_map(db_price)
    assert checks_price["product_price_bounds"][0] is False

    db_year = _build_valid_db(tmp_path / "year_bad.db")
    with closing(sqlite3.connect(str(db_year))) as conn:
        conn.execute(
            "UPDATE orders SET order_date = '2025-06-15' WHERE order_date >= '2026-01-01'"
        )
        conn.commit()

    checks_year = _check_map(db_year)
    assert checks_year["two_year_coverage"][0] is False


def test_contract_pricing_failures(tmp_path: Path) -> None:
    # 1. Contracted line with discount_amount_cents > 0 must fail.
    db_disc = _build_valid_db(tmp_path / "contract_disc.db")
    with closing(sqlite3.connect(str(db_disc))) as conn:
        conn.execute(
            """
            UPDATE order_lines
            SET discount_amount_cents = 100,
                net_sale_amount_cents = list_price_cents * qty - 100
            WHERE is_contracted = 1
            """
        )
        conn.commit()

    checks_disc = _check_map(db_disc)
    assert checks_disc["contract_pricing"][0] is False
    assert "bad_discounts=" in checks_disc["contract_pricing"][1]
    assert "bad_discounts=0" not in checks_disc["contract_pricing"][1]

    # 2. Contract with start_date > end_date must fail.
    db_dates = _build_valid_db(tmp_path / "contract_dates.db")
    with closing(sqlite3.connect(str(db_dates))) as conn:
        conn.execute("PRAGMA ignore_check_constraints = ON;")
        conn.execute(
            """
            UPDATE customer_contracts
            SET start_date = '2026-12-31', end_date = '2025-01-01'
            WHERE contract_id = 1
            """
        )
        conn.commit()

    checks_dates = _check_map(db_dates)
    assert checks_dates["contract_pricing"][0] is False
    assert "bad_dates=1" in checks_dates["contract_pricing"][1]

    # 3. Empty customer_contracts or 0 contracted lines must fail.
    db_empty = _build_valid_db(tmp_path / "contract_empty.db")
    with closing(sqlite3.connect(str(db_empty))) as conn:
        conn.execute("DELETE FROM customer_contracts")
        conn.commit()

    checks_empty = _check_map(db_empty)
    assert checks_empty["contract_pricing"][0] is False
    assert "contracts=0" in checks_empty["contract_pricing"][1]
