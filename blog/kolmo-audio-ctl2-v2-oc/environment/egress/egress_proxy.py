"""Egress proxy for task containers: open during agent setup, gateway-only once the agent starts.

The task container sits on an internal Docker network whose only way out is this proxy
(HTTP_PROXY/HTTPS_PROXY point here). Phases:
  setup   every host is allowed (Harbor installs the agent: apt, the uv installer, PyPI).
  locked  entered permanently at the first connection to GATEWAY_HOST (the agent's first model call,
          which precedes any command the agent can run); afterwards only GATEWAY_HOST is allowed.
Every decision is appended as one JSON line to /var/log/egress/egress.jsonl (mounted read-only into
the task container, read by the verifier). The lock is persisted in /var/log/egress/locked.
OpenCode copy: in the locked phase, CONNECT to GATEWAY_HOST is tunnelled blind (no inspection; see
tools/blog/make_oc_task.sh). The text below describes the other copies: gateway_inspect.py terminates
TLS and lets through only plain model calls (no server-side tools such as web_fetch).
"""

import asyncio
import json
import os
import socket
import time
from urllib.parse import urlsplit

import gateway_inspect

GATEWAY = os.environ.get("GATEWAY_HOST", "opencode.ai")
LOG_DIR = "/var/log/egress"
LOCK = os.path.join(LOG_DIR, "locked")
PORT = int(os.environ.get("PROXY_PORT", "3128"))


def locked():
    return os.path.exists(LOCK)


def log(event):
    event["ts"] = round(time.time(), 3)
    with open(os.path.join(LOG_DIR, "egress.jsonl"), "a") as f:
        f.write(json.dumps(event) + "\n")


async def pipe(reader, writer):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle(client_r, client_w):
    try:
        request_line = await asyncio.wait_for(client_r.readline(), 30)
        headers = []
        while True:
            line = await asyncio.wait_for(client_r.readline(), 30)
            if line in (b"\r\n", b"\n", b""):
                break
            headers.append(line)
        method, target, version = request_line.decode("latin-1").split()
    except Exception:
        client_w.close()
        return

    if method == "CONNECT":
        host, _, port = target.rpartition(":")
        port = int(port or 443)
    else:
        u = urlsplit(target)
        host, port = u.hostname or "", u.port or 80
    host = host.strip("[]").lower()

    if host == GATEWAY and not locked():
        open(LOCK, "w").write(str(time.time()))
        log({"event": "lock", "trigger": host})
    phase = "locked" if locked() else "setup"
    allowed = phase == "setup" or host == GATEWAY
    log({"event": "request", "method": method, "host": host, "port": port, "phase": phase, "allowed": allowed})
    if allowed and phase == "locked" and host == GATEWAY:
        if method != "CONNECT":  # plain HTTP to the gateway cannot carry a model call
            allowed = False
        # OpenCode copy: tunnelled blind (Zen refuses free models through the inspector; see make_oc_task.sh)
    if not allowed:
        client_w.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await client_w.drain()
        client_w.close()
        return

    up_r = up_w = err = None
    for attempt in range(3):  # retry transient DNS / connect failures
        try:
            # IPv4 only: Docker networks here have no IPv6 route, and an IPv6 attempt would eat the timeout
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(host, port, family=socket.AF_INET), 30)
            break
        except Exception as e:  # noqa: BLE001
            err = e
            await asyncio.sleep(1 + attempt)
    if up_w is None:
        log({"event": "upstream_error", "host": host, "port": port, "error": type(err).__name__})
        client_w.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await client_w.drain()
        client_w.close()
        return

    if method == "CONNECT":
        client_w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await client_w.drain()
    else:  # plain HTTP: forward the request in origin form, drop proxy headers
        u = urlsplit(target)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        up_w.write(f"{method} {path} {version}\r\n".encode("latin-1"))
        for h in headers:
            if not h.lower().startswith((b"proxy-", b"connection:")):
                up_w.write(h)
        up_w.write(b"Connection: close\r\n\r\n")
        await up_w.drain()
    await asyncio.gather(pipe(client_r, up_w), pipe(up_r, client_w))


async def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    gateway_inspect.setup(GATEWAY, LOG_DIR)
    log({"event": "start", "gateway": GATEWAY, "phase": "locked" if locked() else "setup"})
    server = await asyncio.start_server(handle, "0.0.0.0", PORT)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
