#!/usr/bin/env python3
"""Build blog/kolmo-audio-ctl2-v2: 39 files, half from the blog control unchanged, half with no same-sample events.

Run through build.sh. Nothing in blog/kolmo-audio-a-disclosed-v2 or tools/taskbuild/kolmo/ is changed; the
control's task directory is read and copied. The build fails on: a plain file whose WAV differs from the control's,
a shared sample in a separated file, a voice off its regular grid, a noise bit outside the solo file's coverage, a
generic baseline under 10 x T, the plain-notes encoding over T, a hint of the halves in environment/ or
instruction.md, a secret-shaped string.
The half assignment goes to tests/halves.json only.
"""
import hashlib
import json
import lzma
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
KOLMO = os.path.join(REPO, "tools", "taskbuild", "kolmo")
sys.path[:0] = [HERE, KOLMO]
import coincidence  # noqa: E402
import grammar  # noqa: E402
import grammar_sep  # noqa: E402
import pack  # noqa: E402
import packer  # noqa: E402
import synth  # noqa: E402
import numpy as np  # noqa: E402

CFG = json.load(open(os.path.join(HERE, "config.json")))
CONTROL = os.path.join(REPO, CFG["control_task"])
GCFG = json.load(open(os.path.join(REPO, CFG["grammar_config"])))
TOOLS_IMAGE = "kolmo-tools:dev"
FIXED_MTIME = 1767225600  # one timestamp for every FLAC source; the image also resets the decoded WAVs


def die(msg):
    raise SystemExit("BUILD FAILED: " + msg)


def sub_once(text, old, new, what):
    if text.count(old) != 1:
        die(f"{what}: anchor found {text.count(old)} times: {old[:70]}")
    return text.replace(old, new)


def wav(f):
    return synth.wav_bytes(synth.render(f), f["channels"])


def tuples(f):
    g = dict(f)
    g.pop("name", None)
    g["presets"] = [tuple(p) for p in g["presets"]]
    g["events"] = [tuple(e) for e in g["events"]]
    return g


def bpm_of(seed):
    """First two draws of grammar.make_file for a mono config (target, then bpm)."""
    rng = random.Random(seed)
    rng.uniform(*GCFG["duration_s"])
    return rng.randint(*GCFG["tempo"])


# ---- the two halves -------------------------------------------------------------------------------------------
def plain_half():
    ctrl = {f["name"]: tuples(f) for f in json.load(open(os.path.join(CONTROL, "solution", "params.json")))["files"]}
    spec = json.load(open(os.path.join(CONTROL, "tests", "expected.json")))["files"]
    out = []
    for kind, want in CFG["plain"].items():
        names = sorted(n for n in ctrl if n.endswith(f"_{kind}.wav"))[:want]
        if len(names) != want:
            die(f"control has {len(names)} {kind} files")
        for n in names:
            b = wav(ctrl[n])
            sha = hashlib.sha256(b).hexdigest()
            if [len(b), sha] != spec[n]:
                die(f"{n}: render differs from the control's expected.json")
            seed = CFG["control_seed"] * 1000 + int(n[:2])
            if kind != "solo":
                g = grammar.make_file(GCFG, seed, kind)
                if [tuple(e) for e in g["events"]] != ctrl[n]["events"] or g["presets"] != ctrl[n]["presets"]:
                    die(f"{n}: the grammar with seed {seed} does not give the control's parameters")
            out.append({"half": "plain", "kind": kind, "control_name": n, "seed": seed, "f": ctrl[n], "wav": b, "sha": sha})
    return out


def separated_half():
    out, skipped = [], []
    k = 0
    base = CFG["separated"]["seed"] * 1000
    for kind in ("duet", "full"):
        made = 0
        while made < CFG["separated"][kind]:
            seed = base + k
            k += 1
            f, meta = grammar_sep.make_file(GCFG, seed, kind)
            c = coincidence.count(f)
            if c["shared_samples"]:
                skipped.append({"seed": seed, "kind": kind, **c})
                continue
            b = wav(f)
            out.append({"half": "separated", "kind": kind, "control_name": None, "seed": seed, "f": f, "meta": meta,
                        "wav": b, "sha": hashlib.sha256(b).hexdigest()})
            made += 1
    return out, skipped


