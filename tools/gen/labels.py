"""Brute-force preset labels over the generator's vocabulary, up to render equivalence (R included).

For one preset p of a file f and a candidate set V, the ambiguity class is

    C_file(p, V) = {v in V : f rendered with p replaced by v is byte-identical to f}

and, for a note e of preset p that sounds alone (no other event overlaps its support start .. start + length + R),

    C_note(p, e, V) = {v in V : note e rendered with v is sample-identical to note e rendered with p}.

C_file is always a subset of C_note. A file's isolated note identifies its preset up to render equivalence when the
two classes are equal: every candidate consistent with that note renders the whole file correctly.

Candidate sets, both over (A, D, S, R) and, for square presets, the pulse width p1 (p2 and vibrato stay 0):
  "grammar"  the tuples tools/taskbuild/kolmo/grammar.py can emit in any role (lead/bass/solo, pad, drum, hat): 801
  "values"   the product of every value each parameter takes in any role: 7,040 (stronger: more look-alikes)

Exactness: the mix is a sum of int64 voices clipped to int16 (many files do clip). A candidate v is accepted when
clip(mix - V_p + V_v) == clip(mix) on every sample, so a candidate that differs only where the mix is clipped counts
as render-equivalent, as it should. Each note's voice comes from a cached oscillator times the envelope; labels()
first checks that this renderer gives synth.voice's samples for the true preset.
"""
import itertools
import os
import sys

import numpy as np

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "taskbuild", "kolmo"))
import synth  # noqa: E402

# grammar.preset(), per role. hat: a drum preset whose D, S, R are overwritten with (200|300|400, 0, 32).
ROLE_VALUES = {
    "melodic": ([16, 32, 64, 128, 256, 512], [256, 512, 1024, 2048, 4096], [16384, 24576, 32768, 49152, 65536], [128, 256, 512, 1024, 2048]),
    "pad": ([1024, 2048, 4096], [2048, 4096], [40000, 52000], [2048, 4096]),
    "drum": ([8, 16, 32], [800, 1600, 2400], [0], [64, 128]),
    "hat": ([8, 16, 32], [200, 300, 400], [0], [32]),
}
P1_SQUARE = [32, 64, 96, 128, 160, 192]


def grammar_tuples():
    out = set()
    for vals in ROLE_VALUES.values():
        out.update(itertools.product(*vals))
    return sorted(out)


def value_tuples():
    per = [sorted(set().union(*(set(v[i]) for v in ROLE_VALUES.values()))) for i in range(4)]
    return sorted(itertools.product(*per))


VOCABS = {"grammar": grammar_tuples(), "values": value_tuples()}
assert len(VOCABS["grammar"]) == 801 and len(VOCABS["values"]) == 7040, {k: len(v) for k, v in VOCABS.items()}


MAX_R = max(r for (_a, _d, _s, r) in VOCABS["values"])


def padded(v, n):
    out = np.zeros(n, dtype=np.int64)
    out[:len(v)] = v
    return out


def candidates(preset, inst, vocab):
    p1s = P1_SQUARE if inst == 0 else [preset[4]]
    return [(A, D, S, R, p1, preset[5], preset[6], preset[7]) for (A, D, S, R) in VOCABS[vocab] for p1 in p1s]


class Notes:
    """Renders one file's notes with substituted presets, exactly as synth.render does (mono), caching each note's
    oscillator: only the envelope depends on (A, D, S, R), and the oscillator on p1 alone."""

    def __init__(self, f):
        self.f, self.osc = f, {}

    def pcm(self, ev, preset):
        s, L, inst, midi, vel, _pan, _pr, det = ev
        n = min(L + preset[3], self.f["length"] - s)
        if n <= 0:
            return np.zeros(0, dtype=np.int64)
        key = (inst, midi, L, det, preset[4] if inst == 0 else None)
        o = self.osc.get(key)
        if o is None or len(o) < n:
            nmax = min(L + 4096, self.f["length"] - s)
            o = bare_osc(inst, midi, nmax, preset, det)
            self.osc[key] = o
        env = synth.envelope(n, L, *preset[:4])
        return ((o[:n] * env) >> 16) * vel >> 7


def bare_osc(inst, midi, n, preset, det):
    """synth.voice's oscillator before the envelope (base synth: no fm, kit or vibrato in these files)."""
    assert inst in (0, 1, 2, 3, 5) and preset[6] == 0 and preset[7] == 0, (inst, preset)
    if inst == 5:
        return np.where(synth.LFSR[np.arange(n) % 65535] == 1, 20000, -20000).astype(np.int64)
    p = synth.phase(n, int(synth.INC[midi]) + det, 0, 0)
    if inst == 0:
        return np.where((p >> 24) < preset[4], 24000, -24000).astype(np.int64)
    if inst == 1:
        return (p >> 16) - 32768
    if inst == 2:
        t = p >> 15
        return np.where(t < 65536, t, 131071 - t) - 32768
    return synth.SINE[p >> 22]


def note_pcm(f, ev, preset):
    """One event's voice (after velocity) rendered with `preset` in place of its own, via synth.voice (reference)."""
    s, L, inst, midi, vel, _pan, _pr, det = ev
    n = min(L + preset[3], f["length"] - s)
    if n <= 0:
        return np.zeros(0, dtype=np.int64)
    g = {"presets": [preset], "kit": f.get("kit")}
    return (synth.voice(g, inst, midi, n, L, 0, det, {}) * vel) >> 7


