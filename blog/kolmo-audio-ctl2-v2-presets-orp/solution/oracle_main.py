# ---- answer key: decode the explicit parameters and render every file (appended to synth.py) ----
import lzma as _lzma
import os as _os
import sys as _sys


def _uvar(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return n, i


def _decode(b):
    i = 0
    nf, i = _uvar(b, i)
    for _ in range(nf):
        ln, i = _uvar(b, i)
        name = b[i:i + ln].decode()
        i += ln
        f = {"channels": b[i]}
        i += 1
        f["length"], i = _uvar(b, i)
        npr, i = _uvar(b, i)
        f["presets"] = []
        for _p in range(npr):
            p = []
            for _k in range(8):
                x, i = _uvar(b, i)
                p.append(x)
            f["presets"].append(tuple(p))
        e, i = _uvar(b, i)
        f["echo"] = None
        if e:
            d, i = _uvar(b, i)
            g, i = _uvar(b, i)
            f["echo"] = (d, g)
        nk, i = _uvar(b, i)
        kit = []
        for _k in range(nk):
            spec = []
            for _j in range(5):
                x, i = _uvar(b, i)
                spec.append(x)
            kit.append(tuple(spec))
        f["kit"] = kit or None
        ne, i = _uvar(b, i)
        ev, last = [], 0
        for _e in range(ne):
            ds, i = _uvar(b, i)
            L, i = _uvar(b, i)
            inst, midi, vel, pan, pr = b[i:i + 5]
            i += 5
            z, i = _uvar(b, i)
            det = (z >> 1) ^ -(z & 1)
            last += ds
            ev.append((last, L, inst, midi, vel, pan, pr, det))
        f["events"] = ev
        yield name, f


if __name__ == "__main__":
    out = _sys.argv[1]
    _os.makedirs(out, exist_ok=True)
    here = _os.path.dirname(_os.path.abspath(__file__))
    data = _lzma.decompress(open(_os.path.join(here, "params.xz"), "rb").read())
    for name, f in _decode(data):
        with open(_os.path.join(out, name), "wb") as fh:
            fh.write(wav_bytes(render(f), f["channels"]))
