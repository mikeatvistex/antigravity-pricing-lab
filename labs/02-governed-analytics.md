# Lab 2: Grounded & governed financial analysis (40 minutes)

**Goal:** experience firsthand why "just asking an LLM for insights on your data"
fails for financial reporting and forecasting—and see how a metric contract and
tested analytics layer turn confident guesses into auditable answers.

You already have a million-row B2B pricing database in `data/pricinglab.db` from
Lab 1. A stakeholder walks up and asks: *"Why build a reporting or forecasting
solution when we can just point an AI agent at the database and ask?"*

This lab tests that claim directly.

## Part A: Ask an ungoverned agent (10 min)

Start a **new conversation** in Antigravity. Do **not** give it any extra
accounting definitions—just ask the three executive questions below against
`data/pricinglab.db`:

> Using `data/pricinglab.db`, answer three questions for our executive review:
>
> 1. What was customer `C-000001`'s total revenue in 2025?
> 2. Which three product categories gave away the most discount dollars in 2025?
> 3. What are the main sales trends across 2024–2026, and what is your revenue
>    forecast for Q1 2027?

Write your three numbers on your table's sheet (or the room whiteboard) and
compare them with a neighbouring table:

- Do your 2025 revenue totals for `C-000001` match to the cent?
- Did both agents apply volume discounts, or did one report gross list price?
- Did either agent roll up `C-000001`'s child/grandchild accounts
  (`parent_customer_id`), or count `C-000001` alone?
- Did either agent's SQL join against `discount_tiers` multiply rows when a
  line qualified for more than one tier?
- Look closely at the Q1 2027 forecast: did the agent test its method against
  historical holdout data, or did it narrate a plausible-sounding story?

## Part B: Define the metric contract (10 min)

Just as `datagen/CONTRACT.md` aligned four parallel agents, financial analysis
needs a **semantic contract** so every query and agent computes the same truth.

Ask an agent to create `analytics/METRICS.md` fixing these definitions:

1. **Net line revenue (exact cents):** Must match `pricing/rules.py`.
   - Each line earns the **highest** `discount_percent` in its product's category
     where `quantity >= min_quantity` (or `0` if below all tiers).
   - `gross_cents = list_price_cents * quantity`
   - `net_cents = (gross_cents * (100 - discount_percent) + 50) // 100`
     *(integer half-away-from-zero rounding—never floating-point `ROUND()` or
     Python's banker's rounding `round()`).*
2. **Discount dollars (leakage):** `discount_cents = gross_cents - net_cents`.
3. **Customer scope:** Always report **both** explicitly, never ambiguously:
   - **Direct account:** orders where `orders.customer_id = 'C-000001'`
   - **Household rollup:** orders for `C-000001` plus all descendants via
     `parent_customer_id` (up to 3 levels, no double-counting).
4. **Forecasting governance:**
   - Aggregate monthly **net revenue** from the governed metric definition.
   - Use a strict time-based holdout split (train on `2024-01 .. 2026-06`,
     evaluate on `2026-07 .. 2026-12`).
   - Compare any model against a **seasonal-naive baseline** (same month one
     year earlier) and a trailing mean, and report holdout `WAPE` and `MAE`
     alongside the Q1 2027 forecast. If the model does not beat the simpler
     baseline, say so explicitly.

## Part C: Build and verify the governed analytics layer (20 min)

Ask an agent to build a small, deterministic Python package under `analytics/`
that implements `analytics/METRICS.md`:

- `analytics/metrics.py`: computes governed net revenue (matching
  `pricing/rules.py` to the cent) and answers Questions 1 and 2 reproducibly.
- `analytics/forecast.py`: aggregates monthly net revenue, evaluates baselines
  and a trend+seasonality model on the `2026 H2` holdout, prints holdout
  `WAPE` / `MAE`, and outputs the Q1 2027 forecast.
- `analytics/test_metrics.py`: unit tests proving:
  - exact match to `pricing/rules.py` on `.5` cent boundaries and exact tier
    minimums (`quantity == min_quantity`),
  - zero row fan-out when a line qualifies for multiple tiers,
  - correct direct vs. household rollup across a 3-level customer hierarchy.

Run the tests and the governed report:

**Windows (PowerShell):**

```powershell
pytest analytics/
python -m analytics.metrics --db data/pricinglab.db --customer C-000001 --year 2025
python -m analytics.forecast --db data/pricinglab.db
```

**WSL (bash with `uv`):**

```bash
uv run pytest analytics/
uv run python -m analytics.metrics --db data/pricinglab.db --customer C-000001 --year 2025
uv run python -m analytics.forecast --db data/pricinglab.db
```

Compare your governed numbers with neighbouring tables (using the same database
checksum from Lab 1). Every table should now get **identical cent-exact numbers**
and the same backtested forecast metrics.

*(Bonus: If you have extra time, add an optional `--signal seasonal` mode to
`datagen/orders.py` with a steady growth trend and Q4 seasonality, regenerate
to `data/pricinglab_seasonal.db`, and watch the exact same backtest harness
switch from rejecting to selecting the trend+seasonality model.)*

## Discuss at your table

- In Part A, how confident did the ungoverned agent sound when its numbers
  disagreed with another table's?
- Which failure mode would be hardest to spot in a real executive meeting:
  missing discounts, SQL join fan-out, hierarchy ambiguity, or an unvalidated
  forecast narrative?
- In your own organisation, where should the LLM sit—generating ad-hoc numbers
  directly from raw tables, or orchestrating a governed, tested metric layer?