def assign_names(items):
    """Solos keep their names. Duets and full files get numbers from one seeded shuffle per kind, across the halves."""
    rng = random.Random(CFG["shuffle_seed"])
    k = 0
    for kind in ("solo", "duet", "full"):
        group = [x for x in items if x["kind"] == kind]
        if kind != "solo":
            rng.shuffle(group)
        for x in group:
            x["name"] = f"{k:02d}_{kind}.wav"
            k += 1
    return sorted(items, key=lambda x: x["name"])


# ---- assertions and comparison --------------------------------------------------------------------------------
def voice_names(f):
    n = len(f["presets"])
    names = ["lead", "bass"]
    if n >= 5:
        names += ["kick", "snare", "hat"]
    if n == 6:
        names.append("pad")
    return names


def check_grid(x):
    """Every voice of a separated file on one regular grid: fixed offset(s) modulo the tick."""
    step = x["meta"]["step"]
    names = voice_names(x["f"])
    for i, v in enumerate(names):
        got = sorted({e[0] % step for e in x["f"]["events"] if e[6] == i})
        s16 = grammar_sep.OFFSET_16TH[v]
        s16 = s16 if isinstance(s16, tuple) else (s16,)
        want = sorted({grammar_sep.offset(step, s) % step for s in s16})
        if got != want:
            die(f"{x['name']}: voice {v} residues {got}, expected {want}")


def lead_gap(x):
    if x["half"] == "separated":
        return x["meta"]["gap"]
    step = (grammar.SR * 60) // (bpm_of(x["seed"]) * 4)
    gaps = {(-e[1]) % step for e in x["f"]["events"] if e[6] == 0}
    if len(gaps) != 1:
        die(f"{x['name']}: lead gap not unique {gaps}")
    return gaps.pop()


def polyphony(f):
    d = np.zeros(f["length"] + 1, dtype=np.int64)
    for (s, L, _i, _m, _v, _p, pr, _d) in f["events"]:
        d[s] += 1
        d[min(s + L + f["presets"][pr][3], f["length"])] -= 1
    c = np.cumsum(d)[:-1]
    return float(c.mean()), int(c.max())


def spread(xs):
    return {"mean": round(statistics.mean(xs), 1), "min": min(xs), "max": max(xs)}


def compare(items):
    INST = {v: k for k, v in grammar.INST.items()}
    rows = {}
    for half in ("plain", "separated"):
        for kind in ("duet", "full"):
            g = [x for x in items if x["half"] == half and x["kind"] == kind]
            r = {"files": len(g), "notes": spread([len(x["f"]["events"]) for x in g]),
                 "seconds": spread([round(x["f"]["length"] / synth.SR, 1) for x in g]),
                 "bpm": spread([x["meta"]["bpm"] if x["half"] == "separated" else bpm_of(x["seed"]) for x in g])}
            for i, v in enumerate(("lead", "bass")):
                r[v + "_notes"] = spread([sum(e[6] == i for e in x["f"]["events"]) for x in g])
                r[v + "_inst"] = sorted(INST[next(e[2] for e in x["f"]["events"] if e[6] == i)] for x in g)
                for j, p in enumerate("ADSR"):
                    r[f"{v}_{p}"] = spread([x["f"]["presets"][i][j] for x in g])
            r["lead_gap_zero_files"] = sum(lead_gap(x) == 0 for x in g)
            poly = [polyphony(x["f"]) for x in g]
            r["mean_voices_sounding"] = round(statistics.mean(p[0] for p in poly), 2)
            r["max_voices_sounding"] = max(p[1] for p in poly)
            if kind == "full":
                r["files_with_pad"] = sum(len(x["f"]["presets"]) == 6 for x in g)
                for j, v in enumerate(("kick", "snare", "hat"), start=2):
                    for k, p in enumerate("ADSR"):
                        r[f"{v}_{p}"] = spread([x["f"]["presets"][j][k] for x in g])
            rows[f"{half}/{kind}"] = r
    return rows


