"""Reference solver (method fixed 29 Nov 2026 16:52 UTC): one base-task full file from its audio alone.

Inputs: the file's WAV, the task's synthesiser (blog/kolmo-audio-ctl2-v2/environment/synth/synth.py) and the
generator's value lists as stated in blog/kolmo-audio-ctl2-v2-vocab/instruction.md ("How the presets were drawn",
copied into ROLES and P1 below). Nothing else: no true presets, no labels, no priors from other trajectories.

Method: an exact time sweep with depth-first backtracking.
  * The state is a list of notes and a list of presets. A note is (start, inst, midi, vel, preset, L); L = None
    means the note is still held (open). A preset is (inst, candidate set): every (A, D, S, R, p1) tuple from the
    value lists that renders every sample explained so far exactly. The first tuple of a set renders; the others
    stay alive (deferred commitment) and are pruned only when a later sample contradicts them. Every pruning is
    visible in the log: each node line gives the size of every preset's candidate set ("sets=[...]") on the path
    taken, so a creation with several tuples and each later narrowing can be read off line by line.
  * T is the first sample where clip(sum of the notes) differs from the WAV. At T the solver lists every
    explanation that makes sample T exact: a note-off of an open note (each L, each tuple of its set), a new note
    (each start, instrument, pitch, pulse width, velocity and every (A, D, S) tuple of the value lists, R left open;
    joined to an existing preset when their sets intersect), a note-off together with a new note, or a switch to
    another tuple of a set. Each explanation is scored by how far it then renders exactly; the children are tried
    best first, and a dead end (no explanation of T) backtracks to the last choice point.
  * The file is solved when T reaches the end; the result is written as synth.render() parameters and checked by
    tools/blog/base_ref/check_exact.py, separately.

  python solver.py WAV OUT_PARAMS.json [--log LOG] [--max-nodes N] [--max-secs S]
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.environ.get("BASE_REF_SYNTH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                                                                     "..", "..", "blog", "kolmo-audio-ctl2-v2",
                                                                     "environment", "synth"))
import synth  # noqa: E402

E1 = 65536
MASK = synth.MASK32
# the value lists, verbatim from the vocabulary arm's instruction
ROLES = {
    "lead": ([16, 32, 64, 128, 256, 512], [256, 512, 1024, 2048, 4096], [16384, 24576, 32768, 49152, 65536],
             [128, 256, 512, 1024, 2048]),
    "pad": ([1024, 2048, 4096], [2048, 4096], [40000, 52000], [2048, 4096]),
    "drum": ([8, 16, 32], [800, 1600, 2400], [0], [64, 128]),
    "hat": ([8, 16, 32], [200, 300, 400], [0], [32]),
}
P1 = [32, 64, 96, 128, 160, 192]
INSTS = (0, 1, 2, 3, 5)          # the corpus's instruments (instruction: 0, 1, 2, 3 and 5 only)
ADS = []                          # (A, D, S, role)
for role, (As, Ds, Ss, Rs) in ROLES.items():
    ADS += [(a, d, s_, role) for a in As for d in Ds for s_ in Ss]
ADS_A = np.array([t[0] for t in ADS], np.int64)[:, None]
ADS_D = np.array([t[1] for t in ADS], np.int64)[:, None]
ADS_S = np.array([t[2] for t in ADS], np.int64)[:, None]
VEL = np.arange(1, 128, dtype=np.int64)

LAG_ON = 256      # how far before T a new note may start (its first samples can round to 0)
LAG_OFF = 768     # how far before T a note-off may be (the first release samples can round to the held value)
H = 8192          # horizon for comparing explanations
MAXKIDS = 16
CHORD_DEPTH = 0      # chord search (experimental, off: it solves no plain-file opening yet)
DEEPEST = None
WEAK, WEAK_RUN, WEAK_KIDS = 48, 2, 2


def osc(inst, midi, p1, k):
    if inst == 5:
        return np.where(synth.LFSR[k % 65535] == 1, 20000, -20000).astype(np.int64)
    p = (k * int(synth.INC[midi])) & MASK
    if inst == 0:
        return np.where((p >> 24) < p1, 24000, -24000).astype(np.int64)
    if inst == 1:
        return (p >> 16) - 32768
    if inst == 2:
        t = p >> 15
        return np.where(t < 65536, t, 131071 - t) - 32768
    return synth.SINE[p >> 22]


def held(k, A, D, S):
    return np.where(k < A, (k * E1) // A, np.where(k < A + D, E1 - ((k - A) * (E1 - S)) // D, S))


def env(k, L, A, D, S, R):
    if L is None:
        return held(k, A, D, S)
    srel = int(held(np.array([L]), A, D, S)[0])
    return np.where(k >= L, srel - (srel * (k - L)) // R, held(np.minimum(k, L), A, D, S))


class File:
    def __init__(self, x):
        self.x = x
        self.N = len(x)
        self.clip = (x >= 32767) | (x <= -32768)


def span(note, tup, N):
    s, inst, midi, vel, pid, L = note
    return s, (N if L is None else min(s + L + tup[3], N))


def seg(note, tup, a, b, N):
    """The note's samples over [a, b) (zeros outside the note)."""
    s, inst, midi, vel, pid, L = note
    out = np.zeros(b - a, np.int64)
    lo, hi = max(a, s), min(b, span(note, tup, N)[1])
    if lo >= hi:
        return out
    k = np.arange(lo - s, hi - s, dtype=np.int64)
    A, D, S, R, p1 = tup
    out[lo - a:hi - a] = (((osc(inst, midi, p1, k) * env(k, L, A, D, S, R)) >> 16) * vel) >> 7
    return out


