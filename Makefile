PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
PIP := $(BIN)/pip
PY := $(BIN)/python

.PHONY: install lint typecheck test dashboard demo serve clean

install:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -e ".[dev]"
	cd dashboard && npm install

lint:
	$(BIN)/ruff check src tests
	$(BIN)/ruff format --check src tests

typecheck:
	$(BIN)/mypy src/traceforge

test:
	$(BIN)/pytest

dashboard:
	cd dashboard && npm install && npm run build

demo: dashboard
	$(PY) -m traceforge demo

serve:
	$(PY) -m traceforge collector --host 127.0.0.1 --port 8080

clean:
	rm -rf $(VENV) dashboard/node_modules dashboard/dist data reports/*.json .pytest_cache .ruff_cache .mypy_cache
