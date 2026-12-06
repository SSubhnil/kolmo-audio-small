#!/usr/bin/env bash
# Mocked-model run of harness v2 inside this task's image: tools/blog/dryrun_in_task_container.sh with this task's
# instruction and 2 CPUs / 4 GiB. No model is called; the container has no network while the agent runs.
# Usage (repo root): [CFG=tools/mswea-300v2.yaml] bash tools/taskbuild/kolmo_ctl2/dryrun.sh [image] [outdir]
set -euo pipefail
img="${1:-kolmo-audio-ctl2-v2-agent:check}"; out="${2:-blog-jobs/validation/dryrun-ctl2-$(date -u +%Y%m%d-%H%M%S)}"
T=blog/kolmo-audio-ctl2-v2; CFG=${CFG:-tools/mswea-300v2.yaml}; name="ctl2-dryrun-$$"
mkdir -p "$out"
docker run -d --cpus 2 --memory 4g --name "$name" "$img" sleep infinity >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker exec "$name" bash -c 'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl build-essential git >/dev/null'
docker exec "$name" bash -c 'set -euo pipefail; curl -LsSf https://astral.sh/uv/0.7.13/install.sh | sh >/dev/null 2>&1; source "$HOME/.local/bin/env"; uv tool install -q "mini-swe-agent==2.4.6" --with "litellm==1.104.6"; mini-swe-agent --help >/dev/null && echo "installed mini-swe-agent 2.4.6"'
for net in $(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$name"); do docker network disconnect "$net" "$name"; done
docker exec "$name" bash -c 'python3 -c "import socket; socket.create_connection((\"1.1.1.1\", 443), 3)" 2>/dev/null && echo "NETWORK STILL UP" && exit 1 || echo "network: none"'
docker exec "$name" mkdir -p /tmp/mswea-config
docker cp "$CFG" "$name:/tmp/mswea-config/custom.yaml"
docker cp tools/blog/mswea_blog_dryrun.py "$name:/tmp/dryrun.py"
docker cp "$T/instruction.md" "$name:/tmp/instruction.md"
start=$(date +%s)
docker exec -w /app -e ANTHROPIC_API_KEY=DUMMY-not-a-real-key -e MSWEA_CONFIGURED=true \
  -e MSWEA_COST_TRACKING=ignore_errors -e LITELLM_LOCAL_MODEL_COST_MAP=True "$name" bash -c \
  '. "$HOME/.local/bin/env"; PY="$(uv tool dir)/mini-swe-agent/bin/python"; "$PY" /tmp/dryrun.py --yolo \
   --model=anthropic/claude-sonnet-5-5 --task="$(cat /tmp/instruction.md)" --output=/tmp/traj.json \
   -c mini -c /tmp/mswea-config/custom.yaml --cost-limit 22 --exit-immediately </dev/null' > "$out/mini-swe-agent.txt" 2>&1 || echo "agent exit=$?"
echo "agent wall time: $(( $(date +%s) - start )) s"
docker cp "$name:/tmp/traj.json" "$out/trajectory.json"
echo "trajectory: $out/trajectory.json"
