"""29 Nov 2026: how the 17 reward-0 Sonnet 5.5 xhigh trials
stopped. No model calls. From each trajectory (c_trials.steps; step = the harness footer "Steps used: N"):
final step, minutes and steps left at it, the last step whose command runs check.py and what that run printed
(files exact, PASS/FAIL), check.py runs in all, rejected model calls (FormatError), and any prose the agent wrote in
its last 5 steps (assistant text is otherwise empty at xhigh).
Run: uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/stopping_2026_11_29.py OUT.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from c_trials import metrics, sonnet_trials, steps  # noqa: E402

CHECK = re.compile(r"files exact: (\d+)/(\d+)")


def main():
    rows = []
    for t in sonnet_trials():
        if metrics(t["dir"])["reward"] != 0:
            continue
        st, info = steps(t["dir"])
        final = st[-1]
        checks = [r for r in st if any("check.py" in c for c in r["cmds"])]
        last = checks[-1] if checks else None
        printed = None
        for c in reversed(checks):  # the last check run whose result was printed (a background run prints later)
            for r in st[st.index(c):]:
                m = CHECK.findall(r["out"])
                if m:
                    printed = dict(run_step=c["step"], at_step=r["step"], files_exact=f"{m[-1][0]}/{m[-1][1]}",
                                   verdict="PASS" if "PASS" in r["out"] and "FAIL" not in r["out"] else "FAIL")
                    break
            if printed:
                break
        prose = [dict(step=r["step"], text=r["text"].strip()[:400]) for r in st[-5:] if r["text"].strip()]
        rows.append(dict(trial=t["trial"], arm=t["arm"], build=t["build"], final_step=final["step"],
                         final_command=final["cmds"][:1], exit_status=info["exit_status"],
                         minutes_left=final["minutes_left"], steps_left=300 - final["step"],
                         last_check_step=last["step"] if last else None,
                         steps_from_last_check=final["step"] - last["step"] if last else None,
                         last_check_printed=printed, check_runs=len(checks),
                         format_errors=sum(r.get("interrupt") == "FormatError" for r in st), prose_last_5_steps=prose,
                         files_exact_verifier=metrics(t["dir"])["files_exact"]))
    ml = [r["minutes_left"] for r in rows]
    sl = [r["steps_left"] for r in rows]
    res = dict(generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
               script="tools/blog/stopping_2026_11_29.py", n=len(rows),
               minutes_left_range=[min(ml), max(ml)], steps_left_range=[min(sl), max(sl)], trials=rows)
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
