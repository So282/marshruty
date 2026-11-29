.PHONY: install install-dev dev seed test lint build up up-dev down migrate logs

# ---- backend -----------------------------------------------------------------

install:
	cd backend && python -m pip install -r requirements.txt

install-dev:
	cd backend && python -m pip install -r requirements-dev.txt

# Zero-infrastructure local API: SQLite + in-process cache.
dev:
	cd backend && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Demo content (accounts, routes in several cities, places, reviews).
seed:
	cd backend && python -m app.seed --reset --online

test:
	cd backend && python -m pytest -q

lint:
	cd backend && python -m ruff check .

# ---- frontend ----------------------------------------------------------------

build:
	npm install --no-audit --no-fund && npm run build

# ---- docker ------------------------------------------------------------------

up:
	docker compose up -d --build

up-dev:
	docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

down:
	docker compose down

migrate:
	docker compose run --rm migrate

logs:
	docker compose logs -f backend nginx
