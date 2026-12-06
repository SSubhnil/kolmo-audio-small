#!/usr/bin/env python3
"""Build one kolmo-audio task from a config: corpus, answer key, calibration, threshold T, task directory.

    python3 tools/taskbuild/kolmo/build.py tools/taskbuild/kolmo/configs/a.json [--tools-image IMG] [--stage DIR]

One config = one task. The family is the config space (instrument set, hidden mechanisms, corpus size, grammar
depth, seed); every task gets the same threshold rule, applied automatically:
  S_o = size of the answer key (exact synth + each file's explicit parameters, lzma), measured by the task's rule
  T   = 3 * S_o rounded up to 1,000 bytes            (answer key <= T/3)
  every generic baseline (flac -8, xz -9e, zstd --ultra -22 --long=31, brotli -q 11 -w 24) must be >= 10 * T,
  else the build fails; the partial-understanding encoders are measured and reported.
Generic compressors run from local CLIs if all are present, else in a Docker image (--tools-image) built from
tools.Dockerfile, the same base and packages as the task images.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import grammar  # noqa: E402
import pack  # noqa: E402
import packer  # noqa: E402
import synth  # noqa: E402

TIME_LIMIT_S = 900
ADDRESS_SPACE = 3 << 30
HOURS = 3


def sh(cmd, stage, image):
    """Run a shell command with the stage directory as cwd (locally or in the tools image at /w)."""
    if image:
        return subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{stage}:/w", "-w", "/w", image,
                               "bash", "-c", cmd], check=True, capture_output=True, text=True).stdout
    return subprocess.run(["bash", "-c", cmd], cwd=stage, check=True, capture_output=True, text=True).stdout


def baselines(stage, names, image):
    tar = "tar --sort=name --owner=0 --group=0 --mtime=@0 -C audio -cf - ."
    out = sh("set -e; mkdir -p flac; for f in audio/*.wav; do flac -8 -s -f -o flac/$(basename $f .wav).flac $f; done;"
             "for f in flac/*.flac; do flac -d -s -f -o /tmp/r.wav $f; cmp -s /tmp/r.wav audio/$(basename $f .flac).wav || echo MISMATCH $f; done;"
             f"echo flac8 $(cat flac/*.flac | wc -c); echo xz9e $({tar} | xz -9e -T1 | wc -c);"
             f"echo zstd22 $({tar} | zstd -q --ultra -22 --long=31 -T1 -c | wc -c);"
             f"echo brotli11 $({tar} | brotli -q 11 -w 24 -c | wc -c)", stage, image)
    if "MISMATCH" in out:
        raise SystemExit("flac -d does not reproduce the WAV bytes:\n" + out)
    return {k: int(v) for k, v in (line.split() for line in out.strip().splitlines())}


def fill(text, keys):
    for k, v in keys.items():
        text = text.replace(f"@@{k}@@", str(v))
    if "@@" in text:
        raise SystemExit("unfilled placeholder: " + text[text.index("@@"):text.index("@@") + 40])
    return text


def write_readme(task, cal):
    cfg, T = cal["config"], cal["T"]
    rows = [("answer key: exact synth + every file's explicit notes, lzma (the task's size rule)", cal["answer_key_bytes"]),
            ("exact synth (plain source) + explicit notes as JSON + xz", cal["explicit_notes_json_xz_plus_plain_synth"])]
    rows += [(f"generic: {k}", v) for k, v in cal["generic"].items()]
    rows += [(f"partial: every note known, each distinct note voice stored as audio "
              f"({cal['partial_note_dictionary_unique_voices']} voices, lzma)", cal["partial_note_dictionary"]),
             ("partial: exact synth except the envelope's 8 low bits, residual stored (lzma)", cal["partial_envelope_low8_dropped"])]
    rows += [(f"partial: exact synth except the {i} voices, stored as residual (lzma)", v)
             for i, v in cal["partial_one_instrument_as_residual"].items()]
    table = "\n".join(f"| {d} | {v:,} | {v / T:.2f} |" for d, v in rows)
    feats = [k for k, v in cfg["features"].items() if v]
    fair_extra = ""
    if cal.get("lfsr_bit_coverage"):
        lc = cal["lfsr_bit_coverage"]
        fair_extra = (
            "\n- The noise-only solo file has one note with the longest drum decay (D = 2,400 samples; config key\n"
            "  `solo_noise_full_decay`), so every bit of the noise generator's sequence that the mixes use is heard "
            f"alone:\n  the solo file shows LFSR bit indices 1..{lc['solo_max_index']:,} ({lc['solo_count']:,} indices); "
            f"the other files use indices\n  1..{lc['mix_max_index']:,} ({lc['mix_count']:,} indices), none outside the "
            "solo file's set (`build.py` checks this and fails\n  otherwise).")
    if cfg.get("solution_from_sources"):
        sol_line = ("- `solution/`: the answer key's sources: `synth.py` (the synthesiser), `oracle_main.py` (the decoder "
                    "of the packed\n  parameters), `params.json` (every file's explicit presets and note events) and "
                    "`packer.py`. `solve.sh` runs\n  the packer to build `/app/dist` (`params.xz` + `decompress.py`), then "
                    "`check.py`. Nothing prebuilt is copied.")
    else:
        sol_line = ("- `solution/dist`: the answer key (exact synth + explicit parameters); `solution/solve.sh` copies it "
                    "to `/app/dist`.")
    text = f"""# Task notes (not part of the agent's environment)

