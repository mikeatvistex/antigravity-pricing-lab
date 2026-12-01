# antigravity-pricing-lab

Starter repository for a three-hour, hands-on lab on agentic development with
Google Antigravity 2.0. You will direct parallel agents to generate a large
synthetic dataset, see why grounding and governance matter for financial
analysis, and tackle performance or multi-agent stretch challenges.

The domain is a B2B order-pricing dataset in SQLite: customers (with 3-level
hierarchies), products, volume discount tiers, and order history.

## What is here

| Path | Contents |
| --- | --- |
| `db/schema.sql` | The SQLite database schema. Single source of truth for all tooling and generators. |
| `pricing/` | Canonical Python pricing rules (`rules.py`), sample DB seeder, and customer summary CLI (`summary.py`). |
| `tests/` | `pytest` unit tests for the pricing rules and summary CLI. |
| `datagen/` | Empty home for the Python data generators you build in Lab 1. |
| `labs/` | The lab task cards. Start with `labs/00-setup.md`. |

## Prerequisites

- **Google Antigravity 2.0** (v2.24.0+ if using WSL) linked to the workshop Google Cloud project
- **Git**
- **Windows (PowerShell):** Python 3.12 or later
- **WSL (Ubuntu/Debian):** `uv` (manages Python 3.12 and `.venv`)

## Run it

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r datagen/requirements.txt
pytest
python -m pricing.summary --db data/pricinglab.db --health --customer C-000002
```

**WSL (bash with `uv`):**

```bash
uv venv --python 3.12
uv pip install -r datagen/requirements.txt
uv run pytest
uv run python -m pricing.summary --db data/pricinglab.db --health --customer C-000002
```

On first run, `pricing.summary` creates `data/pricinglab.db` from `db/schema.sql`
and inserts a few sample rows.

## Pricing rules

- Prices are stored as whole cents (`int`).
- Each product belongs to a category, and each category has volume discount tiers.
- A line earns the discount of the highest tier whose minimum quantity it reaches
  (`quantity >= min_quantity`). With Hardware tiers of 10, 50 and 100 units, an
  order of 50 units earns the 50-unit tier.
- Line total = list price x quantity, less the discount, rounded to the nearest cent
  (halves round away from zero: `(gross * (100 - percent) + 50) // 100`).

## The labs

1. `labs/00-setup.md`: pre-work and smoke test
2. `labs/01-test-data.md`: parallel agents build a million-row dataset (70 min)
3. `labs/02-governed-analytics.md`: grounded & governed financial analysis (40 min)
4. `labs/03-stretch.md`: performance diagnosis and/or contract pricing with subagents (40 min)
