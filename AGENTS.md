# AGENTS.md: guide for AI agents and automated tools

## What this repository is

This repository contains the task directories and builders of a study, with its reference solver, harness configurations, analysis scripts and figures. The study is reported in the blog post ["Reverse engineering with coding agents"](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/), first published on 6 December 2026 as "A long-horizon failure of coding agents, made small enough to study" and updated on 23 December 2026. It evaluates eleven language models as coding agents on kolmo-audio-small, a small reverse-engineering task. In the task, an agent receives 39 audio files and the source code of the synthesiser that made them, which uses integer arithmetic only. It must submit a program of at most 63,000 bytes that writes every file again byte for byte, so it has to recover the settings of each file. Some trials give the agent help, such as part of the answer.

The tasks form a practice set. The synthesiser, the seeds and every file's true settings are public, so the answers are public by construction. Do not report scores on these tasks as held-out results.

The audio, answer keys, trial records and analysis files are in the dataset https://huggingface.co/datasets/ssubhnil/kolmo-audio-small. The dataset has its own AGENTS.md.

## Map

| Path | Contains |
|---|---|
| `blog/` | The 16 task directories (Harbor task format). |
| `tools/taskbuild/kolmo/` | Synthesiser (`synth.py`), note grammar (`grammar.py`), packer, task template, family builder. |
| `tools/taskbuild/kolmo_ctl2/` | Builder of the base task `kolmo-audio-ctl2-v2`; post-trial scorers. |
| `tools/gen/` | Clean-note builds, clip-free build, reference gate. |
| `tools/blog/` | Builders of the task versions (`make_*_task.sh`), egress inspectors (`egress/`) and their tests (`test_gateway_inspect*.py`), readouts (`*.py`, among them `s56_readout.py` and `presets_side_readout.py`), reference solver (`base_ref/`), OpenCode agent class (`oc_agent.py`). |
| `tools/mswea-300v2*.yaml` | The eleven mini-swe-agent configurations named in the trial records. Claude Sonnet 5.6 used `-s56-high` and `-s56-xhigh`, Mistral 5 Flash `-orp-mistral`, Qwen4 35B A3B `-orp-qwen`. |
| `tools/litellm-registry-s56.json` | The litellm entry of Claude Sonnet 5.6, which a trial of that model has to mount. |
| `figures/` | The nine figures of the first version of the post (SVG), their captions, and the scripts that draw them (`figures/figsrc/`). |
| `figures/updated-2026-12-23/` | The static SVG figures of the updated post. |
| `figures/updated-2026-12-23/figsrc/` | `draw.py` (with `common.py` and `figlib.py`), which draws these figures from the dataset. |
| `README.md`, `REPRODUCE.md` | Overview; commands. |
| `CITATION.cff`, `references.bib` | Citation metadata; BibTeX for this work and its references. |

Read first, by purpose:

- Understand the task: `blog/kolmo-audio-ctl2-v2/instruction.md` (what the agent sees), then `blog/kolmo-audio-ctl2-v2/README.md` (task notes, never shown to the agent), then `blog/kolmo-audio-ctl2-v2/environment/synth/synth.py`.
- Rebuild audio from seeds: `REPRODUCE.md` section 2; `tools/taskbuild/kolmo_ctl2/build.py`, `tools/taskbuild/kolmo_ctl2/config.json`, `tools/taskbuild/kolmo/configs/a.json`.
- Read the task description of a condition: `blog/<task>/instruction.md`; the Vocabulary below names the task of each condition.
- Find a trial's trajectory: in the dataset, `trials/<job>/<task>__<id>/agent/mini-swe-agent.trajectory.json` (OpenCode trials: `agent/opencode.txt` and `agent/trajectory.json`). The index is the dataset's `trial-index.tsv`.
- Find per-trial results: in the dataset, `trials/<job>/<task>__<id>/verifier/metrics.json` and `verifier/reward.json`.
- Reproduce a figure or table of the first version: `tools/blog/figs_2026_11_29.py` and `tools/blog/fig_trials_2026_11_29.py` (outputs in the dataset under `analysis/figures-2026-11-29/` and `analysis/c-2026-11-29/figures/`). The nine figures of the first version are drawn by the scripts in `figures/figsrc/` (one script per figure; `figures/README.md` lists them and what they read). Their output, the SVG and caption files, is in `figures/`.

## Vocabulary

Use the first term of each entry. "Old" names the word of the first version of the post, which folder names, file names and analysis files still use.

