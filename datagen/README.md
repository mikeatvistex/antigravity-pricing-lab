# datagen

Python data generators for the PricingLab database. This folder is empty on
purpose: you build its contents with agents in Lab 2 (`labs/02-test-data.md`).

By the end of Lab 2 it should hold:

- `CONTRACT.md`: the agreed specification every generator follows
- `customers.py`, `products.py`, `orders.py`: one generator module per agent
- `__main__.py`: the command-line entry point
- `validate.py` and its tests: checks a generated database against the contract

`requirements.txt` lists the two packages you are expected to need. SQLite
support is in the Python standard library.
