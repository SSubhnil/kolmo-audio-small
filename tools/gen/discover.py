#!/usr/bin/env python3
"""Reference solver, step 1: find presets from clean notes, from the audio alone.

A clean note is a stretch of audio, bounded by at least SIL zero samples on each side, that one note of the
synthesiser reproduces exactly. The search does not use the generator's value lists. Per stretch it is exhaustive over
wide integer ranges:
  start, instrument (square, saw, triangle, sine, noise), pitch 0..127, pulse width 1..255, velocity 1..127,
  A 1..65536, D 1..65536, S 0..65536, note length, and R 1..RMAX.
It covers mono files only, with no echo, kit, FM, vibrato or detune (the corpus's feature set).

Method, all exact integer reasoning, no fitting tolerance:
  1. Oscillator and start: the output's sign equals the oscillator's sign wherever the output is non-zero. Pitch
     candidates come from the sign-change rate (within 3 semitones, then all 128 if none fit); the start is scanned.
  2. Per velocity, the envelope value at every sample lies in an interval (each floor in the voice inverted).
  3. A: every k < A needs k*65536//A in its interval (prefix max / min), and the envelope is 65536 at k = A.
  4. D and S: for j = k - A < D, floor(j*(65536-S)/D) lies in an interval. That gives an interval for 65536 - S per
     sample, and the intersection runs along the note. The note length L is where the hold stops fitting.
  5. R: each release sample gives an interval for R.
  6. Every surviving tuple is rendered with the synthesiser's own voice() and must equal the audio exactly.
Tuples that render the note identically are equivalent. To keep the search small, D values whose held envelope is
identical over the note are grouped and only one per group is tried: the one with fewest significant bits in D and S
(the shortest description, the task's own measure). Among the exact solutions found, one is chosen by the same rule.
So "n exact solutions" in the log counts groups, not every equivalent tuple.

    python3 tools/gen/discover.py FILE.wav [--json OUT]
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "taskbuild", "kolmo"))
import synth  # noqa: E402

SIL = 2000         # zero samples that bound a stretch
SMAX = 16384       # how far before the first non-zero sample the note may start
RMAX = 65536
LWIN = 4096        # how far before the hold stops fitting the note-off may be
MAXV = 64          # cap on enumerated values per free parameter (counts are reported, not truncated silently)
E1 = 65536
INSTS = (0, 1, 2, 3, 5)


def load(path):
    b = open(path, "rb").read()
    assert b[:4] == b"RIFF" and int.from_bytes(b[22:24], "little") == 1, "mono WAV expected"
    return np.frombuffer(b[44:], dtype="<i2").astype(np.int64)


def stretches(x, sil=SIL):
    nz = np.nonzero(x)[0]
    if len(nz) == 0:
        return []
    cut = np.nonzero(np.diff(nz) > sil)[0]
    starts = np.concatenate(([nz[0]], nz[cut + 1]))
    ends = np.concatenate((nz[cut] + 1, [nz[-1] + 1]))
    return list(zip(starts.tolist(), ends.tolist()))


def osc(inst, midi, p1, k):
    """The synthesiser's oscillator at sample offsets k (no detune, no vibrato)."""
    if inst == 5:
        return np.where(synth.LFSR[k % 65535] == 1, 20000, -20000).astype(np.int64)
    p = (k * int(synth.INC[midi])) & synth.MASK32
    if inst == 0:
        return np.where((p >> 24) < p1, 24000, -24000).astype(np.int64)
    if inst == 1:
        return (p >> 16) - 32768
    if inst == 2:
        t = p >> 15
        return np.where(t < 65536, t, 131071 - t) - 32768
    return synth.SINE[p >> 22]


def midi_guess(y):
    s = np.sign(y[y != 0])
    ch = int((np.diff(s) != 0).sum())
    if ch < 4:
        return None
    f0 = synth.SR * ch / (2.0 * len(y))
    return 69 + 12 * math.log2(f0 / 440.0)


