# Figures

## Figures of the updated post

The files in `updated-2026-12-23/` are the figures of [*Reverse engineering with coding agents*](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/), updated 23 December 2026. Figures 3 and 5 of the post are interactive and have no file here. The script `updated-2026-12-23/figsrc/draw.py` draws the eleven files below from the dataset. It needs numpy. Run it from the repository root:

```bash
KOLMO_DATA=/path/to/kolmo-audio-small-data python3 figures/updated-2026-12-23/figsrc/draw.py
```

| File in `updated-2026-12-23/` | Figure in the post | What it shows |
|---|---|---|
| `fig-task.svg` | 1 | The task: hidden settings, the synthesiser and the audio file |
| `fig-kinds.svg` | 2 | A solo, a duet and a full mix, as separate instruments and as their sum |
| `fig-results.svg` | 4 | Share of files that each model reproduced unaided, by level |
| `fig-tokens.svg` | 6 | Tokens written by the time a trial had reproduced ten duets |
| `fig-cost.svg` | 7 | Charge per reproduced file, unaided |
| `fig-trajectory.svg` | 8 | Files reproduced over time in the fastest unaided trial that passed |
| `fig-level.svg` | 9 | The resting levels that one solver tried, and a correct level that it missed |
| `fig-fall.svg` | 10 | How a resting level follows from the fall of one note |
| `fig-presets.svg` | 11 | Full mixes reproduced in each trial, unaided and with presets |
| `fig-cost-presets.svg` | 12 | Charge per reproduced file for Claude Sonnet 5.6, unaided and with presets |
| `fig-arms.svg` | 13 | Full mixes reproduced by Claude Sonnet 5.5 with each kind of help |

## Figures of the first version

The nine figures below and their numbers belong to the [first version of the post](https://github.com/SSubhnil/ssubhnil.github.io/blob/ad0b820aad31edf5669a8beb5ae552c0f21394f7/src/content/blog/long-horizon-failure-coding-agents.md), published on 6 December 2026. The scripts in `figsrc/` draw them from the released data and compute the numbers in their captions. The SVG and caption files beside this README are the figures as first published. The table uses the words of that version: an *arm* is a condition, and a file is *exact* when it is reproduced.

| Figure | What it shows | Script | Output |
|---|---|---|---|
| 1 | One full mix as the agent's task: hidden presets and notes, the synthesiser, the audio | `figsrc/fig-task.py` | `fig-task.svg` |
| 2 | Plain and separated onsets in two duets | `figsrc/fig-onsets.py` | `fig-onsets.svg` |
| 3 | Solos and duets exact in each unaided trial | `figsrc/fig-unaided.py` | `fig-unaided.svg` |
| 4 | Exact full mixes in every trial of the six arms, with what each arm adds and tests | `figsrc/fig-ladder.py` | `fig-ladder.svg` |
| 5 | Two presets with the same decay slope | `figsrc/fig-envelopes.py` | `fig-envelopes.svg` |
| 6 | The reference solver's candidate presets narrowing as audio is heard | `figsrc/fig-candidates.py` | `fig-candidates.svg` |
| 7 | How each trial spent its time budget, and when it ran `check.py` | `figsrc/fig-anatomy.py` | `fig-anatomy.svg` |
| 8 | Six other models in the unaided arm and the presets arm | `figsrc/fig-models.py` | `fig-models.svg` |
| 9 | The offline replay of one unaided trial's code (in the first version's Method notes) | `figsrc/fig-wall.py` | `fig-wall.svg` |

Each caption is in `<name>.caption.md`. The scripts for Figures 4 to 8 write their caption file. The scripts for Figures 1, 2, 3 and 9 print the numbers that their captions use. `fig-anatomy.py` also writes `fig-anatomy.notes.md`, the time-asleep shares given in Method notes N10 of the first version.

### What the scripts read

- From the dataset: `analysis/` (as `blog-jobs/analysis/`) and the build report `build-reports/kolmo_ctl2/kolmo-audio-ctl2-v2.report.json` (as `tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json`).
- From this repository: the synthesiser (`blog/kolmo-audio-ctl2-v2/environment/synth/`), and the note grammars and the builder configuration (`tools/taskbuild/kolmo/`, `tools/taskbuild/kolmo_ctl2/`).
- From `figsrc/`:
  - `traj-compact.json`: the step times and commands of the 23 Claude Sonnet 5.5 trials of the six arms, extracted from the trajectories;
  - `check-runs.json`: the steps that ran `check.py`;
  - `replay-table.md`: the table of the offline replay;
  - `reader-C.json`: the third reader's behaviour codes;
  - `regen.py`: regenerates the true parameters of the duets and full mixes from their seeds and checks each file against the build report.
- Shared code: `figlib.py` (palette, fonts and the shared grid of Figures 3 and 4) and `armgrid.py` (the full mixes by half).

### How to run

Lay the dataset out as `REPRODUCE.md` section 1 describes and copy the build report to the path above. Then, from this folder:

```bash
export KOLMO_REPO=/path/to/kolmo-audio-small     # the folder that holds tools/taskbuild
KOLMO_OUT=$KOLMO_REPO python3 figsrc/fig-ladder.py   # writes fig-ladder.svg and fig-ladder.caption.md in figures/
```

The scripts need Python 3 with numpy. `figsrc/paths.py` resolves the three roots. For these scripts, unlike `draw.py`, `KOLMO_OUT` names the folder that contains `figures/`. If `cairosvg` is installed, `figlib.py` also writes a PNG beside each SVG.
