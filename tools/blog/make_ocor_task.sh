#!/usr/bin/env bash
# make_ocor_task.sh — make blog/kolmo-audio-ctl2-v2-ocor: OpenCode (tools/blog/oc_agent.py) with OpenRouter :free models,
# the harness-comparison arm (10 Nov 2026; same models as the mini-swe-agent runs on blog/kolmo-audio-ctl2-v2-or).
# Built from blog/kolmo-audio-ctl2-v2-or, so the egress is the OpenRouter one, WITH TLS inspection and the free-model pin
# (OpenRouter has no client check; tested 10 Nov: OpenCode 1.19.5 calls only /api/v1/chat/completions, all allowed).
# Two changes, both as in tools/blog/make_oc_task.sh:
# - docker-compose.yaml: main gets cap_add SYS_RESOURCE (OOM priority of the harness, see oc_agent.py) and
#   NODE_EXTRA_CA_CERTS (OpenCode runs on Bun, which ignores SSL_CERT_FILE) for the inspector's CA.
# - instruction.md: the two mini-swe-agent-only harness lines (20-step warning, minutes line after each command).
set -euo pipefail
src=blog/kolmo-audio-ctl2-v2-or; final=blog/kolmo-audio-ctl2-v2-ocor
[ -f "$src/task.toml" ] || { echo "no task at $src" >&2; exit 2; }
tmp="$(mktemp -d "blog/.ocor.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
dst="$tmp/x"; cp -a "$src" "$dst"; find "$dst" -name __pycache__ -prune -exec rm -rf {} +
f="$dst/environment/docker-compose.yaml"
OLD_NET='  main:
    networks: [sandbox]
' NEW_NET='  main:
    networks: [sandbox]
    # OpenCode copy: lets oc_agent.py set the harness'"'"'s OOM priority to -1000 (tools/blog/oc_agent.py docstring)
    cap_add: [SYS_RESOURCE]
' OLD_CA='      CURL_CA_BUNDLE: /var/log/egress/ca-bundle.pem
' NEW_CA='      CURL_CA_BUNDLE: /var/log/egress/ca-bundle.pem
      NODE_EXTRA_CA_CERTS: /var/log/egress/ca-bundle.pem   # OpenCode (Bun) ignores SSL_CERT_FILE
' perl -0777 -i -pe 'for my $a ($ENV{OLD_NET}, $ENV{OLD_CA}) { my $n = () = /\Q$a\E/g; die "anchor not found once ($n): $a\n" unless $n == 1; }
  s/\Q$ENV{OLD_NET}\E/$ENV{NEW_NET}/; s/\Q$ENV{OLD_CA}\E/$ENV{NEW_CA}/;' "$f"
ins="$dst/instruction.md"
O1='(one step is one model call, which may run several commands); you will be warned 20 steps before the limit.' \
N1='(one step is one model call, which may run several commands).' \
O2='- Your session stops after 175 minutes; the line after each command shows how many are left.
' N2='' \
perl -0777 -i -pe 'for my $a ($ENV{O1}, $ENV{O2}) { my $n = () = /\Q$a\E/g; die "anchor not found once ($n): $a\n" unless $n == 1; }
  s/\Q$ENV{O1}\E/$ENV{N1}/; s/\Q$ENV{O2}\E/$ENV{N2}/;' "$ins"
rm -rf "$final"; mv "$dst" "$final"
echo "OpenCode-on-OpenRouter copy: $final"; diff -r "$src" "$final" || true
diff -q "$final/instruction.md" blog/kolmo-audio-ctl2-v2-oc/instruction.md && echo "instruction identical to the Zen OpenCode copy"
