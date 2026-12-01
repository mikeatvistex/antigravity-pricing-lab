"""Unit tests for Part E tier-boundary API checker (`datagen/check_boundaries.py`)."""

from __future__ import annotations

import http.server
import json
import sqlite3
import threading
from pathlib import Path

import pytest

from datagen.check_boundaries import (
    check_boundaries,
    load_tiers_by_category,
    main,
    sample_boundary_lines,
)

GENERATED_DB = Path(__file__).resolve().parent.parent / "data" / "pricinglab.db"


def _start_mock_api(db_path: str, inclusive_tier_bug: bool):
    """Run a local mock PricingLab /quotes server in a background thread."""
    conn = sqlite3.connect(db_path)
    try:
        tiers_by_cat = load_tiers_by_category(conn)
        sku_to_product = {
            row[0]: (row[1], int(row[2]))
            for row in conn.execute("SELECT sku, category, list_price_cents FROM products")
        }
    finally:
        conn.close()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            if self.path != "/quotes":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            resp_lines = []
            for item in req["lines"]:
                sku = item["sku"]
                qty = int(item["quantity"])
                cat, price = sku_to_product[sku]
                best_pct = 0
                best_min = 0
                for min_qty, pct in tiers_by_cat.get(cat, []):
                    matches = (qty > min_qty) if inclusive_tier_bug else (qty >= min_qty)
                    if matches and min_qty >= best_min:
                        best_pct = pct
                        best_min = min_qty
                resp_lines.append(
                    {
                        "sku": sku,
                        "quantity": qty,
                        "unitPriceCents": price,
                        "discountPercent": best_pct,
                        "lineTotalCents": price * qty * (100 - best_pct) // 100,
                    }
                )
            body = json.dumps(
                {
                    "customerId": req["customerId"],
                    "lines": resp_lines,
                    "totalCents": sum(l["lineTotalCents"] for l in resp_lines),
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):  # noqa: A002
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


@pytest.mark.skipif(not GENERATED_DB.exists(), reason="Run datagen first to create data/pricinglab.db")
def test_sample_boundary_lines_returns_200_across_kinds():
    lines = sample_boundary_lines(str(GENERATED_DB), limit=200)
    assert len(lines) == 200
    kinds = {line.boundary_kind for line in lines}
    assert kinds == {"exact", "below", "above"}
    assert sum(1 for line in lines if line.boundary_kind == "exact") == 100


@pytest.mark.skipif(not GENERATED_DB.exists(), reason="Run datagen first to create data/pricinglab.db")
def test_check_boundaries_passes_against_fixed_api(capsys):
    server, base_url = _start_mock_api(str(GENERATED_DB), inclusive_tier_bug=False)
    try:
        exit_code = main(["--db", str(GENERATED_DB), "--api", base_url, "--limit", "200"])
        captured = capsys.readouterr().out
        assert exit_code == 0
        assert "200 passed, 0 failed" in captured
        assert "[PASS]" in captured
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.skipif(not GENERATED_DB.exists(), reason="Run datagen first to create data/pricinglab.db")
def test_check_boundaries_catches_lab1_bug(capsys):
    server, base_url = _start_mock_api(str(GENERATED_DB), inclusive_tier_bug=True)
    try:
        total, passed, mismatches = check_boundaries(str(GENERATED_DB), base_url, limit=200)
        assert total == 200
        assert passed == 100
        assert len(mismatches) == 100
        assert all(line.boundary_kind == "exact" for line, _ in mismatches)

        exit_code = main(["--db", str(GENERATED_DB), "--api", base_url, "--limit", "200"])
        captured = capsys.readouterr().out
        assert exit_code == 1
        assert "100 passed, 100 failed" in captured
        assert "Lab 1 fix" in captured
    finally:
        server.shutdown()
        server.server_close()
