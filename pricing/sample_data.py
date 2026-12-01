"""Minimal sample dataset so the repo is usable before Lab 1 generates 1M rows."""

from __future__ import annotations

import pathlib
import sqlite3

SCHEMA_PATH = pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def ensure_sample_db(db_path: str | pathlib.Path) -> pathlib.Path:
    """Create and seed a small sample database if it does not exist or is empty."""
    path = pathlib.Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute("PRAGMA foreign_keys = ON;")
        existing = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if existing > 0:
            return path

        with conn:
            conn.executemany(
                "INSERT INTO customers (customer_id, name, segment, country_code, parent_customer_id) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    ("C-000001", "Northwind Holdings", "Enterprise", "US", None),
                    ("C-000002", "Northwind Retail", "MidMarket", "US", "C-000001"),
                    ("C-000003", "Contoso GmbH", "Enterprise", "DE", None),
                    ("C-000004", "Fabrikam Ltd", "SMB", "GB", None),
                    ("C-000005", "Tailspin Toys", "SMB", "CA", None),
                ],
            )
            conn.executemany(
                "INSERT INTO products (sku, name, category, list_price_cents) VALUES (?, ?, ?, ?)",
                [
                    ("P-00001", "Rack Server R2", "Hardware", 249900),
                    ("P-00002", "Network Switch 48p", "Hardware", 89900),
                    ("P-00003", "Barcode Scanner", "Hardware", 12999),
                    ("P-00004", "Analytics Seat (annual)", "Software", 60000),
                    ("P-00005", "Integration Connector", "Software", 150000),
                    ("P-00006", "Implementation Day", "Services", 140000),
                    ("P-00007", "Training Seat", "Services", 45000),
                    ("P-00008", "Label Roll (box of 12)", "Supplies", 1899),
                ],
            )
            conn.executemany(
                "INSERT INTO discount_tiers (category, min_quantity, discount_percent) VALUES (?, ?, ?)",
                [
                    ("Hardware", 10, 5),
                    ("Hardware", 50, 10),
                    ("Hardware", 100, 15),
                    ("Software", 5, 10),
                    ("Software", 25, 20),
                    ("Services", 10, 5),
                    ("Supplies", 20, 5),
                    ("Supplies", 100, 12),
                    ("Supplies", 500, 20),
                ],
            )
            conn.executemany(
                "INSERT INTO orders (order_id, customer_id, order_date) VALUES (?, ?, ?)",
                [
                    ("O-0000001", "C-000002", "2026-03-14"),
                    ("O-0000002", "C-000003", "2026-06-02"),
                    ("O-0000003", "C-000002", "2026-09-21"),
                ],
            )
            conn.executemany(
                "INSERT INTO order_lines (order_id, line_number, sku, quantity) VALUES (?, ?, ?, ?)",
                [
                    ("O-0000001", 1, "P-00003", 25),
                    ("O-0000001", 2, "P-00008", 40),
                    ("O-0000002", 1, "P-00001", 4),
                    ("O-0000002", 2, "P-00004", 30),
                    ("O-0000002", 3, "P-00006", 12),
                    ("O-0000003", 1, "P-00002", 75),
                ],
            )
    finally:
        conn.close()
    return path