def voice_sum(f, pi, preset):
    out = np.zeros(f["length"], dtype=np.int64)
    for ev in f["events"]:
        if ev[6] == pi:
            v = note_pcm(f, ev, preset)
            out[ev[0]:ev[0] + len(v)] += v
    return out


def renders_equal(nr, evs, preset, v_true, mix, ref_mix):
    """The file rendered with `preset` for the notes evs (sorted by start) equals the file: clip(mix - v_true + v)
    == clip(mix) sample for sample, with v the candidate's voice. Region [s_j, s_j+1) is final once note j is added
    (no later note of the preset starts before s_j+1), so it is compared then: exact, with early rejection. Before the
    first note the voice is 0 in both."""
    N = len(v_true)
    acc = np.zeros(N, dtype=np.int64)
    for j, ev in enumerate(evs):
        v = nr.pcm(ev, preset)
        acc[ev[0]:ev[0] + len(v)] += v
        a, b = ev[0], (evs[j + 1][0] if j + 1 < len(evs) else N)
        if b > a:
            seg = acc[a:b] - v_true[a:b]
            if seg.any() and not np.array_equal(np.clip(mix[a:b] + seg, -32768, 32767), ref_mix[a:b]):
                return False
    return True


def sum_notes(nr, evs, preset, N):
    out = np.zeros(N, dtype=np.int64)
    for ev in evs:
        v = nr.pcm(ev, preset)
        out[ev[0]:ev[0] + len(v)] += v
    return out


def unclipped_mix(f):
    assert f["channels"] == 1 and not f.get("echo"), "mono files without echo only"
    mix = np.zeros(f["length"], dtype=np.int64)
    for ev in f["events"]:
        v = note_pcm(f, ev, tuple(f["presets"][ev[6]]))
        mix[ev[0]:ev[0] + len(v)] += v
    return mix


def support(f, ev):
    return ev[0], min(ev[0] + ev[1] + f["presets"][ev[6]][3], f["length"])


def is_alone(f, k):
    """Event k overlaps no other event's support."""
    s, e = support(f, f["events"][k])
    return all(j == k or support(f, g)[1] <= s or support(f, g)[0] >= e for j, g in enumerate(f["events"]))


def labels(f, iso=None, vocabs=("grammar", "values")):
    """Per preset: {vocab: {"file": class, "note": class or None}}, each class a sorted list of preset tuples.

    iso: {preset index: event index} of notes that sound alone. Their C_note is computed, and C_file is searched
    among C_note's members only (exact: C_file is a subset of C_note). Without an isolated note every candidate is
    tested with renders_equal (early rejection)."""
    iso = iso or {}
    mix = unclipped_mix(f)
    saturated = bool((mix >= 32767).any() or (mix <= -32768).any())
    ref_mix = np.clip(mix, -32768, 32767)
    nr = Notes(f)
    out = []
    for pi, true_p in enumerate(f["presets"]):
        true_p = tuple(true_p)
        evs = sorted(e for e in f["events"] if e[6] == pi)
        inst = evs[0][2]
        v_true = voice_sum(f, pi, true_p)
        # the cached renderer must agree with synth.voice on this preset's notes
        if not np.array_equal(sum_notes(nr, evs, true_p, len(v_true)), v_true):
            raise AssertionError(f"preset {pi}: cached renderer differs from synth.voice")
        rec = {"preset": pi, "true": list(true_p), "inst": inst, "notes": len(evs), "saturated_mix": saturated}
        for vocab in vocabs:
            cands = candidates(true_p, inst, vocab)
            for c in cands[:: max(1, len(cands) // 5)]:  # spot check: cached renderer == synth.voice on other presets
                if not np.array_equal(nr.pcm(evs[0], c), note_pcm(f, evs[0], c)):
                    raise AssertionError(f"preset {pi}: cached renderer differs from synth.voice for {c}")
            if true_p not in cands:
                raise AssertionError(f"preset {pi} {true_p} not in the {vocab} vocabulary")
            note_cls = None
            pool = cands
            if pi in iso:
                k = iso[pi]
                ev = f["events"][k]
                assert ev[6] == pi and is_alone(f, k), (pi, k)
                # compare over the longest support any candidate can have (R up to 4096): a candidate with a longer
                # release that adds only zeros renders the same audio, so arrays are zero-padded to one window
                W = min(ev[0] + ev[1] + MAX_R, f["length"]) - ev[0]
                others = [g for j, g in enumerate(f["events"]) if j != k and g[0] < ev[0] + W and support(f, g)[1] > ev[0]]
                assert not others, (pi, k, "another event inside the isolated note's window")
                want = padded(nr.pcm(ev, true_p), W)
                note_cls = [c for c in cands if np.array_equal(padded(nr.pcm(ev, c), W), want)]
                pool = note_cls
            file_cls = [c for c in pool if renders_equal(nr, evs, c, v_true, mix, ref_mix)]
            assert true_p in file_cls
            rec[vocab] = {"file": [list(c) for c in file_cls], "note": None if note_cls is None else [list(c) for c in note_cls]}
        out.append(rec)
    return out
