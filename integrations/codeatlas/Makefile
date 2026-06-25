SHELL := /bin/bash
PYTHON ?= python3
VENV_DIR ?= .venv
VENV_PYTHON := $(VENV_DIR)/bin/python
VENV_PIP := $(VENV_DIR)/bin/pip
PERF_OUTPUT_DIR ?= .codeatlas/perf
PERF_QUERIES ?= "error handling,search map,compute_score"
PERF_TOP_K ?= 3
GATE_MIN_PAIRWISE_SAMPLES ?= 20
ABLATED_QUERIES ?= scripts/ablation_queries.json
ABLATED_OUTPUT_DIR ?= .codeatlas/reports
ABLATED_REPO_ROOT ?= $(CURDIR)/../ablation
LOCAL_SRC ?= $(CURDIR)/src
CODEATLAS_PYTHON ?= $(PYTHON)
RUST_DIR ?= $(CURDIR)/codeatlas-rs
RUST_RUN ?= cargo run --manifest-path $(RUST_DIR)/Cargo.toml --quiet --

# Optional flags:
# For a dry run, use: make release DRY_RUN=true
DRY_RUN ?= false

.PHONY: setup doctor smoke rust-smoke dual-smoke reconcile perf benchmark benchmark-gate ablation validate-contract release release-rust clean help

help:
	@echo "CodeAtlas task runner"
	@echo "  make setup   : bootstrap environment and install command"
	@echo "  make doctor  : run environment and tool health checks"
	@echo "  make smoke   : map -> search -> diff end-to-end smoke"
	@echo "  make benchmark: full ablation->pipeline->report loop for evidence"
	@echo "  make benchmark-gate: run benchmark and enforce authoritative release gate"
	@echo "  make rust-smoke : rust binary smoke (map + search)"
	@echo "  make dual-smoke : run python smoke and rust-smoke"
	@echo "  make reconcile : compare python/rust diff + search --json outputs and write reconciliation report"
	@echo "  make perf    : measure map/search latency baseline"
	@echo "  make ablation: run codeatlas map/search vs rg+read on ablation repos"
	@echo "  make validate-contract : validate agent-facing CLI json outputs"
	@echo "  make release : release precheck + local build (DRY_RUN=true to skip publish build)"
	@echo "  make release-rust : rust binary build check (DRY_RUN=true to skip artifact check)"
	@echo "  make clean   : remove generated artifacts"

setup:
	@echo "==> make setup"
	@$(PYTHON) -c "import sys; assert sys.version_info >= (3, 10)"
	@if [ ! -d "$(VENV_DIR)" ]; then \
		$(PYTHON) -m venv "$(VENV_DIR)"; \
	fi
	@$(VENV_PIP) install --upgrade pip >/tmp/codeatlas_make_setup.log 2>&1
	@if command -v uv >/dev/null 2>&1; then \
		uv tool install --force .; \
		uv tool install --force .[mcp] || true; \
	else \
		$(VENV_PIP) install -e .; \
	fi
	@CA_CMD="codeatlas"; \
	if ! command -v "$$CA_CMD" >/dev/null 2>&1; then \
		if [ -x "$(VENV_PYTHON)" ]; then \
			CA_CMD="$(VENV_PYTHON) -m codeatlas"; \
		else \
			CA_CMD="$(PYTHON) -m codeatlas"; \
		fi; \
	fi; \
	echo "CLI probe: $$CA_CMD"; \
	$$CA_CMD --help >/tmp/codeatlas_setup_help.txt
	@echo "setup done"

