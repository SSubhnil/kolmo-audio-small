#!/usr/bin/env python3
"""First-error location analysis for the kolmo audio control archives.

No model calls. One command, from the main repo root (reruns every decoder unless --reuse):

    uv run -q --no-project --with numpy python -I tools/blog/first_error.py [--reuse]

Stage 1 (run): each trial's saved artifacts/app/dist runs in a fresh container of the task image, the way
grading runs it: no network, 2 CPUs, 4 GiB, user nobody, clean environment, 900 s, 3 GiB address
space, /app/audio and /app/synth unreadable. At most 2 containers at once (4 CPUs). Archives are copied read-only into
the container and never executed on the host. A root-side exporter then copies each corpus-named regular output, cut
to the true size, to decoded/<trial>/ with a manifest, so the host only ever reads plain bytes it knows the size of.

Stage 2 (analyse): for each wrong file, the first wrong frame, its labels from params.json, baselines, and summaries.
Results: blog-jobs/analysis/first-error/{files.csv, positions.csv, summary.json, summary.txt, runs.json}.
"""
import argparse
import csv
import importlib.util
import json
import os
import lzma
import shutil
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.getcwd()
TASK = "blog/kolmo-audio-a-disclosed-v2"
IMAGE_CTX = "blog/kolmo-audio-a-disclosed-v2/environment"  # same corpus and tools as the sample; only egress differs
OUT = "blog-jobs/analysis/first-error"
W = 64
SENS_W = (0, 8, 16, 32, 64, 128, 256)
HDR = 44

ARMS = {  # arm -> trials counted
    "v2 Sonnet high": ["CZnRtoz", "yqV8PKP", "kFMbr8w"],
    "v2 Sonnet xhigh": ["oj3drRf", "kqSpXvt", "VMXd9UG"],
    "v2 Opus high": ["uPVrqL4", "By372q3", "ivAstkE"],
    "v2 Opus xhigh": ["CPsQbB4", "wLmnx55", "27wg7oa"],
    "old harness": ["6qFyPtZ", "AamLZpq", "RJbvafk"],
    "crashed (not pooled)": ["mRjRosy", "kJDXMFD"],
}
ARM_OF = {t: a for a, ts in ARMS.items() for t in ts}
# Stored-audio archive: these files are rendered from parameters, every other file is stored flac.
PARAM_FILES = {"uPVrqL4": {0, 1, 2, 3, 4, 8, 9, 10, 12}}

CONTAINER_RUN = r'''
G=$(mktemp -d); mkdir $G/out $G/tmp; cp -r /app/dist $G/d; find $G/d -name __pycache__ -prune -exec rm -rf {} +
chown -R 65534:65534 $G/out $G/tmp; chmod 711 $G; chmod -R a+rX $G/d; chmod 700 /app/audio /app/synth
t0=$(date +%s); cd $G/d
timeout -k 10 900 prlimit --as=3221225472 -- setpriv --reuid=65534 --regid=65534 --clear-groups -- \
  env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=$G/tmp TMPDIR=$G/tmp LANG=C.UTF-8 /usr/local/bin/python3 $G/d/decompress.py $G/out \
  < /dev/null > $G/log 2>&1; rc=$?
chmod 755 /app/audio /app/synth; echo "$rc $(( $(date +%s) - t0 )) $G" > /root/run.txt
'''

EXPORTER = r'''
import hashlib, json, os, stat, sys
rc, secs, G = open("/root/run.txt").read().split()
os.makedirs("/root/export")
m = {"rc": int(rc), "secs": int(secs), "files": {}, "extra": []}
for n in sorted(os.listdir("/app/audio")):
    a = open(os.path.join("/app/audio", n), "rb").read()
    p = os.path.join(G, "out", n)
    try:
        st = os.lstat(p)
    except OSError:
        m["files"][n] = {"present": False}
        continue
    if not stat.S_ISREG(st.st_mode):
        m["files"][n] = {"present": False, "not_regular": True}
        continue
    with open(p, "rb") as fh:
        b = fh.read(len(a) + 1)
    e = {"present": True, "size": st.st_size, "exact": b == a}
    if not e["exact"]:
        with open(os.path.join("/root/export", n), "wb") as fh:
            fh.write(b[:len(a)])
    m["files"][n] = e
m["extra"] = sorted(set(os.listdir(os.path.join(G, "out"))) - set(os.listdir("/app/audio")))[:50]
m["log_tail"] = open(os.path.join(G, "log"), errors="replace").read()[-1500:]
json.dump(m, open("/root/export/manifest.json", "w"), indent=1)
'''