- coding agent: a language model and a harness.
- harness: the software that runs the commands that the model requests and returns the results. All trials that the post reports used mini-swe-agent 2.4.6. The `-oc` and `-ocor` tasks use OpenCode, and the post reports no trial on them.
- synthesiser: the program that turns settings into an audio file.
- settings (old: parameters): the notes and presets of a file.
- note: one sound of an instrument, with a start time, a length, a pitch and a loudness.
- preset: how an instrument sounds, for example how quickly its notes fade. Many notes share one preset. Old: shared parameters (presets), local parameters (notes).
- instrument (old: part).
- level: the difficulty of a file, which is solo, duet or full mix.
- solo: a file in which one instrument plays, with silence between its notes.
- duet: a file in which two instruments play together, a lead and a bass.
- full mix (old: full): a file in which five or six instruments play together, drums among them.
- reproduced (old: exact, made exact): a file is reproduced when the recovered settings produce an identical file. An agent reproduces a file.
- trial: one attempt of a model at the task.
- call (old: step): one request to the language model, which answers with the next command to run.
- budget: 175 minutes and 300 calls per trial. Each command stops after 120 seconds.
- passes: a trial passes when all 39 files are reproduced and the program is within the size limit.
- size limit (old: T): 63,000 bytes, and 65,000 bytes with clean notes.
- condition (old: arm): a set of trials on one version of the task.
- unaided: the agent receives only the synthesiser and the audio files (`kolmo-audio-ctl2-v2`; for other models `-or` and `-orp`).
- with presets (old: presets arm): the agent also receives every preset (`-presets`; for other models `-presets-or` and `-presets-orp`).
- hint: one paragraph of advice on how to search (`-hint`).
- value list: a list of every value that each setting of a preset can have (`-vocab`).
- clean note: a single note that uses a given preset while nothing else sounds. One clean note for each preset is added to every duet and full mix.
- clean notes, not mentioned (old: not told): the task description does not mention the clean notes (`-c2a`, `-c2b`).
- clean notes, mentioned (old: told): one added sentence mentions them (`-c2a-told`, `-c2b-told`).
- solver: the program that an agent writes to find the settings.
- reference solver (`tools/blog/base_ref/` in the repository): the separately written solver of note N8 of the post. A separate Claude session wrote it in about three hours, outside any trial. It uses the value list, and the session was told which files have notes that all start alone.
- plain half, separated half (note N7 of the post): in the plain half of the duets and full mixes, notes of different instruments may start on the same sample; in the separated half, every note starts alone.
- onset: the moment a note starts.
- starting archive: the program shipped with the task, which writes no files.

## Data schema (in the dataset)

- A job folder `trials/<YYYY-MM-DD__HH-MM-SS>/` contains `config.json`, `job.log`, `lock.json`, `result.json` and one trial folder `<task>__<id>/`. Queue marker files (`CHECK10`, `INFRA`, `LOST`, `MODELCHECK`, `DONE_LOGGED`) appear in some job folders.
- A trial folder contains `config.json`, `result.json`, `trial.log`, often `exception.txt`, `agent/` (trajectory and harness log), `artifacts/` (the archive the agent built under `artifacts/app/dist/`, the egress log under `artifacts/var/log/egress/`, `manifest.json`) and `verifier/` (`metrics.json`, `reward.json`, `reward.txt`, `test-stdout.txt`, `egress.jsonl`).
- Queue folders (`run-c`, `arm-hint`, `arm-presets`, `c1-vocab`, `c2a`, `c2b`, `told-a`, `told-b`, `s56-*`, `*-sched`) contain `status.log`; which trials count as valid is written there.
- Conditions and models to trial folders: the dataset's `trial-index.tsv` and its README.

### Numbers behind the results

The analysis files are in the dataset. They use the old words: `arm` (condition), `exact` (reproduced), `steps` (calls), `full` (full mix), `not-told` and `told` (clean notes not mentioned and mentioned).

| Result of the updated post | File in the dataset |
|---|---|
| Files reproduced by level and half, calls and minutes, for Claude Sonnet 5.5, Claude Sonnet 5.6, Mistral 5 Flash and Qwen4 35B A3B in every condition they ran (Figures 5, 11 and 13, and four rows of Figure 4) | `analysis/updated-2026-12-23/trials.json` |
| Claude Sonnet 5.6, unaided and with presets, per trial and summed | `analysis/s56-readout-2026-12-23.json` |
| The other models, unaided and with presets | `analysis/presets-side-2026-12-22.json`; Dots-3 Note Preview in `analysis/free-models-2026-11-14.json` |
| Progress: the call and minute at which each file was first shown to be reproduced (Figures 5 and 8, section "Time") | `analysis/updated-2026-12-23/progress.json` |
| Tokens and charges (Figures 6, 7 and 12) | `analysis/updated-2026-12-23/cost.json`, `cost-per-file.json` |
| Behaviour of the agent's code (Table 3 in note N5) | `analysis/updated-2026-12-23/behaviour-codes.json` |
| Repeated runs of one agent's solver (Table 4 in note N6) | `analysis/updated-2026-12-23/repeated-solver-runs.md` |

