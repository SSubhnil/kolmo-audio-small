# Task notes (not part of the agent's environment)

`kolmo-audio-a-disclosed`: the control for `kolmo-audio-a`. Same 40 files, same T = 71,000 bytes, same output
contract, grading, limits and 300-step budget. The one difference: the integer synthesiser that rendered the corpus
is given to the agent as source in `/app/synth/` and described in the instruction. The agent still has to find
each file's parameters (instrument presets and note events) from the audio and store them compactly. The note
generator (the pattern grammar that chose the notes), the configs, the seeds and every file's parameters are not
given.

Purpose: if `kolmo-audio-a` fails and this control passes, the failing capability is
discovering the generating mechanism, not transcribing 7,683 notes or the step budget. If the control also fails,
the failure is in parameter extraction, a different claim.

## What `/app/synth/` holds

- `synth.py`: `tools/taskbuild/kolmo/synth.py` (= `solution/synth.py`), the program that rendered the corpus,
  unchanged except the first line of its docstring (it said "hidden"). `scripts/validate_env.sh` checks this against the generator copy.
  It includes the features this corpus does not use (FM, kit, echo, stereo, vibrato, detune); the instruction says
  which are unused.
- `render.py`: a 20-line CLI, `python3 /app/synth/render.py PARAMS.json OUT.wav`, one file dict as JSON.
- `example.json`: a made-up two-note file in that format (values chosen off the grammar's grids, so it says
  nothing about the generator's choices).

Not given: `grammar.py`, `configs/`, `pack.py`, `packer.py`, `oracle_main.py`, `build.py`, the calibration,
`solution/params.json` and the answer key.

## Expected result and margin

Expected to pass. Storing every file's parameters as JSON + xz next to the plain synth source is 44,554 bytes
(0.63 x T); the answer key is 23,508 bytes (0.33 x T). The generic baselines are those of `kolmo-audio-a`
(flac -8 24,940,282 B = 351 x T; xz -9e 27,185,260 B = 383 x T; zstd -22 30,400,993 B = 428 x T;
brotli -11 27,548,782 B = 388 x T). Leak in the intended direction: the agent may render its parameter guesses with the
given program and compare them with the audio; that is the point of the control.

## Differences from `kolmo-audio-a` (everything else is identical, checked by `cmp`)

- `instruction.md`: the first paragraph says the files were rendered by `/app/synth/`; a section "The synthesiser"
  describes the interface; the scale paragraph, the grading container ("no `/app/synth`") and the check.py line
  follow from that.
- `environment/Dockerfile`: copies `synth/` to `/app/synth`.
- `environment/check.py`: also makes `/app/synth` unreadable while the decoder runs (grading has no `/app/synth`),
  so a `decompress.py` that imports it fails locally as it would at grading.
- `scripts/validate_env.sh`: the leak scan expects synth.py in `/app/synth` only and still requires the grammar,
  configs, calibration and answer key to be absent; adds checks that `/app/synth` holds exactly the three files,
  that its synth.py is the generator's, that `render.py` reproduces corpus files from the answer key's parameters,
  and that check.py hides `/app/synth`; uses its own container label `kolmo-ad-check`.
- `task.toml`: tags, description and the expert-time estimate only. `tests/`, `solution/` (synth.py, oracle_main.py,
  params.json, packer.py, solve.sh: the answer key is built from these, as in a), `scripts/fixtures/`, the corpus
  and `audio.sha256` are byte-identical to `kolmo-audio-a`. `params.json` stays in `solution/` only;
  it never reaches the agent's image.

The corpus, the T rule, the partial-understanding encoders, grading, anti-cheat and the family are described in the README
that `tools/taskbuild/kolmo/build.py` writes.
