"""Projects from a person's own files, through the page."""
import json
import time

import pytest
from conftest import mixed, plumbing, structure
from test_service import act, live, page  # noqa: F401 (live is a fixture)

from unclash.intake import NotUsable, guess_trade, scan
from unclash.project import Project
from unclash.workspace import Workspace


def wait(st, seconds=60):
    end = time.time() + seconds
    while st.job and time.time() < end:
        time.sleep(0.05)
    assert not st.job


def drop(c, path):
    return c.post(f"/api/drop?name={path.name}", content=path.read_bytes())


def new(c, name, files):
    return c.post("/api/projects", json=dict(name=name, files=[dict(id=drop(c, p).json()["id"], trade=t) for t, p in files]))


@pytest.mark.parametrize("name, trade", [
    ("Tower_STR_v3.ifc", "str"), ("A-ARCH.ifc", "arc"), ("hvac level 2.ifc", "mech"), ("Plumbing.ifc", "plumb"), ("FireAlarm.ifc", "fire"),
    ("Sprinkler.ifc", "sprinkle"), ("ELEC.ifc", "elec"), ("Project-MEP.ifc", "split")])
def test_guess_from_the_name(name, trade):
    from collections import Counter
    assert guess_trade(name, Counter(WALL=5), Counter())[0] == trade


def test_guess_from_the_parts(tmp_path):
    assert scan(structure(tmp_path / "x.ifc"))["guess"] == "str"
    assert scan(plumbing(tmp_path / "y.ifc"))["guess"] == "plumb"


def test_one_file_with_several_trades(tmp_path):
    p = Project.create(tmp_path / "p", dict(name="Mixed"), dict(split=mixed(tmp_path / "all.ifc")))
    assert list(p.trades) == ["str", "mech", "plumb", "sprinkle"]
    ws = Workspace(p.dir)
    assert {ws.noun("mech", q["guid"]) for q in ws.p.model("mech").parts} == {"duct"}
    assert {tuple(x["trades"]) for x in ws.problems.values()} == {("str", "mech"), ("str", "plumb"), ("str", "sprinkle")}


def test_one_trade_is_not_enough(tmp_path):
    with pytest.raises(NotUsable):
        Project.create(tmp_path / "p", dict(name="One"), dict(str=structure(tmp_path / "s.ifc")))


def test_new_project_from_the_page(live, tmp_path):  # noqa: F811
    url, st = live
    c = page(url)
    act(c, "approve", problems=[next(iter(st.ws.problems))])
    first = st.folder.name
    r = drop(c, structure(tmp_path / "Block A str.ifc")).json()
    assert r["guess"] == "str" and r["parts"] >= 3
    assert new(c, "../My  tower", [("str", tmp_path / "Block A str.ifc"), ("plumb", plumbing(tmp_path / "pl.ifc"))]).status_code == 200
    wait(st)
    assert st.folder.name == "my-tower" and st.folder.parent == st.work
    s = c.get("/api/state").json()
    assert s["info"]["name"] == "../My tower" and s["log"] == [] and s["counts"]["fix"]["problems"] > 0
    assert not st.incoming.exists()
    # back to the first project: its decision is still there
    assert c.post(f"/api/open/{first}", json={}).status_code == 200
    wait(st)
    assert len(c.get("/api/state").json()["log"]) == 1
    assert c.post(f"/api/delete/{first}", json={}).status_code == 400  # it is open
    assert [p["id"] for p in c.post("/api/delete/my-tower", json={}).json()["projects"]] == [first]
    assert not (st.work / "my-tower").exists()


def test_only_the_page_can_make_open_or_delete(live, tmp_path):  # noqa: F811
    import httpx
    url, st = live
    plain = httpx.Client(base_url=url, trust_env=False)
    for path in ("/api/drop", "/api/projects", "/api/example", f"/api/open/{st.folder.name}", f"/api/delete/{st.folder.name}", "/api/add", "/api/stop"):
        assert plain.post(path, json={}).status_code == 403
    c = page(url)
    for bad in ("..", "%2e%2e", "p%2f..", "nothing"):
        assert c.post(f"/api/delete/{bad}", json={}).status_code in (404, 405)
    assert c.post("/api/projects", json=dict(name="x", files=[dict(id="../../p", trade="str"), dict(id="0" * 16, trade="arc")])).status_code == 400


