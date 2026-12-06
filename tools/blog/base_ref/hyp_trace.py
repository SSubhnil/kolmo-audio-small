"""Run 2: where the reference solver keeps more than one preset hypothesis alive, from its log.

  python hyp_trace.py SOLVER_LOG [--json OUT]

The solver logs one line per search node: "[n] T=... depth=d ... sets=[...] ... :: event". The path that solved the
file is rebuilt from the depths (the last node at each depth before the end). Along it, for every preset: the size
of its candidate set when it was created, and every later step where the set shrank, with the onsets of other notes
that happened while more than one tuple was alive. A set that still holds several tuples after a later onset is a
preset hypothesis kept alive past the onset (the method fixed before the run).
"""
import json
import re
import sys

LINE = re.compile(r"^\[(\d+)\] T=(\d+) depth=(\d+) .*? sets=\[([\d, ]*)\] alts=\d+ :: (.*)$")
ONSET = re.compile(r"new note s=(\d+) inst (\d) midi (\d+) vel (\d+) (?:NEW )?preset (\d+)")


def path(log):
    p = []
    for line in open(log):
        m = LINE.match(line)
        if m:
            d = int(m.group(3))
            p = p[:d - 1] + [dict(node=int(m.group(1)), T=int(m.group(2)),
                                  sets=[int(v) for v in m.group(4).split(",") if v.strip()], why=m.group(5))]
    return p


def trace(p):
    hist = {}                 # pid -> list of (node, T, size, why)
    onsets = []               # (node, start, pid)
    for i, st in enumerate(p):
        prev = p[i - 1]["sets"] if i else []
        for m in ONSET.finditer(st["why"]):
            onsets.append((st["node"], int(m.group(1)), int(m.group(5))))
        for pid, n in enumerate(st["sets"]):
            if pid >= len(prev):
                hist[pid] = [dict(node=st["node"], T=st["T"], size=n, why=st["why"])]
            elif n != prev[pid]:
                hist[pid].append(dict(node=st["node"], T=st["T"], size=n, why=st["why"]))
    out = []
    for pid, h in hist.items():
        spans = []
        for a, b in zip(h, h[1:] + [None]):
            if a["size"] <= 1:
                continue
            end = b["node"] if b else p[-1]["node"] + 1
            later = [s for node, s, q in onsets if a["node"] < node < end and q != pid]
            spans.append(dict(size=a["size"], from_node=a["node"], to_node=end if b else None,
                              narrowed_to=b["size"] if b else None, narrowed_by=b["why"] if b else "end of file",
                              other_onsets_meanwhile=len(later), first_onsets=later[:3]))
        out.append(dict(preset=pid, created=h[0], changes=h[1:], multi_spans=spans,
                        alive_past_onset=any(s["other_onsets_meanwhile"] > 0 for s in spans)))
    return out


if __name__ == "__main__":
    p = path(sys.argv[1])
    res = dict(log=sys.argv[1], path_nodes=len(p), end_T=p[-1]["T"] if p else None, presets=trace(p))
    for r in res["presets"]:
        print(f"preset {r['preset']}: created with {r['created']['size']} tuples at node {r['created']['node']} "
              f"({r['created']['why']})")
        for s in r["multi_spans"]:
            print(f"   {s['size']} tuples alive from node {s['from_node']}, through {s['other_onsets_meanwhile']} later "
                  f"onsets of other notes (first at {s['first_onsets']}), narrowed to {s['narrowed_to']} by: "
                  f"{s['narrowed_by']}")
    print(f"presets with a hypothesis set alive past a later onset: "
          f"{sum(r['alive_past_onset'] for r in res['presets'])} of {len(res['presets'])}")
    if "--json" in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
