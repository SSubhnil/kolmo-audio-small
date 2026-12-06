"""fig-candidates: the reference solver on the first 0.75 s of one separated full mix. One lane per preset; each
line in a lane is one preset candidate that still renders the audio heard so far exactly. Under the lines, a grey
bar for each note of that part, so a reader can see that a set narrows to one candidate after a note has ended.

Sources (read only):
- REPO/blog-jobs/analysis/base-ref-2026-11-29/timed-v2/30.hyp.json: per preset, created.size,
  created.why (the note start s=...), changes[].T (solver position in samples when the set narrowed), changes[].size,
  changes[].why ("off note i L=..." = the narrowing that followed the end of event i), multi_spans[].narrowed_by.
- same folder, 30.json: the true parameters (events: onset, length, ..., preset index at [6]; presets: release at [3]).
Writes figures/fig-candidates.svg and figures/fig-candidates.caption.md.
Run: cd WORK && python3 -I fig-candidates.py
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import *
B = REPO + "blog-jobs/analysis/base-ref-2026-11-29/timed-v2/"
h = json.load(open(B + "30.hyp.json")); f = json.load(open(B + "30.json"))
names = {0: "lead", 1: "hi-hat", 2: "bass", 3: "kick", 4: "snare"}
SR = 22050
W = 16500                                     # window: first 16500 samples
X0, X1, top, LH = 96, 580, 30, 88
x = lambda t: X0 + (X1 - X0) * t / W
NOTE = "#aab3bf"                              # grey used for note bars (greys of the figlib family)


def onset_of(p):
    return int(re.search(r"s=(\d+)", p["created"]["why"]).group(1))


def word(n):
    return f"{n} candidate" + ("" if n == 1 else "s")


ORDER = ["lead", "bass", "kick", "snare", "hi-hat"]   # lane order of Figure 1
presets = sorted(h["presets"], key=lambda p: ORDER.index(names[p["preset"]]))
s = Svg(720, top + len(presets) * LH + 40)
s.text(X0 - 6, 18, "each teal line is one candidate preset that still fits the audio heard so far", "note")
s.text(X1 + 14, 18, "left at 0.75 s", "note")
facts = {}
for k, p in enumerate(presets):
    pid = p["preset"]; nm = names[pid]
    yc = top + k * LH + LH / 2                # lane centre
    yb = yc - 1                               # centre of the bundle of candidate lines
    s0 = onset_of(p)
    segs = [(s0, p["created"]["size"])] + [(c["T"], c["size"]) for c in p["changes"] if c["T"] < W]
    segs.append((W, segs[-1][1]))
    s.rect(X0 - 6, yc - LH / 2 + 4, X1 - X0 + 12, LH - 8, fill=FAINT, rx=3)
    s.text(X0 - 16, yc + 5, nm, "label", anchor="end")
    # notes of this part (true parameters), clipped to the window
    notes = [(e[0], e[0] + e[1]) for e in f["events"] if e[6] == pid and e[0] < W]
    for a, b in notes:
        s.rect(x(a), yc + 19, max(x(min(b, W)) - x(a), 1.5), 4, fill=NOTE, rx=1)
    # candidate lines, one per candidate, per stage
    for (t0, n), (t1, _) in zip(segs, segs[1:]):
        for j in range(n):
            yy = yb + (j - (n - 1) / 2) * 3.4
            s.line(x(t0), yy, x(t1), yy, color=TEAL, width=2)
    # vertical joins where the set narrows
    for (t0, n0), (t1, n1) in zip(segs[:-1], segs[1:-1]):
        s.line(x(t1), yb - (n0 - 1) / 2 * 3.4, x(t1), yb + (n0 - 1) / 2 * 3.4, color=TEAL, width=1.2)
    # counts: first stage written out in lanes where the set changes; later stages as a number; final count at right
    changes = len(segs) > 2
    if changes:
        first = segs[0][1]
        s.text(x(segs[0][0]), yb - (first - 1) / 2 * 3.4 - 6,
               word(first), "small", extra=f'style="fill:{INK}"')
        for (t, n) in segs[1:-2]:
            s.text(x(t) + 4, yb - (n - 1) / 2 * 3.4 - 6, str(n), "small", extra=f'style="fill:{INK}"')
    final = segs[-2][1]
    s.text(X1 + 14, yb + 4, word(final), "note", extra=f'style="fill:{INK}"')
    # what removed the last candidates: the end of a note of this part ("off note" in the solver's log)
    offs = [c for c in p["changes"] if c["T"] < W and c["why"].startswith("off note") and c["size"] == 1]
    note_end = None
    if offs:
        m = re.match(r"off note (\d+) L=(\d+)", offs[0]["why"])   # event index in the file, and its length
        ev = f["events"][int(m.group(1))]
        assert ev[6] == pid and ev[1] == int(m.group(2)), (nm, ev)
        note_end = ev[0] + ev[1]
        rel = f["presets"][pid][3]
        assert note_end + rel <= offs[0]["T"], (nm, note_end, rel, offs[0]["T"])   # narrowed after the release ended
        if k == 0:
            s.line(x(note_end), yc + 24, x(note_end), yc + 28, color=MUTED, width=1.2)
            s.text(x(note_end), yc + 38, f"the first {nm} note ends", "small", anchor="middle")
    other = sorted({e[0] for e in f["events"] if e[6] != pid and s0 < e[0] < (offs[0]["T"] if offs else W)})
    facts[nm] = dict(start=segs[0][1], stages=[n for _, n in segs[:-1]], final=final,
                     final_in_file=([c["size"] for c in p["changes"]] or [p["created"]["size"]])[-1],
                     narrowed_to_1_at=offs[0]["T"] if offs else None, note_end=note_end,
                     other_onsets_before_1=len(other), kept_to=p["multi_spans"][-1]["narrowed_by"] if p["multi_spans"] else None)
    print(nm, facts[nm])

ya = top + len(presets) * LH + 18
s.text(X0, ya, "start of the file", "note")
s.text(X1, ya, f"{W / SR:.2f} seconds", "note", anchor="end")
s.save(OUT + "figures/fig-candidates.svg")

# ---- caption (every number computed above) ---------------------------------------------------------------------------------------
lead, bass, kick = facts["lead"], facts["bass"], facts["kick"]
assert lead["start"] == bass["start"] and lead["final"] == bass["final"] == 1
assert kick["final"] == kick["final_in_file"] == 2 and kick["kept_to"] == "end of file"
assert lead["other_onsets_before_1"] > 0 and bass["other_onsets_before_1"] > 0
cap = (f"The reference solver on the first {W / SR:.2f} seconds of the full mix of Figure 1. "
       f"Each lane is one preset, and each teal line is one remaining candidate. "
       f"Grey bars are the notes of that part. "
       f"The lead and the bass start with {lead['start']} candidates each and reach 1 only after a note of that part has ended and its release has been heard. By then notes of other parts have started. "
       f"The kick keeps {kick['final']} candidates to the end of the file.")
open(OUT + "figures/fig-candidates.caption.md", "w").write(cap + "\n")
print(cap)