def osc_candidates(x, a, b, s_min):
    """(inst, midi, p1 range, s) whose oscillator signs match every non-zero sample of x[a:b]."""
    q = np.nonzero(x[a:b])[0] + a
    sg = np.sign(x[q])
    head = q[:64]
    svals = np.arange(max(s_min, a - SMAX), a)            # note start; env(0) = 0, so s < a
    out = []
    g = midi_guess(x[a:b])
    near = [m for m in range(128) if g is not None and abs(m - g) <= 3]
    for midis in (near, [m for m in range(128) if m not in near]):
        for inst in INSTS:
            for midi in (midis if inst != 5 else ([0] if midis is near else [])):
                k = head[None, :] - svals[:, None]
                if inst == 0:
                    h = ((k * int(synth.INC[midi])) & synth.MASK32) >> 24
                    hp = np.where(sg[None, :64] > 0, h, -1).max(1)
                    hn = np.where(sg[None, :64] < 0, h, 256).min(1)
                    ok = np.nonzero(hp < hn)[0]
                else:
                    o = osc(inst, midi, 0, k)
                    ok = np.nonzero((np.sign(o) == sg[None, :64]).all(1))[0]
                for i in ok:
                    s = int(svals[i])
                    kk = q - s
                    if inst == 0:
                        h = ((kk * int(synth.INC[midi])) & synth.MASK32) >> 24
                        lo = int(h[sg > 0].max()) + 1 if (sg > 0).any() else 1
                        hi = int(h[sg < 0].min()) if (sg < 0).any() else 255
                        if lo <= hi:
                            out.append((inst, midi, (max(lo, 1), min(hi, 255)), s))
                    elif (np.sign(osc(inst, midi, 0, kk)) == sg).all():
                        out.append((inst, midi, (0, 0), s))
        if out:
            return out
    return out


def g_of(o, e, vel):
    return (((o * e) >> 16) * vel) >> 7


def env_intervals(o, y, vel):
    """Per sample, the envelope values e in [0, 65536] with ((o*e)>>16)*vel>>7 == y."""
    sgn = np.where(o < 0, -1, 1)
    t = y * sgn
    lo = np.zeros(len(o), np.int64)
    hi = np.full(len(o), E1, np.int64)
    # lo = min e with sgn*g(e) >= t
    a, b = np.zeros_like(lo), np.full_like(lo, E1 + 1)
    while (a < b).any():
        m = (a + b) // 2
        c = sgn * g_of(o, m, vel) >= t
        b = np.where(c, m, b)
        a = np.where(c, a, m + 1)
        a = np.minimum(a, b)
    lo = a
    # hi = max e with sgn*g(e) <= t
    a, b = np.full_like(lo, -1), np.full_like(lo, E1)
    while (a < b).any():
        m = (a + b + 1) // 2
        c = sgn * g_of(o, m, vel) <= t
        a = np.where(c, m, a)
        b = np.where(c, b, m - 1)
        b = np.maximum(a, b)
    hi = a
    zero = o == 0
    lo = np.where(zero, 0, lo)
    hi = np.where(zero, E1, hi)
    bad = (zero & (y != 0)) | (lo > hi)
    return lo, hi, bad


