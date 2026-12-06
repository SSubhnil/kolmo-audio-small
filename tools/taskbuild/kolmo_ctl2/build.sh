#!/usr/bin/env bash
# Build blog/kolmo-audio-ctl2-v2 from this directory's config (repo root). Reproducible; pinned numpy; 2 CPUs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
docker image inspect kolmo-tools:dev >/dev/null 2>&1 || docker build -q -t kolmo-tools:dev -f tools/taskbuild/kolmo/tools.Dockerfile tools/taskbuild/kolmo >/dev/null
exec taskset -c 0,1 uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/taskbuild/kolmo_ctl2/build.py "$@"
