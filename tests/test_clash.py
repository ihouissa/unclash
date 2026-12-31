"""Known clashes, known clean cases, exact sizes, versions."""
import json
import math
import random

import manifold3d as mf
import numpy as np
import pytest
from conftest import guid, plumbing

from unclash import clash
from unclash.project import Project
from unclash.workspace import Workspace

PIPE = {k: guid(5001 + i) for i, k in enumerate(("slab", "hole", "beam", "graze", "near"))}


def by_pipe(ws):
    return {c["b"]: c for c in ws.raw.values()}


def test_known_clashes_and_clean_cases(make):
    c = by_pipe(make())
    assert set(c) == {PIPE["slab"], PIPE["beam"]}  # through the opening, 5 mm graze and 20 mm gap are all clean
    s = c[PIPE["slab"]]
    assert s["hi"][2] - s["lo"][2] == pytest.approx(0.2, abs=1e-3)
    assert s["volume"] == pytest.approx(math.pi * 0.05**2 * 0.2, rel=0.03)
    assert s["depth"] == pytest.approx(0.1, abs=2e-3)


def test_tolerance_and_clearance(make):
    c = by_pipe(make(checks=dict(tolerance=0.002, clearance=0.03)))
    assert c[PIPE["graze"]]["kind"] == "hard" and c[PIPE["graze"]]["depth"] == pytest.approx(0.005, abs=1e-3)
    near = c[PIPE["near"]]
    assert near["kind"] == "clearance" and near["gap"] == pytest.approx(0.02, abs=1e-3)
    assert PIPE["hole"] not in c


def test_kinds_and_opening_check(make):
    ws = make()
    kinds = {g["b"][0]: g["kind"] for g in ws.problems.values()}
    assert kinds == {PIPE["slab"]: "slab", PIPE["beam"]: "beam"}
    pid = ws.owner[by_pipe(ws)[PIPE["slab"]]["id"]]
    assert "This slab already has 1 modelled opening. None of them is at these places." in ws.explain(pid)


def test_edge_of_opening(make):
    ws = make(move=dict(hole=(3.25, 3, 2.6)))
    g = next(g for g in ws.problems.values() if g["b"] == [PIPE["hole"]])
    assert g["kind"] == "slab_edge"
    o = ws.options(g["id"])[0]
    assert o["items"][0]["enlarge"] and min(o["items"][0]["size_mm"]) >= 500


def test_random_boxes_match_plain_arithmetic():
    rnd = random.Random(7)
    hits = 0
    for _ in range(300):
        a, b = ([[rnd.uniform(0, 3) for _ in range(3)], [rnd.uniform(.2, 2) for _ in range(3)]] for _ in range(2))
        solid = lambda q: mf.Manifold.cube(tuple(q[1])).translate(tuple(q[0]))
        o = [min(a[0][i] + a[1][i], b[0][i] + b[1][i]) - max(a[0][i], b[0][i]) for i in range(3)]
        x = solid(a) ^ solid(b)
        if min(o) <= 1e-4:
            assert x.volume() < 1e-3
            continue
        hits += 1
        m = clash.measure(x)
        assert m["volume"] == pytest.approx(np.prod(o), rel=1e-3)
        assert m["depth"] == pytest.approx(min(o), abs=1e-4)
    assert hits > 40


def test_open_shape_is_reported_not_dropped():
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0.0]])
    assert clash.repair(v, np.array([[0, 1, 2]]))[0] is None


def test_versions_show_new_fixed_and_open(make, tmp_path):
    ws = make()
    old = {g["b"][0]: g["id"] for g in ws.problems.values()}
    ws.decide("approve", [old[PIPE["slab"]]])
    p = Project(ws.p.dir)
    p.replace("plumb", plumbing(tmp_path / "p2.ifc", move=dict(beam=(-2, 0, 0)), extra=[(-4, -4, 2.5)]))
    ws = Workspace(p.dir)
    r = ws.compare()
    assert [f["id"] for f in r["fixed"]] == [old[PIPE["beam"]]]
    assert len(r["new"]) == 1 and r["open"] == 1 and r["raw"]["part_removed"] == 0
    kept = ws.summary(old[PIPE["slab"]])
    assert kept["status"] == "approved" and not kept["stale"]
    assert r["new"][0] not in old.values()  # an old ID is never used again