`analysis/updated-2026-12-23/README.md` states how these numbers were made. The scripts that produced `progress.json`, `cost.json` and `behaviour-codes.json`, and the code of the repeated solver runs, are not released.

Earlier analysis files cover the trials of the first version only:

- `analysis/figures-2026-11-29/tables.md` and `data.json` (arm tables), `analysis/c-2026-11-29/duet-tests.json` (duet test), `analysis/c-2026-11-29/trial-level.json`, `analysis/c-2026-11-29/behaviour-coding.json` (code behaviour table), `analysis/c-2026-11-29/stopping.json` (stopping), `analysis/c-2026-11-29/open-models.json`, `analysis/presets-side-2026-11-26.json`, `analysis/free-models-2026-11-14.json` (other models), `analysis/c1c2-2026-11-29.json` (value lists and clean notes), `analysis/told-2026-11-29.json` (clean notes, mentioned), `analysis/base-ref-2026-11-29/` (reference solver).

### Finding the trials of a model

- Select rows of `trial-index.tsv` by the columns `task`, `model` and `harness_config`. The task names the condition. For Claude Sonnet 5.6, `harness_config` also names the reasoning effort (`tools/mswea-300v2-s56-high.yaml` or `-s56-xhigh.yaml`).
- `trial-index.tsv` lists every trial folder, counted or not. `analysis/updated-2026-12-23/trials.json` lists the counted trials of the four models that it covers.
- Two folders of Claude Sonnet 5.6 are not counted: `trials/2026-12-22__10-40-05/` (the API key was rejected) and `trials/2026-12-22__14-03-57/` (a monitoring script stopped it after nine calls, and another trial replaced it).
- A non-empty `exception` does not by itself exclude a trial. One trial of Mistral 5 Flash and two of Qwen4 35B A3B with presets ended when the agent's own command stopped the harness, and they count as failed.
- `cost_usd` of single steps in `trajectory.json` divides the total in proportion to the tokens written, so it is not the charge of the step. Charges are in `analysis/updated-2026-12-23/cost.json`.
- Only trajectories of models other than Claude contain reasoning text. It covers most or all calls, except for Muse Spark 1.3, where it covers few. The thinking blocks of the Claude models are empty except for a signature.

## Ground rules

- Rely on the files in this repository and the dataset, and on the blog post. Do not infer results that neither the post nor the analysis files contain.
- Quote results, terms and limits from the updated [blog post](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/). Analysis files, and figures and folders of the first version, use the old words listed under Vocabulary.
- Some statements of the first version are superseded, among them that no agent reproduced a full mix unaided and that only Claude Sonnet 5.5 reproduced duets unaided. The post lists them in "Changes in this version".
- Counts are descriptive. Each condition has 3 to 6 trials per model. Quote counts with their denominators (for example "60 of 84 full mixes"). Small differences between models are not reliable, and the files of one trial are not independent observations.
- Keep the stated limits when summarising: one task, one harness, one budget and scoring rule, and few trials. The task is shorter than the 20-hour task it comes from, and the agents had the synthesiser's source and an exact check. Full mixes have more instruments and also more notes than duets. The most capable models of other companies were not tested. The two Claude Sonnet models ran six weeks apart, and their reasoning-effort settings may not be equivalent. The task files have been public since 6 December 2026, and Claude Sonnet 5.6, Mistral 5 Flash and Qwen4 35B A3B ran after that date. Claude agents read the trials, and no model of another company checked their work.
- Keep the post's strength of claim. The trials do not explain why the models differ, or why some unaided trials of Claude Sonnet 5.6 passed and others failed. The presets show that recovering them is an obstacle, and they do not show why. Hint, value list and clean notes were tested with Claude Sonnet 5.5 only. The size of the effect of the clean notes is uncertain, because the results differed between two versions of the files.
- Report a mismatch between these files, the dataset and the post as a GitHub issue, with the form "Problem in the task, code or data". Do not correct a result locally and report the corrected value as the study's.
- Cite the work with the BibTeX in `README.md` (section "Citation"); `references.bib` contains the same entries and the BibTeX of the works that the code and the task build on; `CITATION.cff` contains the citation metadata. Licences: MIT for code, CC BY 4.0 for data.

## How to run builds, trials and analyses

- Rebuild the audio of a task from seeds and check it against `environment/audio.sha256`: `REPRODUCE.md` section 2.
- Run one trial: `REPRODUCE.md` section 3. The API key is your own. A trial of Claude Sonnet 5.6 must mount `tools/litellm-registry-s56.json`; mini-swe-agent ignores a missing registry file without a message.
- Recompute an analysis file: `REPRODUCE.md` section 4.
- Draw the static figures of the updated post: `KOLMO_DATA=/path/to/kolmo-audio-small-data python3 figures/updated-2026-12-23/figsrc/draw.py` (needs numpy and a local copy of the dataset).
- Draw a figure of the first version: `figures/README.md`.