def attack_candidates(lo, hi, n):
    """A in 1..n-1 such that k*65536//A fits for every 1 <= k < A, and 65536 fits at k = A."""
    k = np.arange(n, dtype=np.int64)
    X = k * E1
    amin = X // (hi + 1) + 1
    amax = np.where(lo > 0, X // np.maximum(lo, 1), 1 << 40)
    amin[0], amax[0] = 1, 1 << 40
    pmax = np.maximum.accumulate(amin)      # pmax[A-1] = max over k <= A-1
    pmin = np.minimum.accumulate(amax)
    A = np.arange(1, n, dtype=np.int64)
    ok = (pmax[A - 1] <= A) & (A <= pmin[A - 1]) & (lo[A] <= E1) & (E1 <= hi[A])
    return A[ok].tolist()


def decay_bounds(lo, hi, A, n):
    """f = 65536 - env must lie in [a, b] along the note, from k = A."""
    a = (E1 - hi[A:]).astype(np.int64)
    b = (E1 - lo[A:]).astype(np.int64)
    return a, b


def decay_run(a, b, D):
    """Running interval for d = 65536 - S along the hold for one D. Returns (jb, cl, ch): the hold fits for j < jb."""
    J = len(a)
    jj = np.arange(1, J, dtype=np.int64)
    slope = jj < D
    lo_v = np.where(slope, -((-a[1:] * D) // jj), a[1:])
    hi_v = np.where(slope, ((b[1:] + 1) * D - 1) // jj, b[1:])
    cl = np.maximum(np.maximum.accumulate(lo_v), 0) if J > 1 else np.zeros(0, np.int64)
    ch = np.minimum(np.minimum.accumulate(hi_v), E1) if J > 1 else np.zeros(0, np.int64)
    badj = np.nonzero(cl > ch)[0]
    jb = int(badj[0]) + 1 if len(badj) else J
    return jb, np.concatenate(([0], cl)), np.concatenate(([E1], ch))


def decay_candidates(a, b):
    """Every D (1 .. 65536) whose hold fits the first samples, with how far its hold fits (jb), longest first."""
    J = len(a)
    if J == 0 or a[0] > 0:
        return []
    j = np.arange(J, dtype=np.int64)
    J0 = min(J, 160)
    Ds = np.arange(1, min(E1, J + LWIN) + 1, dtype=np.int64)
    if J0 > 1:
        jj = j[1:J0]
        keep = np.ones(len(Ds), bool)
        for c0 in range(0, len(Ds), 4096):
            Dm = Ds[c0:c0 + 4096, None]
            slope = jj[None, :] < Dm
            lo_m = np.where(slope, -((-a[None, 1:J0] * Dm) // jj[None, :]), a[None, 1:J0])
            hi_m = np.where(slope, ((b[None, 1:J0] + 1) * Dm - 1) // jj[None, :], b[None, 1:J0])
            keep[c0:c0 + 4096] = np.maximum(lo_m.max(1), 0) <= np.minimum(hi_m.min(1), E1)
        Ds = Ds[keep]
    out = [(decay_run(a, b, D)[0], D) for D in Ds.tolist()]
    out.sort(key=lambda t: (-t[0], t[1]))
    return out


def held(k, A, D, S):
    return k * E1 // A if k < A else (E1 - ((k - A) * (E1 - S)) // D if k < A + D else S)


def release_R(lo, hi, L, srel, n, last_nz):
    """R range for a release from srel at L; None if impossible. last_nz: last sample that must be inside the voice."""
    if srel == 0:
        return (1, RMAX) if last_nz < L + 1 else None
    t = np.arange(1, n - L, dtype=np.int64)
    if len(t) == 0:
        return (1, RMAX)
    w = min(len(t), 64)
    m0 = srel - hi[L + 1:L + 1 + w]
    M0 = srel - lo[L + 1:L + 1 + w]
    if (M0 < 0).any():
        return None
    st0 = srel * t[:w]
    if (st0 // (M0 + 1) + 1).max() > np.where(m0 > 0, st0 // np.maximum(m0, 1), RMAX).min():
        return None
    l, h = lo[L + 1:n], hi[L + 1:n]
    m, M = srel - h, srel - l          # floor(srel*t/R) in [m, M]
    if (M < 0).any():
        return None
    st = srel * t
    rlo = st // (M + 1) + 1
    rhi = np.where(m > 0, st // np.maximum(m, 1), RMAX)
    need = np.nonzero(l > 0)[0]
    tstar = int(t[need[-1]]) if len(need) else 0
    tmax = max(tstar, last_nz - L)
    sel = t <= tmax
    Rl = max(int(rlo[sel].max()) if sel.any() else 1, tmax + 1, 1)
    Rh = min(int(rhi[sel].min()) if sel.any() else RMAX, RMAX)
    return (Rl, Rh) if Rl <= Rh else None


def render_note(inst, midi, p1, vel, L, P, n):
    f = dict(presets=[tuple(P) + (0, 0, 0)])
    return (synth.voice(f, inst, midi, n, L, 0, 0, {}) * vel) >> 7


def bits(v):
    v = abs(int(v))
    if v == 0:
        return 0
    while v % 2 == 0:
        v //= 2
    return v.bit_length()


def spread(lo_, hi_):
    if hi_ - lo_ + 1 <= MAXV:
        return list(range(lo_, hi_ + 1))
    pts = set(np.linspace(lo_, hi_, MAXV // 2).astype(int).tolist())
    pts |= {v for v in (1 << e for e in range(17)) if lo_ <= v <= hi_}
    pts |= {v - (v % (1 << e)) for v in (hi_,) for e in range(17) if lo_ <= v - (v % (1 << e))}
    return sorted(pts)


def s_round(dlo, dhi):
    """Values of d = 65536 - S in [dlo, dhi], those whose S has fewest significant bits first, then a spread."""
    vals = set()
    for e in range(17):
        q = 1 << e
        for S in ((E1 - dhi + q - 1) // q * q, (E1 - dlo) // q * q):
            if dlo <= E1 - S <= dhi:
                vals.add(E1 - S)
    vals |= set(spread(dlo, dhi))
    return sorted(vals, key=lambda d: (bits(E1 - d), d))


def fit_stretch(x, a, b, s_min, n_end):
    """Every exact one-note explanation of x[a:b] (window up to n_end, whose tail must stay silent)."""
    sols = []
    for inst, midi, (p1lo, p1hi), s in osc_candidates(x, a, b, s_min):
        n = n_end - s
        k = np.arange(n, dtype=np.int64)
        y = x[s:n_end]
        p1s = sorted(range(p1lo, p1hi + 1), key=lambda v: (bits(v), v)) if inst == 0 else [0]
        o = osc(inst, midi, p1s[0], k)
        last_nz = b - 1 - s
        peak = int(np.argmax(np.abs(y)))
        sl = slice(max(0, peak - 256), peak + 256)
        for vel in range(1, 128):
            if env_intervals(o[sl], y[sl], vel)[2].any():
                continue
            lo, hi, bad = env_intervals(o, y, vel)
            if bad.any():
                continue
            for A in attack_candidates(lo, hi, min(n, E1 + 1)):
                da, db = decay_bounds(lo, hi, A, n)
                cands = decay_candidates(da, db)
                classes = {}
                for jb, D in cands:
                    _, cl, ch = decay_run(da, db, D)
                    jj = np.arange(jb, dtype=np.int64)
                    key = (jb, (E1 - (np.minimum(jj, D) * int(cl[jb - 1])) // D).tobytes(),
                           (E1 - (np.minimum(jj, D) * int(ch[jb - 1])) // D).tobytes())
                    sb = min(bits(E1 - v) for v in s_round(int(cl[jb - 1]), int(ch[jb - 1])))
                    classes.setdefault(key, []).append((bits(D) + sb, D, jb))
                reps = sorted((min(m)[2], min(m)[1]) for m in classes.values())   # (jb, D) of each class
                reps.sort(key=lambda t: (-t[0], t[1]))
                best_jL = None
                flat_done = False   # with 65536 - S = 0 the decay is flat and every D renders the same
                for jb, D in reps:
                    if best_jL is not None and jb <= best_jL:
                        break      # this hold ends before the found note-off: it cannot explain the held part
                    _, cl, ch = decay_run(da, db, D)
                    extra = None
                    for jL in range(jb - 1, max(-1, jb - 1 - LWIN), -1):
                        if extra is not None:
                            extra -= 1
                            if extra < 0:
                                break
                        L = A + jL
                        if L < 1 or cl[jL] > ch[jL]:
                            continue
                        found = False
                        for dlt in s_round(int(cl[jL]), int(ch[jL])):
                            if dlt == 0 and flat_done:
                                continue
                            S = E1 - dlt
                            srel = held(L, A, D, S)
                            rr = release_R(lo, hi, L, srel, n, last_nz)
                            if rr is None:
                                continue
                            for R in spread(*rr)[:8]:
                                if L + R > n and n_end < len(x):
                                    continue
                                ok_p1 = None
                                for p1 in p1s:
                                    v = render_note(inst, midi, p1, vel, L, (A, D, S, R, p1), min(L + R, len(x) - s))
                                    if len(v) > n:
                                        break
                                    seg = np.zeros(n, np.int64)
                                    seg[:len(v)] = v
                                    if np.array_equal(seg, y):
                                        ok_p1 = p1
                                        break
                                if ok_p1 is not None:
                                    if dlt == 0:
                                        flat_done = True
                                    sols.append(dict(inst=inst, midi=midi, vel=vel, start=s, length=L, A=A, D=D, S=S, R=R,
                                                     p1=ok_p1, p1_range=[p1lo, p1hi] if inst == 0 else None,
                                                     R_range=list(rr), S_range=[E1 - int(ch[jL]), E1 - int(cl[jL])]))
                                    found = True
                        if found:
                            if best_jL is None:
                                best_jL = jL
                            if extra is None:
                                extra = 64
                            if srel == 0:
                                break
    return sols


def canonical(sols):
    """Fewest significant bits over (A, D, S, R, p1), then smallest values."""
    def key(z):
        t = (z["A"], z["D"], z["S"], z["R"], z["p1"])
        return (sum(bits(v) for v in t), t)
    return min(sols, key=key)


def discover(x, log=print):
    st = stretches(x)
    found = []
    for i, (a, b) in enumerate(st):
        s_min = st[i - 1][1] if i else 0
        n_end = st[i + 1][0] if i + 1 < len(st) else len(x)
        if b - a > 200000:
            found.append(dict(stretch=[a, b], clean=False, why="too long"))
            continue
        sols = fit_stretch(x, a, b, s_min, n_end)
        if not sols:
            found.append(dict(stretch=[a, b], clean=False))
            continue
        c = canonical(sols)
        found.append(dict(stretch=[a, b], clean=True, n_solutions=len(sols),
                          presets_consistent=sorted({(z["A"], z["D"], z["S"], z["R"], z["p1"]) for z in sols}),
                          chosen=c))
        log(f"  stretch {a}-{b}: clean note, inst {c['inst']} midi {c['midi']} vel {c['vel']}, preset "
            f"{(c['A'], c['D'], c['S'], c['R'], c['p1'])} ({len(sols)} exact solutions)")
    return found


def dictionary(x, found):
    """Ordered presets for the joint search. Order: the longest run of consecutive clean stretches at the start or the
    end of the file (in time order), then any other clean stretch. A note already rendered exactly by an earlier preset
    of the same instrument adds nothing."""
    flags = [f["clean"] for f in found]
    lead = next((i for i, c in enumerate(flags) if not c), len(flags))
    trail = next((i for i, c in enumerate(reversed(flags)) if not c), len(flags))
    if lead >= trail:
        order = list(range(lead)) + [i for i in range(lead, len(found))]
    else:
        order = list(range(len(found) - trail, len(found))) + list(range(len(found) - trail))
    pres, used = [], []
    for i in order:
        f = found[i]
        if not f["clean"]:
            continue
        c = f["chosen"]
        dup = False
        for P, inst in zip(pres, used):
            if inst != c["inst"]:
                continue
            n = f["stretch"][1] - c["start"]
            v = render_note(c["inst"], c["midi"], P[4], c["vel"], c["length"], P[:5], min(c["length"] + P[3], len(x) - c["start"]))
            seg = np.zeros(n, np.int64)
            seg[:min(len(v), n)] = v[:n]
            if np.array_equal(seg, x[c["start"]:c["start"] + n]) and not x[c["start"] + len(v):c["start"] + max(len(v), n)].any():
                dup = True
                break
        if not dup:
            pres.append([c["A"], c["D"], c["S"], c["R"], c["p1"] if c["inst"] == 0 else 0, 0, 0, 0])
            used.append(c["inst"])
    return pres


if __name__ == "__main__":
    path = sys.argv[1]
    x = load(path)
    found = discover(x, log=lambda *a: print(*a, file=sys.stderr))
    out = dict(name=os.path.basename(path), presets=dictionary(x, found), stretches=found)
    if "--json" in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1, default=int)
    print(json.dumps(dict(name=out["name"], presets=out["presets"])))
