#!/usr/bin/env bash
# make_orp_task.sh [blog/<task>-or] — make blog/<task>-orp (default blog/kolmo-audio-ctl2-v2-orp): the OpenRouter copy with pinned providers: GLM-5.3-Flash and
# DeepSeek V4.1 Flash under the same mini-swe-agent harness as -or, each pinned to one tool-capable provider.
# Only change from the -or copy: egress/gateway_inspect.py = tools/blog/egress/gateway_inspect_orp.py.
# 16 Nov 2026: optional source argument, for the presets arm (blog/kolmo-audio-ctl2-v2-presets-or -> -presets-orp).
set -euo pipefail
src="${1:-blog/kolmo-audio-ctl2-v2-or}"; src="${src%/}"; case "$src" in blog/*-or) ;; *) echo "ERROR: source must be blog/<task>-or" >&2; exit 2 ;; esac
final="${src}p"
tmp="$(mktemp -d "blog/.orp.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
dst="$tmp/x"; cp -a "$src" "$dst"; find "$dst" -name __pycache__ -prune -exec rm -rf {} +
gi="$dst/environment/egress/gateway_inspect.py"
cmp -s "$gi" "$(dirname "${BASH_SOURCE[0]}")/egress/gateway_inspect_or.py" || { echo "ERROR: $src inspector is not gateway_inspect_or.py" >&2; exit 1; }
cp "$(dirname "${BASH_SOURCE[0]}")/egress/gateway_inspect_orp.py" "$gi"
rm -rf "$final"; mv "$dst" "$final"; echo "OpenRouter copy with pinned providers: $final"; diff -rq "$src" "$final" || true