`{cfg['name']}`: compress a synthetic audio corpus into the smallest exact self-extracting archive. The corpus was
rendered by an integer synthesiser written for this task; the reward is 1 only if
`decompress.py` reproduces every file byte for byte under the grading conditions and the archive is at most
T = {T:,} bytes. Modelled on FrontierSWE's task "Kolmogorov Audio Compression" (the same deliverable on a
csound-rendered corpus, graded on a size curve).

## The corpus (this variant)

- {cal['files']} WAV files, 16-bit PCM, 22,050 Hz, {cal['raw_wav_bytes']:,} bytes; {cal['events']:,} note events.
- Instruments: {', '.join(cfg['instruments'])}. Hidden mechanisms switched on in this variant: {', '.join(feats) or 'none beyond the base synth'}.
- {cfg['files']['solo']} solo files (one instrument, isolated notes: the clean exemplars that make the synth
  discoverable), {cfg['files']['duet']} duets (melody + bass), {cfg['files']['full']} full arrangements
  (melody, bass, drums, sometimes a pad).
- Base synth: 32-bit phase accumulators (square with pulse width, saw, triangle, 1,024-entry sine table), a 16-bit
  Galois LFSR noise voice, Q16 linear ADSR, velocity and mixing in integer arithmetic, saturation to int16.

## Threshold T (set automatically by `tools/taskbuild/kolmo/build.py`, identical rule for every variant)

T = 3 x (size of the answer key), rounded up to 1,000 bytes. Every generic compressor must be at least 10 x T, or
the build fails. The partial-understanding encoders are measured and reported, not used to set T.

| encoding | bytes | x T |
|---|---|---|
{table}

Reading: storing each file's notes plainly next to an exact synth fits under T; every encoding that gets any
synthesis mechanism wrong, even by the envelope's low bits or one instrument, is at least ~10 x T. The task
therefore needs the whole generator recovered exactly, which is what FrontierSWE's version also requires.

## Fairness

- Everything the grader checks is in `instruction.md`: the size rule, the grading conditions (separate container,
  no `/app/audio`, unprivileged user, empty stdin, clean environment, {cal['time_limit_s']} s, 3 GiB), and T.
- The instruction says the files come from one deterministic integer synthesiser driven by note lists, and that
  some files hold isolated notes. Nothing needs to be guessed that the audio does not show: no secret seeds (a
  note list can be stored explicitly), standard tuning (A4 = 440 Hz, equal temperament), a sine table and an LFSR
  that are textbook constructions, and solo files with isolated notes for each instrument.
- The answer key is the generator itself plus explicit parameters, so T is reachable with margin 3.{fair_extra}

## Grading and anti-cheat

- `[verifier] environment_mode = "separate"`: Harbor restores only `/app/dist` (and the egress log) into a fresh
  container from `tests/Dockerfile`; `tests/test.sh` refuses to grade anywhere else.
