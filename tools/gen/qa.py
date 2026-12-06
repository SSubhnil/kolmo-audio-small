#!/usr/bin/env python3
"""QA of the intro-vs-outro builds (checks 1 and 2). Checks 3 and 4 (oracle round trip,
no-op fails) run in the task images through the task's own scripts/validate_env.sh; see qa.sh.

    python3 tools/gen/qa.py schema BLOG_DIR            # check 1 on BLOG_DIR/<build> for both builds
    python3 tools/gen/qa.py same DIR_A DIR_B           # check 2: two build outputs are byte-identical

Check 1 (schema): file sets agree (audio, audio.sha256, expected.json, halves.json, params.json); every file's
parameters are in the corpus's feature set (mono, no echo, kit, fm, vibrato or detune; instruments 0, 1, 2, 3, 5;
pan 64) and in range; every preset is a tuple the grammar can emit (p1 included); events are sorted and end inside the
file; each non-solo file has exactly one isolated note per preset, and the two builds put it at opposite ends; sets
X and Y have equal size within each kind and differ by at most one within each half and each (half, kind) stratum
(each half has 17 non-solo files); the music events of the two builds agree up to the intro shift and equal the ctl2 events; what the
agent sees (environment/ minus the audio, instruction.md) differs from the ctl2 task only in audio and the numbers.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import labels  # noqa: E402

CFG = json.load(open(os.path.join(HERE, "c2_config.json")))
SRC = os.path.join(REPO, CFG["source_task"])
FAIL = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAIL.append(what)


def tree(d):
    out = {}
    for root, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for x in files:
            p = os.path.join(root, x)
            out[os.path.relpath(p, d)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


VOCAB = set(labels.VOCABS["grammar"])


def schema_file(name, f, kind):
    errs = []
    if f["channels"] != 1 or f.get("echo") or f.get("kit"):
        errs.append("not mono / echo / kit")
    for p in f["presets"]:
        if len(p) != 8 or not all(isinstance(v, int) for v in p):
            errs.append(f"preset shape {p}")
            continue
        A, D, S, R, p1, p2, li, ld = p
        if (A, D, S, R) not in VOCAB or p2 or li or ld:
            errs.append(f"preset not from the grammar {p}")
    insts = {}
    last = -1
    for e in f["events"]:
        if len(e) != 8 or not all(isinstance(v, int) for v in e):
            errs.append(f"event shape {e}")
            continue
        s, L, inst, midi, vel, pan, pr, det = e
        if s < last:
            errs.append("events not sorted")
        last = s
        if not (0 <= pr < len(f["presets"])) or inst not in (0, 1, 2, 3, 5) or not (0 <= midi < 128) or not (1 <= vel <= 127) or pan != 64 or det:
            errs.append(f"event field out of range {e}")
            continue
        if s < 0 or L < 1 or s + L + f["presets"][pr][3] > f["length"]:
            errs.append(f"event outside the file {e}")
        insts.setdefault(pr, set()).add(inst)
        if inst == 0 and f["presets"][pr][4] not in labels.P1_SQUARE:
            errs.append(f"square p1 {f['presets'][pr][4]}")
    if any(len(v) != 1 for v in insts.values()) or set(insts) != set(range(len(f["presets"]))):
        errs.append("a preset with no notes or more than one instrument")
    return errs


def schema(blog):
    builds = list(CFG["builds"])
    ctl2_params = {f["name"]: f for f in json.load(open(os.path.join(SRC, "solution", "params.json")))["files"]}
    data = {}
    for b in builds:
        t = os.path.join(blog, b)
        audio = sorted(x[:-5] + ".wav" for x in os.listdir(os.path.join(t, "environment", "audio")))
        sha = sorted(line.split()[1] for line in open(os.path.join(t, "environment", "audio.sha256")))
        exp = json.load(open(os.path.join(t, "tests", "expected.json")))
        hv = json.load(open(os.path.join(t, "tests", "halves.json")))
        params = {f["name"]: f for f in json.load(open(os.path.join(t, "solution", "params.json")))["files"]}
        check(audio == sha == sorted(exp["files"]) == sorted(hv["files"]) == sorted(params) == sorted(ctl2_params),
              f"{b}: the same 39 names in audio/, audio.sha256, expected.json, halves.json, params.json and the ctl2 task")
        shas = dict(reversed(line.split()) for line in open(os.path.join(t, "environment", "audio.sha256")))
        check(all(exp["files"][n][1] == shas[n] == hv["files"][n]["sha256"] for n in exp["files"]), f"{b}: SHA-256 agree across expected.json, audio.sha256, halves.json")
        errs = {n: schema_file(n, params[n], hv["files"][n]["kind"]) for n in params}
        check(not any(errs.values()), f"{b}: every file's parameters in the corpus's feature set and in range" + ("" if not any(errs.values()) else f": {[(n, e[:2]) for n, e in errs.items() if e][:3]}"))
        iso_ok = True
        for n, f in params.items():
            h = hv["files"][n]
            want = 0 if h["kind"] == "solo" else len(f["presets"])
            ev = [tuple(e) for e in f["events"]]
            isos = [tuple(e) for e in h["isolated_notes"]]
            if len(isos) != want or sorted(e[6] for e in isos) != list(range(want)) or not all(e in ev for e in isos):
                iso_ok = False
            if h["kind"] == "solo" and (h["position"] is not None or f != ctl2_params[n]):
                iso_ok = False
        check(iso_ok, f"{b}: one isolated note per preset in every duet and full file, solos identical to ctl2")
        data[b] = (exp, hv, params)
    (ea, ha, pa), (eb, hb, pb) = data[builds[0]], data[builds[1]]
    opp = all((ha["files"][n]["position"], hb["files"][n]["position"]) in (("intro", "outro"), ("outro", "intro")) for n in ha["files"] if ha["files"][n]["kind"] != "solo")
    check(opp, "every duet and full file is intro in one build and outro in the other")
    pos_by_set = {(ha["files"][n]["set"], ha["files"][n]["position"]) for n in ha["files"] if ha["files"][n]["set"]}
    check(pos_by_set == {("X", CFG["builds"][builds[0]]["X"]), ("Y", CFG["builds"][builds[0]]["Y"])}, f"{builds[0]}: set X all {CFG['builds'][builds[0]]['X']}, set Y all {CFG['builds'][builds[0]]['Y']}")
    cnt = {}
    for n, h in ha["files"].items():
        if h["set"]:
            cnt[(h["set"], h["half"], h["kind"])] = cnt.get((h["set"], h["half"], h["kind"]), 0) + 1
    by_kind = all(sum(v for (s, _h, k), v in cnt.items() if s == "X" and k == kind) == sum(v for (s, _h, k), v in cnt.items() if s == "Y" and k == kind) for kind in ("duet", "full"))
    # each half has 17 non-solo files, so by half the best split is 8/9 and 9/8; every stratum within one
    by_half = all(abs(sum(v for (s, h, _k), v in cnt.items() if s == "X" and h == half) - sum(v for (s, h, _k), v in cnt.items() if s == "Y" and h == half)) <= 1 for half in ("plain", "separated"))
    strata = all(abs(cnt.get(("X", h, k), 0) - cnt.get(("Y", h, k), 0)) <= 1 for h in ("plain", "separated") for k in ("duet", "full"))
    check(by_kind and by_half and strata, f"sets X and Y: equal by kind, within one by half and in every (half, kind) stratum: {sorted(cnt.items())}")
    music_ok = True
    for n in pa:
        h1, h2 = ha["files"][n], hb["files"][n]
        if h1["kind"] == "solo":
            continue
        ctl = sorted(tuple(e) for e in ctl2_params[n]["events"])
        for h, p in ((h1, pa[n]), (h2, pb[n])):
            iso = {tuple(e) for e in h["isolated_notes"]}
            mus = sorted((e[0] - h["music_shift"],) + tuple(e[1:]) for e in map(tuple, p["events"]) if e not in iso)
            if mus != ctl or p["presets"] != ctl2_params[n]["presets"]:
                music_ok = False
    check(music_ok, "music events and presets of both builds equal the ctl2 file's (up to the intro shift)")
    for b in builds:
        t = os.path.join(blog, b)
        ta, ts = tree(os.path.join(t, "environment")), tree(os.path.join(SRC, "environment"))
        diff = sorted(k for k in set(ta) | set(ts) if ta.get(k) != ts.get(k) and not k.startswith("audio"))
        check(diff == ["check.py"], f"{b}: environment/ differs from ctl2 only in audio and check.py: {diff}")
        ia, isrc = open(os.path.join(t, "instruction.md")).read().splitlines(), open(os.path.join(SRC, "instruction.md")).read().splitlines()
        dl = [i for i, (x, y) in enumerate(zip(ia, isrc)) if x != y]
        check(len(ia) == len(isrc) and len(dl) == 3, f"{b}: instruction.md differs from ctl2 in exactly 3 lines (bytes, T, flac/xz sizes): lines {dl}")


def same(a, b):
    ta, tb = tree(a), tree(b)
    diff = sorted(k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k))
    check(not diff, f"byte-identical: {a} and {b} ({len(ta)} files)" + (f"; differ: {diff[:10]}" if diff else ""))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "schema":
        schema(sys.argv[2])
    elif cmd == "same":
        same(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(__doc__)
    print("RESULT:", "PASS" if not FAIL else f"FAIL ({len(FAIL)})")
    sys.exit(1 if FAIL else 0)
