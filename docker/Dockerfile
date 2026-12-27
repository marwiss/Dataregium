# syntax=docker/dockerfile:1.7
# Multi-stage build: dependencies are resolved from uv.lock in a builder stage,
# the runtime stage holds only the virtual environment and the source, runs as
# an unprivileged user and has no package manager or compiler.

FROM python:3.13-slim-trixie AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# git fetches IFC-DB at the commit uv.lock names, until it is on PyPI (ADR 0014).
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# Optional extras to install. The default includes asyncpg for the server's own data in
# PostgreSQL (DATAREGIUM_STORE_URL, ADR 0029) and the IFC-DB module (IfcOpenShell), which
# DATAREGIUM_IFC_DB_ENABLED switches on at runtime; build with
# `--build-arg DATAREGIUM_EXTRAS="--extra postgres"` for a slimmer image without IfcOpenShell.
ARG DATAREGIUM_EXTRAS="--extra postgres --extra ifc-db"

# Dependencies first, so source changes do not invalidate this layer.
COPY pyproject.toml uv.lock .python-version ./
COPY client/pyproject.toml client/README.md ./client/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project --no-install-workspace ${DATAREGIUM_EXTRAS}

COPY dataregium ./dataregium
COPY client/opencde_client ./client/opencde_client
COPY README.md LICENSE ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev ${DATAREGIUM_EXTRAS}

# buildingSMART's ifc-gherkin-rules, in an environment of their own with IfcOpenShell 0.8.6 (ADR 0012), made from
# pinned downloads checked against their SHA-256, tried three times, since a host may be busy. They add about
# 425 MB, so they are left out unless the image is built with `--build-arg DATAREGIUM_GHERKIN=1`, as the published
# image tagged `-gherkin` is. Only with the IFC-DB module.
ARG DATAREGIUM_GHERKIN=0
RUN --mount=type=cache,target=/root/.cache/uv \
    mkdir -p /opt/gherkin \
    && if [ "$DATAREGIUM_GHERKIN" = "1" ] && /app/.venv/bin/python -c "import ifcopenshell" 2>/dev/null; then \
         for wait in 20 60 0; do \
             /app/.venv/bin/python -m ifc_db.gherkin_install /opt/gherkin && break; \
             [ "$wait" = 0 ] && exit 1; \
             find /opt/gherkin -mindepth 1 -delete; sleep "$wait"; \
         done \
         && /opt/gherkin/venv/bin/python -m compileall -q /opt/gherkin/run; \
       fi


FROM python:3.13-slim-trixie AS runtime
# Apply the distribution's security updates and remove pip: the runtime needs no
# package manager, and pip's vendored libraries are what image scanners flag
# between rebuilds of the base image. git writes the projects' repositories (ADR 0030), and age encrypts the
# backups (ADR 0040).
RUN apt-get update && apt-get -y upgrade --no-install-recommends \
    && apt-get install -y --no-install-recommends git age \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && groupadd --system --gid 10001 dataregium \
    && useradd --system --uid 10001 --gid dataregium --home-dir /app --shell /usr/sbin/nologin dataregium \
    && mkdir -p /data /backups && chown dataregium:dataregium /data /backups
WORKDIR /app
COPY --from=builder --chown=dataregium:dataregium /app /app
# Owned by root, so that the server can run the rules but not change them. Empty when they were left out.
COPY --from=builder /opt/gherkin /opt/gherkin
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATAREGIUM_DATA_DIR=/data \
    DATAREGIUM_IFC_DB_GHERKIN_ENV=/opt/gherkin
USER dataregium
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"]
ENTRYPOINT ["dataregium"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8000"]
