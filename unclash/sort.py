"""Turn raw clashes into problems. Code only, every rule has a name and a plain reason.

A clash first gets a KIND (what it is). Kinds sit in one of three LISTS:
  fix      services against structure and against each other: needs a decision by a person
  arch     services against ceilings, doors, facade and other architectural parts
  walls    services through architectural walls: openings for the builder's-work drawing
  aside    normal by design or the same thing drawn twice; kept and searchable
Clashes of one kind are then joined by shared run, shared part and distance.
"""
from collections import defaultdict

import numpy as np

from . import rules
from .runs import FITTING, LINEAR, Runs, Union

SERVICES = {"mech", "plumb", "sprinkle", "elec", "fire"}
FACADE = {"IfcPlate", "IfcMember", "IfcWindow", "IfcDoor"}

KINDS = {
    # kind: (list, title, why)
    "beam": ("fix", "Through a beam", "A service passes through a structural beam."),
    "column": ("fix", "Through a column", "A service passes through a structural column."),
    "footing": ("fix", "Through a footing", "A service passes through a footing or pile cap."),
    "strwall": ("fix", "Through a structural wall", "A service passes through a structural wall with no modelled opening."),
    "strobj": ("fix", "Through another structural part", "A service takes the same space as a stair, plate, roof or other part of the structure."),
    "slab": ("fix", "Slab opening needed", "A service passes through a floor slab with no modelled opening."),
    "slab_edge": ("fix", "Slab opening too small", "A service cuts the edge of an opening that is already in the slab."),
    "embedded": ("fix", "Sits in the slab", "Part of a service or fixture is cast into the slab but does not pass through it."),
    "services": ("fix", "Services cross", "Two services take the same space."),
    "facade": ("arch", "Through a door, window or facade", "A service passes through a door, a window or the facade."),
    "ceiling": ("arch", "Runs in the ceiling", "A pipe or duct runs level inside the ceiling."),
    "arcobj": ("arch", "Hits an architectural part", "A service takes the same space as an architectural part."),
    "wall": ("walls", "Wall opening", "A service crosses an architectural wall."),
    "inwall": ("aside", "Inside a wall", "A pipe, socket or fixture sits inside the thickness of a wall. This is normal for a stud wall."),
    "ceilfit": ("aside", "Fitted in the ceiling", "A light, diffuser, detector, sprinkler head or its vertical drop goes through the ceiling. This is normal."),
    "twice": ("aside", "Drawn twice", "The same kind of item is in the same place in two models."),
    "arcstr": ("aside", "Architecture against structure", "Wall, cladding or column finish drawn over the frame. Check it with the architect, not as a service clash."),
}


FAMILY = {"slab_edge": "slab", "embedded": "slab"}  # one place in one slab is one problem
# How far apart two clashes may be and still be one problem, in metres.
SAME_RUN = {"slab": 2.0, "services": 6.0}       # other kinds: 12
SAME_PART = {"slab": 2.0, "services": 1.0, "wall": 0.6, "inwall": 1.5}  # other kinds: 0.5


DRAIN = ("sanitary", "waste", "soil", "sewer", "sewage", "drain", "schmutzwasser", "abwasser")


def is_drain(system):
    s = system.lower()
    return any(w in s for w in DRAIN)


def words(name):
    s = name.lower().replace("_", " ").replace("-", " ")
    return {w for w in s.split(":")[0].split() if len(w) > 3}


