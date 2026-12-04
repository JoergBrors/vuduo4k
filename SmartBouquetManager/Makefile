PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
.PHONY: venv lint test unit integration package validate rootfs-test browser-test bitbake-parse check
venv:
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
lint:
	$(PY) -m ruff check .
	$(PY) -m mypy
# Standard library only; works without any development dependency.
test:
	python3 -m unittest discover -s tests -t . -v
unit:
	$(PY) -m pytest -q -m "not integration"
integration:
	$(PY) -m pytest -q -m integration
package:
	python3 packaging/build.py
validate: package
	python3 packaging/validate_ipk.py
rootfs-test: validate
	python3 tools/openatv_env.py test
browser-test:
	python3 tools/browser_test.py
bitbake-parse:
	sh tools/bitbake.sh parse
check: lint test validate
