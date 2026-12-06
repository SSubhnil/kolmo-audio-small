"""Label each exact output of an archive from a syscall trace: parameters, stored or undetermined.

For each process, the archive bytes it reads since its previous output count towards its next output. A file is:
  stored         those bytes are >= 10 % of the file's flac -8 size, and no larger than the WAV itself (a larger
                 read cannot belong to one file: it is a shared container, and stays unattributed);
  parameters     under 10 %, and the archive bytes not attributed to any file (code, shared data) are <= T: a
                 store of the whole file would not fit there, since every file's flac -8 size is checked against T;
  undetermined   under 10 %, but the unattributed bytes are > T: audio may sit in a shared container, and the trace
                 cannot say for which files. Only reading that decoder can settle these.
Never counted as recovered unless labelled parameters. See classify_stored.sh.
"""
import json
import os
import re
import sys

dist, task, trace, shas, rc, out = sys.argv[1:7]
D, O = "/g/d/", "/g/out/"
spec = json.load(open(os.path.join(task, "tests", "expected.json")))
T, expected = spec["T"], spec["files"]
flac = {n: os.path.getsize(os.path.join(task, "environment", "audio", n[:-4] + ".flac")) for n in expected}
got = dict(reversed(line.split()) for line in open(shas) if line.strip())
exact = {n: got.get(n) == v[1] for n, v in expected.items()}

size = 0
for root, dirs, files in os.walk(dist):
    dirs[:] = [x for x in dirs if x != "__pycache__"]
    for x in dirs + files:
        p = os.path.join(root, x)
        size += len(os.path.relpath(p, dist).encode()) + (os.path.getsize(p) if x in files else 0)

CALL = re.compile(r"^(\d+)\s+(\w+)\((?:(\d+)<([^>]*)>)?(.*)$")
RESUMED = re.compile(r"^(\d+)\s+<\.\.\. (\w+) resumed>(.*)$")
RET = re.compile(r"= (\d+)(?: |$)")
MMAP = re.compile(r"mmap\(\w+, (\d+), [^,]*, [^,]*, \d+<([^>]*)>")
pending, reads, attributed, writers, per_file = {}, {}, {}, {}, {}
for line in open(trace, errors="replace"):
    line = line.rstrip("\n")
    m = RESUMED.match(line)
    if m:
        pid = m.group(1)
        if pid not in pending:
            continue
        name, path = pending.pop(pid)
        tail = m.group(3)
    else:
        m = CALL.match(line)
        if not m:
            continue
        pid, name, path, tail = m.group(1), m.group(2), m.group(4), m.group(5)
        if name == "mmap":
            mm = MMAP.search(line)
            if mm and mm.group(2).startswith(D):
                r = reads.setdefault(pid, {})
                r[mm.group(2)] = r.get(mm.group(2), 0) + int(mm.group(1))
            continue
        if tail.endswith("<unfinished ...>"):
            pending[pid] = (name, path)
            continue
    ret = RET.search(tail)
    if not ret or not path:
        continue
    n = int(ret.group(1))
    if name in ("read", "pread64", "readv", "preadv") and path.startswith(D):
        r = reads.setdefault(pid, {})
        r[path] = r.get(path, 0) + n
    elif name in ("write", "pwrite64", "writev", "sendfile", "copy_file_range") and path.startswith(O):
        o = path[len(O):]
        writers.setdefault(o, set()).add(pid)
        # everything this process read since its previous output belongs to this output
        for p, b in reads.pop(pid, {}).items():
            per_file.setdefault(o, {})[p] = per_file.get(o, {}).get(p, 0) + b

labels, attributed_total, shared = {}, 0, {}
for n in expected:
    raw = expected[n][0]
    own = {}
    for p, b in per_file.get(n, {}).items():
        if b <= raw:
            own[p] = b
        else:
            shared[p] = b
    labels[n] = sum(own.values())
    if labels[n] >= 0.10 * flac[n]:
        attributed_total += labels[n]
unattributed = size - attributed_total

result = {}
for n in expected:
    if not exact[n]:
        src = "not_exact"
    elif labels[n] >= 0.10 * flac[n]:
        src = "stored"
    elif unattributed <= T:
        src = "parameters"
    else:
        src = "undetermined"
    result[n] = {"source": src, "exact": exact[n], "archive_bytes_read_for_file": labels[n], "flac8_bytes": flac[n]}
summary = {"decoder_exit": int(rc), "dist_bytes": size, "T": T, "unattributed_bytes": unattributed,
           "min_flac8_over_T": round(min(flac.values()) / T, 2), "shared_containers": shared,
           "counts": {k: sum(v["source"] == k for v in result.values()) for k in ("parameters", "stored", "undetermined", "not_exact")},
           "parameters": sorted(n for n, v in result.items() if v["source"] == "parameters"),
           "undetermined": sorted(n for n, v in result.items() if v["source"] == "undetermined")}
with open(out, "w") as fh:
    json.dump({"summary": summary, "files": result}, fh, indent=1)
print(json.dumps(summary, indent=1))