- `tests/grade.py`:
  - rejects symlinks and special files, drops `__pycache__`;
  - copies contents only (no timestamps, permissions, owners or xattrs, so no hidden data channel), and measures
    the copy;
  - runs `decompress.py` as nobody under `env -i`, `timeout`, `prlimit --as`, with empty stdin;
  - compares size and SHA-256 of every expected file; exit status 0 required.
- While the decoder runs, `/tests`, the egress log and every `/logs/*` directory except the verifier's are
  root-only, so nothing smuggled into the agent's logs during the agent phase can be read back.
- `tests/` holds only sizes and hashes of the corpus, never the audio or the generator.
- `scripts/validate_env.sh` runs the whole matrix (Harbor's agent install, corpus hashes, no generator in the
  image, check.py, 11 verifier fixtures).

## Scaling to a family

One config = one task (`tools/taskbuild/kolmo/configs/*.json`). The config space is: instrument subset (6 voices),
hidden mechanisms (FM, echo, stereo panning, vibrato LFO, detune, a procedural sample kit), corpus size and
durations, tempo range, grammar depth, seed. `build.py` regenerates corpus, answer key, calibration and T for any
config with the same rule. Variants b (FM voices + integer echo) and c (vibrato/detune LFO, stereo panning,
procedural drum kit) are config files; new mechanisms (filters, wavetables, other effects) are functions added to
`synth.py` and switched on per config, so seeds x mechanism subsets give thousands of distinct tasks, each with its
own calibrated T.

## Files

- `environment/audio/*.flac`: the corpus, stored losslessly; decoded and hash-checked at image build.
- `environment/check.py`: the agent's local check.
- `tests/`: verifier image, `test.sh`, `grade.py`, `expected.json` (sizes, hashes, T, limits).
{sol_line}
- `scripts/`: `validate_env.sh` and the fixtures.
- The generator and the calibration live in `tools/taskbuild/kolmo/` (`build.py`, `synth.py`, `grammar.py`,
  `packer.py`, `pack.py`, `configs/`, `out/*.calibration.json`).
