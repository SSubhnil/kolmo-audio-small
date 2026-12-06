"""Integer synthesiser for the kolmo-audio task family (hidden: never shipped in an agent image or in tests/).

All arithmetic is integer on numpy int64 arrays, so the same parameters give the same bytes on any machine.
A file = file settings + instrument presets + note events; render() turns it into int16 PCM.

Event tuple: (start, length, inst, midi, vel, pan, preset, detune)
  start, length  samples (note-on at `start`; note-off after `length` samples; the release follows)
  inst           0 square, 1 saw, 2 triangle, 3 sine, 4 fm (2-operator), 5 noise (16-bit Galois LFSR),
                 6 kit (procedural drum sample `midi` of the file's kit)
  midi           MIDI note number (kit: sample index)
  vel            1..127
  pan            0..128 (64 = centre; ignored in mono files)
  preset         index into the file's presets
  detune         signed offset added to the phase increment (0 = equal temperament)
Preset tuple: (A, D, S, R, p1, p2, lfo_inc, lfo_depth)
  A, D, R        samples (>= 1); S in 0..65536 (Q16)
  p1             square: pulse width 1..255 / fm: frequency ratio 1..4
  p2             fm: modulation index 0..16
  lfo_inc        vibrato LFO phase increment (0 = no vibrato); lfo_depth: increment swing, Q15 of SINE
File dict: channels, length, presets, events, echo = None | (delay, gain_256), kit = None | list of
  (start_inc, end_inc, decay_q16, noise_mix_q8, length)
"""
import math
import numpy as np

SR = 22050
MASK32 = (1 << 32) - 1
SINE = np.array([int(round(32767 * math.sin(2 * math.pi * i / 1024))) for i in range(1024)], dtype=np.int64)
INC = np.array([int(round(440.0 * 2.0 ** ((m - 69) / 12.0) * (1 << 32) / SR)) for m in range(128)], dtype=np.int64)


def _lfsr_bits():
    s, out = 0xACE1, np.empty(65535, dtype=np.int64)
    for i in range(65535):
        lsb = s & 1
        s >>= 1
        if lsb:
            s ^= 0xB400
        out[i] = s & 1
    return out


LFSR = _lfsr_bits()


def envelope(n, length, A, D, S, R):
    """Q16 ADSR: linear attack to 65536, linear decay to S, hold S until note-off, linear release to 0."""
    i = np.arange(n, dtype=np.int64)

    def held(k):
        return np.where(k < A, (k * 65536) // A,
                        np.where(k < A + D, 65536 - ((k - A) * (65536 - S)) // D, S))
    env = held(np.minimum(i, length))
    srel = int(held(np.array([length], dtype=np.int64))[0])
    return np.where(i >= length, srel - (srel * (i - length)) // R, env)


def phase(n, inc, lfo_inc, lfo_depth):
    """32-bit phase accumulator, p[0] = 0; with vibrato the increment is inc + SINE[lfo phase] * depth >> 15."""
    k = np.arange(n, dtype=np.int64)
    if lfo_inc == 0 or lfo_depth == 0:
        return (k * inc) & MASK32
    incs = inc + ((SINE[((k * lfo_inc) & MASK32) >> 22] * lfo_depth) >> 15)
    return (np.concatenate(([0], np.cumsum(incs)[:-1]))) & MASK32


def kit_sample(spec):
    """Procedural drum: sine whose increment decays geometrically (Q16) from start_inc to end_inc, mixed with
    LFSR noise (noise_mix/256), under a linear fade-out over `length` samples."""
    start_inc, end_inc, decay, noise_mix, length = spec
    out = np.empty(length, dtype=np.int64)
    p, d = 0, start_inc - end_inc
    for k in range(length):
        tone = int(SINE[p >> 22])
        noise = 20000 if LFSR[k % 65535] else -20000
        v = (tone * (256 - noise_mix) + noise * noise_mix) >> 8
        out[k] = (v * (length - k)) // length
        p = (p + end_inc + d) & MASK32
        d = (d * decay) >> 16
    return out


def voice(f, inst, midi, n, length, preset, detune, kit_cache):
    A, D, S, R, p1, p2, lfo_inc, lfo_depth = f["presets"][preset]
    if inst == 6:
        if midi not in kit_cache:
            kit_cache[midi] = kit_sample(f["kit"][midi])
        smp = kit_cache[midi]
        out = np.zeros(n, dtype=np.int64)
        m = min(n, len(smp))
        out[:m] = smp[:m]
        return out
    if inst == 5:
        osc = np.where(LFSR[np.arange(n) % 65535] == 1, 20000, -20000).astype(np.int64)
    else:
        inc = int(INC[midi]) + detune
        p = phase(n, inc, lfo_inc, lfo_depth)
        if inst == 0:
            osc = np.where((p >> 24) < p1, 24000, -24000).astype(np.int64)
        elif inst == 1:
            osc = (p >> 16) - 32768
        elif inst == 2:
            t = p >> 15
            osc = np.where(t < 65536, t, 131071 - t) - 32768
        elif inst == 3:
            osc = SINE[p >> 22]
        elif inst == 4:
            pm = (p * p1) & MASK32
            osc = SINE[((p + SINE[pm >> 22] * p2 * 4096) & MASK32) >> 22]
        else:
            raise ValueError(inst)
    return (osc * envelope(n, length, A, D, S, R)) >> 16


def render(f):
    ch, N = f["channels"], f["length"]
    mix = np.zeros((N, ch), dtype=np.int64)
    kit_cache = {}
    for (start, length, inst, midi, vel, pan, preset, detune) in f["events"]:
        R = f["presets"][preset][3]
        n = min(length + R, N - start) if inst != 6 else min(len_kit(f, midi), N - start)
        if n <= 0:
            continue
        v = (voice(f, inst, midi, n, length, preset, detune, kit_cache) * vel) >> 7
        if ch == 1:
            mix[start:start + n, 0] += v
        else:
            mix[start:start + n, 0] += (v * (128 - pan)) >> 7
            mix[start:start + n, 1] += (v * pan) >> 7
    if f.get("echo"):
        d, g = f["echo"]
        for b in range(d, N, d):
            e = min(b + d, N)
            mix[b:e] += (mix[b - d:e - d] * g) >> 8
    return np.clip(mix, -32768, 32767).astype("<i2")


def len_kit(f, idx):
    return f["kit"][idx][4]


def wav_bytes(pcm, channels, sr=SR):
    data = pcm.tobytes()
    hdr = b"RIFF" + (36 + len(data)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
    hdr += (1).to_bytes(2, "little") + channels.to_bytes(2, "little") + sr.to_bytes(4, "little")
    hdr += (sr * channels * 2).to_bytes(4, "little") + (channels * 2).to_bytes(2, "little") + (16).to_bytes(2, "little")
    return hdr + b"data" + len(data).to_bytes(4, "little") + data