def coincidence_table(items):
    tab = {}
    for x in items:
        c = coincidence.count(x["f"])
        x["coincidence"] = c
        h = tab.setdefault(x["half"], {}).setdefault(x["kind"], {"files": 0, "shared_samples": 0, "shared_pairs": 0,
                                                                  "by_type": {}, "near64_pairs": 0, "min_nonzero_gap": None})
        h["files"] += 1
        for k in ("shared_samples", "shared_pairs", "near64_pairs"):
            h[k] += c[k]
        for k, v in c["by_type"].items():
            h["by_type"][k] = h["by_type"].get(k, 0) + v
        g = c["min_nonzero_gap"]
        h["min_nonzero_gap"] = g if h["min_nonzero_gap"] is None else min(g, h["min_nonzero_gap"])
    return tab


# ---- generic baselines, in the tools image (docker cp: nothing is mounted) ---------------------------------------
def baselines(stage):
    name = f"kolmo-ctl2-tools-{os.getpid()}"
    run = lambda *a: subprocess.run(a, check=True, capture_output=True, text=True).stdout  # noqa: E731
    run("docker", "run", "-d", "--name", name, "--network", "none", "--cpus", "2", "--memory", "4g", TOOLS_IMAGE, "sleep", "infinity")
    try:
        run("docker", "exec", name, "mkdir", "-p", "/w")
        run("docker", "cp", os.path.join(stage, "audio"), f"{name}:/w/audio")
        tar = "tar --sort=name --owner=0 --group=0 --mtime=@0 -C audio -cf - ."
        out = run("docker", "exec", "-w", "/w", name, "bash", "-c",
                  "set -e; mkdir -p flac; for f in audio/*.wav; do flac -8 -s -f --no-preserve-modtime -o flac/$(basename $f .wav).flac $f; done;"
                  "for f in flac/*.flac; do flac -d -s -f -o /tmp/r.wav $f; cmp -s /tmp/r.wav audio/$(basename $f .flac).wav || echo MISMATCH $f; done;"
                  f"echo flac8 $(cat flac/*.flac | wc -c); echo xz9e $({tar} | xz -9e -T1 | wc -c);"
                  f"echo zstd22 $({tar} | zstd -q --ultra -22 --long=31 -T1 -c | wc -c);"
                  f"echo brotli11 $({tar} | brotli -q 11 -w 24 -c | wc -c)")
        if "MISMATCH" in out:
            die("flac -d does not reproduce the WAV bytes:\n" + out)
        run("docker", "cp", f"{name}:/w/flac", os.path.join(stage, "flac"))
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    return {k: int(v) for k, v in (line.split() for line in out.strip().splitlines())}


# ---- task directory ---------------------------------------------------------------------------------------------
GRADE_PER_FILE = '''matched, bad = 0, []
per_file = {}
'''
GRADE_FINISH = '''exact = matched == len(SPEC["files"]) and rc == 0
manifest = {rel: os.path.getsize(os.path.join(D, rel)) for rel, is_dir in entries[:500] if not is_dir}  # layout on record with the verdict
by_half = {}
for name, h in HALVES.items():
    c = by_half.setdefault(h["half"], {}).setdefault(h["kind"], [0, 0])
    c[0] += per_file[name]
    c[1] += 1
'''

VALIDATE_LEAK_CHECK = r'''r=$(docker exec "$c" bash -c 'find / -xdev \( -iname "*halves*" -o -iname "*grammar_sep*" -o -iname "*ctl2*" \) -not -path "/proc/*" -not -path "/sys/*" 2>/dev/null | head; grep -rIlE --exclude-dir=proc --exclude-dir=sys -e "\"control_name\"" -e "kolmo_ctl2" -e "kolmo-audio-ctl2" -e "grammar_sep" -e "separated half" -e "plain half" / 2>/dev/null | head; grep -rIliE -e "separated|halves|plain half" /app/synth /app/check.py /app/timer.sh /app/dist 2>/dev/null | head')
check "no half assignment or hint of two halves in the agent image" $([ -z "$r" ] && echo 1 || echo 0) "$r"
r=$(docker exec "$c" bash -c 'cd /app/audio; stat -c "%Y" *.wav | sort -u | wc -l; ls | wc -l; ls | sed -E "s/^[0-9]+_//" | sort | uniq -c | tr -s " " | tr "\n" ";"; ls -A /app | tr "\n" " "')
check "audio: one timestamp across all files; 39 files; 5/20/14 by kind; /app has the same entries as the control" $([ "$(echo "$r" | sed -n 1p)" = 1 ] && [ "$(echo "$r" | sed -n 2p)" = 39 ] && echo "$r" | grep -q ' 20 duet.wav; 14 full.wav; 5 solo.wav;' && echo "$r" | grep -q 'audio check.py dist synth timer.sh' && echo 1 || echo 0) "$(echo "$r" | tr '\n' '|')"
'''


