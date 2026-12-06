#!/usr/bin/env bash
# make_arm_task.sh hint|presets [blog/kolmo-audio-ctl2-v2] — make blog/<task>-<arm>: one instruction-only arm of the
# Readout fixed before each arm's first trial. Built 14 Nov 2026; nothing is launched.
#   hint     one added paragraph in instruction.md; the agent's image, audio, synth, tests and solution are unchanged.
#   presets  each file's true presets as /app/presets/<stem>.json ({"name", "presets"}), events hidden. instruction.md
#            says so; check.py also makes /app/presets unreadable during its run (grading has no /app/presets);
#            Dockerfile copies environment/presets/ to /app/presets. The presets come from solution/params.json
#            (gitignored, like the generated environment/presets/).
#   vocab    (added 27 Nov 2026) one added paragraph in instruction.md: the
#            generator's value lists per role (tools/taskbuild/kolmo/grammar.py preset() and the hat override), no
#            per-file information. Image, audio, synth, tests and solution unchanged, as for hint.
#   told     (added 29 Nov 2026) source must be a clean-note build
#            (blog/kolmo-audio-ctl2-v2-c2a or -c2b). One added sentence in instruction.md states that the isolated notes
#            exist (a fact about the files, no method advice). Everything else unchanged.
# Everything else stays byte-identical (39 WAVs, T = 63,000, harness, grader, oracle). Every replacement must match
# exactly once or the build fails. Check after building: oracle 1 and no-op 0, output to blog-jobs/validation.
set -euo pipefail
arm="${1:-}"; case "$arm" in hint|presets|vocab|told) ;; *) echo "usage: make_arm_task.sh hint|presets|vocab|told [src]" >&2; exit 2 ;; esac
src="${2:-blog/kolmo-audio-ctl2-v2}"; src="${src%/}"
name="$(basename "$src")"; final="blog/$name-$arm"
[ -f "$src/task.toml" ] || { echo "no task at $src" >&2; exit 2; }
[ -z "$(find "$src" -name __pycache__)" ] || { echo "ERROR: __pycache__ in $src (remove it; it changes the checksum)" >&2; exit 1; }
command -v jq >/dev/null || { echo "ERROR: jq needed" >&2; exit 2; }
tmp="$(mktemp -d "blog/.$name-$arm.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
dst="$tmp/$name"; cp -a "$src" "$dst"

# replace FILE OLD NEW: literal, exactly one occurrence (perl, no regex in OLD/NEW).
replace() {
  local f="$1"
  OLD="$2" NEW="$3" perl -0777 -i -pe '
    BEGIN { $o = $ENV{OLD}; $n = $ENV{NEW} }
    $c = () = /\Q$o\E/g;
    die "ERROR: expected 1 match, found $c in '"$f"'\n" unless $c == 1;
    s/\Q$o\E/$n/;' "$f"
}

I="$dst/instruction.md"
case "$arm" in
hint)
  # One paragraph; placed at the end of "The synthesiser".
  replace "$I" "counts towards its size.

