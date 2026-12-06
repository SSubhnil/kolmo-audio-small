"""29 Nov 2026: trial-level tables. No model calls.

 9  per arm of figure 1: trials with at least one exact full mix, k/n, Clopper-Pearson 95% over trials, one-sided
    Fisher exact against Run C's trials (and GLM presets against GLM's own ctl2 trials)
11  presets known before transcription x half, per trial: exact plain fulls and separated fulls (of 7 each)
12  plain duets per trial, every Sonnet arm; clean-note duets by position for the three trials that did not use the
    isolated notes; and whether the music of each C2 duet/full file is sample-identical to the ctl2 file

Sources: verifier/metrics.json (exact files; stored-audio files removed, c_trials.STORED), tests/halves.json,
solution/params.json, environment/audio.sha256 (rendered audio checked against the shipped hashes).
Run from the repo root:
  uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/trial_level_2026_11_29.py OUT.json
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "taskbuild" / "kolmo"))
import synth  # noqa: E402
from c_trials import (BLOG, count, exact_files, fisher_greater, halves, paid_trials, params,  # noqa: E402
                      sonnet_trials)
from presets_side_readout import cp95  # noqa: E402

GLM = "z-ai/glm-5.3-flash"
# trials with every preset exact before transcription: the presets arm (given), GLM presets (given), and K83BG4i
# (discovered from the isolated notes by step 74: blog-jobs/analysis/traj-2026-11-29/c2.md)
PRESETS_KNOWN = {"5vsDkdQ", "sdTGmKM", "JSrCvTe", "K83BG4i"}
NON_USERS = ["geGpbng", "dv2uwMw", "tsD7rP3"]  # printed the isolated notes, never used them (lab log, 29 Nov 09:58 UTC)


def any_full(t, position=None):
    return count(t, "full", position=position)[0] > 0


def item9(S, glm_base, glm_pre):
    runc = [t for t in S if t["arm"] == "unaided"]
    r0 = sum(any_full(t) for t in runc)
    rows = []

    def row(name, ts, pos=None, ref=(r0, len(runc)), ref_name="Run C (unaided)"):
        k = sum(any_full(t, pos) for t in ts)
        rows.append(dict(arm=name, trials=[t["trial"] for t in ts],
                         exact_fulls_per_trial=[count(t, "full", position=pos)[0] for t in ts],
                         k=k, n=len(ts), cp95=cp95(k, len(ts)), against=ref_name, against_k_n=list(ref),
                         fisher_one_sided_p=round(fisher_greater(k, len(ts), *ref), 4)))
    row("unaided (Run C)", runc)
    for arm, name in (("hint", "hint paragraph"), ("value_lists", "value lists (C1)")):
        row(name, [t for t in S if t["arm"] == arm])
    c2 = [t for t in S if t["arm"] == "clean_notes"]
    row("clean notes, intro (C2)", c2, "intro")
    row("clean notes, outro (C2)", c2, "outro")
    row("clean notes, either position (C2)", c2)
    row("each file's presets", [t for t in S if t["arm"] == "presets"])
    g0 = sum(any_full(t) for t in glm_base)
    row("GLM-5.3-Flash ctl2 (own baseline)", glm_base, ref=(g0, len(glm_base)), ref_name="GLM ctl2")
    row("GLM-5.3-Flash presets", glm_pre, ref=(g0, len(glm_base)), ref_name="GLM ctl2")
    return rows


def item11(S, glm_pre):
    rows = []
    for t in S + glm_pre:
        rows.append(dict(trial=t["trial"], arm=t["arm"] if t in S else "GLM presets",
                         presets_known=t["trial"] in PRESETS_KNOWN or t in glm_pre,
                         plain_full=list(count(t, "full", "plain")), separated_full=list(count(t, "full", "separated")),
                         exact_fulls=sorted(f[:2] for f in exact_files(t) if "full" in f)))
    return rows


def item12(S):
    strip = {}
    for t in S:
        strip.setdefault(t["arm"], []).append(dict(trial=t["trial"], plain_duet=list(count(t, "duet", "plain")),
                                                    separated_duet=list(count(t, "duet", "separated"))))
    by_pos = {}
    for t in S:
        if t["trial"] in NON_USERS:
            for pos in ("intro", "outro"):
                for h in ("plain", "separated"):
                    k, n = count(t, "duet", h, pos)
                    c = by_pos.setdefault(f"{pos}/{h}", dict(k=0, n=0, per_trial={}))
                    c["k"] += k
                    c["n"] += n
                    c["per_trial"][t["trial"]] = [k, n]
    return dict(per_trial_by_arm=strip, non_users_by_position=by_pos, music_identity=music_identity())


def render(f):
    return synth.render(f)[:, 0].astype(np.int64)


def music_identity():
    """Each C2 duet/full file: rendered audio matches the shipped sha256, and its music (from music_shift, ctl2's
    length) equals the ctl2 file sample for sample."""
    base = params("kolmo-audio-ctl2-v2")
    bh = halves("kolmo-audio-ctl2-v2")
    by_sha = {v["sha256"]: n for n, v in bh.items()}
    out = {}
    for b in ("c2a", "c2b"):
        task = f"kolmo-audio-ctl2-v2-{b}"
        P, H = params(task), halves(task)
        sha = dict(l.split()[::-1] for l in (BLOG / task / "environment/audio.sha256").read_text().splitlines())
        rows = {}
        for name, v in sorted(H.items()):
            if v["kind"] == "solo":
                continue
            pcm = synth.render(P[name])
            wav_ok = hashlib.sha256(synth.wav_bytes(pcm, 1)).hexdigest() == sha[name]
            x = pcm[:, 0].astype(np.int64)
            cn = by_sha[v["ctl2_sha256"]]
            cp = synth.render(base[cn])
            assert hashlib.sha256(synth.wav_bytes(cp, 1)).hexdigest() == v["ctl2_sha256"]
            c = cp[:, 0].astype(np.int64)
            s = v["music_shift"]
            seg = x[s:s + len(c)]
            rows[name] = dict(ctl2_file=cn, position=v["position"], half=v["half"], shift=s, wav_matches_sha=wav_ok,
                              music_samples=len(c), differing=int(np.count_nonzero(seg != c)) if len(seg) == len(c) else None)
        out[b] = rows
    return out


def main():
    S = sonnet_trials()
    glm_base = paid_trials(GLM, ["orp-sched"])
    glm_pre = [t for t in paid_trials(GLM, ["presets-orp-sched"]) if t["job"] >= "2026-11-25"]
    res = dict(generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
               script="tools/blog/trial_level_2026_11_29.py",
               item9=item9(S, glm_base, glm_pre), item11=item11(S, glm_pre), item12=item12(S))
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
