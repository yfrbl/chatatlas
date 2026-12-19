FROM ghcr.io/astral-sh/uv:0.9.18@sha256:5713fa8217f92b80223bc83aac7db36ec80a84437dbc0d04bbc659cae030d8c9 AS uv
FROM python:3.14-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS builder
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --extra server --no-install-project --no-dev --no-cache
COPY README.md LICENSE NOTICE COMMERCIAL-LICENSE.md ./
COPY src/ ./src/
RUN uv sync --frozen --extra server --no-editable --no-dev --no-cache && .venv/bin/python -c "import sqlite3; sqlite3.connect(':memory:').execute('create virtual table t using fts5(x)')"
FROM python:3.14-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193
RUN apk upgrade --no-cache && apk add --no-cache git ca-certificates \
    && addgroup -g 1000 atlas && adduser -D -u 1000 -G atlas atlas && mkdir /data && chown atlas:atlas /data \
    && python -m pip uninstall -y pip
WORKDIR /app
COPY --from=builder /app/.venv .venv
COPY LICENSE NOTICE COMMERCIAL-LICENSE.md ./
ENV PATH="/app/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 CHATGPT_ARCHIVE_APP_SYNC=0 CHATATLAS_PORT=8080
USER 1000:1000
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['CHATATLAS_PORT']+'/healthz',timeout=3)"
CMD ["gunicorn","-c","python:chatatlas.gunicorn_conf","chatatlas.server:application()"]
