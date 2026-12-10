# Contributing

1. Use Python 3.11+ and install `python -m pip install -e ".[dev]"`.
2. Keep scheduling decisions and state transitions covered by focused deterministic tests.
3. Run `ruff check app tests benchmarks`, `mypy app`, and `pytest`.
4. Do not commit `.env`, credentials, generated database files, local artifacts, or measured benchmark outputs unless requested.
5. Update the relevant architecture/API/deployment documentation for behavior changes.
6. Infrastructure changes must keep secrets external and explain any required cloud permissions.

