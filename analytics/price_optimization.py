"""Governed Price Optimization reports implementing analytics/METRICS.md (Use Cases 1-4)."""

from __future__ import annotations

import argparse
import math
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class ProductOptRow:
    material_id: str
    margin_class: str
    revenue_class: str
    avg_cost_cents: int
    avg_cts_unit_cents: int
    list_price_cents: int
    competitor_price_cents: int
    true_ped: float
    estimated_ped: float
    elasticity_level: str
    baseline_qty: int
    baseline_avg_net_cents: int
    baseline_rev_cents: int
    eff_min_cents: int
    eff_max_cents: int
    binding_note: str
    negative_margin_escalation: bool
    unconstrained_price_cents: int
    unconstrained_rev_cents: int
    unconstrained_margin_pct: float
    constrained_price_cents: int
    constrained_rev_cents: int
    constrained_margin_pct: float


@dataclass(frozen=True)
class BridgeReport:
    y1_revenue_cents: int
    y2_revenue_cents: int
    rev_volume_effect_cents: int
    rev_price_effect_cents: int
    y1_margin_cents: int
    y2_margin_cents: int
    margin_volume_effect_cents: int
    margin_price_effect_cents: int
    margin_cost_inflation_cents: int
    margin_cts_effect_cents: int
    y1_contracted_lines: int
    y2_contracted_lines: int
    y1_contracted_rev_cents: int
    y2_contracted_rev_cents: int


