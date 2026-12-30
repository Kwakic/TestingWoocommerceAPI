# Optional Linux runner for make test-docker. Build from the repository root
# with docker build -f docker/qa/Dockerfile -t ecommerceapi-test-runner .
# GitHub's shared checks run pytest directly on Ubuntu. The WordPress stack
# and the deployable WooCommerce image have separate build and run lifecycles.

# -------------------------------------------------------------------
# Stage 1: Build dependencies & install framework
# -------------------------------------------------------------------
FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# System deps required for wheels (psycopg2, mysqlclient, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc curl \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies from package metadata. The runtime copies the full
# source below so a source-only edit can reuse the browser and dependency layers.
COPY EcommerceAPI/pyproject.toml EcommerceAPI/README.md EcommerceAPI/__init__.py ./EcommerceAPI/

# Upgrade tooling
RUN pip install --upgrade pip setuptools wheel

# Install framework + dev dependencies
RUN python -m pip install -e './EcommerceAPI[dev]'

# -------------------------------------------------------------------
# Stage 2: Runtime image
# -------------------------------------------------------------------
FROM python:3.13-slim

WORKDIR /app

# Copy installed site-packages
COPY --from=builder /usr/local /usr/local

# Keep the browser cache inside the image so the runtime uses the exact
# browser revisions required by the Playwright package installed above.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Install the browsers exercised by the UI workflow. --with-deps installs
# their required Linux libraries in this runtime image as well as the browser
# binaries; using the installed Playwright CLI keeps browser revisions aligned.
# Playwright's bundled Node runtime needs libatomic on this slim base before
# the CLI can install the remaining browser dependencies.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m playwright install --with-deps chromium firefox webkit \
    && rm -rf /var/lib/apt/lists/*

# Offline tests exercise shell entry points, temporary Git repositories and
# credential generation. Keep these tools independent of project source edits.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash git openssl \
    && rm -rf /var/lib/apt/lists/*

# Preserve repository-relative imports and compatibility entry points.
# Copy only the directories used by the runner. No source mount is required.
COPY pytest.ini conftest.py .dockerignore ./
COPY EcommerceAPI/ ./EcommerceAPI/
COPY tests/ ./tests/
COPY scripts/ ./scripts/
COPY .github/scripts/ ./.github/scripts/
COPY .github/portal/ ./.github/portal/
COPY .github/workflows/ ./.github/workflows/
COPY .github/actions/ ./.github/actions/
COPY .github/CODEOWNERS ./.github/CODEOWNERS

# Unit tests also read these files as data. The application is built separately.
COPY docker/qa/Dockerfile ./docker/qa/Dockerfile
COPY docker/dev/application/Dockerfile docker/dev/application/versions.env ./docker/dev/application/
COPY docker/devops/environments/staging/bootstrap.php ./docker/devops/environments/staging/bootstrap.php
COPY docs/ci/evidence/staging-run-11.json ./docs/ci/evidence/staging-run-11.json

# The image fallback is used only when the caller does not set API_ENV.
# `make test-docker` explicitly sets API_ENV=docker.
ENV ENV=docker

# Default command (the Makefile supplies the supported Docker test settings).
CMD ["pytest", "-s"]
