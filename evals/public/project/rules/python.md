# Python rules

- Type hints on every public function.
- No mutable default arguments.
- Catch the narrowest exception that fits; never `except Exception` in library code.
- A test asserts behaviour, not that the code ran.
