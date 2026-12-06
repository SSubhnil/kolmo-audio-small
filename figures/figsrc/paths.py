"""Where the figure scripts read and write.

REPO: root of the project copy (holds blog-jobs/analysis, blog/, tools/taskbuild). Set KOLMO_REPO, or the scripts
      search upwards from this folder for a directory that holds tools/taskbuild.
WORK: this folder (traj-compact.json, check-runs.json, reader-C.json, replay-table.md).
OUT:  the folder that holds figsrc/ and figures/. Set KOLMO_OUT to override.
"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = HERE + "/"
OUT = os.environ.get("KOLMO_OUT", os.path.dirname(HERE)).rstrip("/") + "/"

def _find_repo():
    env = os.environ.get("KOLMO_REPO")
    if env:
        return env.rstrip("/") + "/"
    d = HERE
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "tools", "taskbuild")):
            return d + "/"
        d = os.path.dirname(d)
    sib = os.path.join(os.path.dirname(os.path.dirname(HERE)), "repo") 
    if os.path.isdir(os.path.join(sib, "tools", "taskbuild")):
        return sib + "/"
    raise SystemExit("set KOLMO_REPO to the project root (the folder that holds tools/taskbuild)")

REPO = _find_repo()
os.makedirs(OUT + "figures", exist_ok=True)
