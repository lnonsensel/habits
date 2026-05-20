.PHONY: help all dev build test lint \
        docker-up docker-down docker-build \
        clean deploy logs-frontend logs-backend \
        setup openapi frontend-dev backend-dev \
        frontend-test backend-test status migrate \
        monitoring-up monitoring-down monitoring-ps \
        install-sealed-secrets seal-secrets \
        install-cert-manager \
        docs-setup docs-serve docs-build

FRONTEND_DIR = frontend
BACKEND_DIR = backend
DOCKER_COMPOSE_FILE = docker-compose.yml
DOCKER_COMPOSE_MONITORING = docker-compose.monitoring.yml

help: ## Show help for all commands
	@echo "=============================================="
	@echo "    HABITS PET PROJECT MANAGEMENT COMMANDS"
	@echo "=============================================="
	@echo ""
	@echo "DEVELOPMENT:"
	@grep -E '^dev:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^setup:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^frontend-dev:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^backend-dev:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@echo ""
	@echo "TESTING AND CODE QUALITY:"
	@grep -E '^test:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^lint:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^frontend-test:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^backend-test:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@echo ""
	@echo "DOCKER:"
	@grep -E '^docker-up:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^docker-down:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^docker-build:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@echo ""
	@echo "MONITORING:"
	@grep -E '^logs-frontend:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^logs-backend:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^logs-all:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^status:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@echo ""
	@echo "UTILITIES:"
	@grep -E '^openapi:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^clean:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^deploy:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@grep -E '^migrate:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@echo ""
	@echo "For detailed help on individual services:"
	@echo "  cd $(FRONTEND_DIR) && make help"
	@echo "  cd $(BACKEND_DIR) && make help"

all: build test lint ## Build, test, and lint everything

# =================== DEVELOPMENT ===================
dev: ## Run entire project in dev mode
	@echo "Starting entire project in dev mode..."
	@cd $(BACKEND_DIR) && make dev &
	@cd $(FRONTEND_DIR) && make dev

frontend-dev: ## Run only frontend in dev mode
	@cd $(FRONTEND_DIR) && make dev

backend-dev: ## Run only backend in dev mode
	@cd $(BACKEND_DIR) && make dev

# =================== SETUP ===================
setup: ## Complete project setup from scratch
	@echo "Starting complete project setup..."
	@cd $(BACKEND_DIR) && make install
	@cd $(FRONTEND_DIR) && make install
	-@cd $(BACKEND_DIR) && make migrate 2>/dev/null || echo "Migrations not applied"

# =================== TESTING ===================
test: ## Run tests for all services
	@echo "Running tests for all services..."
	@cd $(BACKEND_DIR) && make test
	@cd $(FRONTEND_DIR) && make test

frontend-test: ## Run only frontend tests
	@cd $(FRONTEND_DIR) && make test

backend-test: ## Run only backend tests
	@cd $(BACKEND_DIR) && make test


# =================== DOCKER ===================
docker-up: ## Start entire stack in Docker
	docker-compose -f $(DOCKER_COMPOSE_FILE) up -d --build

docker-down: ## Stop Docker stack
	docker-compose -f $(DOCKER_COMPOSE_FILE) down

docker-build: ## Build all Docker images
	@cd $(BACKEND_DIR) && make docker-build
	@cd $(FRONTEND_DIR) && make docker-build

# =================== OBSERVABILITY ===================
monitoring-up: ## Start monitoring stack (Prometheus, Grafana, Loki, Jaeger, exporters)
	docker-compose -f $(DOCKER_COMPOSE_FILE) -f $(DOCKER_COMPOSE_MONITORING) up -d prometheus grafana loki promtail otel-collector jaeger postgres-exporter redis-exporter

monitoring-down: ## Stop monitoring stack
	docker-compose -f $(DOCKER_COMPOSE_MONITORING) down

monitoring-ps: ## Show monitoring stack status
	docker-compose -f $(DOCKER_COMPOSE_MONITORING) ps

# =================== MONITORING ===================
logs-frontend: ## Show frontend logs
	docker-compose -f $(DOCKER_COMPOSE_FILE) logs -f frontend

logs-backend: ## Show backend logs
	docker-compose -f $(DOCKER_COMPOSE_FILE) logs -f backend

logs-db: ## Show database logs
	docker-compose -f $(DOCKER_COMPOSE_FILE) logs -f postgres

logs-all: ## Show all logs
	docker-compose -f $(DOCKER_COMPOSE_FILE) logs -f

# =================== UTILITIES ===================
openapi: ## Generate OpenAPI specification
	@cd $(BACKEND_DIR) && make openapi

migrate: ## Apply database migrations
	@cd $(BACKEND_DIR) && make migrate

clean: ## Clean everything
	@cd $(BACKEND_DIR) && make clean
	@cd $(FRONTEND_DIR) && make clean

deploy: build test lint ## Deploy to server
	@cd $(BACKEND_DIR) && make docker-build
	@cd $(FRONTEND_DIR) && make docker-build

# =================== KUBERNETES SECURITY ===================
SEALED_SECRETS_VERSION = v0.27.3
CERT_MANAGER_VERSION   = v1.16.2

install-sealed-secrets: ## Install Sealed Secrets controller to cluster
	kubectl apply -f https://github.com/bitnami-labs/sealed-secrets/releases/download/$(SEALED_SECRETS_VERSION)/controller.yaml
	kubectl rollout status deploy/sealed-secrets-controller -n kube-system --timeout=120s

seal-secrets: ## Encrypt .secrets → k8s/base/sealed-secret.yaml (safe to commit)
	./scripts/seal-secrets.sh

install-cert-manager: ## Install cert-manager CRDs + controller to cluster
	kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/$(CERT_MANAGER_VERSION)/cert-manager.yaml
	kubectl rollout status deploy/cert-manager -n cert-manager --timeout=120s
	kubectl rollout status deploy/cert-manager-webhook -n cert-manager --timeout=120s
	kubectl apply -f k8s/base/cert-manager/

# =================== DOCUMENTATION ===================
docs-setup: ## Install MkDocs and Material theme into docs/.docs-venv
	python3 -m venv docs/.docs-venv && docs/.docs-venv/bin/pip install mkdocs mkdocs-material

docs-serve: ## Serve documentation locally at http://127.0.0.1:8001
	cd docs && .docs-venv/bin/mkdocs serve --dev-addr 127.0.0.1:8001

docs-build: ## Build static documentation site → docs/site/
	cd docs && .docs-venv/bin/mkdocs build

# =================== QUICK COMMANDS ===================
build: ## Build everything
	@cd $(FRONTEND_DIR) && make build

status: ## Show service status
	@docker-compose -f $(DOCKER_COMPOSE_FILE) ps 2>/dev/null || echo "Docker Compose not running"
