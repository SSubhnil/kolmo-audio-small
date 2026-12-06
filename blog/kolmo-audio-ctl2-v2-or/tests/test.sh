#!/bin/bash
# Verifier for kolmo-audio-a. task.toml sets [verifier] environment_mode = "separate": Harbor runs this in a fresh
# container built from tests/Dockerfile and restores only the agent's /app/dist (and the egress log, evidence
# only) into it. The script refuses to grade anywhere else, so nothing the agent did to its own container can
# reach the grading. tests/grade.py does the grading; this wrapper cleans the environment, kills stray processes,
# and makes every directory the decoder must not read root-only while it runs.
if [ -z "${KOLMO_CLEAN_ENV:-}" ]; then
    exec /usr/bin/env -i KOLMO_CLEAN_ENV=1 PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root /bin/bash "$0" "$@"
fi
L=/logs/verifier
mkdir -p "$L"
find "$L" -mindepth 1 -maxdepth 1 ! -name test-stdout.txt -exec rm -rf {} +
cp /var/log/egress/egress.jsonl "$L/egress.jsonl" 2>/dev/null || echo 'no egress log' > "$L/egress.jsonl"
echo 0 > "$L/reward.txt"; echo '{"reward": 0}' > "$L/reward.json"

# Stray processes (none expected in a fresh container): freeze and kill everything but pid 1 and our ancestors.
keep=" 1 $$ "; p=$PPID
while [ "${p:-0}" -gt 1 ]; do
  keep+="$p "; st=""; read -r st < "/proc/$p/stat" 2>/dev/null || break; st=${st##*) }; set -- $st; p=$2
done
others() {
  n=0
  for d in /proc/[0-9]*; do
    pid=${d#/proc/}; case "$keep" in *" $pid "*) continue ;; esac
    st=""; read -r st < "$d/stat" 2>/dev/null || continue; st=${st##*) }
    [ "${st%% *}" = Z ] && continue
    if [ "$1" != STOP ]; then
      read -r _state ppid _rest <<< "$st"
      if [ "$ppid" = 1 ]; then
        case "$(readlink "$d/exe" 2>/dev/null)" in /usr/bin/sleep|/bin/sleep) continue ;; esac
      fi
    fi
    if [ "$1" = count ]; then n=$((n + 1)); else kill -"$1" "$pid" 2>/dev/null && n=$((n + 1)); fi
  done
}
for round in 1 2 3; do others STOP; others KILL; done
set --
if [ ! -f /opt/verifier/kolmo-verifier ]; then
  echo '{"reward": 0, "error": "not_in_separate_verifier_container"}' > "$L/metrics.json"
  echo "refusing to grade outside the separate verifier container"
  exit 0
fi

# Root-only while the decoder runs: the grading data, the egress log, the corpus (if present) and every log
# directory but the verifier's own; restored afterwards.
declare -a locked
for d in /tests /var/log/egress /app/audio /logs/*; do
  [ -e "$d" ] || continue
  [ "$d" = /logs/verifier ] && continue
  locked+=("$(/usr/bin/stat -c %a "$d"):$d")
  /usr/bin/chmod 700 "$d"
done
/usr/local/bin/python3 -I /tests/grade.py
for e in "${locked[@]}"; do /usr/bin/chmod "${e%%:*}" "${e#*:}"; done
exit 0
