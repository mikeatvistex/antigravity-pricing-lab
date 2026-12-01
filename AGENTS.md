# Workspace Rules

- **Language & standard library:** All project code (`pricing/`, `datagen/`, `analytics/`, `tests/`) is Python 3.12+. Use only the Python standard library for generators and analytics (no `Faker` or third-party data libraries; `pytest` is used for tests).
- **Schema is the source of truth:** `db/schema.sql` defines the SQLite database schema. Never modify `db/schema.sql` without asking first.
- **Deterministic generation:** All randomness in `datagen/` must come from a single integer seed passed on the command line, using SHA-256 per-module RNG derivation (`make_rng(seed, namespace)`). Never use Python's salted built-in `hash()` or unsorted `set` iteration.
- **Whole-cent money & no committed data:** Store all monetary values as whole cents (`int`). Never commit generated data (`data/` and `*.db` are ignored by Git).
- **File ownership:** When working on an assigned task or branch, modify only the files explicitly assigned to you. Follow `datagen/CONTRACT.md` and `analytics/METRICS.md` for all shared interfaces and formulas.
- **Python execution (WSL):** Run Python tooling and tests through `uv run` using the repository's `.venv` (e.g., `uv run pytest`, `uv run python -m datagen ...`).

## Dynamic Financial Analysis Governance

When answering **any** ad-hoc financial, pricing, or margin question against `data/price_opt.db`:

1. **Use the governed semantic layer only:** Execute queries via `analytics.governed_query --db data/price_opt.db --sql "..."` against `v_governed_sales` or `v_product_governed_constraints`, or use `analytics.governed_query --bridge --where "..."` for any Year 1 → Year 2 bridge slice. **Never** compute margin directly from raw `order_lines`.
2. **Canonical Net Margin:** Always report Net Margin (`net_margin_cents = Net - COGS - CTS`), never Gross Margin alone.
3. **Mandatory Audit Trail:** Every financial answer must include the exact governed SQL/CLI invocation used, the `[AUDIT]` row count and elapsed time, and exact cent-level totals.
4. **Automatic Escalation:** Whenever a constrained price sits below `y2_unit_total_cost_cents` (`underwater_at_p1 = 1` or `competitor_below_cost = 1`), explicitly emit a `[PRICING COMMITTEE ESCALATION]` warning.
5. **No invented metrics:** If a question asks for a metric not defined in `analytics/METRICS.md` or the governed views, refuse to guess and ask for a contract definition first.
