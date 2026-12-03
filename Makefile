# Windows keeps Python in Scripts, Mac and Linux in bin. Use whichever exists.
PY = $(shell [ -e .venv/Scripts/python.exe ] && echo .venv/Scripts/python || echo .venv/bin/python)

.PHONY: setup precompute samples dev test

setup:
	python -m venv .venv
	$(PY) -m pip install -r requirements.txt
	cd frontend && npm install

precompute:
	$(PY) scripts/precompute.py

samples:
	$(PY) scripts/make_samples.py

dev:
	$(PY) scripts/dev.py

test:
	$(PY) -m pytest -q tests
