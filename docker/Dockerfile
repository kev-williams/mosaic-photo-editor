# Mosaic Photo-Editor in a container (backup option; the Mac app is recommended).
# AI features are not included: they need the computer's GPU, which Docker on a Mac can't use.
# Build and run from the repository root:  docker compose -f docker/docker-compose.yml up -d --build

# The interface. Node is only needed here, not in the finished image.
FROM node:22-slim AS web
WORKDIR /src/web
ENV NEXT_TELEMETRY_DISABLED=1
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY assets /src/assets
COPY web ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MALLOC_ARENA_MAX=2 \
    MOSAIC_DOCKER=1

RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

RUN useradd --create-home --uid 1000 mosaic && mkdir -p /data /state && chown mosaic:mosaic /data /state
COPY --chown=mosaic:mosaic mosaic ./mosaic
COPY --chown=mosaic:mosaic assets ./assets
COPY --from=web --chown=mosaic:mosaic /src/web/out ./web/out
USER mosaic

# The server listens on every address inside the container; docker-compose.yml publishes the port to
# 127.0.0.1 of this computer only.
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/api/health', timeout=4)"
CMD ["python", "-m", "mosaic.api", "--port", "8501"]
