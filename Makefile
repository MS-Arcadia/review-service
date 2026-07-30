# Arcadia review service.
#
#   make install   create .venv and install everything
#   make test      run the tests (no database or broker needed)
#   make lint      ruff check plus format check
#   make docker    build the image
#   make run       run locally against the infra stack
#
# The image is built here, not in the infra repository: how a service is built is
# that service's business.

SERVICE  := review-service
IMAGE    := arcadia/$(SERVICE)
VERSION  ?= local
VENV     := .venv
PY       := $(VENV)/bin/python
PIP      := $(VENV)/bin/pip
RUFF     := $(VENV)/bin/ruff
PYTEST   := $(VENV)/bin/pytest

.DEFAULT_GOAL := help
.PHONY: help install test cover lint fmt run docker clean

help: ## Show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install: ## Create the virtualenv and install dependencies
	python3 -m venv $(VENV)
	$(PIP) install --quiet --upgrade pip
	$(PIP) install --quiet -r requirements-dev.txt
	@echo "installed"

test: ## Run the tests (no database or broker needed)
	$(PYTEST) src/tests/ -v

cover: ## Run the tests with a coverage report
	$(PYTEST) src/tests/ --cov=src --cov-report=term-missing

lint: ## ruff check plus format check
	$(RUFF) check src/
	$(RUFF) format --check src/

fmt: ## Format the code
	$(RUFF) format src/
	$(RUFF) check --fix src/

run: ## Run locally against the infra stack
	$(PY) -m uvicorn src.main:app --reload --port 8088

docker: ## Build the image
	docker build --build-arg VERSION=$(VERSION) -t $(IMAGE):$(VERSION) .
	@echo "built $(IMAGE):$(VERSION)"

clean: ## Remove the virtualenv and caches
	rm -rf $(VENV) .pytest_cache .ruff_cache htmlcov .coverage
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
