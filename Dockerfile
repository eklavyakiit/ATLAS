FROM node:22-bookworm-slim AS frontend
WORKDIR /frontend
COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci
COPY web/frontend/ ./
RUN npm run build

FROM python:3.13-slim AS app
ENV PYTHONUNBUFFERED=1 ATLAS_DATA_DIR=/data HF_HOME=/data/models UV_CACHE_DIR=/tmp/uv-cache
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --system atlas && mkdir /data && chown atlas /data
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY web/requirements.txt web/requirements.txt
RUN uv sync --frozen --no-dev && uv pip install --python .venv/bin/python -r web/requirements.txt
COPY src/ src/
COPY web/api.py web/indexing.py web/
COPY --from=frontend /frontend/dist web/frontend/dist
USER atlas
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD ["/app/.venv/bin/python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/status', timeout=2).close()"]
CMD ["/app/.venv/bin/python", "-m", "uvicorn", "web.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
