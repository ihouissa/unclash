"""Try a running Unclash app through its own page address: make a project from files, wait, read the result.

    python packaging/smoke.py http://127.0.0.1:4750 str.ifc arc.ifc mep.ifc
"""
import http.cookiejar
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

base, files = sys.argv[1], [Path(x) for x in sys.argv[2:]]
web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def ask(path, body=None):
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body).encode()
    r = urllib.request.Request(base + path, body, {"X-Unclash": "page", "Origin": base})
    with web.open(r, timeout=60) as f:
        return f.read()


def state():
    return json.loads(ask("/api/state"))


ask("/")
sent = [json.loads(ask(f"/api/drop?name={urllib.parse.quote(f.name)}", f.read_bytes())) for f in files]
print("files:", ", ".join(f"{x['name']} = {x['guess']}" for x in sent))
t = time.time()
ask("/api/projects", dict(name="Smoke test", files=[dict(id=x["id"], trade=x["guess"]) for x in sent]))
while (s := state())["job"]:
    time.sleep(0.5)
if not s["project"]:
    sys.exit("The project was not made. Look at unclash.log in the data folder.")
print(f"made in {time.time() - t:.0f} s:", {k: (v["raw"], v["problems"]) for k, v in s["counts"].items()})
first = next(json.loads(ask(f"/api/problems/{k}"))[0] for k in ("fix", "arch", "walls") if s["counts"][k]["problems"])
ask("/api/command", dict(name="approve", args=dict(problems=[first["id"]])))
assert ask("/api/export.bcf")[:2] == b"PK" and b"Approved: 1" in ask("/report") and ask("/api/unclash.mcpb")[:2] == b"PK"
print("approve, BCF, report and add-on work:", first["id"], first["title"])
ask("/api/quit", {})
print("closed")
