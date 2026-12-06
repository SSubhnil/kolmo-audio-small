"""29 Nov 2026: figures with one point per trial.
Same style as tools/blog/figs_2026_11_29.py (plain #257de0, separated #f47230). No model calls.

fig1-trials   Sonnet 5.5 xhigh: exact full mixes per trial, by half, for each arm of figure 1 (the clean-note arm
              split by position: 7 fulls per position, 3 or 4 per half). Pooled k/n per half as labels. No intervals:
              files within a trial share one solver (trial-level intervals are in trial-level.json, item 9).
fig3-duets    exact plain duets per trial (of 10), every Sonnet arm.
Counts from verifier/metrics.json via c_trials (stored-audio files removed); labels from tests/halves.json.
Run: uv run -q --no-project --python 3.12 --with numpy==2.2.6 --with matplotlib python tools/blog/fig_trials_2026_11_29.py OUT_DIR
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from c_trials import count, sonnet_trials  # noqa: E402

INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
SERIES = {"plain": "#257de0", "separated": "#f47230"}
ARMS = [("unaided", None, "Unaided\n(Run C)"), ("hint", None, "Hint\nparagraph"), ("value_lists", None, "Value lists\n(C1)"),
        ("clean_notes", "outro", "Clean notes,\noutro (C2)"), ("clean_notes", "intro", "Clean notes,\nintro (C2)"),
        ("presets", None, "Each file's\npresets")]


def style(ax):
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, length=0, labelsize=8.5)


def spread(n, width=0.16):
    return [0.0] if n == 1 else [-width + 2 * width * i / (n - 1) for i in range(n)]


def fig1(S, path):
    fig, ax = plt.subplots(figsize=(8.4, 3.9), facecolor=SURF)
    data = {}
    for xi, (arm, pos, label) in enumerate(ARMS):
        ts = [t for t in S if t["arm"] == arm]
        for off, h in ((-0.22, "plain"), (0.22, "separated")):
            ks = [count(t, "full", h, pos) for t in ts]
            xs = [xi + off + d for d in spread(len(ts), 0.18)]
            ax.scatter(xs, [k for k, _ in ks], s=48, color=SERIES[h], edgecolor=SURF, lw=2, zorder=3,
                       label=f"{h} half" if xi == 0 else None)
            K, N = sum(k for k, _ in ks), sum(n for _, n in ks)
            ax.annotate(f"{K}/{N}", (xi + off, 7.6), ha="center", fontsize=7.5, color=INK2)
            data[f"{label.replace(chr(10), ' ')} | {h}"] = dict(trials=[t["trial"] for t in ts], per_trial=ks, pooled=[K, N])
    ax.set_xticks(range(len(ARMS)))
    ax.set_xticklabels([a[2] for a in ARMS], fontsize=8)
    ax.set_ylim(-0.4, 8.1)
    ax.set_yticks(range(0, 8))
    ax.set_ylabel("exact full mixes in the trial", fontsize=8.5, color=INK2)
    style(ax)
    ax.set_title("Full mixes reproduced exactly, one point per trial", loc="left", fontsize=11, color=INK, pad=14)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.0), frameon=False, fontsize=8.5, labelcolor=INK2, ncol=2)
    fig.text(0.01, 0.005, "Sonnet 5.5 xhigh; 6, 3, 3, 4, 4, 3 trials. Per half: 7 fulls (clean notes: 3 or 4 per half and "
             "position). Top row: pooled exact/total.", fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path.with_suffix(".svg"))
    fig.savefig(path.with_suffix(".png"), dpi=200)
    plt.close(fig)
    return data


def fig3(S, path):
    arms = [("unaided", "Unaided\n(Run C)"), ("hint", "Hint\nparagraph"), ("value_lists", "Value lists\n(C1)"),
            ("clean_notes", "Clean notes\n(C2)"), ("presets", "Each file's\npresets")]
    fig, ax = plt.subplots(figsize=(7.2, 3.3), facecolor=SURF)
    data = {}
    for xi, (arm, label) in enumerate(arms):
        ts = [t for t in S if t["arm"] == arm]
        ks = [count(t, "duet", "plain")[0] for t in ts]
        ax.scatter([xi + d for d in spread(len(ts), 0.18)], ks, s=64, color=SERIES["plain"], edgecolor=SURF, lw=2, zorder=3)
        ax.annotate(f"{sum(ks)}/{10 * len(ts)}", (xi, 10.9), ha="center", fontsize=7.5, color=INK2)
        data[label.replace("\n", " ")] = dict(trials=[t["trial"] for t in ts], plain_duets=ks)
    ax.set_xticks(range(len(arms)))
    ax.set_xticklabels([a[1] for a in arms], fontsize=8)
    ax.set_ylim(-0.6, 11.4)
    ax.set_yticks([0, 2, 4, 6, 8, 10])
    ax.set_ylabel("exact plain duets (of 10)", fontsize=8.5, color=INK2)
    style(ax)
    ax.set_title("Plain-half duets reproduced exactly, one point per trial", loc="left", fontsize=11, color=INK, pad=14)
    fig.text(0.01, 0.005, "Sonnet 5.5 xhigh. Top row: pooled exact/total. Clean-note files carry extra isolated notes.",
             fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path.with_suffix(".svg"))
    fig.savefig(path.with_suffix(".png"), dpi=200)
    plt.close(fig)
    return data


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    S = sonnet_trials()
    d = dict(fig1_trials=fig1(S, out / "fig1-trials"), fig3_duets=fig3(S, out / "fig3-duets"))
    (out / "fig-trials-data.json").write_text(json.dumps(d, indent=1) + "\n")


if __name__ == "__main__":
    main()
