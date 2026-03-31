.PHONY: help install dev lint test test-cov migrate run docker-build

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "} {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

install:         ## Install runtime dependencies
	pip install -r requirements.txt

dev:             ## Install dev dependencies + pre-commit hooks
	pip install -r requirements-dev.txt && pre-commit install

lint:            ## Lint with ruff
	ruff check src/ tests/

test:            ## Run unit tests
	pytest tests/unit/ -v

test-cov:        ## Tests with coverage report
	pytest tests/ --cov=src --cov-report=html --cov-report=term-missing

migrate:         ## Run Alembic migrations
	alembic upgrade head

run:             ## Start API locally
	uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8001

docker-build:    ## Build Docker image
	docker build -t fintech-downstream-api:latest .

docker-up:       ## Start full stack (upstream + downstream + postgres + redis)
	docker-compose up --build

docker-down:     ## Stop all containers
	docker-compose down
