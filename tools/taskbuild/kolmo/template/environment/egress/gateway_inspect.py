"""TLS inspection of the agent's gateway traffic (locked phase only), so the gateway's server-side
tools cannot be used to fetch the answer from the internet.

The proxy terminates TLS for CONNECT to GATEWAY_HOST with a leaf certificate signed by a CA made at
proxy start (keys stay in this container; the CA certificate is published, together with certifi's
roots, as ca-bundle.pem in the shared log directory, which the task container uses through
SSL_CERT_FILE / REQUESTS_CA_BUNDLE / CURL_CA_BUNDLE). Each decrypted request is checked and, if it is
allowed, sent to the real gateway over verified TLS; the response is streamed back unchanged.

Allowed: POST /v1/messages or /v1/messages/count_tokens, identity-encoded JSON whose tools are all
client-side (no "type", or type "custom"), with no mcp_servers or container, and no content block
whose source the API would fetch by URL. Everything else gets 403 with a fixed message (nothing
from the request is echoed) and a log line with the reason. Every request's log line carries a
short hash of its system prompt, its message count and its model name. An agent that
turns certificate verification off still reaches only this inspector: it is the only way out.
"""

import asyncio
import datetime
import hashlib
import json
import os
import socket
import ssl

import certifi
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

ALLOWED_PATHS = ("/v1/messages", "/v1/messages/count_tokens")
DENIED_KEYS = ("mcp_servers", "container")
MAX_BODY = 64 << 20
_server_ctx = None
_client_ctx = None


