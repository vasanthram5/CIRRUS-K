.PHONY: install lint typecheck test benchmark

install:
	python -m pip install -e ".[dev]"

lint:
	ruff check app tests benchmarks

typecheck:
	mypy app

test:
	pytest

benchmark:
	python -m benchmarks.run --candidates 100 --seed 2026 --output benchmark-results/latest.json

