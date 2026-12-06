"""fig-onsets: the first 1.5 seconds of a plain duet above the same span of a separated duet.

Data: note events regenerated from seeds (see regen.py in WORK, every file
checked against per_file[].sha and per_file[].notes of
REPO/tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json). Plain duet: 23_duet (seed 4101011).
Separated duet: 22_duet (seed 7102003). Both have 8 note events starting in the window.
Run: python3 -I fig-onsets.py
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import sys
from collections import Counter
sys.path[:0] = [WORK.rstrip("/")]
from figlib import *  # noqa
import regen

SR = 22050
SPAN = 1.5
PANELS = [("23_duet.wav", "plain: notes can start on the same sample"),
          ("22_duet.wav", "separated: every note starts alone")]
d = regen.load()
X0, X1 = 76, 680
GAP = 3                            # px left between consecutive notes of one part
ROWNAME = ("lead", "bass")
x = lambda smp: X0 + (X1 - X0) * smp / (SPAN * SR)
ROWY = (0, 30)                     # lead row, bass row offsets inside a panel
s = Svg(720, 330)
y0 = 30
stats = []
for name, label in PANELS:
    f = d[name]["f"]
    evs = [e for e in f["events"] if e[0] < SPAN * SR]
    starts = Counter(e[0] for e in evs)
    s.text(20, y0, label, cls="label")
    top = y0 + 22
    axis = top + 74
    s.line(X0, axis, X1, axis, color=RULE)
    for st, c in sorted(starts.items()):
        col, w = (AMBER, 2.2) if c > 1 else (MUTED, 1)
        s.line(x(st), top, x(st), axis, color=col, width=w)
        # filled dot = two notes start on this sample; hollow dot = one note (reads without colour)
        if c > 1:
            s.circle(x(st), axis, r=5, fill=AMBER)
        else:
            s.circle(x(st), axis, r=4, fill=BG, stroke=MUTED, sw=1.5)
    for pr in (0, 1):
        s.text(X0 - 10, top + 10 + ROWY[pr] + 9, ROWNAME[pr], cls="note", anchor="end")
    # words next to the dots: one filled and one hollow dot are named where they sit (first panel only)
    if name == PANELS[0][0]:
        srt = sorted(starts.items())
        hol = next(st for st, c in srt if c == 1)
        fil = next(st for st, c in srt if c > 1 and st > hol)
        s.text(x(hol), axis + 24, "one note starts", cls="note", anchor="middle")
        s.text(x(fil) - 6, axis + 24, "two notes start on one sample", cls="note", anchor="start",
               extra=f'style="fill:{AMBER}"')
        print("annotated onsets at seconds", hol / SR, fil / SR)
    joined = 0
    for (st, L, inst, midi, vel, pan, pr, det) in evs:
        yy = top + 10 + ROWY[pr]
        shared = starts[st] > 1
        right = x(min(st + L, SPAN * SR))
        nxt = [e[0] for e in f["events"] if e[6] == pr and e[0] > st]
        if nxt and st + L >= nxt[0] and nxt[0] < SPAN * SR:      # next note of this part begins where this one ends
            right = min(right, x(nxt[0]) - GAP)
            joined += 1
        s.rect(x(st), yy, max(3, right - x(st)), 9, fill=AMBER if shared else INK, rx=2)
    print(name, "notes whose end meets the next note's start (gap drawn):", joined)
    stats.append((name, len(evs), sum(1 for v in starts.values() if v > 1), sum(v for v in starts.values() if v > 1)))
    y0 = axis + (66 if name == PANELS[0][0] else 50)
s.text(X0, y0 - 20, "start of file", cls="note")
s.text(X1, y0 - 20, f"{SPAN:g} seconds", cls="note", anchor="end")
s.h = int(y0 - 6)
s.save(OUT + "figures/fig-onsets.svg")
for row in stats:
    print("%s: notes in window %d, same-sample onset samples %d, notes on them %d" % row)
for name, _ in PANELS:
    print(name, "whole file same-sample start+start pairs:", d[name]["rep"]["coincidence"]["by_type"].get("start+start", 0),
          "shared samples (any boundary):", d[name]["rep"]["coincidence"]["shared_samples"])
