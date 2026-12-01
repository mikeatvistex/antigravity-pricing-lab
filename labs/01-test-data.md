# Lab 1: Parallel agents build a 1M-order price-optimization dataset (70 minutes)

**Goal:** split a large synthetic data job across four agents working at the
same time, and make their separate pieces fit together cleanly.

You need a realistic two-year B2B Price Optimization database: **1,000,000
orders** (~**4,000,000 order lines**), 5,000 products, 50,000 customers, competitor
prices, prioritized business constraints, and embedded price-elasticity and
inflation signals that anyone in the room can regenerate identically.

**The rule that makes this work:** agents write generator *code*. They do not
write the rows. A model emitting millions of rows is slow, expensive and
different every time. A seeded, batched generator is fast, free to re-run and
identical on every laptop.

## Part A: Set the rules (10 min)

Left alone, agents will pick their own libraries and conventions. Give them
standing rules so every agent starts from the same place.

Create `AGENTS.md` in the repository root (Antigravity reads it automatically)
with rules such as:

- All project code (`datagen/`, `analytics/`, `tests/`) is Python 3.12+ using the standard library for generators (no Faker).
- `db/schema.sql` is the source of truth. Never change it without asking.
- Generators are deterministic: all randomness comes from one integer seed passed on the command line, using SHA-256 per-module RNG derivation.
- Money is stored as whole cents (`int`). Never commit generated data (`data/` is ignored by Git).
- Each agent changes only the files it has been assigned.
- *(WSL only)* Run Python tooling and tests through `uv run` using the repo's `.venv`.

## Part B: Agree the contract (10 min)

Parallel agents can only fit together if they build to the same specification.
Ask one agent to write `datagen/CONTRACT.md` from `db/schema.sql` and the targets
below. Review it carefully. Every other agent will rely on it.

| Table | Rows | Notes |
| --- | --- | --- |
| `products` | 5,000 | IDs `P-00001`..`P-05000`. Base cost $50–$100 USD (`5000–10000` cents), list price `20%–40%` above cost, ground-truth `true_ped` (`-0.45` to `-2.40`). `revenue_class` and `margin_class` derived from 2-year sales percentiles (95th / 85th / 75th / 50th / <50th). |
| `customers` | 50,000 | IDs `C-000001`..`C-050000`. Customer discount `5.0%–8.0%`, assigned across all 5 PED sensitivity classes (`Loyal`, `Friendly`, `Stable`, `Watchful`, `Fast Reactive`). |
| `competitor_prices` | 5,000 | One primary competitor per product, randomly distributed ±$2–$5 USD (`±200–500` cents) around the product's last net sales price. |
| `margin_constraints` | 5 | Min margin floors: `Premium >= 25%`, `Superior >= 20%`, `Luxury >= 15%`, `Standard >= 10%`, `Value >= 8%`. |
| `revenue_constraints` | 5 | Min revenue growth floor: `>= 5%` across all 5 revenue classes (`Very High`, `High`, `Average`, `Medium`, `Low`). |
| `competitor_constraints` | 25 | Competitor price delta by class: `Premium -1%`, `Superior -2%`, `Luxury -3%`, `Standard +4%`, `Value +5%`. |
| `constraint_priorities` | 3 | Priority `1`: Competitor Constraint, Priority `2`: Margin Constraints, Priority `3`: Revenue Constraints. |
| `orders` | 1,000,000 | IDs `O-0000001`..`O-1000000`. Two-year timeline (`2025-01-01`..`2026-12-31`) with organic YoY volume growth and B2B monthly/weekday seasonality. |
| `order_lines` | ~4,000,000 | Average 4 lines per order (1–7 lines, 1-based `line_number`). Includes `qty`, `uom`, `currency`, `unit_cost_cents`, `list_price_cents`, `discount_amount_cents`, `net_sale_amount_cents`, `cogs_cents`, and `cts_cents`. |

Signals and accounting rules the data must contain on purpose:

