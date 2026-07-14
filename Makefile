.PHONY: up down schema load psql clean logs scenario hotrow

DSN ?= postgresql://lab:lab@localhost:5455/ectuning
SCALE ?= 1000000

up:
	docker compose up -d
	@sleep 2
	@echo "Waiting for PostgreSQL to be ready..."
	@until docker compose exec -T postgres pg_isready -U lab -d ectuning > /dev/null 2>&1; do sleep 1; done
	@echo "PostgreSQL is ready"

down:
	docker compose down

schema: up
	docker compose exec -T postgres psql -U lab -d ectuning < sql/schema.sql

load:
	@cd loader && python3 -m venv .venv && . .venv/bin/activate && pip install -q -r requirements.txt && python3 load.py --dsn "$(DSN)" --scale $(SCALE)

psql:
	docker compose exec postgres psql -U lab -d ectuning

clean: down
	docker volume rm postgres-tuning-ec-lab_ectuning_data || true

logs:
	docker compose logs -f postgres

scenario:
	@python3 bench/run_scenario.py --dsn $(DSN) --scenario $(N)

hotrow:
	@bash bench/run_hotrow_bench.sh
