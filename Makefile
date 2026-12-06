.PHONY: run test lint benchmark invariants

IMAGE ?= yubi-challenge:submission

run:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE)

test:
	python -m pytest -q

lint:
	ruff check src tests

benchmark:
	python -c "from src.benchmark import run_benchmark; [print(result) for result in run_benchmark(1000, workers=4)]"

invariants:
	python -m src.invariant_report benchmarks/results/invariant-report.json --count 1000 --workers 4

