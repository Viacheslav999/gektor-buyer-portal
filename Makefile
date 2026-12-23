SHELL := /bin/bash
export COMPOSE_PARALLEL_LIMIT := 1
export PATH := $(CURDIR)/.venv/bin:$(CURDIR)/frontend/node_modules/.bin:$(PATH)
.PHONY: setup up down seed migrate lint test test-e2e security backup restore build smoke monitor openapi
setup:
	uv sync --frozen --python 3.13
	.venv/bin/python scripts/setup.py
	cd frontend && npm ci
build:
	cd frontend && npm run build
	docker compose build
up:
	docker compose build
	bash scripts/rollout.sh
	$(MAKE) smoke
down:
	docker compose --profile monitor down
monitor:
	docker compose --profile monitor up -d --no-deps prometheus grafana
migrate:
	docker compose up -d --wait postgres rabbitmq redis
	for svc in identity orders notifications; do docker compose run --rm --no-deps $$svc python -m common.migrate $$svc || exit 1; done
seed:
	docker compose run --rm --no-deps orders python -m services.orders.app.seed
lint:
	.venv/bin/ruff format --check common services tests scripts
	.venv/bin/ruff check common services tests scripts
	.venv/bin/mypy common services tests scripts
	cd frontend && npm run lint
test:
	PUBLIC_APP_URL=http://localhost:8080 .venv/bin/pytest -q services tests/unit
	cd frontend && npm test
test-e2e:
	cd frontend && npm run build && node_modules/.bin/playwright install chromium --only-shell
	bash scripts/check.sh
security:
	bash scripts/security.sh
backup:
	bash scripts/backup.sh
restore:
	bash scripts/restore.sh "$(BACKUP)"
smoke:
	bash scripts/smoke.sh
openapi:
	for svc in identity orders; do docker compose exec -T $$svc python -c "import json;from services.$$svc.app.main import app;print(json.dumps(app.openapi(),indent=2,ensure_ascii=False))" > contracts/$$svc.json || exit 1; done