def format_dollars(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    abs_c = abs(cents)
    return f"{sign}${abs_c // 100:,}.{abs_c % 100:02d}"


def _classify_elasticity(ped: float) -> str:
    abs_ped = abs(ped)
    if abs_ped < 0.7:
        return "Highly Inelastic"
    if abs_ped < 1.0:
        return "Inelastic"
    if abs_ped < 1.3:
        return "Unit Elastic"
    if abs_ped < 1.8:
        return "Elastic"
    return "Highly Elastic"


def compute_use_cases_1_to_3(conn: sqlite3.Connection) -> list[ProductOptRow]:
    """Compute Use Cases 1, 2, and 3 across all products per analytics/METRICS.md."""
    master_rows = conn.execute(
        """
        SELECT
            p.material_id,
            p.margin_class,
            p.revenue_class,
            p.list_price_cents,
            p.true_ped,
            cp.competitor_price_cents,
            mc.min_margin_pct,
            rc.min_growth_pct,
            cc.delta_pct
        FROM products p
        JOIN competitor_prices cp ON cp.material_id = p.material_id
        JOIN margin_constraints mc ON mc.margin_class = p.margin_class
        JOIN revenue_constraints rc ON rc.revenue_class = p.revenue_class
        JOIN competitor_constraints cc
          ON cc.margin_class = p.margin_class AND cc.revenue_class = p.revenue_class
        ORDER BY p.material_id
        """
    ).fetchall()

    conn.create_function("ln", 1, math.log)
    reg_rows = conn.execute(
        """
        SELECT
            material_id,
            COUNT(*) AS n_obs,
            SUM(ln(CAST(net_sale_amount_cents AS REAL) / qty)) AS sum_x,
            SUM(ln(CAST(qty AS REAL))) AS sum_y,
            SUM(ln(CAST(net_sale_amount_cents AS REAL) / qty) * ln(CAST(net_sale_amount_cents AS REAL) / qty)) AS sum_xx,
            SUM(ln(CAST(net_sale_amount_cents AS REAL) / qty) * ln(CAST(qty AS REAL))) AS sum_xy
        FROM order_lines
        WHERE net_sale_amount_cents > 0 AND qty > 0
        GROUP BY material_id
        """
    ).fetchall()
    reg_map = {r[0]: r[1:] for r in reg_rows}

    y2_rows = conn.execute(
        """
        SELECT
            ol.material_id,
            SUM(ol.qty) AS total_qty,
            SUM(ol.net_sale_amount_cents) AS total_net,
            SUM(ol.cogs_cents) AS total_cogs,
            SUM(ol.cts_cents) AS total_cts
        FROM order_lines ol
        JOIN orders o ON o.order_id = ol.order_id
        WHERE o.order_date LIKE '2026-%'
        GROUP BY ol.material_id
        """
    ).fetchall()
    y2_map = {r[0]: (int(r[1]), int(r[2]), int(r[3]), int(r[4])) for r in y2_rows}

    results: list[ProductOptRow] = []
    for (
        mat_id, m_cls, r_cls, list_price, true_ped,
        comp_price, min_margin_pct, min_growth_pct, comp_delta_pct,
    ) in master_rows:
        n_obs, sum_x, sum_y, sum_xx, sum_xy = reg_map[mat_id]
        denom = n_obs * sum_xx - sum_x * sum_x
        est_ped = (n_obs * sum_xy - sum_x * sum_y) / denom if abs(denom) > 1e-12 else float(true_ped)

        base_qty, base_rev, base_cogs, base_cts = y2_map[mat_id]
        avg_net = base_rev // base_qty
        avg_cost = base_cogs // base_qty
        avg_cts_unit = base_cts // base_qty
        unit_total_cost = avg_cost + avg_cts_unit

        def _proj_qty(price_cents: int) -> float:
            return base_qty * math.pow(price_cents / avg_net, est_ped)

        def _proj_rev(price_cents: int) -> int:
            return int(round(price_cents * _proj_qty(price_cents)))

        def _proj_profit(price_cents: int) -> float:
            return (price_cents - unit_total_cost) * _proj_qty(price_cents)

        # Use Case 1: Priority 1 (Competitor) > Priority 2 (Margin) > Priority 3 (RevGrowth)
        comp_cap = int(round(comp_price * (1.0 + comp_delta_pct / 100.0)))
        comp_floor = (
            int(round(comp_price * (1.0 + (comp_delta_pct - 6.0) / 100.0)))
            if comp_delta_pct < 0
            else int(round(comp_price * 0.94))
        )
        eff_min, eff_max = comp_floor, comp_cap
        binding_note = "P1:Competitor"

        margin_floor = int(math.ceil(unit_total_cost / (1.0 - min_margin_pct / 100.0)))
        if margin_floor <= eff_max:
            if margin_floor > eff_min:
                eff_min = margin_floor
                binding_note = "P1:Competitor + P2:Margin"
        else:
            eff_min = eff_max
            binding_note = "P1:Competitor (overrode P2:Margin)"

        target_rev = int(round(base_rev * (1.0 + min_growth_pct / 100.0)))
        step = max(10, (eff_max - eff_min) // 50) if eff_max > eff_min else 10
        p3_valid = [p for p in range(eff_min, eff_max + 1, step) if _proj_rev(p) >= target_rev]
        if p3_valid:
            eff_min, eff_max = min(p3_valid), max(p3_valid)
            binding_note += " + P3:RevGrowth"
        else:
            binding_note += " (P3:RevGrowth relaxed)"

        # Use Case 2: Unconstrained PED optimal price bounded to [0.75x .. 1.35x] avg_net
        search_lo = max(unit_total_cost + 50, int(round(avg_net * 0.75)))
        search_hi = max(search_lo, int(round(avg_net * 1.35)))
        best_p = avg_net
        best_profit = -1e18
        for p in range(search_lo, search_hi + 1, 25):
            prof = _proj_profit(p)
            if prof > best_profit:
                best_profit = prof
                best_p = p
        unc_rev = _proj_rev(best_p)
        unc_margin_pct = ((best_p - unit_total_cost) / best_p * 100.0) if best_p > 0 else 0.0

        # Use Case 3: Fit Use Case 2 optimal price into Use Case 1 effective range
        con_p = min(max(best_p, eff_min), eff_max)
        con_rev = _proj_rev(con_p)
        con_margin_pct = ((con_p - unit_total_cost) / con_p * 100.0) if con_p > 0 else 0.0
        neg_escalation = con_p < unit_total_cost
        if neg_escalation:
            binding_note += " [ESCALATE: NEG MARGIN]"

        results.append(
            ProductOptRow(
                material_id=str(mat_id),
                margin_class=str(m_cls),
                revenue_class=str(r_cls),
                avg_cost_cents=avg_cost,
                avg_cts_unit_cents=avg_cts_unit,
                list_price_cents=int(list_price),
                competitor_price_cents=int(comp_price),
                true_ped=float(true_ped),
                estimated_ped=round(est_ped, 3),
                elasticity_level=_classify_elasticity(est_ped),
                baseline_qty=base_qty,
                baseline_avg_net_cents=avg_net,
                baseline_rev_cents=base_rev,
                eff_min_cents=eff_min,
                eff_max_cents=eff_max,
                binding_note=binding_note,
                negative_margin_escalation=neg_escalation,
                unconstrained_price_cents=best_p,
                unconstrained_rev_cents=unc_rev,
                unconstrained_margin_pct=round(unc_margin_pct, 2),
                constrained_price_cents=con_p,
                constrained_rev_cents=con_rev,
                constrained_margin_pct=round(con_margin_pct, 2),
            )
        )
    return results


def compute_use_case_4_bridge(conn: sqlite3.Connection) -> BridgeReport:
    """Exact Year 1 (2025) -> Year 2 (2026) Revenue & Net Margin Bridge."""
    rows = conn.execute(
        """
        SELECT
            ol.material_id,
            substr(o.order_date, 1, 4) AS yr,
            SUM(ol.qty) AS total_qty,
            SUM(ol.net_sale_amount_cents) AS total_net,
            SUM(ol.cogs_cents) AS total_cogs,
            SUM(ol.cts_cents) AS total_cts,
            SUM(ol.is_contracted) AS contracted_lines,
            SUM(CASE WHEN ol.is_contracted = 1 THEN ol.net_sale_amount_cents ELSE 0 END) AS contracted_rev
        FROM order_lines ol
        JOIN orders o ON o.order_id = ol.order_id
        WHERE substr(o.order_date, 1, 4) IN ('2025', '2026')
        GROUP BY ol.material_id, yr
        """
    ).fetchall()

    by_prod: dict[str, dict[str, tuple[int, int, int, int, int, int]]] = {}
    for mat_id, yr, qty, net, cogs, cts, c_lines, c_rev in rows:
        by_prod.setdefault(str(mat_id), {})[str(yr)] = (
            int(qty), int(net), int(cogs), int(cts), int(c_lines or 0), int(c_rev or 0)
        )

    y1_rev = y2_rev = y1_mar = y2_mar = 0
    y1_c_lines = y2_c_lines = y1_c_rev = y2_c_rev = 0
    rev_vol = mar_vol = mar_price = mar_cost_inf = 0.0

    for mat_id in sorted(by_prod):
        q1, n1, c1, s1, cl1, cr1 = by_prod[mat_id].get("2025", (0, 0, 0, 0, 0, 0))
        q2, n2, c2, s2, cl2, cr2 = by_prod[mat_id].get("2026", (0, 0, 0, 0, 0, 0))
        y1_rev += n1
        y2_rev += n2
        y1_mar += (n1 - c1 - s1)
        y2_mar += (n2 - c2 - s2)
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
            mar_cost_inf += -q2 * (uc2 - uc1)

    rev_vol_i = round(rev_vol)
    rev_price_i = (y2_rev - y1_rev) - rev_vol_i

    mar_vol_i = round(mar_vol)
    mar_price_i = round(mar_price)
    mar_cost_i = round(mar_cost_inf)
    mar_cts_i = (y2_mar - y1_mar) - (mar_vol_i + mar_price_i + mar_cost_i)

    return BridgeReport(
        y1_revenue_cents=y1_rev,
        y2_revenue_cents=y2_rev,
        rev_volume_effect_cents=rev_vol_i,
        rev_price_effect_cents=rev_price_i,
        y1_margin_cents=y1_mar,
        y2_margin_cents=y2_mar,
        margin_volume_effect_cents=mar_vol_i,
        margin_price_effect_cents=mar_price_i,
        margin_cost_inflation_cents=mar_cost_i,
        margin_cts_effect_cents=mar_cts_i,
        y1_contracted_lines=y1_c_lines,
        y2_contracted_lines=y2_c_lines,
        y1_contracted_rev_cents=y1_c_rev,
        y2_contracted_rev_cents=y2_c_rev,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run governed Price Optimization Use Cases 1-4.")
    parser.add_argument("--db", default="data/price_opt.db")
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        opt_rows = compute_use_cases_1_to_3(conn)
        bridge = compute_use_case_4_bridge(conn)
    finally:
        conn.close()

    escalations = sum(1 for r in opt_rows if r.negative_margin_escalation)
    print(f"=== Use Cases 1-3: Price Optimization Summary (showing {args.top} of {len(opt_rows)} products; {escalations} negative-margin escalations) ===")
    header = (
        f"{'Mat':<8} {'MarCls':<9} {'RevCls':<9} {'PED(est/true)':<14} "
        f"{'Comp$':>7} {'EffRange':>15} {'UncP*':>7} {'ConP*':>7} {'ConMar%':>8}  Constraint"
    )
    print(header)
    print("-" * len(header))
    for r in opt_rows[: args.top]:
        eff = f"${r.eff_min_cents/100:.2f}-${r.eff_max_cents/100:.2f}"
        ped_s = f"{r.estimated_ped:+.2f}/{r.true_ped:+.2f}"
        print(
            f"{r.material_id:<8} {r.margin_class:<9} {r.revenue_class:<9} {ped_s:<14} "
            f"${r.competitor_price_cents/100:>6.2f} {eff:>15} "
            f"${r.unconstrained_price_cents/100:>6.2f} ${r.constrained_price_cents/100:>6.2f} "
            f"{r.constrained_margin_pct:>7.1f}%  {r.binding_note}"
        )

    tot_base = sum(r.baseline_rev_cents for r in opt_rows)
    tot_unc = sum(r.unconstrained_rev_cents for r in opt_rows)
    tot_con = sum(r.constrained_rev_cents for r in opt_rows)
    print(f"\nPortfolio Year-2 Baseline Revenue:       {format_dollars(tot_base)}")
    print(f"Portfolio Unconstrained PED Revenue:     {format_dollars(tot_unc)}")
    print(f"Portfolio Constrained Optimal Revenue:   {format_dollars(tot_con)}")

    print("\n=== Use Case 4: Year 1 (2025) -> Year 2 (2026) Bridge Report ===")
    print("Revenue Bridge:")
    print(f"  Year 1 (2025) Net Revenue:  {format_dollars(bridge.y1_revenue_cents)}")
    print(f"  + Volume Effect:            {format_dollars(bridge.rev_volume_effect_cents)}")
    print(f"  + Price Effect:             {format_dollars(bridge.rev_price_effect_cents)}")
    print(f"  = Year 2 (2026) Net Revenue:{format_dollars(bridge.y2_revenue_cents)}")

    print("\nNet Margin Bridge (Net Revenue - COGS - CTS):")
    print(f"  Year 1 (2025) Net Margin:   {format_dollars(bridge.y1_margin_cents)}")
    print(f"  + Volume Effect:            {format_dollars(bridge.margin_volume_effect_cents)}")
    print(f"  + Price Effect:             {format_dollars(bridge.margin_price_effect_cents)}")
    print(f"  + Cost Inflation Effect:    {format_dollars(bridge.margin_cost_inflation_cents)}")
    print(f"  + CTS Effect:               {format_dollars(bridge.margin_cts_effect_cents)}")
    print(f"  = Year 2 (2026) Net Margin: {format_dollars(bridge.y2_margin_cents)}")

    y1_c_pct = (bridge.y1_contracted_rev_cents / bridge.y1_revenue_cents * 100.0) if bridge.y1_revenue_cents else 0.0
    y2_c_pct = (bridge.y2_contracted_rev_cents / bridge.y2_revenue_cents * 100.0) if bridge.y2_revenue_cents else 0.0
    print("\nContracted Lines Flag:")
    print(
        f"  Year 1 (2025) Contracted:   {bridge.y1_contracted_lines:,} lines | "
        f"{format_dollars(bridge.y1_contracted_rev_cents)} ({y1_c_pct:.2f}% of net revenue)"
    )
    print(
        f"  Year 2 (2026) Contracted:   {bridge.y2_contracted_lines:,} lines | "
        f"{format_dollars(bridge.y2_contracted_rev_cents)} ({y2_c_pct:.2f}% of net revenue)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