rust-smoke:
	@echo "==> make rust-smoke"
	@if [ ! -d "$(RUST_DIR)" ]; then \
		echo "ERROR: missing $(RUST_DIR)"; \
		exit 1; \
	fi
	@TMP_DIR=$$(mktemp -d); \
	trap 'rm -rf "$$TMP_DIR"' EXIT; \
	mkdir -p "$$TMP_DIR/src"; \
	printf "def hello(name):\n    return f\"hello {name}\"\n" > "$$TMP_DIR/src/main.py"; \
	printf "# smoke notes\n" > "$$TMP_DIR/README.md"; \
	printf "feature: smoke\n" > "$$TMP_DIR/config.yml"; \
	$(RUST_RUN) map "$$TMP_DIR" --json > /tmp/codeatlas_rust_map.json; \
	$(RUST_RUN) diff --base HEAD~1 --json "$$TMP_DIR" > /tmp/codeatlas_rust_diff.json; \
	$(RUST_RUN) search "hello" "$$TMP_DIR" --content all --top-k 3 --json > /tmp/codeatlas_rust_search.json; \
	$(PYTHON) -c "import json, pathlib; mp=json.loads(pathlib.Path('/tmp/codeatlas_rust_map.json').read_text(encoding='utf-8')); dp=json.loads(pathlib.Path('/tmp/codeatlas_rust_diff.json').read_text(encoding='utf-8')); sp=json.loads(pathlib.Path('/tmp/codeatlas_rust_search.json').read_text(encoding='utf-8')); assert mp['status']=='ok', mp; assert dp['status']=='ok', dp; assert 'changes' in dp['data']; assert 'rows' in dp['data']; assert sp['status']=='ok', sp; assert dp['command']=='diff'; assert dp['data']['cached'] in (True, False); print('rust-smoke: ok')"

dual-smoke:
	@echo "==> make dual-smoke"
	@$(MAKE) smoke
	@$(MAKE) rust-smoke
	@$(MAKE) reconcile

reconcile:
	@echo "==> make reconcile"
	@if ! command -v cargo >/dev/null 2>&1; then \
		echo "ERROR: cargo not found, cannot run Rust-Python reconciliation"; \
		exit 1; \
	fi
	@$(PYTHON) scripts/reconcile_diff_contract.py

doctor:
	@echo "==> make doctor"
	@echo "PATH: $$PATH"
	@$(PYTHON) -c "import sys; print(f'Python version: {sys.version.split()[0]}')"
	@for cmd in git uv codeatlas; do \
		if command -v "$$cmd" >/dev/null 2>&1; then \
			echo "$$cmd: OK"; \
		else \
			echo "$$cmd: MISSING"; \
		fi; \
	done
	@CA_CMD="codeatlas"; \
	if ! command -v "$$CA_CMD" >/dev/null 2>&1; then \
		if [ -x "$(VENV_PYTHON)" ]; then \
			CA_CMD="$(VENV_PYTHON) -m codeatlas"; \
		else \
			CA_CMD="$(PYTHON) -m codeatlas"; \
		fi; \
	fi; \
	$$CA_CMD --help >/tmp/codeatlas_doctor_help.txt
	@mkdir -p .codeatlas/cache
	@touch .codeatlas/cache/.permission-check && rm -f .codeatlas/cache/.permission-check
	@if [ -f .codeatlas/cache/map.json ]; then \
		echo "Cache file: .codeatlas/cache/map.json"; \
		RUN_PYTHON="$(PYTHON)"; \
		if [ -x "$(VENV_PYTHON)" ]; then RUN_PYTHON="$(VENV_PYTHON)"; fi; \
			$$RUN_PYTHON -c "import json, pathlib; p=pathlib.Path('.codeatlas/cache/map.json'); d=json.loads(p.read_text(encoding='utf-8')); print(f\"schema_version={d.get('schema_version')}\"); print(f\"stale={d.get('stale')}\"); print(f\"files={len(d.get('files', []))}\")"; \
	else \
		echo "Cache status: not found (fresh checkout is normal)"; \
	fi

