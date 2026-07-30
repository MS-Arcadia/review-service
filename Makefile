# ============================================================
# Arcadia Review Service
# ============================================================
#
#   make install      Create .venv and install all dependencies
#   make test         Run all tests with coverage
#   make test-api     Run only API tests
#   make test-unit    Run only unit tests
#   make test-watch   Run tests in watch mode (auto-reload)
#   make lint         Check code style with ruff
#   make fmt          Format code with ruff
#   make run          Run service locally (port 8085)
#   make docker       Build Docker image
#   make docker-up    Start all services with Docker Compose
#   make docker-down  Stop all services
#   make migrate      Run database migrations
#   make migrate-new  Create a new migration
#   make clean        Remove virtualenv, caches, and temporary files
#   make coverage     Generate coverage report (HTML)
#   make help         Show this help
#
# ============================================================

SERVICE  := review-service
IMAGE    := arcadia/$(SERVICE)
VERSION  ?= local
VENV     := .venv
PY       := $(VENV)/bin/python
PIP      := $(VENV)/bin/pip
RUFF     := $(VENV)/bin/ruff
PYTEST   := $(VENV)/bin/pytest

# Colors for output
RED      := \033[31m
GREEN    := \033[32m
YELLOW   := \033[33m
BLUE     := \033[34m
RESET    := \033[0m

.DEFAULT_GOAL := help

# ============================================================
# Help
# ============================================================

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  $(BLUE)%-15s$(RESET) %s\n", $$1, $$2}'
	@echo ""
	@echo "  $(YELLOW)Environment:$(RESET)"
	@echo "    SERVICE  = $(SERVICE)"
	@echo "    IMAGE    = $(IMAGE)"
	@echo "    VERSION  = $(VERSION)"
	@echo "    VENV     = $(VENV)"

# ============================================================
# Installation
# ============================================================

.PHONY: install
install: ## Create virtualenv and install all dependencies
	@echo "$(BLUE)==> Creating virtual environment...$(RESET)"
	python3 -m venv $(VENV)
	@echo "$(BLUE)==> Upgrading pip...$(RESET)"
	$(PIP) install --quiet --upgrade pip
	@echo "$(BLUE)==> Installing dependencies...$(RESET)"
	$(PIP) install --quiet -r requirements.txt
	@echo "$(BLUE)==> Installing dev dependencies...$(RESET)"
	$(PIP) install --quiet pytest pytest-asyncio pytest-cov ruff httpx aiosqlite
	@echo "$(GREEN)✅ Installed successfully!$(RESET)"

.PHONY: install-prod
install-prod: ## Install only production dependencies
	@echo "$(BLUE)==> Installing production dependencies...$(RESET)"
	python3 -m venv $(VENV)
	$(PIP) install --quiet --upgrade pip
	$(PIP) install --quiet -r requirements.txt
	@echo "$(GREEN)✅ Production dependencies installed!$(RESET)"

# ============================================================
# Testing
# ============================================================

.PHONY: test
test: ## Run all tests with coverage
	@echo "$(BLUE)==> Running all tests...$(RESET)"
	$(PYTEST) src/tests/ -v --cov=src --cov-report=term --cov-report=html
	@echo "$(GREEN)✅ Tests completed! Coverage report in htmlcov/index.html$(RESET)"

.PHONY: test-quiet
test-quiet: ## Run all tests quietly (minimal output)
	@$(PYTEST) src/tests/ -q --cov=src --cov-report=term

.PHONY: test-api
test-api: ## Run only API integration tests
	@echo "$(BLUE)==> Running API tests...$(RESET)"
	$(PYTEST) src/tests/test_api.py -v

.PHONY: test-unit
test-unit: ## Run only unit tests (fast, no external deps)
	@echo "$(BLUE)==> Running unit tests...$(RESET)"
	$(PYTEST) src/tests/test_domain.py src/tests/test_use_cases.py -v

.PHONY: test-watch
test-watch: ## Run tests in watch mode (auto-reload on changes)
	@echo "$(BLUE)==> Running tests in watch mode...$(RESET)"
	$(VENV)/bin/ptw src/tests/ -- --cov=src

.PHONY: coverage
coverage: ## Generate HTML coverage report
	@echo "$(BLUE)==> Generating coverage report...$(RESET)"
	$(PYTEST) src/tests/ --cov=src --cov-report=html
	@echo "$(GREEN)✅ Coverage report: htmlcov/index.html$(RESET)"
	@open htmlcov/index.html 2>/dev/null || echo "Open htmlcov/index.html in your browser"

.PHONY: test-debug
test-debug: ## Run tests with debug output
	@echo "$(BLUE)==> Running tests with debug output...$(RESET)"
	$(PYTEST) src/tests/ -v -s --log-cli-level=DEBUG --tb=long

# ============================================================
# Code Quality
# ============================================================

.PHONY: lint
lint: ## Check code style with ruff
	@echo "$(BLUE)==> Running linter...$(RESET)"
	$(RUFF) check src/
	$(RUFF) format --check src/
	@echo "$(GREEN)✅ Lint passed!$(RESET)"

.PHONY: fmt
fmt: ## Format code with ruff
	@echo "$(BLUE)==> Formatting code...$(RESET)"
	$(RUFF) format src/
	$(RUFF) check --fix src/
	@echo "$(GREEN)✅ Code formatted!$(RESET)"

.PHONY: type-check
type-check: ## Run type checking with mypy
	@echo "$(BLUE)==> Running type checker...$(RESET)"
	$(VENV)/bin/mypy src/ --ignore-missing-imports
	@echo "$(GREEN)✅ Type check passed!$(RESET)"

# ============================================================
# Database
# ============================================================

.PHONY: migrate
migrate: ## Run pending database migrations
	@echo "$(BLUE)==> Running migrations...$(RESET)"
	$(PY) -m alembic upgrade head
	@echo "$(GREEN)✅ Migrations applied!$(RESET)"

.PHONY: migrate-new
migrate-new: ## Create a new migration (usage: make migrate-new msg="description")
	@if [ -z "$(msg)" ]; then \
		echo "$(RED)❌ Please provide a message: make migrate-new msg='description'$(RESET)"; \
		exit 1; \
	fi
	@echo "$(BLUE)==> Creating migration: $(msg)...$(RESET)"
	$(PY) -m alembic revision --autogenerate -m "$(msg)"
	@echo "$(GREEN)✅ Migration created!$(RESET)"

.PHONY: migrate-downgrade
migrate-downgrade: ## Rollback the last migration
	@echo "$(BLUE)==> Rolling back migration...$(RESET)"
	$(PY) -m alembic downgrade -1
	@echo "$(GREEN)✅ Rollback completed!$(RESET)"

.PHONY: db-reset
db-reset: ## Reset database (drop and recreate)
	@echo "$(RED)⚠️  This will delete all data!$(RESET)"
	@read -p "Are you sure? (y/N) " -n 1 -r; \
	echo ""; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		echo "$(BLUE)==> Resetting database...$(RESET)"; \
		$(PY) -m alembic downgrade base; \
		$(PY) -m alembic upgrade head; \
		echo "$(GREEN)✅ Database reset!$(RESET)"; \
	else \
		echo "$(YELLOW)Cancelled.$(RESET)"; \
	fi

# ============================================================
# Run Locally
# ============================================================

.PHONY: run
run: ## Run service locally (port 8085)
	@echo "$(BLUE)==> Starting Review Service on port 8085...$(RESET)"
	$(PY) -m uvicorn src.main:app --host 0.0.0.0 --port 8085 --reload

.PHONY: run-prod
run-prod: ## Run service in production mode (no reload)
	@echo "$(BLUE)==> Starting Review Service in production mode...$(RESET)"
	$(PY) -m uvicorn src.main:app --host 0.0.0.0 --port 8085

.PHONY: shell
shell: ## Open a Python shell with the virtualenv
	@$(PY)

# ============================================================
# Docker
# ============================================================

.PHONY: docker
docker: ## Build Docker image
	@echo "$(BLUE)==> Building Docker image $(IMAGE):$(VERSION)...$(RESET)"
	docker build --build-arg VERSION=$(VERSION) -t $(IMAGE):$(VERSION) .
	@echo "$(GREEN)✅ Built $(IMAGE):$(VERSION)$(RESET)"

.PHONY: docker-up
docker-up: ## Start all services with Docker Compose
	@echo "$(BLUE)==> Starting all services...$(RESET)"
	docker-compose up -d
	@echo "$(GREEN)✅ Services started!$(RESET)"
	@echo "  Review Service:  http://localhost:8085"
	@echo "  PostgreSQL:      localhost:5432"
	@echo "  Kafka:           localhost:9092"

.PHONY: docker-down
docker-down: ## Stop all services
	@echo "$(BLUE)==> Stopping all services...$(RESET)"
	docker-compose down
	@echo "$(GREEN)✅ Services stopped!$(RESET)"

.PHONY: docker-logs
docker-logs: ## Show logs from all services
	docker-compose logs -f

.PHONY: docker-test
docker-test: ## Run tests inside Docker container
	@echo "$(BLUE)==> Running tests inside Docker...$(RESET)"
	docker-compose exec review-service pytest src/tests/ -v

.PHONY: docker-clean
docker-clean: ## Remove Docker containers, images, and volumes
	@echo "$(RED)⚠️  This will remove all containers, images, and volumes!$(RESET)"
	@read -p "Are you sure? (y/N) " -n 1 -r; \
	echo ""; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		docker-compose down -v --rmi local; \
		echo "$(GREEN)✅ Docker cleaned!$(RESET)"; \
	else \
		echo "$(YELLOW)Cancelled.$(RESET)"; \
	fi

# ============================================================
# Cleanup
# ============================================================

.PHONY: clean
clean: ## Remove virtualenv, caches, and temporary files
	@echo "$(BLUE)==> Cleaning up...$(RESET)"
	rm -rf $(VENV)
	rm -rf .pytest_cache
	rm -rf .ruff_cache
	rm -rf .mypy_cache
	rm -rf htmlcov
	rm -rf .coverage
	rm -rf coverage.xml
	rm -rf *.log
	rm -rf *.pid
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type d -name *.egg-info -prune -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	@echo "$(GREEN)✅ Cleanup complete!$(RESET)"

.PHONY: clean-all
clean-all: clean docker-clean ## Remove everything (venv, caches, Docker, migrations)
	@echo "$(BLUE)==> Removing all generated files...$(RESET)"
	rm -rf src/*.db
	rm -rf migrations/versions/*.pyc
	@echo "$(GREEN)✅ Everything cleaned!$(RESET)"

# ============================================================
# CI/CD
# ============================================================

.PHONY: ci
ci: install lint test ## Run CI pipeline (install + lint + test)
	@echo "$(GREEN)✅ CI pipeline passed!$(RESET)"

.PHONY: pre-commit
pre-commit: fmt lint test ## Run all pre-commit checks
	@echo "$(GREEN)✅ Pre-commit checks passed!$(RESET)"

# ============================================================
# Utilities
# ============================================================

.PHONY: info
info: ## Show project information
	@echo "$(BLUE)=== Project Information ===$(RESET)"
	@echo "  SERVICE  = $(SERVICE)"
	@echo "  IMAGE    = $(IMAGE)"
	@echo "  VERSION  = $(VERSION)"
	@echo "  VENV     = $(VENV)"
	@echo "  PY       = $(PY)"
	@echo ""
	@echo "$(BLUE)=== Python Version ===$(RESET)"
	@$(PY) --version
	@echo ""
	@echo "$(BLUE)=== Installed Packages ===$(RESET)"
	@$(PIP) list

.PHONY: version
version: ## Set version (usage: make version VERSION=1.0.0)
	@if [ -z "$(VERSION)" ]; then \
		echo "$(RED)❌ Please provide a version: make version VERSION=1.0.0$(RESET)"; \
		exit 1; \
	fi
	@echo "VERSION ?= $(VERSION)" > .version
	@echo "$(GREEN)✅ Version set to $(VERSION)$(RESET)"