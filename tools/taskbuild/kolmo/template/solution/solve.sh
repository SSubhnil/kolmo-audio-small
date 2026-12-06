#!/bin/bash
# Answer key: the exact synthesiser plus every file's explicit parameters (presets, note events), lzma-packed.
set -e
rm -rf /app/dist
cp -r /solution/dist /app/dist
python3 /app/check.py
