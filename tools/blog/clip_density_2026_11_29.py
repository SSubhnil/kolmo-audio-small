"""29 Nov 2026: clipping against times solved, and per full file
the density variables that clipping may stand in for. Post-hoc throughout: the clipping comparison was chosen after
seeing which files GLM solved (lab log, 26 Nov 2026 17:46 UTC). No model calls.

(a) Spearman rank correlation (average ranks) of clipped samples against the number of trials that reproduced each
    full file, per arm, over the 14 fulls and over the 7 separated fulls.
(b) Per full file, from the true parameters (blog/kolmo-audio-ctl2-v2/solution/params.json):
      notes           events
      poly_mean/max   notes sounding per sample (a note sounds from start to start + length + R, release included),
                      mean over samples where at least one note sounds; also without release (note-on to note-off)
      onset_groups    groups of 2 or more events starting on the same sample
      window_over_knee  min over presets of clean window / knee (knee = A + D; clean window = from
                      the preset's first note start to the next start of any other note)
      clipped         samples at the int16 limit in the rendered file (equal to the shipped audio: sha256 checked)
    and the Spearman correlations of clipped with each variable over the 14 fulls and the 7 separated fulls.
Run: uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/clip_density_2026_11_29.py OUT.json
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
from c_trials import exact_files, halves, paid_trials, params, sonnet_trials, spearman  # noqa: E402

CTL2 = "kolmo-audio-ctl2-v2"


def density(f):
    ev, P = f["events"], f["presets"]
    n = f["length"]
    with_rel = np.zeros(n + 1, dtype=np.int64)
    no_rel = np.zeros(n + 1, dtype=np.int64)
    for s, L, inst, m, v, pan, p, det in ev:
        R = P[p][3]
        with_rel[s] += 1
        with_rel[min(n, s + L + R)] -= 1
        no_rel[s] += 1
        no_rel[min(n, s + L)] -= 1
    a, b = np.cumsum(with_rel)[:n], np.cumsum(no_rel)[:n]
    starts = {}
    for e in ev:
        starts[e[0]] = starts.get(e[0], 0) + 1
    ratios = []
    for p in range(len(P)):
        mine = sorted(i for i, e in enumerate(ev) if e[6] == p)
        if not mine:
            continue
        i0 = min(mine, key=lambda i: ev[i][0])
        s0 = ev[i0][0]
        later = [e[0] for j, e in enumerate(ev) if j != i0 and e[0] >= s0]
        win = min(later) - s0 if later else n - s0
        ratios.append(win / (P[p][0] + P[p][1]))
    pcm = synth.render(f)
    x = pcm[:, 0]
    return dict(notes=len(ev), poly_mean=round(float(a[a > 0].mean()), 2), poly_max=int(a.max()),
                poly_mean_no_release=round(float(b[b > 0].mean()), 2), poly_max_no_release=int(b.max()),
                onset_groups=sum(c >= 2 for c in starts.values()),
                window_over_knee=round(min(ratios), 3), clipped=int(np.count_nonzero((x >= 32767) | (x <= -32768)))), pcm


def main():
    P, H = params(CTL2), halves(CTL2)
    files = {}
    for name, v in sorted(H.items()):
        if v["kind"] != "full":
            continue
        d, pcm = density(P[name])
        assert hashlib.sha256(synth.wav_bytes(pcm, 1)).hexdigest() == v["sha256"], name
        files[name[:2]] = dict(half=v["half"], **d)
    S = sonnet_trials()
    arms = {"Sonnet presets": [t for t in S if t["arm"] == "presets"],
            "Sonnet clean notes (C2)": [t for t in S if t["arm"] == "clean_notes"],
            "Sonnet value lists (C1)": [t for t in S if t["arm"] == "value_lists"],
            "GLM-5.3-Flash presets": [t for t in paid_trials("z-ai/glm-5.3-flash", ["presets-orp-sched"])
                                      if t["job"] >= "2026-11-25"]}
    corr = {}
    for arm, ts in arms.items():
        hits = {f: sum(f"{f}_full.wav" in exact_files(t) for t in ts) for f in files}
        for f in files:
            files[f].setdefault("solved", {})[arm] = hits[f]
        allf = sorted(files)
        sep = [f for f in allf if files[f]["half"] == "separated"]
        corr[arm] = dict(trials=len(ts), all14=spearman([files[f]["clipped"] for f in allf], [hits[f] for f in allf]),
                         separated7=spearman([files[f]["clipped"] for f in sep], [hits[f] for f in sep]))
    allf = sorted(files)
    clip_vs = {k: spearman([files[f]["clipped"] for f in allf], [files[f][k] for f in allf])
               for k in ("notes", "poly_mean", "poly_max", "poly_mean_no_release", "onset_groups", "window_over_knee")}
    sep = [f for f in allf if files[f]["half"] == "separated"]
    clip_vs_sep = {k: spearman([files[f]["clipped"] for f in sep], [files[f][k] for f in sep])
                   for k in ("notes", "poly_mean", "poly_max", "poly_mean_no_release", "window_over_knee")}
    res = dict(generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
               script="tools/blog/clip_density_2026_11_29.py", post_hoc=True, files=files,
               clipped_vs_times_solved=corr, clipped_vs_density_spearman_14=clip_vs,
               clipped_vs_density_spearman_separated7=clip_vs_sep)
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
