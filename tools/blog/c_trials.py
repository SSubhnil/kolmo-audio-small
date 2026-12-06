"""Shared helpers for the trial tables, 29 Nov 2026.

Everything here reads primary records only:
  trials          blog-jobs/20*/<task>__<id>/ (one dir per trial); Sonnet validity from the queue status logs' END lines
  exact files     each trial's verifier/metrics.json (files_exact_by_name), minus files whose decoder stores audio
                  (STORED below; the only one among the Sonnet trials is KVG9zyE's 13_duet.wav, from the decoder read
                  of 8 Nov, blog-jobs/run-c/by-half-primary.jsonl); every other decoder renders from parameters
  file labels     blog/<task>/tests/halves.json (half, kind, position), blog/<task>/solution/params.json
  steps, clock    agent/mini-swe-agent.trajectory.json: the footer "Steps used: N of 300. Minutes left: M." after
                  every command output; step N is the assistant message whose output carries footer N

No model calls. Run scripts from the repo root with
  uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/<script>.py
"""
import glob
import json
import re
from math import comb
from pathlib import Path

ROOT = Path("blog-jobs")
BLOG = Path("blog")

# Sonnet 5.5 xhigh arms: queue status log, task dir name, arm label (figure 1 order)
SONNET_QUEUES = [
    ("run-c", "kolmo-audio-ctl2-v2", "unaided"),
    ("arm-hint", "kolmo-audio-ctl2-v2-hint", "hint"),
    ("c1-vocab", "kolmo-audio-ctl2-v2-vocab", "value_lists"),
    ("c2a", "kolmo-audio-ctl2-v2-c2a", "clean_notes"),
    ("c2b", "kolmo-audio-ctl2-v2-c2b", "clean_notes"),
    ("arm-presets", "kolmo-audio-ctl2-v2-presets", "presets"),
]
STORED = {"KVG9zyE": {"13_duet.wav"}}  # decoder adds a residual for this file only (lab log, 8 Nov 09:29 UTC)


def trial_dir(task, tid):
    (d,) = [Path(p) for p in glob.glob(f"{ROOT}/20*/{task}__{tid}") if Path(p).is_dir()]
    return d


def sonnet_trials():
    """The 19 valid Sonnet 5.5 xhigh trials, in queue order (END lines with exception=no)."""
    out = []
    for q, task, arm in SONNET_QUEUES:
        for line in (ROOT / q / "status.log").read_text().splitlines():
            m = re.match(r"(\S+) END (\S+)__(\S+) (\d+) (?:([\d.]+) )?minutes_left=(\d+) reward=(\d) .* exception=no$", line)
            if m and m.group(2) == task:
                tid = m.group(3)
                out.append(dict(arm=arm, task=task, build=task.replace("kolmo-audio-ctl2-v2", "ctl2").replace("ctl2-", ""),
                                trial=tid, dir=trial_dir(task, tid), log_steps=int(m.group(4)),
                                log_cost=(float(m.group(5)) if m.group(5) else None), log_minutes_left=int(m.group(6)), log_reward=int(m.group(7))))
    return out


def halves(task):
    return json.loads((BLOG / task / "tests/halves.json").read_text())["files"]


def params(task):
    return {f["name"]: f for f in json.loads((BLOG / task / "solution/params.json").read_text())["files"]}


def metrics(d):
    return json.loads((Path(d) / "verifier/metrics.json").read_text())


def exact_files(t):
    """Files exact from parameters: verifier exact minus stored-audio files."""
    met = metrics(t["dir"])
    return {n for n, ok in met.get("files_exact_by_name", {}).items() if ok} - STORED.get(t["trial"], set())


def cells(t):
    """{(position, half, kind): (exact, total)}; position None outside the clean-note builds."""
    h = halves(t["task"])
    ex = exact_files(t)
    out = {}
    for name, v in h.items():
        key = (v.get("position"), v["half"], v["kind"])
        k, n = out.get(key, (0, 0))
        out[key] = (k + (name in ex), n + 1)
    return out


def count(t, kind, half=None, position=None):
    k = n = 0
    for (p, h, kd), (a, b) in cells(t).items():
        if kd == kind and (half is None or h == half) and (position is None or p == position):
            k += a
            n += b
    return k, n


# ---- trajectories -------------------------------------------------------------------------------------------------
FOOT = re.compile(r"Steps used: (\d+) of (\d+)\. Minutes left: (-?\d+)\.")


def steps(d):
    """[{step, text, cmds, out, minutes_left}] from the mini-swe-agent trajectory, in order; step = footer N."""
    tr = json.loads((Path(d) / "agent/mini-swe-agent.trajectory.json").read_text())
    rows, cur = [], None
    for m in tr["messages"]:
        r = m.get("role")
        if r == "assistant":
            cur = dict(step=len(rows) + 1, text=(m.get("content") or "") if m.get("content") != "None" else "",
                       cmds=[json.loads(tc["function"]["arguments"]).get("command", "")
                             for tc in (m.get("tool_calls") or [])], out="", minutes_left=None, footer_step=None)
            rows.append(cur)
        elif r == "user" and (m.get("extra") or {}).get("interrupt_type"):
            # a model call the harness rejected (e.g. FormatError: no tool call); it still counts as a step
            ex = m["extra"]
            msg = (((ex.get("response") or {}).get("choices") or [{}])[0].get("message") or {})
            cur = dict(step=len(rows) + 1, text=msg.get("content") or "", cmds=[], out=m.get("content") or "",
                       minutes_left=None, footer_step=None, interrupt=ex["interrupt_type"])
            rows.append(cur)
        elif r == "tool" and cur is not None:
            c = m.get("content") or ""
            if isinstance(c, list):
                c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
            f = FOOT.findall(c)
            if f:
                cur["footer_step"], cur["minutes_left"] = int(f[-1][0]), int(f[-1][2])
            cur["out"] += c
    for i, r in enumerate(rows):  # the harness's own count (a model call without a tool call still counts)
        r["step"] = r["footer_step"] or (rows[i - 1]["step"] + 1 if i else 1)
    return rows, tr["info"]


# ---- statistics ---------------------------------------------------------------------------------------------------
def fisher_greater(k1, n1, k2, n2):
    """One-sided Fisher exact p for group 1 having the larger success rate: P(X >= k1), X hypergeometric with
    population n1 + n2, k1 + k2 successes, n1 draws."""
    K, N = k1 + k2, n1 + n2
    return sum(comb(K, x) * comb(N - K, n1 - x) for x in range(k1, min(K, n1) + 1)) / comb(N, n1)


def spearman(x, y):
    """Spearman rank correlation with average ranks for ties (Pearson on ranks)."""
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = rank(x), rank(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    return None if sxx == 0 or syy == 0 else sxy / (sxx * syy) ** 0.5


def paid_trials(model, logs):
    """Valid trials of one OpenRouter model from the queue status logs (DONE ... valid=yes)."""
    out = []
    for log in logs:
        for line in (ROOT / log / "status.log").read_text().splitlines():
            m = re.match(r"\S+ DONE (\S+) openrouter/(\S+) step=(\d*) valid=yes", line)
            if m and m.group(2) == model:
                (d,) = [p for p in (ROOT / m.group(1)).iterdir() if p.is_dir()]
                task = d.name.split("__")[0]
                out.append(dict(arm=log, task=task, trial=d.name.split("__")[1], dir=d, job=m.group(1),
                                log_steps=int(m.group(3)) if m.group(3) else None))
    return out
