# Verifier image for kolmo-audio-a (task.toml: [verifier] environment_mode = "separate"). Same base, tools and numpy as
# the agent's image, so decompress.py runs as it did there; no corpus, no generator. Harbor restores the agent's
# /app/dist into a fresh container of this image and runs /tests/test.sh.
FROM python:3.12-slim@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential flac xz-utils zstd brotli lz4 bzip2 procps util-linux \
    && rm -rf /var/lib/apt/lists/*
RUN pip install numpy==2.2.6
COPY . /tests
RUN mkdir -p /opt/verifier /app /logs/verifier && touch /opt/verifier/kolmo-verifier && chmod 700 /tests
WORKDIR /app
