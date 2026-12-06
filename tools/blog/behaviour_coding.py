"""29 Nov 2026: agent-behaviour coding table, 19 Sonnet 5.5 xhigh trials.

Codebook fixed 29 Nov 2026 10:22 UTC, before any reader coded a trial (CODEBOOK below, written out verbatim with
`codebook`). Four columns are judged by independent model readers from a per-trial digest of the trajectory; the rest are
computed here from the trajectory. Two independent readers (A, B) code at least 6 trials; agreement is reported per
column. Reader A codes all 19; B's trials are in DOUBLE.

  python tools/blog/behaviour_coding.py codebook OUT.md
  python tools/blog/behaviour_coding.py digest OUT_DIR             # one reader digest per trial
  python tools/blog/behaviour_coding.py merge CODING_DIR OUT.json  # CODING_DIR/{A,B}/<trial>.json + computed columns
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from c_trials import sonnet_trials, steps  # noqa: E402

JUDGED = ["onset_commit", "joint_fit", "revise_earlier", "multi_hypothesis"]
DOUBLE = ["dpGjgjK", "geGpbng", "bwrhZc6", "jWzTNxi", "CjYJD7q", "L7hvG6X"]

CODEBOOK = """# Behaviour codebook (fixed 29 Nov 2026 10:22 UTC, before coding)

Unit: one trial. Evidence: the agent's commands (code it wrote and ran) and their outputs. Assistant text is empty at
xhigh, so every code rests on code or output, never on stated intent. A step is the harness's count ("Steps used: N").
Each judged column gets `yes` or `no`, the first step where it holds (yes only), a verbatim quote of at most 200
characters from that step's command or output, and whether it is in the solver that produced the submitted
parameters for the full files (`final`: yes / no / unclear). `no` means the reader scanned every step and found no
instance. Code that is written but never run does not count. Analysis printouts alone do not count; the behaviour
must be in a fitting procedure that was run on a file.

1. onset_commit: "commits to one envelope at the onset". The main transcription procedure, on meeting a new note,
   fixes that note's preset (A, D, S, R, and p1 if square) and velocity from audio no later than a short window after
   the onset (for example, a fixed window, or until the next onset), and the pass then moves on with that choice
   fixed. yes if the procedure used on the duet or full files works this way at any point in the trial.
2. joint_fit: "joint fit over envelope and events inside one onset window". One search scores combinations of preset
   parameters and event parameters (start, pitch, velocity, length, instrument) of two or more notes together,
   rendering them together against the audio, within one onset window (e.g. a group of notes starting on the same
   sample or within a few hundred samples). Fitting several notes' events with presets already fixed does not count;
   fitting one note's preset and its own events together does not count.
3. revise_earlier: "revises an earlier note's envelope from later audio". A procedure (or a manual edit driven by an
   output) changes the preset or velocity of a note that had already been accepted, using audio after that note's own
   fitting window, e.g. re-fitting a preset over all notes that use it, or backtracking after a later mismatch.
   Re-running the whole pass from scratch with different settings does not count.
4. multi_hypothesis: "keeps two or more preset hypotheses alive across notes". A procedure carries at least two
   candidate presets (or preset sets) for the same voice forward past at least one later note onset and only then
   prunes, e.g. a beam over preset candidates, or a candidate list narrowed as later notes arrive.

Computed columns (this script, not readers):
5. check_within_5: the last step whose command runs check.py is within 5 steps of the final step (yes/no), with the
   last check.py step and the final step.
