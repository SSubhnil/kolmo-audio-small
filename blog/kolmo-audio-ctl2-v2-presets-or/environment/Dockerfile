# The agent's image. Python 3.12 + numpy, a C toolchain and the generic compressors (flac, xz, zstd,
# brotli, lz4, bzip2). /app/audio holds the corpus: it is stored in the task as FLAC (audio/) and decoded here, then
# checked against audio.sha256, so the WAV bytes are exactly the generated ones. /app/synth holds the synthesiser that
# rendered the corpus (disclosed in this control task). The note generator, the configs and every file's note events
# are not in this image, nor anywhere in the task's environment/ or tests/. Presets arm: /app/presets holds every file's presets.
FROM python:3.12-slim@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential flac xz-utils zstd brotli lz4 bzip2 procps util-linux \
    && rm -rf /var/lib/apt/lists/*
RUN pip install numpy==2.2.6
# One COPY and one RUN (few layers): decode and hash-check the corpus, put the starter, the synthesiser, check.py
# and the timer in place.
COPY . /tmp/build/
RUN set -e; mkdir -p /app/audio; cd /tmp/build \
    && for f in audio/*.flac; do flac -d -s -o "/app/audio/$(basename "$f" .flac).wav" "$f"; done \
    && (cd /app/audio && sha256sum -c --quiet /tmp/build/audio.sha256) \
    && [ "$(ls /app/audio | wc -l)" = "$(wc -l < audio.sha256)" ] \
    && touch -d @1767225600 /app/audio/*.wav \
    && cp -r dist_starter /app/dist && cp -r synth /app/synth && cp -r presets /app/presets && cp check.py timer.sh /app/ && chmod +x /app/timer.sh \
    && cd / && rm -rf /tmp/build
WORKDIR /app
CMD ["/bin/bash"]