def test_decision_goes_stale_when_the_clash_changes(make, tmp_path):
    ws = make()
    pid = next(g["id"] for g in ws.problems.values() if g["kind"] == "beam")
    ws.decide("reject", [pid])
    p = Project(ws.p.dir)
    p.replace("plumb", plumbing(tmp_path / "p2.ifc", move=dict(beam=(-2, -2.9, 2))))
    assert Workspace(p.dir).summary(pid)["stale"]


@pytest.mark.parametrize("to, stale", [
    ((-1.95, -3, 2), True),    # 50 mm along the beam: the overlap is as deep as before, but in another place
    ((-1.998, -3, 2), False),  # 2 mm: a new export of the same model can differ by that
    ((-2, -3, 2.05), False)])  # along its own length: it goes through the beam at the same place
def test_decision_goes_stale_when_the_clash_moves(make, tmp_path, to, stale):
    ws = make()
    pid = next(g["id"] for g in ws.problems.values() if g["kind"] == "beam")
    ws.decide("approve", [pid])
    depth = ws.summary(pid)["depth_mm"]
    p = Project(ws.p.dir)
    p.replace("plumb", plumbing(tmp_path / "p2.ifc", move=dict(beam=to)))
    ws = Workspace(p.dir)
    assert ws.summary(pid)["depth_mm"] == depth and ws.summary(pid)["stale"] == stale
    ws.decide("approve", [pid])  # a person looked again
    assert not Workspace(p.dir).summary(pid)["stale"]


def test_an_older_log_without_places_can_still_be_read(make, tmp_path):
    """Before the place was kept, a decision held only the depth of each clash."""
    ws = make()
    pid = next(g["id"] for g in ws.problems.values() if g["kind"] == "beam")
    e = ws.decide("approve", [pid])
    e["basis"][pid] = {c["id"]: round(c["depth"] * 1000) for c in ws.clashes_of(pid)}
    ws.log_path.write_text(json.dumps(e) + "\n", encoding="utf-8")
    assert not Workspace(ws.p.dir).summary(pid)["stale"]
    e["basis"][pid] = {c: d + 1 for c, d in e["basis"][pid].items()}
    ws.log_path.write_text(json.dumps(e) + "\n", encoding="utf-8")
    assert Workspace(ws.p.dir).summary(pid)["stale"]


def test_deleted_part_is_called_out(make, tmp_path):
    ws = make()
    p = Project(ws.p.dir)
    p.replace("plumb", plumbing(tmp_path / "p2.ifc", drop=("beam",)))
    assert Workspace(p.dir).compare()["raw"]["part_removed"] == 1


def test_height_difference_is_found(make):
    ws = make(site_z=0.0266)
    assert ws.file_check()["off_mm"] == {"plumb": 26.6}


def test_undo_and_log(make):
    ws = make()
    pid = next(iter(ws.problems))
    ws.decide("approve", [pid], note="ok")
    assert ws.summary(pid)["status"] == "approved"
    ws.undo()
    assert ws.summary(pid)["status"] == "open"
    again = Workspace(ws.p.dir)
    assert [e["action"] for e in again.log] == ["approve", "undo"]  # nothing is erased


def test_move_proposal_is_checked(make):
    ws = make()
    pid = next(g["id"] for g in ws.problems.values() if g["kind"] == "beam")
    o = ws.options(pid)[0]
    assert o["action"] == "move" and o["new"] == 0 and o["left"] == 0
    assert o["distance_mm"] == 180  # 100 beam half + 50 pipe half + 25 clear, up to 10 mm
    short = ws.options(pid, dict(direction=o["direction"], distance_mm=50))[0]
    assert short["left"] == 1 and short["sure"] == "low"


