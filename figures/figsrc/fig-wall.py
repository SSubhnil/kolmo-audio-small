"""fig-wall (file name kept; the word is not shown to readers): one unaided agent's own code (trial dpGjgjK, rebuilt from
its log), replayed offline on the 14 full mixes, as written and with each file's true presets handed in. Each lane is
the first half second of one full mix; the amber tick is the first sample where the code's rendering differs from the
audio; the teal extension runs to the first wrong sample with the true presets (an arrow to "exact" if none).

Sources:
  WORK/replay-table.md (file, opening notes, base, presets); parsed here.
  Halves: per_file[].half of REPO/tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json (checked against
  armgrid.SEPARATED_FULL / PLAIN_FULL).
  File lengths and the notes at each file's first onset: true parameters regenerated from seeds by regen.load()
  (every file checked against the report's note count and SHA-256); the note counts are checked against the table.
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import *
from armgrid import SEPARATED_FULL, PLAIN_FULL
import regen
SR = 22050
md = open(WORK + "replay-table.md").read()
sec = md[md.index("## 4."):md.index("## 5.")]
rows = {}
for m in re.finditer(r"^\| (\d\d) \| (\d) \| ([^|]+) \| ([^|]+) \|", sec, re.M):
    def val(c):
        c = c.strip()
        return None if "exact" in c else int(c.split(";")[0])
    rows[m.group(1)] = (int(m.group(2)), val(m.group(3)), val(m.group(4)))
assert len(rows) == 14, rows
rep = json.load(open(regen.REPORT))["per_file"]
half = {r["name"][:2]: r["half"] for r in rep if r["kind"] == "full"}
assert sorted(k for k, v in half.items() if v == "separated") == sorted(SEPARATED_FULL)
assert sorted(k for k, v in half.items() if v == "plain") == sorted(PLAIN_FULL)
d = regen.load()
lens, first_notes = {}, {}
for fno in rows:
    f = d[f"{fno}_full.wav"]["f"]
    lens[fno] = f["length"] / SR
    t0 = min(e[0] for e in f["events"])
    first_notes[fno] = sum(1 for e in f["events"] if e[0] == t0)
    assert first_notes[fno] == rows[fno][0], (fno, first_notes[fno], rows[fno][0])
    assert half[fno] == "separated" or t0 == 0       # every plain full mix has its first onset on sample 0
    print(fno, half[fno], "first onset at sample", t0, "notes there", first_notes[fno])
print("file seconds %.2f to %.2f" % (min(lens.values()), max(lens.values())))
print("notes at first onset:", {g: [first_notes[f] for f in fl] for g, fl in (("separated", SEPARATED_FULL), ("plain", PLAIN_FULL))})
W = 11025  # 0.5 s
assert all(v[1] < W and (v[2] is None or v[2] < W) for v in rows.values())   # every mark falls inside the window

X0, X1, RP, LANE = 140, 596, 21, 10
x = lambda t: X0 + (X1 - X0) * min(t, W) / W
s = Svg(720, 10)
HB = f'style="fill:{INK};font-size:13px;font-weight:600"'
s.text(X0, 20, "each lane is the first half second of one full mix", "note", extra=f'style="fill:{INK}"')
top = 72
# words next to the marks of the first lane
fno0 = SEPARATED_FULL[0]
xb = x(rows[fno0][1])
s.line(xb, top - 26, xb, top - 4, color=AMBER, width=1)
s.text(xb + 5, top - 22, "first wrong sample, the agent's code as written", "small", extra=f'style="fill:{AMBER};font-weight:600"')
s.text(X1, top - 7, "the same code given the file's true presets", "small", anchor="end", extra=f'style="fill:{TEAL};font-weight:600"')
s.text(X0 - 14, top - 22, "notes starting at", "small", anchor="end")
s.text(X0 - 14, top - 7, "the first onset", "small", anchor="end")
s.text(X1 + 14, top - 22, "with presets", "small")
y = top
outcome = {}
for g, files in (("separated", SEPARATED_FULL), ("plain", PLAIN_FULL)):
    y0 = y
    for fno in files:
        on, base, pre = rows[fno]
        s.rect(X0, y, X1 - X0, LANE, fill=FAINT, rx=2)
        if pre is None:
            s.rect(x(base), y + 2.5, X1 - x(base), 5, fill=TEAL, rx=0)
            s.line(X1 + 6, y + 5, X1, y, TEAL, 2); s.line(X1 + 6, y + 5, X1, y + 10, TEAL, 2)
            s.text(X1 + 14, y + 10, "exact", "small", extra=f'style="fill:{TEAL};font-weight:700"')
            outcome[fno] = "exact"
        elif pre != base:
            s.rect(x(base), y + 2.5, x(pre) - x(base), 5, fill=TEAL)
            s.line(x(pre), y - 3, x(pre), y + 13, color=TEAL, width=3)
            s.text(X1 + 14, y + 10, "further", "small", extra=f'style="fill:{TEAL};font-weight:700"')
            outcome[fno] = "further"
        else:
            s.text(X1 + 14, y + 10, "unchanged", "small")
            outcome[fno] = "unchanged"
        s.line(x(base), y - 3, x(base), y + 13, color=AMBER, width=3)
        s.text(X0 - 14, y + 10, str(first_notes[fno]), "note", anchor="end", extra=f'style="fill:{INK}"')
        y += RP
    s.text(20, (y0 + y - RP) / 2 + 10, g, "label")
    y += 16
yb = y - 16
s.text(X0, yb + 6, "start of file", "note"); s.text(X1, yb + 6, "0.5 seconds", "note", anchor="end")
s.h = int(yb + 18)
b = list(rows.values())
print("base exact:", sum(1 for v in b if v[1] is None), "| base at sample 1:", sum(1 for v in b if v[1] == 1),
      "(plain %d, separated %d)" % (sum(1 for f in PLAIN_FULL if rows[f][1] == 1), sum(1 for f in SEPARATED_FULL if rows[f][1] == 1)),
      "| outcomes with presets:", {k: [f for f in outcome if outcome[f] == k] for k in ("exact", "further", "unchanged")},
      "| latest base %.3f s, latest presets %.3f s" % (max(v[1] for v in b) / SR, max(v[2] or 0 for v in b) / SR))
s.save(OUT + "figures/fig-wall.svg")