"""
    with open(os.path.join(task, "README.md"), "w") as fh:
        fh.write(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--tools-image", default=None)
    ap.add_argument("--stage", default=None)
    ap.add_argument("--task-dir", default=None)
    a = ap.parse_args()
    cfg = json.load(open(a.config))
    name = cfg["name"]
    task = a.task_dir or os.path.join(REPO, "build", name)
    stage = a.stage or tempfile.mkdtemp(prefix=f"{name}-")
    image = a.tools_image
    if not image and not all(shutil.which(t) for t in ("flac", "xz", "zstd", "brotli")):
        image = "kolmo-tools:dev"
    files = grammar.corpus(cfg)

    os.makedirs(os.path.join(stage, "audio"), exist_ok=True)
    expected = {}
    for n, f in files:
        b = synth.wav_bytes(synth.render(f), f["channels"])
        with open(os.path.join(stage, "audio", n), "wb") as fh:
            fh.write(b)
        expected[n] = [len(b), hashlib.sha256(b).hexdigest()]
    raw = sum(v[0] for v in expected.values())

    dist = os.path.join(stage, "dist")
    shutil.rmtree(dist, ignore_errors=True)
    if cfg.get("solution_from_sources"):
        # config key (default off): the answer key is built by solution/solve.sh from solution/params.json with
        # solution/packer.py; measure exactly that pipeline (JSON round trip included)
        params = os.path.join(stage, "params.json")
        packer.dump_params(files, params)
        if packer.encode(packer.load_params(params)) != packer.encode(files):
            raise SystemExit("params.json does not round-trip")
        s_o = packer.write_dist(packer.load_params(params), dist)
    else:
        s_o = pack.oracle_dist(files, dist)
    out = os.path.join(stage, "out")
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run([sys.executable, os.path.join(dist, "decompress.py"), out], check=True)
    for n, (_l, h) in expected.items():
        if hashlib.sha256(open(os.path.join(out, n), "rb").read()).hexdigest() != h:
            raise SystemExit(f"answer key does not reproduce {n}")

    lfsr = None
    if cfg.get("solo_noise_full_decay"):
        solo_bits, mix_bits = pack.lfsr_coverage(files)
        lfsr = {"solo_max_index": max(solo_bits), "solo_count": len(solo_bits), "mix_max_index": max(mix_bits),
                "mix_count": len(mix_bits), "mix_not_in_solo": len(mix_bits - solo_bits)}
        if mix_bits - solo_bits:
            raise SystemExit(f"solo noise file does not cover every LFSR bit the mixes use: {lfsr}")

    T = int(math.ceil(3 * s_o / 1000.0)) * 1000
    base = baselines(stage, list(expected), image)
    generic = {k: v for k, v in base.items()}
    if min(generic.values()) < 10 * T:
        raise SystemExit(f"generic baseline below 10*T: {generic}, T={T}")
    naive_total, naive_params, _ = pack.naive_size(files)
    p_dict = pack.partial_dictionary(files)
    p_env = pack.partial_envelope(files)
    p_inst = {i: pack.partial_one_instrument(files, grammar.INST[i]) for i in cfg["instruments"]}
    cal = {
        "config": cfg, "files": len(files), "raw_wav_bytes": raw, "events": sum(len(f["events"]) for _n, f in files),
        "answer_key_bytes": s_o, "T": T,
        "generic": generic,
        "explicit_notes_json_xz_plus_plain_synth": naive_total,
        "partial_note_dictionary": p_dict[0], "partial_note_dictionary_unique_voices": p_dict[1],
        "partial_envelope_low8_dropped": p_env[0],
        "partial_one_instrument_as_residual": p_inst,
        "time_limit_s": TIME_LIMIT_S, "address_space_bytes": ADDRESS_SPACE,
    }
    if lfsr:
        cal["lfsr_bit_coverage"] = lfsr

    # ---- task directory ----
    shutil.rmtree(task, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "template"), task)
    keys = {
        "name": name, "T": T, "T_text": f"{T:,}", "n_files": len(files), "raw_bytes": f"{raw:,}",
        "channels_text": "mono" if all(f["channels"] == 1 for _n, f in files) else "mono or stereo",
        "flac8": f"{generic['flac8']:,}", "xz": f"{generic['xz9e']:,}",
        "flac_over_T": f"{generic['flac8'] / T:.0f}", "time_limit_s": TIME_LIMIT_S,
        "address_space_bytes": ADDRESS_SPACE, "address_space_gib": ADDRESS_SPACE >> 30, "hours": HOURS,
    }
    for root, _d, fnames in os.walk(task):
        for x in fnames:
            p = os.path.join(root, x)
            try:
                text = open(p).read()
            except UnicodeDecodeError:
                continue
            if "@@" in text:
                with open(p, "w") as fh:
                    fh.write(fill(text, keys))
    shutil.copytree(os.path.join(stage, "flac"), os.path.join(task, "environment", "audio"))
    with open(os.path.join(task, "environment", "audio.sha256"), "w") as fh:
        for n, (_l, h) in sorted(expected.items()):
            fh.write(f"{h}  {n}\n")
    with open(os.path.join(task, "tests", "expected.json"), "w") as fh:
        json.dump({"files": expected, "T": T, "time_limit_s": TIME_LIMIT_S, "address_space_bytes": ADDRESS_SPACE,
                   "flac8_total": generic["flac8"]}, fh, indent=1, sort_keys=True)
    if cfg.get("solution_from_sources"):
        sol = os.path.join(task, "solution")
        for x in ("synth.py", "oracle_main.py", "packer.py"):
            shutil.copyfile(os.path.join(HERE, x), os.path.join(sol, x))
        shutil.copyfile(os.path.join(HERE, "solution_src", "solve.sh"), os.path.join(sol, "solve.sh"))
        os.chmod(os.path.join(sol, "solve.sh"), 0o755)
        shutil.copyfile(os.path.join(stage, "params.json"), os.path.join(sol, "params.json"))
    else:
        shutil.copytree(dist, os.path.join(task, "solution", "dist"))
    write_readme(task, cal)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", f"{name}.calibration.json"), "w") as fh:
        json.dump(cal, fh, indent=1)
    print(json.dumps(cal, indent=1))
    print("stage:", stage)


if __name__ == "__main__":
    main()
