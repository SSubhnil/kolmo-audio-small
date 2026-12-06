"""Run 2: decode the 14 base-task full files (FLAC) to WAV and check each against the task's audio.sha256.

  python decode_wavs.py OUT_DIR     (needs soundfile; reads blog/kolmo-audio-ctl2-v2/environment/audio only)
"""
import hashlib
import os
import sys

import soundfile as sf

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "blog", "kolmo-audio-ctl2-v2", "environment", "synth"))
import synth  # noqa: E402

ENV = "blog/kolmo-audio-ctl2-v2/environment"
want = dict(l.split()[::-1] for l in open(f"{ENV}/audio.sha256"))
out = sys.argv[1]
for n in range(25, 39):
    name = [f for f in os.listdir(f"{ENV}/audio") if f.startswith(f"{n}_")][0][:-5]
    x, sr = sf.read(f"{ENV}/audio/{name}.flac", dtype="int16", always_2d=True)
    assert sr == synth.SR and x.shape[1] == 1
    b = synth.wav_bytes(x[:, 0].astype("<i2"), 1)
    ok = hashlib.sha256(b).hexdigest() == want[f"{name}.wav"]
    open(f"{out}/{name}.wav", "wb").write(b)
    print(name, len(x), "sha256", "ok" if ok else "MISMATCH")
    assert ok
