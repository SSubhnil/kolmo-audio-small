"""fig-models : six other models and Claude Sonnet 5.5 on the same task, unaided and with each
file's presets handed over. One row per model, one column per file kind. In each cell the upper track is the unaided
arm and the lower track the presets arm; the teal fill is exact / total, and the count is printed beside a track
whenever it is above zero (an empty track is zero, which needs no count).

Sources (read only, REPO/blog-jobs/analysis/):
- presets-side-2026-11-26.json models[]: model, n_valid, baseline_trials, counts[kind].baseline = [exact, total]
  (unaided), counts[kind].presets = [exact, total] (with presets), counts[kind].per_trial (presets arm, per trial);
  kinds plain/solo, plain/duet, separated/duet, plain/full, separated/full.
- Claude Sonnet 5.5, unaided (6 trials), as in fig-unaided.py: c-2026-11-29/duet-tests.json primary.per_trial
  (duets exact from parameters) and raw.per_trial; c-2026-11-29/stopping.json trials[].files_exact_verifier
  (solos = files exact - raw duets - full mixes); c-2026-11-29/trial-level.json item11[] plain_full, separated_full.
- Claude Sonnet 5.5, presets arm (3 trials): arms-2026-11-14/primary.json arms.presets.from_parameters_by_half_kind,
  cross-checked against c-2026-11-29/trial-level.json item11[arm == presets].exact_fulls (split by half with the
  armgrid half lists) and against primary.json trials[*presets*].reward.
- the seventh model (caption only): free-models-2026-11-14.json models[] for dots-studio/dots-3-note-preview:free
  (unaided counts, n_valid); it has no entry in presets-side-2026-11-26.json.
Writes figures/fig-models.svg and figures/fig-models.caption.md.
Run: cd WORK && python3 -I fig-models.py
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import *
from armgrid import SEPARATED_FULL, PLAIN_FULL
R = REPO + "blog-jobs/analysis/"
KINDS = ["plain/solo", "plain/duet", "separated/duet", "plain/full", "separated/full"]
HEADS = [("solos", ""), ("plain", "duets"), ("separated", "duets"), ("plain", "full mixes"), ("separated", "full mixes")]

# ---- Claude Sonnet 5.5 ---------------------------------------------------------------------------------------------
C = R + "c-2026-11-29/"
dt = json.load(open(C + "duet-tests.json"))
pt = {t["trial"]: t for t in dt["primary"]["per_trial"]}
raw = {t["trial"]: t["separated"] + t["plain"] for t in dt["raw"]["per_trial"]}
stop = {t["trial"]: t for t in json.load(open(C + "stopping.json"))["trials"] if t["arm"] == "unaided"}
item11 = json.load(open(C + "trial-level.json"))["item11"]
un = [r for r in item11 if r["arm"] == "unaided"]
assert set(pt) == set(stop) == {r["trial"] for r in un}
n_un = len(un)
fulls = {r["trial"]: len(r["exact_fulls"]) for r in un}
son_base = {
    "plain/solo": [sum(stop[t]["files_exact_verifier"] - raw[t] - fulls[t] for t in pt), 5 * n_un],
    "plain/duet": [sum(pt[t]["plain"] for t in pt), 10 * n_un],
    "separated/duet": [sum(pt[t]["separated"] for t in pt), 10 * n_un],
    "plain/full": [sum(r["plain_full"][0] for r in un), sum(r["plain_full"][1] for r in un)],
    "separated/full": [sum(r["separated_full"][0] for r in un), sum(r["separated_full"][1] for r in un)],
}
P = json.load(open(R + "arms-2026-11-14/primary.json"))
fp = P["arms"]["presets"]["from_parameters_by_half_kind"]
son_pre = {k: [fp[k.split("/")[0]][k.split("/")[1]]["exact"], fp[k.split("/")[0]][k.split("/")[1]]["total"]] for k in KINDS}
pre_trials = [r for r in item11 if r["arm"] == "presets"]
n_pre = len(pre_trials)
assert son_pre["separated/full"][0] == sum(len(set(r["exact_fulls"]) & set(SEPARATED_FULL)) for r in pre_trials)
assert son_pre["plain/full"][0] == sum(len(set(r["exact_fulls"]) & set(PLAIN_FULL)) for r in pre_trials)
assert n_pre == sum(1 for k in P["trials"] if "-presets__" in k)
son_pass = sum(v["reward"] for k, v in P["trials"].items() if "-presets__" in k)

# ---- the six other models --------------------------------------------------------------------------------------------
NAMES = {"z-ai/glm-5.3-flash": ("GLM-5.3-Flash", ""),
         "meta/muse-spark-1.3-contributor": ("Muse Spark 1.3", ""),
         "deepseek/deepseek-v4.1-flash": ("DeepSeek V4.1 Flash", ""),
         "nvidia/nemotron-3-ultra-550b-a55b:free": ("Nemotron 3 Ultra", "free tier"),
         "nvidia/nemotron-3.5-lightning:free": ("Nemotron 3.5 Lightning", "free tier"),
         "cohere/north-mini-code:free": ("North Mini Code", "free tier")}
ORDER = list(NAMES)                                    # row order of the models table
side = {m["model"]: m for m in json.load(open(R + "presets-side-2026-11-26.json"))["models"]}
assert set(side) == set(NAMES)
rows = [("Claude Sonnet 5.5", "for reference", son_base, son_pre, n_un, n_pre)]
others_pass = 0
for mid in ORDER:
    m = side[mid]
    assert len(m["baseline_trials"]) == m["n_valid"] == 3
    base = {k: m["counts"][k]["baseline"] for k in KINDS}
    pre = {k: m["counts"][k]["presets"] for k in KINDS}
    # a trial passes only with all 39 files exact; count presets trials that reach 39 (unaided: no duet exact at all)
    per = [sum(m["counts"][k]["per_trial"][i] for k in KINDS) for i in range(m["n_valid"])]
    others_pass += sum(1 for v in per if v == 39)
    assert base["plain/duet"][0] == base["separated/duet"][0] == 0
    rows.append((NAMES[mid][0], NAMES[mid][1], base, pre, len(m["baseline_trials"]), m["n_valid"]))
fm = {m["model"]: m for m in json.load(open(R + "free-models-2026-11-14.json"))["models"]}
dots = fm["dots-studio/dots-3-note-preview:free"]
dots_exact = sum(dots["counts"][k]["from_parameters"] for k in KINDS)
assert "dots-studio/dots-3-note-preview:free" not in side

for name, sub, b, p, nb, np_ in rows:
    print(f"{name:24s}", " | ".join(f"{b[k][0]}/{b[k][1]} -> {p[k][0]}/{p[k][1]}" for k in KINDS), f"(trials {nb}, {np_})")

# ---- drawing ---------------------------------------------------------------------------------------------------------
X0, CW = 226, 98                                      # first column, column pitch
TW, TH, TG = 50, 9, 5                                 # track width, track height, gap between the two tracks
top, RH, SEP = 62, 48, 16                             # first row top, row pitch, extra gap after the Sonnet row
s = Svg(720, 10)
for j, (l1, l2) in enumerate(HEADS):
    hx = X0 + j * CW
    if l2:
        s.text(hx, top - 30, l1, "label"); s.text(hx, top - 13, l2, "label")
    else:
        s.text(hx, top - 13, l1, "label")
y = top
for r, (name, sub, b, p, nb, np_) in enumerate(rows):
    ty = y + 6                                         # top of the upper track
    s.text(8, ty + (6 if sub else 13), name, "label", extra='style="font-size:14px"')
    if sub:
        s.text(8, ty + 22, sub, "small")
    for j, k in enumerate(KINDS):
        cx = X0 + j * CW
        for t, (ex, tot) in enumerate((b[k], p[k])):
            yy = ty + t * (TH + TG)
            s.rect(cx, yy, TW, TH, fill=BG, stroke=RULE, sw=1.2, rx=2)
            if ex:
                s.rect(cx, yy, TW * ex / tot, TH, fill=TEAL, rx=2)
                s.text(cx + TW + 5, yy + TH, f"{ex}/{tot}", "small", extra=f'style="fill:{INK};font-size:12px"')
    if r == 0:
        s.text(X0 - 10, ty + TH, "unaided", "note", anchor="end")
        s.text(X0 - 10, ty + TH + TG + TH + 1, "with presets", "note", anchor="end")
    y += RH + (SEP if r == 0 else 0)
    if r == 0:
        s.line(8, y - SEP / 2 - 4, X0 + 4 * CW + TW + 40, y - SEP / 2 - 4, color=RULE, width=1)
s.h = int(y - 4)
s.save(OUT + "figures/fig-models.svg")

# ---- caption (every number computed above) -------------------------------------------------------------------------------------------------
glm = rows[1]
assert all(rw[3]["plain/full"][0] == 0 for rw in rows[1:]) and sum(1 for rw in rows[1:] if rw[3]["separated/full"][0]) == 1
assert others_pass == 0 and dots_exact == 0 and dots["n_valid"] == 3
assert all(rw[4] == 3 and rw[5] == 3 for rw in rows[1:]) and n_un == 6 and n_pre == 3
cap = (f"Exact files from recovered parameters for six other models in the unaided arm (upper track) and the presets arm "
       f"(lower track), with Claude Sonnet 5.5 as the reference row. "
       f"The teal fill is the share of files exact, and the count is printed wherever it is above zero. "
       f"Every row has {rows[1][4]} valid trials per arm except the unaided Claude Sonnet 5.5 arm, which has {n_un}; "
       f"trials lost to provider or infrastructure errors are not counted. "
       f"No trial in the six other rows passed. "
       f"A seventh model, Dots-3 Note Preview, made no file exact in {dots['n_valid']} unaided trials and has no valid presets trial.")
open(OUT + "figures/fig-models.caption.md", "w").write(cap + "\n")
print(cap)
