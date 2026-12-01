# Lab 3: Stretch (40 minutes)

Tackle **Option A**, **Option B**, or **both** if your table finishes early.
Both build on the 1,000,000-order (~4,000,000-line) database from Lab 1.

## Option A: Find out why it is slow

With 1,000,000 orders and ~4,000,000 order lines loaded, the customer summary CLI
now takes many seconds for a single customer:

**Windows (PowerShell):**

```powershell
python -m pricing.summary --db data/price_opt.db --customer C-000001
```

**WSL (bash with `uv`):**

```bash
uv run python -m pricing.summary --db data/price_opt.db --customer C-000001
```

1. Run `pricing.summary` for `C-000001` and record the elapsed time and exact
   net revenue and net margin totals.
2. Ask an agent to diagnose the cause and propose a plan. Do **not** accept
   "add a cache". Ask it for evidence: which queries run, how many times, and
   what `EXPLAIN QUERY PLAN` shows.
3. Have it fix **both** causes (`pricing/summary.py` N+1 query loop **and**
   missing indexes on `orders(customer_id)` and `order_lines(order_id)` in
   `db/schema.sql`). Notice whether the agent asks before editing `db/schema.sql`
   as required by `AGENTS.md`.
4. Verify: net revenue and net margin for `C-000001` must be **identical to the
   cent** before and after, `pytest` must pass, and the summary should finish
   in under a few milliseconds (thousands of times faster).

**Discuss:** did the agent find *both* causes (missing indexes **and** the N+1
query loop), or did it add indexes and stop? How did you know when to stop?

## Option B: A larger feature with subagents

Give one agent this single request and let it decide how to split the work,
using dynamic subagents or `/swarm` if your build has it:

> Add customer-specific contract pricing to the Price Optimization database. A
> contract gives one customer a fixed unit price (in whole cents) for one
> product (`material_id`) between two dates (`start_date` and `end_date`,
> inclusive). When an active contract exists, it replaces the list price and
> customer discount percentage does not apply on top of it. Cover
> `db/schema.sql`, `pricing/rules.py`, `pricing/summary.py`, unit tests,
> `datagen/` (generator and validator), and flag contracted lines in the
> Year 1 → Year 2 Bridge report.

1. Read the agent's decomposition plan before any code is written. Would you
   have split it the same way?
2. Let it run. Watch how the subagents coordinate and whether they respect file
   boundaries.
3. Review the result against the request, rule by rule:
   - Does customer discount stay off when a contract price applies?
   - Are `start_date` and `end_date` checked inclusively?
   - Does `pytest` pass and does `datagen.validate` still pass?

**Discuss:** compare this with Lab 1, where you did the splitting yourself.
Which gave a better result? Which cost more? Which would you trust on your own
codebase today?
