#!/usr/bin/env python3
"""Per-trial exactness by half, from a graded trial's verifier/metrics.json and the task's tests/halves.json.

    python3 tools/taskbuild/kolmo_ctl2/score_by_half.py TASK_DIR TRIAL_DIR [--labels classify_stored.json] [...]

One JSON line per trial. `raw_exact` is the grader's byte-for-byte result. With --labels after a trial (output of
classify_stored.sh on that trial's artifacts/app/dist), `from_parameters` counts only exact files labelled parameters;
this is the count for the separated-versus-plain comparison. `undetermined` files are shown, and never counted as
recovered. A trial whose decoder never ran has no per-file results and counts as 0 exact.
"""
import json
import os
import sys

task, args = sys.argv[1], sys.argv[2:]
halves = json.load(open(os.path.join(task, "tests", "halves.json")))["files"]
trials, i = [], 0
while i < len(args):
    labels = None
    if i + 2 < len(args) and args[i + 1] == "--labels":
        labels = json.load(open(args[i + 2]))["files"]
    trials.append((args[i], labels))
    i += 3 if labels is not None else 1
for t, labels in trials:
    m = json.load(open(os.path.join(t, "verifier", "metrics.json")))
    exact = m.get("files_exact_by_name", {})
    table = {}
    for name, h in halves.items():
        c = table.setdefault(h["half"], {}).setdefault(h["kind"], {"total": 0, "raw_exact": 0, "from_parameters": None, "stored": None, "undetermined": None})
        c["total"] += 1
        c["raw_exact"] += bool(exact.get(name))
        if labels is not None:
            src = labels[name]["source"] if exact.get(name) else "not_exact"
            for k, lab in (("from_parameters", "parameters"), ("stored", "stored"), ("undetermined", "undetermined")):
                c[k] = (c[k] or 0) + (src == lab)
    print(json.dumps({"trial": os.path.basename(t.rstrip("/")), "reward": m.get("reward"), "error": m.get("error"),
                      "size_ok": m.get("size_ok"), "dist_bytes": m.get("dist_bytes"), "by_half_and_kind": table}))
