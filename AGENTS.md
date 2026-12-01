# Workspace Rules

- **Languages:** Service code under `src/` and `tests/` is C# (.NET 10). Data generation and validation tooling under `datagen/` is Python (3.12+).
- **Schema is the source of truth:** `db/schema.sql` defines the database schema. Never modify `db/schema.sql` without asking first.
- **Deterministic data generation:** All randomness in `datagen/` must come from a single integer seed passed on the command line. Avoid floating-point arithmetic for money (use whole cents) and avoid nondeterministic ordering (such as iterating over Python `set`s without sorting).
- **Never commit generated data:** Keep generated databases under `data/` (which is ignored by Git). Never commit `.db` files or generated datasets.
- **File ownership:** When working on an assigned task or branch, modify only the files explicitly assigned to you. Follow `datagen/CONTRACT.md` for all shared interfaces, ID formats, and module boundaries.
- **Python execution (WSL):** Run Python commands and tests through `uv run` using the repository's `.venv` (e.g., `uv run python -m datagen ...`, `uv run pytest datagen/`).
