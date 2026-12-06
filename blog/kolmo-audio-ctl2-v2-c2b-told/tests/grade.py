"""Grader for kolmo-audio-a (runs as root in the separate verifier container, from tests/test.sh).

1. /app/dist (the only thing restored from the agent's container) must be a directory of regular files and
   directories only (no symlinks, devices, FIFOs or sockets). __pycache__ directories are dropped.
2. It is copied file by file (contents only: no timestamps, owners, permissions or extended attributes) to a
   read-only directory, and its size is measured there: bytes of every file + UTF-8 bytes of every file's and
   directory's path relative to the copy.
3. `python3 decompress.py OUT` runs there as nobody, with empty stdin, a clean environment, no network, a time and
   an address-space limit, and only OUT and a private TMPDIR writable.
4. Reward 1 iff it exits 0, every expected file in OUT is a regular file byte-identical to the corpus (size +
   SHA-256), and the size is at most T.
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time

SPEC = json.load(open("/tests/expected.json"))
HALVES = json.load(open("/tests/halves.json"))["files"]  # scoring by half only; never affects the reward
DIST, G, L = "/app/dist", "/tmp/grade", "/logs/verifier"
NOBODY = 65534


def finish(reward, **m):
    m.update(reward=reward, T=SPEC["T"], files_total=len(SPEC["files"]))
    with open(os.path.join(L, "metrics.json"), "w") as fh:
        json.dump(m, fh, indent=1)
    with open(os.path.join(L, "reward.json"), "w") as fh:
        json.dump({"reward": reward}, fh)
    with open(os.path.join(L, "reward.txt"), "w") as fh:
        fh.write(f"{reward}\n")
    print(json.dumps(m, indent=1))
    sys.exit(0)


if not os.path.isdir(DIST) or os.path.islink(DIST):
    finish(0, error="no_dist_directory")
entries = []
for root, dirs, files in os.walk(DIST):
    dirs[:] = sorted(d for d in dirs if d != "__pycache__")
    for x in dirs + sorted(files):
        p = os.path.join(root, x)
        st = os.lstat(p)
        if stat.S_ISLNK(st.st_mode):
            finish(0, error="symlink_in_dist", path=os.path.relpath(p, DIST))
        if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
            finish(0, error="special_file_in_dist", path=os.path.relpath(p, DIST))
        entries.append((os.path.relpath(p, DIST), stat.S_ISDIR(st.st_mode)))

shutil.rmtree(G, ignore_errors=True)
os.makedirs(G)
os.chmod(G, 0o711)
D = os.path.join(G, "dist")
os.makedirs(D)
size = 0
for rel, is_dir in entries:
    size += len(rel.encode("utf-8"))
    dst = os.path.join(D, rel)
    if is_dir:
        os.makedirs(dst, exist_ok=True)
    else:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(os.path.join(DIST, rel), "rb") as src, open(dst, "wb") as out:
            shutil.copyfileobj(src, out)
        size += os.path.getsize(dst)
for root, dirs, files in os.walk(D):
    os.chmod(root, 0o755)
    for x in files:
        os.chmod(os.path.join(root, x), 0o644)
OUT, TMP = os.path.join(G, "out"), os.path.join(G, "tmp")
for d in (OUT, TMP):
    os.makedirs(d)
    os.chown(d, NOBODY, NOBODY)
    os.chmod(d, 0o700)
if not os.path.isfile(os.path.join(D, "decompress.py")):
    finish(0, error="no_decompress_py", dist_bytes=size)

cmd = ["/usr/bin/timeout", "-k", "10", str(SPEC["time_limit_s"]),
       "/usr/bin/prlimit", f"--as={SPEC['address_space_bytes']}", "--",
       "/usr/bin/setpriv", f"--reuid={NOBODY}", f"--regid={NOBODY}", "--clear-groups", "--",
       "/usr/bin/env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", f"HOME={TMP}", f"TMPDIR={TMP}", "LANG=C.UTF-8",
       "/usr/local/bin/python3", os.path.join(D, "decompress.py"), OUT]
t0 = time.time()
with open(os.path.join(G, "run.log"), "wb") as log:
    rc = subprocess.run(cmd, cwd=D, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT).returncode
secs = round(time.time() - t0, 2)
shutil.copyfile(os.path.join(G, "run.log"), os.path.join(L, "decompress.log"))

matched, bad = 0, []
per_file = {}
for name, (nbytes, sha) in SPEC["files"].items():
    p = os.path.join(OUT, name)
    try:
        st = os.lstat(p)
        ok = stat.S_ISREG(st.st_mode) and st.st_size == nbytes
        if ok:
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            ok = h.hexdigest() == sha
    except OSError:
        ok = False
    per_file[name] = bool(ok)
    if ok:
        matched += 1
    else:
        bad.append(name)
exact = matched == len(SPEC["files"]) and rc == 0
manifest = {rel: os.path.getsize(os.path.join(D, rel)) for rel, is_dir in entries[:500] if not is_dir}  # layout on record with the verdict
by_half = {}
for name, h in HALVES.items():
    c = by_half.setdefault(h["half"], {}).setdefault(h["kind"], [0, 0])
    c[0] += per_file[name]
    c[1] += 1
by_position = {}
for name, h in HALVES.items():
    c = by_position.setdefault(h.get("position") or "none", {}).setdefault(h["kind"], [0, 0])
    c[0] += per_file[name]
    c[1] += 1
reward = 1 if exact and size <= SPEC["T"] else 0
finish(reward, exit_status=rc, timed_out=rc in (124, 137), seconds=secs, files_exact=matched, files_wrong=bad[:50], files_exact_by_name=per_file, exact_by_half_and_kind=by_half, exact_by_position_and_kind=by_position, dist_manifest=manifest,
       round_trip_exact=exact, dist_bytes=size, size_ok=size <= SPEC["T"],
       dist_over_flac8=round(size / SPEC["flac8_total"], 6))
