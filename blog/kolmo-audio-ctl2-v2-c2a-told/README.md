# Task notes (not part of the agent's environment)

**Arm `told`**, built by `tools/blog/make_arm_task.sh told` from `blog/kolmo-audio-ctl2-v2-c2a`. Only instruction.md and this note differ from it.

`kolmo-audio-ctl2-v2-c2a`: the clean-note build, made by
`bash tools/gen/build.sh` from `blog/kolmo-audio-ctl2-v2` (paired build: `kolmo-audio-ctl2-v2-c2b`). Rule, verbatim from
`tools/gen/c2_config.json`:

> Every duet and full file gets one isolated note per preset, in preset order, either before the music (intro) or after it (outro). Each isolated note copies the preset's loudest note in the file (earliest on ties: instrument, pitch, velocity, pan, detune). Length: A + D + hold_after_decay when S > 0, so the decay knee, the sustain and the full release are heard; when S = 0 the release starts from silence after A + D, so the note keeps the preset's own note length in the file (one length per preset, asserted), and shows what the file's notes show. Notes are gap samples apart and gap samples from the music; an intro moves the music by a whole number of 16th-note ticks. Solos are unchanged. Sets X and Y split every (half, kind) stratum in two by one seeded shuffle; a 7-file stratum gives 4 to one set, chosen by the same generator so that the two sets have equal size.

Sets: X at **intro**, Y at **outro** (set seed 2511251; hold after decay
2205 samples, gap 4410 samples). Never in the agent's image: `tests/halves.json` (half, set, position, shift, isolated
notes per file), this file, `solution/`.

What the agent sees differs from `blog/kolmo-audio-ctl2-v2` only in the audio (39 files, same names; the 5 solos are
byte-identical) and in the numbers of `instruction.md` and `environment/check.py`: total bytes
41,137,514 (ctl2: 39,030,470), T = 65,000 (ctl2: 63,000), flac and xz sizes. The files are longer;
the instruction states only the total. `tests/grade.py` also writes `exact_by_position_and_kind`. The reward rule is
unchanged.

| file | half | set | position | isolated notes | samples (ctl2) | samples (this build) |
|---|---|---|---|---|---|---|
| 00_solo.wav | plain |  |  | 0 | 541,627 | 541,627 |
| 01_solo.wav | plain |  |  | 0 | 318,597 | 318,597 |
| 02_solo.wav | plain |  |  | 0 | 595,064 | 595,064 |
| 03_solo.wav | plain |  |  | 0 | 622,366 | 622,366 |
| 04_solo.wav | plain |  |  | 0 | 632,833 | 632,833 |
| 05_duet.wav | separated | X | intro | 2 | 422,403 | 445,321 |
| 06_duet.wav | plain | X | intro | 2 | 658,741 | 682,149 |
| 07_duet.wav | plain | X | intro | 2 | 674,218 | 699,837 |
| 08_duet.wav | separated | Y | outro | 2 | 677,120 | 695,342 |
| 09_duet.wav | plain | Y | outro | 2 | 324,697 | 344,199 |
| 10_duet.wav | separated | X | intro | 2 | 566,572 | 589,980 |
| 11_duet.wav | plain | Y | outro | 2 | 362,341 | 380,835 |
| 12_duet.wav | plain | X | intro | 2 | 331,472 | 354,539 |
| 13_duet.wav | separated | Y | outro | 2 | 654,028 | 669,258 |
| 14_duet.wav | plain | X | intro | 2 | 490,836 | 513,732 |
| 15_duet.wav | separated | X | intro | 2 | 490,256 | 512,006 |
| 16_duet.wav | separated | Y | outro | 2 | 221,284 | 237,362 |
| 17_duet.wav | separated | Y | outro | 2 | 617,861 | 638,451 |
| 18_duet.wav | plain | Y | outro | 2 | 337,800 | 355,590 |
| 19_duet.wav | separated | X | intro | 2 | 471,916 | 498,250 |
| 20_duet.wav | separated | X | intro | 2 | 478,705 | 504,717 |
| 21_duet.wav | plain | Y | outro | 2 | 599,920 | 619,182 |
| 22_duet.wav | separated | Y | outro | 2 | 600,203 | 617,241 |
| 23_duet.wav | plain | X | intro | 2 | 680,986 | 702,224 |
| 24_duet.wav | plain | Y | outro | 2 | 526,181 | 541,379 |
| 25_full.wav | plain | Y | outro | 6 | 587,984 | 639,098 |
| 26_full.wav | plain | X | intro | 6 | 501,829 | 559,117 |
| 27_full.wav | plain | X | intro | 6 | 612,048 | 666,765 |
| 28_full.wav | separated | Y | outro | 5 | 479,089 | 517,012 |
| 29_full.wav | plain | Y | outro | 6 | 320,496 | 373,341 |
| 30_full.wav | separated | X | intro | 5 | 527,675 | 571,403 |
| 31_full.wav | separated | X | intro | 5 | 547,408 | 586,304 |
| 32_full.wav | separated | X | intro | 6 | 307,693 | 369,105 |
| 33_full.wav | plain | Y | outro | 5 | 477,904 | 512,218 |
| 34_full.wav | plain | Y | outro | 5 | 696,702 | 734,017 |
| 35_full.wav | separated | Y | outro | 5 | 356,231 | 394,753 |
| 36_full.wav | separated | Y | outro | 5 | 439,494 | 475,069 |
| 37_full.wav | separated | X | intro | 6 | 368,153 | 422,322 |
| 38_full.wav | plain | X | intro | 5 | 393,644 | 435,294 |

Each file's music part is sample-identical to its ctl2 file (shifted by a whole number of ticks for intro), and its
same-sample event counts are unchanged; both are build assertions. Every isolated note identifies its preset up to
render equivalence over the whole file, over the grammar's 801 envelope tuples and over all 7,040 value combinations,
p1 included for square presets (build assertion; the classes are in the build report).

| encoding | bytes | x T |
|---|---|---|
| answer key: exact synth + every file's explicit notes, lzma | 21,632 | 0.33 |
| exact synth (plain source) + explicit notes as JSON + xz | 39,806 | 0.61 |
| generic: flac8 | 22,892,571 | 352.19 |
| generic: xz9e | 24,849,756 | 382.30 |
| generic: zstd22 | 27,908,297 | 429.36 |
| generic: brotli11 | 25,125,246 | 386.54 |

Build report: `tools/gen/out/kolmo-audio-ctl2-v2-c2a.report.json`. QA: `bash tools/gen/qa.sh` (schema, determinism, oracle
round trip, no-op fails).
