#!/usr/bin/env bash
# make_or_task.sh [blog/kolmo-audio-ctl2-v2] — make blog/<task>-or: the OpenRouter copy of a blog task, for free models
# through openrouter.ai with the unchanged harness v2 (mini-swe-agent 2.4.6, tools/mswea-300v2-or.yaml).
# - egress GATEWAY_HOST: api.anthropic.com -> openrouter.ai (docker-compose.yaml and the default in egress_proxy.py).
# - egress/gateway_inspect.py: replaced by tools/blog/egress/gateway_inspect_or.py (chat-completions endpoint, free-model
#   pin, no OpenRouter routing or server-side features).
# Everything else stays byte-identical (instruction, audio, synth, tests, solution). The ANTHROPIC_BASE_URL lines stay:
# nothing in the agent phase uses them, and api.anthropic.com is refused once the proxy locks.
set -euo pipefail
src="${1:-blog/kolmo-audio-ctl2-v2}"; src="${src%/}"
name="$(basename "$src")"; final="blog/$name-or"
[ -f "$src/task.toml" ] || { echo "no task at $src" >&2; exit 2; }
[ -z "$(find "$src" -name __pycache__)" ] || { echo "ERROR: __pycache__ in $src" >&2; exit 1; }
tmp="$(mktemp -d "blog/.$name-or.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
dst="$tmp/$name"; cp -a "$src" "$dst"
OLD="api.anthropic.com"; NEW="openrouter.ai"
f="$dst/environment/docker-compose.yaml"
[ "$(grep -c "GATEWAY_HOST: $OLD\$" "$f")" = 1 ] || { echo "ERROR: GATEWAY_HOST: $OLD not found once in $f" >&2; exit 1; }
sed -i "s#GATEWAY_HOST: $OLD\$#GATEWAY_HOST: $NEW#" "$f"
f="$dst/environment/egress/egress_proxy.py"
[ "$(grep -c "os.environ.get(\"GATEWAY_HOST\", \"$OLD\")" "$f")" = 1 ] || { echo "ERROR: GATEWAY_HOST default not found in $f" >&2; exit 1; }
sed -i "s#os.environ.get(\"GATEWAY_HOST\", \"$OLD\")#os.environ.get(\"GATEWAY_HOST\", \"$NEW\")#" "$f"
# The OpenRouter inspector was written against the base inspector (tools/blog/egress/gateway_inspect.py).
gi="$dst/environment/egress/gateway_inspect.py"
BASE_SHA=f365cf74d7dfce4a94e08571b095eee05426840205742be3f94b93761108b2df
[ "$(sha256sum "$gi" | cut -c1-64)" = "$BASE_SHA" ] || { echo "ERROR: $src's gateway_inspect.py changed; re-make tools/blog/egress/gateway_inspect_or.py" >&2; exit 1; }
cp "$(dirname "${BASH_SOURCE[0]}")/egress/gateway_inspect_or.py" "$gi"
rm -rf "$final"; mv "$dst" "$final"
echo "OpenRouter copy: $final"; diff -r "$src" "$final" | grep -E '^(diff|Only|[<>] .*(GATEWAY|ALLOWED_PATHS))' || true
