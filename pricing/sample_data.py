"""Minimal sample dataset so the repo is usable before Lab 1 generates 1M orders."""

from __future__ import annotations

import pathlib
import sqlite3

from pricing.rules import CustomerContract, find_active_contract, price_line

SCHEMA_PATH = pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def ensure_sample_db(db_path: str | pathlib.Path) -> pathlib.Path:
    """Create and seed a small sample Price Optimization database if empty."""
    path = pathlib.Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute("PRAGMA foreign_keys = ON;")
        existing = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if existing > 0:
            return path

        products = [
            ("P-00001", "Thermal Flanged Regulator Plus", "CS", "USD", 8767, 11054, -1.49, "Very High", "Premium"),
            ("P-00002", "Reinforced Alloy Meter Pro", "BX", "USD", 7898, 9530, -1.16, "High", "Superior"),
            ("P-00003", "Zero-Leak Tri-Clamp Filter Ultra", "CS", "USD", 9183, 12444, -1.23, "Average", "Luxury"),
            ("P-00004", "Hydraulic Servo Nozzle Series X", "CS", "USD", 6024, 7355, -2.01, "Medium", "Standard"),
            ("P-00005", "Sealed Stainless Transducer GT", "EA", "USD", 5292, 7207, -1.55, "Low", "Value"),
        ]
        customers = [
            ("C-000001", "Ironwood Southwest Mechatronics Corp.", 6.4, "Loyal Customer"),
            ("C-000002", "Apex Tri-State Avionics Inc.", 5.4, "Friendly Customer"),
            ("C-000003", "Lakefront Gulf BioSystems B.V.", 8.0, "Stable Customer"),
            ("C-000004", "Crestline Nordic Procurement AG", 6.0, "Watchful Customer"),
            ("C-000005", "Mariner Metro Ventures Enterprises", 7.6, "Fast Reactive Customer"),
        ]
        margin_constraints = [
            ("Premium", 25.0), ("Superior", 20.0), ("Luxury", 15.0),
            ("Standard", 10.0), ("Value", 8.0),
        ]
        revenue_constraints = [
            ("Very High", 5.0), ("High", 5.0), ("Average", 5.0),
            ("Medium", 5.0), ("Low", 5.0),
        ]
        comp_by_margin = {
            "Premium": -1.0, "Superior": -2.0, "Luxury": -3.0,
            "Standard": 4.0, "Value": 5.0,
        }
        competitor_constraints = [
            (m, r, delta)
            for m, delta in comp_by_margin.items()
            for r, _ in revenue_constraints
        ]
        priorities = [
            ("Competitor Constraint", 1),
            ("Margin Constraints", 2),
            ("Revenue Constraints", 3),
        ]
        orders = [
            ("O-0000001", "2025-03-14", "C-000001"),
            ("O-0000002", "2025-09-21", "C-000002"),
            ("O-0000003", "2026-06-02", "C-000001"),
        ]
        customer_contracts = [
            (1, "C-000001", "P-00001", 9800, "2025-01-01", "2025-12-31"),
            (2, "C-000002", "P-00002", 8600, "2025-01-01", "2025-12-31"),
        ]
        contract_objs = [
            CustomerContract(cid, mid, price, start, end)
            for _, cid, mid, price, start, end in customer_contracts
        ]

        cust_disc = {c[0]: c[2] for c in customers}
        prod_map = {p[0]: (p[2], p[3], p[4], p[5]) for p in products}
        order_dates = {o[0]: o[1] for o in orders}
        raw_lines = [
            (1, "O-0000001", 1, "C-000001", "P-00001", 20),
            (2, "O-0000001", 2, "C-000001", "P-00003", 15),
            (3, "O-0000002", 1, "C-000002", "P-00002", 30),
            (4, "O-0000003", 1, "C-000001", "P-00004", 25),
            (5, "O-0000003", 2, "C-000001", "P-00005", 10),
        ]
        line_rows = []
        for lid, oid, lnum, cid, mid, qty in raw_lines:
            uom, curr, cost, lp = prod_map[mid]
            active_contract = find_active_contract(
                contract_objs, cid, mid, order_dates[oid]
            )
            pl = price_line(
                mid,
                qty,
                cost,
                lp,
                cust_disc[cid],
                contract_price_cents=(
                    active_contract.contract_price_cents if active_contract else None
                ),
            )
            line_rows.append((
                lid, oid, lnum, mid, qty, uom, curr,
                pl.unit_cost_cents, pl.list_price_cents,
                pl.discount_amount_cents, pl.net_sale_amount_cents,
                pl.cogs_cents, pl.cts_cents, pl.is_contracted,
            ))

        comp_prices = [
            ("P-00001", "Primary Competitor", 10347, 10100),
            ("P-00002", "Primary Competitor", 9015, 9350),
            ("P-00003", "Primary Competitor", 11648, 11900),
            ("P-00004", "Primary Competitor", 6884, 6600),
            ("P-00005", "Primary Competitor", 6746, 7050),
        ]

        with conn:
            conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", products)
            conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", customers)
            conn.executemany("INSERT INTO competitor_prices VALUES (?, ?, ?, ?)", comp_prices)
            conn.executemany("INSERT INTO margin_constraints VALUES (?, ?)", margin_constraints)
            conn.executemany("INSERT INTO revenue_constraints VALUES (?, ?)", revenue_constraints)
            conn.executemany("INSERT INTO competitor_constraints VALUES (?, ?, ?)", competitor_constraints)
            conn.executemany("INSERT INTO constraint_priorities VALUES (?, ?)", priorities)
            conn.executemany("INSERT INTO customer_contracts VALUES (?, ?, ?, ?, ?, ?)", customer_contracts)
            conn.executemany("INSERT INTO orders VALUES (?, ?, ?)", orders)
            conn.executemany(
                "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                line_rows,
            )
    finally:
        conn.close()
    return path
