"""Mocked-model run of mini-swe-agent 2.4.6 for harness v2 (29 Nov 2026).
A dry run: litellm.completion is replaced by a script, so no model is called. The mocked model issues
the commands below, one per step, and the real LocalEnvironment runs them with the merged config
(timeout, env). Run inside the task container with mini-swe-agent's own interpreter; argv = mini-swe-agent's CLI args."""
import sys
import litellm

COMMANDS = [
    "echo short output",                                                     # case 1: short output
    "python3 -c \"print('x' * 12000)\"",                                     # case 2: output over 10,000 chars
    "echo started; sleep 130; echo finished-130",             # case 3: timed-out command (120 s)
    "s=$(date +%s); sleep 60; echo \"finished-60 after $(( $(date +%s) - s )) s\"",  # 60 s command completes
    "nohup sleep 200 > /tmp/bg.log 2>&1 & echo \"started background pid $!\"",       # background job
    "sleep 1; echo 'sleep 200:'; pgrep -x sleep -a | grep -w 200 || echo NONE; echo 'sleep 130:'; pgrep -x sleep -a | grep -w 130 || echo NONE",
    "echo \"ANTHROPIC_API_KEY set=${ANTHROPIC_API_KEY+yes} length=${#ANTHROPIC_API_KEY}\"; env | grep '^ANTHROPIC_API_KEY=' | sed 's/=.*/=<value hidden by test>/' || true; env | grep -c '^ANTHROPIC_API_KEY=.' || true",
    "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
]
n = [0]


def fake_completion(model, messages, tools=None, **kw):
    i = n[0]
    n[0] += 1
    cmd = COMMANDS[min(i, len(COMMANDS) - 1)]
    import json
    import os
    # the model call runs in mini-swe-agent's own process: it must still see the key (length only, never the value)
    print(f"MOCK step {n[0]}: model-side ANTHROPIC_API_KEY length={len(os.environ.get('ANTHROPIC_API_KEY', ''))}", file=sys.stderr, flush=True)
    return litellm.ModelResponse(**{
        "id": f"mock-{n[0]}", "model": model, "object": "chat.completion",
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": f"mock step {n[0]}",
            "tool_calls": [{"id": f"call_{n[0]}", "type": "function",
                            "function": {"name": "bash", "arguments": json.dumps({"command": cmd})}}]}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


litellm.completion = fake_completion
from minisweagent.run.mini import app  # noqa: E402

sys.argv[0] = "mini-swe-agent"
app()
