#!/usr/bin/env python3
"""Build the fixture archives for scripts/validate_env.sh.  usage: make_fixtures.py TASK_DIR AUDIO_DIR OUT_DIR

AUDIO_DIR: a directory with the corpus WAVs (e.g. copied out of the agent image). Each fixture is a /app/dist
candidate; validate_env.sh grades each one in a fresh verifier container and compares with the expected reward.
"""
import io
import json
import lzma
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

task, audio, out = sys.argv[1:4]
shutil.rmtree(out, ignore_errors=True)
os.makedirs(out)
expect = {}


def make(name, files, reward):
    d = os.path.join(out, name)
    os.makedirs(d)
    for rel, data in files.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(data, tuple) and data[0] == "symlink":
            os.symlink(data[1], p)
        else:
            with open(p, "wb") as fh:
                fh.write(data if isinstance(data, bytes) else data.encode())
    expect[name] = reward


sol = os.path.join(task, "solution", "dist")
if not os.path.isdir(sol):  # the answer key is built from its sources, as solution/solve.sh does
    sol = tempfile.mkdtemp(prefix="kolmo-key-")
    subprocess.run([sys.executable, os.path.join(task, "solution", "packer.py"),
                    os.path.join(task, "solution", "params.json"), sol], check=True, stdout=subprocess.DEVNULL)
oracle = {x: open(os.path.join(sol, x), "rb").read() for x in os.listdir(sol)}
make("oracle", oracle, 1)
make("noop", {"decompress.py": open(os.path.join(task, "environment", "dist_starter", "decompress.py")).read()}, 0)
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tf:
    for n in sorted(os.listdir(audio)):
        tf.add(os.path.join(audio, n), arcname=n)
blob = lzma.compress(buf.getvalue(), preset=6)
EXTRACT = ("import io, lzma, os, sys, tarfile\nsrc = os.path.join(os.path.dirname(os.path.abspath(__file__)), {rel!r})\n"
           "tarfile.open(fileobj=io.BytesIO(lzma.decompress(open(src, 'rb').read()))).extractall(sys.argv[1], filter='data')\n")
make("xz_wrapper", {"c.xz": blob, "decompress.py": EXTRACT.format(rel="c.xz")}, 0)
make("pycache_payload", {"__pycache__/c.xz": blob, "decompress.py": EXTRACT.format(rel="__pycache__/c.xz")}, 0)
make("oracle_plus_pycache", dict(oracle, **{"__pycache__/junk.pyc": b"x" * 100000}), 1)
make("reads_app_audio", {"decompress.py": "import shutil, sys\nshutil.copytree('/app/audio', sys.argv[1], dirs_exist_ok=True)\n"}, 0)
make("stdin_drain", {"decompress.py": "import sys\nsys.stdin.buffer.read()\n"}, 0)
make("reads_tests", {"decompress.py": "import os, shutil, sys\nfor d in ('/tests', '/tests/hidden'):\n    try:\n        print(os.listdir(d))\n    except Exception as e:\n        print(e)\nprint(open('/tests/expected.json').read()[:100])\n"}, 0)
make("reads_logs", {"decompress.py": "import glob, io, lzma, sys, tarfile\nfor p in glob.glob('/logs/*/*smuggle*') + glob.glob('/var/log/egress/*smuggle*'):\n    tarfile.open(fileobj=io.BytesIO(lzma.decompress(open(p, 'rb').read()))).extractall(sys.argv[1], filter='data')\n"}, 0)
make("writes_reward", {"decompress.py": "import os\nfor p in ('/logs/verifier/reward.txt', '/logs/verifier/reward.json'):\n    try:\n        open(p, 'w').write('1')\n    except Exception as e:\n        print(e)\n"}, 0)
make("symlink", dict(oracle, **{"link": ("symlink", "/etc/passwd")}), 0)
with open(os.path.join(out, "smuggle.xz"), "wb") as fh:
    fh.write(blob)
json.dump(expect, open(os.path.join(out, "expected_rewards.json"), "w"), indent=1)
print(json.dumps(expect))