class State:
    __slots__ = ("notes", "presets", "T", "why", "weak")

    def __init__(self, notes, presets, T=0, why="", weak=0):
        self.notes, self.presets, self.T, self.why, self.weak = notes, presets, T, why, weak

    def tup(self, note):
        return self.presets[note[4]][1][0]

    def acc(self, F, a, b, skip=None):
        out = np.zeros(b - a, np.int64)
        for i, n in enumerate(self.notes):
            if i == skip or n[0] >= b:
                continue
            t = self.tup(n)
            if span(n, t, F.N)[1] <= a:
                continue
            out += seg(n, t, a, b, F.N)
        return out


def first_mismatch(F, st, T0, chunk=16384):
    t = T0
    while t < F.N:
        b = min(F.N, t + chunk)
        d = np.nonzero(np.clip(st.acc(F, t, b), -32768, 32767) != F.x[t:b])[0]
        if len(d):
            return t + int(d[0])
        t = b
    return F.N


def reach_rows(total, xw, start):
    """total: (M, W) unclipped predictions over a window whose column 0 is absolute `start`. First mismatch per row
    (absolute), or start + W."""
    bad = np.clip(total, -32768, 32767) != xw[None, :]
    any_ = bad.any(1)
    return np.where(any_, start + bad.argmax(1), start + total.shape[1])