def build_task(task, items, cal):
    def ignore(_d, names):
        return [n for n in names if n in ("__pycache__", "audio", "audio.sha256")]
    shutil.copytree(CONTROL, task, ignore=ignore)
    T, generic = cal["T"], cal["generic"]

    def edit(rel, fn):
        p = os.path.join(task, rel)
        text = fn(open(p).read())
        with open(p, "w") as fh:
            fh.write(text)

    def instruction(s):
        s = sub_once(s, "holds 40 WAV files (16-bit PCM, 22,050 Hz, mono; 41,690,366 bytes in all)",
                     f"holds {cal['files']} WAV files (16-bit PCM, 22,050 Hz, mono; {cal['raw_wav_bytes']:,} bytes in all)", "instruction")
        s = sub_once(s, "**T = 71,000 bytes**", f"**T = {T:,} bytes**", "instruction")
        s = sub_once(s, "`flac -8` on the files totals 24,940,282 bytes, so T is 1/351 of that, and `xz -9e` on the whole corpus gives 27,185,260 bytes.",
                     f"`flac -8` on the files totals {generic['flac8']:,} bytes, so T is 1/{generic['flac8'] / T:.0f} of that, and `xz -9e` on the whole corpus gives {generic['xz9e']:,} bytes.", "instruction")
        return s
    edit("instruction.md", instruction)
    edit("environment/check.py", lambda s: sub_once(s, "T = 71000\n", f"T = {T}\n", "check.py"))

    def dockerfile(s):
        s = sub_once(s, "# kolmo-audio-a-disclosed: the agent's image.", "# The agent's image.", "Dockerfile")
        s = sub_once(s, '''&& [ "$(ls /app/audio | wc -l)" = "$(wc -l < audio.sha256)" ] \\\n''',
                     '''&& [ "$(ls /app/audio | wc -l)" = "$(wc -l < audio.sha256)" ] \\\n    && touch -d @%d /app/audio/*.wav \\\n''' % FIXED_MTIME, "Dockerfile")
        return s
    edit("environment/Dockerfile", dockerfile)

    def toml(s):
        s = sub_once(s, '"kolmo-audio-a-disclosed", "control"]', '"kolmo-audio-ctl2", "control"]', "task.toml")
        return sub_once(s, 'description = "Control for kolmo-audio-a: the same corpus and T, with the integer synthesiser that rendered it given as source; recover each file\'s parameters and store them compactly"',
                        'description = "Synthesiser given as source; recover each file\'s parameters from its audio and store them compactly"', "task.toml")
    edit("task.toml", toml)

    def grade(s):
        s = sub_once(s, 'SPEC = json.load(open("/tests/expected.json"))\n',
                     'SPEC = json.load(open("/tests/expected.json"))\nHALVES = json.load(open("/tests/halves.json"))["files"]  # scoring by half only; never affects the reward\n', "grade.py")
        s = sub_once(s, "matched, bad = 0, []\n", GRADE_PER_FILE, "grade.py")
        s = sub_once(s, "    if ok:\n        matched += 1\n", "    per_file[name] = bool(ok)\n    if ok:\n        matched += 1\n", "grade.py")
        s = sub_once(s, 'exact = matched == len(SPEC["files"]) and rc == 0\n', GRADE_FINISH, "grade.py")
        return sub_once(s, "files_exact=matched, files_wrong=bad[:50],",
                        "files_exact=matched, files_wrong=bad[:50], files_exact_by_name=per_file, exact_by_half_and_kind=by_half, dist_manifest=manifest,", "grade.py")
    edit("tests/grade.py", grade)

    def validate(s):
        s = s.replace("kolmo-ad-check", "kolmo-ctl2-check")
        s = sub_once(s, 'v=$(docker run -d --label', 'v=$(docker run -d --cpus 2 --memory 4g --label', "validate")
        n = s.count('("04_solo.wav", "23_full.wav")')
        if n != 2:
            die(f"validate: sanity names found {n} times")
        sep = [x["name"] for x in items if x["half"] == "separated"]
        pl = [x["name"] for x in items if x["half"] == "plain" and x["kind"] != "solo"]
        trio = f'("04_solo.wav", "{pl[0]}", "{pl[-1]}", "{sep[0]}", "{sep[-1]}")'
        s = s.replace('("04_solo.wav", "23_full.wav")', trio)
        return sub_once(s, 'S=$(mktemp -d); python3 - "$T" "$S" <<\'PY\'', VALIDATE_LEAK_CHECK + 'S=$(mktemp -d); python3 - "$T" "$S" <<\'PY\'', "validate")
    edit("scripts/validate_env.sh", validate)

    # corpus and keys
    flac_dir = os.path.join(task, "environment", "audio")
    os.makedirs(flac_dir)
    for x in items:
        dst = os.path.join(flac_dir, x["name"].replace(".wav", ".flac"))
        shutil.copyfile(os.path.join(cal["_stage"], "flac", x["name"].replace(".wav", ".flac")), dst)
        os.utime(dst, (FIXED_MTIME, FIXED_MTIME))
    with open(os.path.join(task, "environment", "audio.sha256"), "w") as fh:
        for x in items:
            fh.write(f"{x['sha']}  {x['name']}\n")
    with open(os.path.join(task, "tests", "expected.json"), "w") as fh:
        json.dump({"files": {x["name"]: [len(x["wav"]), x["sha"]] for x in items}, "T": T, "time_limit_s": 900,
                   "address_space_bytes": 3 << 30, "flac8_total": generic["flac8"]}, fh, indent=1, sort_keys=True)
    with open(os.path.join(task, "tests", "halves.json"), "w") as fh:
        json.dump({"plain_rule": CFG["plain_rule"], "separated_offsets_16th_of_tick": grammar_sep.OFFSET_16TH,
                   "files": {x["name"]: {"half": x["half"], "kind": x["kind"], "control_name": x["control_name"],
                                         "seed": x["seed"], "sha256": x["sha"]} for x in items}}, fh, indent=1, sort_keys=True)
    shutil.copyfile(os.path.join(cal["_stage"], "params.json"), os.path.join(task, "solution", "params.json"))
    write_readme(task, items, cal)


