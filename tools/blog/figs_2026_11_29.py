"""Arm figures and tables, 29 Nov 2026.

Fig 1 "ladder": Sonnet 5.5 xhigh, exact duets and full mixes by half, per arm, ordered by what the instruction gives,
with Clopper-Pearson 95% intervals over file-trials (descriptive; the unit of analysis for tests is the trial).
Fig 2 "clipping": each full mix's clipped-sample count against how often it was reproduced, per arm.
Tables: tables.md beside the figures. Every number comes from one of the JSON files below.

Sources (all primary counts: decoders read):
  Run C (ctl2)        blog-jobs/run-c/by-half-primary.jsonl
  hint, presets       blog-jobs/analysis/arms-2026-11-14/primary.json
  C1, C2              blog-jobs/analysis/c1c2-2026-11-29.json            (tools/blog/c1c2_readout.py)
  GLM, Muse, others   blog-jobs/analysis/presets-side-2026-11-26.json    (tools/blog/presets_side_readout.py)
  clipping            tools/blog/clip_counts.py output, recomputed here from the ctl2 audio

Run: uv run --no-project --with numpy --with soundfile --with matplotlib python tools/blog/figs_2026_11_29.py OUT_DIR
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from presets_side_readout import cp95  # noqa: E402

A = Path("blog-jobs/analysis")
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
SERIES = {"plain": "#257de0", "separated": "#f47230"}  # reference palette slots 1-2 (validated adjacent pair)


def cell(k, n):
    return {"k": k, "n": n, "ci": cp95(k, n)}


def sonnet_arms():
    runc = [json.loads(l) for l in Path("blog-jobs/run-c/by-half-primary.jsonl").read_text().splitlines()]
    arms = json.loads((A / "arms-2026-11-14/primary.json").read_text())["arms"]
    c = json.loads((A / "c1c2-2026-11-29.json").read_text())
    out = {}

    def from_runc(h, kind):
        return cell(sum(t["by_half_and_kind"][h][kind]["from_parameters"] for t in runc),
                    sum(t["by_half_and_kind"][h][kind]["total"] for t in runc))
    out["Unaided (ctl2), 6"] = {f"{h}/{k}": from_runc(h, k) for h in ("plain", "separated") for k in ("duet", "full")}
    for name, key in (("Hint paragraph, 3", "hint"), ("Each file's presets, 3", "presets")):
        p = arms[key]["from_parameters_by_half_kind"]
        out[name] = {f"{h}/{k}": cell(p[h][k]["exact"], p[h][k]["total"]) for h in ("plain", "separated") for k in ("duet", "full")}
    c1 = c["C1"]
    out["Value lists (C1), 3"] = {f"{h}/{k}": cell(*c1[f"{h}_{k}"]["exact"]) for h in ("plain", "separated") for k in ("duet", "full")}
    for pos in ("outro", "intro"):
        cells = {}
        for h in ("plain", "separated"):
            for k in ("duet", "full"):
                kk = nn = 0
                for t in c["trials"]:
                    if t["arm"] == "C2":
                        x = t["cells"].get(f"{pos}/{h}/{k}", [0, 0]); kk += x[0]; nn += x[1]
                cells[f"{h}/{k}"] = cell(kk, nn)
        out[f"Clean notes, {pos} (C2), 4"] = cells
    order = ["Unaided (ctl2), 6", "Hint paragraph, 3", "Value lists (C1), 3", "Clean notes, outro (C2), 4",
             "Clean notes, intro (C2), 4", "Each file's presets, 3"]
    return {k: out[k] for k in order}


def fig_ladder(arms, path):
    fig, axes = plt.subplots(2, 1, figsize=(7.2, 6.4), sharex=True, facecolor=SURF)
    names = list(arms)
    x = np.arange(len(names))
    for ax, kind, title in zip(axes, ("duet", "full"), ("Duets reproduced exactly", "Full mixes reproduced exactly")):
        for off, h in ((-0.12, "plain"), (0.12, "separated")):
            ks = [arms[a][f"{h}/{kind}"] for a in names]
            y = np.array([c["k"] / c["n"] for c in ks])
            lo = y - np.array([c["ci"][0] for c in ks]); hi = np.array([c["ci"][1] for c in ks]) - y
            ax.errorbar(x + off, y, yerr=[lo, hi], fmt="o", ms=8, color=SERIES[h], ecolor=SERIES[h], elinewidth=2,
                        capsize=0, mec=SURF, mew=2, zorder=3, label=f"{h} half")
            for xi, c in zip(x + off, ks):  # plain labels to the left, separated to the right: no overlap at 100%
                ax.annotate(f"{c['k']}/{c['n']}", (xi, c["k"] / c["n"]), xytext=(-7 if h == "plain" else 7, 0),
                            textcoords="offset points", ha="right" if h == "plain" else "left", va="center",
                            fontsize=7.5, color=INK2)
        ax.set_ylim(-0.04, 1.08); ax.set_yticks([0, 0.5, 1]); ax.set_yticklabels(["0", "50%", "100%"])
        ax.set_title(title, loc="left", fontsize=11, color=INK, pad=6)
        ax.grid(axis="y", color=GRID, lw=1); ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(INK2); ax.tick_params(colors=INK2, length=0, labelsize=8.5)
    axes[0].legend(loc="lower right", bbox_to_anchor=(1, 1.0), frameon=False, fontsize=8.5, labelcolor=INK2, ncol=2)
    axes[1].set_xticks(x); axes[1].set_xticklabels([n.replace(", ", "\n", 1) for n in names], fontsize=8)
    fig.text(0.01, 0.005, "Sonnet 5.5 xhigh; trials per arm after the comma. Bars: 95% Clopper-Pearson over file-trials. "
             "C2 files carry extra isolated notes.", fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.02, 1, 1)); fig.savefig(path.with_suffix(".svg")); fig.savefig(path.with_suffix(".png"), dpi=200)
    plt.close(fig)


def clipping():
    halves = json.loads(Path("blog/kolmo-audio-ctl2-v2/tests/halves.json").read_text())["files"]
    out = {}
    for name, v in sorted(halves.items()):
        if v["kind"] != "full":
            continue
        a = sf.read(f"blog/kolmo-audio-ctl2-v2/environment/audio/{name[:-4]}.flac", dtype="int16")[0]
        out[name[:2]] = {"half": v["half"], "clipped": int(np.count_nonzero((a >= 32767) | (a <= -32768)))}
    return out


def full_hits():
    """Per arm: number of trials and, per full file, how many trials reproduced it."""
    arms = json.loads((A / "arms-2026-11-14/primary.json").read_text())["trials"]
    c = json.loads((A / "c1c2-2026-11-29.json").read_text())["trials"]
    side = json.loads((A / "presets-side-2026-11-26.json").read_text())["models"]
    rows = {}

    def add(arm, files_lists):
        h = {}
        for fs in files_lists:
            for f in fs:
                h[f[:2]] = h.get(f[:2], 0) + 1
        rows[arm] = {"trials": len(files_lists), "hits": h}
    add("Sonnet, presets", [t["exact_full_files"] for t in arms.values() if t["arm"] == "presets"])
    glm = [m for m in side if m["model"].startswith("z-ai/glm")][0]
    add("GLM-5.3-Flash, presets", [[f for f in t["exact_files"] if "full" in f] for t in glm["trials"]])
    add("Sonnet, clean notes (C2)", [t["exact_fulls"] for t in c if t["arm"] == "C2"])
    add("Sonnet, value lists (C1)", [t["exact_fulls"] for t in c if t["arm"] == "C1"])
    return rows


def fig_clipping(clip, hits, path):
    files = sorted(clip, key=lambda f: clip[f]["clipped"])
    fig, ax = plt.subplots(figsize=(7.2, 3.6), facecolor=SURF)
    arms = list(hits)
    for yi, arm in enumerate(arms):
        n = hits[arm]["trials"]
        for xi, f in enumerate(files):
            k = hits[arm]["hits"].get(f, 0)
            col = SERIES[clip[f]["half"]]
            ax.scatter(xi, yi, s=30 + 260 * k / n, facecolor=col if k else SURF, edgecolor=col if k else GRID, lw=1.5, zorder=3)
            if k:
                ax.annotate(f"{k}/{n}", (xi, yi), xytext=(0, 11), textcoords="offset points", ha="center", fontsize=6.5, color=INK2)
    ax.set_yticks(range(len(arms))); ax.set_yticklabels(arms, fontsize=8, color=INK)
    ax.set_xticks(range(len(files)))
    ax.set_xticklabels([f"{f}\n{clip[f]['clipped']:,}" for f in files], fontsize=6.5, color=INK2)
    ax.set_xlabel("full mix, ordered by clipped samples (count below the number)", fontsize=8, color=INK2, loc="left")
    ax.set_ylim(-0.6, len(arms) - 0.3); ax.invert_yaxis()
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    for h, col in SERIES.items():
        ax.scatter([], [], s=60, color=col, label=f"{h} half")
    ax.legend(loc="upper right", bbox_to_anchor=(1, -0.2), frameon=False, fontsize=7.5, ncol=2, labelcolor=INK2)
    ax.set_title("Which full mixes were reproduced, by trials (k of n)", loc="left", fontsize=10.5, color=INK)
    fig.tight_layout(); fig.savefig(path.with_suffix(".svg")); fig.savefig(path.with_suffix(".png"), dpi=200)
    plt.close(fig)


def tables(arms, clip, hits, side_path):
    L = ["# Tables, 29 Nov 2026 (tools/blog/figs_2026_11_29.py; sources in its docstring)", "",
         "## Sonnet 5.5 xhigh by arm: exact files from parameters (k/n, 95% CP over file-trials)", "",
         "| arm, trials | plain duets | separated duets | plain fulls | separated fulls |", "|---|---|---|---|---|"]
    for a, c in arms.items():
        L.append(f"| {a} | " + " | ".join(f"{c[x]['k']}/{c[x]['n']} ({c[x]['ci'][0]:.2f}-{c[x]['ci'][1]:.2f})"
                                          for x in ("plain/duet", "separated/duet", "plain/full", "separated/full")) + " |")
    L += ["", "## Open models, presets arm vs own ctl2 baseline (k/n)", "",
          "| model | trials | solos | plain duets | separated duets | plain fulls | separated fulls |", "|---|---|---|---|---|---|---|"]
    for m in json.loads(Path(side_path).read_text())["models"]:
        c = m["counts"]
        L.append(f"| {m['model']} | {m['n_valid']} | " + " | ".join(
            f"{c[x]['presets'][0]}/{c[x]['presets'][1]} (base {c[x]['baseline'][0]}/{c[x]['baseline'][1]})"
            for x in ("plain/solo", "plain/duet", "separated/duet", "plain/full", "separated/full")) + " |")
    files = sorted(clip, key=lambda f: clip[f]["clipped"])
    L += ["", "## Full mixes: clipped samples and trials reproducing each", "",
          "| file | half | clipped | " + " | ".join(f"{a} (n={hits[a]['trials']})" for a in hits) + " |",
          "|---|---|---|" + "---|" * len(hits)]
    for f in files:
        L.append(f"| {f}_full | {clip[f]['half']} | {clip[f]['clipped']:,} | " + " | ".join(str(hits[a]["hits"].get(f, 0)) for a in hits) + " |")
    return "\n".join(L) + "\n"


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    arms = sonnet_arms(); clip = clipping(); hits = full_hits()
    fig_ladder(arms, out / "fig1-ladder"); fig_clipping(clip, hits, out / "fig2-clipping")
    (out / "tables.md").write_text(tables(arms, clip, hits, A / "presets-side-2026-11-26.json"))
    (out / "data.json").write_text(json.dumps({"sonnet_arms": arms, "clipping": clip, "full_hits": hits}, indent=1))


if __name__ == "__main__":
    main()
