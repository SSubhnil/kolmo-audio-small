# kolmo-audio-small

[![Blog post](https://img.shields.io/badge/Blog%20post-ssubhnil.github.io-16796e)](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/) [![Code on GitHub](https://img.shields.io/badge/GitHub-kolmo--audio--small-181717?logo=github)](https://github.com/SSubhnil/kolmo-audio-small) [![Dataset on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-dataset-FFD21E)](https://huggingface.co/datasets/ssubhnil/kolmo-audio-small) [![Code licence: MIT](https://img.shields.io/badge/code-MIT-blue)](https://opensource.org/license/mit) [![Data licence: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightblue)](https://creativecommons.org/licenses/by/4.0/)

*A long-horizon failure of coding agents, made small enough to study*

Coding agents now work alone for hours. Reports on their failures describe three recurring weaknesses. Agents commit to an approach early (*early commitment*), leave evidence unused (*unused evidence*), and stop while work remains and budget is left (*stopping with budget left*). A solve rate does not show where in the process an agent fails. To find why an agent failed, a study must repeat the same task several times with one condition changed, and such comparisons are rarely run on a task of 20 hours.

kolmo-audio-small rebuilds one failure as a task of under three hours, to study where in the process the agent fails. The failure was observed on FrontierSWE's 20-hour task Kolmogorov Audio Compression [1]. The study examines this failure for the three weaknesses, and offers none of them as the explanation of the failure. The agent receives a synthesiser's source code and the audio files it rendered. It must recover each file's parameters so that its own program writes every file again byte for byte, and a file reproduced in this way is *exact*. The task gives the agent the synthesiser's source, which leaves only the recovery of parameters to fail. A file's parameters are many *notes* and a few *presets*. A note is one sound of one *part*, an instrument line. A preset contains the settings that every note of one part shares. The presets are therefore the *shared parameters*, and the notes are the *local parameters*. One run of the agent is a *trial*, and a trial *passes* when every file is exact and the agent's output is under a size limit. An *arm* is a set of trials on one version of the task. The versions differ in the information they add to the task. When one kind of information changes an agent's result, that kind shows where the agent fails.

This repository contains the task files for every arm, the analysis scripts of the blog post [*A long-horizon failure of coding agents, made small enough to study*](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/) and the reference solver, a search that keeps every candidate preset. The audio, the answer keys and the trial records are in the [dataset on Hugging Face](https://huggingface.co/datasets/ssubhnil/kolmo-audio-small).

The findings below come from the trials and from the reference solver. The blog post reports the evidence for each, and the figures below keep the post's figure numbers.

1. **The unaided agents failed where many parameters overlap in the output.** They reproduced nearly every *solo*, one part with silence between its notes. They reproduced no *full mix*, a file in which drums play with a lead, a bass and sometimes a sustained chord part (Figure 3).

2. **Agents given each file's presets reproduced most full mixes, and agents given advice on how to find them reproduced none.** The presets arm gives each file's presets, and the hint arm adds a paragraph of advice on how to search (Figure 4). The presets arm changes two conditions at once. The agent knows the preset values, and through them the sound of each part. The arm therefore tests the two together.

3. **The agents' code committed to one preset at a time.** In some files, two presets with the same decay slope render the same early samples (Figure 5). The agents' code chose one preset at the start of a note and, in most trials, revised it later when its render differed from new audio. It rarely kept several *candidates*, presets that still render the audio heard so far exactly (Table 1 of the post). The hint arm's advice says to keep every candidate that still matches. No hint-arm agent's final code kept candidates from one note to the next.

4. **A search that kept every candidate preset reproduced every full mix in which notes start one at a time, and none in which several notes start together.** In a *separated* full mix no two notes start on the same sample, and in a *plain* full mix some do. Outside any trial, a separate Claude session with knowledge the agents lacked wrote this search, the *reference solver*. The session knew the two obstacles, the same-slope presets of finding 3 and notes that start on the same sample. It also knew which full mixes are separated. The solver keeps every candidate preset until the audio rules it out. The solver shows that keeping candidates suffices on the separated full mixes. It does not show whether candidate-keeping is the necessary part of the search.

5. **Agents left evidence in the task mostly unused until it was named.** Two arms add *clean notes* to every file in which parts play together. The clean notes are one note for each preset, played alone. In the not-told arm the instruction does not mention the clean notes, and most agents wrote no code that used them as evidence for presets. In the told arm one sentence names them, and every agent fitted each clean note as a single note to recover its preset. The told agents reproduced more full mixes than the not-told agents, and one told trial passed, while the number of trials with at least one exact full mix stayed the same (Table 5 of the post). The told and not-told arms differ in more than the one sentence. The told trials ran two days after the not-told trials. The clean-note files exist in two builds that differ in where the clean notes are placed, and both told trials with an exact full mix ran on one build.

6. **The failing agents stopped with budget left.** Each trial has a budget of 175 minutes and 300 steps. The agents typically ran the task's check, `check.py`, for the first time near the end of their time, and the failing agents stopped with time and steps still left (Figure 7 of the post). Under the all-or-nothing reward, only a passing trial earns a reward of 1. Once a pass appears unattainable, further partial progress earns nothing, so stopping at that point may be consistent with the reward. No arm varied the reward or the harness, so the model, the reward and the harness all remain candidate causes of the stopping.

## Giving the agent the generator leaves only the recovery of parameters to fail

<p align="center">
  <img src="figures/fig-task.svg" width="760" alt="One full mix: five parts, each with an envelope preset and its notes, rendered by the synthesiser into the audio the agent receives.">
</p>

<sub><b>Figure 1. The task.</b> One full mix, from its hidden parameters through the synthesiser to the audio the agent receives. Each grey lane is one of the five parts rendered alone, and the shape at its left is the envelope of that part's preset. The window is the first 1.5 seconds and contains 16 of the file's 252 notes.</sub>

In FrontierSWE's task the generator of the audio is hidden. Here the agent receives the generator's source. Each trial has a budget of 175 minutes and 300 steps, where one step is one model call.

1. **Receive.** The agent receives 39 short audio files and the synthesiser's source. A *solo* is one part with silence between notes, a *duet* is a lead and a bass, and a full mix adds drums and sometimes a sustained chord part. The duets and full mixes are built in two halves. In the *plain half*, two notes may start on the same sample. In the *separated half*, no two notes do.
2. **Recover.** It determines each file's presets and notes.
3. **Rebuild.** It writes an archive whose program writes every file again. Stored together, the audio of all the files exceeds the size limit T, which is 63,000 bytes for the base task. A trial therefore passes only when the agent recovers the parameters.
4. **Check.** `check.py` reports at any time which files are exact. A trial that passes earns a reward of 1, and every other trial earns 0.

## A coding agent recovers parameters it observes alone and fails where many overlap

<p align="center">
  <img src="figures/fig-unaided.svg" width="680" alt="Grid of squares for the six unaided trials: solos almost all filled, plain duets partly, separated duets mostly.">
</p>

<sub><b>Figure 3. The unaided arm.</b> Solos and duets exact from recovered parameters in each of the 6 unaided trials. Each row is one trial, and squares are counts filled from the left. Separated duets were exact more often than plain duets in 4 trials and equally often in 2. One trial also stored the audio of one separated duet in its archive, and that file is not counted. No full mix was exact in any unaided trial.</sub>

## Agents given a few shared parameters reproduced most full mixes, and agents given advice on how to find them reproduced none

<p align="center">
  <img src="figures/fig-ladder.svg" width="560" alt="Grid of full mixes exact in each trial of six arms, each arm labelled with what it adds and what it tests. The unaided and hint arms are empty; the told arm and the presets arm are mostly filled.">
</p>

<sub><b>Figure 4. Six arms.</b> Exact full mixes in every Claude Sonnet 5.5 trial of the six arms. Each row is one trial, each column is one full mix, and a filled square is a full mix that was exact in that trial. The counts are 0 of 84 in the unaided arm, 0 of 42 in the hint arm, 2 of 42 in the value-list arm (the same separated full mix in 2 trials), 7 of 56 in the not-told arm (6 of them in one trial), 24 of 56 in the told arm (all of them in 2 trials) and 35 of 42 in the presets arm.</sub>

## Several answers produce the same early evidence, and agents rarely keep alternatives

<p align="center">
  <img src="figures/fig-envelopes.svg" width="640" alt="Envelopes of two presets with the same decay slope; they render identical samples until about 50 ms, and the kick starts before that.">
</p>

<sub><b>Figure 5. Two presets render the same early audio.</b> The first bass note of a separated full mix under its true preset and under a preset with the same decay slope. The two render identical samples for the first 49 ms. The kick starts 21 ms after the bass note, before the two presets diverge, so the samples that distinguish the two presets arrive summed with the kick.</sub>

> "My greedy decoder had no way to keep several candidates alive and choose later."
> <br><sub>Closing message of an agent in the hint arm.</sub>

The reference solver of finding 4 is in `tools/blog/base_ref/`. A separate Claude session wrote it in about three hours. The solver received the audio, the synthesiser source and the list of values each preset field can take. The changes made while debugging it were prompted by failures on the same files on which it was scored. The solver therefore shows only that such a search suffices on the separated full mixes.

<details>
<summary><b>Unaided, six other models failed on the duets</b></summary>
<p align="center"><img src="figures/fig-models.svg" width="720" alt="Share of files exact for six other models in the unaided arm and the presets arm, beside Claude Sonnet 5.5."></p>

<sub><b>Figure 8. Other models.</b> Exact files from recovered parameters for six other models in the unaided arm (upper track) and the presets arm (lower track), with Claude Sonnet 5.5 as the reference row. The teal fill is the share of files exact, and the count is printed wherever it is above zero. Every row has 3 valid trials per arm except the unaided Claude Sonnet 5.5 arm, which has 6; trials lost to provider or infrastructure errors are not counted. No trial in the six other rows passed. GLM-5.3-Flash ran its unaided and presets trials on different providers, so its gain with presets may result from the change of provider as well as from the presets.</sub>
</details>

The blog post presents the full argument, including how the agents spent their budget.

## Each arm tests one explanation of the failure on the same base task

The base task is `kolmo-audio-ctl2-v2`, with its duets and full mixes in a plain and a separated half.

| Arm | Task directory | What the agent receives in addition | What the arm tests |
|---|---|---|---|
| unaided | `kolmo-audio-ctl2-v2` | Nothing. This is the base task. | the baseline |
| hint | `kolmo-audio-ctl2-v2-hint` | One paragraph of advice on how to search for presets. | the search method |
| value-list | `kolmo-audio-ctl2-v2-vocab` | The list of values each preset field can take. | the values the search tries |
| clean notes, not told | `kolmo-audio-ctl2-v2-c2a`, `-c2b` | One note per preset, played alone, before or after the music of each duet and full mix. The files are longer, and T is 65,000 bytes. | unprompted use of the notes |
| clean notes, told | `kolmo-audio-ctl2-v2-c2a-told`, `-c2b-told` | The same notes, and one sentence in the instruction saying that they exist. | use of the notes once named |
| presets | `kolmo-audio-ctl2-v2-presets` | Each file's true presets. The notes stay hidden. | preset recovery as the failing step |

<details>
<summary>Other task directories in this repository</summary>

| Task directory | Use |
|---|---|
| `kolmo-audio-a-disclosed-v2` | The first version: 40 files, plain only, T = 71,000 bytes. Run with Claude Sonnet 5.5 and Claude Opus 5.5. |
| `kolmo-audio-ctl2-v2-or`, `-orp` | The base task for other models served through OpenRouter: `-or` for free-tier models, `-orp` for the others. |
| `kolmo-audio-ctl2-v2-presets-or`, `-presets-orp` | The presets arm for the same models. |
| `kolmo-audio-ctl2-v2-presets-noclip-orp` | The presets arm with clip-free full mixes. No trial on it is reported. |
| `kolmo-audio-ctl2-v2-oc`, `-ocor` | The base task run with the OpenCode harness [5]. No trial on it is reported. |

</details>

## One command runs a trial once the audio is in place

You need Docker Engine 28 or later, Harbor 0.15.0 [4], the Hugging Face CLI (`pip install -U huggingface_hub`) and an Anthropic API key. A trial runs for up to 175 minutes.

**1. Get the code and the audio.** The audio, the answer keys and the presets are in the dataset.

```bash
git clone https://github.com/SSubhnil/kolmo-audio-small
cd kolmo-audio-small
hf download ssubhnil/kolmo-audio-small --repo-type dataset --include "tasks/*" --local-dir ../kolmo-audio-small-data
cp -r ../kolmo-audio-small-data/tasks/. blog/
```

**2. Run one trial.** This is the command of the unaided arm, with mini-swe-agent 2.4.6 [3].

```bash
export ANTHROPIC_API_KEY=...
harbor run -p blog/kolmo-audio-ctl2-v2 -a mini-swe-agent -m anthropic/claude-sonnet-5-5 -k 1 -n 1 -o blog-jobs -y \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-xhigh.yaml --ak cost_limit=22
```

Change `-p` to run another arm. In the Anthropic tasks, the container can connect only to the Anthropic Messages API, and only for the first model a trial calls. To use another provider, set `GATEWAY_HOST` in the task's `environment/docker-compose.yaml` and adapt `environment/egress/gateway_inspect.py`. The `-or` and `-orp` tasks do this for OpenRouter.

**3. Rebuild the audio or reproduce the numbers.** [`REPRODUCE.md`](REPRODUCE.md) lists the builder commands and one command per analysis script. [`figures/README.md`](figures/README.md) explains how each figure of the post is drawn.

## The folders keep the paths that every trial record names

Trial records name `blog/<task>` and `tools/mswea-300v2*.yaml`, so these paths are kept.

```text
blog/                      the 16 task directories (Harbor task format)
  kolmo-audio-ctl2-v2/       instruction.md, task.toml, environment/, tests/, solution/
tools/
  taskbuild/kolmo/           synthesiser (synth.py), note grammar, packer, task template, builder
  taskbuild/kolmo_ctl2/      builder of the base task, scorers by half
  gen/                       clean-note and clip-free builds, reference gate
  blog/                      arm builders, analysis scripts, reference solver (base_ref/)
  mswea-300v2*.yaml          mini-swe-agent configurations used in the trials
figures/                   the post's figures and the scripts that draw them
REPRODUCE.md               commands for builds and analyses
AGENTS.md                  a guide for AI agents that read this repository
```

## The answers are public, so this is a practice set

The synthesiser, the seeds and every file's true parameters are public. Use the tasks to practise, to study agent behaviour and to build new arms. Do not report scores on them as held-out results. A held-out test needs new seeds that stay private.

## Limits of the evidence

The results come from one model, Claude Sonnet 5.5, in one harness with one budget, on one example task, with three to six trials per arm. Arms are therefore compared by counts only, with no test between arms. The study did not test whether the agent fails the 20-hour task for the same reasons. No larger Claude model ran on the current version of the task.

## Discussion

Questions and ideas go to [GitHub Discussions](https://github.com/SSubhnil/kolmo-audio-small/discussions). Corrections to the post and problems in the task, code or data go to [issues](https://github.com/SSubhnil/kolmo-audio-small/issues/new/choose), where each has its own form. Both are public, and posting needs a GitHub account.

## Credit

The task idea comes from FrontierSWE's Kolmogorov Audio Compression task [1]. This repository contributes kolmo-audio-small and its synthesiser, note grammars, builders and grader. No FrontierSWE code, data or text is included. The file names `check.py` and `decompress.py` follow that task. The task's name follows the KoLMogorov Test [2], in which a code model writes a program that prints a given sequence exactly. The harness is mini-swe-agent [3], and the task format and trial runner are Harbor [4]. The reference solver and the analysis scripts were also written for this study.

## Licence

The code is under MIT ([`LICENSE`](LICENSE)), and the data in the dataset are under CC BY 4.0 ([`LICENSE-DATA`](LICENSE-DATA)).

## Citation

Please cite the blog post. When you use the code directly, cite it as well.

```bibtex
@misc{subhnil2026longhorizon,
  author       = {Subhnil, Shubham},
  title        = {A long-horizon failure of coding agents, made small enough to study},
  year         = {2026},
  month        = dec,
  howpublished = {Blog post},
  url          = {https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/}
}

@software{subhnil2026kolmocode,
  author  = {Subhnil, Shubham},
  title   = {kolmo-audio-small: a small audio reverse-engineering task for studying coding-agent failures},
  year    = {2026},
  license = {MIT},
  url     = {https://github.com/SSubhnil/kolmo-audio-small}
}

@misc{subhnil2026kolmodata,
  author       = {Subhnil, Shubham},
  title        = {kolmo-audio-small (dataset)},
  year         = {2026},
  publisher    = {Hugging Face},
  howpublished = {Hugging Face dataset},
  note         = {Licensed under CC BY 4.0},
  url          = {https://huggingface.co/datasets/ssubhnil/kolmo-audio-small}
}
```

The same entries are in `references.bib`. GitHub's "Cite this repository" button reads `CITATION.cff`.

## References

1. Rishyanth Kondra, Sanket Mhatre, Akshit Kumar and 18 others. *FrontierSWE v2: Testing Coding Agents at the Frontier of Software Engineering*. 2026. https://www.frontierswe.com. Task "Kolmogorov Audio Compression": https://www.frontierswe.com/tasks/audio-compression-csound. Code: https://github.com/Proximal-Labs/frontier-swe-v2.
2. Ori Yoran, Kunhao Zheng, Fabian Gloeckle, Jonas Gehring, Gabriel Synnaeve and Taco Cohen. The KoLMogorov Test: Compression by Code Generation. In *International Conference on Learning Representations (ICLR)*, 2025. https://arxiv.org/abs/2503.13992.
3. John Yang, Carlos E. Jimenez, Alexander Wettig, Kilian Lieret, Shunyu Yao, Karthik R. Narasimhan and Ofir Press. SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering. In *Advances in Neural Information Processing Systems (NeurIPS)*, 2024. https://arxiv.org/abs/2405.15793. This is the citation that mini-swe-agent (https://github.com/SWE-agent/mini-swe-agent) asks for; the study used mini-swe-agent 2.4.6.
4. Harbor Framework Team. *Harbor: A framework for evaluating and optimizing agents and models in container environments*. Software, 2026. https://doi.org/10.5281/zenodo.20953922 (concept DOI). The study used Harbor 0.15.0.
5. OpenCode contributors. *OpenCode*. Software, 2026. https://opencode.ai. Code: https://github.com/anomalyco/opencode.

The BibTeX for each reference is in `references.bib`.
