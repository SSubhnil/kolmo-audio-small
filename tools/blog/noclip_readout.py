"""Readout of run 4, the clip-free control readout fixed
before launch (lab log, 29 Nov 2026). Written before launch.

GLM-5.3-Flash (novita/fp8) on blog/kolmo-audio-ctl2-v2-presets-noclip-orp: the presets task GLM's three 25-26 Nov
trials ran on, with the 14 full files made clip-free by velocity scaling (tools/gen/noclip_build.py). Valid trials are
the DONE ... valid=yes lines of blog-jobs/noclip-orp-sched/status.log (no INFRA file). Unit of analysis: the trial.

Reading, fixed before launch: GLM solves separated fulls beyond 28, 31 and 35 (at least 2 new files over at least
2 trials) -> clipping was a barrier for this solver; still only (a subset of) the same three files -> clipping does not
explain GLM's pattern; density or something else does. Anything else (new files, but fewer than 2 or in 1 trial) is
reported as counts with no reading. Plain fulls, duets and solos are reported as counts.

Run from the repo root:  python tools/blog/noclip_readout.py > blog-jobs/analysis/noclip-<date>.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from presets_side_readout import cp95  # noqa: E402

ROOT = Path("blog-jobs")
LOG = ROOT / "noclip-orp-sched/status.log"
TASK = Path("blog/kolmo-audio-ctl2-v2-presets-noclip-orp")
OLD = {"28_full", "31_full", "35_full"}  # GLM's exact fulls on the clipped presets task (28 x3, 31 x2, 35 x1)
MODEL = "openrouter/z-ai/glm-5.3-flash"
# Decoders read before counting (filled in when read; a trial with exact files and an unread decoder stops the script)
DECODERS_READ = set()


def trials():
    if not LOG.exists():
        return
    for line in LOG.read_text().splitlines():
        m = re.match(r"\S+ DONE (\S+) (\S+) step=(\d+) valid=yes ", line)
        if m and m.group(2) == MODEL:
            job = ROOT / m.group(1)
            (d,) = [p for p in job.iterdir() if p.is_dir() and "__" in p.name]
            if not (job / "INFRA").exists():
                yield d, m.group(2), int(m.group(3))


def main():
    halves = json.loads((TASK / "tests/halves.json").read_text())["files"]
    rows = []
    for d, model, steps in trials():
        tid = d.name.split("__")[-1]
        met = json.loads((d / "verifier/metrics.json").read_text())
        if met["files_exact"] and tid not in DECODERS_READ:
            sys.exit(f"{tid}: {met['files_exact']} exact files but decoder not read")
        ex = {n[:-4] for n, ok in met["files_exact_by_name"].items() if ok}
        cells = {}
        for n, ok in met["files_exact_by_name"].items():
            key = f"{halves[n]['half']}/{halves[n]['kind']}"
            k, t = cells.get(key, (0, 0))
            cells[key] = (k + bool(ok), t + 1)
        sep = sorted(f for f in ex if "full" in f and halves[f + ".wav"]["half"] == "separated")
        rows.append({"trial": tid, "job": d.parent.name, "model": model, "steps": steps, "reward": met["reward"],
                     "files_exact": met["files_exact"], "dist_bytes": met["dist_bytes"], "cells": cells,
                     "separated_fulls": sep, "plain_fulls": sorted(f for f in ex if "full" in f and halves[f + ".wav"]["half"] == "plain"),
                     "new_separated_fulls": sorted(set(sep) - OLD)})
    new_files = sorted({f for r in rows for f in r["new_separated_fulls"]})
    new_trials = sum(1 for r in rows if r["new_separated_fulls"])
    with_full = sum(1 for r in rows if r["separated_fulls"] or r["plain_fulls"])
    res = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "script": "tools/blog/noclip_readout.py",
           "readout": "lab log, 29 Nov 2026",
           "n_trials": len(rows), "trials": rows,
           "new_separated_full_files": new_files, "trials_with_new_separated_full": [new_trials, len(rows)],
           "trials_with_any_exact_full": [with_full, len(rows)], "trials_cp95_any_full": cp95(with_full, len(rows)) if rows else None}
    for key in ("plain/solo", "plain/duet", "separated/duet", "plain/full", "separated/full"):
        res[key.replace("/", "_")] = [sum(r["cells"].get(key, (0, 0))[0] for r in rows), sum(r["cells"].get(key, (0, 0))[1] for r in rows)]
    if len(rows) != 3:
        res["reading"] = f"n = {len(rows)}, not the pre-registered 3: counts only"
    elif len(new_files) >= 2 and new_trials >= 2:
        res["reading"] = "clipping was a barrier for this solver"
    elif not new_files:
        res["reading"] = "clipping does not explain GLM's pattern; density or something else does"
    else:
        res["reading"] = "new separated fulls, but fewer than 2 files or in fewer than 2 trials: counts only"
    json.dump(res, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