def trial_dirs():
    out = {}
    for t, a in ARM_OF.items():
        base = "pilot-jobs/2026-10-26__00-15-11" if a == "old harness" else "blog-jobs"
        hits = []
        for r, ds, _ in os.walk(base):
            hits += [os.path.join(r, d) for d in ds if d.endswith("__" + t)]
            if r.count(os.sep) - base.count(os.sep) >= 1:
                ds[:] = []
        hits = [h for h in hits if "analysis" not in h and "rescore" not in h]
        out[t] = hits[0] if hits else None
    return out


def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)


def run_one(t, d, img, dec):
    dst = os.path.join(dec, t)
    dist = os.path.join(d, "artifacts/app/dist") if d else None
    if not dist or not os.path.isfile(os.path.join(dist, "decompress.py")):
        os.makedirs(dst, exist_ok=True)
        json.dump({"missing_archive": True, "rc": None, "files": {}}, open(os.path.join(dst, "manifest.json"), "w"))
        return t, "missing archive"
    shutil.rmtree(dst, ignore_errors=True)
    c = sh("docker", "run", "-d", "--cpus", "2", "--memory", "4g", "--network", "none", "--entrypoint", "sh", img, "-c",
           "sleep infinity").stdout.strip()
    try:
        sh("docker", "exec", c, "rm", "-rf", "/app/dist")
        sh("docker", "cp", "-q", dist, f"{c}:/app/dist")
        sh("docker", "exec", c, "bash", "-c", CONTAINER_RUN, timeout=1000)
        r = sh("docker", "exec", c, "python3", "-I", "-c", EXPORTER)
        if r.returncode:
            raise RuntimeError(r.stderr)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        r = sh("docker", "cp", "-q", f"{c}:/root/export", dst)
        if r.returncode:
            raise RuntimeError(r.stderr)
    finally:
        sh("docker", "rm", "-f", c)
    return t, "ok"


def stage_run(dec, reuse):
    os.makedirs(dec, exist_ok=True)
    with open(os.path.join(dec, ".gitignore"), "w") as fh:
        fh.write("*\n")
    img = sh("docker", "build", "-q", IMAGE_CTX).stdout.strip()
    if not img:
        sys.exit("image build failed")
    truth = os.path.join(dec, "_truth")
    if not (reuse and os.path.isdir(truth)):
        shutil.rmtree(truth, ignore_errors=True)
        c = sh("docker", "create", img).stdout.strip()
        sh("docker", "cp", "-q", f"{c}:/app/audio", truth)
        sh("docker", "rm", c)
    dirs = trial_dirs()
    todo = [(t, d) for t, d in dirs.items() if not (reuse and os.path.isfile(os.path.join(dec, t, "manifest.json")))]
    t0 = time.time()
    with ThreadPoolExecutor(2) as ex:
        for t, msg in ex.map(lambda x: run_one(x[0], x[1], img, dec), todo):
            print(f"  {t}: {msg} ({time.time() - t0:.0f} s)", flush=True)
    return dirs


# ---------------------------------------------------------------------------------------------------------- stage 2
def kind_of(name):
    return name.split("_", 1)[1].split(".")[0]


def positions(f):
    """Every true event position in frames: start, note-off, release end. Positions at or past the file's end are dropped
    (not audible). The corpus has no kit events; if it had, a kit note has a start and a sample end but no note-off."""
    N, out = f["length"], {}
    for idx, (st, ln, inst, midi, *_rest) in enumerate(f["events"]):
        preset = _rest[2]
        if inst == 6:
            items = [("start", st), ("rel_end", st + f["kit"][midi][4])]
        else:
            items = [("start", st), ("off", st + ln), ("rel_end", st + ln + f["presets"][preset][3])]
        for typ, p in items:
            if p < N:
                out.setdefault(p, []).append((typ, idx))
    return out


