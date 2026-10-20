UV ?= uv

.PHONY: bootstrap lint test schemas example parallel-example software-profile-example agent-task-example delivery-example build
bootstrap:
	$(UV) sync --locked

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .
	$(UV) run --locked mypy src

test:
	$(UV) run --locked pytest -q

schemas:
	$(UV) run --locked cordis schemas

example:
	$(UV) run --locked python examples/software/run.py

parallel-example:
	$(UV) run --locked python examples/parallel/run.py

software-profile-example:
	$(UV) run --locked python examples/profiles/run.py software

agent-task-example:
	$(UV) run --locked python examples/agents/run.py

delivery-example:
	$(UV) run --locked python examples/delivery/run.py --output-dir /tmp/cordis-delivery-example

build:
	$(UV) build

.PHONY: eval-offline eval-promptfoo
# Offline reference experiments have no vendor, network, token or paid model dependency.
eval-offline:
	.venv/bin/python -m evaluations.baseline --output evaluations/results/baseline.json
	.venv/bin/python -m evaluations.model_routing

eval-promptfoo:
	@test -n "$(PROMPTFOO_BIN)" && test -x "$(PROMPTFOO_BIN)" || { echo 'Set PROMPTFOO_BIN to an explicitly installed and audited executable'; exit 2; }
	.venv/bin/python -m evaluations.generate_promptfoo
	cd evaluations && PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_CONFIG_DIR="$(CURDIR)/evaluations/.promptfoo" "$(PROMPTFOO_BIN)" eval --config promptfooconfig.yaml --no-cache --max-concurrency 1 --output results/promptfoo.json

.PHONY: lint-capabilities test-capabilities test-capability-sandbox
lint-capabilities:
	.venv/bin/ruff check src/cordis/capabilities tests/capabilities examples/capabilities
	.venv/bin/mypy src/cordis/capabilities/*.py
test-capabilities:
	.venv/bin/python -m pytest tests/capabilities tests/unit/test_capability_policy.py -m 'not sandbox' -q
test-capability-sandbox:
	@test -n "$(CAPABILITY_TEST_IMAGE)" || { echo 'Set CAPABILITY_TEST_IMAGE to an inspected local sha256 image ID'; exit 2; }
	CAPABILITY_TEST_IMAGE="$(CAPABILITY_TEST_IMAGE)" .venv/bin/python -m pytest tests/capabilities/test_sandbox.py -q
