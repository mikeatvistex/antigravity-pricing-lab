# datagen

Python data generators for the PricingLab Price Optimization SQLite database.
This folder is empty on purpose: you build its contents with parallel agents in
Lab 1 (`labs/01-test-data.md`).

By the end of Lab 1 it should hold:

- `CONTRACT.md`: the agreed specification every generator follows
- `masters.py`, `sales.py`, `derived.py`: modular generators with combinatorial names and streaming batch inserts
- `__main__.py`: the command-line entry point (`--db`, `--seed`, `--scale`)
- `validate.py` and its tests: checks the finished database against the contract

`requirements.txt` lists the Python packages used across the labs. SQLite
support is built into the Python standard library.