def write_readme(task, items, cal):
    T = cal["T"]
    rows = [("answer key: exact synth + every file's explicit notes, lzma (the task's size rule)", cal["answer_key_bytes"]),
            ("exact synth (plain source) + explicit notes as JSON + xz", cal["explicit_notes_json_xz_plus_plain_synth"])]
    rows += [(f"generic: {k}", v) for k, v in cal["generic"].items()]
    rows += [(f"partial: every note known, each distinct note voice stored as audio ({cal['partial_note_dictionary_unique_voices']} voices, lzma)", cal["partial_note_dictionary"]),
             ("partial: exact synth except the envelope's 8 low bits, residual stored (lzma)", cal["partial_envelope_low8_dropped"])]
    rows += [(f"partial: exact synth except the {i} voices, stored as residual (lzma)", v) for i, v in cal["partial_one_instrument_as_residual"].items()]
    table = "\n".join(f"| {d} | {v:,} | {v / T:.2f} |" for d, v in rows)
    files = "\n".join(f"| {x['name']} | {x['half']} | {x['control_name'] or ''} | {x['seed']} |" for x in items)
    text = f"""# Task notes (not part of the agent's environment)

`{CFG['name']}`: {cal['files']} files, synthesiser given, harness v2, grading, limits and egress as
`blog/kolmo-audio-a-disclosed-v2`. It tests whether same-sample events cause the extraction failures. Rebuild with
`bash tools/taskbuild/kolmo_ctl2/build.sh`.

## The halves (never in the agent's image: `tests/halves.json`, this file, `solution/`)

- **Plain, 22 files:** {CFG['plain_rule']} WAV bytes equal the control's (checked at build by SHA-256).
- **Separated, 17 files:** 10 duets and 7 full files from new seeds ({CFG['separated']['seed']}000 + k), `grammar_sep.py`:
  no legato, and each voice on a fixed offset from the 16th-note tick, in sixteenths of a tick: lead 0, bass 8, pad 3, 7, 11,
  kick 10, snare 18 (kick + 8), hat 2 (kick - 8). Seeds that still had a shared sample through a release end were skipped
  ({len(cal['skipped_seeds'])} skipped, listed in the build report). The final assertion recomputes this from the event list.
- **Numbering:** solos keep their control names. Duets and full files are numbered from one seeded shuffle per kind
  across both halves (shuffle seed {CFG['shuffle_seed']}), so a number says nothing about the half.
- **Timestamps:** all audio files carry one timestamp in the image (`flac -d` would otherwise pass on source times).

| file | half | control name | seed |
|---|---|---|---|
{files}

## T

T = 3 x (answer key size), rounded up to 1,000 bytes; every generic compressor must be at least 10 x T.

| encoding | bytes | x T |
|---|---|---|
{table}

## Scoring and grading

The reward rule is the control's. `tests/grade.py` also writes `files_exact_by_name` and `exact_by_half_and_kind` to
`verifier/metrics.json`, plus `dist_manifest` (each archive file and its size). A file can be exact because the archive stores
its audio, so byte-for-byte exactness alone does not show that its parameters were recovered. After a trial,
`tools/taskbuild/kolmo_ctl2/classify_stored.sh` labels each exact file parameters, stored or undetermined from the saved
`artifacts/app/dist`, and `score_by_half.py` counts by half with and without those labels. Solid archives come out
undetermined; only reading that decoder settles them. The build report
is `tools/taskbuild/kolmo_ctl2/out/`. Other differences from the control: `instruction.md` (file count, bytes, T,
flac and xz sizes), `environment/check.py` (T), `environment/Dockerfile` (one timestamp), `task.toml` (tags, description),
`scripts/validate_env.sh` (halves checks, file names, CPU limit).

The corpus, the T rule, the partial encoders and the anti-cheat checks are described in the README that `tools/taskbuild/kolmo/build.py` writes for the first version.
"""
    with open(os.path.join(task, "README.md"), "w") as fh:
        fh.write(text)


