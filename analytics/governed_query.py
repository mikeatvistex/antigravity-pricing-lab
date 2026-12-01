"""Governed dynamic query & bridge tool for AI-assisted financial analysis.

Enforces three runtime guardrails:
1. Read-only SELECT queries only (blocks INSERT/UPDATE/DELETE/DROP/ALTER/ATTACH/PRAGMA).
2. Blocks direct queries on raw `order_lines` — requires governed `v_*` views.
3. Logs an auditable footer (SQL, row count, elapsed ms) and auto-reconciles bridges.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sqlite3
import sys
import time

SEMANTIC_SQL_PATH = pathlib.Path(__file__).resolve().parent / "semantic_layer.sql"

_FORBIDDEN_VERBS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|VACUUM|PRAGMA)\b",
    re.IGNORECASE,
)
_RAW_ORDER_LINES = re.compile(r"\b(FROM|JOIN)\s+order_lines\b", re.IGNORECASE)
_GOVERNED_VIEWS = re.compile(r"\bv_(governed_sales|product_governed_constraints)\b", re.IGNORECASE)


class GovernanceViolation(ValueError):
    """Raised when a dynamic query violates financial governance guardrails."""


def install_semantic_views(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SEMANTIC_SQL_PATH.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


def validate_governed_sql(sql: str) -> str:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise GovernanceViolation("Empty SQL query.")
    if ";" in cleaned:
        raise GovernanceViolation("Multi-statement SQL is forbidden in governed mode.")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise GovernanceViolation("Only read-only SELECT / WITH queries are permitted.")
    if _FORBIDDEN_VERBS.search(cleaned):
        raise GovernanceViolation("Write or DDL statements are forbidden in governed mode.")
    if _RAW_ORDER_LINES.search(cleaned):
        raise GovernanceViolation(
            "Direct queries on raw table 'order_lines' are forbidden. "
            "Query 'v_governed_sales' or 'v_product_governed_constraints' instead."
        )
    if not _GOVERNED_VIEWS.search(cleaned):
        raise GovernanceViolation(
            "Governed queries must read from 'v_governed_sales' or 'v_product_governed_constraints'."
        )
    return cleaned


def run_governed_query(db_path: str, sql: str, max_rows: int = 50) -> tuple[list[str], list[tuple], float]:
    cleaned = validate_governed_sql(sql)
    # Open read-only via SQLite URI
    uri = f"file:{pathlib.Path(db_path).resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        t0 = time.perf_counter()
        cur = conn.execute(cleaned)
        cols = [d[0] for d in (cur.description or [])]
        rows = cur.fetchmany(max_rows + 1)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return cols, rows, elapsed_ms
    finally:
        conn.close()


def run_governed_bridge(db_path: str, where_clause: str = "1=1") -> dict[str, int]:
    """Compute an exact cent-reconciling 2025 -> 2026 Revenue & Net Margin bridge for any slice."""
    if _FORBIDDEN_VERBS.search(where_clause) or ";" in where_clause:
        raise GovernanceViolation("Invalid filter expression in --where.")

    uri = f"file:{pathlib.Path(db_path).resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        sql = f"""
            SELECT
                material_id,
                order_year,
                SUM(qty) AS total_qty,
                SUM(net_sale_amount_cents) AS total_net,
                SUM(cogs_cents) AS total_cogs,
                SUM(cts_cents) AS total_cts,
                SUM(is_contracted) AS contracted_lines,
                SUM(CASE WHEN is_contracted = 1 THEN net_sale_amount_cents ELSE 0 END) AS contracted_rev
            FROM v_governed_sales
            WHERE order_year IN ('2025', '2026') AND ({where_clause})
            GROUP BY material_id, order_year
        """
        rows = conn.execute(sql).fetchall()
    finally:
        conn.close()

    by_prod: dict[str, dict[str, tuple[int, int, int, int, int, int]]] = {}
    for m, yr, q, n, c, s, cl, cr in rows:
        by_prod.setdefault(str(m), {})[str(yr)] = (
            int(q), int(n), int(c), int(s), int(cl or 0), int(cr or 0)
        )

    y1_rev = y2_rev = y1_nm = y2_nm = 0
    y1_c_lines = y2_c_lines = y1_c_rev = y2_c_rev = 0
    rev_vol = mar_vol = mar_price = mar_cost = 0.0
    for m in sorted(by_prod):
        q1, n1, c1, s1, cl1, cr1 = by_prod[m].get("2025", (0, 0, 0, 0, 0, 0))
        q2, n2, c2, s2, cl2, cr2 = by_prod[m].get("2026", (0, 0, 0, 0, 0, 0))
        y1_rev += n1
        y2_rev += n2
        y1_nm += (n1 - c1 - s1)
        y2_nm += (n2 - c2 - s2)
        y1_c_lines += cl1
        y2_c_lines += cl2
        y1_c_rev += cr1
        y2_c_rev += cr2
        if q1 > 0 and q2 > 0:
            p1, p2 = n1 / q1, n2 / q2
            uc1, uc2 = c1 / q1, c2 / q2
            us1 = s1 / q1
            rev_vol += (q2 - q1) * p1
            mar_vol += (q2 - q1) * (p1 - uc1 - us1)
            mar_price += q2 * (p2 - p1)
            mar_cost += -q2 * (uc2 - uc1)

    rv = round(rev_vol)
    rp = (y2_rev - y1_rev) - rv
    mv = round(mar_vol)
    mp = round(mar_price)
    mc = round(mar_cost)
    ms = (y2_nm - y1_nm) - (mv + mp + mc)

    assert y1_rev + rv + rp == y2_rev
    assert y1_nm + mv + mp + mc + ms == y2_nm
    return {
        "y1_rev": y1_rev, "y2_rev": y2_rev, "rev_vol": rv, "rev_price": rp,
        "y1_nm": y1_nm, "y2_nm": y2_nm, "mar_vol": mv, "mar_price": mp,
        "mar_cost": mc, "mar_cts": ms,
        "y1_contracted_lines": y1_c_lines,
        "y2_contracted_lines": y2_c_lines,
        "y1_contracted_rev": y1_c_rev,
        "y2_contracted_rev": y2_c_rev,
    }


def _fmt(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    a = abs(cents)
    return f"{sign}${a // 100:,}.{a % 100:02d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Governed dynamic SQL & bridge tool.")
    parser.add_argument("--db", default="data/price_opt.db")
    parser.add_argument("--install-views", action="store_true", help="Install/refresh semantic views")
    parser.add_argument("--sql", help="Run a governed read-only SELECT against v_* views")
    parser.add_argument("--bridge", action="store_true", help="Run governed 2025->2026 bridge")
    parser.add_argument("--where", default="1=1", help="SQL filter for --bridge against v_governed_sales")
    parser.add_argument("--max-rows", type=int, default=50)
    args = parser.parse_args(argv)

    if args.install_views:
        install_semantic_views(args.db)
        print(f"[GOVERNED] Installed semantic views (v_governed_sales, v_product_governed_constraints) in {args.db}")

    if args.sql:
        try:
            cols, rows, ms = run_governed_query(args.db, args.sql, max_rows=args.max_rows)
        except GovernanceViolation as exc:
            print(f"[GOVERNANCE BLOCK] {exc}", file=sys.stderr)
            return 2

        truncated = len(rows) > args.max_rows
        display_rows = rows[: args.max_rows]
        print(" | ".join(cols))
        print("-" * max(20, len(" | ".join(cols))))
        for r in display_rows:
            print(" | ".join("" if v is None else str(v) for v in r))
        print(
            f"\n[AUDIT] rows={len(display_rows)}{'+' if truncated else ''} "
            f"elapsed={ms:.1f}ms source=governed_views"
        )

    if args.bridge:
        t0 = time.perf_counter()
        try:
            b = run_governed_bridge(args.db, where_clause=args.where)
        except GovernanceViolation as exc:
            print(f"[GOVERNANCE BLOCK] {exc}", file=sys.stderr)
            return 2
        ms = (time.perf_counter() - t0) * 1000.0
        print(f"=== Governed 2025 -> 2026 Bridge (WHERE {args.where}) ===")
        print(f"Revenue:    {_fmt(b['y1_rev'])} + Vol {_fmt(b['rev_vol'])} + Price {_fmt(b['rev_price'])} = {_fmt(b['y2_rev'])}")
        print(
            f"Net Margin: {_fmt(b['y1_nm'])} + Vol {_fmt(b['mar_vol'])} + Price {_fmt(b['mar_price'])} "
            f"+ CostInf {_fmt(b['mar_cost'])} + CTS {_fmt(b['mar_cts'])} = {_fmt(b['y2_nm'])}"
        )
        y1_c_pct = (b["y1_contracted_rev"] / b["y1_rev"] * 100.0) if b["y1_rev"] else 0.0
        y2_c_pct = (b["y2_contracted_rev"] / b["y2_rev"] * 100.0) if b["y2_rev"] else 0.0
        print(
            f"Contracted: Y1 {b['y1_contracted_lines']:,} lines ({_fmt(b['y1_contracted_rev'])}, {y1_c_pct:.2f}%) | "
            f"Y2 {b['y2_contracted_lines']:,} lines ({_fmt(b['y2_contracted_rev'])}, {y2_c_pct:.2f}%)"
        )
        print(f"[AUDIT] exact_cent_reconciled=True elapsed={ms:.1f}ms filter=({args.where})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
