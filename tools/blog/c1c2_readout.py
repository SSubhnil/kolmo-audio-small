"""Readout of C1 (vocabulary arm) and C2 (intro vs outro), readout fixed
before launch (lab log, 27 Nov 2026 07:23 UTC). Sonnet 5.5 xhigh; trials are the END lines of blog-jobs/{c1-vocab,c2a,c2b}/status.log.

Every decoder was read on 29 Nov 2026: each stores presets + note events (dist 6.5-10.4 KB), reads only its own data
file and renders through synth code, so exact counts are from parameters. Per-file labels (half, kind, position) come
from each task's tests/halves.json. Pass rule: >= 3 exact full files over >= 2 files and >= 2 trials.

Run from the repo root:  python tools/blog/c1c2_readout.py > blog-jobs/analysis/c1c2-2026-11-29.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from presets_side_readout import cp95  # noqa: E402

ROOT = Path("blog-jobs")
QUEUES = {"c1-vocab": "vocab", "c2a": "c2a", "c2b": "c2b"}
DECODERS_READ = {"jWzTNxi", "aMTYPm4", "NVpsceF", "geGpbng", "dv2uwMw", "K83BG4i", "tsD7rP3"}


def trials():
    for q, build in QUEUES.items():
        for line in (ROOT / q / "status.log").read_text().splitlines():
            m = re.match(r"\S+ END (\S+)__(\S+) (\d+) (?:([\d.]+) )?minutes_left=(\d*) reward=(\S*) .* exception=no$", line)
            if m:
                (d,) = [p for p in ROOT.glob(f"20*/{m.group(1)}__{m.group(2)}") if p.is_dir()]
                yield build, d, int(m.group(3)), (float(m.group(4)) if m.group(4) else None), m.group(5)


def passes(per_trial_files):
    files = [f for fs in per_trial_files for f in fs]
    return len(files) >= 3 and len(set(files)) >= 2 and sum(1 for fs in per_trial_files if fs) >= 2


def main():
    halves = {b: json.loads(Path(f"blog/kolmo-audio-ctl2-v2-{b}/tests/halves.json").read_text())["files"]
              for b in QUEUES.values()}
    rows = []
    for build, d, steps, cost, left in trials():
        tid = d.name.split("__")[-1]
        assert tid in DECODERS_READ, tid
        met = json.loads((d / "verifier/metrics.json").read_text())
        h = halves[build]
        cells = {}
        for name, ok in met["files_exact_by_name"].items():
            v = h[name]
            key = "/".join(x for x in (v.get("position"), v["half"], v["kind"]) if x)
            k, n = cells.get(key, (0, 0))
            cells[key] = (k + bool(ok), n + 1)
        rows.append({"arm": "C1" if build == "vocab" else "C2", "build": build, "trial": tid, "steps": steps,
                     "cost_usd": cost, "minutes_left": int(left) if left else None, "reward": met["reward"],
                     "dist_bytes": met["dist_bytes"], "files_exact": met["files_exact"], "cells": cells,
                     "exact_fulls": sorted(n[:-4] for n, ok in met["files_exact_by_name"].items() if ok and "full" in n)})

    def pool(arm, pred):
        k = n = 0
        per = []
        for r in rows:
            if r["arm"] != arm:
                continue
            kk = sum(c[0] for key, c in r["cells"].items() if pred(key))
            k += kk
            n += sum(c[1] for key, c in r["cells"].items() if pred(key))
            per.append(kk)
        return {"exact": [k, n], "cp95": cp95(k, n), "per_trial": per}

    def full_files(arm, pos=None):
        out = []
        for r in rows:
            if r["arm"] != arm:
                continue
            h = halves[r["build"]]
            out.append([f for f in r["exact_fulls"] if pos is None or h[f + ".wav"].get("position") == pos])
        return out

    res = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "script": "tools/blog/c1c2_readout.py",
           "readout": "lab log, 27 Nov 2026 07:23 UTC", "trials": rows}
    res["C1"] = {k: pool("C1", lambda key, s=s: key.endswith(s)) for k, s in
                 [("plain_duet", "plain/duet"), ("separated_duet", "separated/duet"), ("plain_full", "plain/full"),
                  ("separated_full", "separated/full"), ("full", "/full")]}
    res["C1"]["full_files_per_trial"] = full_files("C1")
    res["C1"]["pass_rule_met"] = passes(full_files("C1"))
    res["C2"] = {}
    for pos in ("intro", "outro"):
        res["C2"][pos] = {k: pool("C2", lambda key, s=s, pos=pos: key.startswith(pos) and key.endswith(s))
                          for k, s in [("duet", "/duet"), ("full", "/full"), ("plain_full", "plain/full"),
                                       ("separated_full", "separated/full")]}
        res["C2"][pos]["full_files_per_trial"] = full_files("C2", pos)
        res["C2"][pos]["pass_rule_met"] = passes(full_files("C2", pos))
    res["C2"]["intro_minus_outro_sign_per_trial"] = [
        (a > b) - (a < b) for a, b in zip(res["C2"]["intro"]["full"]["per_trial"], res["C2"]["outro"]["full"]["per_trial"])]
    json.dump(res, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