def test_a_thin_plate_is_a_full_hit_and_a_touch_is_not(make):
    ws = make(checks=dict(tolerance=0.002))
    c = by_pipe(ws)
    assert c[PIPE["beam"]]["share"] == pytest.approx(1, abs=0.03)
    assert c[PIPE["graze"]]["share"] < 0.1
    level = {g["b"][0]: g["priority"] for g in ws.problems.values()}
    assert level[PIPE["beam"]] == 4 and level[PIPE["graze"]] == 2
    pipe, plate = (mf.Manifold.cylinder(1, 0.05, 0.05, 32), mf.Manifold.cube((1, 1, 0.012), True).translate((0, 0, 0.5)))
    m = clash.measure(pipe ^ plate)
    assert m["depth"] == pytest.approx(0.012, abs=1e-3)
    assert clash.share(m["points"], (np.array([0, 0, 1.0]), 0.1)) > 0.95


def test_lining_up_heights(make):
    ws = make(site_z=0.3)  # the slab pipe is long enough to stay a clash; the beam pipe is not moved out either
    p = Project(ws.p.dir)
    p.trades["plumb"]["dz"] = -0.3
    p.save()
    level = Workspace(p.dir)
    assert level.file_check() == dict(reference="str", off_mm={}, lined_up=True, apart={})
    c = by_pipe(level)
    assert set(c) == {PIPE["slab"], PIPE["beam"]}
    assert c[PIPE["slab"]]["volume"] == pytest.approx(math.pi * 0.05**2 * 0.2, rel=0.03)


def test_severity_follows_the_published_limits():
    from unclash.rules import SOURCES, severity
    level = lambda *a: severity(*a)[0]
    assert level("beam", 400, False, False, False) == 1      # Ashghal: beam against main duct
    assert level("beam", 40, False, False, False) == 2
    assert [level("services", s, False, False, False) for s in (120, 100, 99, 50, 49)] == [2, 2, 3, 3, 4]  # NZ: 50 and 100 mm
    assert level("services", 60, False, True, False) == 2    # a drain is harder to move
    assert level("slab", 100, False, False, False) == 3 and level("slab", 200, False, False, False) == 2
    assert level("wall", 40, False, False, False) == 4 and level("inwall", 40, False, False, False) == 0
    for k in ("beam", "column", "services", "slab", "embedded", "facade", "ceiling", "wall"):
        assert all(src in SOURCES for _, src in severity(k, 80, False, False, False)[1])


def test_card_says_what_and_where(make):
    ws = make()
    pid = next(g["id"] for g in ws.problems.values() if g["kind"] == "beam" and ws.detail(g["id"])["elements"][-1]["through"])
    d = ws.detail(pid)
    assert "Pipe 100 mm" in d["title"]
    a, b = d["elements"]
    assert (a["side"], a["trade"], a["what"]) == ("a", "str", "beam")
    assert (b["what"], b["size"], b["count"]) == ("pipe", "100 mm", 1)
    assert d["where"].startswith("Level 1, ") and "2.50 to 2.90 m above Level 1" in d["where"]


def test_size_of_long_short_round_and_square():
    from unclash.runs import section
    t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    ring = np.stack([0.125 * np.cos(t), 0.125 * np.sin(t)], 1)
    stub = np.concatenate([np.c_[ring, np.full(24, z)] for z in (-0.05, 0.05)])  # wider than it is long
    assert section(stub, np.array([0, 0, 1.0])) == (250, 250)
    box = np.array([[x, y, z] for x in (-1, 1) for y in (-0.15, 0.15) for z in (-0.15, 0.15)])
    assert section(box, np.array([1.0, 0, 0])) == (300, 300)
    turn = np.array([[np.cos(0.6), -np.sin(0.6), 0], [np.sin(0.6), np.cos(0.6), 0], [0, 0, 1]])
    flat = np.array([[x, y, z] for x in (-0.375, 0.375) for y in (-0.15, 0.15) for z in (-2, 2)]) @ turn.T
    assert section(flat, np.array([0, 0, 1.0])) == (750, 300)


