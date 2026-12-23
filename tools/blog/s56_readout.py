#!/usr/bin/env python3
"""Readout of the 12 Claude Sonnet 5.6 trials (22 Dec 2026): files exact by kind and half, per trial and summed, with
Clopper-Pearson 95% intervals (unit: the file), stop reason, steps, minutes left, cost, refusals. No model calls.
Counts come from each trial's verifier/metrics.json and tests/halves.json, not from the queues' by-half.jsonl.
Run with -B from the repo root: python -B tools/blog/s56_readout.py [out.json]"""
import glob, json, re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from presets_side_readout import cp95

CELLS = {  # arm, effort -> job folders, in launch order
    "unaided high": ["2026-12-22__11-10-55", "2026-12-22__12-46-14", "2026-12-22__14-10-54"],
    "unaided xhigh": ["2026-12-22__10-54-55", "2026-12-22__11-10-18", "2026-12-22__13-38-57"],
    "presets high": ["2026-12-22__22-05-06", "2026-12-22__22-24-37", "2026-12-22__22-26-01"],
    "presets xhigh": ["2026-12-22__15-19-36", "2026-12-22__22-05-29", "2026-12-22__23-00-08"],
}
EXCLUDED = ["2026-12-22__10-40-05", "2026-12-22__14-03-57"]  # INFRA: API key rejected; stopped by the queue's own check
GROUPS = ["plain solo", "plain duet", "separated duet", "plain full", "separated full"]
SUM = {"unaided": "773b9cc7fc0320cf07fe1d306f3e35f9932e395ea4674ccc1463e846ec64b17d",
       "presets": "4d541bbc6028959dfa8dd49edd4226f98a74fffebc8c2886bb58556147f39125"}

def group_map(arm):
    p = "blog/kolmo-audio-ctl2-v2%s/tests/halves.json" % ("-presets" if arm == "presets" else "")
    return {f: f"{v['half']} {v['kind']}" for f, v in json.load(open(p))["files"].items()}

def trial(job, arm, effort):
    d, = glob.glob(f"blog-jobs/{job}/*__*/")
    assert not os.path.exists(f"blog-jobs/{job}/INFRA"), job
    res = json.load(open(d + "result.json")); assert res["task_checksum"] == SUM[arm], job
    m = json.load(open(d + "verifier/metrics.json")); names = m["files_exact_by_name"]
    h = group_map(arm); n = dict.fromkeys(GROUPS, 0); k = dict.fromkeys(GROUPS, 0)
    for f, ok in names.items():
        g = h[f]; n[g] += 1; k[g] += bool(ok)
    assert sum(k.values()) == m["files_exact"] and sum(n.values()) == 39, job
    e = [json.loads(l) for l in open(d + "verifier/egress.jsonl")]; g = [x for x in e if x["event"] == "gateway_inspect"]
    assert g and all(x["allowed"] for x in g) and {x["model"] for x in g} == {"claude-sonnet-5-6"}, job
    assert {x["effort"] for x in g} == {effort} and len({x["system_sha256"] for x in g}) == 1, job
    t = json.load(open(d + "agent/mini-swe-agent.trajectory.json"))
    r = [x["extra"]["response"] for x in t["messages"] if isinstance((x.get("extra") or {}).get("response"), dict)]
    txt = open(d + "agent/mini-swe-agent.txt").read()
    step, cost = re.findall(r"^mini-swe-agent \(step (\d+), \$([0-9.]+)\)", txt, re.M)[-1]
    return {"trial": d.split("__")[-1].strip("/"), "job": job, "reward": int(open(d + "verifier/reward.txt").read()), "exact": k, "total": n,
            "steps": int(step), "cost": float(cost), "minutes_left": int(re.findall(r"Minutes left: (\d+)", txt)[-1]),
            "stop": t["info"]["exit_status"], "refusals": sum(x["choices"][0]["finish_reason"] == "content_filter" for x in r),
            "bytes": m["dist_bytes"], "prompt": g[0]["system_sha256"]}

def main():
    out = {"excluded": EXCLUDED, "cells": {}}
    for cell, jobs in CELLS.items():
        arm, effort = cell.split(); ts = [trial(j, arm, effort) for j in jobs]; s = {}
        for name, gs in {**{g: [g] for g in GROUPS}, "all duets": GROUPS[1:3], "all full mixes": GROUPS[3:]}.items():
            k = sum(t["exact"][g] for t in ts for g in gs); n = sum(t["total"][g] for t in ts for g in gs)
            s[name] = {"exact": k, "total": n, "cp95": [round(100 * x, 1) for x in cp95(k, n)]}
        any_ = lambda kind: sum(any(v for g, v in t["exact"].items() if kind in g) for t in ts)
        out["cells"][cell] = {"trials": ts, "sum": s, "trials_passed": sum(t["reward"] for t in ts), "trials_with_exact_duet": any_("duet"),
                              "trials_with_exact_full": any_("full"), "cost": round(sum(t["cost"] for t in ts), 2)}
        print(f"\n{cell}: passed {out['cells'][cell]['trials_passed']}/3, with duet {any_('duet')}/3, with full {any_('full')}/3, ${out['cells'][cell]['cost']}")
        for t in ts: print("  ", t["trial"], [t["exact"][g] for g in GROUPS], t["steps"], t["minutes_left"], t["cost"], t["stop"], t["refusals"], t["bytes"], t["reward"])
        for g, v in s.items(): print("  ", g, f"{v['exact']}/{v['total']}", v["cp95"])
    assert len({t["prompt"] for c in out["cells"].values() for t in c["trials"]}) == 1
    if len(sys.argv) > 1: json.dump(out, open(sys.argv[1], "x"), indent=1)

if __name__ == "__main__": main()
