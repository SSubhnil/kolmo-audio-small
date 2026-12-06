"""regen: regenerate every duet and full-mix file's true parameters from seeds and verify them.

load() returns {file name: {"f": file dict (presets, events, channels), "half": "plain"|"separated",
"rep": per_file entry of the build report}}. Plain files come from kolmo/grammar.py, separated files from
kolmo_ctl2/grammar_sep.py, with the config kolmo/configs/a.json. Every file is checked against the report: note count
and SHA-256 of the rendered WAV (synth.render, synth.wav_bytes). A mismatch raises AssertionError.
Solo files are skipped (the figures do not use them). Nothing under REPO/ is written.
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import REPO, WORK, OUT
import sys, json, hashlib
sys.dont_write_bytecode = True
R = REPO + ""
sys.path[:0] = [R + "tools/taskbuild/kolmo", R + "tools/taskbuild/kolmo_ctl2",
                R + "blog/kolmo-audio-ctl2-v2/environment/synth"]
import grammar, grammar_sep, synth  # noqa

REPORT = R + "tools/taskbuild/kolmo_ctl2/out/kolmo-audio-ctl2-v2.report.json"
CFG = R + "tools/taskbuild/kolmo/configs/a.json"
_cache = None

def load(check_sha=True):
    global _cache
    if _cache is not None:
        return _cache
    cfg = json.load(open(CFG))
    out = {}
    for r in json.load(open(REPORT))["per_file"]:
        if r["kind"] == "solo":
            continue
        if r["half"] == "separated":
            f, _meta = grammar_sep.make_file(cfg, r["seed"], r["kind"])
        else:
            f = grammar.make_file(cfg, r["seed"], r["kind"])
        assert len(f["events"]) == r["notes"], (r["name"], len(f["events"]), r["notes"])
        if check_sha:
            sha = hashlib.sha256(synth.wav_bytes(synth.render(f), f["channels"])).hexdigest()
            assert sha == r["sha"], (r["name"], "sha mismatch")
        out[r["name"]] = {"f": f, "half": r["half"], "rep": r}
    _cache = out
    return out

if __name__ == "__main__":
    d = load()
    print(len(d), "files, note counts and SHA-256 all match the report")
