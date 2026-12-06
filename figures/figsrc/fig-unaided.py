"""fig-unaided: the 6 unaided trials, one row per trial. For solos and for plain and separated duets a row holds one
square per file of that kind; filled squares are files the trial made exact from recovered parameters. Squares are
counts, filled from the left: position inside a group says nothing about which file. Full mixes (none exact) are
checked and printed but not drawn; Figure 4 shows them. Drawn with the shared grid helpers of figlib.py.

Sources (REPO/blog-jobs/analysis/c-2026-11-29/):
  duet-tests.json primary.per_trial  duets exact from recovered parameters (one stored-audio duet excluded);
                  raw.per_trial      duets exact including stored audio (used only to derive solos);
                  primary.stratified_exact_one_sided_p, primary.file_unit_permutation.p  (p-values, printed only);
  trial-level.json item11 plain_full / separated_full [exact, of]  full mixes exact;
                  item12 per_trial_by_arm.unaided   cross-check of duet counts;
  stopping.json   trials[].files_exact_verifier     all files exact; solos = that - raw duets - full mixes.
Files per kind: REPO/tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json per_file[].kind/half.
The sign-test p-value over trials is recomputed here.
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, sys
from collections import Counter
from math import comb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import *
R = REPO + "blog-jobs/analysis/c-2026-11-29/"
rep = json.load(open(REPO + "tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json"))
nk = Counter((x["kind"], x["half"]) for x in rep["per_file"])
dt = json.load(open(R + "duet-tests.json"))
pt = {t["trial"]: t for t in dt["primary"]["per_trial"]}
raw = {t["trial"]: t["separated"] + t["plain"] for t in dt["raw"]["per_trial"]}
stop = {t["trial"]: t for t in json.load(open(R + "stopping.json"))["trials"] if t["arm"] == "unaided"}
tl = json.load(open(R + "trial-level.json"))
i11 = {r["trial"]: r for r in tl["item11"] if r["arm"] == "unaided"}
for r in tl["item12"]["per_trial_by_arm"]["unaided"]:      # cross-check duet counts between the two sources
    assert (r["plain_duet"][0], r["separated_duet"][0]) == (pt[r["trial"]]["plain"], pt[r["trial"]]["separated"])
assert set(pt) == set(stop) == set(i11) and len(pt) == 6
for t in i11.values():
    assert t["plain_full"][1] == nk["full", "plain"] and t["separated_full"][1] == nk["full", "separated"]
    assert len(t["exact_fulls"]) == t["plain_full"][0] + t["separated_full"][0]
fp = {t: i11[t]["plain_full"][0] for t in pt}
fs = {t: i11[t]["separated_full"][0] for t in pt}
solos = {t: stop[t]["files_exact_verifier"] - raw[t] - fp[t] - fs[t] for t in pt}
order = sorted(pt, key=lambda t: (-(pt[t]["separated"] - pt[t]["plain"]), -pt[t]["separated"]))
NT = len(order)
# (top heading, sub heading, files per trial, counts per trial)
groups = [("solos", "", nk["solo", "plain"], solos),
          ("duets", "plain", nk["duet", "plain"], {t: pt[t]["plain"] for t in pt}),
          ("", "separated", nk["duet", "separated"], {t: pt[t]["separated"] for t in pt}),
          ("full mixes", "plain", nk["full", "plain"], fp),
          ("", "separated", nk["full", "separated"], fs)]
for g in groups:
    print("%-10s %-9s per trial (row order) %s  total %d of %d" % (g[0], g[1], [g[3][t] for t in order], sum(g[3].values()), g[2] * NT))
signs = [(pt[t]["separated"] > pt[t]["plain"]) - (pt[t]["separated"] < pt[t]["plain"]) for t in order]
n = signs.count(1) + signs.count(-1)
print("duets: separated higher in", signs.count(1), "trials, equal", signs.count(0), "lower", signs.count(-1))
print("one-sided p: stratified (duets inside each trial, independent) %.2g; file as unit %.2g; trial as unit (sign test) %.2g"
      % (dt["primary"]["stratified_exact_one_sided_p"], dt["primary"]["file_unit_permutation"]["p"],
         sum(comb(n, k) for k in range(signs.count(1), n + 1)) / 2 ** n))
print("stored-audio duets excluded:", {t: (r - pt[t]["separated"] - pt[t]["plain"]) for t, r in raw.items() if r != pt[t]["separated"] + pt[t]["plain"]})
print("trials passing:", sum(1 for t in pt if stop[t]["files_exact_verifier"] == len(rep["per_file"])), "of", NT)

# Drawing: shared outcome grid of figlib (B-gridstyle.md). Solos and duets only; the full mixes (0 of 84) are shown in
# Figure 4's unaided rows and are only printed above as a check.
draw = groups[:3]
heads = ["solos", "duets, plain", "duets, separated"]
xs, spans = grid_cols([g[2] for g in draw])
s = Svg(720, 10)
y = 20
for (head, sub, nn, c), span, h in zip(draw, spans, heads):
    grid_group_head(s, span, y, h)
    s.text(span[0], y + 30, f"{sum(c.values())} of {nn * NT} exact", "gnote")
y = y + 44                                   # no block label: the caption says "Each row is one trial"
for t in order:
    filled = []
    for (head, sub, nn, c) in draw:
        filled += [k < c[t] for k in range(nn)]
    y = grid_row(s, xs, y, filled)
s.text(GRID_LEFT, y + 14, "one row per trial; filled: a file made exact from recovered parameters, counted from the left", "gnote")
s.h = int(y + 26)
s.save(OUT + "figures/fig-unaided.svg")