def classify_position(ev):
    """Same-sample kinds at one position: two or more boundaries of different notes on exactly this sample."""
    t = [x[0] for x in ev]
    n_start, n_off, n_rel = t.count("start"), t.count("off"), t.count("rel_end")
    return {
        "same": len(ev) >= 2,
        "shared_onset": n_start >= 2,
        "legato": n_off >= 1 and n_start >= 1,  # a note-off on the sample where another note starts
        "shared_off": n_off >= 2,
        "rel_coinc": n_rel >= 1 and len(ev) >= 2,  # a release end on the same sample as any other boundary
    }


LABELS = ("start", "off", "rel_end", "any", "same", "shared_onset", "legato", "shared_off", "rel_coinc")


def masks(f, pos, w):
    """Per-label coverage of the file: True where a frame lies within +-w of such a position."""
    N = f["length"]
    pts = {k: [] for k in LABELS}
    for p, ev in pos.items():
        pts["any"].append(p)
        for typ, _ in ev:
            pts[typ].append(p)
        for k, v in classify_position(ev).items():
            if v:
                pts[k].append(p)
    out = {}
    for k, v in pts.items():
        d = np.zeros(N + 1, dtype=np.int64)
        for p in set(v):
            d[max(0, p - w)] += 1
            d[min(N, p + w + 1)] -= 1
        out[k] = np.cumsum(d)[:N] > 0
    return out


def sounding(f):
    d = np.zeros(f["length"] + 1, dtype=np.int64)
    for (st, ln, inst, midi, *r) in f["events"]:
        e = st + (f["kit"][midi][4] if inst == 6 else ln + f["presets"][r[2]][3])
        d[st] += 1
        d[min(e, f["length"])] -= 1
    return np.cumsum(d)[:f["length"]] > 0


def stored_events(trial, dist):
    """The event lists an archive stores, read as bytes (nothing executed). Only the two archives that hold wrong non-silent
    files. Returns {file index: [(start, length, inst, midi, vel, A, D, S, R, p1)]}. A diagnostic: labels never use it."""
    raw = open(os.path.join(dist, "d"), "rb").read()
    out = {}
    if trial == "By372q3":
        d = lzma.LZMADecompressor()
        B = d.decompress(raw, max_length=50_000_000)
        pos = [0]
    elif trial == "RJbvafk":
        d = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "lc": 0, "lp": 0, "pb": 0}])
        B = d.decompress(raw, max_length=50_000_000)
        pos = [0]
    else:
        return out

    def v():
        r = s = 0
        while True:
            b = B[pos[0]]
            pos[0] += 1
            r |= (b & 127) << s
            s += 7
            if b < 128:
                return r
    if trial == "By372q3":
        for fi in range(v()):
            v()  # length
            P = [[v() for _ in range(6)] for _ in range(v())]
            t, ev = 0, []
            for _ in range(v()):
                t += v()
                L = v()
                i, w, A, D, S, R = P[v()]
                md, vl = v(), v()
                ev.append((t, L, i, md, vl, A, D, S, R, w))
            out[fi] = ev
    else:
        for fi in range(40):
            v()
            P = [[v() for _ in range(5)] for _ in range(v())]
            ne = v()
            cols = [[v() for _ in range(ne)] for _ in range(6)]
            t, ev = 0, []
            for j in range(ne):
                t += cols[0][j]
                A, D, S, R, p1 = P[cols[5][j]]
                ev.append((t, cols[1][j], cols[2][j], cols[3][j], cols[4][j], A, D, S, R, p1))
            out[fi] = ev
    return out


def true_events(f):
    out = []
    for st, ln, inst, midi, vel, _pan, pr, _det in f["events"]:
        A, D, S, R, p1, *_ = f["presets"][pr]
        out.append((st, ln, inst, midi, vel, A, D, S, R, p1))
    return out


def norm(e):
    """Fields the renderer ignores are blanked: pulse width unless square, pitch for noise."""
    return e[:3] + ((0 if e[2] == 5 else e[3]),) + e[4:9] + ((e[9] if e[2] == 0 else 0),)


