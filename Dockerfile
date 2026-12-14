# One container: FastAPI serves the API and the static Next.js site.

# 1. Build the frontend to static files
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2. Compile the C++ extension and build wheels for everything
FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY pyproject.toml CMakeLists.txt README.md ./
COPY cpp cpp
COPY src src
RUN pip wheel --no-cache-dir ".[web]" -w /wheels

# 3. Real data: the database and model that the "Build data" workflow publishes
#    to the data-latest release. A database placed in deploy/data takes priority.
#    ADD re-downloads on every build and reuses the cache only if the files are
#    unchanged, so each deploy after a monthly data build picks up the new data.
FROM python:3.12-slim AS data
ARG DATA_RELEASE=https://github.com/EMoon-03/Aviation-Safety-Explorer/releases/download/data-latest
ADD ${DATA_RELEASE}/avsafe.db.gz /tmp/release/avsafe.db.gz
ADD ${DATA_RELEASE}/models.tar.gz /tmp/release/models.tar.gz
COPY deploy/data /data
RUN if [ -f /data/avsafe.db ]; then \
        echo "Using the database in deploy/data"; \
    else \
        gunzip -c /tmp/release/avsafe.db.gz > /data/avsafe.db \
        && rm -rf /data/models && tar -xzf /tmp/release/models.tar.gz -C /data \
        && echo "Using the data-latest release"; \
    fi

# 4. Slim runtime image (no compilers, no downloads)
FROM python:3.12-slim
WORKDIR /app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels && useradd --create-home app
COPY --from=web /web/out /app/web
COPY --from=data /data /app/data
COPY --chmod=755 deploy/start.sh /app/start.sh
USER app

# Read-only at runtime: the API opens the database in read-only mode.
# If no database is present, start.sh builds demo data and the site shows a banner.
ENV AVSAFE_DB=/app/data/avsafe.db \
    AVSAFE_MODEL_DIR=/app/data/models \
    AVSAFE_WEB_DIR=/app/web \
    PORT=8080
EXPOSE 8080
CMD ["/app/start.sh"]
