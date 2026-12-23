"""Paths and trial loader of draw.py.

KOLMO_DATA names a local copy of the dataset ssubhnil/kolmo-audio-small (README.md of the figures folder says which files are read).
load_trials() returns one dict per trial: model, arm, trial, exact (set of file names reproduced from recovered settings), passed.
Sources and checks:
- analysis/updated-2026-12-23/trials.json: the 47 trials of Claude Sonnet 5.5, Claude Sonnet 5.6, Mistral 5 Flash and Qwen4 35B A3B;
- trials/<job>/<task>__<trial>/verifier/metrics.json: the exact files of every trial by name;
- analysis/presets-side-2026-12-22.json: the counted unaided trials of the other models, and counts per kind and half, checked here;
- analysis/free-models-2026-11-14.json: Dots-3 Note Preview (all counts are 0);
- blog/kolmo-audio-ctl2-v2/tests/halves.json: kind (solo, duet, full) and half of every file.
A file stored as audio is not counted (trials.json, stored_audio_files; one file in one trial).
"""
import glob, json, os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.environ.get("KOLMO_OUT", os.path.dirname(HERE)).rstrip("/") + "/"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE))) + "/"
DATA = os.environ["KOLMO_DATA"].rstrip("/") + "/"
NEW = DATA + "analysis/updated-2026-12-23/"
TASK = REPO + "blog/kolmo-audio-ctl2-v2/"
PARAMS = DATA + "tasks/kolmo-audio-ctl2-v2/solution/params.json"
HALVES = json.load(open(TASK + "tests/halves.json"))["files"]
FILES = sorted(HALVES)
KIND = {f: HALVES[f]["kind"] for f in FILES}
OF_KIND = {k: [f for f in FILES if KIND[f] == k] for k in ("solo", "duet", "full")}
NAMES = {
    "claude-sonnet-5-6": "Claude Sonnet 5.6", "mistral-5-flash": "Mistral 5 Flash",
    "claude-sonnet-5-5": "Claude Sonnet 5.5", "qwen4-35b-a3b": "Qwen4 35B A3B",
    "deepseek/deepseek-v4.1-flash": "DeepSeek V4.1 Flash", "z-ai/glm-5.3-flash": "GLM-5.3-Flash",
    "meta/muse-spark-1.3-contributor": "Muse Spark 1.3", "nvidia/nemotron-3-ultra-550b-a55b:free": "Nemotron 3 Ultra",
    "nvidia/nemotron-3.5-lightning:free": "Nemotron 3.5 Lightning", "cohere/north-mini-code:free": "North Mini Code",
    "dots-studio/dots-3-note-preview:free": "Dots-3 Note Preview"}
SIDE = {"mistralai/mistral-5-flash": "mistral-5-flash", "qwen/qwen4-35b-a3b": "qwen4-35b-a3b"}


def _metrics(trial):
    hits = glob.glob(f"{DATA}trials/{trial}/verifier/metrics.json")
    assert len(hits) == 1, (trial, hits)
    return json.load(open(hits[0]))


def load_trials():
    out = []
    for r in json.load(open(NEW + "trials.json")):
        d = _metrics(r["trial_dir"].removeprefix("trials/"))
        ex = {f for f, ok in d["files_exact_by_name"].items() if ok}
        assert set(d["files_exact_by_name"]) == set(FILES) and set(r["stored_audio_files"]) <= ex
        ex -= set(r["stored_audio_files"])
        assert len(ex) == r["exact_total"] and r["passed"] == (d["reward"] == 1), r["trial"]
        assert sum(KIND[f] == "full" for f in ex) == r["plain_full"] + r["separated_full"]
        out.append(dict(model=r["model"], arm=r["arm"], trial=r["trial"], exact=ex, passed=r["passed"]))
    side = json.load(open(DATA + "analysis/presets-side-2026-12-22.json"))["models"]
    for m in side:                       # the other models: their counted unaided trials
        for job in m["baseline_trials"] if m["model"] not in SIDE else []:
            d = _metrics(job + "/*__*")
            ex = {f for f, ok in d["files_exact_by_name"].items() if ok}
            out.append(dict(model=m["model"], arm="unaided", trial=job, exact=ex, passed=d["reward"] == 1))
    # Dots-3 Note Preview: the readout gives 0 exact files in every trial
    dots = [m for m in json.load(open(DATA + "analysis/free-models-2026-11-14.json"))["models"] if "dots-3" in m["model"]]
    assert len(dots) == 1 and len(dots[0]["trials"]) == dots[0]["n_valid"]
    assert all(c["raw_exact"] == 0 and c["from_parameters"] == 0 for c in dots[0]["counts"].values())
    out += [dict(model=dots[0]["model"], arm="unaided", trial=j, exact=set(), passed=False) for j in dots[0]["trials"]]
    # counts per model in the unaided arm agree with the parameters-only readout
    for m in side:
        key = SIDE.get(m["model"], m["model"])
        ts = [t for t in out if t["model"] == key and t["arm"] == "unaided"]
        assert len(ts) == len(m["baseline_trials"]) == m["n_valid"], key
        for cell, c in m["counts"].items():
            half, kind = cell.split("/")
            n = sum(KIND[f] == kind and HALVES[f]["half"] == half for t in ts for f in t["exact"])
            assert [n, len(ts) * sum(KIND[f] == kind and HALVES[f]["half"] == half for f in FILES)] == c["baseline"], (key, cell)
    assert {t["model"] for t in out} == set(NAMES)
    for t in out:
        assert t["passed"] == (len(t["exact"]) == len(FILES)), t["trial"]
    return out
