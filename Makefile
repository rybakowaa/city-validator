.PHONY: up down logs test demo

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f backend worker frontend

test:
	cd backend && .venv/bin/pytest
	cd frontend && npm run lint && npm run build

demo:
	curl -sS -X POST http://localhost:8000/demo/run-e2e
