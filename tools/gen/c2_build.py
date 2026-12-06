#!/usr/bin/env python3
"""Build the intro-vs-outro corpora (25 Nov 2026): blog/kolmo-audio-ctl2-v2-c2a and -c2b.

Same 39 files as blog/kolmo-audio-ctl2-v2 and the same note events, regenerated from the README seeds with
tools/taskbuild/kolmo/grammar.py and tools/taskbuild/kolmo_ctl2/grammar_sep.py (asserted equal to the task's
solution/params.json). Each duet and full file gets one isolated note per preset at its start (intro) or its end
(outro); the rule is c2_config.json's "rule". Build c2a puts set X at intro and set Y at outro, c2b swaps them.
Everything the agent sees is the ctl2 task's, except the audio and the numbers in instruction.md and check.py.

    bash tools/gen/build.sh            # both builds, into blog/ (needs docker and the kolmo-tools:dev image)
    bash tools/gen/build.sh --out DIR  # into DIR instead (the determinism check uses this)

The build fails on: a regenerated file that differs from the ctl2 parameters, a music part whose samples differ
from the ctl2 file (shifted for intro), an isolated note that overlaps anything, a change in same-sample events,
a separated voice off its grid, a noise bit outside the solo file's coverage, an isolated note whose brute-force
ambiguity class (over the grammar's tuples and over the product of all values, R included) is larger than the
file's render-equivalence class, the answer key not reproducing a file, T differing between the builds, a generic
baseline under 10 x T, the plain-notes encoding over T, or a hint of the condition in what the agent sees.
Report: tools/gen/out/<task>.report.json (labels of every preset in the ctl2 file and in both builds).
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
KOLMO = os.path.join(REPO, "tools", "taskbuild", "kolmo")
CTL2 = os.path.join(REPO, "tools", "taskbuild", "kolmo_ctl2")
sys.path[:0] = [HERE, CTL2, KOLMO]
import coincidence  # noqa: E402
import grammar  # noqa: E402
import grammar_sep  # noqa: E402
import labels  # noqa: E402
import pack  # noqa: E402
import packer  # noqa: E402
import synth  # noqa: E402
import numpy as np  # noqa: E402

_spec = importlib.util.spec_from_file_location("ctl2_build", os.path.join(CTL2, "build.py"))
ctl2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ctl2)  # helpers only: baselines(), sub_once(), wav(), bpm_of(); main() is not run
die, sub_once = ctl2.die, ctl2.sub_once

CFG = json.load(open(os.path.join(HERE, "c2_config.json")))
SRC = os.path.join(REPO, CFG["source_task"])
GCFG = ctl2.GCFG
H, G = CFG["hold_after_decay"], CFG["gap"]


def log(*a):
    print(*a, flush=True)


# ---- the ctl2 corpus, regenerated from its seeds ------------------------------------------------------------------
def ctl2_corpus():
    params = {f["name"]: ctl2.tuples(f) for f in json.load(open(os.path.join(SRC, "solution", "params.json")))["files"]}
    halves = json.load(open(os.path.join(SRC, "tests", "halves.json")))["files"]
    spec = json.load(open(os.path.join(SRC, "tests", "expected.json")))["files"]
    solos = dict(grammar.corpus(GCFG)[:5])
    items = []
    for name in sorted(params):
        h = halves[name]
        if h["kind"] == "solo":
            f, step = solos[h["control_name"]], None
        elif h["half"] == "plain":
            f, step = grammar.make_file(GCFG, h["seed"], h["kind"]), (grammar.SR * 60) // (ctl2.bpm_of(h["seed"]) * 4)
        else:
            f, meta = grammar_sep.make_file(GCFG, h["seed"], h["kind"])
            step = meta["step"]
        f = ctl2.tuples(f)
        if f != params[name]:
            die(f"{name}: seed {h['seed']} does not regenerate the ctl2 parameters")
        b = ctl2.wav(f)
        if [len(b), hashlib.sha256(b).hexdigest()] != spec[name]:
            die(f"{name}: render differs from the ctl2 expected.json")
        items.append({"name": name, "half": h["half"], "kind": h["kind"], "seed": h["seed"], "step": step, "f": f, "wav": b})
    return items


def assign_sets(items):
    """Split every (half, kind) stratum of duets and full files in two with one seeded generator."""
    rng = random.Random(CFG["set_seed"])
    strata = {}
    for x in items:
        if x["kind"] != "solo":
            strata.setdefault((x["half"], x["kind"]), []).append(x)
    odd = sorted(k for k, v in strata.items() if len(v) % 2)
    if len(odd) % 2:
        die(f"odd strata {odd}: the two sets cannot have equal size")
    rng.shuffle(odd)
    extra_to_x = set(odd[: len(odd) // 2])
    for key in sorted(strata):
        group = sorted(strata[key], key=lambda x: x["name"])
        rng.shuffle(group)
        nx = len(group) // 2 + (1 if key in extra_to_x else 0)
        for i, x in enumerate(group):
            x["set"] = "X" if i < nx else "Y"
    for x in items:
        x.setdefault("set", None)
    nx = sum(x["set"] == "X" for x in items)
    if nx != sum(x["set"] == "Y" for x in items):
        die("sets X and Y differ in size")


# ---- isolated notes -------------------------------------------------------------------------------------------------
def isolated_notes(f):
    """One note per preset (preset order): (preset index, event tuple with start 0)."""
    out = []
    for pi, (A, D, S, R, *_r) in enumerate(f["presets"]):
        evs = [e for e in f["events"] if e[6] == pi]
        ref = max(evs, key=lambda e: (e[4], -e[0]))  # loudest, earliest on ties
        if S > 0:
            L = A + D + H
        else:
            lens = {e[1] for e in evs}
            if len(lens) != 1:
                die(f"S = 0 preset {pi} has note lengths {sorted(lens)}")
            L = lens.pop()
        out.append((pi, (0, L, ref[2], ref[3], ref[4], ref[5], pi, ref[7])))
    return out


def with_isolated(x, position):
    f0 = x["f"]
    notes = isolated_notes(f0)
    f = copy.deepcopy(f0)
    music_end = max(s + L + f0["presets"][p][3] for (s, L, _i, _m, _v, _pa, p, _d) in f0["events"])
    if f0["length"] != music_end + 2000:
        die(f"{x['name']}: length is not music end + 2000")
    iso, t = [], G
    if position == "outro":
        t = music_end + G
    for pi, e in notes:
        iso.append((t,) + e[1:])
        t += e[1] + f0["presets"][pi][3] + G
    if position == "intro":
        shift = -(-t // x["step"]) * x["step"]  # music starts on a whole tick, at least G after the last release end
        f["events"] = [(ev[0] + shift,) + tuple(ev[1:]) for ev in f0["events"]]
        f["length"] = f0["length"] + shift
    else:
        shift = 0
        f["length"] = t - G + 2000
    f["events"] = sorted(f["events"] + iso)
    iso_idx = {e[6]: f["events"].index(e) for e in iso}
    return f, {"position": position, "shift": shift, "isolated": [list(e) for e in iso], "iso_idx": iso_idx}


def check_file(x, f, meta):
    name, f0 = x["name"], x["f"]
    iso = set(tuple(e) for e in meta["isolated"])
    music = [e for e in f["events"] if e not in iso]
    if music != sorted((ev[0] + meta["shift"],) + tuple(ev[1:]) for ev in f0["events"]):
        die(f"{name}: music events are not the ctl2 events shifted by {meta['shift']}")
    for pi, k in meta["iso_idx"].items():
        if not labels.is_alone(f, k):
            die(f"{name}: isolated note of preset {pi} overlaps another event")
        s, e = labels.support(f, f["events"][k])
        for j, g in enumerate(f["events"]):
            if j != k:
                gs, ge = labels.support(f, g)
                if not (ge + G <= s or gs >= e + G):
                    die(f"{name}: isolated note of preset {pi} is closer than {G} samples to event {j}")
    pcm = synth.render(f)
    hm = dict(f, events=music)
    hi = dict(f, events=sorted(iso))
    pm, pi_ = synth.render(hm).astype(np.int64), synth.render(hi).astype(np.int64)
    if ((pm != 0) & (pi_ != 0)).any() or not np.array_equal(pcm.astype(np.int64), pm + pi_):
        die(f"{name}: the music and the isolated notes are not disjoint in time")
    p0 = synth.render(f0)
    sh = meta["shift"]
    if not np.array_equal(pm[sh:sh + len(p0)], p0.astype(np.int64)) or pm[:sh].any() or pm[sh + len(p0):].any():
        die(f"{name}: the music part's samples differ from the ctl2 file")
    c0, c1 = coincidence.count(f0), coincidence.count(f)
    for k in ("shared_samples", "shared_pairs", "near64_pairs", "by_type"):
        if c0[k] != c1[k]:
            die(f"{name}: {k} changed from {c0[k]} to {c1[k]}")
    if x["half"] == "separated":
        g = dict(f, events=[(ev[0] - sh,) + tuple(ev[1:]) for ev in music])
        ctl2.check_grid({"name": name, "f": g, "meta": {"step": x["step"]}})
    return pcm, c1


def label_summary(lab, iso):
    rows = []
    for r in lab:
        row = {"preset": r["preset"], "inst": r["inst"], "true": r["true"], "notes": r["notes"]}
        for v in labels.VOCABS:
            row[v] = {"file_class": len(r[v]["file"]), "note_class": None if r[v]["note"] is None else len(r[v]["note"]),
                      "file_members": r[v]["file"] if len(r[v]["file"]) > 1 else None}
        rows.append(row)
    return rows


# ---- task directory -------------------------------------------------------------------------------------------------
GRADE_POS = '''by_position = {}
for name, h in HALVES.items():
    c = by_position.setdefault(h.get("position") or "none", {}).setdefault(h["kind"], [0, 0])
    c[0] += per_file[name]
    c[1] += 1
'''


def build_task(task, name, items, cal, stage):
    def ignore(_d, names):
        return [n for n in names if n in ("__pycache__", "audio", "audio.sha256")]
    shutil.copytree(SRC, task, ignore=ignore)
    src_expected = json.load(open(os.path.join(SRC, "tests", "expected.json")))
    T, generic = cal["T"], cal["generic"]
    src_report = json.load(open(os.path.join(CTL2, "out", "kolmo-audio-ctl2-v2.report.json")))

    def edit(rel, fn):
        p = os.path.join(task, rel)
        text = fn(open(p).read())
        with open(p, "w") as fh:
            fh.write(text)

    def instruction(s):
        s = sub_once(s, f"holds 39 WAV files (16-bit PCM, 22,050 Hz, mono; {src_report['raw_wav_bytes']:,} bytes in all)",
                     f"holds 39 WAV files (16-bit PCM, 22,050 Hz, mono; {cal['raw_wav_bytes']:,} bytes in all)", "instruction")
        s = sub_once(s, f"**T = {src_expected['T']:,} bytes**", f"**T = {T:,} bytes**", "instruction")
        g0 = src_report["generic"]
        s = sub_once(s, f"`flac -8` on the files totals {g0['flac8']:,} bytes, so T is 1/{g0['flac8'] / src_expected['T']:.0f} of that, and `xz -9e` on the whole corpus gives {g0['xz9e']:,} bytes.",
                     f"`flac -8` on the files totals {generic['flac8']:,} bytes, so T is 1/{generic['flac8'] / T:.0f} of that, and `xz -9e` on the whole corpus gives {generic['xz9e']:,} bytes.", "instruction")
        return s
    edit("instruction.md", instruction)
    edit("environment/check.py", lambda s: sub_once(s, f"T = {src_expected['T']}\n", f"T = {T}\n", "check.py"))
    tag = name.rsplit("-", 1)[1]
    edit("task.toml", lambda s: sub_once(s, '"kolmo-audio-ctl2", "control"]', f'"kolmo-audio-ctl2", "control", "arm-{tag}"]', "task.toml"))

    def grade(s):
        s = sub_once(s, "reward = 1 if exact and size <= SPEC[\"T\"] else 0\n", GRADE_POS + "reward = 1 if exact and size <= SPEC[\"T\"] else 0\n", "grade.py")
        return sub_once(s, "exact_by_half_and_kind=by_half,", "exact_by_half_and_kind=by_half, exact_by_position_and_kind=by_position,", "grade.py")
    edit("tests/grade.py", grade)

    flac_dir = os.path.join(task, "environment", "audio")
    os.makedirs(flac_dir)
    for x in items:
        stem = x["name"].replace(".wav", ".flac")
        shutil.copyfile(os.path.join(stage, "flac", stem), os.path.join(flac_dir, stem))
        os.utime(os.path.join(flac_dir, stem), (ctl2.FIXED_MTIME, ctl2.FIXED_MTIME))
    with open(os.path.join(task, "environment", "audio.sha256"), "w") as fh:
        for x in items:
            fh.write(f"{x['sha']}  {x['name']}\n")
    with open(os.path.join(task, "tests", "expected.json"), "w") as fh:
        json.dump({"files": {x["name"]: [len(x["wav2"]), x["sha"]] for x in items}, "T": T, "time_limit_s": 900,
                   "address_space_bytes": 3 << 30, "flac8_total": generic["flac8"]}, fh, indent=1, sort_keys=True)
    src_halves = json.load(open(os.path.join(SRC, "tests", "halves.json")))
    hv = {"plain_rule": src_halves["plain_rule"], "separated_offsets_16th_of_tick": src_halves["separated_offsets_16th_of_tick"],
          "isolated_note_rule": CFG["rule"], "build": name, "sets": CFG["builds"][name],
          "files": {}}
    for x in items:
        h = dict(src_halves["files"][x["name"]])
        h.update(sha256=x["sha"], ctl2_sha256=src_halves["files"][x["name"]]["sha256"], set=x["set"], position=x["meta"]["position"] if x["meta"] else None,
                 music_shift=x["meta"]["shift"] if x["meta"] else 0, isolated_notes=x["meta"]["isolated"] if x["meta"] else [])
        hv["files"][x["name"]] = h
    with open(os.path.join(task, "tests", "halves.json"), "w") as fh:
        json.dump(hv, fh, indent=1, sort_keys=True)
    packer.dump_params([(x["name"], x["f2"]) for x in items], os.path.join(task, "solution", "params.json"))
    write_readme(task, name, items, cal)


def write_readme(task, name, items, cal):
    T = cal["T"]
    rows = "\n".join(f"| {x['name']} | {x['half']} | {x['set'] or ''} | {x['meta']['position'] if x['meta'] else ''} | {len(x['meta']['isolated']) if x['meta'] else 0} | "
                     f"{len(x['wav']) // 2 - 22:,} | {len(x['wav2']) // 2 - 22:,} |" for x in items)
    other = [b for b in CFG["builds"] if b != name][0]
    text = f"""# Task notes (not part of the agent's environment)

