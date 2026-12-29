"""The web service, MCP and BCF, through the real doors."""
import asyncio
import io
import json
import socket
import threading
import time
import zipfile
from pathlib import Path

import httpx
import pytest
import uvicorn
import xmlschema

from unclash import server

SCHEMAS = Path(__file__).parent / "schemas"


@pytest.fixture
def live(make, monkeypatch, tmp_path):
    ws = make()
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("page", encoding='utf-8')
    monkeypatch.setattr(server, "DIST", dist)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = server.create(ws.p.dir, [f"127.0.0.1:{port}"])
    u = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=u.run, daemon=True).start()
    while not u.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}", app.state.unclash
    u.should_exit = True


def page(url):
    c = httpx.Client(base_url=url, headers={"X-Unclash": "page", "Origin": url}, trust_env=False)
    c.get("/")
    return c


def act(c, name, **args):
    return c.post("/api/command", json=dict(name=name, args=args))


def test_only_the_page_can_decide(live):
    url, st = live
    pid = next(iter(st.ws.problems))
    body = dict(name="approve", args=dict(problems=[pid]))
    plain = httpx.Client(base_url=url, trust_env=False)
    assert plain.post("/api/command", json=body).status_code == 403
    plain.get("/")  # has the cookie now, but not the page's own origin
    assert plain.post("/api/command", json=body, headers={"X-Unclash": "page", "Origin": "http://evil.example"}).status_code == 403
    assert not st.ws.log
    assert act(page(url), "approve", problems=[pid]).status_code == 200
    assert st.ws.log[0]["actor"] == "person"


def test_unknown_host_is_refused(live):
    assert httpx.get(live[0] + "/api/state", headers={"Host": "evil.example"}, trust_env=False).status_code == 421


def test_upload_must_be_ifc(live):
    url, st = live
    assert page(url).post("/api/upload/plumb?name=../../x.ifc", content=b"hello").status_code == 400
    assert not st.job


def test_bcf_with_schema_and_a_separate_reader(live):
    url, st = live
    c = page(url)
    ids = list(st.ws.problems)
    act(c, "approve", problems=ids, note="Agreed <today> & checked")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    assert c.post(f"/api/snapshot/{ids[0]}", content=png).status_code == 200
    data = c.get("/api/export.bcf").content
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        x = dict(version="version", bcf="markup", bcfv="visinfo")
        kind = "version" if n == "bcf.version" else x.get(n.rsplit(".", 1)[-1])
        if kind:
            xmlschema.XMLSchema(str(SCHEMAS / f"{kind}.xsd")).validate(io.BytesIO(z.read(n)))
    from bcf.v2.bcfxml import BcfXml
    path = st.folder / "out.bcf"
    path.write_bytes(data)
    b = BcfXml.load(str(path))
    assert len(b.topics) == len(ids)
    want = {g for i in ids for g in st.ws.problems[i]["a"] + st.ws.problems[i]["b"]}
    got = set()
    for t in b.topics.values():
        assert "Approved proposal" in t.topic.description
        for v in t.viewpoints.values():
            got |= {s.ifc_guid for s in v.visualization_info.components.selection.component}
    assert got == want


