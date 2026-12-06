#!/usr/bin/env bash
# Which exact files of a saved archive were stored rather than rendered? Post-trial, no model call; grading is untouched.
# Runs a COPY of the dist's decompress.py once under strace, in a throwaway container (no network, 2 CPUs, 4 GiB, as
# nobody, clean environment, grading's time and address-space limits), then classify_stored.py reads the trace.
#   bash tools/taskbuild/kolmo_ctl2/classify_stored.sh DIST_DIR TASK_DIR OUT.json       (repo root)
set -euo pipefail
DIST=${1%/}; TASK=${2%/}; OUT=$3
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
docker image inspect kolmo-tools:dev >/dev/null 2>&1 || docker build -q -t kolmo-tools:dev -f "$HERE/../kolmo/tools.Dockerfile" "$HERE/../kolmo" >/dev/null
docker image inspect kolmo-ctl2-trace:dev >/dev/null 2>&1 || docker build -q -t kolmo-ctl2-trace:dev -f "$HERE/trace.Dockerfile" "$HERE" >/dev/null
name="kolmo-ctl2-classify-$$"; W=$(mktemp -d)
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$W"' EXIT
docker run -d --name "$name" --network none --cpus 2 --memory 4g --cap-add SYS_PTRACE kolmo-ctl2-trace:dev sleep infinity >/dev/null
docker exec "$name" mkdir -p /g
docker cp -q "$DIST" "$name:/g/d"
docker exec "$name" bash -c 'find /g/d -name __pycache__ -prune -exec rm -rf {} +; mkdir /g/out /g/tmp; chown 65534:65534 /g/out /g/tmp; chmod 711 /g; chmod -R a+rX /g/d; cd /g/d
  strace -f -y -qq -s 0 -e trace=read,pread64,readv,preadv,mmap,write,pwrite64,writev,sendfile,copy_file_range,execve -o /g/trace.txt \
    timeout -k 10 900 prlimit --as=3221225472 -- setpriv --reuid=65534 --regid=65534 --clear-groups -- \
    env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/g/tmp TMPDIR=/g/tmp LANG=C.UTF-8 /usr/local/bin/python3 /g/d/decompress.py /g/out </dev/null >/g/log 2>&1; echo $? >/g/rc
  (cd /g/out && find . -maxdepth 1 -type f -exec sha256sum {} + | sed "s#  \./#  #") > /g/sha.txt'
docker cp -q "$name:/g/trace.txt" "$W/trace.txt"; [ -z "${TRACE_KEEP:-}" ] || cp "$W/trace.txt" "$TRACE_KEEP"; docker cp -q "$name:/g/sha.txt" "$W/sha.txt"; docker cp -q "$name:/g/rc" "$W/rc"
uv run -q --no-project --python 3.12 python -I "$HERE/classify_stored.py" "$DIST" "$TASK" "$W/trace.txt" "$W/sha.txt" "$(cat "$W/rc")" "$OUT"
