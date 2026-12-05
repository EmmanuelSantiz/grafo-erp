FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1 \
    GRAFO_ERP_DB_PATH=/app/data/grafo_erp.rl \
    GRAFO_ERP_SOURCES_DIR=/app/sources

WORKDIR /app

# Install uv for fast, reproducible installs
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

COPY pyproject.toml README.md ./
COPY src ./src
COPY sources ./sources

RUN uv pip install --system --no-cache .

# Ensure data directory exists and build default Relate store if absent
RUN mkdir -p /app/data && grafo-erp-build --source snapshot

EXPOSE 8000 8091

CMD ["grafo-erp-web"]
