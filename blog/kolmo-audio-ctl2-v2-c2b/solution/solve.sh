#!/bin/bash
# Answer key, built from its sources in /solution:
#   synth.py       the integer synthesiser that rendered the corpus
#   oracle_main.py the decoder appended to it (reads params.xz, renders every file, writes the WAVs)
#   params.json    every file's explicit parameters (presets, note events), one event per line
#   packer.py      packs params.json into a compact varint binary + lzma (params.xz) and writes
#                  decompress.py = synth.py + oracle_main.py
# Nothing is copied prebuilt: /app/dist is derived here, then checked with the task's own check.py (renders all
# files as nobody under the grading limits and compares them with /app/audio).
set -euo pipefail
rm -rf /app/dist
python3 /solution/packer.py /solution/params.json /app/dist
python3 /app/check.py
