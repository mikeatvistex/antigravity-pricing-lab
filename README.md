# antigravity-pricing-lab

Starter repository for a three-hour, hands-on lab on agentic development with
Google Antigravity 2.0. You will direct parallel agents to generate a
two-year, **1,000,000-order (~4,000,000-line)** B2B Price Optimization dataset,
experience why grounding and governance are essential for financial analysis,
and tackle performance and multi-agent stretch challenges.

The domain is a B2B Price Optimization & Revenue Management database in SQLite:
5,000 products, 50,000 customers, competitor prices, prioritized business
constraints (Competitor → Margin → Revenue Growth), and two years of orders
with embedded price elasticity (PED) and cost inflation.

## What is here

| Path | Contents |
| --- | --- |
| `db/schema.sql` | The Price Optimization SQLite schema. Single source of truth for all tooling and generators. |
| `pricing/` | Canonical line-accounting rules (`rules.py`), sample DB seeder (`sample_data.py`), and customer summary CLI (`summary.py`). |
| `tests/` | `pytest` unit tests for the starter pricing rules and summary CLI. |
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
python -m pricing.summary --db data/price_opt.db --health --customer C-000001
```

**WSL (bash with `uv`):**

```bash
uv venv --python 3.12
uv pip install -r datagen/requirements.txt
uv run pytest
uv run python -m pricing.summary --db data/price_opt.db --health --customer C-000001
```

On first run, `pricing.summary` creates `data/price_opt.db` from `db/schema.sql`
and inserts a 5-product / 5-customer sample dataset.

## Accounting & pricing rules

- All monetary values are stored as whole cents (`int`).
- `gross = list_price_cents * qty`
- `discount_amount_cents = (gross * discount_bp + 5000) // 10000` (half-away-from-zero)
- `net_sale_amount_cents = gross - discount_amount_cents`
- `cogs_cents = unit_cost_cents * qty`
- `cts_cents = (cogs_cents * 3 + 50) // 100 + 150` (Cost-to-Serve: 3% of COGS + $1.50 per line)
- `net_margin_cents = net_sale_amount_cents - cogs_cents - cts_cents`

## The labs

1. `labs/00-setup.md`: pre-work and smoke test
2. `labs/01-test-data.md`: parallel agents build a 1M-order (~4M-line) price-optimization dataset (70 min)
3. `labs/02-governed-analytics.md`: grounded & governed financial analysis — Use Cases 1–4 (40 min)
4. `labs/03-stretch.md`: performance diagnosis at 4M lines and/or contract pricing with subagents (40 min)
