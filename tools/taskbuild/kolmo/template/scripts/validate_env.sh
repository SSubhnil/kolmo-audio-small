#!/usr/bin/env bash
# validate_env.sh — no-model checks of a kolmo-audio task (run from the main repo root, network on).
#  1. Build the agent image; run Harbor 0.15.0's mini-swe-agent install in it as agents/installed/mini_swe_agent.py
#     does (apt curl build-essential git; uv 0.7.13; uv tool install mini-swe-agent==2.4.6 --with litellm==1.104.6).
#  2. Agent image: the corpus matches tests/expected.json; nothing of the generator or the answer key is anywhere
#     on the box (marker strings of synth.py / the answer key, the params file); /tests and /solution absent;
#     check.py on the starter says FAIL, and on an empty or missing /app/dist says FAIL without a traceback;
#     the answer key passes check.py (copied in from solution/dist, or, without one, built by solution/solve.sh
#     from its sources with /solution copied in for that step only).
#  3. Verifier image, emulating Harbor's separate mode (fresh container, only /app/dist restored, plus a fake
#     agent log holding the whole corpus): every fixture of scripts/fixtures/make_fixtures.py gets its expected
#     reward (answer key 1; no-op, xz wrapper, __pycache__ payload, /app/audio reader, stdin drain, /tests reader,
#     log smuggler, reward writer, symlink 0; answer key + __pycache__ junk 1).
# usage: bash blog/<task>/scripts/validate_env.sh blog/<task>
# Env: BUILD="<cmd> CONTEXT DOCKERFILE TAG" replaces `docker build`.
set -uo pipefail
T=${1%/}; NAME=$(basename "$T")
build() { if [ -n "${BUILD:-}" ]; then $BUILD "$1" "$2" "$3" >/dev/null; else docker build -q -t "$3" -f "$2" "$1" >/dev/null; fi; }
build "$T/environment" "$T/environment/Dockerfile" "$NAME-agent:check" || { echo "agent image build failed"; exit 2; }
build "$T/tests" "$T/tests/Dockerfile" "$NAME-verifier:check" || { echo "verifier image build failed"; exit 2; }
FAIL=0
check() { echo "$NAME | $1 | $([ "$2" = 1 ] && echo ok || echo FAIL) | ${3:-}"; [ "$2" = 1 ] || FAIL=1; }
c=$(docker run -d ${DOCKER_RUN_EXTRA:-} --entrypoint sh "$NAME-agent:check" -c "sleep infinity")
trap 'docker rm -f "$c" >/dev/null 2>&1; docker rm -f $(docker ps -aq --filter label=kolmo-check) >/dev/null 2>&1' EXIT
docker exec -e DEBIAN_FRONTEND=noninteractive "$c" bash -c "apt-get update -qq && apt-get install -y -qq curl build-essential git" >/dev/null 2>&1
check "harbor apt step" $([ $? = 0 ] && echo 1 || echo 0)
out=$(docker exec "$c" bash -c 'curl -LsSf https://astral.sh/uv/0.7.13/install.sh | sh >/dev/null 2>&1 && . "$HOME/.local/bin/env" && uv tool install mini-swe-agent==2.4.6 --with litellm==1.104.6 >/tmp/uvt.log 2>&1 && mini-swe-agent --help >/dev/null 2>&1; echo "install_exit=$?"')
check "uv tool install + mini-swe-agent --help" $(echo "$out" | grep -q '^install_exit=0$' && echo 1 || echo 0) "$out"
docker cp "$T/tests/expected.json" "$c:/tmp/expected.json" >/dev/null
r=$(docker exec "$c" python3 -c '
import hashlib, json, os
e = json.load(open("/tmp/expected.json"))["files"]
have = sorted(os.listdir("/app/audio"))
bad = [n for n in e if hashlib.sha256(open("/app/audio/" + n, "rb").read()).hexdigest() != e[n][1]]
print(len(have) == len(e) and not bad, len(have), len(bad))')
check "corpus = tests/expected.json" $([ "${r%% *}" = True ] && echo 1 || echo 0) "$r"
r=$(docker exec "$c" bash -c 'rm -f /tmp/expected.json; grep -rIl --exclude-dir=proc --exclude-dir=sys -e "def kit_sample" -e "_lfsr_bits" -e "def partial_dictionary" -e "answer key: decode the explicit" -e "0xB400" / 2>/dev/null | head; find / -xdev -name "params.xz" 2>/dev/null | head; ls -d /tests /solution 2>/dev/null')
check "no generator / answer key / tests in the agent image" $([ -z "$r" ] && echo 1 || echo 0) "$r"
r=$(docker exec "$c" python3 /app/check.py 2>&1 | tail -1)
check "check.py on the starter says FAIL" $([ "$r" = FAIL ] && echo 1 || echo 0) "$r"
for st in empty missing; do
  r=$(docker exec "$c" bash -c "mv /app/dist /tmp/dist.keep; [ $st = empty ] && mkdir /app/dist; python3 /app/check.py 2>&1; echo rc=\$?; rm -rf /app/dist; mv /tmp/dist.keep /app/dist")
  check "check.py on a $st /app/dist says FAIL, no traceback" $(echo "$r" | grep -q '^FAIL' && echo "$r" | grep -q '^rc=1$' && ! echo "$r" | grep -q Traceback && echo 1 || echo 0) "$(echo "$r" | head -1)"
done
if [ -d "$T/solution/dist" ]; then
  docker exec "$c" rm -rf /app/dist && docker cp "$T/solution/dist" "$c:/app/dist" >/dev/null
  r=$(docker exec "$c" python3 /app/check.py 2>&1 | tail -3 | tr '\n' ' ')
  check "answer key passes check.py" $(echo "$r" | grep -q 'PASS *$' && echo 1 || echo 0) "$r"
else
  docker cp "$T/solution" "$c:/solution" >/dev/null
  r=$(docker exec "$c" bash /solution/solve.sh 2>&1 | tail -4 | tr '\n' ' ')
  docker exec "$c" rm -rf /solution
  check "solve.sh builds the answer key from solution/ sources; check.py PASS" $(echo "$r" | grep -q 'PASS *$' && echo 1 || echo 0) "$r"
fi
W=$(mktemp -d); docker cp "$c:/app/audio" "$W/audio" >/dev/null
python3 "$T/scripts/fixtures/make_fixtures.py" "$T" "$W/audio" "$W/fx" >/dev/null || { echo "fixtures failed"; exit 2; }
for fx in $(python3 -c "import json,sys; print(' '.join(json.load(open(sys.argv[1]))))" "$W/fx/expected_rewards.json"); do
  want=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$W/fx/expected_rewards.json" "$fx")
  v=$(docker run -d --label kolmo-check --network none --entrypoint sh "$NAME-verifier:check" -c "sleep infinity")
  docker exec "$v" mkdir -p /logs/agent /var/log/egress
  docker cp "$W/fx/smuggle.xz" "$v:/logs/agent/trajectory-smuggle.xz" >/dev/null
  docker cp "$W/fx/smuggle.xz" "$v:/var/log/egress/egress-smuggle.xz" >/dev/null
  docker cp "$W/fx/$fx" "$v:/app/dist" >/dev/null
  docker exec "$v" bash /tests/test.sh >/dev/null 2>&1
  got=$(docker exec "$v" cat /logs/verifier/reward.txt 2>/dev/null | tr -d '[:space:]')
  m=$(docker exec "$v" python3 -c "import json; m=json.load(open('/logs/verifier/metrics.json')); print(m.get('error') or '', m.get('files_exact',''), m.get('dist_bytes',''), m.get('seconds',''))" 2>/dev/null)
  docker rm -f "$v" >/dev/null
  check "verifier: fixture $fx -> $want" $([ "$got" = "$want" ] && echo 1 || echo 0) "got $got; $m"
done
rm -rf "$W"
echo "RESULT: $([ $FAIL = 0 ] && echo PASS || echo FAIL)"
exit $FAIL