def test_type_text_from_a_file_is_not_a_source_of_numbers(make):
    from unclash.guard import Ledger
    g = Ledger()
    g.learn(dict(type_from_file="533x210x92UB"))
    assert not g.check("Beam 533x210x92UB.") and g.check("It is 533 mm.")


def test_a_changed_decision_counts_as_open(make):
    ws = make()
    n = ws.counts()["fix"]["open"]
    pid = next(iter(ws.problems))
    e = ws.decide("reject", [pid])
    assert ws.counts()["fix"]["open"] == n - 1
    e["basis"][pid] = {}
    assert ws.counts()["fix"]["open"] == n


def test_places_alike_do_not_replace_a_decision(make):
    ws = make(extra=[(-3, 0, 2.5), (0, 3, 2.5), (4, 0, 2.5)])
    one, two, three = next(xs for xs in ws.series.values() if len(xs) == 3)
    assert ws.detail(one)["alike"] == [two, three]
    no = ws.decide("reject", [two], note="Operating room below")
    d = ws.detail(one)
    assert d["alike"] == [three] and d["alike_decided"] == 1
    ws.decide("approve", [one, *d["alike"]])
    assert ws.detail(two)["decision"]["n"] == no["n"] and ws.summary(three)["status"] == "approved"
    no["basis"][two] = {}  # the model changed there: it needs its own look, not a decision from another place
    ws.undo()
    assert ws.summary(two)["stale"] and ws.detail(one)["alike"] == [three]


# shapes as real files have them -------------------------------------------------------------
CUBE_V = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
CUBE_F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])


def test_faces_that_point_both_ways_are_turned():
    f = CUBE_F.copy()
    f[::3] = f[::3, ::-1]
    assert clash._one(CUBE_V, f) is None
    s, filled = clash.repair(CUBE_V, f)
    assert s.volume() == pytest.approx(1) and not filled


def test_a_hole_is_closed_and_said():
    s, filled = clash.repair(CUBE_V * 2, CUBE_F[2:])  # one side of the box is missing
    assert s.volume() == pytest.approx(8, rel=0.01) and filled


def test_the_same_box_twice_has_the_right_depth():
    s, _ = clash.repair(np.r_[CUBE_V, CUBE_V], np.r_[CUBE_F, CUBE_F + 8])
    half = clash._one(CUBE_V + [0.5, 0, 0], CUBE_F)
    assert clash.measure(s ^ half)["depth"] == pytest.approx(0.5)


def test_a_large_open_sheet_is_not_guessed():
    assert clash.repair(CUBE_V * 5, CUBE_F[:2])[0] is None


def test_map_coordinates_do_not_change_the_result(tmp_path):
    """A site 500 km from zero: without a near origin, 32-bit numbers would lose 30 mm."""
    from conftest import plumbing, structure
    from unclash.project import Project
    from unclash.workspace import Workspace
    out = []
    for name, at in (("near", (0, 0)), ("far", (234567.0, 501234.0))):
        ws = Workspace(Project.create(tmp_path / name, dict(name=name), dict(
            str=structure(tmp_path / f"{name}s.ifc", at=at), plumb=plumbing(tmp_path / f"{name}p.ifc", at=at))).dir)
        out.append({c["id"]: round(c["depth"], 3) for c in ws.raw.values()})
        assert not ws.apart
    assert out[0] == out[1] and out[0]


def test_files_in_other_places_are_reported(tmp_path):
    from conftest import plumbing, structure
    from unclash.project import Project
    from unclash.workspace import Workspace
    p = Project.create(tmp_path / "p", dict(name="Apart"), dict(str=structure(tmp_path / "s.ifc"), plumb=plumbing(tmp_path / "p.ifc", at=(5000, 0))))
    assert list(Workspace(p.dir).file_check()["apart"]) == ["plumb"]
