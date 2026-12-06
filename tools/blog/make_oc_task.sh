#!/usr/bin/env bash
# make_oc_task.sh [blog/kolmo-audio-ctl2-v2] — make blog/<task>-oc: the OpenCode copy of a blog task, for OpenCode Zen's
# free models run by Harbor's opencode agent (tools/blog/oc_agent.py).
# - egress GATEWAY_HOST: api.anthropic.com -> opencode.ai (docker-compose.yaml and the default in egress_proxy.py).
# - docker-compose.yaml: main gets cap_add SYS_RESOURCE (OOM priority of the harness, tools/blog/oc_agent.py).
# - egress_proxy.py: in the locked phase, CONNECT to opencode.ai is tunnelled blind (no TLS inspection). Zen refuses free
#   models when the request reaches it through the inspector's own TLS client ("Free models work in OpenCode"), so the
#   inspector cannot be used. The hostname lock stays: after the first opencode.ai connection only opencode.ai is reachable.
#   What replaces the inspector: the API key used was limited to free models (checked
#   10 Nov 2026), and each trial's model is checked afterwards from OpenCode's own log.
# - instruction.md: the harness lines describe mini-swe-agent; two edits make them true under OpenCode
#   (300 steps via OpenCode's agent step limit with no 20-step warning; no per-command minutes line; the 120 s line
#   stays, matching the default timeout of OpenCode's bash tool).
# Everything else stays byte-identical (audio, synth, check.py, tests, solution).
set -euo pipefail
src="${1:-blog/kolmo-audio-ctl2-v2}"; src="${src%/}"
name="$(basename "$src")"; final="blog/$name-oc"
[ -f "$src/task.toml" ] || { echo "no task at $src" >&2; exit 2; }
tmp="$(mktemp -d "blog/.$name-oc.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
dst="$tmp/$name"; cp -a "$src" "$dst"
find "$dst" -name __pycache__ -prune -exec rm -rf {} +   # caches are not part of the task
OLD="api.anthropic.com"; NEW="opencode.ai"
f="$dst/environment/docker-compose.yaml"
[ "$(grep -c "GATEWAY_HOST: $OLD\$" "$f")" = 1 ] || { echo "ERROR: GATEWAY_HOST: $OLD not found once in $f" >&2; exit 1; }
sed -i "s#GATEWAY_HOST: $OLD\$#GATEWAY_HOST: $NEW#" "$f"
# main gets CAP_SYS_RESOURCE so oc_agent.py can keep the OOM killer off the harness (see its docstring)
OLD_NET='  main:
    networks: [sandbox]
' NEW_NET='  main:
    networks: [sandbox]
    # OpenCode copy: lets oc_agent.py set the harness'"'"'s OOM priority to -1000 (tools/blog/oc_agent.py docstring)
    cap_add: [SYS_RESOURCE]
' perl -0777 -i -pe 'my $n = () = /\Q$ENV{OLD_NET}\E/g; die "main service anchor not found once ($n)\n" unless $n == 1; s/\Q$ENV{OLD_NET}\E/$ENV{NEW_NET}/' "$f"
f="$dst/environment/egress/egress_proxy.py"
# perl, not python3: the host image has no python3. Each anchor must occur exactly once.
OLD_DEF="os.environ.get(\"GATEWAY_HOST\", \"$OLD\")" NEW_DEF="os.environ.get(\"GATEWAY_HOST\", \"$NEW\")" \
OLD_INS='        else:
            await gateway_inspect.handle_connect(client_r, client_w, GATEWAY, port, log, pipe)
            return
' \
NEW_INS='        # OpenCode copy: tunnelled blind (Zen refuses free models through the inspector; see make_oc_task.sh)
' \
OLD_DOC='In the locked phase, CONNECT to GATEWAY_HOST is not tunnelled blind:' \
NEW_DOC='OpenCode copy: in the locked phase, CONNECT to GATEWAY_HOST is tunnelled blind (no inspection; see
tools/blog/make_oc_task.sh). The text below describes the other copies:' \
perl -0777 -i -pe '
  for my $a ($ENV{OLD_DEF}, $ENV{OLD_INS}, $ENV{OLD_DOC}) {
    my $n = () = /\Q$a\E/g; die "anchor not found exactly once ($n): $a\n" unless $n == 1;
  }
  s/\Q$ENV{OLD_DEF}\E/$ENV{NEW_DEF}/; s/\Q$ENV{OLD_INS}\E/$ENV{NEW_INS}/; s/\Q$ENV{OLD_DOC}\E/$ENV{NEW_DOC}/;
' "$f"
ins="$dst/instruction.md"
O1='(one step is one model call, which may run several commands); you will be warned 20 steps before the limit.' \
N1='(one step is one model call, which may run several commands).' \
O2='- Your session stops after 175 minutes; the line after each command shows how many are left.
' N2='' \
perl -0777 -i -pe '
  for my $a ($ENV{O1}, $ENV{O2}) { my $n = () = /\Q$a\E/g; die "anchor not found exactly once ($n): $a\n" unless $n == 1; }
  s/\Q$ENV{O1}\E/$ENV{N1}/; s/\Q$ENV{O2}\E/$ENV{N2}/;
' "$ins"
rm -rf "$final"; mv "$dst" "$final"
echo "OpenCode copy: $final"; diff -r "$src" "$final" || true