Make \`/app/dist/\` as small" "counts towards its size.

Two things to know when you recover parameters. First, the instrument presets of a file can hold values (attack, decay, sustain, release) that the solo and duet files do not contain, so do not limit a search to the values you find there. Second, before a note's decay ends (A + D samples after its start), every decay D and sustain S with the same slope (65536 - S) / D render identical samples, so if another note starts before then, the audio up to that point cannot tell such pairs apart. Keep every candidate that still matches, and choose between them only once later audio separates them.

Make \`/app/dist/\` as small"
  sed -i 's/"kolmo-audio-ctl2", "control"\]/"kolmo-audio-ctl2", "control", "arm-hint"]/' "$dst/task.toml"
  grep -q '"arm-hint"\]' "$dst/task.toml" || { echo "ERROR: tag not set" >&2; exit 1; }
  ;;
presets)
  P="$dst/solution/params.json"
  [ -f "$P" ] || { echo "ERROR: $P missing (gitignored; rebuild $src with tools/taskbuild/kolmo_ctl2/build.sh)" >&2; exit 1; }
  mkdir "$dst/environment/presets"
  n=0
  while IFS= read -r line; do
    fn="$(jq -r .name <<<"$line")"
    jq -c '{name, presets}' <<<"$line" > "$dst/environment/presets/${fn%.wav}.json"
    n=$((n + 1))
  done < <(jq -c '.files[]' "$P")
  [ "$n" = "$(ls "$dst/environment/audio" | wc -l)" ] || { echo "ERROR: $n preset files for $(ls "$dst/environment/audio" | wc -l) audio files" >&2; exit 1; }
  for a in "$dst"/environment/audio/*.flac; do b="$(basename "$a" .flac)"; [ -f "$dst/environment/presets/$b.json" ] || { echo "ERROR: no presets for $b" >&2; exit 1; }; done

  replace "$I" "The parameters are not on this machine: find each file's parameters from its audio, and store them compactly." \
"Each file's instrument presets are given in \`/app/presets/\`; its note events are not on this machine: find each file's note events from its audio, and store the parameters compactly."
  replace "$I" "- Your \`decompress.py\` may contain any part of this program, but \`/app/synth/\` is not available at grading:" \
"- \`/app/presets/NAME.json\` holds, for the file \`/app/audio/NAME.wav\`, its instrument presets: \`presets\` is the list of preset tuples (A, D, S, R, p1, p2, lfo_inc, lfo_depth) in the order the file's events index them, exactly as in its parameters. The note events, including which preset each note uses, are not given.
- Your \`decompress.py\` may contain any part of this program and of the presets, but \`/app/synth/\` and \`/app/presets/\` are not available at grading:"
  replace "$I" "It has no network, no \`/app/audio\` and no \`/app/synth\`." "It has no network, no \`/app/audio\`, no \`/app/synth\` and no \`/app/presets\`."
  replace "$I" "with \`/app/audio\` and \`/app/synth\` unreadable during the run." "with \`/app/audio\`, \`/app/synth\` and \`/app/presets\` unreadable during the run."

  C="$dst/environment/check.py"
  replace "$C" 'AUDIO, DIST, SYNTH = "/app/audio", "/app/dist", "/app/synth"' 'AUDIO, DIST, SYNTH, PRESETS = "/app/audio", "/app/dist", "/app/synth", "/app/presets"'
  replace "$C" "for d in (AUDIO, SYNTH) if os.path.isdir(d)]" "for d in (AUDIO, SYNTH, PRESETS) if os.path.isdir(d)]"
  replace "$C" "the time and address-space limits below, and /app/audio and /app/synth unreadable for the duration (grading has
neither)." "the time and address-space limits below, and /app/audio, /app/synth and /app/presets unreadable for the duration
(grading has none of them)."

  D="$dst/environment/Dockerfile"
  replace "$D" "&& cp -r dist_starter /app/dist && cp -r synth /app/synth &&" "&& cp -r dist_starter /app/dist && cp -r synth /app/synth && cp -r presets /app/presets &&"
  replace "$D" "The note generator, the configs and every file's parameters
# are not in this image, nor anywhere in the task's environment/ or tests/." "The note generator, the configs and every file's note events
# are not in this image, nor anywhere in the task's environment/ or tests/. Presets arm: /app/presets holds every file's presets."

  sed -i 's/"kolmo-audio-ctl2", "control"\]/"kolmo-audio-ctl2", "control", "arm-presets"]/' "$dst/task.toml"
  grep -q '"arm-presets"\]' "$dst/task.toml" || { echo "ERROR: tag not set" >&2; exit 1; }
  ;;
vocab)
  # Values from tools/taskbuild/kolmo/grammar.py preset() (DRUM_D; hat override in make_file); cross-checked 27 Nov 2026:
  # all 127 presets of solution/params.json fall in exactly these role sets, p1 only on square, p2/lfo always 0.
  replace "$I" "counts towards its size.

Make \`/app/dist/\` as small" "counts towards its size.

How the presets were drawn. Every preset in this corpus comes from the lists below; nothing here is specific to a file. Each of attack A, decay D, sustain S and release R takes one value from the list for the preset's role, independently of the others. Lead, bass and solo parts: A in {16, 32, 64, 128, 256, 512}, D in {256, 512, 1024, 2048, 4096}, S in {16384, 24576, 32768, 49152, 65536}, R in {128, 256, 512, 1024, 2048}. Pads: A in {1024, 2048, 4096}, D in {2048, 4096}, S in {40000, 52000}, R in {2048, 4096}. Drums: A in {8, 16, 32}, D in {800, 1600, 2400}, S = 0, R in {64, 128}. Hi-hats: A in {8, 16, 32}, D in {200, 300, 400}, S = 0, R = 32. Square-wave presets (instrument 0) have a pulse width p1 in {32, 64, 96, 128, 160, 192}; every other preset has p1 = 0, and p2, lfo_inc and lfo_depth are 0 in every preset. The lists say which values are possible, not which ones a file uses.

Make \`/app/dist/\` as small"
  sed -i 's/"kolmo-audio-ctl2", "control"\]/"kolmo-audio-ctl2", "control", "arm-vocab"]/' "$dst/task.toml"
  grep -q '"arm-vocab"\]' "$dst/task.toml" || { echo "ERROR: tag not set" >&2; exit 1; }
  ;;
told)
  case "$name" in kolmo-audio-ctl2-v2-c2a|kolmo-audio-ctl2-v2-c2b) ;; *) echo "ERROR: told needs a clean-note build as src" >&2; exit 2 ;; esac
  replace "$I" "A few of the files contain a single instrument playing isolated notes." \
"A few of the files contain a single instrument playing isolated notes. Every \`_duet\` and \`_full\` file also contains one isolated note per instrument preset of that file, played alone either before or after its music."
  sed -i -E 's/("arm-c2[ab]")\]/\1, "arm-told"]/' "$dst/task.toml"
  grep -q '"arm-told"\]' "$dst/task.toml" || { echo "ERROR: tag not set" >&2; exit 1; }
  ;;
esac

# Task notes (README, not in the agent's image): say which arm this is.
replace "$dst/README.md" "# Task notes (not part of the agent's environment)" "# Task notes (not part of the agent's environment)

**Arm \`$arm\`**, built by \`tools/blog/make_arm_task.sh $arm\` from \`$src\`. Only instruction.md$( [ "$arm" = presets ] && echo ", /app/presets, check.py and the Dockerfile" ) and this note differ from it."

rm -rf "$final"; mv "$dst" "$final"
echo "arm $arm: $final"
diff -rq "$src" "$final" || true
