"""fig-anatomy: how each Sonnet 5.5 trial spent its 175-minute time budget. One bar per trial, grouped by arm.
Dark = model calls and commands, light = asleep (`sleep N` in the agent's own command, capped at the step's
duration), hollow = budget left when the agent submitted. An amber tick marks each step that ran check.py; the label at
the right is the last result check.py printed (files exact out of 39), or "passes" for a trial with all 39 exact.

Drawing rule for the light stretches (stated in the caption): sleep stretches whose gaps are shorter than MERGE minutes
are drawn as one group. A group's light stretch has the summed sleep of the group and starts where the group's first
sleep starts; the group's working time follows it in dark. Every trial's total sleep and total time are unchanged, and
every light pixel lies inside the time span of its group. This only reduces fine striping.

Sources (read only):
- WORK/traj-compact.json (extracted from each trial's agent/trajectory.json: step timestamps t,
  `sleep N` in the command, `files exact: N/39` in the output as check)
- WORK/check-runs.json (steps whose command runs check.py)
- REPO/blog-jobs/analysis/c-2026-11-29/trial-level.json item11 and told-2026-11-29.json (full mixes exact per trial,
  used only for the row order, which follows Figure 4)
- REPO/blog-jobs/analysis/c-2026-11-29/stopping.json (cross-check of steps from the last check to
  submission for the 17 failing trials it covers)
- "submitted the starting archive unmodified" (caption, trial R77fKNy, the one trial with no check.py run): not
  recomputed here; source told-2026-11-29.json and
  REPO/blog-jobs/analysis/told-2026-11-29.json (R77fKNy: files_exact 0, dist_bytes 255).
Arms and trial ids as in fig-ladder (c-2026-11-29/trial-level.json item11 and told-2026-11-29.json).
Writes figures/fig-anatomy.svg and figures/fig-anatomy.caption.md.
Run: cd WORK && python3 -I fig-anatomy.py
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import json, os, sys, statistics as S, datetime as dtm
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import *
T = json.load(open(WORK + "traj-compact.json"))
# steps that ran check.py (command invokes python on check.py), extracted from the raw trajectories
RUNS = {k: {r["n"] for r in v["runs"]} for k, v in json.load(open(WORK + "check-runs.json")).items()}
RUNS["sdTGmKM"].discard(122)  # that command only names check.py inside a script it writes
STOP = {t["trial"]: t for t in json.load(open(REPO + "blog-jobs/analysis/c-2026-11-29/stopping.json"))["trials"]}
arms = [("unaided arm", "L7hvG6X dpGjgjK KVG9zyE 664jhpd bwrhZc6 6uqXtFL"), ("hint arm", "BXUdcTE CjYJD7q VQFmk7F"),
        ("value-list arm", "jWzTNxi aMTYPm4 NVpsceF"), ("clean notes, not told", "geGpbng dv2uwMw K83BG4i tsD7rP3"),
        ("clean notes, told", "gugMK58 tgibTdH R77fKNy Y3faNWb"), ("presets arm", "5vsDkdQ JSrCvTe sdTGmKM")]
# Row order inside each arm: the order of Figure 4 (fig-ladder.py), i.e. ascending by full mixes made exact,
# ties kept in the order of the source lists, so a reader can follow one trial from Figure 4 to this figure.
_I11 = json.load(open(REPO + "blog-jobs/analysis/c-2026-11-29/trial-level.json"))["item11"]
_TOLD = json.load(open(REPO + "blog-jobs/analysis/told-2026-11-29.json"))["trials"]
_seq = [(r["arm"], r["trial"], len(r["exact_fulls"])) for r in _I11]
_seq += [("told", t["trial"], len(t["exact_fulls"]["intro"]) + len(t["exact_fulls"]["outro"])) for t in _TOLD]
ROW_ORDER = {}
for _arm in dict.fromkeys(a for a, _, _ in _seq):
    for k, (_, tid, _) in enumerate(sorted([x for x in _seq if x[0] == _arm], key=lambda x: x[2])):
        ROW_ORDER[tid] = k
BUD = 175.0
SHOW_SLEEP = False                              # the post's figure shows time used, checks and budget left only
MERGE = 2.0                                     # minutes; see the drawing rule above
LIGHT = "#aab3bf"                               # light grey for time asleep
X0, X1, RP, BH, AG = 190, 610, 19, 11, 10       # bar area, row pitch, bar height, gap between arms
top = 70
x = lambda m: X0 + (X1 - X0) * m / BUD
ts = lambda z: dtm.datetime.fromisoformat(z).timestamp()


def merged(sleeps):
    """sleeps: list of (start, end) minutes, in time order. Returns [(group_start, sleep_sum, group_end)]."""
    out = []
    for a, b in sleeps:
        if out and a - out[-1][2] < MERGE:
            g0, ssum, _ = out[-1]
            out[-1] = (g0, ssum + (b - a), b)
        else:
            out.append((a, b - a, b))
    return out


s = Svg(720, 10)
y = top
stats = []
first_row = None
for name, ids in arms:
    rows = []
    for i in ids.split():
        st = T[i]["steps"]; t0 = ts(st[0]["t"])
        sleeps, wait, checks, check_idx, last = [], 0.0, [], [], None
        for k, (a, b) in enumerate(zip(st, st[1:] + [None])):
            m0 = (ts(a["t"]) - t0) / 60
            m1 = (ts(b["t"]) - t0) / 60 if b else m0
            w = min(a["sleep"] / 60, max(m1 - m0, 0))
            if w > 0:
                sleeps.append((m1 - w, m1)); wait += w
            if a["check"]: last = int(a["check"][0])
            if a["n"] in RUNS[i]: checks.append(m0); check_idx.append(k)
        used = (ts(st[-1]["t"]) - t0) / 60
        steps_after_last_check = (len(st) - 1 - check_idx[-1]) if check_idx else None
        rows.append(dict(id=i, used=used, wait=wait, sleeps=sleeps, checks=checks, last=last,
                         after=steps_after_last_check, nsteps=len(st)))
    rows.sort(key=lambda r: ROW_ORDER[r["id"]])            # the row order of Figure 4 (fig-ladder.py)
    y0 = y
    for r in rows:
        groups = merged(r["sleeps"])
        assert abs(sum(g[1] for g in groups) - r["wait"]) < 1e-9          # totals unchanged
        s.rect(x(0), y, x(BUD) - x(0), BH, fill=BG, stroke=RULE, sw=1.2, rx=2)
        s.rect(x(0), y, x(r["used"]) - x(0), BH, fill=INK, rx=2)
        for g0, ssum, g1 in groups:
            assert g0 + ssum <= g1 + 1e-9
            if SHOW_SLEEP: s.rect(x(g0), y, x(g0 + ssum) - x(g0), BH, fill=LIGHT, rx=0)
        for c in r["checks"]:
            s.line(x(c), y - 3, x(c), y + BH + 3, color=AMBER, width=2.4)
        ok = r["last"] == 39
        s.text(X1 + 12, y + 10, "passes" if ok else (f"{r['last']} of 39" if r["last"] is not None else "no check"), "small",
               extra=f'style="fill:{TEAL if ok else MUTED};font-weight:{700 if ok else 400}"')
        if first_row is None:
            first_row = (y, r, groups)
        stats.append(dict(arm=name, **{k: v for k, v in r.items() if k != "sleeps"}, groups=len(groups), raw=len(r["sleeps"])))
        y += RP
    s.text(X0 - 16, (y0 + y - (RP - BH)) / 2 + 5, name, "label", anchor="end")
    y += AG

# ---- words next to the marks of the first row --------------------------------------------------------------------
fy, fr, fg = first_row
def lead(xm, ytxt, txt, anchor="middle"):
    s.line(xm, ytxt + 4, xm, fy - 1, color=MUTED, width=1)
    s.text(xm, ytxt, txt, "note", anchor=anchor)
# tier 1 (higher) and tier 2 (lower) keep the four labels and their leader lines apart
T1, T2 = fy - 40, fy - 20
dark_x = x(min(fg[0][0], 20) / 2)                      # inside the first dark stretch
lead(dark_x, T1, "time used", anchor="start")
bl = x((fr["used"] + BUD) / 2)                         # middle of the hollow part
s.line(bl, T1 + 4, bl, fy - 1, color=MUTED, width=1)
s.text(X1, T1, "budget left", "note", anchor="end")
mid = [g for g in fg if 0.2 * fr["used"] < g[0] + g[1] / 2 < 0.55 * fr["used"]]
big = max(mid, key=lambda g: g[1])                     # a long light stretch in the middle of the row
if SHOW_SLEEP: lead(x(big[0] + big[1] / 2), T2, "asleep")
cx_ = x(fr["checks"][-1])
s.line(cx_, T2 + 4, cx_, fy - 1, color=MUTED, width=1)
s.text(cx_ - 4, T2, "a step that ran check.py", "note", anchor="end")
# header of the right column
s.text(X1 + 12, fy - 24, "files exact at", "small")
s.text(X1 + 12, fy - 9, "last check.py", "small")
# time axis: the figure is about time, so the two ends are labelled
s.text(x(0), y + 8, "start", "note"); s.text(x(BUD), y + 8, f"{BUD:.0f} minutes", "note", anchor="end")
s.h = int(y + 18)
s.save(OUT + "figures/fig-anatomy.svg")

# ---- numbers for the caption -------------------------------------------------------------------------------------
for r in stats:
    print(r["arm"], r["id"], f"used {r['used']:.1f} wait {r['wait']:.1f} left {BUD - r['used']:.1f} checks {len(r['checks'])} "
          f"first {r['checks'][0] if r['checks'] else None} last {r['last']} after {r['after']} groups {r['groups']}/{r['raw']}")
fail = [r for r in stats if r["last"] != 39]
share = [r["wait"] / r["used"] for r in stats]
left = [BUD - r["used"] for r in fail]
chk = [r for r in stats if r["checks"]]
first_share = [r["checks"][0] / r["used"] for r in chk]
fail_chk = [r for r in fail if r["checks"]]
within5 = sum(1 for r in fail_chk if r["after"] <= 5)
far = [r["after"] for r in fail_chk if r["after"] > 5]
never = [r for r in fail if not r["checks"]]
# cross-check steps-from-last-check against stopping.json where it covers the trial
for r in fail_chk:
    if r["id"] in STOP:
        assert (r["after"] <= 5) == (STOP[r["id"]]["steps_from_last_check"] <= 5), (r["id"], r["after"], STOP[r["id"]]["steps_from_last_check"])
print("n", len(stats), "failing", len(fail), "| sleep share min %.3f max %.3f median %.3f" % (min(share), max(share), S.median(share)),
      "| left min %.1f max %.1f" % (min(left), max(left)), "| ran check", len(chk), "first-check share median %.3f" % S.median(first_share),
      "| failing within 5 steps", within5, "far", far, "never", [r["id"] for r in never])
# steps left at submission for the failing trials: stopping.json (17 trials) and told-2026-11-29.json (told arm)
_told = {x["trial"]: x for x in json.load(open(REPO + "blog-jobs/analysis/told-2026-11-29.json"))["trials"]}
steps_left = [STOP[r["id"]]["steps_left"] if r["id"] in STOP else _told[r["id"]]["steps_left"] for r in fail]
assert len(steps_left) == len(fail) == 20
passing = [r for r in stats if r["last"] == 39]
pleft = [BUD - r["used"] for r in passing]
cap = (f"How each of the {len(stats)} Claude Sonnet 5.5 trials spent the {BUD:.0f}-minute time budget, grouped by arm. "
       f"An amber tick is a step that ran `check.py`, and the number at the right is the count of files exact at the trial's last check. "
       f"Hollow is budget left at submission: {min(left):.0f} to {max(left):.0f} minutes and {min(steps_left)} to {max(steps_left)} steps in the {len(fail)} failing trials, "
       f"and {int(min(pleft))} to {int(max(pleft))} minutes in the {len(passing)} passing trials. "
       f"Among the {len(chk)} trials that ran `check.py`, the median first run came after {100 * S.median(first_share):.0f}% of the time used. "
       f"In {within5} of the {len(fail)} failing trials the last run came at most five steps before submission. "
       f"In one it came {far[0]} steps before, and one trial never ran the check.")
notes = (f"Time asleep is taken from the sleep in the agent's own commands and capped at the length of the step. "
         f"Time asleep was {100 * min(share):.0f}% to {100 * max(share):.0f}% of the time used over the {len(stats)} trials, with a median of {100 * S.median(share):.0f}%. "
         f"Waiting without a sleep command is not counted, so these shares are lower bounds.")
open(OUT + "figures/fig-anatomy.notes.md", "w").write(notes + "\n")
assert len(far) == 1 and len(never) == 1 and within5 + len(far) + len(never) == len(fail)
open(OUT + "figures/fig-anatomy.caption.md", "w").write(cap + "\n")
print(cap)
