# kolmo-audio-small

[![Blog post](https://img.shields.io/badge/Blog%20post-ssubhnil.github.io-16796e)](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/) [![Code on GitHub](https://img.shields.io/badge/GitHub-kolmo--audio--small-181717?logo=github)](https://github.com/SSubhnil/kolmo-audio-small) [![Dataset on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-dataset-FFD21E)](https://huggingface.co/datasets/ssubhnil/kolmo-audio-small) [![Code licence: MIT](https://img.shields.io/badge/code-MIT-blue)](https://opensource.org/license/mit) [![Data licence: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightblue)](https://creativecommons.org/licenses/by/4.0/)

*[Reverse engineering with coding agents](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/)*

<sub>Blog post, first published 6 December 2026 as "A long-horizon failure of coding agents, made small enough to study"; updated 23 December 2026.</sub>

When a coding agent fails a long task, the final score does not show which part of the task stopped it. This repository contains kolmo-audio-small, a task built to find that part: it lasts less than three hours, its result is checked byte for byte, and it can be run again with one condition changed. The task is a smaller version of FrontierSWE's 20-hour task Kolmogorov Audio Compression [1].

A *coding agent* is a language model together with a *harness*, the software that runs the model's commands. The agent receives the source code of a small music *synthesiser* and 39 audio files made with it. It must recover the *settings* of every file: the *notes* that are played and the *presets* that describe how each instrument sounds. A file is *reproduced* when the recovered settings produce an identical file. The files are *solos* with one instrument, *duets* with two and *full mixes* with five or six.

The study compares eleven models in one harness, mini-swe-agent 2.4.6 [3]. A *condition* is a set of trials on one version of the task, and a *trial* is one attempt, with at most 175 minutes and 300 calls to the model. A trial *passes* when the program that the agent submits reproduces all 39 files within a size limit of 63,000 bytes. In the *unaided* condition, the agent receives no help. Claude Sonnet 5.6 and Claude Sonnet 5.5 had six unaided trials each, and every other model had three.

The audio, the correct settings and the trial records are in the [dataset on Hugging Face](https://huggingface.co/datasets/ssubhnil/kolmo-audio-small).

## Results

**Claude Sonnet 5.6 was the only model that reproduced full mixes unaided.** It reproduced every solo and every duet, and half of its trials passed. Mistral 5 Flash and Claude Sonnet 5.5 reproduced most solos and duets and no full mix. DeepSeek V4.1 Flash, GLM-5.3-Flash, Muse Spark 1.3 and Qwen4 35B A3B reproduced only solos.

<p align="center">
  <img src="figures/updated-2026-12-23/fig-results.svg" width="640" alt="Share of solos, duets and full mixes that each model reproduced unaided. Only Claude Sonnet 5.6 has a bar for full mixes, at 71 percent.">
</p>

<sub><b>Unaided results.</b> Share of the files at each level of difficulty that a model reproduced, averaged over its trials. Claude Sonnet 5.6 reproduced 60 of 84 full mixes. The four models in the last row, which reproduced no file, are Dots-3 Note Preview, Nemotron 3 Ultra, Nemotron 3.5 Lightning and North Mini Code.</sub>

**With the presets given, every trial of Claude Sonnet 5.6 passed.** In the *with presets* condition, the agent receives every preset, so only the notes remain to be found. Claude Sonnet 5.5 reproduced most full mixes in this condition. No model besides the two Claude Sonnet models passed a trial with presets.

<p align="center">
  <img src="figures/updated-2026-12-23/fig-presets.svg" width="640" alt="Full mixes reproduced in each trial, unaided and with presets, by Claude Sonnet 5.6, Mistral 5 Flash and Claude Sonnet 5.5.">
</p>

<sub><b>Unaided and with presets.</b> Each bar is one trial, and a full bar means all 14 full mixes, which a trial needs to pass. The total adds up the trials of a condition. With presets, Claude Sonnet 5.6 passed 6 of 6 trials, and Claude Sonnet 5.5 passed 2 of 3 and reproduced 35 of 42 full mixes.</sub>

**Other kinds of help had smaller effects than the presets on Claude Sonnet 5.5.** The kinds of help were a written *hint*, a *value list* of all possible preset values, and *clean notes*, added notes in which each preset sounds alone. The hint led to no full mix and the value list to two. The clean notes led to more, and most when the task description mentioned them. The size of that effect is uncertain, because the results differed between two versions of the files. These three kinds of help were tested with Claude Sonnet 5.5 only.

<p align="center">
  <img src="figures/updated-2026-12-23/fig-arms.svg" width="640" alt="Full mixes reproduced by Claude Sonnet 5.5 with each kind of help. The presets and the clean notes have the longest bars.">
</p>

<sub><b>Kinds of help, Claude Sonnet 5.5.</b> Each bar is one trial, and a full bar means all 14 full mixes. The first two rows repeat the trials with presets and unaided. Full mixes reproduced: hint 0 of 42, value list 2 of 42, clean notes not mentioned 7 of 56, clean notes mentioned 24 of 56. One of the four trials with mentioned clean notes passed, and all 24 of their full mixes came from two trials.</sub>

**The three models that reproduced duets used the same method.** With these models, the agents wrote a *solver*. This program tries candidate values from lists and keeps a change that makes more of the file identical. Some full mixes need a *resting level* (the loudness at which a long note stays) that was on no such list. In most of its unaided trials, Claude Sonnet 5.6 calculated such a value from the audio.

The [blog post](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/) reports the evidence for each result, the time, tokens and cost of the trials, and the reasons why trials failed.

## Conditions and task directories

The base task is `kolmo-audio-ctl2-v2`, and all directories are in `blog/`. The trials added on 23 December 2026 used the same audio, instructions and answers as the earlier trials of the same condition.

| Condition | Task directory | Additional help |
|---|---|---|
| unaided | `kolmo-audio-ctl2-v2` | None |
| with presets | `kolmo-audio-ctl2-v2-presets` | Every preset of every file |
| hint | `kolmo-audio-ctl2-v2-hint` | A paragraph of advice on the method of the solver |
| value list | `kolmo-audio-ctl2-v2-vocab` | All values that each setting of a preset can have |
| clean notes, not mentioned | `kolmo-audio-ctl2-v2-c2a`, `-c2b` | One clean note per preset in every duet and full mix |
| clean notes, mentioned | `kolmo-audio-ctl2-v2-c2a-told`, `-c2b-told` | The same notes, and one sentence about them |

The two versions of the clean-note files, `c2a` and `c2b`, differ in which files have the notes before the music and which after it. With clean notes, the size limit is 65,000 bytes.

Folder names, script names, task files and analysis files use older words:

| In the files | In the post and this README |
|---|---|
| parameters | settings |
| part | instrument |
| arm | condition |
| `vocab` | value list |
| not told | clean notes, not mentioned |
| `-told` | clean notes, mentioned |
| exact | reproduced |
| step | call |
| kind | level |

<details>
<summary>Other task directories</summary>

| Task directory | Use |
|---|---|
| `kolmo-audio-a-disclosed-v2` | An earlier task with 40 files and a size limit of 71,000 bytes, run with Claude Sonnet 5.5 and Claude Opus 5.5 |
| `kolmo-audio-ctl2-v2-or`, `-orp` | The base task for other models served through OpenRouter: `-or` for free models, `-orp` for the others |
| `kolmo-audio-ctl2-v2-presets-or`, `-presets-orp` | The task with presets for the same models |
| `kolmo-audio-ctl2-v2-presets-noclip-orp` | The task with presets and clip-free full mixes; no trial on it is reported |
| `kolmo-audio-ctl2-v2-oc`, `-ocor` | The base task for the OpenCode harness [5]; no trial on it is reported |

</details>

## Running a trial

You need Docker Engine 28 or later, Harbor 0.15.0 [4], the Hugging Face CLI (`pip install -U huggingface_hub`) and an Anthropic API key. A trial runs for up to 175 minutes.

**1. Get the code and the audio.** The audio, the correct settings and the presets are in the dataset.

```bash
git clone https://github.com/SSubhnil/kolmo-audio-small
cd kolmo-audio-small
hf download ssubhnil/kolmo-audio-small --repo-type dataset --include "tasks/*" --local-dir ../kolmo-audio-small-data
cp -r ../kolmo-audio-small-data/tasks/. blog/
```

**2. Run one trial.** This command runs one unaided trial of Claude Sonnet 5.6 at the `xhigh` reasoning effort, from the repository root. The mounted registry file is required: litellm 1.104.6 has no entry for this model, and without the entry the effort setting is not applied.

```bash
export ANTHROPIC_API_KEY=...
harbor run -p blog/kolmo-audio-ctl2-v2 -a mini-swe-agent -m anthropic/claude-sonnet-5-6 -k 1 -n 1 -o blog-jobs -y \
  --mounts "[{\"type\":\"bind\",\"source\":\"$PWD/tools/litellm-registry-s56.json\",\"target\":\"/tmp/mswea-config/litellm-registry.json\",\"read_only\":true}]" \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-s56-xhigh.yaml --ak cost_limit=22
```

Change `-p` to run another condition. Each task restricts the network to one model provider; [`REPRODUCE.md`](REPRODUCE.md#3-run-a-trial) explains how to use another one.

**3. Run other models, rebuild the audio or recompute results.** [`REPRODUCE.md`](REPRODUCE.md) lists the commands, and [`figures/README.md`](figures/README.md) lists the figures and their scripts.

## Repository layout

```text
blog/                          16 task directories (Harbor task format)
  kolmo-audio-ctl2-v2/           instruction.md, task.toml, environment/, tests/, solution/
tools/
  taskbuild/kolmo/               synthesiser (synth.py), note grammar, packers, task template, builder
  taskbuild/kolmo_ctl2/          builder of the base task, scorers
  gen/                           clean-note and clip-free builds, reference gate
  blog/                          condition builders, analysis scripts
  blog/egress/                   network inspectors
  blog/base_ref/                 reference solver
  mswea-300v2*.yaml              harness configurations
  litellm-registry-s56.json      model entry for Claude Sonnet 5.6
figures/                         figures of the first version
  figsrc/                        their scripts
  updated-2026-12-23/            figures of the updated post
    figsrc/                      their script, draw.py
REPRODUCE.md                   commands for builds and analyses
AGENTS.md                      a guide for AI agents that read this repository
```

Trial records name `blog/<task>` and `tools/mswea-300v2*.yaml`, so these paths are kept. The *reference solver* in `tools/blog/base_ref/` is the separately written solver of note N8 in the post.

## Practice set

The synthesiser, the seeds and the correct settings of every file are public. Use the tasks to practise, to study agent behaviour and to build new conditions. Do not report scores on them as held-out results. A held-out test needs new seeds that stay private.

## Limits

- The results come from one task, one harness and one budget, with three to six trials for each model and condition. Small differences between models are not reliable.
- The trials do not explain why the models differ, or why some unaided trials passed and others failed.
- The task is shorter than the 20-hour original, and the agents had the synthesiser's source code and an exact check.
- The task files have been public since 6 December 2026, and Claude Sonnet 5.6, Mistral 5 Flash and Qwen4 35B A3B ran after that date. No agent had internet access.
- The two Claude Sonnet models ran six weeks apart, and their reasoning-effort settings may not be equivalent.
- The description of the agents' methods rests on readings of the trials by Claude agents under the author's direction.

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
  title        = {Reverse engineering with coding agents},
  year         = {2026},
  month        = dec,
  howpublished = {Blog post},
  url          = {https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/},
  note         = {First published 6 December 2026 as "A long-horizon failure of coding agents, made small enough to study"; updated 23 December 2026}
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

The entries are also in `references.bib`. GitHub's "Cite this repository" button reads `CITATION.cff`.

## References

1. Rishyanth Kondra, Sanket Mhatre, Akshit Kumar and 18 others. *FrontierSWE v2: Testing Coding Agents at the Frontier of Software Engineering*. 2026. https://www.frontierswe.com. Task "Kolmogorov Audio Compression": https://www.frontierswe.com/tasks/audio-compression-csound. Code: https://github.com/Proximal-Labs/frontier-swe-v2.
2. Ori Yoran, Kunhao Zheng, Fabian Gloeckle, Jonas Gehring, Gabriel Synnaeve and Taco Cohen. The KoLMogorov Test: Compression by Code Generation. In *International Conference on Learning Representations (ICLR)*, 2025. https://arxiv.org/abs/2503.13992.
3. John Yang, Carlos E. Jimenez, Alexander Wettig, Kilian Lieret, Shunyu Yao, Karthik R. Narasimhan and Ofir Press. SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering. In *Advances in Neural Information Processing Systems (NeurIPS)*, 2024. https://arxiv.org/abs/2405.15793. This is the citation that mini-swe-agent (https://github.com/SWE-agent/mini-swe-agent) asks for; the study used mini-swe-agent 2.4.6.
4. Harbor Framework Team. *Harbor: A framework for evaluating and optimizing agents and models in container environments*. Software, 2026. https://doi.org/10.5281/zenodo.20953922 (concept DOI). The study used Harbor 0.15.0.
5. OpenCode contributors. *OpenCode*. Software, 2026. https://opencode.ai. Code: https://github.com/anomalyco/opencode.

The BibTeX for each reference is in `references.bib`.