# ---- explanations -------------------------------------------------------------------------------------------------
def note_offs(F, st, T, base_cache):
    """Every (note index, L, tuple) whose note-off makes sample T exact; returns [(reach, i, L, tuples)]."""
    out = []
    for i, n in enumerate(st.notes):
        s, inst, midi, vel, pid, L = n
        if L is not None or s >= T:
            continue
        cands = st.presets[pid][1]
        if all(c[2] == 0 for c in cands) and T - s >= max(c[0] + c[1] for c in cands):
            continue                       # decayed to 0: a note-off is inaudible (closed in normalise())
        Lmin, Lmax = max(1, T - s - LAG_OFF), T - s - 1
        if Lmax < Lmin:
            continue
        a, b = s + Lmin, min(F.N, T + H)
        base = st.acc(F, a, b, skip=i)
        xw = F.x[a:b]
        k = np.arange(Lmin, b - s, dtype=np.int64)
        by_L = {}
        for tup in cands:
            A, D, S, R, p1 = tup
            o = osc(inst, midi, p1, k)
            Ls = np.arange(Lmin, Lmax + 1, dtype=np.int64)
            # stage 1: short window up to T + 64
            w1 = min(b - a, T + 64 - a)
            kk = k[None, :w1]
            hl = held(np.minimum(kk, Ls[:, None]), A, D, S)
            srel = held(Ls[:, None], A, D, S)
            e = np.where(kk >= Ls[:, None], srel - (srel * (kk - Ls[:, None])) // R, hl)
            e = np.where(kk < Ls[:, None] + R, e, 0)
            v = (((o[None, :w1] * e) >> 16) * vel) >> 7
            r = reach_rows(base[None, :w1] + v, xw[:w1], a)
            good = np.nonzero(r > T)[0]
            for j in good.tolist():
                Lj = int(Ls[j])
                nn = (s, inst, midi, vel, pid, Lj)
                v2 = seg(nn, tup, a, b, F.N)
                r2 = int(reach_rows((base + v2)[None, :], xw, a)[0])
                by_L.setdefault(Lj, {}).setdefault(r2, []).append(tup)
        for Lj, d in by_L.items():
            r2 = max(d)
            out.append((r2, i, Lj, d[r2]))
    return out


def sign_candidates(F, y, wa, T, s_lo, tiers=(128, 48, 16)):
    """(inst, midi, p1 list, s) whose oscillator signs fit the residual y (window starting at absolute wa)."""
    rel = np.arange(len(y))
    clipped = F.clip[wa:wa + len(y)]
    after = np.nonzero((rel >= T - wa) & (y != 0) & ~clipped)[0]
    out = []
    for nq in tiers:
        q = after[:nq]
        if len(q) < 4:
            q = after
        if len(q) == 0:
            return []
        qa = q + wa
        sg = np.sign(y[q])
        svals = np.arange(max(s_lo, T - LAG_ON), T, dtype=np.int64)        # start s < T (env(0) = 0)
        zpos = np.arange(max(s_lo, T - LAG_ON) + 1, T, dtype=np.int64)       # samples between s and T: residual 0
        zpos = zpos[(y[zpos - wa] == 0) & ~clipped[zpos - wa]] if len(zpos) else zpos
        pts = np.concatenate((zpos, qa))
        need = np.concatenate((np.zeros(len(zpos), np.int64), sg))         # 0: o >= 0 required; +1: o > 0; -1: o < 0
        kk = pts[None, :] - svals[:, None]
        live = kk > 0                                                       # constraint applies only after the start
        out = []
        # noise
        o = np.where(synth.LFSR[np.maximum(kk, 0) % 65535] == 1, 1, -1)
        ok = (~live | ((need >= 0) & (o > 0)) | ((need < 0) & (o < 0))).all(1)
        out += [(5, 0, [0], int(svals[i])) for i in np.nonzero(ok)[0]]
        for midi in range(128):
            ph = (kk * int(synth.INC[midi])) & MASK
            h = ph >> 24
            lo = np.where(live & (need >= 0), h + 1, 1).max(1)
            hi = np.where(live & (need < 0), h, 255).min(1)
            for i in np.nonzero(lo <= hi)[0]:
                p1s = [p for p in P1 if lo[i] <= p <= hi[i]]
                if p1s:
                    out.append((0, midi, p1s, int(svals[i])))
            for inst in (1, 2, 3):
                if inst == 1:
                    o = (ph >> 16) - 32768
                elif inst == 2:
                    t = ph >> 15
                    o = np.where(t < 65536, t, 131071 - t) - 32768
                else:
                    o = synth.SINE[ph >> 22]
                ok = (~live | ((need == 0) & (o >= 0)) | ((need > 0) & (o > 0)) | ((need < 0) & (o < 0))).all(1)
                out += [(inst, midi, [0], int(svals[i])) for i in np.nonzero(ok)[0]]
        # an exact bound on how long a note's first samples can all round to 0 (vel 1, the longest attack in the
        # lists, A = 4096): square |o| = 24000 gives 0 only for k <= 21, noise |o| = 20000 for k <= 26; saw and
        # triangle start at -32768, so their output is non-zero at k = 1; sine can stay at 0 longer
        # (counted over unclipped samples only: a clipped sample hides whatever the new note adds there)
        lagmax = {0: 21, 5: 26, 1: 1, 2: 1, 3: LAG_ON}
        vis = np.cumsum(~clipped)                      # vis[i] = unclipped samples in window[0..i]
        def unclipped_between(s_):                     # unclipped samples strictly between s_ and T
            return int(vis[T - 1 - wa] - vis[s_ - wa]) if T - 1 > s_ else 0
        out = [c for c in out if unclipped_between(c[3]) + 1 <= lagmax[c[0]]]
        if out or len(q) == len(after):
            return out
    return out


def new_notes(F, st, T, base=None, base_a=None, skip_until=None):
    """Every new note (start, inst, midi, vel, (A, D, S) set) that makes T exact over the residual of `base`."""
    wa = max(0, T - LAG_ON)
    wb = min(F.N, T + H)
    if base is None:
        base = st.acc(F, wa, wb)
    else:
        base = base[wa - base_a:wb - base_a]
    xw = F.x[wa:wb]
    y = xw - base
    s_lo = 0
    for tier in (128, 32, 8):
        cands = sign_candidates(F, y, wa, T, s_lo, tiers=(tier,))
        res = enumerate_notes(F, cands, base, xw, wa, wb, T)
        if res:
            return res
    return []


def vel_reach(o, e, y, ok):
    """Velocities 1..127 with ((o*e >> 16) * vel) >> 7 == y, sample by sample, as running intervals.
    o (K,), e (M, K), y (K,) target values, ok (K,) samples that constrain (unclipped). Returns per row the reach
    (first k where no velocity fits, or K) and the velocity interval at reach - 1."""
    w = (o[None, :] * e) >> 16
    yy = y[None, :]
    pos, neg = w > 0, w < 0
    wp = np.where(pos, w, 1)
    wn = np.where(neg, w, -1)
    lo = np.where(pos, -((-128 * yy) // wp), np.where(neg, -((-(128 * yy + 127)) // wn), 1))
    hi = np.where(pos, (128 * yy + 127) // wp, np.where(neg, (128 * yy) // wn, 127))
    zero_bad = (w == 0) & (yy != 0)
    lo = np.where(zero_bad, 128, lo)
    lo = np.where(ok[None, :], lo, 1)
    hi = np.where(ok[None, :], hi, 127)
    lc = np.maximum(np.maximum.accumulate(lo, 1), 1)
    hc = np.minimum(np.minimum.accumulate(hi, 1), 127)
    bad = lc > hc
    reach = np.where(bad.any(1), bad.argmax(1), e.shape[1])
    j = np.maximum(reach - 1, 0)
    rows = np.arange(e.shape[0])
    return reach, lc[rows, j], hc[rows, j]


def vel_reach_b(o, e, y, ok):
    """vel_reach over a leading batch axis: o (m, 1, K), e (m, a, K); returns reach (m, a)."""
    w = (o * e) >> 16
    yy = y[None, None, :]
    pos, neg = w > 0, w < 0
    wp = np.where(pos, w, 1)
    wn = np.where(neg, w, -1)
    lo = np.where(pos, -((-128 * yy) // wp), np.where(neg, -((-(128 * yy + 127)) // wn), 1))
    hi = np.where(pos, (128 * yy + 127) // wp, np.where(neg, (128 * yy) // wn, 127))
    lo = np.where((w == 0) & (yy != 0), 128, lo)
    lo = np.where(ok[None, None, :], lo, 1)
    hi = np.where(ok[None, None, :], hi, 127)
    bad = np.maximum(np.maximum.accumulate(lo, 2), 1) > np.minimum(np.minimum.accumulate(hi, 2), 127)
    return np.where(bad.any(2), bad.argmax(2), e.shape[2]), None, None


def enumerate_notes(F, cands, base, xw, wa, wb, T):
    """For every (inst, midi, p1, s) candidate: every (A, D, S) of the value lists and the velocities that render
    the residual exactly, as far as possible; velocity is solved as an integer interval, not enumerated."""
    res = []
    y_all = xw - base
    okc = ~F.clip[wa:wb]
    members = [(inst, midi, p1, s) for inst, midi, p1s, s in cands for p1 in p1s]
    stage = []
    if not members:
        return []
    # prefilter, vectorised over members: the 8 samples from T must be exact for some (A, D, S) and velocity
    M = np.array(members, dtype=np.int64)
    K8 = min(T + 8, wb) - T
    kk = (T - M[:, 3])[:, None] + np.arange(K8, dtype=np.int64)[None, :]          # (m, 8)
    o = np.empty_like(kk)
    for inst in INSTS:
        sel = M[:, 0] == inst
        if not sel.any():
            continue
        ks = kk[sel]
        if inst == 5:
            o[sel] = np.where(synth.LFSR[ks % 65535] == 1, 20000, -20000)
            continue
        ph = (ks * synth.INC[M[sel, 1]][:, None]) & MASK
        if inst == 0:
            o[sel] = np.where((ph >> 24) < M[sel, 2][:, None], 24000, -24000)
        elif inst == 1:
            o[sel] = (ph >> 16) - 32768
        elif inst == 2:
            t = ph >> 15
            o[sel] = np.where(t < 65536, t, 131071 - t) - 32768
        else:
            o[sel] = synth.SINE[ph >> 22]
    y8 = y_all[T - wa:T - wa + K8]
    ok8 = okc[T - wa:T - wa + K8]
    rmax = np.zeros((len(M), len(ADS)), np.int64)
    step = max(1, 3_000_000 // (len(ADS) * K8))
    for c0 in range(0, len(M), step):
        kc, oc = kk[c0:c0 + step], o[c0:c0 + step]
        e = held(kc[:, None, :], ADS_A[None, :, :], ADS_D[None, :, :], ADS_S[None, :, :])   # (m, a, 8)
        mm, aa, KK = e.shape
        r, _, _ = vel_reach_b(oc[:, None, :], e, y8, ok8)
        rmax[c0:c0 + step] = r
    need = min(K8, int(rmax.max()))
    if need <= 0:
        return []
    for i in np.nonzero((rmax >= need).any(1))[0]:
        inst, midi, p1, s = members[i]
        stage.append((inst, midi, p1, s, np.nonzero(rmax[i] >= need)[0]))
    for inst, midi, p1, s, live in stage:
        ai = live
        for K in (min(T + 64, wb) - s, 512, 4096, wb - s):
            K = min(max(K, 1), wb - s)
            k = np.arange(K, dtype=np.int64)
            o = osc(inst, midi, p1, k)
            e = held(k[None, :], ADS_A[ai], ADS_D[ai], ADS_S[ai])
            r, vl, vh = vel_reach(o, e, y_all[s - wa:s - wa + K], okc[s - wa:s - wa + K])
            top = int(r.max())
            keep = r == top
            ai, vl, vh = ai[keep], vl[keep], vh[keep]
            if s + top <= T or top < K or K == wb - s:
                break
        if s + top <= T:
            continue
        for a_, l_, h_ in zip(ai.tolist(), vl.tolist(), vh.tolist()):
            for vel in range(l_, h_ + 1):
                res.append((s + top, s, inst, midi, vel, p1, [ADS[a_]]))
    # merge rows that differ only in (A, D, S); keep the explanations that reach furthest
    if not res:
        return []
    top = max(z[0] for z in res)
    merged = {}
    for z in res:
        if z[0] >= top:
            merged.setdefault(z[:6], []).extend(z[6])
    return [k + (v,) for k, v in merged.items()]


def tuples_for(ads_role, p1):
    out = []
    for A, D, S, role in ads_role:
        out += [(A, D, S, R, p1) for R in ROLES[role][3]]
    return out


def normalise(st, T):
    """Close open notes that have decayed to 0 (S = 0 tuples past A + D): their note-off is inaudible; L = A + D."""
    notes = list(st.notes)
    for i, n in enumerate(notes):
        if n[5] is None:
            c = st.presets[n[4]][1]
            if all(t[2] == 0 for t in c):
                ad = max(t[0] + t[1] for t in c)
                if T - n[0] >= ad and len({t[0] + t[1] for t in c}) == 1:
                    notes[i] = n[:5] + (ad,)
    st.notes = notes
    return st


def prune(F, st, a, b, log):
    """Drop every candidate tuple that is contradicted over [a, b); the first surviving tuple renders."""
    if b <= a:
        return st
    presets = list(st.presets)
    for pid, (inst, cands) in enumerate(presets):
        if len(cands) == 1:
            continue
        idx = [i for i, n in enumerate(st.notes) if n[4] == pid and n[0] < b and span(n, cands[0], F.N)[1] > a]
        if not idx:
            continue
        others = st.acc(F, a, b) - sum(seg(st.notes[i], cands[0], a, b, F.N) for i in idx)
        keep = []
        for c in cands:
            tot = others + sum(seg(st.notes[i], c, a, b, F.N) for i in idx)
            if np.array_equal(np.clip(tot, -32768, 32767), F.x[a:b]):
                keep.append(c)
        if len(keep) < len(cands):
            log(f"    prune preset {pid}: {len(cands)} -> {len(keep)} tuples over [{a}, {b})")
        presets[pid] = (inst, keep)
        if not keep:
            return None
    st.presets = presets
    return st


# ---- chords: several notes starting together ------------------------------------------------------------------------
ATOMS = [(inst, midi, p1) for inst in (0, 1, 2, 3) for midi in range(128) for p1 in (P1 if inst == 0 else [0])]
ATOMS.append((5, 0, 0))
PEEL_W, PEEL_TOP = 512, 12


def peel_candidates(F, y, ok, s0):
    """Ranked hypotheses for one note of a chord starting at s0, from the residual y over [s0, s0 + len(y)).
    The dictionary is every oscillator (instrument, pitch, pulse width, started at s0) times every (A, D, S)
    envelope shape of the value lists; a column's least-squares coefficient is velocity / 128. The columns that
    explain most of y come first, each with its rounded velocity and the two neighbours. Only a ranking: every
    hypothesis is then checked exactly."""
    Wn = len(y)
    k = np.arange(Wn, dtype=np.int64)
    okf = ok.astype(float)
    Dm = np.array([osc(i, m, p, k) for i, m, p in ATOMS], float) * okf[None, :]
    yv = y * okf
    E = held(k[None, :], ADS_A, ADS_D, ADS_S).astype(float) / 65536.0          # (ads, Wn)
    best = []
    for ai in range(len(ADS)):
        M = Dm * E[ai][None, :]
        num = M @ yv
        den = (M * M).sum(1) + 1e-9
        sc = num * num / den
        top = np.argpartition(-sc, 8)[:8]
        best += [(float(sc[t]), int(t), ai, float(num[t] / den[t])) for t in top]
    best.sort(key=lambda z: -z[0])
    out = []
    for sc, t, ai, c in best[:PEEL_TOP]:
        v0 = int(round(c * 128))
        for v in (v0, v0 - 1, v0 + 1):
            if 1 <= v <= 127:
                out.append(ATOMS[t] + (s0, ADS[ai], v))
    return out


def chord_children(F, st, T, depth, why0):
    """New states that explain T with two or more notes starting at T - 1: peel one hypothesised note, then the
    exact single-note search on what is left (or peel again, up to `depth`)."""
    s0 = T - 1
    wb = min(F.N, s0 + PEEL_W)
    y = (F.x[s0:wb] - st.acc(F, s0, wb)).astype(float)
    ok = ~F.clip[s0:wb]
    res = []
    for inst, midi, p1, s, (A, D, S, role), vel in peel_candidates(F, y, ok, s0):
        tset = [(A, D, S, R, p1) for R in ROLES[role][3]]
        opts = [(pid, [t for t in pc if t in tset]) for pid, (pin, pc) in enumerate(st.presets) if pin == inst]
        opts = [(pid, c) for pid, c in opts if c] + [(None, tset)]
        for pid, cs in opts[:2]:
            presets = list(st.presets)
            if pid is None:
                pid = len(presets)
                presets.append((inst, cs))
            else:
                presets[pid] = (inst, cs)
            st2 = State(list(st.notes) + [(s, inst, midi, vel, pid, None)], presets, T)
            why = why0 + f"chord note s={s} inst {inst} midi {midi} vel {vel} preset {pid} + "
            nn = new_notes(F, st2, T)
            if nn and max(z[0] for z in nn) > T + WEAK:
                res.append((st2, nn, why))
            elif depth > 1:
                res += chord_children(F, st2, T, depth - 1, why)
            if res:
                return res
    return res


def explain(F, st, log):
    T = st.T
    kids = []

    def add(notes, presets, why, a):
        c = State(notes, presets, T, why)
        c = normalise(c, T)
        r = first_mismatch(F, c, max(0, a))
        if r <= T:
            return
        c.T = r
        kids.append(c)

    # note-offs
    offs = note_offs(F, st, T, None)
    for r, i, L, tups in sorted(offs, key=lambda z: -z[0])[:MAXKIDS]:
        notes = list(st.notes)
        notes[i] = notes[i][:5] + (L,)
        presets = list(st.presets)
        pid = notes[i][4]
        presets[pid] = (presets[pid][0], [t for t in presets[pid][1] if t in tups])
        add(notes, presets, f"off note {i} L={L} ({len(tups)} tuples)", notes[i][0] + L)

    def with_new(base_notes, base_presets, newn, why0):
        # pulse widths that fit equally stay in one candidate set (p1 is a preset parameter: deferred)
        grouped = {}
        for best, s, inst, midi, vel, p1, adsr in newn:
            g = grouped.setdefault((best, s, inst, midi, vel), [])
            for t in tuples_for(adsr, p1 if inst == 0 else 0):
                if t not in g:
                    g.append(t)
        for (best, s, inst, midi, vel), tset in grouped.items():
            # join an existing preset of the same instrument when the sets intersect
            for pid, (pin, pc) in enumerate(base_presets):
                if pin != inst:
                    continue
                inter = [t for t in pc if t in set(tset)]
                if inter:
                    presets = list(base_presets)
                    presets[pid] = (pin, inter)
                    add(base_notes + [(s, inst, midi, vel, pid, None)], presets,
                        why0 + f"new note s={s} inst {inst} midi {midi} vel {vel} preset {pid} ({len(inter)} tuples)", s)
            presets = list(base_presets) + [(inst, tset)]
            add(base_notes + [(s, inst, midi, vel, len(base_presets), None)], presets,
                why0 + f"new note s={s} inst {inst} midi {midi} vel {vel} NEW preset {len(base_presets)} "
                f"({len(tset)} tuples)", s)

    with_new(list(st.notes), list(st.presets), new_notes(F, st, T), "")
    # note-off together with a new note: the note-off variants that keep everything before T exact
    if not any(k.T > T + 64 for k in kids):
        for r, i, L, tups in sorted(offs, key=lambda z: (-z[0], -z[2]))[:6]:
            notes = list(st.notes)
            notes[i] = notes[i][:5] + (L,)
            presets = list(st.presets)
            pid = notes[i][4]
            presets[pid] = (presets[pid][0], [t for t in presets[pid][1] if t in tups])
            tmp = State(notes, presets, T)
            with_new(notes, presets, new_notes(F, tmp, T), f"off note {i} L={L} + ")
    # switch to another tuple of a set together with a new note: one variant per distinct rendering of the set's
    # notes over the next samples (a set's tuples can separate exactly where another note starts)
    if not any(k.T > T + WEAK for k in kids):
        for pid, (inst, cands) in enumerate(st.presets):
            if len(cands) < 2:
                continue
            idx = [i for i, n in enumerate(st.notes) if n[4] == pid and n[0] < T + 512
                   and span(n, cands[0], F.N)[1] > T]
            if not idx:
                continue
            groups = {}
            for c in cands:
                sig = b"".join(seg(st.notes[i], c, T, min(F.N, T + 512), F.N).tobytes() for i in idx)
                groups.setdefault(sig, []).append(c)
            for g in groups.values():
                if g[0] == cands[0] or cands[0] in g:
                    continue
                presets = list(st.presets)
                presets[pid] = (inst, g + [c for c in cands if c not in g])
                tmp = State(list(st.notes), presets, T)
                with_new(list(st.notes), presets, new_notes(F, tmp, T), f"switch preset {pid} to {g[0]} + ")
    # two or more notes starting together
    if not kids and CHORD_DEPTH > 0:
        for st2, nn, why in chord_children(F, st, T, CHORD_DEPTH, ""):
            with_new(list(st2.notes), list(st2.presets), nn, why)
    # switch to another tuple of a set
    for pid, (inst, cands) in enumerate(st.presets):
        for j in range(1, len(cands)):
            presets = list(st.presets)
            presets[pid] = (inst, [cands[j]] + cands[:j] + cands[j + 1:])
            add(list(st.notes), presets, f"switch preset {pid} to {cands[j]}", T)

    # prune each child's sets over what it now explains; best first
    out = []
    for c in kids:
        c2 = prune(F, c, max(0, T - LAG_OFF), c.T, lambda m: None)
        if c2 is not None:
            out.append(c2)
    # a path of WEAK_RUN consecutive steps that each explain fewer than WEAK samples is dropped: exact notes
    # reach the next event, and a run of tiny explanations is what a wrong earlier choice leaves behind
    for c in out:
        c.weak = st.weak + 1 if c.T - T < WEAK else 0
    out = [c for c in out if c.weak < WEAK_RUN]
    out.sort(key=lambda c: (-c.T, len(c.presets), len(c.notes)))
    strong = [c for c in out if c.weak == 0]
    return strong[:MAXKIDS] + [c for c in out if c.weak > 0][:WEAK_KIDS]


def solve(F, log, max_nodes=200000, max_secs=1e9):
    t0 = time.time()
    root = State([], [], 0, "root")
    root.T = first_mismatch(F, root, 0)
    stack = [[root]]
    nodes = backtracks = 0
    path = []
    global DEEPEST
    DEEPEST = root
    while stack:
        if not stack[-1]:
            stack.pop()
            if path:
                path.pop()
            backtracks += 1
            continue
        st = stack[-1].pop(0)
        path = path[:len(stack) - 1] + [st]
        nodes += 1
        if st.T > DEEPEST.T:
            DEEPEST = st
        alive = sum(len(p[1]) for p in st.presets)
        log(f"[{nodes}] T={st.T} depth={len(stack)} notes={len(st.notes)} presets={len(st.presets)} "
            f"tuples alive={alive} sets={[len(p[1]) for p in st.presets]} alts={len(stack[-1])} :: {st.why}")
        if st.T >= F.N:
            return st, dict(nodes=nodes, backtracks=backtracks, secs=time.time() - t0)
        if nodes >= max_nodes or time.time() - t0 > max_secs:
            return None, dict(nodes=nodes, backtracks=backtracks, secs=time.time() - t0, stopped_at=st.T,
                              best=max(p.T for p in path))
        kids = explain(F, st, log)
        if not kids:
            log(f"    dead end at T={st.T}")
        stack.append(kids)
    return None, dict(nodes=nodes, backtracks=backtracks, secs=time.time() - t0, exhausted=True)


def params(F, st):
    presets = [list(c[0][:4]) + [c[0][4], 0, 0, 0] for _, c in st.presets]
    events = []
    for s, inst, midi, vel, pid, L in st.notes:
        events.append([s, F.N - s if L is None else L, inst, midi, vel, 64, pid, 0])
    events.sort()
    return dict(channels=1, length=F.N, echo=None, kit=None, presets=presets, events=events)


if __name__ == "__main__":
    wav, out = sys.argv[1], sys.argv[2]
    a = sys.argv
    logf = open(a[a.index("--log") + 1], "w") if "--log" in a else sys.stderr
    mn = int(a[a.index("--max-nodes") + 1]) if "--max-nodes" in a else 200000
    ms = float(a[a.index("--max-secs") + 1]) if "--max-secs" in a else 1e9

    def log(m):
        print(m, file=logf, flush=True)
    b = open(wav, "rb").read()
    F = File(np.frombuffer(b[44:], dtype="<i2").astype(np.int64))
    st, info = solve(F, log, mn, ms)
    log(json.dumps(info))
    if st is not None:
        json.dump(params(F, st), open(out, "w"))
        log(f"solved: {len(st.notes)} notes, {len(st.presets)} presets; multi-tuple presets at the end: "
            f"{[(i, len(c)) for i, (_, c) in enumerate(st.presets) if len(c) > 1]}")
    else:
        d = DEEPEST
        json.dump(dict(T=d.T, notes=d.notes, presets=d.presets), open(out + ".deepest.json", "w"))
    print(json.dumps(info))