def test_an_approval_that_a_new_file_changed_is_not_sent(live, tmp_path):
    """The page said "Check again", but the BCF file still told the trade to make the old move."""
    from conftest import plumbing
    url, st = live
    c = page(url)
    kinds = {g["kind"]: pid for pid, g in st.ws.problems.items()}
    beam, slab = kinds["beam"], kinds["slab"]
    act(c, "approve", problems=[beam, slab])

    def sent():
        z = zipfile.ZipFile(io.BytesIO(c.get("/api/export.bcf").content))
        text = "".join(z.read(n).decode() for n in z.namelist() if n.endswith("markup.bcf"))
        return {pid for pid in (beam, slab) if f"<Title>{pid} " in text}
    assert sent() == {beam, slab}
    f = plumbing(tmp_path / "v2.ifc", move=dict(beam=(-2, -2.9, 2)))
    assert c.post("/api/upload/plumb?name=v2.ifc", content=f.read_bytes()).status_code == 200
    end = time.time() + 30
    while st.job and time.time() < end:
        time.sleep(0.1)
    assert st.ws.summary(beam)["stale"] and not st.ws.summary(slab)["stale"]
    assert sent() == {slab}
    assert c.get("/api/state").json()["approved"] == dict(ready=1, changed=[beam])
    r = c.get("/report").text
    assert "Approved: 1<" in r and "Check again: 1<" in r and f"<h3>{beam}" not in r
    said = act(c, "export").json()
    assert said["approved"] == 1 and said["check_again"] == [beam] and beam in said["text"]
    act(c, "approve", problems=[beam])  # a person looked again
    assert sent() == {beam, slab} and "Check again" not in c.get("/report").text


def test_a_change_that_makes_no_sense_is_refused(live):
    """"-500 mm south" came back as a clean move, and could be approved and sent. An empty distance was ignored without a word."""
    url, st = live
    c = page(url)
    kinds = {g["kind"]: pid for pid, g in st.ws.problems.items()}
    beam, slab = kinds["beam"], kinds["slab"]
    way = st.ws.options(beam)[0]["direction"]
    for pid, key, bad, good in ((beam, "distance_mm", (-500, 0, None, "", "x", 9000), 300), (slab, "margin_mm", (-50, None, 5000), 0)):
        for v in bad:
            change = dict(direction=way) | {key: v}
            r = c.post(f"/api/options/{pid}", json=change)
            assert r.status_code == 400 and "mm" in r.json()["error"], (key, v)
            r = act(c, "approve", problems=[pid], change=change)
            assert r.status_code == 400 and not st.ws.log, (key, v)
        assert c.post(f"/api/options/{pid}", json={key: good} | (dict(direction=way) if pid == beam else {})).json()[0][key] == good


def test_an_empty_check_setting_is_not_zero(live):
    """An empty field ran every check at 0 mm, so each touch became a clash, and the page did not say so."""
    url, st = live
    c = page(url)
    before = dict(st.ws.p.cfg["checks"])
    for key, hi in (("tolerance_mm", 200), ("clearance_mm", 300)):
        for v in ("", None, "x", -1, hi + 1, "nan"):
            r = c.post("/api/checks", json=dict(tolerance_mm=10, clearance_mm=0) | {key: v})
            assert r.status_code == 400 and f"from 0 to {hi} mm" in r.json()["error"], (key, v)
    assert c.post("/api/checks", json=dict(tolerance_mm=10)).status_code == 400
    assert not st.job and st.ws.round["n"] == 1 and st.ws.p.cfg["checks"] == before
    assert c.post("/api/checks", json=dict(tolerance_mm="0", clearance_mm="25")).status_code == 200  # 0 is fine if a person typed it
    while st.job:
        time.sleep(0.05)
    assert st.ws.round["n"] == 2 and st.ws.p.cfg["checks"] == dict(tolerance=0.0, clearance=0.025)


def test_mcp_drives_the_open_view_but_cannot_approve(live):
    url, st = live
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async def go():
        async with streamable_http_client(url + "/mcp") as streams:
            async with ClientSession(streams[0], streams[1]) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                r = await s.call_tool("list_problems", dict(kind="beam"))
                pid = json.loads(r.content[0].text)["problems"][0]["id"]
                await s.call_tool("show_problem", dict(problem=pid))
                ok = await s.call_tool("propose", dict(problem=pid, reason=f"{pid} has a free place beside the beam."))
                bad = await s.call_tool("say", dict(text="U-4242 is urgent"))
                no = await s.call_tool("approve", dict(problems=[pid]))
                return names, pid, [getattr(x, "is_error", getattr(x, "isError", None)) for x in (ok, bad, no)]
    names, pid, errors = asyncio.run(go())
    assert not any("approve" in n or "reject" in n or "undo" in n for n in names)
    assert st.cmds.view["problem"] == pid and st.cmds.suggestions[pid]["reason"]
    assert errors == [False, True, True]
    assert not st.ws.log


