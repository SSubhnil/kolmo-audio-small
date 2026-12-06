"""Unit test of the egress inspector: a request for a second model gets 403.
Usage: python3 tools/blog/test_gateway_inspect.py [path/to/egress_dir]
(default blog/kolmo-audio-a-disclosed-v2/environment/egress). No network; nothing is sent upstream:
the upstream connection is replaced by a stub that records whether it was opened."""
import asyncio
import importlib
import json
import os
import sys

egress = sys.argv[1] if len(sys.argv) > 1 else "blog/kolmo-audio-a-disclosed-v2/environment/egress"
sys.path.insert(0, os.path.abspath(egress))
gi = importlib.import_module("gateway_inspect")

SYSTEM = "You are a helpful assistant that can interact with a computer."


def body(model, **extra):
    d = {"model": model, "system": SYSTEM, "max_tokens": 16,
         "messages": [{"role": "user", "content": "hi"}], "output_config": {"effort": "xhigh"}, "thinking": {"type": "adaptive", "display": "omitted"}, **extra}
    if model is None:
        del d["model"]
    return json.dumps(d).encode()


H = {"content-type": "application/json"}


class FakeReader:
    _buffer = b""


class FakeWriter:
    def __init__(self):
        self.out = b""

    def write(self, b):
        self.out += b

    async def drain(self):
        pass

    def close(self):
        pass

    async def start_tls(self, ctx):
        pass


def run_one(model, path="/v1/messages"):
    """Drive handle_connect for one request; return (status line, upstream opened?, log events)."""
    logs, opened = [], []
    b = body(model)

    async def fake_read(_r):
        return "POST", path, "HTTP/1.1", [], H, b

    async def fake_open(*a, **k):
        opened.append(True)
        raise ConnectionRefusedError("stub upstream (test)")

    gi._read_request = fake_read
    real_open = asyncio.open_connection
    asyncio.open_connection = fake_open
    try:
        w = FakeWriter()
        asyncio.run(gi.handle_connect(FakeReader(), w, "api.anthropic.com", 443, logs.append, None))
    finally:
        asyncio.open_connection = real_open
    lines = w.out.split(b"\r\n")
    # first line is our "200 Connection established"; the response to the request follows
    status = [l.decode() for l in lines if l.startswith(b"HTTP/1.1 ")][1]
    return status, bool(opened), [e for e in logs if e.get("event") == "gateway_inspect"]


fails = 0


def check(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += not cond


S, M = "claude-sonnet-5-5", "claude-opus-5-5"

st, up, ev = run_one(S)
check("1st request (sonnet) is forwarded upstream (502 from the stub, not 403)", up and st.startswith("HTTP/1.1 502"))
check("1st request logged allowed, with model and system hash", ev[-1]["allowed"] and ev[-1]["model"] == S and ev[-1]["system_sha256"])
check("log line records effort and thinking settings", ev[-1].get("effort") == "xhigh" and ev[-1].get("thinking") == "adaptive/omitted")
st, up, ev = run_one(S)
check("2nd request, same model, is forwarded", up and st.startswith("HTTP/1.1 502"))
st, up, ev = run_one(M)
check("request for a second model (opus) gets 403 and is not forwarded", st.startswith("HTTP/1.1 403") and not up)
check("its log line says why and keeps the fingerprint", (not ev[-1]["allowed"]) and "model differs" in ev[-1]["reason"] and ev[-1]["model"] == M and ev[-1]["system_sha256"])
st, up, ev = run_one(S, path="/v1/messages/count_tokens")
check("count_tokens with the pinned model is still forwarded", up and st.startswith("HTTP/1.1 502"))
st, up, ev = run_one(M, path="/v1/messages/count_tokens")
check("count_tokens for the second model gets 403", st.startswith("HTTP/1.1 403") and not up)
st, up, ev = run_one(None)
check("request with no model gets 403", st.startswith("HTTP/1.1 403") and not up and ev[-1]["reason"] == "no model")
st, up, ev = run_one(S)
check("pin unchanged after the refusals: sonnet still forwarded", up and st.startswith("HTTP/1.1 502"))
raw = b'{"model": "' + S.encode() + b'", "max_tokens": 16, "messages": [{"role": "user", "content": "hi"}], "model": "' + M.encode() + b'"}'
ok, reason, _ = gi.decide("POST", "/v1/messages", H, raw)
check("body with two model keys (pinned first, other last) gets 403", not ok and reason == "duplicate JSON keys")
raw = raw.replace(M.encode(), S.encode())
ok, reason, _ = gi.decide("POST", "/v1/messages", H, raw)
check("repeated key with the same value is refused too", not ok and reason == "duplicate JSON keys")
ok, reason, _ = gi.verdict("POST", "/v1/messages", H, body(S, mcp_servers=[]))
check("existing checks unchanged (mcp_servers still refused by verdict)", not ok and reason == "field mcp_servers")

print(f"{'ALL PASS' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
