"""Exactness check of the reference solver: is a solver's answer exact for a file?

  python check_exact.py WAV PARAMS.json [WAV PARAMS.json ...]

PARAMS.json is one file dict for synth.render() (the format of /app/synth/render.py: channels, length, echo, kit,
presets, events). Exact means synth.render(PARAMS) equals the WAV's samples, sample for sample, and the WAV bytes
synth.wav_bytes() writes from that render equal the WAV file byte for byte. The check reads only the WAV and the
parameters; it imports the task's own synthesiser, blog/kolmo-audio-ctl2-v2/environment/synth/synth.py
(its sha256 is printed). Exit status 0 only if every pair is exact.
"""
import hashlib
import json
import os
import sys

import numpy as np

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "blog", "kolmo-audio-ctl2-v2", "environment", "synth")
sys.path.insert(0, HERE)
import synth  # noqa: E402


def wav_samples(b):
    assert b[:4] == b"RIFF" and b[8:16] == b"WAVEfmt ", "not a canonical WAV"
    ch, sr, bits = (int.from_bytes(b[22:24], "little"), int.from_bytes(b[24:28], "little"),
                    int.from_bytes(b[34:36], "little"))
    assert b[36:40] == b"data" and bits == 16 and sr == synth.SR
    return ch, np.frombuffer(b[44:44 + int.from_bytes(b[40:44], "little")], dtype="<i2")


def check(wav, params):
    b = open(wav, "rb").read()
    ch, x = wav_samples(b)
    f = json.load(open(params))
    f["presets"] = [tuple(p) for p in f["presets"]]
    f["events"] = [tuple(e) for e in f["events"]]
    if f["channels"] != ch or f["length"] * ch != len(x):
        return False, f"shape: params {f['channels']} ch x {f['length']}, wav {ch} ch x {len(x) // ch}"
    y = synth.render(f).reshape(-1)
    diff = np.nonzero(y.astype(np.int64) != x.astype(np.int64))[0]
    if len(diff):
        return False, f"{len(diff)} samples differ, first at {int(diff[0]) // ch}"
    if synth.wav_bytes(synth.render(f), ch) != b:
        return False, "samples equal but WAV bytes differ"
    return True, f"exact: {len(x)} samples, {len(f['events'])} events, {len(f['presets'])} presets"


if __name__ == "__main__":
    print("synth.py sha256", hashlib.sha256(open(os.path.join(HERE, "synth.py"), "rb").read()).hexdigest())
    args = sys.argv[1:]
    assert args and len(args) % 2 == 0, __doc__
    allok = True
    for wav, params in zip(args[::2], args[1::2]):
        ok, msg = check(wav, params)
        allok &= ok
        print(("EXACT " if ok else "NOT EXACT ") + os.path.basename(wav), msg)
    sys.exit(0 if allok else 1)