smoke:
	@echo "==> make smoke"
	RUN_PYTHON="$(CODEATLAS_PYTHON)"; \
	TMP_DIR=$$(mktemp -d); \
	trap 'rm -rf "$$TMP_DIR"' EXIT; \
	mkdir -p "$$TMP_DIR/src"; \
	printf "def hello(name):\n    return f\"hello {name}\"\n" > "$$TMP_DIR/src/main.py"; \
	printf "# smoke notes\n" > "$$TMP_DIR/README.md"; \
	printf "feature: smoke\n" > "$$TMP_DIR/config.yml"; \
	if [ -x "$(VENV_PYTHON)" ]; then RUN_PYTHON="$(VENV_PYTHON)"; fi; \
	MAP_OUT=$$(PYTHONPATH="$(LOCAL_SRC)" $$RUN_PYTHON -m codeatlas map "$$TMP_DIR" --json); \
	SEARCH_OUT=$$(PYTHONPATH="$(LOCAL_SRC)" $$RUN_PYTHON -m codeatlas search "hello" "$$TMP_DIR" --content all --top-k 3 --json); \
	DIFF_OUT=$$(PYTHONPATH="$(LOCAL_SRC)" $$RUN_PYTHON -m codeatlas diff --base HEAD~1 --json "$$TMP_DIR"); \
	MAP_JSON="$$MAP_OUT" SEARCH_JSON="$$SEARCH_OUT" DIFF_JSON="$$DIFF_OUT" $(PYTHON) -c "import json, os; \
	map_payload=json.loads(os.environ['MAP_JSON']); \
	search_payload=json.loads(os.environ['SEARCH_JSON']); \
	diff_payload=json.loads(os.environ['DIFF_JSON']); \
	assert map_payload['status'] == 'ok'; \
	assert map_payload['data']['file_count'] >= 1; \
	assert search_payload['status'] == 'ok'; \
	assert search_payload['data']['result_count'] >= 1; \
	assert diff_payload['status'] == 'ok'; \
	assert 'changes' in diff_payload['data']; \
	print('smoke: ok')"

perf:
	@echo "==> make perf"
	@mkdir -p "$(PERF_OUTPUT_DIR)"
	@CODEATLAS_PYTHON="$(CODEATLAS_PYTHON)" $(PYTHON) scripts/perf_baseline.py \
		--repo . \
		--queries $(PERF_QUERIES) \
		--top-k $(PERF_TOP_K) \
		--output-json "$(PERF_OUTPUT_DIR)/baseline-$(shell date +%Y%m%dT%H%M%S).json" \
		--output-md "$(PERF_OUTPUT_DIR)/baseline-$(shell date +%Y%m%dT%H%M%S).md" \
		--print-summary
	@echo "baseline results:"
	@ls -1 "$(PERF_OUTPUT_DIR)" | sed 's/^/  - /'

ablation:
	@echo "==> make ablation"
	@mkdir -p "$(ABLATED_OUTPUT_DIR)"
	@$(PYTHON) scripts/ablation_benchmark.py \
		--ablation-root "$(ABLATED_REPO_ROOT)" \
		--query-plan "$(ABLATED_QUERIES)" \
		--repo mcp-code-graph \
		--repo CodeGraphContext \
		--top-k "$(PERF_TOP_K)" \
		--out "$(ABLATED_OUTPUT_DIR)/ablation-$(shell date +%Y%m%dT%H%M%S).json" \
		--md "$(ABLATED_OUTPUT_DIR)/ablation-$(shell date +%Y%m%dT%H%M%S).md"

benchmark:
	@echo "==> make benchmark"
	@mkdir -p "$(ABLATED_OUTPUT_DIR)"
	@$(PYTHON) scripts/eval_pipeline.py \
		--ablation-root "$(ABLATED_REPO_ROOT)" \
		--query-plan "$(ABLATED_QUERIES)" \
		--repo mcp-code-graph \
		--repo CodeGraphContext \
		--iterations 2 \
		--top-k "$(PERF_TOP_K)" \
		--output-dir "$(ABLATED_OUTPUT_DIR)" \
		--output-prefix benchmark \
		--perf-timeout 120 \
		--run-perf

benchmark-gate:
	@echo "==> make benchmark-gate"
	@mkdir -p "$(ABLATED_OUTPUT_DIR)"
	@$(PYTHON) scripts/eval_pipeline.py \
		--ablation-root "$(ABLATED_REPO_ROOT)" \
		--query-plan "$(ABLATED_QUERIES)" \
		--repo mcp-code-graph \
		--repo CodeGraphContext \
		--iterations 2 \
		--top-k "$(PERF_TOP_K)" \
		--output-dir "$(ABLATED_OUTPUT_DIR)" \
		--output-prefix benchmark \
		--perf-timeout 120 \
		--pairwise-baseline rg_read \
		--pairwise-min-samples "$(GATE_MIN_PAIRWISE_SAMPLES)" \
		--require-gate \
		--run-perf

