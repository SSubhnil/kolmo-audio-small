"""Readout of run 3, the "told" arm readout fixed
before launch (lab log, 29 Nov 2026). Written before launch.

Sonnet 5.5 xhigh, 4 trials, 2 per build, on blog/kolmo-audio-ctl2-v2-c2a-told and -c2b-told (the clean-note builds
plus one instruction sentence saying the isolated notes exist). Trials are the END lines of
blog-jobs/{told-a,told-b}/status.log. Unit of analysis: the trial.

Primary (behavioural): trials whose code uses the isolated notes as evidence at both ends. Coding rule, fixed before
launch: before or during transcription of duets and fulls the agent's code (a) locates the isolated notes by silence
or position, (b) fits each as a single note to obtain a preset, and (c) does so for files whose notes are at the end as
well as at the start. Two independent readers code each trial into CODING (one JSON object per reader:
{"reader": name, "trials": {trial_id: {"a": bool, "b": bool, "c": bool, "steps": [..], "note": str}}}). A trial counts
as a user at both ends when both readers code a, b and c true; disagreements are listed, not resolved here.

Secondary: exact full files from parameters by position (intro, outro) and half, the existing pass rule (>= 3 exact
full files over >= 2 files and >= 2 trials), per-trial counts, minutes and steps left. File-level pooled counts are
reported as counts only, without intervals; the only intervals are trial-level Clopper-Pearson 95%. No significance
test (4 trials; best case 4/4 against the untold arm's 1/4 gives one-sided Fisher p = 0.071).

Run from the repo root:  python tools/blog/told_readout.py > blog-jobs/analysis/told-<date>.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from presets_side_readout import cp95  # noqa: E402

ROOT = Path("blog-jobs")
QUEUES = {"told-a": "c2a-told", "told-b": "c2b-told"}
CODING = ROOT / "analysis/told-coding.json"
# Decoders read before counting (filled in when read; a trial with exact files and an unread decoder stops the script)
DECODERS_READ = {"gugMK58", "tgibTdH", "Y3faNWb"}  # read 29 Nov 15:38 and 16:32 UTC: presets + events in dist/d (lzma), synth render only
UNTOLD_USERS = (1, 4)  # 27 Nov arm: K83BG4i only (lab log, 29 Nov 2026 09:58 UTC)


def trials():
    for q, build in QUEUES.items():
        log = ROOT / q / "status.log"
        if not log.exists():
            continue
        for line in log.read_text().splitlines():
            m = re.match(r"\S+ END (\S+)__(\S+) (\d+) (?:([\d.]+) )?minutes_left=(\d*) reward=(\S*) .* exception=no$", line)
            if m:
                (d,) = [p for p in ROOT.glob(f"20*/{m.group(1)}__{m.group(2)}") if p.is_dir()]
                yield build, d, int(m.group(3)), (float(m.group(4)) if m.group(4) else None), m.group(5)


def passes(per_trial_files):
    files = [f for fs in per_trial_files for f in fs]
    return len(files) >= 3 and len(set(files)) >= 2 and sum(1 for fs in per_trial_files if fs) >= 2


def coding(tids):
    if not CODING.exists():
        return {"status": "not coded yet"}
    readers = json.loads(CODING.read_text())
    assert len(readers) >= 2, "two independent readers required"
    per, agree, disagree = {}, 0, []
    for t in tids:
        votes = [all(r["trials"][t][k] for k in "abc") for r in readers]
        cells = [tuple(r["trials"][t][k] for k in "abc") for r in readers]
        per[t] = {"readers": {r["reader"]: dict(zip("abc", c)) for r, c in zip(readers, cells)},
                  "both_ends_user": all(votes)}
        if len(set(cells)) == 1:
            agree += 1
        else:
            disagree.append(t)
    k = sum(1 for t in tids if per[t]["both_ends_user"])
    n = len(tids)
    return {"per_trial": per, "users_both_ends": [k, n], "cp95": cp95(k, n), "trials_fully_agreed": [agree, n],
            "disagreements": disagree, "untold_arm_users": list(UNTOLD_USERS)}


def main():
    halves = {b: json.loads(Path(f"blog/kolmo-audio-ctl2-v2-{b}/tests/halves.json").read_text())["files"]
              for b in QUEUES.values()}
    rows = []
    for build, d, steps, cost, left in trials():
        tid = d.name.split("__")[-1]
        met = json.loads((d / "verifier/metrics.json").read_text())
        if met["files_exact"] and tid not in DECODERS_READ:
            sys.exit(f"{tid}: {met['files_exact']} exact files but decoder not read")
        h = halves[build]
        cells = {}
        for name, ok in met["files_exact_by_name"].items():
            v = h[name]
            key = "/".join(x for x in (v.get("position"), v["half"], v["kind"]) if x)
            k, n = cells.get(key, (0, 0))
            cells[key] = (k + bool(ok), n + 1)
        fulls = sorted(n[:-4] for n, ok in met["files_exact_by_name"].items() if ok and "full" in n)
        rows.append({"build": build, "trial": tid, "steps": steps, "steps_left": 300 - steps, "cost_usd": cost,
                     "minutes_left": int(left) if left else None, "reward": met["reward"],
                     "dist_bytes": met["dist_bytes"], "files_exact": met["files_exact"], "cells": cells,
                     "exact_fulls": {p: [f for f in fulls if h[f + ".wav"].get("position") == p]
                                     for p in ("intro", "outro")}})

    res = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "script": "tools/blog/told_readout.py",
           "readout": "lab log, 29 Nov 2026",
           "n_trials": len(rows), "trials": rows, "primary": coding([r["trial"] for r in rows])}
    sec = {}
    for pos in ("intro", "outro"):
        per = [r["exact_fulls"][pos] for r in rows]
        with_full = sum(1 for fs in per if fs)
        sec[pos] = {"full_files_per_trial": per, "pass_rule_met": passes(per),
                    "trials_with_exact_full": [with_full, len(rows)], "trials_cp95": cp95(with_full, len(rows)) if rows else None}
        for half in ("plain", "separated"):
            for kind in ("duet", "full"):
                key = f"{pos}/{half}/{kind}"
                sec[pos][f"{half}_{kind}_count"] = [sum(r["cells"].get(key, (0, 0))[0] for r in rows),
                                                    sum(r["cells"].get(key, (0, 0))[1] for r in rows)]
                sec[pos][f"{half}_{kind}_per_trial"] = [r["cells"].get(key, (0, 0))[0] for r in rows]
    res["secondary"] = sec
    pr = res["primary"]
    if "users_both_ends" in pr:  # readings fixed before launch
        k, n = pr["users_both_ends"]
        both = sec["intro"]["pass_rule_met"] and sec["outro"]["pass_rule_met"]
        if n != 4:
            pr["reading"] = f"n = {n}, not the pre-registered 4: counts only"
        elif k >= 3 and both:
            pr["reading"] = "the untold failure was one of noticing: stating the fact is enough"
        elif k >= 3:
            pr["reading"] = "the notes are used once pointed out; what remains is the solver"
        elif k <= 1:
            pr["reading"] = "agents ignore the evidence even when told it exists"
        else:
            pr["reading"] = "unresolved (2 of 4): report the counts"
    json.dump(res, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