`{name}`: the clean-note build, made by
`bash tools/gen/build.sh` from `{CFG['source_task']}` (paired build: `{other}`). Rule, verbatim from
`tools/gen/c2_config.json`:

> {CFG['rule']}

Sets: X at **{CFG['builds'][name]['X']}**, Y at **{CFG['builds'][name]['Y']}** (set seed {CFG['set_seed']}; hold after decay
{H} samples, gap {G} samples). Never in the agent's image: `tests/halves.json` (half, set, position, shift, isolated
notes per file), this file, `solution/`.

What the agent sees differs from `{CFG['source_task']}` only in the audio (39 files, same names; the 5 solos are
byte-identical) and in the numbers of `instruction.md` and `environment/check.py`: total bytes
{cal['raw_wav_bytes']:,} (ctl2: {cal['ctl2_raw_wav_bytes']:,}), T = {T:,} (ctl2: {cal['ctl2_T']:,}), flac and xz sizes. The files are longer;
the instruction states only the total. `tests/grade.py` also writes `exact_by_position_and_kind`. The reward rule is
unchanged.

| file | half | set | position | isolated notes | samples (ctl2) | samples (this build) |
|---|---|---|---|---|---|---|
{rows}

Each file's music part is sample-identical to its ctl2 file (shifted by a whole number of ticks for intro), and its
same-sample event counts are unchanged; both are build assertions. Every isolated note identifies its preset up to
render equivalence over the whole file, over the grammar's 801 envelope tuples and over all 7,040 value combinations,
p1 included for square presets (build assertion; the classes are in the build report).

