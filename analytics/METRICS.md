# PricingLab Metric Contract (`analytics/METRICS.md`)

This contract defines the canonical financial metrics over `db/schema.sql`. All
reporting, forecasting, and agent-assisted analysis must conform to these rules.

## 1. Line-Level Net Revenue (Exact Cents)

Must match `src/PricingLab.Core/QuoteCalculator.cs` (`PriceLine`):

- **Applicable discount tier:** For a line with product category `C` and
  `quantity = Q`, select the `discount_percent` of the tier with the **highest**
  `min_quantity` in category `C` satisfying `Q >= min_quantity` (or `0` if no
  tier qualifies). Never join directly to `discount_tiers` without picking a
  single winning tier per line (prevents row fan-out).
- **Gross line cents:** `gross_cents = list_price_cents * quantity` (integer).
- **Net line cents:** `net_cents = (gross_cents * (100 - discount_percent) + 50) // 100`
  (integer half-away-from-zero rounding; matches `MidpointRounding.AwayFromZero`
  in `QuoteCalculator.cs`). Never use SQLite floating-point `ROUND()` or
  Python's banker's rounding `round()`.
- **Discount leakage cents:** `discount_cents = gross_cents - net_cents`.

## 2. Customer Revenue Scope

Never report an ambiguous "customer revenue" number. Always report both:

- **Direct account revenue:** Sum of `net_cents` for orders where
  `orders.customer_id = <customer_id>`.
- **Household rollup revenue:** Sum of `net_cents` for orders belonging to
  `<customer_id>` plus all distinct descendants via `parent_customer_id`
  (recursive CTE, up to 3 levels, deduplicated).

## 3. Discount Leakage by Category

- Sum of `discount_cents` grouped by `products.category` for the requested
  calendar year (`order_date BETWEEN 'YYYY-01-01' AND 'YYYY-12-31'`).

## 4. Forecasting Governance

- Aggregate monthly `net_cents` (`YYYY-MM`) from the governed line calculation.
- Strict time-based holdout: train on `2024-01 .. 2026-06` (30 months), evaluate
  on `2026-07 .. 2026-12` (6 months).
- Benchmark every forecasting model against a **seasonal-naive baseline**
  (`y_hat(t) = y(t - 12)`).
- Always report holdout **WAPE** (`sum(|actual - pred|) / sum(actual)`) and
  **MAE** alongside the Q1 2027 (`2027-01 .. 2027-03`) forecast. If a more
  complex model does not beat the seasonal-naive baseline, state that explicitly
  and fall back to the simpler baseline.