6. minutes_left, steps_left: from the final step's footer (steps_left = 300 - final step).
7. sleep_minutes: the sum over commands of every literal `sleep N` argument (N seconds; `Nm` minutes), each command
   capped at 120 s (the harness's command cap), in minutes; and the number of steps with a sleep of 20 s or more.
   A sleep inside a loop is counted once per command, so this is a lower bound for loops.
"""

READER_FORMAT = """Write one JSON object: {"trial": ID, "reader": "A" or "B", "columns": {COLUMN: {"value": "yes"|"no",
"step": int or null, "quote": str or null, "final": "yes"|"no"|"unclear"|null, "note": str}}} for the four columns
onset_commit, joint_fit, revise_earlier, multi_hypothesis. "note" is one sentence on what the code does."""


def digest(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for t in sonnet_trials():
        rows, info = steps(t["dir"])
        L = [f"# {t['trial']} ({t['arm']}, {t['build']}); exit {info['exit_status']}; {len(rows)} steps"]
        for r in rows:
            L.append(f"\n##### STEP {r['step']} (minutes left {r['minutes_left']})")
            if r["text"].strip():
                L.append("TEXT: " + r["text"].strip())
            for c in r["cmds"]:
                L.append("CMD: " + (c if len(c) <= 8000 else c[:7000] + f"\n...[{len(c)} chars]...\n" + c[-800:]))
            o = r["out"]
            try:
                j = json.loads(o.split("\nSteps used")[0])
                o = j.get("output", "") + ("\nEXCEPTION: " + j["exception_info"] if j.get("exception_info") else "")
            except (ValueError, AttributeError):
                o = re.sub(r"\nSteps used: .*", "", o, flags=re.S)
            L.append("OUT: " + (o if len(o) <= 1200 else o[:800] + f"\n...[{len(o)} chars]...\n" + o[-300:]))
        (out / f"{t['trial']}.md").write_text("\n".join(L) + "\n")
        print(t["trial"], (out / f"{t['trial']}.md").stat().st_size)


SLEEP = re.compile(r"\bsleep\s+(\d+(?:\.\d+)?)([sm]?)\b")


def computed(t):
    rows, info = steps(t["dir"])
    final = rows[-1]["step"]
    checks = [r["step"] for r in rows if any("check.py" in c for c in r["cmds"])]
    sl, long_steps = 0.0, 0
    for r in rows:
        s = sum(float(n) * (60 if u == "m" else 1) for c in r["cmds"] for n, u in SLEEP.findall(c))
        s = min(s, 120.0)
        sl += s
        long_steps += s >= 20
    return dict(final_step=final, exit_status=info["exit_status"], last_check_step=checks[-1] if checks else None,
                check_runs=len(checks), check_within_5=bool(checks) and final - checks[-1] <= 5,
                minutes_left=rows[-1]["minutes_left"], steps_left=300 - final,
                sleep_minutes=round(sl / 60, 1), sleep_steps_20s=long_steps)


def merge(coding_dir, out_json):
    cd = Path(coding_dir)
    res = {"codebook_fixed_utc": "2026-11-29 10:22", "columns": JUDGED, "trials": [], "agreement": {}}
    both = []
    for t in sonnet_trials():
        row = dict(trial=t["trial"], arm=t["arm"], build=t["build"], computed=computed(t))
        for rd in ("A", "B"):
            p = cd / rd / f"{t['trial']}.json"
            if p.exists():
                row[rd] = json.loads(p.read_text())["columns"]
        if "A" in row and "B" in row:
            both.append(row)
        res["trials"].append(row)
    for c in JUDGED:
        pairs = [(r["A"][c]["value"], r["B"][c]["value"]) for r in both]
        agree = sum(a == b for a, b in pairs)
        n = len(pairs)
        # Cohen's kappa on yes/no
        pa = agree / n if n else None
        ya = sum(a == "yes" for a, _ in pairs) / n if n else 0
        yb = sum(b == "yes" for _, b in pairs) / n if n else 0
        pe = ya * yb + (1 - ya) * (1 - yb)
        steps_close = [r["trial"] for r in both if r["A"][c]["value"] == r["B"][c]["value"] == "yes"
                       and abs((r["A"][c]["step"] or 0) - (r["B"][c]["step"] or 0)) <= 3]
        res["agreement"][c] = dict(n=n, agree=agree, kappa=None if not n or pe == 1 else round((pa - pe) / (1 - pe), 2),
                                   both_yes_first_step_within_3=steps_close,
                                   disagreements=[r["trial"] for r in both if r["A"][c]["value"] != r["B"][c]["value"]])
    res["reader_A_yes_of_19"] = {c: sum(r["A"][c]["value"] == "yes" for r in res["trials"]) for c in JUDGED}
    res["reader_A_yes_in_final_solver"] = {c: sum(r["A"][c]["value"] == "yes" and r["A"][c]["final"] == "yes"
                                                  for r in res["trials"]) for c in JUDGED}
    Path(out_json).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "codebook":
        Path(sys.argv[2]).write_text(CODEBOOK + "\n## Reader output\n\n" + READER_FORMAT + "\n")
    elif cmd == "digest":
        digest(sys.argv[2])
    elif cmd == "merge":
        merge(sys.argv[2], sys.argv[3])
