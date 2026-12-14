# AGENTS.md: guide for AI agents and automated tools

## What this repository is

This repository belongs to an investigation of where coding agents fail long tasks. Its case study is kolmo-audio-small: one failure on a 20-hour benchmark task, rebuilt as a task of under three hours in which only the recovery of parameters can fail. The repository contains the task and its builders, the reference solver, the harness configurations and the analysis scripts. In the task, an agent receives audio files and the source of the synthesiser that rendered them, which uses integer arithmetic only, and must write a program that regenerates every file byte for byte from recovered parameters. Each explanation of the failure becomes one arm, a set of trials on a version of the task that adds its own kind of information.

The tasks form a practice set. The synthesiser, the seeds and every file's true parameters are public, so the answers are public by construction. Do not report scores on these tasks as held-out results.

The audio, answer keys and trial records are in the dataset https://huggingface.co/datasets/ssubhnil/kolmo-audio-small. The dataset has its own AGENTS.md.

## Map

| Path | Contains |
|---|---|
| `blog/` | The 16 task directories (Harbor task format). |
| `tools/taskbuild/kolmo/` | Synthesiser (`synth.py`), note grammar (`grammar.py`), packer, task template, family builder. |
| `tools/taskbuild/kolmo_ctl2/` | Builder of the base task `kolmo-audio-ctl2-v2`; post-trial scorers. |
| `tools/gen/` | Clean-note builds, clip-free build, reference gate. |
| `tools/blog/` | Arm builders (`make_*_task.sh`), egress inspectors (`egress/`), readouts (`*.py`), reference solver (`base_ref/`), OpenCode agent class (`oc_agent.py`). |
| `tools/mswea-300v2*.yaml` | The seven mini-swe-agent configurations named in the trial records. |
| `figures/` | The blog post's figures (SVG), their captions, and the scripts that draw them (`figures/figsrc/`). |
| `README.md`, `REPRODUCE.md` | Overview; commands. |
| `CITATION.cff`, `references.bib` | Citation metadata; BibTeX for this work and its references. |

Read first, by purpose:

- Understand the task: `blog/kolmo-audio-ctl2-v2/instruction.md` (what the agent sees), then `blog/kolmo-audio-ctl2-v2/README.md` (task notes, never shown to the agent), then `blog/kolmo-audio-ctl2-v2/environment/synth/synth.py`.
- Rebuild audio from seeds: `REPRODUCE.md` section 2; `tools/taskbuild/kolmo_ctl2/build.py`, `tools/taskbuild/kolmo_ctl2/config.json`, `tools/taskbuild/kolmo/configs/a.json`.
- Read an arm's instruction: `blog/<task>/instruction.md`; the arm-to-task table is in `README.md`.
- Find a trial's trajectory: in the dataset, `trials/<job>/<task>__<id>/agent/mini-swe-agent.trajectory.json` (OpenCode trials: `agent/opencode.txt` and `agent/trajectory.json`). The index is the dataset's `trial-index.tsv`.
- Find per-trial results: in the dataset, `trials/<job>/<task>__<id>/verifier/metrics.json` and `verifier/reward.json`.
- Reproduce a figure or table: `tools/blog/figs_2026_11_29.py` and `tools/blog/fig_trials_2026_11_29.py` (outputs in the dataset under `analysis/figures-2026-11-29/` and `analysis/c-2026-11-29/figures/`). The blog post's nine figures are drawn by the scripts in `figures/figsrc/` (one script per figure; `figures/README.md` lists them and what they read). Their output, the SVG and caption files, is in `figures/`.

## Vocabulary (as the blog post uses it)

- early commitment, unused evidence, stopping with budget left: the three weaknesses that reports on agent failures describe, and that the post studies. In early commitment, agents commit to an approach early and keep it after it fails. In unused evidence, agents gather or receive evidence and then leave it unused. In stopping with budget left, agents stop while work remains and budget is left. The post uses each name for a weakness reported in the literature, and offers none of them as the explanation of the failure in this task.
- trial: one run of an agent on the task.
- arm: a set of trials on one version of the task.
- exact: a file is exact when the agent's program writes it byte for byte.
- reproduce: the agent reproduces a file when it recovers the file's parameters so that its own program writes the file again byte for byte.
- a trial passes: every file is exact and the archive is under T.
- solo: one part playing notes with silence between them, so every note is heard alone.
- duet: a lead and a bass playing together.
- full mix: drums (kick, snare, hi-hat) added to the lead and the bass, sometimes with a pad.
- onset: the moment a note starts.
- same-sample onsets: two notes that start on exactly the same sample.
- plain half: the duets and full mixes in which same-sample onsets may occur.
- separated half: the duets and full mixes in which every part plays at its own fixed offset from the beat, so no two notes start on the same sample.
- preset: the settings every note of one part shares in one file, chiefly attack, decay, sustain and release.
- note: one note event, which sets the start, length, pitch, loudness, instrument and preset of one sound of one part.
- shared parameters: the presets.
- local parameters: the notes.
- clean notes: one note per preset played alone, added to each duet and full mix.
- not-told arm: clean notes present; the instruction does not mention them (`kolmo-audio-ctl2-v2-c2a`, `-c2b`).
- told arm: clean notes present; one sentence in the instruction states that they exist (`-c2a-told`, `-c2b-told`).
- unaided arm: the base task with no added information (`kolmo-audio-ctl2-v2`).
- hint arm: one paragraph of advice on how to search (`-hint`).
- value-list arm: the lists of values each preset field can take (`-vocab`).
- presets arm: each file's true presets given, notes hidden (`-presets`). The arm changes two conditions at once: the agent knows the preset values and the sound of each part.
- reference solver: a search that keeps every candidate preset until the audio rules it out (`tools/blog/base_ref/solver.py`). A separate Claude session wrote it in about three hours, outside any trial's budget and knowing the two obstacles of the post (the same-slope ambiguity of the envelope, and the same-sample onset of several notes that opens every plain full mix). It received the audio, the synthesiser source, the value lists and which full mixes are separated. It reproduced every separated full mix and no plain one.
- starting archive: the archive shipped with the task, whose program writes no files (`environment/dist_starter/decompress.py`).
- size limit T: the largest archive size that can pass, three times the size of an archive that contains the synthesiser and every file's true parameters.
- budget: 175 minutes and 300 steps per trial; each command stops after 120 seconds.
- step: one model call, which may run several commands.
- harness: the agent scaffold that gives the model a shell (mini-swe-agent; OpenCode in the `-oc` and `-ocor` tasks).

