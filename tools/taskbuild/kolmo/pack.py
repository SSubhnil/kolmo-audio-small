"""Oracle and partial-understanding encoders for the kolmo-audio family (hidden).

oracle_dist(files, out)      the answer key: exact synth + every file's explicit parameters (presets, note
                             events, effects) in a compact binary, lzma-compressed. No pattern grammar and no seeds:
                             this is what an agent that has recovered the synth and transcribed every note can ship.
naive_size(files)            the same knowledge stored as plain JSON + xz (a deliberately unoptimised encoding).
partial_dictionary(files)    knows every event and the mixing rule but not the synthesis: stores each distinct
                             note voice as audio (lzma of int16) and mixes them.
partial_envelope(files)      knows everything except the envelope's low bits (Q16 envelope with its 8 low bits
                             dropped): stores the residual (lzma of int16).
"""
import json
import lzma
import os
import struct  # noqa: F401
import sys
import numpy as np
import synth

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from packer import code_text, dist_size, encode, svar, uvar, write_dist  # noqa: E402,F401  (shared with solution/)


def oracle_dist(files, out):
    return write_dist(files, out)


def naive_size(files):
    j = json.dumps([[n, f] for n, f in files]).encode()
    code = len(lzma.compress(code_text().encode(), preset=9))
    return len(lzma.compress(j, preset=9)) + len(code_text().encode()), len(lzma.compress(j, preset=9)), code


def partial_dictionary(files):
    """Unique voices (before velocity and pan) stored as int16 audio, lzma; events as in the oracle."""
    voices, seen = [], set()
    for _n, f in files:
        cache = {}
        for (s, L, inst, midi, vel, pan, pr, det) in f["events"]:
            key = (inst, midi, L, det, f["presets"][pr], tuple(f["kit"][midi]) if inst == 6 else None)
            if key in seen:
                continue
            seen.add(key)
            n = L + f["presets"][pr][3] if inst != 6 else f["kit"][midi][4]
            voices.append(synth.voice(f, inst, midi, n, L, pr, det, cache).astype("<i2").tobytes())
    blob = b"".join(voices)
    return len(lzma.compress(blob, preset=9)) + len(lzma.compress(encode(files), preset=9)) + 3000, len(seen), len(blob)


def partial_envelope(files):
    """Exact synth except that the envelope's 8 low bits are dropped; the residual is stored (lzma of int16)."""
    orig = synth.envelope

    def coarse(*a):
        return (orig(*a) >> 8) << 8
    res = []
    for _n, f in files:
        true = synth.render(f)
        synth.envelope = coarse
        try:
            approx = synth.render(f)
        finally:
            synth.envelope = orig
        res.append((true.astype(np.int32) - approx.astype(np.int32)).astype("<i2").tobytes())
    blob = b"".join(res)
    nz = sum(int(np.count_nonzero(np.frombuffer(r, "<i2"))) for r in res)
    return len(lzma.compress(blob, preset=9)) + len(lzma.compress(encode(files), preset=9)) + len(code_text().encode()), nz


def lfsr_coverage(files):
    """LFSR bit indices that change the output of a noise note (inst 5): index k counts if the note's sample k
    differs between noise bit 0 and noise bit 1 (envelope, velocity and shifts applied, before the mix).
    Returns (indices heard in solo files, indices used in the other files)."""
    solo, mix = set(), set()
    for name, f in files:
        N = f["length"]
        for (s, L, inst, midi, vel, pan, pr, det) in f["events"]:
            if inst != 5:
                continue
            A, D, S, R = f["presets"][pr][:4]
            n = min(L + R, N - s)
            if n <= 0:
                continue
            env = synth.envelope(n, L, A, D, S, R)
            hi, lo = ((20000 * env) >> 16) * vel >> 7, ((-20000 * env) >> 16) * vel >> 7
            idx = set(int(k) % 65535 for k in np.nonzero(hi != lo)[0])
            (solo if "_solo" in name else mix).update(idx)
    return solo, mix


def partial_one_instrument(files, inst):
    """Exact synth for every instrument except `inst`, whose contribution is stored as a residual (lzma)."""
    res = []
    for _n, f in files:
        true = synth.render(f)
        g = dict(f)
        g["events"] = [e for e in f["events"] if e[2] != inst]
        approx = synth.render(g)
        res.append((true.astype(np.int32) - approx.astype(np.int32)).astype("<i2").tobytes())
    blob = b"".join(res)
    return len(lzma.compress(blob, preset=9)) + len(lzma.compress(encode(files), preset=9)) + len(code_text().encode())
