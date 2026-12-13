# Convenience shortcuts - every target is a plain command you can also run by hand.
.PHONY: up down logs ps test lint traffic clean

up:        ## build and start the app + all tools
	docker compose up -d --build

down:      ## stop everything (keeps data volumes)
	docker compose down

clean:     ## stop everything and delete data volumes
	docker compose down -v

ps:
	docker compose ps

logs:
	docker compose logs -f app

test:      ## run the unit tests locally
	pytest

lint:
	ruff check . && ruff format --check .

traffic:   ## 2 minutes of mixed traffic (normal requests, 404s, 422s, slow and failing requests)
	python3 scripts/generate_traffic.py --seconds 120 --rps 5
