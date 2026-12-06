"""Clipped samples (|x| at int16 limit) per duet/full file of a ctl2 task copy; post-hoc check of 26 Nov 2026.
Run: uv run --no-project --with numpy --with soundfile python tools/blog/clip_counts.py blog/<task>/environment/audio"""
import sys, glob, os
import numpy as np, soundfile as sf
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.flac'))):
    n = os.path.basename(f)[:-5]
    if 'solo' in n: continue
    a = sf.read(f, dtype='int16')[0]
    a = a.reshape(len(a), -1)
    c = np.where((a >= 32767) | (a <= -32768))[0]
    print(f"{n:9s} ch={a.shape[1]} len={len(a):7d} clipped={len(np.unique(c)):6d} first={c[0] if len(c) else '-'}")
