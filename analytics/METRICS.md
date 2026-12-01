# Price Optimization Metric Contract (`analytics/METRICS.md`)

This contract defines the canonical financial metrics, constraint priority
rules, elasticity regression, and bridge formulas over `db/schema.sql`. All
analytics code and agent-assisted reporting must conform to these definitions.

---

## 1. Line-Level Accounting & Net Margin (Exact Cents)

All monetary values are stored and summed in whole cents (`INTEGER`).

- **Gross Revenue:** `list_price_cents * qty`
- **Net Revenue:** `net_sale_amount_cents` (`gross - discount_amount_cents`)
- **Gross Margin:** `net_sale_amount_cents - cogs_cents` *(informational only—never report as Net Margin)*
- **Net Margin (Canonical):** `net_margin_cents = net_sale_amount_cents - cogs_cents - cts_cents`
  - Always deduct **both** `cogs_cents` and `cts_cents` (Cost-to-Serve).
- **Net Margin %:** `(net_margin_cents / net_sale_amount_cents) * 100`

---

## 2. Use Case 1 — Constraint Effectiveness (`Priority 1 > 2 > 3`)

For each product (`material_id`), compute the effective optimal price range
`[eff_min_cents, eff_max_cents]` using Year-2 (`2026`) unit cost (`avg_cost + avg_cts_unit`)
and `competitor_prices.competitor_price_cents`:

1. **Priority 1 — Competitor Constraint (`competitor_constraints.delta_pct`):**
   - `comp_cap = round(competitor_price_cents * (1 + delta_pct / 100))`
   - `comp_floor = round(competitor_price_cents * (1 + (delta_pct - 6) / 100))` if `delta_pct < 0` else `round(competitor_price_cents * 0.94)`
   - Initial range: `[comp_floor, comp_cap]`.
2. **Priority 2 — Margin Floor (`margin_constraints.min_margin_pct`):**
   - `margin_floor = ceil((avg_cost + avg_cts_unit) / (1 - min_margin_pct / 100))`
   - If `margin_floor <= comp_cap`: tighten `eff_min = max(eff_min, margin_floor)`.
   - If `margin_floor > comp_cap`: **Priority 1 wins** (`eff_min = eff_max = comp_cap`) and log `P1:Competitor (overrode P2:Margin)`. If `comp_cap < avg_cost + avg_cts_unit`, also flag for pricing-committee escalation (negative margin).
3. **Priority 3 — Revenue Growth (`revenue_constraints.min_growth_pct`, `>= 5%`):**
   - Target revenue: `1.05 * baseline_2026_rev_cents`.
   - Restrict `[eff_min, eff_max]` to prices achieving target projected revenue; if none exist inside `P1 ∩ P2`, relax Priority 3 explicitly and log `(P3:RevGrowth relaxed)`.

---

## 3. Use Case 2 — Historical PED Regression (Unconstrained Optimal Price)

- Fit log-log OLS per product over all historical order lines (`net_sale_amount_cents > 0 AND qty > 0`):
  - `x = ln(net_sale_amount_cents / qty)`, `y = ln(qty)`
  - `estimated_ped = (n * sum_xy - sum_x * sum_y) / (n * sum_xx - sum_x^2)`
- Elasticity levels by `|estimated_ped|`:
  - `< 0.7`: `Highly Inelastic` | `< 1.0`: `Inelastic` | `< 1.3`: `Unit Elastic` | `< 1.8`: `Elastic` | `>= 1.8`: `Highly Elastic`
- Demand projection at candidate price `P`: `Q(P) = baseline_2026_qty * (P / baseline_2026_avg_net) ^ estimated_ped`.
- Unconstrained profit-maximizing `P*`: maximize `(P - unit_total_cost) * Q(P)` over `[max(unit_total_cost + 50, 0.75 * avg_net), 1.35 * avg_net]` (bounded to avoid unbounded Lerner extrapolation outside observed price history).

---

## 4. Use Case 3 — Constrained Optimal Price

- Fit Use Case 2's unconstrained `P*` into Use Case 1's effective range:
  - `constrained_price_cents = min(max(unconstrained_price_cents, eff_min_cents), eff_max_cents)`
- Report both unconstrained and constrained optimal price, projected revenue, projected net margin %, and the binding constraint / override note.

---

## 5. Use Case 4 — Year 1 (`2025`) → Year 2 (`2026`) Bridge Report

Compute exact per-product Laspeyres/Paasche decompositions across all products
with `qty > 0` in both years and sum across the portfolio:

- **Revenue Bridge (reconciles to exact cent):**
  - `Volume Effect = sum((Q2 - Q1) * P1)`
  - `Price Effect = (Y2_Rev - Y1_Rev) - Volume_Effect` *(equals `sum(Q2 * (P2 - P1))`)*
  - Identity: `Y1_Rev + Volume + Price == Y2_Rev`
- **Net Margin Bridge (reconciles to exact cent):**
  - `Volume Effect = sum((Q2 - Q1) * (P1 - UC1 - UCTS1))`
  - `Price Effect = sum(Q2 * (P2 - P1))`
  - `Cost Inflation Effect = -sum(Q2 * (UC2 - UC1))`
  - `CTS Effect = (Y2_Margin - Y1_Margin) - (Volume + Price + Cost_Inflation)`
  - Identity: `Y1_Margin + Volume + Price + Cost_Inflation + CTS == Y2_Margin`
