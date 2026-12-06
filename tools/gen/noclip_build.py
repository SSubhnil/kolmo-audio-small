#!/usr/bin/env python3
"""Build the clip-free control of the presets task (29 Nov 2026):
blog/kolmo-audio-ctl2-v2-presets-noclip-orp, from blog/kolmo-audio-ctl2-v2-presets-orp (the task GLM-5.3-Flash's three
presets trials ran on, novita/fp8 pin).

Only the 14 full files change. In each, every note velocity is scaled by the same factor k/1000, vel' = max(1, vel*k//1000),
with k the largest integer such that the unclipped mix stays inside int16, so no sample is clipped. Start, length,
instrument, MIDI, pan, preset index and detune of every event are unchanged, and so are the presets. Solos and duets
are byte-identical. Everything the agent sees is the source task's except the audio and the flac/xz sizes in
instruction.md; T is kept.

    taskset -c 0,1 uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/gen/noclip_build.py

Fails on: a source file that does not render to its expected.json digest, a changed field other than velocity, a
clipped sample after scaling, a solo or duet that changes, the answer key not reproducing a file or exceeding T, the
plain-notes encoding over T, or a generic baseline under 10 x T. Report: tools/gen/out/<task>.report.json.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
KOLMO = os.path.join(REPO, "tools", "taskbuild", "kolmo")
CTL2 = os.path.join(REPO, "tools", "taskbuild", "kolmo_ctl2")
sys.path[:0] = [HERE, CTL2, KOLMO]
import pack  # noqa: E402
import packer  # noqa: E402
import synth  # noqa: E402
import numpy as np  # noqa: E402

_spec = importlib.util.spec_from_file_location("ctl2_build", os.path.join(CTL2, "build.py"))
ctl2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ctl2)  # helpers only: baselines(), sub_once(), die()
die, sub_once = ctl2.die, ctl2.sub_once

SRC = os.path.join(REPO, "blog", "kolmo-audio-ctl2-v2-presets-orp")
NAME = "kolmo-audio-ctl2-v2-presets-noclip-orp"  # ends in -orp: uses the -orp inspector
OUT = os.path.join(REPO, "blog", NAME)
VEL = 4  # event tuple: (start, length, inst, midi, vel, pan, preset, detune)


def raw_mix(f):
    """synth.render without the final clip (mono): the int64 mix."""
    N = f["length"]
    mix = np.zeros(N, dtype=np.int64)
    cache = {}
    for (start, length, inst, midi, vel, pan, preset, detune) in f["events"]:
        R = f["presets"][preset][3]
        n = min(length + R, N - start) if inst != 6 else min(synth.len_kit(f, midi), N - start)
        if n <= 0:
            continue
        mix[start:start + n] += (synth.voice(f, inst, midi, n, length, preset, detune, cache) * vel) >> 7
    assert f["channels"] == 1 and not f.get("echo")
    return mix


def scaled(f, k):
    return dict(f, events=[e[:VEL] + [max(1, e[VEL] * k // 1000)] + e[VEL + 1:] for e in f["events"]])


def clipped(f):
    m = raw_mix(f)
    return int(np.sum((m < -32768) | (m > 32767)))


def main():
    expected = json.load(open(os.path.join(SRC, "tests", "expected.json")))
    files = packer.load_params(os.path.join(SRC, "solution", "params.json"))
    items, report = [], []
    for name, f in files:
        wav = synth.wav_bytes(synth.render(f), 1)
        if [len(wav), hashlib.sha256(wav).hexdigest()] != expected["files"][name]:
            die(f"{name}: source params do not render to expected.json")
        if "full" not in name:
            items.append((name, f, wav))
            continue
        c0 = clipped(f)
        lo, hi = 0, 1000  # largest k with no clipped sample
        while hi - lo > 1:
            mid = (lo + hi) // 2
            (lo, hi) = (mid, hi) if clipped(scaled(f, mid)) == 0 else (lo, mid)
        k = lo
        g = scaled(f, k)
        for a, b in zip(f["events"], g["events"]):
            if a[:VEL] + a[VEL + 1:] != b[:VEL] + b[VEL + 1:]:
                die(f"{name}: a field other than velocity changed")
        if clipped(g) or g["presets"] != f["presets"]:
            die(f"{name}: still clipped or presets changed")
        m = raw_mix(g)
        wav2 = synth.wav_bytes(synth.render(g), 1)
        items.append((name, g, wav2))
        vel0, vel1 = [e[VEL] for e in f["events"]], [e[VEL] for e in g["events"]]
        report.append(dict(name=name, clipped_before=c0, k_per_mille=k, peak_after=int(np.abs(m).max()), events=len(f["events"]),
                           velocities_changed=sum(a != b for a, b in zip(vel0, vel1)), raised_to_1=sum(1 for v in vel0 if v * k // 1000 < 1),
                           vel_range_before=[min(vel0), max(vel0)], vel_range_after=[min(vel1), max(vel1)],
                           distinct_vel_before=len(set(vel0)), distinct_vel_after=len(set(vel1))))
        print(json.dumps(report[-1]), flush=True)

    stage = tempfile.mkdtemp(prefix="noclip-")
    try:
        os.makedirs(os.path.join(stage, "audio"))
        for name, _f, wav in items:
            open(os.path.join(stage, "audio", name), "wb").write(wav)
        T = expected["T"]
        params = os.path.join(stage, "params.json")
        packer.dump_params([(n, f) for n, f, _w in items], params)
        dist = os.path.join(stage, "dist")
        key = packer.write_dist(packer.load_params(params), dist, src_dir=KOLMO)
        out = os.path.join(stage, "out")
        subprocess.run([sys.executable, os.path.join(dist, "decompress.py"), out], check=True)
        for name, _f, wav in items:
            if open(os.path.join(out, name), "rb").read() != wav:
                die(f"answer key does not reproduce {name}")
        if key > T:
            die(f"answer key {key} over T {T}")
        naive, _a, _b = pack.naive_size([(n, f) for n, f, _w in items])
        if naive > T:
            die(f"plain JSON + xz {naive} over T {T}")
        generic = ctl2.baselines(stage)
        if min(generic.values()) < 10 * T:
            die(f"generic baseline below 10 x T: {generic}")

        tmp = tempfile.mkdtemp(prefix=f".{NAME}.", dir=os.path.dirname(OUT))
        task = os.path.join(tmp, NAME)
        shutil.copytree(SRC, task, ignore=lambda _d, ns: [n for n in ns if n in ("__pycache__", "audio", "audio.sha256")])

        def edit(rel, fn):
            p = os.path.join(task, rel)
            text = fn(open(p).read())
            open(p, "w").write(text)

        src_rep = json.load(open(os.path.join(CTL2, "out", "kolmo-audio-ctl2-v2.report.json")))["generic"]
        edit("instruction.md", lambda s: sub_once(
            s, f"`flac -8` on the files totals {src_rep['flac8']:,} bytes, so T is 1/{src_rep['flac8'] / T:.0f} of that, and `xz -9e` on the whole corpus gives {src_rep['xz9e']:,} bytes.",
            f"`flac -8` on the files totals {generic['flac8']:,} bytes, so T is 1/{generic['flac8'] / T:.0f} of that, and `xz -9e` on the whole corpus gives {generic['xz9e']:,} bytes.", "instruction"))
        edit("task.toml", lambda s: sub_once(s, '"arm-presets"]', '"arm-presets", "arm-noclip"]', "task.toml"))
        flac_dir = os.path.join(task, "environment", "audio")
        os.makedirs(flac_dir)
        for name, _f, _w in items:
            stem = name.replace(".wav", ".flac")
            shutil.copyfile(os.path.join(stage, "flac", stem), os.path.join(flac_dir, stem))
            os.utime(os.path.join(flac_dir, stem), (ctl2.FIXED_MTIME, ctl2.FIXED_MTIME))
        shas = {name: hashlib.sha256(wav).hexdigest() for name, _f, wav in items}
        open(os.path.join(task, "environment", "audio.sha256"), "w").write("".join(f"{shas[n]}  {n}\n" for n, _f, _w in items))
        json.dump(dict(expected, files={n: [len(w), shas[n]] for n, _f, w in items}, flac8_total=generic["flac8"]),
                  open(os.path.join(task, "tests", "expected.json"), "w"), indent=1, sort_keys=True)
        hv = json.load(open(os.path.join(SRC, "tests", "halves.json")))
        for n in hv["files"]:
            hv["files"][n].update(sha256=shas[n], presets_orp_sha256=hv["files"][n]["sha256"])
        hv["noclip_rule"] = "full files only: vel' = max(1, vel*k//1000), k the largest integer with no clipped sample"
        json.dump(hv, open(os.path.join(task, "tests", "halves.json"), "w"), indent=1, sort_keys=True)
        shutil.copyfile(params, os.path.join(task, "solution", "params.json"))
        with open(os.path.join(task, "README.md"), "a") as fh:
            fh.write(f"\n## Clip-free control (`tools/gen/noclip_build.py`)\n\nSame as `kolmo-audio-ctl2-v2-presets-orp` except the 14 full files: every note velocity in a full file is scaled by "
                     f"k/1000 (k per file, the largest with no clipped sample; {min(r['k_per_mille'] for r in report)}-{max(r['k_per_mille'] for r in report)}), "
                     f"so no sample of any file is clipped. Events, presets, solos and duets are otherwise identical. T = {T:,} as in the source; "
                     f"answer key {key:,} bytes; flac -8 {generic['flac8']:,}, xz -9e {generic['xz9e']:,}.\n")
        leak = subprocess.run(["grep", "-rIliE", "--exclude=audio.sha256", r"clip|noclip|separated|halves",
                               os.path.join(task, "environment"), os.path.join(task, "instruction.md")], capture_output=True, text=True).stdout
        src_leak = subprocess.run(["grep", "-rIliE", "--exclude=audio.sha256", r"clip|noclip|separated|halves",
                                   os.path.join(SRC, "environment"), os.path.join(SRC, "instruction.md")], capture_output=True, text=True).stdout
        if leak.replace(task, "") != src_leak.replace(SRC, ""):
            die("new mention of clipping or halves in what the agent sees:\n" + leak)
        shutil.rmtree(OUT, ignore_errors=True)
        os.rename(task, OUT)
        shutil.rmtree(tmp, ignore_errors=True)
        rep = dict(source=os.path.relpath(SRC, REPO), task=os.path.relpath(OUT, REPO), T=T, answer_key_bytes=key,
                   explicit_notes_json_xz_plus_plain_synth=naive, generic=generic, per_file=report,
                   events_changed=sum(r["velocities_changed"] for r in report), events_full=sum(r["events"] for r in report))
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        json.dump(rep, open(os.path.join(HERE, "out", f"{NAME}.report.json"), "w"), indent=1)
        print(json.dumps({k: v for k, v in rep.items() if k != "per_file"}, indent=1))
    finally:
        shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    main()
