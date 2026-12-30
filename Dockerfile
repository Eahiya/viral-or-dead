# Shared by the API and the worker: both need Python, FFmpeg and the workspace packages.
FROM astral/uv:0.11 AS uv

FROM ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates ffmpeg python3 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON=/usr/bin/python3 UV_COMPILE_BYTECODE=1 \
    PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY apps/api apps/api
COPY apps/worker apps/worker
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev
# The folder must belong to vod, or the uploads volume starts out owned by root.
RUN useradd --create-home vod && install -d -o vod -g vod /data/uploads
USER vod
