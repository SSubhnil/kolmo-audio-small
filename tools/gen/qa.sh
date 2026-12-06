#!/usr/bin/env bash
# QA 1-4 of the intro-vs-outro builds, from the repo root, after tools/gen/build.sh. No model calls; docker; network
# only for validate_env.sh's mini-swe-agent install step.
#   1 schema       tools/gen/qa.py schema blog
#   2 determinism  a second build into a temp dir is byte-identical to blog/<build> and to the build reports
#   3, 4           each task's scripts/validate_env.sh: agent and verifier images, leak checks, render.py sanity, and
#                  the verifier fixtures in Harbor's separate mode (answer key -> 1, no-op starter -> 0, cheats -> 0)
# Usage: bash tools/gen/qa.sh [1|2|3]   (default: all)
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
PY="taskset -c 0,1 uv run -q --no-project --python 3.12 --with numpy==2.2.6 python"
BUILDS=$(jq -r '.builds | keys[]' tools/gen/c2_config.json)
want="${1:-all}"; FAIL=0
if [ "$want" = all ] || [ "$want" = 1 ]; then
  echo "== 1 schema"; $PY tools/gen/qa.py schema blog || FAIL=1
fi
if [ "$want" = all ] || [ "$want" = 2 ]; then
  echo "== 2 determinism"
  D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
  bash tools/gen/build.sh --out "$D/tasks" --report-dir "$D/out" > "$D/build.log" 2>&1 || { echo "FAIL second build"; tail -5 "$D/build.log"; FAIL=1; }
  for b in $BUILDS; do
    $PY tools/gen/qa.py same "blog/$b" "$D/tasks/$b" || FAIL=1
    cmp -s "tools/gen/out/$b.report.json" "$D/out/$b.report.json" && echo "ok   report $b.report.json identical" || { echo "FAIL report $b.report.json differs"; FAIL=1; }
  done
fi
if [ "$want" = all ] || [ "$want" = 3 ]; then
  echo "== 3, 4 validate_env.sh (oracle round trip, no-op fails, fixtures)"
  # validate_env.sh calls python3 on the host; this container has none, so put uv's CPython 3.12 first on PATH.
  shim=$(mktemp -d); ln -s "$(uv python find 3.12)" "$shim/python3"
  for b in $BUILDS; do
    PATH="$shim:$PATH" bash "blog/$b/scripts/validate_env.sh" "blog/$b" || FAIL=1
  done
  rm -rf "$shim"
fi
echo "QA RESULT: $([ $FAIL = 0 ] && echo PASS || echo FAIL)"
exit $FAIL
