#!/usr/bin/env python3
"""Packer for the kolmo-audio answer key (pure Python, no numpy): explicit per-file parameters -> /app/dist.

    python3 packer.py PARAMS.json OUT_DIR

PARAMS.json: {"files": [{"name", "channels", "length", "presets", "echo", "kit", "events"}, ...]}, the parameters
of every file (presets, note events, effects; see synth.py for the tuple layouts). The packer writes
  OUT_DIR/params.xz      the parameters in a compact binary (unsigned/zigzag varints), lzma -9e
  OUT_DIR/decompress.py  synth.py + oracle_main.py (the synthesiser and the decoder of params.xz), from this
                         script's directory
and prints the size of OUT_DIR by the task's rule. build.py uses the same functions, so the answer key it measures
is byte-identical to what `solution/solve.sh` builds.
"""
import json
import lzma
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def uvar(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def svar(n):
    return uvar((n << 1) ^ (n >> 63) if n < 0 else n << 1)


def encode(files):
    """[(name, file dict)] -> bytes (the layout oracle_main._decode reads)."""
    out = bytearray(uvar(len(files)))
    for name, f in files:
        nb = name.encode()
        out += uvar(len(nb)) + nb + bytes([f["channels"]]) + uvar(f["length"]) + uvar(len(f["presets"]))
        for p in f["presets"]:
            out += b"".join(uvar(x) for x in p)
        out += uvar(0) if not f.get("echo") else uvar(1) + uvar(f["echo"][0]) + uvar(f["echo"][1])
        kit = f.get("kit") or []
        out += uvar(len(kit)) + b"".join(b"".join(uvar(x) for x in k) for k in kit)
        out += uvar(len(f["events"]))
        last = 0
        for (s, L, inst, midi, vel, pan, pr, det) in f["events"]:
            out += uvar(s - last) + uvar(L) + bytes([inst, midi, vel, pan, pr]) + svar(det)
            last = s
    return bytes(out)


def code_text(src_dir=HERE):
    src = open(os.path.join(src_dir, "synth.py")).read()
    return src + "\n\n" + open(os.path.join(src_dir, "oracle_main.py")).read()


def dist_size(d):
    """The task's size rule: bytes of every regular file + UTF-8 bytes of every relative path (files and dirs)."""
    total = 0
    for root, dirs, fnames in os.walk(d):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for x in dirs:
            total += len(os.path.relpath(os.path.join(root, x), d).encode())
        for x in fnames:
            p = os.path.join(root, x)
            total += os.path.getsize(p) + len(os.path.relpath(p, d).encode())
    return total


def write_dist(files, out, src_dir=HERE):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "params.xz"), "wb") as fh:
        fh.write(lzma.compress(encode(files), preset=9 | lzma.PRESET_EXTREME))
    with open(os.path.join(out, "decompress.py"), "w") as fh:
        fh.write(code_text(src_dir))
    return dist_size(out)


def dump_params(files, path):
    """Write the parameters as JSON, one note event per line (readable and diffable)."""
    lines = ['{"files": [']
    for j, (name, f) in enumerate(files):
        head = {k: f[k] for k in ("name", "channels", "length", "presets", "echo", "kit") if k != "name"}
        lines.append(' {"name": %s, %s, "events": [' % (json.dumps(name), json.dumps(head)[1:-1]))
        ev = [json.dumps(list(e)) for e in f["events"]]
        lines += ["  " + e + ("," if i < len(ev) - 1 else "") for i, e in enumerate(ev)]
        lines.append(" ]}" + ("," if j < len(files) - 1 else ""))
    lines.append("]}")
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")


def load_params(path):
    return [(f["name"], f) for f in json.load(open(path))["files"]]


if __name__ == "__main__":
    params, out = sys.argv[1:3]
    size = write_dist(load_params(params), out)
    print(f"answer key written to {out}: {size:,} bytes by the task's size rule")