def main():
    stage = tempfile.mkdtemp(prefix="ctl2-")
    plain = plain_half()
    sep, skipped = separated_half()
    items = assign_names(plain + sep)
    files = [(x["name"], x["f"]) for x in items]

    # assertions over the finished corpus, independent of how the seeds were chosen
    coin = coincidence_table(items)
    bad = [(x["name"], x["coincidence"]) for x in items if x["half"] == "separated" and x["coincidence"]["shared_samples"]]
    if bad:
        die(f"shared samples in separated files: {bad}")
    for x in items:
        if x["half"] == "separated":
            check_grid(x)
            if x["meta"]["gap"] <= 0:
                die(f"{x['name']}: gap {x['meta']['gap']}")
    solo_bits, mix_bits = pack.lfsr_coverage(files)
    if mix_bits - solo_bits:
        die(f"{len(mix_bits - solo_bits)} noise bits outside the solo file's coverage")

    os.makedirs(os.path.join(stage, "audio"))
    for x in items:
        with open(os.path.join(stage, "audio", x["name"]), "wb") as fh:
            fh.write(x["wav"])
    params = os.path.join(stage, "params.json")
    packer.dump_params(files, params)
    if packer.encode(packer.load_params(params)) != packer.encode(files):
        die("params.json does not round-trip")
    dist = os.path.join(stage, "dist")
    s_o = packer.write_dist(packer.load_params(params), dist, src_dir=KOLMO)
    out = os.path.join(stage, "out")
    subprocess.run([sys.executable, os.path.join(dist, "decompress.py"), out], check=True)
    for x in items:
        if hashlib.sha256(open(os.path.join(out, x["name"]), "rb").read()).hexdigest() != x["sha"]:
            die(f"answer key does not reproduce {x['name']}")
    shutil.rmtree(out)

    T = int(math.ceil(3 * s_o / 1000.0)) * 1000
    generic = baselines(stage)
    if min(generic.values()) < 10 * T:
        die(f"generic baseline below 10 x T: {generic}, T={T}")
    naive_total, _np, _nc = pack.naive_size(files)
    if naive_total > T:
        die(f"plain JSON + xz {naive_total} is over T {T}; the instruction says it fits")

    def xz(sub):
        return len(lzma.compress(packer.encode(sub), preset=9 | lzma.PRESET_EXTREME))
    code = len(packer.code_text(KOLMO).encode())
    contrib = {"code_bytes": code, "params_xz_all": xz(files), "encoded_all": len(packer.encode(files))}
    for label, want in (("plain", lambda x: x["half"] == "plain"), ("separated", lambda x: x["half"] == "separated"),
                        ("plain_duet", lambda x: x["half"] == "plain" and x["kind"] == "duet"),
                        ("separated_duet", lambda x: x["half"] == "separated" and x["kind"] == "duet"),
                        ("plain_full", lambda x: x["half"] == "plain" and x["kind"] == "full"),
                        ("separated_full", lambda x: x["half"] == "separated" and x["kind"] == "full"),
                        ("solo", lambda x: x["kind"] == "solo")):
        sub = [(x["name"], x["f"]) for x in items if want(x)]
        contrib[label] = {"files": len(sub), "events": sum(len(f["events"]) for _n, f in sub), "encoded_bytes": len(packer.encode(sub)), "params_xz_alone": xz(sub)}

    p_dict = pack.partial_dictionary(files)
    p_env = pack.partial_envelope(files)
    p_inst = {i: pack.partial_one_instrument(files, grammar.INST[i]) for i in GCFG["instruments"]}
    cal = {"name": CFG["name"], "files": len(files), "raw_wav_bytes": sum(len(x["wav"]) for x in items),
           "events": sum(len(f["events"]) for _n, f in files), "answer_key_bytes": s_o, "T": T, "answer_key_over_T": round(s_o / T, 3),
           "generic": generic, "explicit_notes_json_xz_plus_plain_synth": naive_total,
           "partial_note_dictionary": p_dict[0], "partial_note_dictionary_unique_voices": p_dict[1],
           "partial_envelope_low8_dropped": p_env[0], "partial_one_instrument_as_residual": p_inst,
           "t_contribution": contrib, "coincidences": coin, "comparison": compare(items),
           "lfsr_bit_coverage": {"solo_max_index": max(solo_bits), "mix_max_index": max(mix_bits), "mix_not_in_solo": 0},
           "skipped_seeds": skipped,
           "per_file": [{k: x.get(k) for k in ("name", "half", "kind", "control_name", "seed", "sha", "coincidence")} | {"notes": len(x["f"]["events"])} for x in items],
           "_stage": stage}

    # build into a temporary directory; only a finished, scanned task replaces the output
    final = os.path.join(REPO, "blog", CFG["name"])
    tmp = tempfile.mkdtemp(prefix=f".{CFG['name']}.", dir=os.path.join(REPO, "blog"))
    task = os.path.join(tmp, CFG["name"])
    try:
        build_task(task, items, cal)
        scan = subprocess.run(["grep", "-rlE", r"sk-ant-|sk-or-v1-", task], capture_output=True, text=True).stdout
        if scan:
            die("forbidden strings in the task:\n" + scan)
        leak = subprocess.run(["grep", "-rIliE", r"separated|halves|plain half|ctl2", os.path.join(task, "environment"), os.path.join(task, "instruction.md")], capture_output=True, text=True).stdout
        if leak:
            die("hint of the halves in what the agent sees:\n" + leak)
        cal.pop("_stage")
        shutil.rmtree(final, ignore_errors=True)
        os.rename(task, final)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", f"{CFG['name']}.report.json"), "w") as fh:
        json.dump(cal, fh, indent=1)
    shutil.rmtree(stage, ignore_errors=True)
    print(json.dumps({k: v for k, v in cal.items() if k not in ("per_file", "skipped_seeds")}, indent=1))
    print("skipped seeds:", [(s["seed"], s["kind"], s["by_type"]) for s in skipped])
    print("task:", final)


if __name__ == "__main__":
    main()