def test_a_damaged_file_changes_nothing_and_can_be_tried_again(live, tmp_path):  # noqa: F811
    url, st = live
    c, before = page(url), st.folder
    bad = tmp_path / "bad.ifc"
    whole = plumbing(tmp_path / "ok.ifc").read_bytes()
    bad.write_bytes(whole[:len(whole) // 2])
    assert "end of this file is missing" in drop(c, bad).json()["error"]
    bad.write_bytes(b"ISO-10303-21;\nHEADER;garbage\n#1=IFCPIPESEGMENT(\nEND-ISO-10303-21;" + b" " * 100)
    ids = [dict(id=drop(c, structure(tmp_path / "s.ifc")).json()["id"], trade="str"), dict(id=drop(c, bad).json()["id"], trade="plumb")]
    assert c.post("/api/projects", json=dict(name="Bad", files=ids)).status_code == 200
    wait(st)
    assert st.folder == before and not (st.work / "bad").exists()
    ids[1]["id"] = drop(c, tmp_path / "ok.ifc").json()["id"]
    assert c.post("/api/projects", json=dict(name="Good", files=ids)).status_code == 200
    wait(st)
    assert st.folder.name == "good"


def test_stop(live, tmp_path):  # noqa: F811
    url, st = live
    c, before = page(url), st.folder
    new(c, "Slow", [("str", structure(tmp_path / "s.ifc")), ("plumb", plumbing(tmp_path / "p.ifc"))])
    assert c.post("/api/stop", json={}).status_code == 200
    wait(st)
    assert st.folder == before and not (st.work / "slow").exists()


def test_add_a_file_later(live, tmp_path):  # noqa: F811
    url, st = live
    c = page(url)
    n = len(st.ws.problems)
    f = drop(c, mixed(tmp_path / "mep.ifc")).json()
    assert c.post("/api/add", json=dict(files=[dict(id=f["id"], trade="split")])).status_code == 200
    wait(st)
    assert list(st.ws.p.trades) == ["str", "mech", "plumb", "sprinkle"] and st.ws.round["n"] == 2 and len(st.ws.problems) > n
    assert set(st.cmds.view["trades"]) == set(st.ws.p.trades)


@pytest.mark.parametrize("wrong", ["s.ifc", "p1.ifc"])  # the file of another trade, and the file that is already there
def test_a_file_that_is_already_here_is_not_a_new_version(live, tmp_path, wrong):  # noqa: F811
    """The structure file as a new plumbing file once ended in a project that nobody could open again."""
    url, st = live
    c = page(url)
    cfg, files = (st.folder / "project.json").read_bytes(), st.folder / "files"
    r = c.post("/api/upload/plumb?name=other name.ifc", content=(tmp_path / wrong).read_bytes())
    wait(st)
    assert r.status_code == 400 and "other name.ifc is already in this project, under" in r.json()["error"]
    assert c.get("/api/state").json()["round"]["n"] == 1 and (st.folder / "project.json").read_bytes() == cfg
    assert not list(files.iterdir())  # the refused copy does not stay on the disk
    # the right file still works
    f = plumbing(tmp_path / "v2.ifc", move=dict(beam=(-2, 0, 0)))
    assert c.post("/api/upload/plumb?name=v2.ifc", content=f.read_bytes()).status_code == 200
    wait(st)
    assert c.get("/api/state").json()["round"]["n"] == 2


def test_the_same_file_twice_makes_no_project(live, tmp_path):  # noqa: F811
    url, st = live
    c, before = page(url), st.folder
    s = structure(tmp_path / "a.ifc")
    (tmp_path / "b.ifc").write_bytes(s.read_bytes())
    assert new(c, "Twice", [("str", s), ("plumb", tmp_path / "b.ifc")]).status_code == 200
    wait(st)
    assert st.folder == before and not (st.work / "twice").exists() and c.get("/api/state").status_code == 200
    with pytest.raises(NotUsable, match="a.ifc and b.ifc are the same file"):
        Project.create(tmp_path / "t", dict(name="Twice"), dict(str=s, plumb=tmp_path / "b.ifc"))


def test_two_files_for_one_trade(tmp_path):
    p = Project.create(tmp_path / "p", dict(name="Two"), dict(str=structure(tmp_path / "s.ifc"), plumb=[
        plumbing(tmp_path / "p1.ifc", drop=("beam", "graze", "near", "hole")), plumbing(tmp_path / "p2.ifc", drop=("slab", "graze", "near", "hole"))]))
    ws = Workspace(p.dir)
    assert {x["kind"] for x in ws.problems.values()} >= {"slab", "beam"}
    p.replace("plumb", plumbing(tmp_path / "p3.ifc", drop=("slab", "beam", "graze", "near", "hole"), extra=[(4, -4, 2.95)]), 1)
    assert [s["file"] for s in p.trades["plumb"]["sources"]] == ["p1.ifc", "p3.ifc"] and p.trades["plumb"]["version"] == 2


def test_empty_start(tmp_path):
    """No project yet: the page and MCP still answer, and say what to do."""
    from fastapi.testclient import TestClient

    from unclash import server
    with TestClient(server.create(None, ["testserver"], tmp_path / "work")) as c:
        s = c.get("/api/state").json()
        assert s["project"] is None and s["projects"] == [] and json.dumps(s["example"])
        assert c.get("/api/problems/fix").status_code == 409 and c.get("/report").status_code == 409


def test_a_result_file_appears_whole(tmp_path, monkeypatch):
    """The page asks many times each second whether a trade is ready. It once read a half-written file."""
    from pathlib import Path
    p = Project.create(tmp_path / "p", dict(name="Race"), dict(str=structure(tmp_path / "s.ifc"), plumb=plumbing(tmp_path / "p.ifc")))
    real, seen = Path.write_text, []
    monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: (real(self, "{"), seen.append(p.converted("str")), real(self, *a, **k))[-1])
    p.convert("str", log=lambda x: None)
    assert seen == [False] and p.converted("str")