- **Historical price variation + PED response:** Transaction list prices vary around baseline (`0.85x–1.15x`) and `qty` responds to price using `true_ped` scaled by customer sensitivity, so historical log-log regression recovers real elasticities.
- **Year-2 inflation & price adjustment:** Year 2 (`2026`) applies `3%–6%` unit cost inflation and `2%–5%` list price adjustment so Year 1 → Year 2 Price-Volume-Margin bridges show real inflation effects.
- **Exact line accounting identity:** `net_sale_amount_cents == list_price_cents * qty - discount_amount_cents` and `cogs_cents == unit_cost_cents * qty` on every row.
- **Explicit CTS (Cost-to-Serve) rule:** Fix a deterministic CTS formula in the contract (e.g., `3%` of `cogs_cents` + $1.50 per line) so downstream margin analysis is unambiguous.
- **Combinatorial names at scale (no Faker, no `#00021` suffixes):** Generate 100% unique, realistic B2B customer and product names using pure-stdlib Cartesian word lists traversed with a seeded coprime stride—for example, `60` brand roots × `45` industry terms × `25` regions × `15` corporate suffixes (`1,012,500` unique customer names for `50,000` rows) and `25 × 25 × 20 × 8` (`100,000` unique product names for `5,000` rows)—with deterministic accented, apostrophe, and non-Latin international names mixed in.
- **Batched streaming inserts:** Insert `orders` and `order_lines` in batches (e.g., 50,000 orders at a time) so 1M orders / ~4M lines loads cleanly in under a minute without exhausting RAM.

The contract must also fix: the seed (`20261129`), the command line
(`python -m datagen --db data/price_opt.db --seed 20261129 [--scale 1.0]`),
which module each agent owns, and the function each module exposes to the others.

Commit `AGENTS.md` and `datagen/CONTRACT.md` to your branch before you go on.

## Part C: Dispatch four agents at once (25 min)

Start four agents in parallel, each in its own worktree or branch so they
cannot overwrite each other. Give each one the contract and one assignment.

| Agent | Branch | Owns | Assignment |
| --- | --- | --- | --- |
| A | `datagen-masters` | `datagen/masters.py` | 5,000 products, 50,000 customers, and prioritized business constraint tables |
| B | `datagen-sales` | `datagen/sales.py` | Streaming batch generator for 1M orders and ~4M order lines with PED demand response, seasonality, and Year-2 inflation |
| C | `datagen-cli` | `datagen/derived.py`, `datagen/__main__.py`, `datagen/__init__.py` | Post-load derivation of Revenue/Margin classifications and ±$2–$5 competitor prices, plus the CLI entry point |
| D | `datagen-validate` | `datagen/validate.py`, `datagen/test_validate.py` | Validator checking row counts, FKs, cost/list/discount/competitor bounds, derived classifications, 2-year coverage, and line accounting identities |

While they work, watch all four. Notice which ones ask questions, which ones
make assumptions, and which ones stray outside their assigned files.

## Part D: Integrate (20 min)

1. Merge the four branches together. Resolve anything that conflicts.
2. Run a fast smoke check at `--scale 0.005` (5,000 orders), then generate and
   validate the full 1,000,000-order database:

   **Windows (PowerShell):**

   ```powershell
   .venv\Scripts\Activate.ps1
   python -m datagen --db data/price_opt.db --seed 20261129 --scale 1.0
   python -m datagen.validate --db data/price_opt.db --scale 1.0
   pytest datagen/
   ```

   **WSL (bash with `uv`):**

   ```bash
   uv run python -m datagen --db data/price_opt.db --seed 20261129 --scale 1.0
   uv run python -m datagen.validate --db data/price_opt.db --scale 1.0
   uv run pytest datagen/
   ```

3. Expect the validator to fail the first time. Give the failure to an agent and
   have it find which module broke the contract. Fix and re-run.
4. Compare your row counts and checksum with a neighbour's. They should match.

## Part E: Verify the embedded pricing signals (5 min)

Ask an agent to run a quick SQL sanity check on `data/price_opt.db` confirming:

- Every product has both a `revenue_class` and `margin_class`, and all 5 tiers
  are represented in each.
- Year 2 (`2026`) average `unit_cost_cents` is `3%–6%` higher than Year 1
  (`2025`), confirming the inflation signal needed for Lab 2.

## Discuss at your table

- How much of the integration trouble traced back to gaps in the contract
  (for example, CTS formulas or percentile cutoffs)?
- What did the validator catch that you would not have caught by reading code?
- Four agents at once: how did reviewing parallel work compare with a single chat?
