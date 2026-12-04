# Central entry point for local development and CI. Run `make help`.
APP := SmartBouquetManager
VENV := $(APP)/.venv
PY ?= $(if $(wildcard $(VENV)/bin/python),$(abspath $(VENV)/bin/python),python3)
EMU := $(PY) Emulator/openatv_env.py
HAVE_PLAYWRIGHT = $(PY) -c 'import playwright' 2>/dev/null

.PHONY: help astra-live-test debug-prepare setup run stop status test unit lint privacy browser-test integration-test data-check \
        package package-validate package-test arm-test emulator-start emulator-stop emulator-test \
        check check-all clean

help:
	@echo "setup run stop status | test unit integration-test browser-test lint check check-all"
	@echo "package package-validate package-test | arm-test emulator-start emulator-stop emulator-test"
	@echo "data-check clean"

setup:
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q -r $(APP)/requirements-dev.txt -r $(APP)/requirements-browser.txt
	$(VENV)/bin/playwright install webkit chromium

run:
	$(PY) tools/devenv.py start
stop:
	$(PY) tools/devenv.py stop
status:
	$(PY) tools/devenv.py status
data-check:
	$(PY) tools/devenv.py data-check
# Used by the VS Code debugger before it starts the server.
debug-prepare:
	$(PY) tools/devenv.py prepare $(if $(SYNTHETIC),--synthetic)

lint:
	cd $(APP) && $(PY) -m ruff check . ../tools ../Emulator && $(PY) -m mypy
privacy:
	$(PY) tools/check_private.py
# Standard library only: works without `make setup`.
test:
	cd $(APP) && $(PY) -m unittest discover -s tests -t . -v
unit:
	cd $(APP) && $(PY) -m pytest -q -m "not integration and not browser"
integration-test:
	cd $(APP) && $(PY) -m pytest -q -m integration
browser-test:
	cd $(APP) && $(PY) tools/browser_test.py

# One real request to astra.de; never part of `check` or CI.
astra-live-test:
	cd $(APP) && SBM_LIVE_ASTRA=1 $(PY) -m unittest -v tests.live.test_astra_contract

# The IPK needs no package feed and no development dependency.
package:
	cd $(APP) && $(PY) packaging/build.py
package-validate: package
	cd $(APP) && $(PY) packaging/validate_ipk.py
package-test: package-validate
	$(EMU) test

arm-test:
	$(EMU) arm-test
emulator-start: package-validate
	$(EMU) start
emulator-stop:
	$(EMU) stop
emulator-test:
	SBM_SYNTHETIC=1 $(MAKE) emulator-start
	$(EMU) smoke; status=$$?; $(EMU) stop; exit $$status

# Everything that runs without Docker. Missing tools are reported, not hidden.
check: privacy lint test package-validate
	@if $(HAVE_PLAYWRIGHT); then $(MAKE) browser-test; else echo "ÜBERSPRUNGEN: browser-test (make setup)"; fi
	@echo "CHECK-OK (ohne Docker-Tests: package-test, arm-test, emulator-test)"
# Adds the Docker based platform tests.
check-all: check package-test arm-test emulator-test

clean:
	rm -rf $(APP)/dist .devrun
