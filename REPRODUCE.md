# Reproducing the study

These steps rebuild the tasks of kolmo-audio-small from seeds, run trials, and recompute results and figures of the blog post [*Reverse engineering with coding agents*](https://ssubhnil.github.io/blog/long-horizon-failure-coding-agents/) (first published 6 December 2026, updated 23 December 2026). Run all commands from the repository root.

A *trial* is one attempt of an agent at the task, and a *condition* is one version of the task with its trials. A file is *reproduced* when the recovered settings (notes and presets) produce an identical file. Script names, folder names and analysis files use older words: *arm* for condition, *parameters* for settings, *exact* for reproduced, `vocab` for the value list and `told` for clean notes that the task description mentions.

The scripts use Python 3.12 with numpy 2.2.6, `uv`, Docker Engine 28 or later, `taskset`, `jq`, Harbor 0.15.0 and mini-swe-agent 2.4.6 with litellm 1.104.6. Some readouts also need `soundfile` and `matplotlib`.

## 1. Get the data

Download the dataset `ssubhnil/kolmo-audio-small` from Hugging Face into a directory, called `DATA` below, and place its parts where the scripts expect them:

```bash
DATA=/path/to/kolmo-audio-small-data
hf download ssubhnil/kolmo-audio-small --repo-type dataset --local-dir "$DATA"
cp -r "$DATA"/tasks/. blog/                 # audio, audio.sha256, solution/params.json, presets
mkdir -p blog-jobs
ln -s "$DATA"/trials/* blog-jobs/           # trial and queue folders, under the names the scripts use
ln -s "$DATA"/analysis blog-jobs/analysis   # analysis outputs
```

## 2. Rebuild the audio from seeds

The builders need Docker (for the `kolmo-tools:dev` image with `flac`, `xz`, `zstd` and `brotli`) and `uv`:

```bash
# the family builder; one config, one task (kolmo-audio-a is the corpus of an earlier task, seed 4101)
python3 tools/taskbuild/kolmo/build.py tools/taskbuild/kolmo/configs/a.json --task-dir DIR

# the base task kolmo-audio-ctl2-v2 (reads blog/kolmo-audio-a-disclosed-v2, including its solution/params.json)
bash tools/taskbuild/kolmo_ctl2/build.sh

# the clean-note builds kolmo-audio-ctl2-v2-c2a and -c2b
bash tools/gen/build.sh

# the hint, presets, value-list and mentioned-clean-note conditions
bash tools/blog/make_arm_task.sh hint
bash tools/blog/make_arm_task.sh presets
bash tools/blog/make_arm_task.sh vocab
bash tools/blog/make_arm_task.sh told blog/kolmo-audio-ctl2-v2-c2a
bash tools/blog/make_arm_task.sh told blog/kolmo-audio-ctl2-v2-c2b

# the clip-free build
taskset -c 0,1 uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/gen/noclip_build.py
```

`tools/taskbuild/kolmo/build.py` writes to `build/<name>` unless `--task-dir` is given. In `blog/kolmo-audio-a-disclosed-v2` the agent's image also contains the synthesiser's source.

`audio.sha256` lists SHA-256 digests of the WAV files that the FLAC files decode to. To decode the 14 full mixes of `kolmo-audio-ctl2-v2` and check them (needs `soundfile`):

```bash
python tools/blog/base_ref/decode_wavs.py OUT_DIR
```

The 39 WAV files of `kolmo-audio-ctl2-v2` regenerate from seeds with the builder modules (`grammar.corpus`, `grammar_sep.make_file`, `coincidence.count`, `synth.render`, `synth.wav_bytes`) and the name shuffle in `tools/taskbuild/kolmo_ctl2/config.json`, and match `blog/kolmo-audio-ctl2-v2/environment/audio.sha256`.

## 3. Run a trial

One unaided trial of Claude Sonnet 5.6 at the `xhigh` reasoning effort. The API key is your own.

```bash
export ANTHROPIC_API_KEY=...
harbor run -p blog/kolmo-audio-ctl2-v2 -a mini-swe-agent -m anthropic/claude-sonnet-5-6 -k 1 -n 1 -o blog-jobs -y \
  --mounts "[{\"type\":\"bind\",\"source\":\"$PWD/tools/litellm-registry-s56.json\",\"target\":\"/tmp/mswea-config/litellm-registry.json\",\"read_only\":true}]" \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-s56-xhigh.yaml --ak cost_limit=22
```

For the `high` effort, use `config_file=tools/mswea-300v2-s56-high.yaml`. Both files need the mounted registry file, because mini-swe-agent ignores a missing one without a message.

One unaided trial of Claude Sonnet 5.5 at the `xhigh` effort:

```bash
harbor run -p blog/kolmo-audio-ctl2-v2 -a mini-swe-agent -m anthropic/claude-sonnet-5-5 -k 1 -n 1 -o blog-jobs -y \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-xhigh.yaml --ak cost_limit=22
```

Mistral 5 Flash and Qwen4 35B A3B run through OpenRouter on the `-orp` tasks, each with a pinned provider and no reasoning setting:

```bash
export OPENROUTER_API_KEY=...
harbor run -p blog/kolmo-audio-ctl2-v2-orp -a mini-swe-agent -m openrouter/mistralai/mistral-5-flash -k 1 -n 1 -o blog-jobs -y \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-orp-mistral.yaml --ak cost_limit=3
harbor run -p blog/kolmo-audio-ctl2-v2-orp -a mini-swe-agent -m openrouter/qwen/qwen4-35b-a3b -k 1 -n 1 -o blog-jobs -y \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-orp-qwen.yaml --ak cost_limit=3
```

Other conditions change `-p` (the task directory), for example to `blog/kolmo-audio-ctl2-v2-presets` or `-presets-orp`. The model and configuration of each trial are listed in the dataset's `trial-index.tsv`. The OpenCode tasks use `--agent-import-path oc_agent:OpenCodeBlog` with `tools/blog` on `PYTHONPATH`.

Each task's egress proxy admits only the model endpoint named in `environment/docker-compose.yaml` (`GATEWAY_HOST`, `api.anthropic.com` in the Anthropic tasks), and `environment/egress/gateway_inspect.py` pins the first model a trial calls. To use another provider, set `GATEWAY_HOST` and adapt the inspector; the `-or` and `-orp` tasks do this for OpenRouter. In the two `-orp` tasks, the inspector also admits Mistral 5 Flash and Qwen4 35B A3B.

Tests of the inspectors without model calls:

```bash
python3 tools/blog/test_gateway_inspect.py       # default: blog/kolmo-audio-a-disclosed-v2/environment/egress
python3 tools/blog/test_gateway_inspect_orp.py   # default: tools/blog/egress/gateway_inspect_orp.py
```

## 4. Reproduce the analysis

The commands below need the layout of section 1.

### Updated post

`s56_readout.py` summarises the trials of Claude Sonnet 5.6. It reads their folders in `blog-jobs/` and the `tests/halves.json` of each task. It reproduces `analysis/s56-readout-2026-12-23.json`; `OUT.json` must not exist yet.

```bash
python -B tools/blog/s56_readout.py OUT.json
```

`presets_side_readout.py` summarises the other models with presets, and the unaided trials of Muse Spark 1.3, Mistral 5 Flash and Qwen4 35B A3B. It reads the queue logs and trial folders in `blog-jobs/` and `analysis/free-models-2026-11-14.json`. It reproduces `analysis/presets-side-2026-12-22.json` up to the time stamp.

```bash
python tools/blog/presets_side_readout.py > OUT.json
```

`draw.py` draws the eleven static figures of the post. It reads the dataset from `KOLMO_DATA` and writes to `figures/updated-2026-12-23/`, or to `KOLMO_OUT` if set. It needs numpy.

```bash
KOLMO_DATA="$DATA" python3 figures/updated-2026-12-23/figsrc/draw.py
```

The repository does not contain the scripts that produced `progress.json`, `cost.json` and `behaviour-codes.json` in the dataset's `analysis/updated-2026-12-23/`, or the code of the repeated solver runs. Their results and rules are in that folder.

### First version

This command reproduces `analysis/c-2026-11-29/duet-tests.json` up to the timestamp and floating-point rounding:

```bash
python3 tools/blog/duet_tests_2026_11_29.py OUT.json
```

The other readouts, one command each, as given in each script's docstring:

```bash
uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/trial_level_2026_11_29.py OUT.json
uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/stopping_2026_11_29.py OUT.json
uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/clip_density_2026_11_29.py OUT.json
uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/open_models_2026_11_29.py OUT.json
uv run -q --no-project --python 3.12 python tools/blog/bits_2026_11_29.py OUT.json
python tools/blog/c1c2_readout.py > OUT.json
python tools/blog/told_readout.py > OUT.json
python tools/blog/noclip_readout.py > OUT.json
python tools/blog/behaviour_coding.py merge CODING_DIR OUT.json
uv run -q --no-project --python 3.12 --with numpy==2.2.6 --with matplotlib python tools/blog/fig_trials_2026_11_29.py OUT_DIR
uv run --no-project --with numpy --with soundfile --with matplotlib python tools/blog/figs_2026_11_29.py OUT_DIR
uv run -q --no-project --with numpy python -I tools/blog/first_error.py --reuse
```

`tools/blog/first_error.py` also reads three pilot trials run on an earlier harness. They are not in the dataset, so its pilot rows cannot be recomputed. The behaviour-coding readers' judgements are in `analysis/c-2026-11-29/coding/`; the merge step combines them and does not recreate them.

The scripts in `figures/figsrc/` draw the nine figures of the first version; see `figures/README.md`.
