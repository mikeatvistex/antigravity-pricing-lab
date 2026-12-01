# datagen

Python data generators for the PricingLab SQLite database. This folder is empty
on purpose: you build its contents with parallel agents in Lab 1
(`labs/01-test-data.md`).

By the end of Lab 1 it should hold:

- `CONTRACT.md`: the agreed specification every generator follows
- `customers.py`, `products.py`, `orders.py`: one generator module per agent
- `__main__.py`: the command-line entry point
- `validate.py` and its tests: checks a generated database against the contract

`requirements.txt` lists the Python packages used across the labs. SQLite
support is built into the Python standard library.
