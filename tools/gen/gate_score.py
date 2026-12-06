#!/usr/bin/env python3
"""Score the reference gate for one clean-note build; no model calls.

    python3 tools/gen/gate_score.py BUILD WORK > score.json     # BUILD = c2a | c2b; WORK = gate.sh's work dir

Per file:
  disc    discovered presets (WORK/disc/BUILD/<stem>.json from discover.py) against the truth: identical list, and
          whether the true events rendered with the discovered presets in their place reproduce the WAV exactly
          (a direct test that every discovered preset is equivalent to the true one over the whole file);
  ref     the reference solver (rebuilt presets-arm solver given the discovered presets): exact file, first wrong sample;
  true    the same solver given the true presets.
Exact means synth.render of the solver's events and presets equals the WAV sample for sample (independent of the
solver's own check).
"""
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "taskbuild", "kolmo"))
import synth  # noqa: E402

TRUE_PRESETS = os.path.join(REPO, "blog", "kolmo-audio-ctl2-v2-presets", "environment", "presets")


def render(f):
    return synth.render(f)[:, 0].astype(np.int64)


def solver_result(x, out_dir, pres_dir, stem):
    log = os.path.join(out_dir, stem + ".log")
    r = dict(exit=open(log).read().strip().splitlines()[-1] if os.path.exists(log) else None)
    evp = os.path.join(out_dir, "ev_%s.json" % stem)
    if not os.path.exists(evp):
        return dict(r, exact=False, first_wrong=None)
    P = json.load(open(os.path.join(pres_dir, stem + ".json")))["presets"]
    pcm = render(dict(channels=1, length=len(x), presets=P, events=json.load(open(evp)), echo=None, kit=None))
    bad = np.nonzero(pcm != x)[0]
    return dict(r, exact=len(bad) == 0, first_wrong=int(bad[0]) if len(bad) else None)


def main():
    b, work = sys.argv[1], sys.argv[2]
    task = os.path.join(REPO, "blog", "kolmo-audio-ctl2-v2-" + b)
    params = {f["name"]: f for f in json.load(open(os.path.join(task, "solution", "params.json")))["files"]}
    hv = json.load(open(os.path.join(task, "tests", "halves.json")))["files"]
    out = {}
    for w in sorted(glob.glob(os.path.join(work, "wav", b, "*.wav"))):
        name = os.path.basename(w)
        stem = name[:-4]
        x = np.frombuffer(open(w, "rb").read()[44:], dtype="<i2").astype(np.int64)
        f = params[name]
        h = hv[name]
        r = dict(kind=h["kind"], position=h["position"], set=h["set"], half=h["half"])
        d = json.load(open(os.path.join(work, "disc", b, stem + ".json")))
        true = [list(p) for p in f["presets"]]
        disc = d["presets"]
        ok = None
        if len(disc) >= len(true):
            ok = bool(np.array_equal(render(dict(f, presets=[tuple(p) for p in disc[:len(true)]])), x))
        r["disc"] = dict(n_true=len(true), n_disc=len(disc), identical=disc == true, file_renders=ok,
                         differs_in=[[n for n, u, v in zip("ADSRp", t, q) if u != v] for t, q in zip(true, disc) if t != q])
        r["ref"] = solver_result(x, os.path.join(work, "ref", b), os.path.join(work, "disc", b, "presets"), stem)
        r["true"] = solver_result(x, os.path.join(work, "true", b), TRUE_PRESETS, stem)
        out[stem] = r
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
