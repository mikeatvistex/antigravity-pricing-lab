# Workspace Rules

- **Language & standard library:** All project code (`pricing/`, `datagen/`, `analytics/`, `tests/`) is Python 3.12+. Use only the Python standard library for generators and analytics (no `Faker` or third-party data libraries; `pytest` is used for tests).
- **Schema is the source of truth:** `db/schema.sql` defines the SQLite database schema. Never modify `db/schema.sql` without asking first.
- **Deterministic generation:** All randomness in `datagen/` must come from a single integer seed passed on the command line, using SHA-256 per-module RNG derivation (`make_rng(seed, namespace)`). Never use Python's salted built-in `hash()` or unsorted `set` iteration.
- **Whole-cent money & no committed data:** Store all monetary values as whole cents (`int`). Never commit generated data (`data/` and `*.db` are ignored by Git).
- **File ownership:** When working on an assigned task or branch, modify only the files explicitly assigned to you. Follow `datagen/CONTRACT.md` and `analytics/METRICS.md` for all shared interfaces and formulas.
- **Python execution (WSL):** Run Python tooling and tests through `uv run` using the repository's `.venv` (e.g., `uv run pytest`, `uv run python -m datagen ...`).
