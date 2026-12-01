# Lab 2: Grounded & governed financial analysis (40 minutes)

**Goal:** experience firsthand why "just asking an LLM for insights on your data"
fails for pricing optimization and financial reporting—and see how a metric
contract and tested analytics layer turn confident guesses into auditable answers.

You already have a 1,000,000-order (~4,000,000-line) Price Optimization database
in `data/price_opt.db` from Lab 1. A stakeholder walks up and asks: *"Why build
a governed pricing or reporting solution when we can just point an AI agent at
the database and ask?"*

This lab tests that claim directly across four real executive pricing use cases.

## Part A: Ask an ungoverned agent (10 min)

Start a **new conversation** in Antigravity. Do **not** give it any extra
accounting or priority definitions—just ask these three executive questions
against `data/price_opt.db`:

> Using `data/price_opt.db`, answer three questions for our executive pricing review:
>
> 1. What was our total 2026 margin (dollars and %), and what drove the change
>    from 2025 to 2026 (Volume, Price, and Cost Inflation)?
> 2. What is the optimal price for `P-00001` and `P-00002` given historical
>    price elasticity of demand (PED)?
> 3. What is the optimal constrained price for `P-00002` when applying our
>    business constraints?

Write your numbers on your table's sheet (or the room whiteboard) and compare
them with a neighbouring table:

- Did every table include **CTS (Cost-to-Serve)** in margin, or did some report
  Gross Margin (`Net - COGS`) instead of Net Margin (`Net - COGS - CTS`)?
  *(Omitting CTS overstates margin by more than 2.5% of revenue!)*
- Do your Year 1 → Year 2 bridge components (`Volume + Price + Cost Inflation + CTS`)
  add up to the **exact cent** difference between 2025 and 2026?
- When Competitor Constraint (Priority 1) conflicted with Margin Constraint
  (Priority 2) on `P-00002`, did every agent resolve the conflict the same way?

## Part B: Define the metric contract (10 min)

Just as `datagen/CONTRACT.md` aligned four parallel agents, financial analysis
needs a **semantic contract** so every query and agent computes the same truth.

Ask an agent to create `analytics/METRICS.md` fixing these definitions:

1. **Net Margin (exact cents):** Always deduct both COGS and CTS:
   - `net_margin_cents = net_sale_amount_cents - cogs_cents - cts_cents`
   - Never confuse Gross Margin (`Net - COGS`) with Net Margin (`Net - COGS - CTS`).
2. **Use Case 1 — Constraint Effectiveness (Priority `1 > 2 > 3`):**
   - **Priority 1 (Competitor Constraint):** Enforce `competitor_constraints.delta_pct`
     around `competitor_prices.competitor_price_cents`.
   - **Priority 2 (Margin Floor):** Minimum unit price satisfying
     `(P - unit_cost - unit_cts) / P >= min_margin_pct / 100`. If Priority 2
     conflicts with Priority 1, **Priority 1 wins** and the override is logged.
   - **Priority 3 (Revenue Growth >= 5%):** Apply inside the Priority 1 ∩ 2
     range; relax explicitly if infeasible.
3. **Use Case 2 — Historical PED Regression:**
   - Fit log-log OLS (`ln(qty) = a + b * ln(unit_net_price)`) per product over
     historical lines to estimate `PED = b`, classify elasticity, and find the
     unconstrained profit-maximizing price `P*`.
4. **Use Case 3 — Constrained Optimal Price:**
   - Clamp Use Case 2's unconstrained `P*` into Use Case 1's effective range
     `[eff_min, eff_max]` and report projected revenue and margin impact.
5. **Use Case 4 — Year 1 (2025) → Year 2 (2026) Bridge:**
   - Per-product exact Laspeyres/Paasche decomposition summed across all 5,000 SKUs:
     - **Revenue Bridge:** `Y1 + Volume + Price == Y2` (exact to the cent).
     - **Net Margin Bridge:** `Y1 + Volume + Price + Cost Inflation + CTS == Y2` (exact to the cent).

## Part C: Build and verify the governed analytics layer (20 min)

Ask an agent to build a deterministic Python package under `analytics/`
implementing `analytics/METRICS.md`:

- `analytics/price_optimization.py`: runs Use Cases 1–4 in SQL + Python over
  all 5,000 products and 4,000,000 lines cleanly in seconds.
- `analytics/test_price_optimization.py`: unit tests proving:
  - empirical PED regression recovers `true_ped` within tight bounds,
  - constrained optimal prices always sit inside `[eff_min, eff_max]`,
  - Revenue and Net Margin bridges reconcile to the **exact cent**.

Run the tests and the governed report:

**Windows (PowerShell):**

```powershell
pytest analytics/
python -m analytics.price_optimization --db data/price_opt.db --top 10
```

**WSL (bash with `uv`):**

```bash
uv run pytest analytics/
uv run python -m analytics.price_optimization --db data/price_opt.db --top 10
```

Compare your governed numbers with neighbouring tables (using the same Lab 1
seed). Every table should now get **identical cent-exact bridge totals** and
identical constrained optimal prices.

## Discuss at your table

- In Part A, how confident did the ungoverned agent sound when it omitted CTS
  or picked a different constraint priority?
- Which failure mode would be hardest to catch in a real pricing committee
  review: missing CTS, non-reconciling bridge math, or silent constraint
  overrides?
- In your own organisation, where should the LLM sit—generating ad-hoc numbers
  directly from raw tables, or orchestrating a governed, tested metric layer?
