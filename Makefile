PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
PIP := $(BIN)/pip
PY := $(BIN)/python

.PHONY: help install lint typecheck test dashboard demo serve bench load clean

help:
	@echo "make demo       Build the dashboard, seed reference traces, and leave the console up."
	@echo "                The published baseline in reports/v1 is not rewritten."
	@echo "make test       Run pytest with the coverage gate and dashboard unit tests."
	@echo "make lint       Run Ruff and dashboard ESLint."
	@echo "make typecheck  Run mypy and tsc."

install:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -e ".[dev]"
	cd dashboard && npm install

lint:
	$(BIN)/ruff check src tests
	$(BIN)/ruff format --check src tests
	cd dashboard && npm run lint

typecheck:
	$(BIN)/mypy src/traceforge
	cd dashboard && npx tsc --noEmit

test:
	$(BIN)/pytest --cov=traceforge --cov-fail-under=85
	cd dashboard && npm test

dashboard:
	cd dashboard && npm install && npm run build

demo: dashboard
	$(PY) -m traceforge demo --keep

serve:
	$(PY) -m traceforge collector --host 127.0.0.1 --port 8080

bench:
	$(PY) scripts/bench_sdk.py

load:
	$(BIN)/locust -f scripts/locustfile.py --headless -u 20 -r 10 -t 20s --host http://127.0.0.1:8080 --only-summary

clean:
	rm -rf $(VENV) dashboard/node_modules dashboard/dist data .pytest_cache .ruff_cache .mypy_cache .coverage
