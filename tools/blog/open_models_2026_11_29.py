"""29 Nov 2026: open models on OpenRouter. No model calls.

(a) GLM-5.3-Flash: every trial of the queues with pinned providers (valid trials and trials marked INFRA), the provider each trajectory pinned
    (info.config.model.model_kwargs.extra_body.provider) and the provider OpenRouter reports in each response
    (extra.response.provider), exact full mixes per trial.
(b) Muse Spark 1.3 contributor, 6 valid trials: steps at exit (last footer and model_stats.api_calls), exit status,
    rejected model calls by type with each one's finish_reason and whether its text holds a fenced command,
    commands stopped by the 120 s cap ("timed out after 120 seconds"), commands killed with return code 137 or
    "Killed" in the output, whether the hand-off prompt (20 steps left, or under 10 minutes) was shown and
    whether the agent wrote /tmp/AGENT_REPORT.md.
(c) DeepSeek V4.1 Flash, exact duets per trial in both arms (the ":free models score 0 on duets" scope check).
Sources: blog-jobs/{orp-sched,presets-orp-sched,muse-ctl2-sched}/status.log, each trial's trajectory and
verifier/metrics.json.
Run: uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/open_models_2026_11_29.py OUT.json
"""
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from c_trials import FOOT, ROOT, count, metrics  # noqa: E402

LOGS = ["orp-sched", "presets-orp-sched", "muse-ctl2-sched"]


def all_trials(model):
    out = []
    for log in LOGS:
        for line in (ROOT / log / "status.log").read_text().splitlines():
            m = re.match(r"(\S+) DONE (\S+) openrouter/(\S+) step=(\d*) valid=(\w+) reward=\S* exc=(\S+)", line)
            if m and m.group(3) == model:
                (d,) = [p for p in (ROOT / m.group(2)).iterdir() if p.is_dir()]
                out.append(dict(queue=log, job=m.group(2), task=d.name.split("__")[0], trial=d.name.split("__")[1],
                                dir=d, valid=m.group(5) == "yes", sched_exception=m.group(6)))
    return out


def traj(t):
    p = t["dir"] / "agent/mini-swe-agent.trajectory.json"
    return json.loads(p.read_text()) if p.exists() else None


def read(t):
    tr = traj(t)
    if tr is None:
        return dict(trajectory=False)
    info, msgs = tr["info"], tr["messages"]
    pin = info["config"]["model"]["model_kwargs"].get("extra_body", {}).get("provider")
    served = Counter(((m.get("extra") or {}).get("response") or {}).get("provider") for m in msgs
                     if m.get("role") == "assistant")
    foot = [int(f[0]) for m in msgs if m.get("role") == "tool" for f in FOOT.findall(m.get("content") or "")]
    rejected = []
    cap = killed = 0
    handoff = False
    report = False
    for m in msgs:
        ex = m.get("extra") or {}
        if m.get("role") == "user" and ex.get("interrupt_type"):
            ch = ((ex.get("response") or {}).get("choices") or [{}])[0]
            txt = (ch.get("message") or {}).get("content") or ""
            rejected.append(dict(type=ex["interrupt_type"], finish_reason=ch.get("finish_reason"),
                                 fenced_command="```" in txt, tool_calls=(ch.get("message") or {}).get("tool_calls"),
                                 text_start=txt[:120]))
        if m.get("role") == "tool":
            c = m.get("content") or ""
            cap += "timed out after 120 seconds" in c
            try:
                j = json.loads(c.split("\nSteps used")[0])
                killed += j.get("returncode") == 137 or "Killed" in (j.get("output") or "")
            except ValueError:
                pass
            handoff |= "steps away from reaching your limit" in c or "You are running low on time" in c
        if m.get("role") == "assistant":
            for tc in m.get("tool_calls") or []:
                report |= "AGENT_REPORT" in tc["function"]["arguments"]
    return dict(trajectory=True, exit_status=info["exit_status"], api_calls=info["model_stats"]["api_calls"],
                last_footer_step=foot[-1] if foot else None, provider_pinned=pin, provider_served=dict(served),
                rejected_calls=len(rejected), rejected_by_type=dict(Counter(r["type"] for r in rejected)),
                rejected_detail=rejected, cap_120s=cap, killed_137=killed, handoff_prompt_shown=handoff,
                wrote_agent_report=report)


def main():
    res = dict(generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
               script="tools/blog/open_models_2026_11_29.py")
    glm = []
    for t in all_trials("z-ai/glm-5.3-flash"):
        r = dict(queue=t["queue"], job=t["job"], task=t["task"], trial=t["trial"], valid=t["valid"],
                 sched_exception=t["sched_exception"], **{k: v for k, v in read(t).items() if k != "rejected_detail"})
        if (t["dir"] / "verifier/metrics.json").exists() and "files_exact_by_name" in metrics(t["dir"]):
            r["exact_fulls"] = sorted(n[:2] for n, ok in metrics(t["dir"])["files_exact_by_name"].items() if ok and "full" in n)
        glm.append(r)
    res["glm"] = glm
    res["muse"] = [dict(queue=t["queue"], job=t["job"], task=t["task"], trial=t["trial"], **read(t))
                   for t in all_trials("meta/muse-spark-1.3-contributor") if t["valid"]]
    res["deepseek_duets"] = [dict(queue=t["queue"], task=t["task"], trial=t["trial"],
                                  plain_duet=list(count(t, "duet", "plain")), separated_duet=list(count(t, "duet", "separated")))
                             for t in all_trials("deepseek/deepseek-v4.1-flash") if t["valid"]]
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1, default=str) + "\n")


if __name__ == "__main__":
    main()