## Data schema (in the dataset)

- A job folder `trials/<YYYY-MM-DD__HH-MM-SS>/` contains `config.json`, `job.log`, `lock.json`, `result.json` and one trial folder `<task>__<id>/`. Queue marker files (`CHECK10`, `INFRA`, `LOST`, `MODELCHECK`, `DONE_LOGGED`) appear in some job folders.
- A trial folder contains `config.json`, `result.json`, `trial.log`, often `exception.txt`, `agent/` (trajectory and harness log), `artifacts/` (the archive the agent built under `artifacts/app/dist/`, the egress log under `artifacts/var/log/egress/`, `manifest.json`) and `verifier/` (`metrics.json`, `reward.json`, `reward.txt`, `test-stdout.txt`, `egress.jsonl`).
- Queue folders (`run-c`, `arm-hint`, `arm-presets`, `c1-vocab`, `c2a`, `c2b`, `told-a`, `told-b`, `*-sched`) contain `status.log`; which trials count as valid is written there.
- Arms and models to trial folders: the dataset's `trial-index.tsv` and its README.
- Numbers behind the results: `analysis/figures-2026-11-29/tables.md` and `data.json` (arm tables), `analysis/c-2026-11-29/duet-tests.json` (duet test), `analysis/c-2026-11-29/trial-level.json`, `analysis/c-2026-11-29/behaviour-coding.json` (code behaviour table), `analysis/c-2026-11-29/stopping.json` (stopping), `analysis/c-2026-11-29/open-models.json`, `analysis/presets-side-2026-11-26.json`, `analysis/free-models-2026-11-14.json` (other models), `analysis/c1c2-2026-11-29.json` (value lists and clean notes), `analysis/told-2026-11-29.json` (told arm), `analysis/base-ref-2026-11-29/` (reference solver).

## Ground rules

- Rely on the files in this repository and the dataset, and on the [blog post](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/). Do not infer results that the analysis files do not contain.
- The study has 3 to 6 trials per arm on one main model (Claude Sonnet 5.5). Counts are descriptive. Quote counts with their denominators (for example "0 of 84 full mixes").
- Keep the stated limits when summarising: one main model, one harness, one budget, one example task; arms compared by counts only, with no test between arms; and whether agents fail the 20-hour task for the same reasons was not tested.
- Keep the post's strength of claim. The presets arm changes two conditions at once. The told agents reproduced more full mixes than the not-told agents, and one told trial passed, while the number of trials with at least one exact full mix stayed the same. The told trials ran two days after the not-told trials, and the clean-note files exist in two builds. The unaided agent reproduced separated duets more often than plain duets, and the separated duets differ in more than their onsets. In the value-list trials the value lists alone did not suffice. Stopping with time and steps left may be consistent with the all-or-nothing reward. The reference solver shows that a search keeping candidates suffices on the separated full mixes, and whether candidate-keeping is the necessary part is not shown. Six other models, unaided, failed on the duets, and no larger Claude model ran on the current version of the task.
- Report a mismatch between these files, the dataset and the post as a GitHub issue, with the form "Problem in the task, code or data". Do not correct a result locally and report the corrected value as the study's.
- `tools/blog/first_error.py` also reads three pilot trials run on an earlier harness; they are not in the dataset, so its pilot rows cannot be recomputed.
- Cite the work with the BibTeX in `README.md` (section "Citation"); `references.bib` contains the same entries and the BibTeX of every work the README cites; `CITATION.cff` contains the citation metadata. Licences: MIT for code, CC BY 4.0 for data.

## How to run builds, trials and analyses

- Rebuild the audio of a task from seeds and check it against `environment/audio.sha256`: `REPRODUCE.md` section 2.
- Run one trial: `REPRODUCE.md` section 3. The API key is your own.
- Recompute an analysis file: `REPRODUCE.md` section 4. `python3 tools/blog/duet_tests_2026_11_29.py OUT.json` reproduces `analysis/c-2026-11-29/duet-tests.json` up to the timestamp and floating-point rounding.
- Draw a figure of the post: `figures/README.md`.
