# Task notes (not part of the agent's environment)

**Clip-free control of the presets arm**, built by `tools/gen/noclip_build.py` from `blog/kolmo-audio-ctl2-v2-presets-orp`. The 14 full mixes are made clip-free by velocity scaling; no trial on this task is reported.

`kolmo-audio-ctl2-v2`: 39 files, synthesiser given, harness v2, grading, limits and egress as
`blog/kolmo-audio-a-disclosed-v2`. It tests whether same-sample events cause the extraction failures. Rebuild with
`bash tools/taskbuild/kolmo_ctl2/build.sh`.

## The halves (never in the agent's image: `tests/halves.json`, this file, `solution/`)

- **Plain, 22 files:** all 5 solos and all 10 duets of the control; of its 25 full files, the first 7 by index (15_full..21_full). Fixed by index, without reading any trial's result on them. WAV bytes equal the control's (checked at build by SHA-256).
- **Separated, 17 files:** 10 duets and 7 full files from new seeds (7102000 + k), `grammar_sep.py`:
  no legato, and each voice on a fixed offset from the 16th-note tick, in sixteenths of a tick: lead 0, bass 8, pad 3, 7, 11,
  kick 10, snare 18 (kick + 8), hat 2 (kick - 8). Seeds that still had a shared sample through a release end were skipped
  (0 skipped, listed in the build report). The final assertion recomputes this from the event list.
- **Numbering:** solos keep their control names. Duets and full files are numbered from one seeded shuffle per kind
  across both halves (shuffle seed 39017), so a number says nothing about the half.
- **Timestamps:** all audio files carry one timestamp in the image (`flac -d` would otherwise pass on source times).

| file | half | control name | seed |
|---|---|---|---|
| 00_solo.wav | plain | 00_solo.wav | 4101000 |
| 01_solo.wav | plain | 01_solo.wav | 4101001 |
| 02_solo.wav | plain | 02_solo.wav | 4101002 |
| 03_solo.wav | plain | 03_solo.wav | 4101003 |
| 04_solo.wav | plain | 04_solo.wav | 4101004 |
| 05_duet.wav | separated |  | 7102000 |
| 06_duet.wav | plain | 10_duet.wav | 4101010 |
| 07_duet.wav | plain | 08_duet.wav | 4101008 |
| 08_duet.wav | separated |  | 7102004 |
| 09_duet.wav | plain | 14_duet.wav | 4101014 |
| 10_duet.wav | separated |  | 7102005 |
| 11_duet.wav | plain | 07_duet.wav | 4101007 |
| 12_duet.wav | plain | 09_duet.wav | 4101009 |
| 13_duet.wav | separated |  | 7102002 |
| 14_duet.wav | plain | 13_duet.wav | 4101013 |
| 15_duet.wav | separated |  | 7102007 |
| 16_duet.wav | separated |  | 7102006 |
| 17_duet.wav | separated |  | 7102001 |
| 18_duet.wav | plain | 12_duet.wav | 4101012 |
| 19_duet.wav | separated |  | 7102009 |
| 20_duet.wav | separated |  | 7102008 |
| 21_duet.wav | plain | 06_duet.wav | 4101006 |
| 22_duet.wav | separated |  | 7102003 |
| 23_duet.wav | plain | 11_duet.wav | 4101011 |
| 24_duet.wav | plain | 05_duet.wav | 4101005 |
| 25_full.wav | plain | 21_full.wav | 4101021 |
| 26_full.wav | plain | 17_full.wav | 4101017 |
| 27_full.wav | plain | 15_full.wav | 4101015 |
| 28_full.wav | separated |  | 7102010 |
| 29_full.wav | plain | 19_full.wav | 4101019 |
| 30_full.wav | separated |  | 7102011 |
| 31_full.wav | separated |  | 7102016 |
| 32_full.wav | separated |  | 7102014 |
| 33_full.wav | plain | 18_full.wav | 4101018 |
| 34_full.wav | plain | 20_full.wav | 4101020 |
| 35_full.wav | separated |  | 7102015 |
| 36_full.wav | separated |  | 7102013 |
| 37_full.wav | separated |  | 7102012 |
| 38_full.wav | plain | 16_full.wav | 4101016 |

## T

T = 3 x (answer key size), rounded up to 1,000 bytes; every generic compressor must be at least 10 x T.

| encoding | bytes | x T |
|---|---|---|
| answer key: exact synth + every file's explicit notes, lzma (the task's size rule) | 20,872 | 0.33 |
| exact synth (plain source) + explicit notes as JSON + xz | 39,130 | 0.62 |
| generic: flac8 | 22,431,080 | 356.05 |
| generic: xz9e | 24,424,440 | 387.69 |
| generic: zstd22 | 27,379,930 | 434.60 |
| generic: brotli11 | 24,656,934 | 391.38 |
| partial: every note known, each distinct note voice stored as audio (1073 voices, lzma) | 7,179,180 | 113.96 |
| partial: exact synth except the envelope's 8 low bits, residual stored (lzma) | 3,860,278 | 61.27 |
| partial: exact synth except the square voices, stored as residual (lzma) | 1,014,466 | 16.10 |
| partial: exact synth except the saw voices, stored as residual (lzma) | 5,003,802 | 79.43 |
| partial: exact synth except the triangle voices, stored as residual (lzma) | 11,174,090 | 177.37 |
| partial: exact synth except the sine voices, stored as residual (lzma) | 5,925,114 | 94.05 |
| partial: exact synth except the noise voices, stored as residual (lzma) | 530,154 | 8.42 |

## Scoring and grading

The reward rule is the control's. `tests/grade.py` also writes `files_exact_by_name` and `exact_by_half_and_kind` to
`verifier/metrics.json`, plus `dist_manifest` (each archive file and its size). A file can be exact because the archive stores
its audio, so byte-for-byte exactness alone does not show that its parameters were recovered. After a trial,
`tools/taskbuild/kolmo_ctl2/classify_stored.sh` labels each exact file parameters, stored or undetermined from the saved
`artifacts/app/dist`, and `score_by_half.py` counts by half with and without those labels. Solid archives come out
undetermined; only reading that decoder settles them. The build report
is `tools/taskbuild/kolmo_ctl2/out/`. Other differences from the control: `instruction.md` (file count, bytes, T,
flac and xz sizes), `environment/check.py` (T), `environment/Dockerfile` (one timestamp), `task.toml` (tags, description),
`scripts/validate_env.sh` (halves checks, file names, CPU limit).

The corpus, the T rule, the partial encoders and the anti-cheat checks are described in the README that `tools/taskbuild/kolmo/build.py` writes for the first version.

## Clip-free control (`tools/gen/noclip_build.py`)

Same as `kolmo-audio-ctl2-v2-presets-orp` except the 14 full files: every note velocity in a full file is scaled by k/1000 (k per file, the largest with no clipped sample; 452-780), so no sample of any file is clipped. Events, presets, solos and duets are otherwise identical. T = 63,000 as in the source; answer key 20,560 bytes; flac -8 21,791,032, xz -9e 23,524,028.