validate-contract:
	@echo "==> make validate-contract"
	@$(PYTHON) -m pytest -q tests/test_cli_contract.py

release:
	@echo "==> make release"; \
	$(MAKE) validate-contract; \
	$(MAKE) smoke; \
	$(MAKE) rust-smoke; \
	$(MAKE) reconcile; \
	$(MAKE) perf; \
	if [ "$(DRY_RUN)" != "false" ]; then \
		echo "Release dry-run enabled. Checks only:"; \
		! [ -f CHANGELOG.md ] && (echo "ERROR: CHANGELOG.md missing"; exit 1); \
		! [ -f pyproject.toml ] && (echo "ERROR: pyproject.toml missing"; exit 1); \
		VERSION=$$( $(PYTHON) -c "import pathlib; import re; text=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); match=re.search(r'^\\s*version\\s*=\\s*[\"\\']([^\"\\']+)[\"\\']', text, flags=re.M); print(match.group(1) if match else '')" ); \
		if [ -z "$$VERSION" ]; then \
			echo "ERROR: cannot read version in pyproject.toml"; \
			exit 1; \
		fi; \
		if ! grep -qE "^##[[:space:]]+$$VERSION([[:space:]]|$$)" CHANGELOG.md; then \
			echo "ERROR: CHANGELOG.md must contain entry for version $$VERSION"; \
			exit 1; \
		fi; \
		echo "  - changelog: OK"; \
		echo "  - pyproject: OK"; \
		echo "  - version: $$VERSION"; \
		echo "  - contract: OK"; \
		echo "  - smoke: OK"; \
		echo "  - perf: OK"; \
		exit 0; \
	fi; \
	if [ ! -f CHANGELOG.md ]; then \
		echo "ERROR: CHANGELOG.md missing"; \
		exit 1; \
	fi; \
	if [ ! -f pyproject.toml ]; then \
		echo "ERROR: pyproject.toml missing"; \
		exit 1; \
	fi; \
	VERSION=$$( $(PYTHON) -c "import pathlib; import re; text=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); match=re.search(r'^\\s*version\\s*=\\s*[\"\\']([^\"\\']+)[\"\\']', text, flags=re.M); print(match.group(1) if match else '')" ); \
	if [ -z "$$VERSION" ]; then \
		echo "ERROR: cannot read version in pyproject.toml"; \
		exit 1; \
	fi; \
	if ! grep -qE "^##[[:space:]]+$$VERSION([[:space:]]|$$)" CHANGELOG.md; then \
		echo "ERROR: CHANGELOG.md must contain entry for version $$VERSION"; \
		exit 1; \
	fi; \
	echo "Release version: $$VERSION"; \
	$(PYTHON) -m pip install --quiet --upgrade build >/tmp/codeatlas_build_install.log 2>&1; \
	$(PYTHON) -m build; \
	ls -1 dist | sed 's/^/  - /'

release-rust:
	@echo "==> make release-rust"; \
	if [ ! -d "$(RUST_DIR)" ]; then \
		echo "ERROR: missing $(RUST_DIR)"; \
		exit 1; \
	fi; \
	cd "$(RUST_DIR)" && cargo build --release; \
	if [ "$(DRY_RUN)" != "false" ]; then \
		echo "release-rust dry-run done"; \
		exit 0; \
	fi; \
	echo "Release-rust artifacts:"; \
	find "$(RUST_DIR)/target/release" -maxdepth 1 -type f -executable -printf '  - %f\n'

clean:
	@echo "==> make clean"
	@rm -rf dist .pytest_cache .codeatlas/cache/__pycache__
	@rm -rf /tmp/codeatlas_setup_help.txt /tmp/codeatlas_doctor_help.txt
