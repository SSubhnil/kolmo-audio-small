# Figure scripts: how each figure of the blog post is drawn from the trial data

The blog post "A long-horizon failure of coding agents, made small enough to study" investigates where coding agents fail long tasks, with kolmo-audio-small as its case study. Its nine figures are drawn from the released data by the scripts in `figsrc/`, which also compute the numbers in the captions. The SVG and caption files beside this README are the figures as published.

| Figure | What it shows | Script | Output |
|---|---|---|---|
| 1 | One full mix as the agent's task: hidden presets and notes, the synthesiser, the audio | `figsrc/fig-task.py` | `fig-task.svg` |
| 2 | Plain and separated onsets in two duets | `figsrc/fig-onsets.py` | `fig-onsets.svg` |
| 3 | Solos and duets made exact in each unaided trial | `figsrc/fig-unaided.py` | `fig-unaided.svg` |
| 4 | Full mixes made exact in every trial of the six arms, with what each arm adds and tests | `figsrc/fig-ladder.py` | `fig-ladder.svg` |
| 5 | Two presets with the same decay slope | `figsrc/fig-envelopes.py` | `fig-envelopes.svg` |
| 6 | The reference solver's candidate presets narrowing as audio is heard | `figsrc/fig-candidates.py` | `fig-candidates.svg` |
| 7 | How each trial spent its time budget, and when it ran `check.py` | `figsrc/fig-anatomy.py` | `fig-anatomy.svg` |
| 8 | Six other models in the unaided arm and the presets arm | `figsrc/fig-models.py` | `fig-models.svg` |
| 9 | The offline replay of one unaided trial's code (in the post's Method notes) | `figsrc/fig-wall.py` | `fig-wall.svg` |

Each caption is in `<name>.caption.md`. The scripts for Figures 4 to 8 write their caption file. The scripts for Figures 1, 2, 3 and 9 print the numbers that their captions use. `fig-anatomy.py` also writes `fig-anatomy.notes.md`, the time-asleep shares given in Method notes N10 of the post.

## What the scripts read

- From the dataset: `analysis/` (as `blog-jobs/analysis/`) and the build report `build-reports/kolmo_ctl2/kolmo-audio-ctl2-v2.report.json` (as `tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json`).
- From this repository: the synthesiser (`blog/kolmo-audio-ctl2-v2/environment/synth/`), and the note grammars and the builder configuration (`tools/taskbuild/kolmo/`, `tools/taskbuild/kolmo_ctl2/`).
- From `figsrc/`:
  - `traj-compact.json`: the step times and commands of the 23 Claude Sonnet 5.5 trials of the six arms, extracted from the trajectories;
  - `check-runs.json`: the steps that ran `check.py`;
  - `replay-table.md`: the table of the offline replay;
  - `reader-C.json`: the third reader's behaviour codes;
  - `regen.py`: regenerates the true parameters of the duets and full mixes from their seeds and checks each file against the build report.
- Shared code: `figlib.py` (palette, fonts and the shared grid of Figures 3 and 4) and `armgrid.py` (the full mixes by half).

## How to run

Lay the dataset out as `REPRODUCE.md` section 1 describes and copy the build report to the path above. Then, from this folder:

```bash
export KOLMO_REPO=/path/to/kolmo-audio-small     # the folder that holds tools/taskbuild
python3 figsrc/fig-ladder.py                     # writes fig-ladder.svg and fig-ladder.caption.md here
```

The scripts need Python 3 with numpy. `figsrc/paths.py` resolves the three roots, and output goes to this folder. `KOLMO_OUT` overrides the root of the output, which is written to `$KOLMO_OUT/figures/`. If `cairosvg` is installed, `figlib.py` also writes a PNG beside each SVG.
