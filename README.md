# kolmo-audio-small

[![Blog post](https://img.shields.io/badge/Blog%20post-ssubhnil.github.io-16796e)](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/) [![Code on GitHub](https://img.shields.io/badge/GitHub-kolmo--audio--small-181717?logo=github)](https://github.com/SSubhnil/kolmo-audio-small) [![Dataset on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-dataset-FFD21E)](https://huggingface.co/datasets/ssubhnil/kolmo-audio-small) [![Code licence: MIT](https://img.shields.io/badge/code-MIT-blue)](https://opensource.org/license/mit) [![Data licence: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightblue)](https://creativecommons.org/licenses/by/4.0/)

**Why do coding agents fail long tasks?** Coding agents now work alone for hours, and when one fails a long task, its score does not show where the work went wrong. Finding out needs the same task run several times with one thing changed, and such comparisons are rarely run on long tasks.

This repository holds **kolmo-audio-small**, a task built for that comparison. It rebuilds one long-horizon failure, on FrontierSWE's 20-hour task Kolmogorov Audio Compression [1], as a task whose trials end within three hours. The agent receives short audio files and the source code of the synthesiser that rendered them. It must recover each file's parameters so that its own program writes every file again, byte for byte.

With the task come its version for every arm of the study, the reference solver and the analysis scripts of the blog post [*A long-horizon failure of coding agents, made small enough to study*](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/). The audio, the answer keys and the trial records are in the [dataset on Hugging Face](https://huggingface.co/datasets/ssubhnil/kolmo-audio-small).

<p align="center">
  <img src="figures/fig-task.svg" width="760" alt="One full mix: five parts, each with an envelope preset and its notes, rendered by the synthesiser into the audio the agent receives.">
</p>

<sub><b>The task.</b> One full mix, from its hidden parameters through the synthesiser to the audio the agent receives. Each grey lane is one part rendered alone, and the shape at its left is the envelope of that part's preset. A few presets are shared by many notes: this file has 5 presets and 252 notes.</sub>

## Giving the agent the synthesiser leaves one thing to fail

In FrontierSWE's task the generator of the audio is hidden. Here the agent receives the synthesiser's source, so only the recovery of each file's parameters can fail. Each trial has a budget of 175 minutes and 300 steps.

1. **Receive.** The agent gets 39 short audio files and the synthesiser's source. A *solo* is one part with silence between notes; a *duet* is a lead and a bass; a *full mix* adds drums and sometimes a sustained chord part.
2. **Recover.** It works out each file's presets and notes.
3. **Rebuild.** It writes an archive whose program writes every file again.
4. **Check.** A file is *exact* when every byte matches. A trial *passes* when every file is exact and the archive is under the size limit T.

One run of an agent on the task is a *trial*. A set of trials on one version of the task is an *arm*.

## The agent fails once many parts overlap, and a few handed-over presets make most full mixes exact

<p align="center">
  <img src="figures/fig-ladder.svg" width="680" alt="Grid of full mixes made exact in each trial of six arms. The unaided and hint arms are empty; the presets arm is mostly filled.">
</p>

<sub><b>Only the handed-over presets made most full mixes exact.</b> Each row is one Claude Sonnet 5.5 trial and each column one full mix; a filled square is a full mix the trial made exact. In the plain half, two notes may start on the same sample; in the separated half, no two notes do. Unaided: 0 of 84. Hint: 0 of 42. Value lists: 2 of 42, the same separated full mix in 2 trials. Clean notes, not told: 7 of 56, 6 of them in one trial. Clean notes, told: 24 of 56, from 2 trials. Presets: 35 of 42.</sub>

- **Unaided, the agent fails where parts overlap.** It made nearly every solo exact and no full mix exact.
- **A few handed-over presets made most full mixes exact.** A full mix has 5 or 6 presets against hundreds of notes. A paragraph of advice on how to search made no full mix exact.
- **Early audio fits several presets.** Two presets can render identical samples for the first part of a note. The agents' code committed to one preset at a note's onset and almost never kept alternatives until later audio separated them.
- **A search that keeps candidates made every separated full mix exact.** The reference solver keeps every candidate preset until the audio rules it out. It ran outside any trial's budget, was given the value lists and was told which full mixes are separated. It made every separated full mix exact and no plain full mix exact. Its fixes came from failures on the same files, so it shows only that such a search suffices on these files. It is in `tools/blog/base_ref/`.
- **Clean notes went mostly unused until the instruction named them.** Clean notes are one note per preset, played alone and added to every duet and full mix. Once one sentence named them, every agent used them and one trial passed. The number of trials that made at least one full mix exact stayed the same.

<p align="center">
  <img src="figures/fig-envelopes.svg" width="640" alt="Envelopes of two presets with the same decay slope; they render identical samples until about 50 ms, and the kick starts before that.">
</p>

<sub><b>Early audio fits two presets.</b> The first bass note of a separated full mix under its true preset and under a preset with the same decay slope. The two render identical samples for the first 49 ms. The kick starts 21 ms after the bass note, so the samples that tell the presets apart arrive mixed with another note.</sub>

> "My greedy decoder had no way to keep several candidates alive and choose later."
> <br><sub>Closing message of an agent in the hint arm.</sub>

<details>
<summary><b>Six other models did no better unaided</b></summary>
<p align="center"><img src="figures/fig-models.svg" width="720" alt="Share of files exact for six other models, unaided and with presets, beside Claude Sonnet 5.5."></p>

<sub>Share of files made exact by each model, unaided (upper bar) and with each file's presets handed over (lower bar). Each row has 3 trials per arm, except unaided Claude Sonnet 5.5 with 6; trials lost to provider or infrastructure errors are not counted. No trial of the six other models passed. GLM-5.3-Flash ran its unaided and presets trials on different providers, so its gain with presets cannot be separated from the change of provider.</sub>
</details>

The blog post gives the full argument, including how the agents spent their budget.

## Each arm adds help to the same base task

The base task is `kolmo-audio-ctl2-v2`, with its duets and full mixes in a plain and a separated half.

| Arm | Task directory | What the agent gets in addition |
|---|---|---|
| unaided | `kolmo-audio-ctl2-v2` | Nothing. This is the base task. |
| hint | `kolmo-audio-ctl2-v2-hint` | One paragraph of advice on how to search for presets. |
| value-list | `kolmo-audio-ctl2-v2-vocab` | The list of values each preset field can take. |
| clean notes, not told | `kolmo-audio-ctl2-v2-c2a`, `-c2b` | One note per preset, played alone, before or after the music of each duet and full mix. The files are longer, and T is 65,000 bytes. |
| clean notes, told | `kolmo-audio-ctl2-v2-c2a-told`, `-c2b-told` | The same notes, and one sentence in the instruction saying that they exist. |
| presets | `kolmo-audio-ctl2-v2-presets` | Each file's true presets. The notes stay hidden. |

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

**1. Get the code and the audio.** The audio, the answer keys and the presets live in the dataset.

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

Change `-p` to run another arm. In the Anthropic tasks, the container reaches only the Anthropic Messages API, and only for the first model a trial calls. To use another provider, set `GATEWAY_HOST` in the task's `environment/docker-compose.yaml` and adapt `environment/egress/gateway_inspect.py`. The `-or` and `-orp` tasks do this for OpenRouter.

**3. Rebuild the audio or reproduce the numbers.** [`REPRODUCE.md`](REPRODUCE.md) gives the builder commands and one command per analysis script. [`figures/README.md`](figures/README.md) explains how each figure of the post is drawn.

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

## Limits

The main results use one model (Claude Sonnet 5.5) in one harness with one budget, on one example task. No larger model ran on the current version of the task, and whether agents fail the 20-hour task for the same reasons was not tested. Each arm has three to six trials, so arms are compared by counts only, with no test between arms.

## Credit

The task idea comes from FrontierSWE's Kolmogorov Audio Compression task [1]. kolmo-audio-small, with its synthesiser, note grammars, builders and grader, is the contribution of this repository. No FrontierSWE code, data or text is included; the file names `check.py` and `decompress.py` follow that task. The task's name follows the KoLMogorov Test [2], in which a code model writes a program that prints a given sequence exactly. The harness is mini-swe-agent [3], and the task format and trial runner are Harbor [4]. The reference solver and the analysis scripts were also written for this study.

## Licence

Code: MIT ([`LICENSE`](LICENSE)). Data in the dataset: CC BY 4.0 ([`LICENSE-DATA`](LICENSE-DATA)).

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