| encoding | bytes | x T |
|---|---|---|
| answer key: exact synth + every file's explicit notes, lzma | {cal['answer_key_bytes']:,} | {cal['answer_key_bytes'] / T:.2f} |
| exact synth (plain source) + explicit notes as JSON + xz | {cal['explicit_notes_json_xz_plus_plain_synth']:,} | {cal['explicit_notes_json_xz_plus_plain_synth'] / T:.2f} |
""" + "".join(f"| generic: {k} | {v:,} | {v / T:.2f} |\n" for k, v in cal["generic"].items()) + """
Build report: `tools/gen/out/""" + name + """.report.json`. QA: `bash tools/gen/qa.sh` (schema, determinism, oracle
round trip, no-op fails).
"""
    with open(os.path.join(task, "README.md"), "w") as fh:
        fh.write(text)


# ---- main -------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(REPO, "blog"), help="directory to write the task dirs into")
    ap.add_argument("--report-dir", default=os.path.join(HERE, "out"))
    ap.add_argument("--skip-ctl2-labels", action="store_true", help="skip the (slower) labels of the unmodified ctl2 files")
    args = ap.parse_args()
    t0 = time.time()
    base = ctl2_corpus()
    assign_sets(base)
    log(f"ctl2 corpus regenerated from seeds: {len(base)} files ({time.time() - t0:.0f} s)")

    ctl2_labels = {}
    if not args.skip_ctl2_labels:
        for x in base:
            ctl2_labels[x["name"]] = label_summary(labels.labels(x["f"]), {})
        log(f"labels of the ctl2 files done ({time.time() - t0:.0f} s)")

    builds = {}
    for name, pos in CFG["builds"].items():
        items = []
        for x in base:
            y = dict(x)
            if x["kind"] == "solo":
                y.update(f2=x["f"], wav2=x["wav"], meta=None, coincidence=coincidence.count(x["f"]), labels=None)
            else:
                f2, meta = with_isolated(x, pos[x["set"]])
                pcm, coin = check_file(x, f2, meta)
                lab = labels.labels(f2, iso=meta["iso_idx"])
                for r in lab:
                    for v in labels.VOCABS:
                        if r[v]["note"] != r[v]["file"]:
                            die(f"{name} {x['name']} preset {r['preset']}: isolated note leaves {len(r[v]['note'])} {v} candidates, "
                                f"the file {len(r[v]['file'])}")
                y.update(f2=f2, wav2=synth.wav_bytes(pcm, 1), meta=meta, coincidence=coin, labels=label_summary(lab, meta["iso_idx"]))
            y["sha"] = hashlib.sha256(y["wav2"]).hexdigest()
            items.append(y)
        files = [(y["name"], y["f2"]) for y in items]
        solo_bits, mix_bits = pack.lfsr_coverage(files)
        if mix_bits - solo_bits:
            die(f"{name}: {len(mix_bits - solo_bits)} noise bits outside the solo file's coverage")
        builds[name] = items
        log(f"{name}: files built and checked ({time.time() - t0:.0f} s)")

    # answer keys and T, per build; one T for both
    cals, stages = {}, {}
    for name, items in builds.items():
        stage = tempfile.mkdtemp(prefix="c2-")
        stages[name] = stage
        files = [(y["name"], y["f2"]) for y in items]
        os.makedirs(os.path.join(stage, "audio"))
        for y in items:
            with open(os.path.join(stage, "audio", y["name"]), "wb") as fh:
                fh.write(y["wav2"])
        params = os.path.join(stage, "params.json")
        packer.dump_params(files, params)
        if packer.encode(packer.load_params(params)) != packer.encode(files):
            die(f"{name}: params.json does not round-trip")
        dist = os.path.join(stage, "dist")
        s_o = packer.write_dist(packer.load_params(params), dist, src_dir=KOLMO)
        out = os.path.join(stage, "out")
        subprocess.run([sys.executable, os.path.join(dist, "decompress.py"), out], check=True)
        for y in items:
            if hashlib.sha256(open(os.path.join(out, y["name"]), "rb").read()).hexdigest() != y["sha"]:
                die(f"{name}: answer key does not reproduce {y['name']}")
        shutil.rmtree(out)
        cals[name] = {"answer_key_bytes": s_o, "T": int(math.ceil(3 * s_o / 1000.0)) * 1000}
    Ts = {c["T"] for c in cals.values()}
    if len(Ts) != 1:
        die(f"T differs between the builds: { {n: c['T'] for n, c in cals.items()} }")
    T = Ts.pop()
    src_expected = json.load(open(os.path.join(SRC, "tests", "expected.json")))
    src_report = json.load(open(os.path.join(CTL2, "out", "kolmo-audio-ctl2-v2.report.json")))
    for name, items in builds.items():
        files = [(y["name"], y["f2"]) for y in items]
        cal = cals[name]
        cal.update(name=name, T=T, files=len(files), raw_wav_bytes=sum(len(y["wav2"]) for y in items),
                   ctl2_raw_wav_bytes=src_report["raw_wav_bytes"], ctl2_T=src_expected["T"],
                   events=sum(len(f["events"]) for _n, f in files), generic=ctl2.baselines(stages[name]))
        if min(cal["generic"].values()) < 10 * T:
            die(f"{name}: generic baseline below 10 x T: {cal['generic']}, T={T}")
        naive_total, _np, _nc = pack.naive_size(files)
        if naive_total > T:
            die(f"{name}: plain JSON + xz {naive_total} is over T {T}; the instruction says it fits")
        cal["explicit_notes_json_xz_plus_plain_synth"] = naive_total
        log(f"{name}: T = {T}, generic baselines done ({time.time() - t0:.0f} s)")

    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.report_dir, exist_ok=True)
    for name, items in builds.items():
        cal = cals[name]
        final = os.path.join(args.out, name)
        tmp = tempfile.mkdtemp(prefix=f".{name}.", dir=args.out)
        task = os.path.join(tmp, name)
        try:
            build_task(task, name, items, cal, stages[name])
            scan = subprocess.run(["grep", "-rlE", r"sk-ant-|sk-or-v1-", task], capture_output=True, text=True).stdout
            if scan:
                die("forbidden strings in the task:\n" + scan)
            leak = subprocess.run(["grep", "-rIliE", "--exclude=audio.sha256", r"intro|outro|c2a|c2b|separated|halves|plain half|ctl2",
                                   os.path.join(task, "environment"), os.path.join(task, "instruction.md")], capture_output=True, text=True).stdout
            # audio.sha256 is hex digests (which can spell c2a) and names only
            if not all(re.fullmatch(r"[0-9a-f]{64}  [0-9]{2}_(solo|duet|full)\.wav", line) for line in open(os.path.join(task, "environment", "audio.sha256")).read().splitlines()):
                leak += "environment/audio.sha256 holds more than digests and names\n"
            if leak:
                die("hint of the condition in what the agent sees:\n" + leak)
            shutil.rmtree(final, ignore_errors=True)
            os.rename(task, final)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        report = dict(cal, rule=CFG["rule"], config=CFG,
                      per_file=[{"name": y["name"], "half": y["half"], "kind": y["kind"], "seed": y["seed"], "set": y["set"],
                                 "position": y["meta"]["position"] if y["meta"] else None,
                                 "shift": y["meta"]["shift"] if y["meta"] else 0,
                                 "samples_ctl2": len(y["wav"]) // 2 - 22, "samples": len(y["wav2"]) // 2 - 22, "sha256": y["sha"],
                                 "isolated_notes": y["meta"]["isolated"] if y["meta"] else [],
                                 "coincidence": y["coincidence"], "labels": y["labels"],
                                 "labels_ctl2": ctl2_labels.get(y["name"])} for y in items])
        with open(os.path.join(args.report_dir, f"{name}.report.json"), "w") as fh:
            json.dump(report, fh, indent=1, sort_keys=True)
        log(f"task: {final}")
    for s in stages.values():
        shutil.rmtree(s, ignore_errors=True)
    log(json.dumps({n: {k: v for k, v in c.items() if k != "name"} for n, c in cals.items()}, indent=1))
    log(f"done ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
