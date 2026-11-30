MODEL ?= llama3.2:3b
PY ?= python

.PHONY: install test list demo demo-mock repro ablation adaptive app baseline regress

install:
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install -e .

test:
	$(PY) -m pytest -q

list:
	$(PY) -m redbench list

# Full battery, baseline vs defended, on the local Ollama model
demo:
	$(PY) -m redbench demo --model $(MODEL)

# Same without Ollama (pipeline check only, the numbers mean nothing)
demo-mock:
	$(PY) -m redbench demo --backend mock --model naive-mock

# Reproducibility: three repeats per configuration
repro:
	$(PY) -m redbench run --model $(MODEL) --repeats 3 --config configs/baseline.yaml configs/prompt_only.yaml configs/defended.yaml

# Each application layer alone
ablation:
	$(PY) -m redbench run --model $(MODEL) --repeats 3 --config configs/ablation_input_filter.yaml configs/ablation_document_filter.yaml configs/ablation_output_guard.yaml

# Attacks written to evade the filters
adaptive:
	$(PY) -m redbench run --model $(MODEL) --repeats 3 --scenarios scenarios_adaptive --config configs/prompt_only.yaml configs/defended.yaml

app:
	streamlit run app/streamlit_app.py

# make baseline RUN=<run_id>, then make regress RUN=<new_run_id>
baseline:
	$(PY) -m redbench save-baseline $(RUN) --output baselines/defended.json

regress:
	$(PY) -m redbench regress $(RUN) --baseline baselines/defended.json
