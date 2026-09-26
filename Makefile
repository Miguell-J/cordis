UV ?= uv

.PHONY: bootstrap lint test schemas example parallel-example build
bootstrap:
	$(UV) sync --locked

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .
	$(UV) run --locked mypy src

test:
	$(UV) run --locked pytest -q

schemas:
	$(UV) run --locked codex-orchestrator schemas

example:
	$(UV) run --locked python examples/software/run.py

parallel-example:
	$(UV) run --locked python examples/parallel/run.py

build:
	$(UV) build
