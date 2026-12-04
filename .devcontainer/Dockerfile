# Linux development container: Python, pytest, Ruff, mypy, Playwright, make, git, packaging.
# Docker based targets (package-test, arm-test, emulator-*, bitbake-*) run on the host.
FROM python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update && apt-get install -y --no-install-recommends make git binutils procps \
    && rm -rf /var/lib/apt/lists/*
COPY SmartBouquetManager/requirements-dev.txt SmartBouquetManager/requirements-browser.txt /tmp/req/
RUN pip install --no-cache-dir -r /tmp/req/requirements-dev.txt -r /tmp/req/requirements-browser.txt
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN playwright install --with-deps webkit chromium && chmod -R a+rX /ms-playwright
