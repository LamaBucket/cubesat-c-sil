PYTHON ?= .venv/bin/python
ENV ?= analytic_demo
ENV_CSV ?=
CASE ?=
RUN ?=
OUT ?=
SEEDS ?=
.PHONY: build run experiments plots report test summary clean setup report-test
setup:
	python3 -m venv .venv
	"$(PYTHON)" -m pip install -r requirements.txt
build run experiments plots report test summary report-test:
	"$(PYTHON)" tools/run_experiments.py $@ --environment "$(ENV)" $(if $(ENV_CSV),--environment-csv "$(ENV_CSV)",) $(if $(CASE),--case "$(CASE)",) $(if $(RUN),--run "$(RUN)",) $(if $(OUT),--out "$(OUT)",) $(if $(SEEDS),--seeds "$(SEEDS)",)
clean:
	"$(PYTHON)" -c 'import shutil; shutil.rmtree("build", ignore_errors=True)'
