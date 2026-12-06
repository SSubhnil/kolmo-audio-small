"""fig-task: one full mix as the agent's problem, drawn as a flow. Top block: the hidden parameters, one preset
envelope and one lane of notes per instrument (each lane is that part rendered alone from the file's true parameters).
Middle: the synthesiser, whose source the agent receives. Bottom: the sum of the parts, the audio the agent receives.

Sources: true parameters of one separated full mix (blog-jobs/analysis/base-ref-2026-11-29/timed-v2/30.json, byte-exact
per check_exact.txt); synthesiser blog/kolmo-audio-ctl2-v2/environment/synth/synth.py.
Every number drawn or printed is computed below from these two sources.
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO + "blog/kolmo-audio-ctl2-v2/environment/synth")
from figlib import *
import synth

SRC = REPO + "blog-jobs/analysis/base-ref-2026-11-29/timed-v2/30.json"
f = json.load(open(SRC))
SR = 22050
N = 33075  # 1.5 s
names = {0: "lead", 2: "bass", 3: "kick", 4: "snare", 1: "hi-hat"}
order = [0, 2, 3, 4, 1]
def part(idx):
    g = dict(f); g["events"] = [e for e in f["events"] if e[6] == idx and e[0] < N]; g["length"] = N
    return synth.render(g)[:, 0].astype(np.int64)
parts = {i: part(i) for i in order}
g = dict(f); g["length"] = N; g["events"] = [e for e in f["events"] if e[0] < N]
mix = synth.render(g)[:, 0].astype(np.int64)
assert np.array_equal(np.clip(sum(parts.values()), -32768, 32767), mix)
n_presets, n_notes = len(f["presets"]), len(f["events"])
win = {names[i]: sum(1 for e in f["events"] if e[6] == i and e[0] < N) for i in order}
assert set(e[6] for e in f["events"]) == set(order) and n_presets == len(order)
print("notes in window", win, "total in window", sum(win.values()), "| notes in file", n_notes, "| presets", n_presets,
      "| window seconds", N / SR, "| file seconds %.2f" % (f["length"] / SR))

X0, X1 = 150, 700
def wave(s, y, h, x, color, scale):
    W = int(X1 - X0); top, bot = [], []
    for px in range(W):
        a, b = px * N // W, max((px + 1) * N // W, px * N // W + 1)
        seg = x[a:b]
        top.append((X0 + px, y - seg.max() / scale * h / 2)); bot.append((X0 + px, y - seg.min() / scale * h / 2))
    d = "M" + " L".join(f"{p:.1f},{q:.1f}" for p, q in top + bot[::-1]) + "Z"
    s.add(f'<path d="{d}" fill="{color}" stroke="{color}" stroke-width="0.6"/>')

LH, top = 50, 74
s = Svg(720, 10)
# block 1: hidden parameters
s.text(22, 22, f"hidden from the agent: {n_presets} presets and {n_notes} notes", "label", extra=f'style="fill:{AMBER}"')
HB = f'style="fill:{INK};font-size:13px;font-weight:600"'
s.text(22, top - 28, "presets", "small", extra=HB)
s.text(22, top - 12, "loudness of a note", "small")
s.text(X0, top - 28, "notes", "small", extra=HB)
s.text(X0, top - 12, "one lane per part, played alone; each shape is one note", "small")
scale = 24000
for k, i in enumerate(order):
    y = top + k * LH + LH / 2
    s.rect(X0, y - LH / 2 + 3, X1 - X0, LH - 6, fill=FAINT, rx=3)
    wave(s, y, LH - 10, parts[i], MUTED, scale)
    s.text(X0 - 12, y + 5, names[i], "label", anchor="end")
    A, D, S, R = f["presets"][i][:4]
    # envelope glyph of the preset: attack, decay, sustain (drawn held for a fixed span), release
    gx, gy, gw, gh = 22, y + 12, 62, 24
    tot = A + D + 1500 + R
    s.line(gx, gy, gx + gw, gy, color=RULE, width=1)
    pts = [(gx, gy), (gx + gw * A / tot, gy - gh), (gx + gw * (A + D) / tot, gy - gh * S / 65536),
           (gx + gw * (A + D + 1500) / tot, gy - gh * S / 65536), (gx + gw, gy)]
    s.polyline(pts, color=AMBER, width=1.8)
yb = top + 5 * LH
# block 2: the synthesiser, a known step in the flow
sy = yb + 26
s.arrow((X0 + X1) / 2, yb + 2, (X0 + X1) / 2, sy - 3, color=MUTED)
s.rect(X0, sy, X1 - X0, 32, fill=BG, stroke=INK, sw=1.5, rx=3)
s.text((X0 + X1) / 2, sy + 21, "renders every note with its part's preset and adds the parts", "note", anchor="middle",
       extra=f'style="fill:{INK}"')
s.text(X0 - 12, sy + 14, "synthesiser", "label", anchor="end")
s.text(X0 - 12, sy + 30, "source given", "note", anchor="end")
# block 3: the audio the agent receives
ay = sy + 32 + 24
s.arrow((X0 + X1) / 2, sy + 34, (X0 + X1) / 2, ay - 3, color=MUTED)
s.rect(X0, ay, X1 - X0, 72, fill=BG, stroke=INK, sw=2, rx=3)
wave(s, ay + 36, 62, mix, INK, 32768)
s.text(X0 - 12, ay + 32, "the audio", "label", anchor="end")
s.text(X0 - 12, ay + 48, "given", "note", anchor="end")
s.text(X0, ay + 92, "start of file", "note"); s.text(X1, ay + 92, f"{N / SR:g} seconds", "note", anchor="end")
s.text(22, ay + 120, "the task: recover the presets and the notes that render this audio byte for byte", "label")
s.h = int(ay + 134)
s.save(OUT + "figures/fig-task.svg")
