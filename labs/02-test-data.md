# Lab 2: Parallel agents build a million-row dataset (70 minutes)

**Goal:** split a job across several agents working at the same time, and make
their separate pieces fit together.

The sample database has five customers. You need a realistic one: about a
million order lines, with awkward edge cases, that anyone in the room can
regenerate exactly.

**The rule that makes this work:** agents write generator *code*. They do not
write the rows. A model emitting a million rows is slow, expensive and different
every time. A seeded generator is fast, free to re-run and identical on every laptop.

## Part A: Set the rules (10 min)

Left alone, agents will pick their own language and conventions. Give them
standing rules so every agent starts from the same place.

Create `AGENTS.md` in the repository root (Antigravity reads it automatically)
with rules such as:

- Service code under `src/` and `tests/` is C#. Data tooling under `datagen/` is Python.
- `db/schema.sql` is the source of truth. Never change it without asking.
- Generators are deterministic: all randomness comes from one seed passed on the command line.
- Never commit generated data. `data/` is ignored by Git.
- Each agent changes only the files it has been assigned.
- *(WSL only)* Run Python tooling and tests through `uv run` using the repo's `.venv`.

## Part B: Agree the contract (10 min)

Parallel agents can only fit together if they build to the same specification.
Ask one agent to write `datagen/CONTRACT.md` from `db/schema.sql` and the targets
below. Review it carefully. Every other agent will rely on it.

| Table | Rows | Notes |
| --- | --- | --- |
| customers | 50,000 | IDs C-000001 upward. Hierarchies up to 3 levels deep, no cycles. Some customers have no orders. |
| products | 5,000 | IDs P-00001 upward. About 12 categories. Include a few free items (0 cents) and a few very expensive ones. |
| discount_tiers | 2 to 4 per category | Strictly increasing minimum quantity and percentage within a category. |
| orders | 250,000 | IDs O-0000001 upward. Dates from 2024-01-01 to 2026-12-31. Skewed: 1% of customers place about 30% of orders. |
| order_lines | about 1,000,000 | Average 4 lines per order, line numbers start at 1. |

Edge cases the data must contain on purpose:

- Quantities exactly at a tier minimum, one below it and one above it
- Customer names with accents, apostrophes, non-Latin scripts and a few 200-character names
- Orders dated 2024-02-29
- At least one customer with more than 500 orders

The contract must also fix: the seed (`20261129`), the command line
(`python -m datagen --db data/pricinglab.db --seed 20261129`), which module each
agent owns, and the function each module exposes to the others.

Commit `AGENTS.md` and `CONTRACT.md` to `main` before you go on.

## Part C: Dispatch four agents at once (25 min)

Start four agents in parallel, each in its own worktree or branch so they
cannot overwrite each other. Give each one the contract and one assignment.

| Agent | Branch | Owns | Assignment |
| --- | --- | --- | --- |
| A | `datagen-customers` | `datagen/customers.py` | Customers and hierarchies |
| B | `datagen-products` | `datagen/products.py` | Products and discount tiers |
| C | `datagen-orders` | `datagen/orders.py`, `datagen/__main__.py` | Orders and lines, plus the command-line entry point that runs everything in one transaction |
| D | `datagen-validate` | `datagen/validate.py`, `datagen/test_validate.py` | A validator that checks the finished database against the contract |

The validator should check at least: row counts within 1% of target, every
foreign key resolves, IDs match their formats, line numbers are contiguous per
order, no hierarchy cycles, each listed edge case is present, and a checksum of
the whole database so two people can compare runs.

While they work, watch all four. Notice which ones ask questions, which ones
make assumptions, and which ones stray outside their assigned files.

## Part D: Integrate (20 min)

1. Merge the four branches into `main`. Resolve anything that conflicts.
2. Install dependencies and generate:

   **Windows (PowerShell):**

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r datagen/requirements.txt
   python -m datagen --db data/pricinglab.db --seed 20261129
   python -m datagen.validate --db data/pricinglab.db
   ```

   **WSL (bash with `uv`):**

   ```bash
   uv venv --python 3.12
   uv pip install -r datagen/requirements.txt
   uv run python -m datagen --db data/pricinglab.db --seed 20261129
   uv run python -m datagen.validate --db data/pricinglab.db
   ```

3. Expect the validator to fail the first time. Give the failure to an agent and
   have it find which module broke the contract. Fix and re-run.
4. Compare your checksum with a neighbour's. They should be identical.
5. Start the API and check `/health` shows the new counts.

## Part E: Let the data test the service (5 min)

Ask an agent to add a check that takes 200 order lines at tier boundaries from
the generated data, requests a quote for each from the running API, and compares
the discount with what the contract says it should be. If anyone skipped the
Lab 1 fix, this is where it shows.

## Discuss at your table

- How much of the integration trouble traced back to gaps in the contract?
- What did the validator catch that you would not have caught by reading code?
- Four agents at once: how did reviewing their work compare with Lab 1?
