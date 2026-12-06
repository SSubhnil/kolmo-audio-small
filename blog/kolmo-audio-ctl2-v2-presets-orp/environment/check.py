#!/usr/bin/env python3
"""Local check, run the way grading runs: python3 /app/check.py

Copies /app/dist (contents only, without __pycache__) to a temporary read-only directory, measures its size by
the task's rule, then runs `python3 decompress.py OUT` there as user nobody with empty stdin, a clean environment,
the time and address-space limits below, and /app/audio, /app/synth and /app/presets unreadable for the duration
(grading has none of them). Then compares every output file with /app/audio and prints the result against the size target T.
"""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

T = 63000
TIME_LIMIT_S = 900
ADDRESS_SPACE = 3221225472
AUDIO, DIST, SYNTH, PRESETS = "/app/audio", "/app/dist", "/app/synth", "/app/presets"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if os.path.islink(DIST) or not os.path.isdir(DIST):
        print(f"FAIL: {DIST} is missing or not a directory; grading needs {DIST}/decompress.py (reward 0)")
        return 1
    if not os.listdir(DIST):
        print(f"FAIL: {DIST} is empty; grading needs {DIST}/decompress.py (reward 0)")
        return 1
    top = os.path.join(DIST, "decompress.py")
    if os.path.islink(top) or not os.path.isfile(top):
        print(f"FAIL: {top} is missing or not a regular file (grading gives reward 0)")
        return 1
    G = tempfile.mkdtemp(prefix="kolmo-check-")
    os.chmod(G, 0o711)
    D, OUT, TMP = (os.path.join(G, x) for x in ("dist", "out", "tmp"))
    size = 0
    for root, dirs, files in os.walk(DIST):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for x in dirs + files:
            p = os.path.join(root, x)
            st = os.lstat(p)
            rel = os.path.relpath(p, DIST)
            if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
                print(f"FAIL: {rel} is not a regular file or directory (grading gives reward 0)")
                return 1
            size += len(rel.encode("utf-8"))
            dst = os.path.join(D, rel)
            if stat.S_ISDIR(st.st_mode):
                os.makedirs(dst, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(p, dst)
                size += os.path.getsize(dst)
    for root, dirs, files in os.walk(D):
        os.chmod(root, 0o755)
        for x in files:
            os.chmod(os.path.join(root, x), 0o644)
    for d in (OUT, TMP):
        os.makedirs(d)
        os.chown(d, 65534, 65534)
    hidden = [(d, stat.S_IMODE(os.stat(d).st_mode)) for d in (AUDIO, SYNTH, PRESETS) if os.path.isdir(d)]
    for d, _m in hidden:
        os.chmod(d, 0o700)
    t0 = time.time()
    try:
        rc = subprocess.run(
            ["timeout", "-k", "10", str(TIME_LIMIT_S), "prlimit", f"--as={ADDRESS_SPACE}", "--",
             "setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--",
             "env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", f"HOME={TMP}", f"TMPDIR={TMP}", "LANG=C.UTF-8",
             "/usr/local/bin/python3", os.path.join(D, "decompress.py"), OUT],
            cwd=D, stdin=subprocess.DEVNULL).returncode
    finally:
        for d, m in hidden:
            os.chmod(d, m)
    secs = time.time() - t0
    names = sorted(os.listdir(AUDIO))
    wrong = [n for n in names if not (os.path.isfile(os.path.join(OUT, n)) and not os.path.islink(os.path.join(OUT, n))
                                      and sha(os.path.join(OUT, n)) == sha(os.path.join(AUDIO, n)))]
    shutil.rmtree(G, ignore_errors=True)
    exact = not wrong and rc == 0
    print(f"exit status {rc}, {secs:.1f} s; files exact: {len(names) - len(wrong)}/{len(names)}")
    if wrong:
        print("  wrong or missing:", ", ".join(wrong[:12]) + (" ..." if len(wrong) > 12 else ""))
    print(f"dist size {size:,} bytes; target T = {T:,} bytes ({size / T:.2f} x T)")
    ok = exact and size <= T
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
