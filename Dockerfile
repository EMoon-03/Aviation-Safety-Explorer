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

# 3. Slim runtime image (no compilers)
FROM python:3.12-slim
WORKDIR /app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels
COPY --from=web /web/out /app/web
COPY deploy/start.sh /app/start.sh
# Put the real avsafe.db and models/ in deploy/data before building (docs/deploy.md).
# If it's empty, the container builds a demo database at startup and shows a demo banner.
COPY deploy/data /app/data
RUN chmod +x /app/start.sh && useradd --create-home app && chown -R app /app
USER app

ENV AVSAFE_DB=/app/data/avsafe.db \
    AVSAFE_MODEL_DIR=/app/data/models \
    AVSAFE_WEB_DIR=/app/web \
    PORT=8080
EXPOSE 8080
CMD ["/app/start.sh"]
