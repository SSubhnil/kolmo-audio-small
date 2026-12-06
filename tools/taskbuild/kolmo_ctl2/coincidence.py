"""Same-sample events in one file, computed from the event list alone (no generator knowledge).

An event has three boundary samples: start, note-off (start + length), release end (start + length + R). A shared
pair is two different events with a boundary on the same sample. near64 counts pairs of different events whose
boundaries lie 1..64 samples apart, the window used for first-error labels.
"""
from collections import defaultdict


def boundaries(f):
    out = []
    for i, (s, L, _inst, _m, _v, _p, pr, _d) in enumerate(f["events"]):
        R = f["presets"][pr][3]
        out += [(s, "start", i), (s + L, "off", i), (s + L + R, "release_end", i)]
    return out


def count(f, window=64):
    by_sample = defaultdict(list)
    bs = boundaries(f)
    for t, kind, i in bs:
        by_sample[t].append((kind, i))
    pairs = defaultdict(int)
    samples = 0
    for items in by_sample.values():
        shared = False
        for a in range(len(items)):
            for b in range(a + 1, len(items)):
                if items[a][1] != items[b][1]:
                    pairs["+".join(sorted((items[a][0], items[b][0])))] += 1
                    shared = True
        samples += shared
    bs.sort()
    near = 0
    min_gap = None
    for a in range(len(bs)):
        for b in range(a + 1, len(bs)):
            d = bs[b][0] - bs[a][0]
            if d > window and min_gap is not None:
                break
            if bs[a][2] == bs[b][2] or d == 0:
                continue
            min_gap = d if min_gap is None else min(min_gap, d)
            if d <= window:
                near += 1
            else:
                break
    return {"shared_samples": samples, "shared_pairs": sum(pairs.values()), "by_type": dict(sorted(pairs.items())),
            "near64_pairs": near, "min_nonzero_gap": min_gap}