def compare_stored(stored, truth, e):
    from collections import Counter
    a, b = Counter(map(norm, stored)), Counter(map(norm, truth))
    missing = sorted((b - a).elements())
    extra = sorted((a - b).elements())
    fb = min([x[0] for x in missing] + [x[0] for x in extra], default=None)
    loose = lambda ev: Counter((x[0], x[2], 0 if x[2] == 5 else x[3], x[4]) for x in ev)  # start, instrument, pitch, velocity
    t0 = [x for x in truth if x[0] == min(y[0] for y in truth)]
    return {"stored_events": len(stored), "true_events": len(truth), "events_matched": sum((a & b).values()),
            "events_loose_matched": sum((loose(stored) & loose(truth)).values()), "first_position_true": len(t0),
            "first_position_loose_matched": sum((loose(stored) & loose(t0)).values()), "events_missing": len(missing), "events_extra": len(extra), "first_bad_start": fb,
            "first_missing": list(missing[0]) if missing else None, "first_extra": list(extra[0]) if extra else None}


def stored_set(dist):
    fd = os.path.join(dist, "f")
    return {int(x) for x in os.listdir(fd) if x.isdigit()} if os.path.isdir(fd) else set()


def analyse_file(f, truth_bytes, out_bytes, mani):
    """One non-exact output against the truth. -> dict with status and, if attempted, the first wrong frame and labels."""
    n = f["name"]
    ch = f["channels"]
    x = np.frombuffer(truth_bytes[HDR:], dtype="<i2")
    r = {"size": mani.get("size"), "true_size": len(truth_bytes), "header_ok": out_bytes[:HDR] == truth_bytes[:HDR]}
    y = np.frombuffer(out_bytes[HDR:HDR + (len(out_bytes) - HDR) // 2 * 2], dtype="<i2") if len(out_bytes) > HDR else np.zeros(0, "<i2")
    if len(y) <= ch:
        return {**r, "status": "not_attempted", "reason": "header_only"}
    if not y.any():
        return {**r, "status": "not_attempted", "reason": "silent"}
    m = min(len(x), len(y))
    ne = np.nonzero(x[:m] != y[:m])[0]
    if len(ne):
        e = int(ne[0]) // ch
    elif len(x) != len(y):
        e = m // ch
    else:
        return {**r, "status": "not_attempted", "reason": "header_differs_only"}
    N = f["length"]
    after = y[e * ch:]
    pos = positions(f)
    ps = np.array(sorted(pos))
    first_sound = int(np.nonzero(x)[0][0]) // ch
    near = np.abs(ps - e) <= W
    nearest = int(ps[np.argmin(np.abs(ps - e))])
    ev = pos[nearest]
    labels = {k: False for k in LABELS}
    for p in ps[near]:
        lst = pos[int(p)]
        labels["any"] = True
        for typ, _ in lst:
            labels[typ] = True
        for k, v in classify_position(lst).items():
            labels[k] = labels[k] or v
    nd_after = float((after != 0).mean()) if len(after) else 0.0
    passed = ps[ps < e - W]
    passed_same = sum(classify_position(pos[int(p)])["same"] for p in passed)
    passed_kinds = {"passed_" + k: sum(classify_position(pos[int(p)])[k] for p in passed) for k in ("shared_onset", "legato", "shared_off", "rel_coinc")}
    r.update(status="labelled", reason="", first_error=e, frac_into_file=round(e / N, 6),
             events_started_before=int(sum(1 for ev2 in f["events"] if ev2[0] <= e)), events_total=len(f["events"]),
             positions_passed=int(len(passed)), same_passed=int(passed_same), **passed_kinds,
             nearest_position=nearest, nearest_signed=e - nearest, nearest_types="+".join(sorted(t for t, _ in ev)),
             nearest_is_same=classify_position(ev)["same"],
             at_first_sound=abs(e - first_sound) <= W, first_sound=first_sound,
             first_err_size=int(y[e * ch]) - int(x[e * ch]) if e * ch < m else None,
             match_share=round(float((x[:m] == y[:m]).sum()) / len(x), 6), nonzero_after_error=round(nd_after, 4),
             silent_past_error=nd_after < 0.05, length_ok=len(x) == len(y),
             inside_note=bool(sounding(f)[e]) if e < N else False, **{"near_" + k: labels[k] for k in LABELS})
    return r


def file_baselines(f, pos, w):
    M = masks(f, pos, w)
    S = sounding(f)
    out = {}
    for k in LABELS:
        out["base_" + k] = float(M[k].mean())
        out["basesnd_" + k] = float(M[k][S].mean()) if S.any() else 0.0
    return out


def fmt(x, n):
    return f"{100 * x / n:.0f}%" if n else "-"


def label_table(rows, title, lines):
    n = len(rows)
    lines.append(f"{title}: {n} files")
    if not n:
        return
    lines.append(f"  {'label':<14}{'obs':>5}{'obs %':>7}{'base % (file)':>15}{'expected':>10}{'base % (sounding)':>19}")
    for k in LABELS:
        o = sum(r["near_" + k] for r in rows)
        b = sum(r["base_" + k] for r in rows)
        bs = sum(r["basesnd_" + k] for r in rows)
        lines.append(f"  {k:<14}{o:>5}{100 * o / n:>6.0f}%{100 * b / n:>14.1f}%{b:>10.1f}{100 * bs / n:>18.1f}%")


def at_risk(rows, lines, title):
    """Per-position view, each file up to its first error: positions passed (all samples right through them) and the positions
    around the first error. Compares same-sample positions with lone ones. Descriptive; positions in a file are not independent."""
    fs = sum(r["near_same"] for r in rows)
    fl = sum(r["near_any"] and not r["near_same"] for r in rows)
    fn = sum(not r["near_any"] for r in rows)
    ps = sum(r["same_passed"] for r in rows)
    pl = sum(r["positions_passed"] - r["same_passed"] for r in rows)
    hs = fs / (fs + ps) if fs + ps else None
    hl = fl / (fl + pl) if fl + pl else None
    lines.append(f"{title}: first error near same-sample {fs}, near lone event {fl}, near none {fn}; passed same-sample positions {ps}, "
                 f"passed lone positions {pl}; failures per position reached: same-sample "
                 f"{'-' if hs is None else f'{hs:.3f}'}, lone {'-' if hl is None else f'{hl:.3f}'}")
    return {"fail_same": fs, "fail_lone": fl, "fail_none": fn, "passed_same": ps, "passed_lone": pl, "rate_same": hs, "rate_lone": hl}


def stage_analyse(dec, dirs):
    spec = importlib.util.spec_from_file_location("kolmo_synth", os.path.join(TASK, "solution/synth.py"))
    synth = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(synth)
    P = {f["name"]: f for f in json.load(open(os.path.join(TASK, "solution/params.json")))["files"]}
    truth = {n: open(os.path.join(dec, "_truth", n), "rb").read() for n in P}
    bad = [n for n, f in P.items() if synth.wav_bytes(synth.render({**f, "events": [tuple(e) for e in f["events"]]}), f["channels"]) != truth[n]]
    if bad:
        sys.exit(f"params.json does not render the corpus: {bad}")
    pos_by = {n: positions(f) for n, f in P.items()}
    base_by = {n: file_baselines(f, pos_by[n], W) for n, f in P.items()}
    rows, runs = [], {}
    starter = open(os.path.join(TASK, "environment/dist_starter/decompress.py"), "rb").read()
    for t, d in dirs.items():
        m = json.load(open(os.path.join(dec, t, "manifest.json")))
        dist = os.path.join(d, "artifacts/app/dist") if d else None
        is_stub = bool(dist) and os.path.isfile(os.path.join(dist, "decompress.py")) and open(os.path.join(dist, "decompress.py"), "rb").read() == starter
        stored = stored_set(dist) if dist else set()
        ver = None
        try:
            ver = json.load(open(os.path.join(d, "verifier/metrics.json"))).get("files_exact")
        except (OSError, ValueError, TypeError):
            pass
        se = stored_events(t, dist) if dist and t in ("By372q3", "RJbvafk") else {}
        runs[t] = {"arm": ARM_OF[t], "dir": d, "rc": m.get("rc"), "secs": m.get("secs"), "missing_archive": bool(m.get("missing_archive")),
                   "starter_stub": is_stub, "stored_files": len(stored), "verifier_files_exact": ver,
                   "rerun_exact": sum(bool(e.get("exact")) for e in m["files"].values()), "log_tail": m.get("log_tail", "")[-300:]}
        for n, f in P.items():
            e = m["files"].get(n, {"present": False})
            fi = int(n[:2])
            base = {"trial": t, "arm": ARM_OF[t], "file": n, "kind": kind_of(n)}
            if e.get("exact"):
                pos = pos_by[n]
                nsame = sum(classify_position(v)["same"] for v in pos.values())
                st = "stored_exact" if fi in stored else "exact"
                rows.append({**base, "status": st, "reason": "", "same_positions_in_file": nsame, "positions_in_file": len(pos)})
            elif not e.get("present"):
                rows.append({**base, "status": "not_attempted", "reason": "starter_stub" if is_stub else "absent"})
            else:
                out = open(os.path.join(dec, t, n), "rb").read()
                r = analyse_file(f, truth[n], out, e)
                r.update(base)
                if r["status"] == "labelled":
                    r.update(base_by[n])
                    if fi in se:
                        r.update(compare_stored(se[fi], true_events(f), r["first_error"]))
                rows.append(r)
    # --- outputs
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(os.path.join(OUT, "files.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        w.writerows(rows)
    json.dump(runs, open(os.path.join(OUT, "runs.json"), "w"), indent=1)
    L = []
    lab = [r for r in rows if r["status"] == "labelled"]

    L.append(f"W = {W} frames. All corpus files are mono, without echo or kit, so a frame is a sample.")
    L.append("")
    L.append("== Files by status, per trial (counted arms, then crashed trials) ==")
    L.append(f"{'trial':<9}{'arm':<22}{'rc':>3} {'verifier':>8} {'exact':>5} {'stored':>6} {'label:solo/duet/full':>21} {'absent':>6} {'stub':>5} {'hdr':>4} {'silent':>6}")
    per = {}
    for t, run in runs.items():
        rs = [r for r in rows if r["trial"] == t]
        c = lambda st, why=None: sum(r["status"] == st and (why is None or r["reason"] == why) for r in rs)
        lk = [sum(r["status"] == "labelled" and r["kind"] == k for r in rs) for k in ("solo", "duet", "full")]
        per[t] = {"exact": c("exact"), "stored_exact": c("stored_exact"), "labelled": dict(zip(("solo", "duet", "full"), lk)), "absent": c("not_attempted", "absent"),
                  "starter_stub": c("not_attempted", "starter_stub"), "header_only": c("not_attempted", "header_only"), "silent": c("not_attempted", "silent")}
        L.append(f"{t:<9}{run['arm']:<22}{str(run['rc']):>3} {str(run['verifier_files_exact']):>8} {per[t]['exact']:>5} {per[t]['stored_exact']:>6} "
                 f"{'/'.join(map(str, lk)):>21} {per[t]['absent']:>6} {per[t]['starter_stub']:>5} {per[t]['header_only']:>4} {per[t]['silent']:>6}")
    mism = {t: (r["verifier_files_exact"], r["rerun_exact"]) for t, r in runs.items() if r["verifier_files_exact"] != r["rerun_exact"]}
    L.append(f"Rerun exact count (exact + stored) against verifier files_exact: {'all equal' if not mism else mism}")
    L.append("")
    L.append("== Labels against baseline, pooled (labels overlap, so rows do not add up) ==")
    L.append("Baseline: mean over the same files of the share of frames within +-W of such a position; expected = its sum.")
    summary = {"W": W, "per_trial": per, "runs": runs}
    counted = [r for r in lab if r["arm"] != "crashed (not pooled)"]
    for k in ("solo", "duet", "full"):
        label_table([r for r in counted if r["kind"] == k], f"[{k}] all arms", L)
        for arm in ARMS:
            rs = [r for r in lab if r["kind"] == k and r["arm"] == arm]
            if rs:
                label_table(rs, f"[{k}] {arm}", L)
    L.append("")
    L.append("== Without files whose first error is at the file's first sound (within +-W) ==")
    for k in ("solo", "duet", "full"):
        rs = [r for r in counted if r["kind"] == k]
        label_table([r for r in rs if not r["at_first_sound"]], f"[{k}] first error later than the first sound", L)
    L.append("")
    L.append("== Without silent-past-error files as well (under 5 % non-zero output after the first error) ==")
    for k in ("duet", "full"):
        label_table([r for r in counted if r["kind"] == k and not r["at_first_sound"] and not r["silent_past_error"]], f"[{k}]", L)
    L.append("")
    L.append("== Per file, labelled ==")
    L.append(f"{'trial':<9}{'file':<13}{'first err':>10}{'into':>7}{'started':>9}{'passed same/all':>16}{'nearest':>9}{'signed':>7} {'types':<22}{'S':>2}{'1st':>4}{'sil':>4}{'stored/true/match':>19}{'1st bad':>9}{'nz after':>9}")
    for r in sorted(lab, key=lambda r: (r["trial"], r["file"])):
        sm = f"{r.get('stored_events', '-')}/{r.get('true_events', '-')}/{r.get('events_matched', '-')}"
        L.append(f"{r['trial']:<9}{r['file']:<13}{r['first_error']:>10}{100 * r['frac_into_file']:>6.1f}%{r['events_started_before']:>4}/{r['events_total']:<4}"
                 f"{r['same_passed']:>9}/{r['positions_passed']:<6}{r['nearest_position']:>9}{r['nearest_signed']:>7} {r['nearest_types']:<22}{'y' if r['near_same'] else '.':>2}"
                 f"{'y' if r['at_first_sound'] else '.':>4}{'y' if r['silent_past_error'] else '.':>4}{sm:>19}{str(r.get('first_bad_start', '-')):>9}{r['nonzero_after_error']:>9}")
    L.append("S = near a same-sample position; 1st = at the file's first sound; sil = under 5 % non-zero output after the error.")
    L.append("")
    L.append("== How far in, how many events ==")
    for k in ("solo", "duet", "full"):
        rs = [r for r in counted if r["kind"] == k]
        if rs:
            L.append(f"[{k}] n={len(rs)}: share into file median {100 * statistics.median(r['frac_into_file'] for r in rs):.2f}%, "
                     f"range {100 * min(r['frac_into_file'] for r in rs):.2f}-{100 * max(r['frac_into_file'] for r in rs):.2f}%; "
                     f"events started by then median {statistics.median(r['events_started_before'] for r in rs)}, range {min(r['events_started_before'] for r in rs)}-{max(r['events_started_before'] for r in rs)}")
    L.append("")
    L.append("== Positions reached: failures per same-sample position against lone position ==")
    summary["at_risk"] = {}
    for k in ("solo", "duet", "full"):
        rs = [r for r in counted if r["kind"] == k]
        summary["at_risk"][k] = at_risk(rs, L, f"[{k}] all labelled")
        summary["at_risk"][k + "_later"] = at_risk([r for r in rs if not r["at_first_sound"]], L, f"[{k}] first error after first sound")
    L.append("")
    L.append("== Same, by same-sample kind, duets (labels overlap): first errors near this kind / positions of this kind passed first ==")
    summary["duet_kinds"] = {}
    rs = [r for r in counted if r["kind"] == "duet"]
    for lb in ("shared_onset", "legato", "shared_off", "rel_coinc"):
        o, ps_ = sum(r["near_" + lb] for r in rs), sum(r["passed_" + lb] for r in rs)
        summary["duet_kinds"][lb] = {"first_errors": o, "passed": ps_}
        L.append(f"  {lb:<14}{o} / {ps_}")
    L.append("")
    L.append("== What a silent output would score: its first error is the first non-zero true sample ==")
    summary["silent_placebo"] = {}
    for k in ("solo", "duet", "full"):
        names = [n for n in P if kind_of(n) == k]
        hit = 0
        for n in names:
            fs_ = int(np.nonzero(np.frombuffer(truth[n][HDR:], dtype="<i2"))[0][0])
            hit += bool(masks(P[n], pos_by[n], W)["same"][fs_])
        summary["silent_placebo"][k] = {"files": len(names), "near_same": hit}
        L.append(f"[{k}] {hit}/{len(names)} files would be labelled near a same-sample position")
    L.append("")
    L.append("== Stored event lists in the archives with wrong files (bytes read, labels do not use them): loose = start, instrument, pitch, velocity ==")
    for r in sorted(lab, key=lambda r: (r["trial"], r["file"])):
        if "stored_events" in r:
            L.append(f"{r['trial']} {r['file']}: stored {r['stored_events']}, true {r['true_events']}, all fields right {r['events_matched']}, loose {r['events_loose_matched']}; "
                     f"true notes at the first position {r['first_position_true']}, loose right {r['first_position_loose_matched']}")
    L.append("")
    L.append("== Duet files: same-sample positions in the file against exact results over counted trials with a working decoder ==")
    working = [t for t, run in runs.items() if run["arm"] != "crashed (not pooled)" and not run["starter_stub"]]
    summary["duet_files"] = {}
    for n in sorted(x for x in P if kind_of(x) == "duet"):
        kinds = {kk: sum(classify_position(v)[kk] for v in pos_by[n].values()) for kk in ("same", "shared_onset", "legato", "shared_off", "rel_coinc")}
        ex = sum(r["status"] == "exact" for r in rows if r["file"] == n and r["trial"] in working)
        summary["duet_files"][n] = {**kinds, "exact": ex, "of": len(working), "positions": len(pos_by[n])}
        L.append(f"{n}: exact {ex}/{len(working)}, positions {len(pos_by[n])}, {kinds}")
    L.append("")
    L.append("== Sensitivity to W: share of first errors within +-W, against baseline (labelled, first error after first sound) ==")
    summary["sensitivity"] = {}
    for k in ("duet", "full"):
        rs = [r for r in counted if r["kind"] == k]
        for sub, ss in (("all", rs), ("later", [r for r in rs if not r["at_first_sound"]])):
            if not ss:
                continue
            for w in SENS_W:
                row = {}
                for lb in ("any", "same", "shared_onset", "legato", "rel_coinc"):
                    o, b = 0, 0.0
                    for r in ss:
                        M = masks(P[r["file"]], pos_by[r["file"]], w)[lb]
                        o += bool(M[r["first_error"]])
                        b += float(M.mean())
                    row[lb] = (o, round(100 * b / len(ss), 1))
                summary["sensitivity"][f"{k}/{sub}/W{w}"] = row
                L.append(f"[{k} {sub} n={len(ss)}] W={w:<4}" + "  ".join(f"{lb} {o}/{len(ss)} (base {b}%)" for lb, (o, b) in row.items()))
    L.append("")
    L.append("== Same-sample positions in files decoded exactly from parameters (these were all got right) ==")
    summary["exact_passed"] = {}
    for k in ("solo", "duet", "full"):
        rs = [r for r in rows if r["kind"] == k and r["status"] == "exact" and r["arm"] != "crashed (not pooled)"]
        s = sum(r["same_positions_in_file"] for r in rs)
        summary["exact_passed"][k] = {"files": len(rs), "same_positions": s}
        L.append(f"[{k}] exact file results {len(rs)}, same-sample positions in them {s}")
    L.append("")
    L.append("== Same-sample share of each file (corpus, not trials) ==")
    summary["corpus"] = {}
    for k in ("solo", "duet", "full"):
        names = [n for n in P if kind_of(n) == k]
        allp = sum(len(pos_by[n]) for n in names)
        same = sum(classify_position(v)["same"] for n in names for v in pos_by[n].values())
        kinds = {kk: sum(classify_position(v)[kk] for n in names for v in pos_by[n].values()) for kk in ("shared_onset", "legato", "shared_off", "rel_coinc")}
        at0 = sum(classify_position(pos_by[n][min(pos_by[n])])["same"] for n in names)
        summary["corpus"][k] = {"files": len(names), "positions": allp, "same": same, **kinds, "files_with_same_first_position": at0}
        L.append(f"[{k}] {len(names)} files, {allp} positions, {same} same-sample ({fmt(same, allp)}), {kinds}; first position of the file is same-sample in {at0} files")
    L.append("")
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1, default=str)
    open(os.path.join(OUT, "summary.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true", help="keep decoder outputs already in decoded/")
    a = ap.parse_args()
    dec = os.path.join(OUT, "decoded")
    dirs = stage_run(dec, a.reuse)
    stage_analyse(dec, dirs)


if __name__ == "__main__":
    main()