class Sorter:
    def __init__(self, project):
        self.p = project
        self.models = {t: project.model(t) for t in project.trades}
        self.part = {t: {p["guid"]: p for p in m.parts} for t, m in self.models.items()}
        self.runs = {t: Runs(m) for t, m in self.models.items() if t in SERVICES}
        self.floors = self._floors()
        self.openings = defaultdict(list)
        for t in ("str", "arc"):
            if t in self.models:
                for p in self.models[t].parts:
                    if p["cls"] == "IfcOpeningElement":
                        v, _ = self.models[t].mesh(p["guid"])
                        self.openings[p["host"]].append((p["guid"], v.min(0), v.max(0)))

    def _floors(self):
        """Main floors: the architect's storeys if there are any, else those of another trade."""
        order = sorted(self.models, key=lambda t: (t != "arc", t != "str"))
        levels = next((lv for t in order if (lv := self.models[t].meta["levels"])), [])
        out = []
        for lv in levels:
            name, n = lv["name"] or f"Level at {lv['z']:.2f} m", 2
            while name in dict(out):
                name, n = f"{lv['name']} ({n})", n + 1
            out.append((name, lv["z"]))
        return out or [("Building", min(float(p["m"][11]) for m in self.models.values() for p in m.parts))]

    def floor(self, z):
        name = self.floors[0][0]
        for n, e in self.floors:
            if z >= e - 0.3:  # a slab hangs just below its level
                name = n
        return name

    # what is it? ---------------------------------------------------------------
    def kind(self, c):
        a, b = self.part[c["ta"]][c["a"]], self.part[c["tb"]][c["b"]]
        if c["ta"] == "str" and c["tb"] == "arc":
            return "arcstr"
        if c["ta"] in SERVICES:
            return "services"
        vertical = self._vertical(c["tb"], c["b"])
        if c["ta"] == "str":
            k = a["cls"]
            if k == "IfcSlab":
                if self.cut_opening(c):
                    return "slab_edge"
                slab = self.models["str"].mesh(c["a"])[0][:, 2]
                thick = slab.max() - slab.min()
                return "slab" if c["hi"][2] - c["lo"][2] >= 0.9 * thick else "embedded"
            if k in ("IfcFooting", "IfcPile"):
                return "footing"
            if k == "IfcColumn":
                return "column"
            if k.startswith("IfcWall"):
                return "strwall"
            return "beam" if k in ("IfcBeam", "IfcMember") else "strobj"
        k = a["cls"]
        linear = b["cls"] in LINEAR or b["cls"] in FITTING
        if words(a["name"]) & words(b["name"]) - {"wall", "mounted", "ceiling", "standard"} and not linear:
            return "twice"
        if k.startswith("IfcWall"):
            return self._wall(c, linear)
        if k == "IfcCovering":
            if not linear or vertical or vertical is None:
                return "ceilfit"
            return "ceiling"
        if k in FACADE:
            return "facade"
        if k == "IfcColumn":
            return "arcobj"
        return "arcobj"

    def _vertical(self, trade, guid):
        d = self.runs[trade].direction(guid) if trade in self.runs else None
        return None if d is None else abs(d[2]) > 0.7

    def _wall(self, c, linear):
        """Across the wall, or along the inside of it?"""
        if not linear:
            return "inwall"
        d = self.runs[c["tb"]].direction(c["b"])
        n = self.wall_normal(c["a"])
        if d is None or n is None:
            return "inwall"
        return "wall" if abs(d @ n) > 0.5 else "inwall"

    def wall_normal(self, guid, trade="arc"):
        m = np.array(self.part[trade][guid]["m"]).reshape(4, 4)
        v = self.models[trade].shape(self.part[trade][guid]["shape"])[0]
        s = v.max(0) - v.min(0)
        if min(s[0], s[1]) > 0.6 * max(s[0], s[1]):
            return None
        return m[:3, 0] if s[0] < s[1] else m[:3, 1]

    def cut_opening(self, c, reach=0.0):
        """An existing opening in this host whose plan box meets the clash."""
        for g, lo, hi in self.openings.get(c["a"], []):
            if all(c["lo"][i] <= hi[i] + reach and c["hi"][i] >= lo[i] - reach for i in range(3)):
                return g
        return None

    # what belongs together? ------------------------------------------------------
    def run_of(self, trade, guid):
        return f"{trade}:{self.runs[trade].run(guid)}" if trade in self.runs else f"{trade}:{guid}"

    def group(self, clashes):
        by = defaultdict(list)
        for c in clashes:
            c = dict(c)
            k = self.kind(c)
            c["kind2"], fam = k, FAMILY.get(k, k)
            mid = (c["lo"][2] + c["hi"][2]) / 2
            c["floor"] = self.floor(self.top(c) if fam == "slab" else mid)
            by[(fam, c["floor"], (c["ta"], c["tb"]) if k in ("services", "arcstr") else ())].append(c)
        out = []
        for (k, floor, _), cs in by.items():
            u = Union()
            run, host, kindred = defaultdict(list), defaultdict(list), defaultdict(list)
            for i, c in enumerate(cs):
                u.find(i)
                sides = [(c["tb"], c["b"])] + ([(c["ta"], c["a"])] if k == "services" else [])
                for t, g in sides:
                    run[self.run_of(t, g)].append(i)
                if k != "services":
                    host[c["a"]].append(i)
                b = self.part[c["tb"]][c["b"]]
                if KINDS[k][0] == "fix" and k != "slab" and b["cls"] not in LINEAR and b["cls"] not in FITTING:
                    # The same light on forty beams is one wrong height, not forty problems.
                    a = self.part[c["ta"]][c["a"]]
                    kindred[(c["tb"], b["type"] or b["name"].split(":")[0], a["cls"])].append(i)
            for ids in kindred.values():
                for j in ids[1:]:
                    u.join(ids[0], j)
            for bucket, reach in ((run, SAME_RUN.get(k, 12.0)), (host, SAME_PART.get(k, 0.5))):
                for ids in bucket.values():
                    ids.sort(key=lambda i: cs[i]["lo"][0])
                    for n, i in enumerate(ids):
                        for j in ids[n + 1:]:
                            if u.find(i) != u.find(j) and gap(cs[i], cs[j]) <= reach:
                                u.join(i, j)
            sets = defaultdict(list)
            for i, c in enumerate(cs):
                sets[u.find(i)].append(c)
            out += [self.problem(k, floor, s) for s in sets.values()]
        return out

    def top(self, c):
        return float(self.models[c["ta"]].mesh(c["a"])[0][:, 2].max())

    def service_width(self, trade, guid):
        return width(self.runs[trade], guid) if trade in self.runs else None

    def gravity(self, trade, guid):
        return trade == "plumb" and is_drain(self.part[trade][guid]["system"])

    def serious(self, kind, cs):
        """The most serious clash decides the level of the problem."""
        best = (0, [])
        for c in cs:
            k = c["kind2"] if kind in ("slab", "slab_edge", "embedded") else kind
            sides = [(c["tb"], c["b"])] + ([(c["ta"], c["a"])] if k == "services" else [])
            sizes = [w for w in (self.service_width(t, g) for t, g in sides) if w is not None]
            r = rules.severity(k, min(sizes) if sizes else None, c["depth"] < 0.025 and c["share"] < 0.5,
                               any(self.gravity(t, g) for t, g in sides), self.part[c["tb"]][c["b"]]["cls"] not in LINEAR | FITTING)
            if r[0] and (not best[0] or r[0] < best[0]):
                best = r
        return best

    def problem(self, kind, floor, cs):
        cs.sort(key=lambda c: (-c["depth"], c["id"]))
        lo = np.min([c["lo"] for c in cs], 0)
        hi = np.max([c["hi"] for c in cs], 0)
        trades = sorted({t for c in cs for t in (c["ta"], c["tb"])}, key=list(self.p.trades).index)
        depth = max(c["depth"] for c in cs)
        if kind == "slab":  # name the place after the most telling clash in it
            kinds = {c["kind2"] for c in cs}
            kind = next(k for k in ("slab", "slab_edge", "embedded") if k in kinds)
        serious = self.serious(kind, cs)
        return dict(kind=kind, list=KINDS[kind][0], floor=floor, trades=trades, clashes=[c["id"] for c in cs],
                    a=sorted({c["a"] for c in cs}), b=sorted({c["b"] for c in cs}),
                    runs=sorted({self.run_of(c["tb"], c["b"]) for c in cs}), priority=5 - serious[0] if serious[0] else 0, basis=serious[1], depth=depth,
                    lo=lo.tolist(), hi=hi.tolist())


def width(runs, guid):
    """Width of a service in mm: the pipe diameter or the wide side of a duct. None for a fixture."""
    ax = runs.axis.get(guid) or next((runs.axis[g] for g in runs.parts(guid) if g in runs.axis), None)
    return int(round(ax[3][1] * 1000)) if ax else None


def gap(a, b):
    return float(np.linalg.norm([max(0.0, a["lo"][i] - b["hi"][i], b["lo"][i] - a["hi"][i]) for i in range(3)]))
