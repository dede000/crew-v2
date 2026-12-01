# ledger

A small order and invoicing library. Python 3.12, standard library only.

- Money is always integer cents in `ledger.money.Money`. Never use float for an amount.
- Every public function has a test in `tests/`.
- Library code does not print and does not exit; it raises a specific exception.
- Writes to the orders file are atomic: write a temporary file, then `os.replace`.
- Anything shown in HTML is escaped with `html.escape`.
- Only a manager may refund more than the support limit.
