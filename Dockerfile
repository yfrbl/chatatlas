FROM ghcr.io/astral-sh/uv:0.9.18@sha256:5713fa8217f92b80223bc83aac7db36ec80a84437dbc0d04bbc659cae030d8c9 AS uv
FROM python:3.14-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS builder
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --extra server --no-install-project --no-dev --no-cache
COPY README.md LICENSE NOTICE COMMERCIAL-LICENSE.md ./
COPY src/ ./src/
RUN uv sync --frozen --extra server --no-editable --no-dev --no-cache && .venv/bin/python -c "import sqlite3; sqlite3.connect(':memory:').execute('create virtual table t using fts5(x)')"
FROM python:3.14-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS runtime
# Prefer stable packages. The aarch64 mirror currently lacks the SQLite fix.
# Pin only the signed fallback APK, never enable a rolling repository.
RUN set -eu; \
    apk upgrade --no-cache; \
    apk add --no-cache git ca-certificates-bundle alpine-baselayout-data; \
    if ! apk info -e 'sqlite-libs>=3.54.1-r1'; then \
        test "$(apk --print-arch)" = aarch64; \
        python -c "import urllib.request; urllib.request.urlretrieve('https://cdn.alpinelinux.org/edge/main/aarch64/sqlite-libs-3.55.0-r0.apk', '/tmp/sqlite.apk')"; \
        echo '47956ca05a5c48405bfc65f12f7354ccc13e2eebc0410c350cc92ffc10fd1ba1  /tmp/sqlite.apk' | sha256sum -c -; \
        apk add --no-network /tmp/sqlite.apk; \
        rm /tmp/sqlite.apk; \
    fi; \
    apk info -e 'sqlite-libs>=3.54.1-r1'; \
    addgroup -g 1000 atlas; adduser -D -u 1000 -G atlas atlas; \
    mkdir /data; chown atlas:atlas /data; \
    python -m pip uninstall -y pip; \
    apk del busybox ca-certificates alpine-baselayout

# Copy the stripped filesystem so no BusyBox layers ship in the runtime.
FROM scratch
COPY --from=runtime / /
ENV PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" LANG=C.UTF-8
RUN ["python", "-c", "import os; os.makedirs('/tmp', exist_ok=True); os.chmod('/tmp', 0o1777)"]
RUN ["python", "-c", "import sqlite3, ssl, pathlib; assert not pathlib.Path('/bin/busybox').exists(); assert ssl.create_default_context().get_ca_certs(); sqlite3.connect(':memory:').execute('create virtual table t using fts5(x)')"]
WORKDIR /app
COPY --from=builder /app/.venv .venv
COPY LICENSE NOTICE COMMERCIAL-LICENSE.md ./
ENV PATH="/app/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 CHATGPT_ARCHIVE_APP_SYNC=0 CHATATLAS_PORT=8080
USER 1000:1000
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['CHATATLAS_PORT']+'/healthz',timeout=3)"]
CMD ["gunicorn","-c","python:chatatlas.gunicorn_conf","chatatlas.server:application()"]
