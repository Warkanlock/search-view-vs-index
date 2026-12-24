ROWS ?= 9600000
PY = .venv/bin/python

.PHONY: all up wait bench report clean

all: up bench report

.venv: requirements.txt
	python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt && touch .venv

up: .venv
	docker compose up -d
	until docker compose exec -T postgres pg_isready -q -h 127.0.0.1; do sleep 1; done
	until curl -sf http://127.0.0.1:59200/_cluster/health >/dev/null; do sleep 1; done

# The order matters: each Postgres setup replaces the previous one, so none of
# them carries the weight of indexes or columns that it does not use.
bench:
	$(PY) -m bench.load postgres $(ROWS)
	$(PY) -m bench.measure view
	$(PY) -m bench.load trigram
	$(PY) -m bench.measure trigram
	$(PY) -m bench.load fulltext
	$(PY) -m bench.measure fulltext
	$(PY) -m bench.load opensearch
	$(PY) -m bench.measure opensearch

report:
	$(PY) -m bench.report

clean:
	docker compose down -v