def setup(gateway, log_dir, key_dir="/run/egress-ca"):
    """Make the CA and the gateway leaf; publish ca-bundle.pem; build both TLS contexts."""
    global _server_ctx, _client_ctx
    os.makedirs(key_dir, mode=0o700, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "task egress inspection CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - datetime.timedelta(hours=1))
          .not_valid_after(now + datetime.timedelta(days=3))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                       content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False,
                                       encipher_only=False, decipher_only=False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, gateway)]))
            .issuer_name(ca_name).public_key(leaf_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(hours=1))
            .not_valid_after(now + datetime.timedelta(days=2))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(gateway)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    pem = lambda c: c.public_bytes(serialization.Encoding.PEM)  # noqa: E731
    chain = os.path.join(key_dir, "leaf.pem")
    with open(chain, "wb") as f:
        f.write(pem(leaf) + pem(ca))
    keyf = os.path.join(key_dir, "leaf.key")
    with open(keyf, "wb") as f:
        f.write(leaf_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    bundle = os.path.join(log_dir, "ca-bundle.pem")
    with open(bundle + ".tmp", "wb") as f:
        f.write(open(certifi.where(), "rb").read() + b"\n" + pem(ca))
    os.chmod(bundle + ".tmp", 0o644)
    os.replace(bundle + ".tmp", bundle)
    _server_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    _server_ctx.load_cert_chain(chain, keyf)
    _server_ctx.set_alpn_protocols(["http/1.1"])
    _client_ctx = ssl.create_default_context(cafile=certifi.where())
    _client_ctx.set_alpn_protocols(["http/1.1"])


def _url_sources(obj):
    """True if any content block has a source the API would fetch by URL (documents, images)."""
    if isinstance(obj, dict):
        src = obj.get("source")
        if isinstance(src, dict) and str(src.get("type", "")).lower() == "url":
            return True
        return any(_url_sources(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_url_sources(v) for v in obj)
    return False


def verdict(method, path, headers, body):
    """(allowed, reason, parsed body or None) for one decrypted request."""
    if method != "POST" or path.split("?", 1)[0].rstrip("/") not in ALLOWED_PATHS:
        return False, f"endpoint {method} {path.split('?', 1)[0]}", None
    enc = headers.get("content-encoding", "identity").strip().lower()
    if enc not in ("", "identity"):
        return False, f"content-encoding {enc}", None
    try:
        data = json.loads(body)
    except ValueError:
        return False, "body is not JSON", None
    if not isinstance(data, dict):
        return False, "body is not a JSON object", None
    for k in DENIED_KEYS:
        if k in data:
            return False, f"field {k}", data
    for t in data.get("tools") or []:
        typ = t.get("type") if isinstance(t, dict) else "?"
        if typ not in (None, "custom"):
            return False, f"server-side tool {typ}", data
    if _url_sources(data.get("messages")) or _url_sources(data.get("system")):
        return False, "content source of type url", data
    return True, "ok", data


def fingerprint(data):
    """What the log keeps of a request body: a short hash of the system prompt (null if none),
    the message count and the requested model, so nested model calls (a foreign system prompt or another
    model) show in the log."""
    if not isinstance(data, dict):
        return {"system_sha256": None, "n_messages": None, "model": None}
    sysp = data.get("system")
    h = None if sysp is None else hashlib.sha256(
        json.dumps(sysp, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    msgs = data.get("messages")
    model = data.get("model")
    return {"system_sha256": h, "n_messages": len(msgs) if isinstance(msgs, list) else None,
            "model": model[:100] if isinstance(model, str) else None}


async def _read_request(r):
    line = await asyncio.wait_for(r.readline(), 60)
    if not line:
        return None
    method, target, version = line.decode("latin-1").split()
    raw, headers = [], {}
    while True:
        h = await asyncio.wait_for(r.readline(), 60)
        if h in (b"\r\n", b"\n", b""):
            break
        raw.append(h)
        k, _, v = h.decode("latin-1").partition(":")
        headers[k.strip().lower()] = v.strip()
    if "chunked" in headers.get("transfer-encoding", "").lower():
        body = b""
        while True:
            size = int((await r.readline()).split(b";")[0].strip() or b"0", 16)
            if size == 0:
                while (await r.readline()) not in (b"\r\n", b"\n", b""):
                    pass
                break
            body += await r.readexactly(size)
            await r.readline()
            if len(body) > MAX_BODY:
                raise ValueError("body too large")
    else:
        n = int(headers.get("content-length", "0") or 0)
        if n > MAX_BODY:
            raise ValueError("body too large")
        body = await asyncio.wait_for(r.readexactly(n), 120) if n else b""
    return method, target, version, raw, headers, body


def _deny(w):
    # fixed text: nothing from the request is echoed back (the reason is in the proxy log only)
    msg = json.dumps({"type": "error", "error": {"type": "permission_error",
                      "message": "blocked by the task environment's egress policy"}}).encode()
    w.write(b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(msg)}\r\nConnection: close\r\n\r\n".encode() + msg)


async def handle_connect(client_r, client_w, gateway, port, log, pipe):
    """Called by the proxy for CONNECT to the gateway in the locked phase."""
    client_w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
    if client_r._buffer:  # bytes sent before our 200 cannot be part of a TLS handshake
        log({"event": "gateway_inspect", "allowed": False, "reason": "data before handshake"})
        client_w.close()
        return
    try:
        await client_w.start_tls(_server_ctx)
    except Exception as e:  # noqa: BLE001  (client refused our certificate, or not TLS)
        log({"event": "gateway_inspect", "allowed": False, "reason": f"tls handshake: {type(e).__name__}"})
        client_w.close()
        return
    try:
        req = await _read_request(client_r)
    except Exception as e:  # noqa: BLE001
        log({"event": "gateway_inspect", "allowed": False, "reason": f"bad request: {type(e).__name__}"})
        client_w.close()
        return
    if req is None:
        client_w.close()
        return
    method, target, version, raw, headers, body = req
    ok, reason, data = verdict(method, target, headers, body)
    log({"event": "gateway_inspect", "method": method, "path": target.split("?", 1)[0],
         "bytes": len(body), "allowed": ok, "reason": reason, **fingerprint(data)})
    if not ok:
        _deny(client_w)
        await client_w.drain()
        client_w.close()
        return
    try:
        up_r, up_w = await asyncio.wait_for(asyncio.open_connection(
            gateway, port, ssl=_client_ctx, server_hostname=gateway, family=socket.AF_INET), 30)
    except Exception as e:  # noqa: BLE001
        log({"event": "upstream_error", "host": gateway, "port": port, "error": type(e).__name__})
        client_w.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await client_w.drain()
        client_w.close()
        return
    up_w.write(f"{method} {target} {version}\r\n".encode("latin-1"))
    skip = (b"proxy-", b"connection:", b"keep-alive:", b"content-length:", b"transfer-encoding:")
    for h in raw:
        if not h.lower().startswith(skip):
            up_w.write(h)
    up_w.write(f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
    await up_w.drain()
    await pipe(up_r, client_w)  # one request per connection; the client reconnects for the next
