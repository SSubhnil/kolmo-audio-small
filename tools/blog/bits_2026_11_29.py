"""29 Nov 2026: how many bits each full file's presets carry,
under two priors, against the description length of its note events. No model calls. True parameters from
blog/kolmo-audio-ctl2-v2/solution/params.json; value lists from tools/taskbuild/kolmo/grammar.py (preset()).

Presets, prior 1 (value lists, the C1 arm's instruction): each preset's role is known (lead/bass, pad, drum, hi-hat)
  and each field is a uniform choice from that role's list: lead/bass A 6, D 5, S 5, R 5 values (log2 750 = 9.55
  bits); pad 3 x 2 x 2 x 2 (4.58); drum 3 x 3 x 1 x 2 (4.17); hi-hat A 3, D 3 (200/300/400), S 0, R 32 (3.17);
  plus log2 6 = 2.58 for p1 when the preset's notes are square. Variant: + 2 bits per preset to name its role.
Presets, prior 2 (discover.py's wide integer ranges): A, D, R in 1..65536, S in 0..65536, p1 in 1..255 if square:
  16 + 16 + log2 65537 + 16 (+ log2 255) bits.
Events, encoding E (stated here; decodable, not optimised): events sorted by start; per event Elias-gamma of
  (start - previous start + 1), Elias-gamma of length, ceil(log2 P) for the preset index (P presets), 7 bits pitch,
  7 bits velocity; instrument once per preset (ceil(log2 5) bits); pan and detune are constant (0 bits); file length
  as Elias-gamma. Beside it, E0: the zeroth-order empirical entropy of each field over the file's events (a
  reference point that ignores the cost of describing the distributions).
Share = preset bits / (preset bits + event bits under E).
Run: uv run -q --no-project --python 3.12 python tools/blog/bits_2026_11_29.py OUT.json
"""
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from math import ceil, log2
from pathlib import Path

PARAMS = Path("blog/kolmo-audio-ctl2-v2/solution/params.json")
LEAD = ([16, 32, 64, 128, 256, 512], [256, 512, 1024, 2048, 4096], [16384, 24576, 32768, 49152, 65536],
        [128, 256, 512, 1024, 2048])
PAD = ([1024, 2048, 4096], [2048, 4096], [40000, 52000], [2048, 4096])
DRUM = ([8, 16, 32], [800, 1600, 2400], [0], [64, 128])
HAT = ([8, 16, 32], [200, 300, 400], [0], [32])
ROLES = {"lead/bass": LEAD, "pad": PAD, "drum": DRUM, "hat": HAT}
P1 = [32, 64, 96, 128, 160, 192]


def role(p):
    for name, lists in ROLES.items():
        if all(v in L for v, L in zip(p[:4], lists)):
            return name
    raise ValueError(p)


def gamma(n):
    assert n >= 1
    return 2 * int(log2(n)) + 1


def entropy(vals):
    c = Counter(vals)
    n = len(vals)
    return -sum(k * log2(k / n) for k in c.values())


def main():
    files = json.loads(PARAMS.read_text())["files"]
    out = {}
    for f in files:
        if "full" not in f["name"]:
            continue
        P, ev = f["presets"], sorted(f["events"])
        square = {e[6] for e in ev if e[2] == 0}
        pr = []
        for i, p in enumerate(P):
            r = role(p)
            b1 = sum(log2(len(L)) for L in ROLES[r]) + (log2(len(P1)) if i in square else 0)
            if i in square:
                assert p[4] in P1
            b2 = 16 + 16 + log2(65537) + 16 + (log2(255) if i in square else 0)
            pr.append(dict(preset=p[:5], role=r, square=i in square, bits_value_lists=round(b1, 2), bits_wide=round(b2, 2)))
        pb1 = sum(x["bits_value_lists"] for x in pr)
        pb1r = pb1 + 2 * len(P)
        pb2 = sum(x["bits_wide"] for x in pr)
        E, prev = gamma(f["length"]) + len(P) * ceil(log2(5)), 0
        for s, L, inst, m, v, pan, p, det in ev:
            E += gamma(s - prev + 1) + gamma(L) + (ceil(log2(len(P))) if len(P) > 1 else 0) + 7 + 7
            prev = s
        d = [ev[0][0]] + [b[0] - a[0] for a, b in zip(ev, ev[1:])]
        E0 = entropy(d) + sum(entropy([e[k] for e in ev]) for k in (1, 3, 4, 6))
        out[f["name"][:2]] = dict(presets=len(P), events=len(ev), preset_detail=pr,
                                  preset_bits_value_lists=round(pb1, 1), preset_bits_value_lists_role_named=round(pb1r, 1),
                                  preset_bits_wide=round(pb2, 1), event_bits_E=E, event_bits_E0=round(E0, 1),
                                  share_value_lists=round(pb1 / (pb1 + E), 4), share_wide=round(pb2 / (pb2 + E), 4),
                                  share_value_lists_E0=round(pb1 / (pb1 + E0), 4), share_wide_E0=round(pb2 / (pb2 + E0), 4))
    rng = lambda k: [min(v[k] for v in out.values()), max(v[k] for v in out.values())]  # noqa: E731
    res = dict(generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
               script="tools/blog/bits_2026_11_29.py", files=out,
               ranges={k: rng(k) for k in ("presets", "preset_bits_value_lists", "preset_bits_value_lists_role_named",
                                           "preset_bits_wide", "event_bits_E", "event_bits_E0", "share_value_lists",
                                           "share_wide", "share_value_lists_E0", "share_wide_E0")})
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
