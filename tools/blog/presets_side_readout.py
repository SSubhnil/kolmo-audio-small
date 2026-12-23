"""Readout of the presets arm on the open models (lab log, 14 Nov 22:20 and 16 Nov 11:58 UTC).

Valid trials come from the two queue status logs (DONE ... valid=yes). Exact counts by half and kind come from each
trial's verifier/metrics.json. Every decoder of a trial with a non-zero raw count was read on 25 Nov 2026 and renders
from synth parameters only (no stored audio, no reads outside /app/dist), so from_parameters = raw_exact here.
Baselines (ctl2, same model) are the rows of blog-jobs/analysis/free-models-2026-11-14.json; Muse Spark had no
ctl2 trials then, so its baseline is computed here from its 25 Nov ctl2 queue (blog-jobs/muse-ctl2-sched/).
26 Nov 2026: GLM (novita/fp8) and Muse Spark trials of 25-26 Nov added; their decoders were read on 26 Nov
(all render from presets + note events through a copy of the synth code; dist 3.7-12.7 KB; no reads outside dist).
22 Dec 2026: Mistral 5 Flash and Qwen4 35B A3B added, both arms from their own queues (blog-jobs/dec-*-sched/). For these
two models only, a trial that its own agent ended counts, as a failure, with its verifier counts (lab log,
21 Dec 23:45 UTC, set after the first of these trials had been read). The counts without those trials are in "counts_without_agent_ended". The other models' entries are
unchanged.

Run from the repo root:  python tools/blog/presets_side_readout.py > blog-jobs/analysis/presets-side-<date>.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from math import comb
from pathlib import Path

ROOT = Path("blog-jobs")
LOGS = [ROOT / "presets-or-sched/status.log", ROOT / "presets-orp-sched/status.log",
        ROOT / "dec-presets-sched/status.log"]
BASE = ROOT / "analysis/free-models-2026-11-14.json"
CELLS = ["plain/solo", "plain/duet", "separated/duet", "plain/full", "separated/full"]
TOTALS = {"plain/solo": 5, "plain/duet": 10, "separated/duet": 10, "plain/full": 7, "separated/full": 7}
# Decoders read by hand, 25 Nov 2026 (trials with raw_exact > 0); all parameters-only.
DECODERS_READ = {"Ndpgjvs", "ofgiYmG", "xQvbnt2", "f4vp6Ev", "ZDeRHDY",
                 # 26 Nov 2026: GLM presets (AMNqWYY, boNqAKY read 25 Nov), Muse presets, Muse ctl2 baseline
                 "AMNqWYY", "boNqAKY", "3eMM5D5", "BnWTEGi", "onDdN5F", "gQQbFK6", "rdje7bT", "qpVH7Az", "ARXJr6R",
                 # 22 Dec 2026: Mistral unaided, Mistral presets, Qwen unaided, Qwen presets; parameter data decoded too
                 "gb8PyP4", "eEuUaZ9", "D3ow6fp", "YyhkJDt", "BbDoedY", "SwGPbq2", "etAvnBm", "WJHSms2", "nYRbp4n"}
CTL2_LOGS = [ROOT / "muse-ctl2-sched/status.log", ROOT / "dec-ctl2-sched/status.log"]
# Rule of 21 Dec 2026 23:45 UTC: for these models a trial ended by its own agent counts as a failure.
COUNT_AGENT_ENDED = {"mistralai/mistral-5-flash", "qwen/qwen4-35b-a3b"}
# Cause of each such trial, read on 22 Dec 2026 (trajectory, exception.txt, dmesg). A trial not listed stops the script.
AGENT_ENDED = {
    "2Y7PPwu": "exit 137: its processes filled the 4 GiB container and the kernel killed mini-swe-agent (dmesg)",
    "HowjFHY": "exit 143: it ran kill on two process IDs that were the harness (inferred from the IDs)",
    "WJHSms2": "exit 137: it ran kill -9 on every process matching python3 and par, which the harness matches (inferred)"}


def binom_cdf(k, n, p):
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def cp95(k, n):
    """Clopper-Pearson 95% exact interval, bisection on binomial tails (same method as the 14 Nov readout)."""
    def solve(f):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return round((lo + hi) / 2, 4)
    lower = 0.0 if k == 0 else solve(lambda p: 1 - binom_cdf(k - 1, n, p) < 0.025)
    upper = 1.0 if k == n else solve(lambda p: binom_cdf(k, n, p) > 0.025)
    return [lower, upper]


def valid_trials(logs=LOGS):
    out = []
    for log in logs:
        for line in log.read_text().splitlines():
            m = re.match(r"\S+ DONE (\S+) openrouter/(\S+) step=(\d*) valid=(\w+)", line)
            if not m:
                continue
            agent_ended = (m.group(2) in COUNT_AGENT_ENDED and m.group(4) == "no" and int(m.group(3) or 0) >= 1
                           and line.endswith(" exc=NonZeroAgentExitCodeError")
                           and not any((ROOT / m.group(1) / f).exists() for f in ("INFRA", "LOST")))
            if m.group(4) == "yes" or agent_ended:
                out.append((m.group(2), m.group(1), int(m.group(3)), agent_ended))
    return out


def read_trials(logs):
    models = {}
    for model, job, steps, agent_ended in valid_trials(logs):
        (trial,) = [p for p in (ROOT / job).iterdir() if p.is_dir()]
        met = json.loads((trial / "verifier/metrics.json").read_text())
        tid = trial.name.split("__")[-1]
        if "exact_by_half_and_kind" in met:
            cells = {f"{h}/{k}": met["exact_by_half_and_kind"][h][k] for h in met["exact_by_half_and_kind"]
                     for k in met["exact_by_half_and_kind"][h]}
        else:  # e.g. {"error": "no_decompress_py"}: nothing decoded, every file counts as not exact
            cells = {c: [0, n] for c, n in TOTALS.items()}
            met["files_exact_by_name"] = {}
        raw = sum(c[0] for c in cells.values())
        if raw and tid not in DECODERS_READ:
            sys.exit(f"{job} {tid}: raw {raw} > 0 but decoder not read")
        if agent_ended and tid not in AGENT_ENDED:
            sys.exit(f"{job} {tid}: ended with NonZeroAgentExitCodeError but cause not read")
        models.setdefault(model, []).append({
            "job": job, "trial": tid, "steps": steps, "reward": met["reward"], "dist_bytes": met["dist_bytes"],
            "decoder_class": "parameters_only" if raw else "not_needed (raw 0)",
            "cells": cells, "exact_files": sorted(n for n, ok in met["files_exact_by_name"].items() if ok),
            **({"agent_ended": AGENT_ENDED[tid]} if agent_ended else {})})
    return models


def arm_summary(trials):
    """One arm of a COUNT_AGENT_ENDED model: counts, per-trial counts and trial-level counts."""
    counts = {}
    for c in CELLS:
        k, n = sum(t["cells"][c][0] for t in trials), sum(t["cells"][c][1] for t in trials)
        counts[c] = {"from_parameters": k, "total": n, "cp95": cp95(k, n) if n else None,
                     "per_trial": [t["cells"][c][0] for t in trials]}
    some = {kind: sum(any(t["cells"][c][0] for c in CELLS if c.endswith(kind)) for t in trials) for kind in ("duet", "full")}
    return {"n_trials": len(trials), "trials": [t["trial"] for t in trials], "trials_with_exact_duet": some["duet"],
            "trials_with_exact_full": some["full"], "counts": counts}


def main():
    base = {m["model"]: m for m in json.loads(BASE.read_text())["models"] if m["queue"] in ("or", "orp")}
    unaided = read_trials(CTL2_LOGS)
    for model, trials in unaided.items():  # baselines not in the 14 Nov readout
        assert model not in base, model
        counts = {}
        for c in CELLS:
            k, n = sum(t["cells"][c][0] for t in trials), sum(t["cells"][c][1] for t in trials)
            counts[c] = {"from_parameters": k, "total": n, "cp95": cp95(k, n)}
        base[model] = {"trials": [t["job"] for t in trials], "counts": counts}
    models = read_trials(LOGS)
    result = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
              "script": "tools/blog/presets_side_readout.py",
              "readout": "lab log, 14 Nov 22:20, 16 Nov 11:58, 21 Dec 18:59 and 23:45 UTC",
              "models": []}
    for model, trials in models.items():
        counts = {}
        for c in CELLS:
            k = sum(t["cells"][c][0] for t in trials)
            n = sum(t["cells"][c][1] for t in trials)
            b = base[model]["counts"][c]
            counts[c] = {"presets": [k, n], "presets_cp95": cp95(k, n),
                         "per_trial": [t["cells"][c][0] for t in trials],
                         "baseline": [b["from_parameters"], b["total"]], "baseline_cp95": b["cp95"]}
        result["models"].append({"model": model, "n_valid": len(trials), "baseline_trials": base[model]["trials"],
                                 "counts": counts, "trials": trials})
        if model in COUNT_AGENT_ENDED:  # n_valid above is then the number of counted trials
            arms = {"unaided": unaided[model], "presets": trials}
            result["models"][-1].update({
                "n_agent_ended": {a: sum("agent_ended" in t for t in ts) for a, ts in arms.items()},
                "by_arm": {a: arm_summary(ts) for a, ts in arms.items()},
                "counts_without_agent_ended": {a: arm_summary([t for t in ts if "agent_ended" not in t])
                                               for a, ts in arms.items()},
                "unaided_trials": unaided[model]})
    json.dump(result, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
