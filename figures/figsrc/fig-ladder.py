"""fig-ladder: every Sonnet 5.5 trial of the six arms; one row per trial, one column per full mix (7 plain, 7 separated;
shared grid style of figlib); filled = that trial made that full mix exact. Each arm is labelled above its rows with
what it adds to the unaided task and the explanation it tests. Arms ordered by how much is handed to the agent, as the post
introduces them. "passes" marks a trial with reward 1 (all 39 files exact and the archive under T).

Sources (read only, REPO/blog-jobs/analysis/):
- c-2026-11-29/trial-level.json item11[]: arm, trial, exact_fulls (unaided, hint, value_lists, clean_notes, presets)
- told-2026-11-29.json trials[]: trial, exact_fulls.intro + exact_fulls.outro, reward (told arm)
- arms-2026-11-14/primary.json trials[*].reward (hint and presets trials)
- c1c2-2026-11-29.json trials[]: trial, reward, exact_fulls (value-list arm = C1, not-told arm = C2; cross-check)
- c-2026-11-29/stopping.json trials[].files_exact_verifier (unaided: no trial has 39 exact files, so none passes)
Instruction differences behind the grey sub-labels: REPO/blog/kolmo-audio-ctl2-v2-{hint,vocab,presets,c2a,c2a-told}/
instruction.md against REPO/blog/kolmo-audio-ctl2-v2/instruction.md.
Writes figures/fig-ladder.svg and figures/fig-ladder.caption.md.
Run: cd WORK && python3 -I fig-ladder.py
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import *
from armgrid import SEPARATED_FULL, PLAIN_FULL
R = REPO + "blog-jobs/analysis/"
by = {}
for r in json.load(open(R + "c-2026-11-29/trial-level.json"))["item11"]:
    by.setdefault(r["arm"], []).append((r["trial"], set(r["exact_fulls"])))
TOLD = json.load(open(R + "told-2026-11-29.json"))["trials"]
told = [(t["trial"], set(x.split("_")[0] for x in t["exact_fulls"]["intro"] + t["exact_fulls"]["outro"])) for t in TOLD]
# rewards
reward = {t["trial"]: t["reward"] for t in TOLD}
reward.update({k.split("__")[1]: v["reward"] for k, v in json.load(open(R + "arms-2026-11-14/primary.json"))["trials"].items()})
C12 = json.load(open(R + "c1c2-2026-11-29.json"))["trials"]
reward.update({t["trial"]: t["reward"] for t in C12})
for t in json.load(open(R + "c-2026-11-29/stopping.json"))["trials"]:
    if t["arm"] == "unaided":
        assert t["files_exact_verifier"] < 39
        reward[t["trial"]] = 0
# cross-check: c1c2 exact_fulls agree with item11 for the value-list and not-told arms
i11 = {tid: ex for a in ("value_lists", "clean_notes") for tid, ex in by[a]}
for t in C12:
    assert set(x.split("_")[0] for x in (t["exact_fulls"] if isinstance(t["exact_fulls"], list)
               else t["exact_fulls"]["intro"] + t["exact_fulls"]["outro"])) == i11[t["trial"]], t["trial"]

arms = [("unaided arm", "audio, synthesiser and instruction only; the baseline", by["unaided"]),
        ("hint arm", "adds one paragraph on how to search; tests the search method", by["hint"]),
        ("value-list arm", "adds the values each preset field can take; tests the values the search tries", by["value_lists"]),
        ("clean notes, not told", "adds one note per preset, played alone; tests unprompted use of the notes", by["clean_notes"]),
        ("clean notes, told", "adds one sentence naming the clean notes; tests use of the notes once named", told),
        ("presets arm", "adds each file's presets, notes hidden; tests preset recovery as the failing step", by["presets"])]
cols = PLAIN_FULL + SEPARATED_FULL
# Shared grid style (figlib, "Shared outcome grid"): labels stacked above each arm's rows, squares across the width.
xs, spans = grid_cols([7, 7])
gx1 = spans[-1][1]
s = Svg(720, 10)
top = 28
for name, span in (("plain full mixes", spans[0]), ("separated full mixes", spans[1])):
    grid_group_head(s, span, top, name)
y = top + 26
first_pass = True
counts = []
for name, sub, trials in arms:
    trials = sorted(trials, key=lambda t: len(t[1]))
    y = grid_block_label(s, y, name, sub)
    for tid, ex in trials:
        assert ex <= set(cols)
        passes = reward[tid] == 1
        assert passes == (len(ex) == 14), tid
        if passes:
            grid_mark(s, gx1 + 12, y, "passes" + (": all 39 files exact" if first_pass else ""))
            first_pass = False
        y = grid_row(s, xs, y, [c in ex for c in cols])
    nsep = sum(len(e & set(SEPARATED_FULL)) for _, e in trials)
    counts.append(dict(arm=name, trials=len(trials), per_trial=[len(e) for _, e in trials],
                       exact=sum(len(e) for _, e in trials), total=14 * len(trials), separated=nsep,
                       passes=sum(reward[t] for t, _ in trials),
                       files=sorted(set().union(*[e for _, e in trials]))))
    print(counts[-1])
    y += GRID_BLOCK_GAP
s.text(GRID_LEFT, y + 6, "one row per trial, one column per full mix; filled = the trial made that full mix exact", "gnote")
s.h = int(y + 20)
s.save(OUT + "figures/fig-ladder.svg")

# ---- caption (every number computed above) ---------------------------------------------------------------------------------------
c = {d["arm"]: d for d in counts}
u, hn, v, nt, td, pr = (c[a[0]] for a in arms)
assert len(v["files"]) == 1 and v["files"][0] in SEPARATED_FULL and v["per_trial"].count(1) == v["exact"]
cap = (f"Full mixes made exact in every Claude Sonnet 5.5 trial of the six arms. Each row is one trial, each column is one full mix, "
       f"and a filled square is a full mix the trial made exact. "
       f"Unaided: {u['exact']} of {u['total']}. Hint: {hn['exact']} of {hn['total']}. "
       f"Value lists: {v['exact']} of {v['total']}, the same separated full mix in {v['exact']} trials. "
       f"Clean notes, not told: {nt['exact']} of {nt['total']}, {max(nt['per_trial'])} of them in one trial. "
       f"Clean notes, told: {td['exact']} of {td['total']}, from {sum(1 for n in td['per_trial'] if n)} trials. "
       f"Presets: {pr['exact']} of {pr['total']}.")
open(OUT + "figures/fig-ladder.caption.md", "w").write(cap + "\n")
print(cap)
