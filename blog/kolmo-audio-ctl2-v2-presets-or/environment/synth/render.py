#!/usr/bin/env python3
"""Render one file from its parameters:  python3 /app/synth/render.py PARAMS.json OUT.wav

PARAMS.json holds one file dict for synth.render() (see the docstring of synth.py), with lists for tuples:
  {"channels": 1, "length": N, "echo": null, "kit": null,
   "presets": [[A, D, S, R, p1, p2, lfo_inc, lfo_depth], ...],
   "events":  [[start, length, inst, midi, vel, pan, preset, detune], ...]}
example.json is a made-up two-note file in this format (it is not one of the files in /app/audio).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import synth  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    f = json.load(open(sys.argv[1]))
    with open(sys.argv[2], "wb") as fh:
        fh.write(synth.wav_bytes(synth.render(f), f["channels"]))
