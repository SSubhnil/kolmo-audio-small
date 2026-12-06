"""fig-envelopes: two presets, one sound. The envelope of the first bass note of one separated full mix under two
(decay, sustain) settings with the same slope.

Data and checks (all recomputed here):
- events: regenerated from seed 7102010 (28_full in REPO/blog/kolmo-audio-ctl2-v2/README.md) with
  WORK/regen.py; the render matches per_file[].sha in
  REPO/tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json.
- envelope: synth.envelope from REPO/blog/kolmo-audio-ctl2-v2/environment/synth/synth.py (imported by regen.py).
- the pair: true (D, S) = (1024, 32768) and (1792, 8192), taken from full mix 28;
  an offline replay of one unaided trial's code shows one unaided agent's solver
  committing (1792, 8192) on this file.
Writes figures/fig-envelopes.svg and figures/fig-envelopes.caption.md.
Run: cd WORK && python3 -I fig-envelopes.py
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import copy
import sys
sys.path[:0] = [WORK.rstrip("/")]
from figlib import *  # noqa
import numpy as np
import regen
import synth

SR = 22050
d = regen.load()
f = d["28_full.wav"]["f"]
assert d["28_full.wav"]["half"] == "separated"
bass_pid = 1
bass = [e for e in f["events"] if e[6] == bass_pid][0]
onset, L = bass[0], bass[1]
A, D1, S1, R = f["presets"][bass_pid][:4]
D2, S2 = 1792, 8192
assert (D1, S1) == (1024, 32768), (D1, S1)
assert (65536 - S1) * D2 == (65536 - S2) * D1          # same slope
nxt_ev = min((e for e in f["events"] if e[0] > onset), key=lambda e: e[0])
nxt = nxt_ev[0]
# part names: the grammar (kolmo_ctl2/grammar_sep.py) adds presets in the order lead, bass, kick, snare, hat, pad
PART = ["lead", "bass", "kick", "snare", "hi-hat", "pad"]
part = PART[nxt_ev[6]]
# cross-check from instrument and pitch: a sine (inst 3) at MIDI 33, 35 or 36 is the kick
assert part == "kick" and nxt_ev[2] == 3 and nxt_ev[3] in (33, 35, 36), nxt_ev
assert sum(1 for e in f["events"] if e[0] == nxt) == 1

# 1. envelopes with the synth's own code
N = 2400
e1 = synth.envelope(N, L, A, D1, S1, R)
e2 = synth.envelope(N, L, A, D2, S2, R)
same_env = int(np.nonzero(e1 != e2)[0][0])
# 2. the whole file rendered with each preset
g = copy.deepcopy(f)
g["presets"][bass_pid] = (A, D2, S2) + tuple(f["presets"][bass_pid][3:])
r1, r2 = synth.render(f)[:, 0], synth.render(g)[:, 0]
same_mix = int(np.nonzero(r1 != r2)[0][0]) - onset
assert same_env == same_mix
gap = nxt - onset
print(f"bass onset {onset}, A {A}; identical for {same_env} samples ({1000 * same_env / SR:.1f} ms); "
      f"next onset after {gap} samples ({1000 * gap / SR:.1f} ms), part {part} (event {nxt_ev}); short knee at {A + D1}, long knee at {A + D2}")
print(f"preset one (D,S)=({D1},{S1}); preset two (D,S)=({D2},{S2}); preset two in lists: D {D2 in (256,512,1024,2048,4096)}, S {S2 in (16384,24576,32768,49152,65536)}")

# ---- drawing --------------------------------------------------------------------------------------------------
X0, X1, YT, YB = 50, 560, 90, 300
x = lambda k: X0 + (X1 - X0) * k / N
y = lambda v: YB - (YB - YT) * v / 65536
s = Svg(720, 345)
# identical stretch
s.rect(x(0), YT - 76, x(same_env) - x(0), YB - YT + 76, fill=FAINT, rx=0)
s.text(x(0) + 10, YT - 56, "the two presets render", cls="label")
s.text(x(0) + 10, YT - 37, "identical samples here", cls="label")
# next note
s.line(x(gap), YT - 2, x(gap), YB, color=AMBER, width=2, dash="5,4")
s.text(x(gap), YT - 10, f"the next note starts: {part}", cls="label", anchor="middle", extra=f'style="fill:{AMBER}"')
# fork
s.line(x(same_env), YT - 76, x(same_env), YB, color=INK, width=1.2)
s.text(x(same_env) + 10, YT - 56, "the presets differ", cls="label")
s.text(x(same_env) + 10, YT - 37, "only from here", cls="label")
# curves: shared part thick, then two branches (solid and dashed)
k = np.arange(N)
s.polyline([(x(i), y(e1[i])) for i in range(0, same_env + 1)], color=INK, width=3)
s.polyline([(x(i), y(e1[i])) for i in range(same_env, N)], color=INK, width=3)
s.polyline([(x(i), y(e2[i])) for i in range(same_env, N)], color=MUTED, width=3, dash="7,6")
s.text(X1 + 10, y(S1) - 42, "preset one (true):", cls="label")
s.text(X1 + 10, y(S1) - 25, "shorter decay,", cls="note")
s.text(X1 + 10, y(S1) - 9, "higher sustain", cls="note")
s.text(X1 + 10, y(S2) - 28, "preset two:", cls="label", extra=f'style="fill:{MUTED}"')
s.text(X1 + 10, y(S2) - 11, "longer decay,", cls="note")
s.text(X1 + 10, y(S2) + 5, "lower sustain", cls="note")
# time axis: quantity over time, so a sparse axis in milliseconds
s.line(X0, YB, X1, YB, color=RULE)
for ms in (0, 50, 100):
    kk = ms * SR / 1000
    s.line(x(kk), YB, x(kk), YB + 6, color=MUTED)
    s.text(x(kk), YB + 24, "the bass note starts" if ms == 0 else f"{ms} ms", cls="note",
           anchor="start" if ms == 0 else "middle")
s.text(X0 - 10, y(65536) + 5, "loud", cls="note", anchor="end")
s.text(X0 - 10, YB, "silent", cls="note", anchor="end")
s.save(OUT + "figures/fig-envelopes.svg")

# ---- caption (every number computed above) ----------------------------------------------------------
cap = (f"The first bass note of a separated full mix under two presets with the same decay slope. "
       f"Preset one, the true preset, has a decay of {D1} samples and a sustain level of {S1} of 65536. Preset two has a decay of {D2} samples and a sustain level of {S2}. "
       f"Both presets render identical samples for the first {same_env} samples ({1000 * same_env / SR:.0f} ms) of the note. "
       f"The {part} starts {1000 * gap / SR:.0f} ms after the bass note, before the two presets diverge.")
open(OUT + "figures/fig-envelopes.caption.md", "w").write(cap + "\n")
print(cap)
