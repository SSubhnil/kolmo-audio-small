# Task notes (not part of the agent's environment)

**Arm `told`**, built by `tools/blog/make_arm_task.sh told` from `blog/kolmo-audio-ctl2-v2-c2b`. Only instruction.md and this note differ from it.

`kolmo-audio-ctl2-v2-c2b`: the clean-note build, made by
`bash tools/gen/build.sh` from `blog/kolmo-audio-ctl2-v2` (paired build: `kolmo-audio-ctl2-v2-c2a`). Rule, verbatim from
`tools/gen/c2_config.json`:

> Every duet and full file gets one isolated note per preset, in preset order, either before the music (intro) or after it (outro). Each isolated note copies the preset's loudest note in the file (earliest on ties: instrument, pitch, velocity, pan, detune). Length: A + D + hold_after_decay when S > 0, so the decay knee, the sustain and the full release are heard; when S = 0 the release starts from silence after A + D, so the note keeps the preset's own note length in the file (one length per preset, asserted), and shows what the file's notes show. Notes are gap samples apart and gap samples from the music; an intro moves the music by a whole number of 16th-note ticks. Solos are unchanged. Sets X and Y split every (half, kind) stratum in two by one seeded shuffle; a 7-file stratum gives 4 to one set, chosen by the same generator so that the two sets have equal size.

Sets: X at **outro**, Y at **intro** (set seed 2511251; hold after decay
2205 samples, gap 4410 samples). Never in the agent's image: `tests/halves.json` (half, set, position, shift, isolated
notes per file), this file, `solution/`.

What the agent sees differs from `blog/kolmo-audio-ctl2-v2` only in the audio (39 files, same names; the 5 solos are
byte-identical) and in the numbers of `instruction.md` and `environment/check.py`: total bytes
41,148,836 (ctl2: 39,030,470), T = 65,000 (ctl2: 63,000), flac and xz sizes. The files are longer;
the instruction states only the total. `tests/grade.py` also writes `exact_by_position_and_kind`. The reward rule is
unchanged.

| file | half | set | position | isolated notes | samples (ctl2) | samples (this build) |
|---|---|---|---|---|---|---|
| 00_solo.wav | plain |  |  | 0 | 541,627 | 541,627 |
| 01_solo.wav | plain |  |  | 0 | 318,597 | 318,597 |
| 02_solo.wav | plain |  |  | 0 | 595,064 | 595,064 |
| 03_solo.wav | plain |  |  | 0 | 622,366 | 622,366 |
| 04_solo.wav | plain |  |  | 0 | 632,833 | 632,833 |
| 05_duet.wav | separated | X | outro | 2 | 422,403 | 439,521 |
| 06_duet.wav | plain | X | outro | 2 | 658,741 | 675,715 |
| 07_duet.wav | plain | X | outro | 2 | 674,218 | 694,744 |
| 08_duet.wav | separated | Y | intro | 2 | 677,120 | 701,168 |
| 09_duet.wav | plain | Y | intro | 2 | 324,697 | 349,937 |
| 10_duet.wav | separated | X | outro | 2 | 566,572 | 582,810 |
| 11_duet.wav | plain | Y | intro | 2 | 362,341 | 388,647 |
| 12_duet.wav | plain | X | outro | 2 | 331,472 | 350,110 |
| 13_duet.wav | separated | Y | intro | 2 | 654,028 | 674,380 |
| 14_duet.wav | plain | X | outro | 2 | 490,836 | 508,194 |
| 15_duet.wav | separated | X | outro | 2 | 490,256 | 505,934 |
| 16_duet.wav | separated | Y | intro | 2 | 221,284 | 245,147 |
| 17_duet.wav | separated | Y | intro | 2 | 617,861 | 643,457 |
| 18_duet.wav | plain | Y | intro | 2 | 337,800 | 361,425 |
| 19_duet.wav | separated | X | outro | 2 | 471,916 | 492,314 |
| 20_duet.wav | separated | X | outro | 2 | 478,705 | 497,631 |
| 21_duet.wav | plain | Y | intro | 2 | 599,920 | 623,923 |
| 22_duet.wav | separated | Y | intro | 2 | 600,203 | 624,206 |
| 23_duet.wav | plain | X | outro | 2 | 680,986 | 696,024 |
| 24_duet.wav | plain | Y | intro | 2 | 526,181 | 548,045 |
| 25_full.wav | plain | Y | intro | 6 | 587,984 | 645,009 |
| 26_full.wav | plain | X | outro | 6 | 501,829 | 553,701 |
| 27_full.wav | plain | X | outro | 6 | 612,048 | 662,261 |
| 28_full.wav | separated | Y | intro | 5 | 479,089 | 523,681 |
| 29_full.wav | plain | Y | intro | 6 | 320,496 | 380,022 |
| 30_full.wav | separated | X | outro | 5 | 527,675 | 566,085 |
| 31_full.wav | separated | X | outro | 5 | 547,408 | 581,225 |
| 32_full.wav | separated | X | outro | 6 | 307,693 | 363,269 |
| 33_full.wav | plain | Y | intro | 5 | 477,904 | 518,184 |
| 34_full.wav | plain | Y | intro | 5 | 696,702 | 740,078 |
| 35_full.wav | separated | Y | intro | 5 | 356,231 | 400,331 |
| 36_full.wav | separated | Y | intro | 5 | 439,494 | 480,264 |
| 37_full.wav | separated | X | outro | 6 | 368,153 | 416,056 |
| 38_full.wav | plain | X | outro | 5 | 393,644 | 429,575 |

Each file's music part is sample-identical to its ctl2 file (shifted by a whole number of ticks for intro), and its
same-sample event counts are unchanged; both are build assertions. Every isolated note identifies its preset up to
render equivalence over the whole file, over the grammar's 801 envelope tuples and over all 7,040 value combinations,
p1 included for square presets (build assertion; the classes are in the build report).

| encoding | bytes | x T |
|---|---|---|
| answer key: exact synth + every file's explicit notes, lzma | 21,616 | 0.33 |
| exact synth (plain source) + explicit notes as JSON + xz | 39,826 | 0.61 |
| generic: flac8 | 22,899,494 | 352.30 |
| generic: xz9e | 24,849,352 | 382.30 |
| generic: zstd22 | 27,887,662 | 429.04 |
| generic: brotli11 | 25,127,601 | 386.58 |

Build report: `tools/gen/out/kolmo-audio-ctl2-v2-c2b.report.json`. QA: `bash tools/gen/qa.sh` (schema, determinism, oracle
round trip, no-op fails).
