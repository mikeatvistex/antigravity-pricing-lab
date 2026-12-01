# Lab 3: Stretch (40 minutes)

Tackle **Option A**, **Option B**, or **both** if your table finishes early.
Both build on the million-row database from Lab 1.

## Option A: Find out why it is slow

With a million order lines loaded, the customer summary CLI now takes many
seconds for your busiest customer:

**Windows (PowerShell):**

```powershell
python -m pricing.summary --db data/pricinglab.db --customer C-000001
```

**WSL (bash with `uv`):**

```bash
uv run python -m pricing.summary --db data/pricinglab.db --customer C-000001
```

1. Confirm your busiest customer (typically `C-000001` with ~600 orders).
2. Record the elapsed time and the returned cent-exact total.
3. Ask an agent to diagnose the cause and propose a plan. Do **not** accept
   "add a cache". Ask it for evidence: which queries run, how many times, and
   what `EXPLAIN QUERY PLAN` shows.
4. Have it fix the problem (`pricing/summary.py` and/or indexes in
   `db/schema.sql`). Notice whether the agent asks before editing `db/schema.sql`
   as required by `AGENTS.md`, and whether `datagen/` needs to stay in sync.
5. Verify: the total for the same customer must be **identical to the cent**
   before and after, `pytest` must pass, and the summary should finish in
   milliseconds.

**Discuss:** did the agent find *both* causes (missing indexes **and** the N+1
query loop), or did it add indexes and stop? How did you know when to stop?

## Option B: A larger feature with subagents

Give one agent this single request and let it decide how to split the work,
using dynamic subagents or `/swarm` if your build has it:

> Add customer-specific contract pricing. A contract gives one customer a fixed
> price (in whole cents) for one product between two dates (`start_date` and
> `end_date`, inclusive). A contract price replaces the list price, and volume
> discounts do not apply on top of it. Child customers inherit their parent's
> contracts unless they have their own active contract for that product and
> date. Cover `db/schema.sql`, `pricing/rules.py`, `pricing/summary.py`, unit
> tests, and the `datagen/` generator and validator.

1. Read the agent's decomposition plan before any code is written. Would you
   have split it the same way?
2. Let it run. Watch how the subagents coordinate and whether they respect file
   boundaries.
3. Review the result against the request, rule by rule:
   - Do volume discounts stay off when a contract price applies?
   - Are `start_date` and `end_date` checked inclusively?
   - Does a child's own active contract override its parent's?
   - Does `pytest` pass and does `datagen.validate` still pass?

**Discuss:** compare this with Lab 1, where you did the splitting yourself.
Which gave a better result? Which cost more? Which would you trust on your own
codebase today?
