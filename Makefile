.PHONY: install dev test run serve demo agents clean lint

VENV ?= .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

$(VENV):
	python3.11 -m venv $(VENV) || python3 -m venv $(VENV)

install: $(VENV)
	$(PIP) install -q -U pip
	$(PIP) install -q -e ".[dev]"

# Also install the optional band SDK for cloud mode.
install-cloud: install
	$(PIP) install -q -e ".[band]"

test:
	$(PY) -m pytest -q

agents:
	$(PY) -m marketing_band.cli agents

# Run a campaign end-to-end (StubLLM unless ANTHROPIC_API_KEY is set).
demo:
	$(PY) -m marketing_band.cli run \
	  -b "Launch our AI analytics assistant for busy product teams" \
	  -p "InsightFlow" -a "product teams" -c "email,twitter,linkedin,instagram"

run:
	$(PY) -m marketing_band.cli run -b "$(BRIEF)" $(ARGS)

serve:
	$(PY) -m marketing_band.cli serve

check-cloud:
	$(PY) scripts/register_band_agents.py

install-phoenix: install
	$(PIP) install -q -e ".[phoenix]"

# Start the Phoenix UI/collector (http://localhost:6006). Ctrl+C to stop.
phoenix:
	$(PY) -m phoenix.server.main serve

# Run a campaign with tracing exported to Phoenix (start `make phoenix` first).
trace-demo:
	MB_TRACING=phoenix $(PY) -m marketing_band.cli run \
	  -b "Launch our AI analytics assistant for busy product teams" \
	  -p "InsightFlow" -c "email,twitter,linkedin" --trace

clean:
	rm -rf output .pytest_cache **/__pycache__ src/**/__pycache__
