# Figure scripts of the blog post

These scripts draw the nine figures of "A long-horizon failure of coding agents, made small enough to study" and compute the numbers in their captions. `figsrc/` holds the scripts and three small data files; the SVG files and caption files beside this README are their output.

| Figure | Script | Output |
|---|---|---|
| 1, the task | `figsrc/fig-task.py` | `fig-task.svg` |
| 2, plain and separated onsets | `figsrc/fig-onsets.py` | `fig-onsets.svg` |
| 3, the unaided arm | `figsrc/fig-unaided.py` | `fig-unaided.svg` |
| 4, the six arms | `figsrc/fig-ladder.py` | `fig-ladder.svg` |
| 5, the same-slope ambiguity | `figsrc/fig-envelopes.py` | `fig-envelopes.svg` |
| 6, the reference solver's candidates | `figsrc/fig-candidates.py` | `fig-candidates.svg` |
| 7, budget use | `figsrc/fig-anatomy.py` | `fig-anatomy.svg` |
| 8, the offline replay | `figsrc/fig-wall.py` | `fig-wall.svg` |
| 9, other models | `figsrc/fig-models.py` | `fig-models.svg` |

## What the scripts read

- From the dataset: `analysis/` (as `blog-jobs/analysis/`) and the build report `build-reports/kolmo_ctl2/kolmo-audio-ctl2-v2.report.json` (as `tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json`).
- From this repository: the synthesiser (`blog/kolmo-audio-ctl2-v2/environment/synth/`), the note grammars and the builder configuration (`tools/taskbuild/kolmo/`, `tools/taskbuild/kolmo_ctl2/`).
- From `figsrc/`: `traj-compact.json` (step times and commands of the 23 Claude Sonnet 5.5 trials, extracted from the trajectories), `check-runs.json` (the steps that ran `check.py`), `replay-table.md` (the table of the offline replay), `reader-C.json` (the third reader's behaviour codes).

## How to run

Lay the dataset out as `REPRODUCE.md` section 1 describes, copy the build report to the path above, then from this folder:

```bash
export KOLMO_REPO=/path/to/kolmo-audio-small     # the folder that holds tools/taskbuild
python3 figsrc/fig-ladder.py                     # writes fig-ladder.svg and fig-ladder.caption.md here
```

The scripts need Python 3 with numpy and no other package. `figsrc/paths.py` resolves the three roots; `KOLMO_OUT` overrides where output is written.
