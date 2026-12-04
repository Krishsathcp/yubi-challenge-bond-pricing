UV ?= uv
IMAGE_NAME ?= yubi-bond-engine

.PHONY: setup run doctor test lint docker-build docker-run docker-smoke

setup:
	$(UV) python install
	$(UV) sync --locked --all-groups

run:
	$(UV) run --no-project --python 3.12.16 python scripts/run_evaluator.py

doctor:
	$(UV) run --locked python -m bond_engine.cli doctor

test:
	$(UV) run --locked pytest

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .

docker-build:
	docker build -t $(IMAGE_NAME) .

docker-run:
	docker run --rm -p 127.0.0.1:8000:8000 $(IMAGE_NAME)

docker-smoke:
	$(UV) run --no-project --python 3.12.16 python scripts/docker_smoke.py --image $(IMAGE_NAME)