def test_report_escapes_text_from_files(live):
    url, st = live
    c = page(url)
    act(c, "approve", problems=[next(iter(st.ws.problems))], note="<script>alert(1)</script>")
    r = c.get("/report").text
    assert "<script>" not in r and "&lt;script&gt;" in r


def test_new_version_runs_in_the_background(live, tmp_path):
    from conftest import plumbing
    url, st = live
    f = plumbing(tmp_path / "v2.ifc", move=dict(beam=(-2, 0, 0)))
    assert page(url).post("/api/upload/plumb?name=v2.ifc", content=f.read_bytes()).status_code == 200
    end = time.time() + 30
    while st.job and time.time() < end:
        time.sleep(0.1)
    assert st.ws.round["n"] == 2 and len(st.ws.compare()["fixed"]) == 1


def test_broken_file_keeps_the_last_round(live):
    url, st = live
    assert page(url).post("/api/upload/plumb", content=b"ISO-10303-21;\nHEADER;garbage").status_code == 200
    end = time.time() + 30
    while st.job and time.time() < end:
        time.sleep(0.1)
    assert st.ws.round["n"] == 1 and st.ws.p.trades["plumb"]["version"] == 1
    assert "could not be read" in st.cmds.chat[-1]["text"]


def test_the_page_sends_the_header_that_the_service_asks_for():
    """A rename once broke the upload button only, because one file had another header name."""
    import re
    src = Path(__file__).parent.parent / "web" / "src"
    names = {m.lower() for f in src.rglob("*.ts*") for m in re.findall(r"'(X-[A-Za-z-]+)': 'page'", f.read_text(encoding='utf-8'))}
    assert names == {"x-unclash"}


def test_claude_desktop_add_on(live):
    """The file that a person downloads, run like Claude Desktop runs it: over stdio, with the app open and then closed."""
    import os
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("Node.js is not here")
    url, st = live
    folder = st.folder / "add-on"
    zipfile.ZipFile(io.BytesIO(httpx.get(url + "/api/unclash.mcpb", trust_env=False).content)).extractall(folder)
    m = json.loads((folder / "manifest.json").read_text(encoding='utf-8'))
    assert m["user_config"]["address"]["default"] == url and "approve" not in {t["name"] for t in m["tools"]}
    pid = next(iter(st.ws.problems))

    def ask(address, *calls):
        lines = [dict(jsonrpc="2.0", id=1, method="initialize", params=dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="t", version="1"))),
                 dict(jsonrpc="2.0", method="notifications/initialized"), dict(jsonrpc="2.0", id=2, method="tools/list"),
                 *(dict(jsonrpc="2.0", id=10 + i, method="tools/call", params=dict(name=n, arguments=a)) for i, (n, a) in enumerate(calls))]
        r = subprocess.run(["node", folder / m["server"]["entry_point"]], input="".join(json.dumps(x) + "\n" for x in lines), text=True,
                           capture_output=True, timeout=20, env=os.environ | dict(UNCLASH_ADDRESS=address))
        return {x["id"]: x["result"] for x in map(json.loads, r.stdout.splitlines())}
    r = ask(url, ("show_problem", dict(problem=pid)), ("approve", dict(problems=[pid])))
    assert len(r[2]["tools"]) == len(m["tools"]) > 10
    assert not r[10].get("isError") and st.cmds.view["problem"] == pid
    assert r[11]["isError"] and not st.ws.log
    r = ask("http://127.0.0.1:9", ("overview", {}))
    assert r[10]["isError"] and "not open" in r[10]["content"][0]["text"]
