# antigravity-pricing-lab

Starter repository for a three-hour, hands-on lab on agentic development with
Google Antigravity 2.0. You will direct agents to fix a bug, generate a large
synthetic dataset in parallel, and diagnose a performance problem.

The code is a small B2B order-pricing service: customers, products, volume
discount tiers, quotes and order history.

## What is here

| Path | Contents |
| --- | --- |
| `src/PricingLab.Core` | Pricing rules: discount tiers and quote calculation. No dependencies. |
| `src/PricingLab.Api` | ASP.NET Core minimal API over a SQLite file. |
| `tests/PricingLab.Tests` | xUnit tests for the pricing rules. |
| `db/schema.sql` | The database schema. Single source of truth for the API and the data generators. |
| `datagen/` | Empty home for the Python data generators you build in Lab 2. |
| `labs/` | The lab task cards. Start with `labs/00-setup.md`. |

## Prerequisites

- Windows 10 or 11 with Google Antigravity 2.0 installed and linked to the workshop Google Cloud project
- .NET 10 SDK
- Git
- Python 3.12 or later (Lab 2 only)

## Run it

```powershell
dotnet build
dotnet test
dotnet run --project src/PricingLab.Api
```

The API listens on http://localhost:5080. On first start it creates
`data/pricinglab.db` and inserts a few sample rows.

```powershell
Invoke-RestMethod http://localhost:5080/health
Invoke-RestMethod http://localhost:5080/products
Invoke-RestMethod http://localhost:5080/quotes -Method Post -ContentType 'application/json' -Body '{"customerId":"C-000002","lines":[{"sku":"P-00001","quantity":4}]}'
Invoke-RestMethod http://localhost:5080/customers/C-000002/summary
```

To use a different database file, set the `Database__Path` environment variable.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Database location and row counts |
| GET | `/customers?skip=&take=` | Page through customers |
| GET | `/products?skip=&take=` | Page through products |
| POST | `/quotes` | Price a set of lines for a customer |
| GET | `/customers/{id}/summary` | Order count and total order value for a customer |

## Pricing rules

- Prices are whole cents.
- Each product belongs to a category, and each category has volume discount tiers.
- A line earns the discount of the highest tier whose minimum quantity it reaches.
  With Hardware tiers of 10, 50 and 100 units, an order of 50 units earns the 50-unit tier.
- Line total = list price x quantity, less the discount, rounded to the nearest cent
  (halves round away from zero).

## The labs

1. `labs/00-setup.md`: pre-work and smoke test
2. `labs/01-bug-fix.md`: one agent, one bug, a careful review (40 min)
3. `labs/02-test-data.md`: parallel agents build a million-row dataset (70 min)
4. `labs/02b-governed-analytics.md`: grounded & governed financial analysis (30 min)
5. `labs/03-stretch.md`: performance diagnosis, or a larger feature with subagents (30 min)
