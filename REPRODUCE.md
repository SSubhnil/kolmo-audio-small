# Reproducing the study

These steps rebuild the tasks of kolmo-audio-small from seeds, run a trial, and recompute the numbers and figures of the blog post on where coding agents fail long tasks. Run all commands from the repository root.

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
# the family builder; one config, one task (kolmo-audio-a is the first version's corpus, seed 4101)
python3 tools/taskbuild/kolmo/build.py tools/taskbuild/kolmo/configs/a.json --task-dir DIR

# the base task kolmo-audio-ctl2-v2 (reads blog/kolmo-audio-a-disclosed-v2, including its solution/params.json)
bash tools/taskbuild/kolmo_ctl2/build.sh

# the clean-note builds kolmo-audio-ctl2-v2-c2a and -c2b
bash tools/gen/build.sh

# the instruction and presets arms
bash tools/blog/make_arm_task.sh hint
bash tools/blog/make_arm_task.sh presets
bash tools/blog/make_arm_task.sh vocab
bash tools/blog/make_arm_task.sh told blog/kolmo-audio-ctl2-v2-c2a
bash tools/blog/make_arm_task.sh told blog/kolmo-audio-ctl2-v2-c2b

# the clip-free control
taskset -c 0,1 uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/gen/noclip_build.py
```

`tools/taskbuild/kolmo/build.py` writes to `build/<name>` unless `--task-dir` is given. In `blog/kolmo-audio-a-disclosed-v2` the agent's image also holds the synthesiser's source.

`audio.sha256` lists SHA-256 digests of the decoded WAV files, not of the FLAC files. To decode the 14 full mixes of `kolmo-audio-ctl2-v2` and check them (needs `soundfile`):

```bash
python tools/blog/base_ref/decode_wavs.py OUT_DIR
```

The 39 WAV files of `kolmo-audio-ctl2-v2` regenerate from seeds with the builder modules (`grammar.corpus`, `grammar_sep.make_file`, `coincidence.count`, `synth.render`, `synth.wav_bytes`) and the name shuffle in `tools/taskbuild/kolmo_ctl2/config.json`, and match `blog/kolmo-audio-ctl2-v2/environment/audio.sha256`.

## 3. Run a trial

The command of the unaided arm (Claude Sonnet 5.5 at the xhigh effort setting). The API key is your own.

```bash
export ANTHROPIC_API_KEY=...
harbor run -p blog/kolmo-audio-ctl2-v2 -a mini-swe-agent -m anthropic/claude-sonnet-5-5 -k 1 -n 1 -o blog-jobs -y \
  --ak "version=2.4.6 --with litellm==1.104.6" --ak config_file=tools/mswea-300v2-xhigh.yaml --ak cost_limit=22
```

Other arms change `-p` (the task directory) and, for other models, `-m` and `config_file`. The pairs used are recorded in each trial's `config.json` and listed in the dataset's `trial-index.tsv`. The OpenCode tasks use `--agent-import-path oc_agent:OpenCodeBlog` with `tools/blog` on `PYTHONPATH`.

Each task's egress proxy admits only the model endpoint named in `environment/docker-compose.yaml` (`GATEWAY_HOST`, `api.anthropic.com` in the Anthropic tasks), and `environment/egress/gateway_inspect.py` pins the first model a trial calls. To use another provider, set `GATEWAY_HOST` and adapt the inspector; the `-or` and `-orp` tasks do this for OpenRouter.

A test of the inspector without model calls:

```bash
python3 tools/blog/test_gateway_inspect.py   # default: blog/kolmo-audio-a-disclosed-v2/environment/egress
```

## 4. Reproduce the analysis

With the layout of section 1 in place. This command reproduces `analysis/c-2026-11-29/duet-tests.json` up to the timestamp and floating-point rounding:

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
python tools/blog/presets_side_readout.py > OUT.json
python tools/blog/noclip_readout.py > OUT.json
python tools/blog/behaviour_coding.py merge CODING_DIR OUT.json
uv run -q --no-project --python 3.12 --with numpy==2.2.6 --with matplotlib python tools/blog/fig_trials_2026_11_29.py OUT_DIR
uv run --no-project --with numpy --with soundfile --with matplotlib python tools/blog/figs_2026_11_29.py OUT_DIR
uv run -q --no-project --with numpy python -I tools/blog/first_error.py --reuse
```

`tools/blog/first_error.py` also reads three pilot trials run on an earlier harness. They are not in the dataset, so its pilot rows cannot be recomputed. The behaviour-coding readers' judgements are in `analysis/c-2026-11-29/coding/`; the merge step combines them and does not recreate them.

The figures of the blog post are drawn by the scripts in `figures/figsrc/`; see `figures/README.md`.
