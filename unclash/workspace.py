"""Problems with lasting IDs, rounds, proposals and the decision log."""
import json
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import manifold3d as mf
import numpy as np

from . import pack
from .project import ENGINE, Project, write_json
from .propose import Proposer, clean
from .rules import SOURCES
from .runs import FITTING, LINEAR
from .sort import KINDS, Sorter, is_drain

LISTS = {"fix": "Structure and services", "arch": "Services and architecture", "walls": "Wall openings",
         "aside": "Set aside by a rule"}
LEVEL = {4: "Severity 1", 3: "Severity 2", 2: "Severity 3", 1: "Severity 4", 0: "None"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def mm(x):
    return int(round(x * 1000))


MOVED = 5  # mm. A new export of the same model can shift a shape a little; that is not a change


def changed(was, now):
    """Other clashes, another depth, or an overlap in another place. Older logs hold only the depth, as one number."""
    if was.keys() != now.keys():
        return True
    for c, new in now.items():
        old = was[c] if isinstance(was[c], list) else [was[c]]
        if old[0] != new[0] or any(abs(a - b) >= MOVED for a, b in zip(old[1:], new[1:])):
            return True
    return False


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 'es' if word.endswith(('s', 'sh', 'ch')) else 's'}"


class Workspace:
    def __init__(self, folder, project=None):
        self.p = project or Project(folder)
        self.lock = threading.RLock()
        self.log_path = self.p.dir / "decisions.jsonl"
        self.log = [json.loads(x) for x in self.log_path.read_text(encoding="utf-8").splitlines()] if self.log_path.exists() else []
        self.rounds = sorted((self.p.dir / "rounds").glob("*.json"), key=lambda f: int(f.stem))
        self.reload()

    # build -----------------------------------------------------------------------
    def reload(self):
        for t in self.p.trades:
            self.p.convert(t)
        self.p.run()
        self.sorter = Sorter(self.p)
        self.prop = Proposer(self.p, self.sorter)
        self.raw = {c["id"]: c for c in self.p.raw()}
        files = {t: dict(file=d["file"], sha=d["sha"], version=d["version"], dz=self.p.dz(t)) for t, d in self.p.trades.items()}
        last = json.loads(self.rounds[-1].read_text(encoding='utf-8')) if self.rounds else None
        same = last and last["files"] == files and last["checks"] == self.p.cfg["checks"] and last.get("rules") == RULES and last.get("engine", 6) == ENGINE
        if same:
            self.round = last
        else:
            self.round = self._new_round(files, last)
        self.problems = {x["id"]: x for x in self.round["problems"]}
        self.plan, self.apart = self._plan(), self._apart()
        self.owner = {c: x["id"] for x in self.round["problems"] for c in x["clashes"]}
        for c in self.raw.values():
            c["kind2"], c["floor"] = self.round["clashes"][c["id"]][4:6]
        self.before = json.loads(self.rounds[-2].read_text(encoding='utf-8')) if len(self.rounds) > 1 else None
        for x in self.problems.values():
            x["title"] = self.title(x)  # the words can improve without a new round
        self._options = {}
        self.series = defaultdict(list)
        for x in self.problems.values():
            if x.get("series"):
                self.series[x["series"]].append(x["id"])

    def _new_round(self, files, last):
        groups = self.sorter.group(self.raw.values())
        groups.sort(key=lambda g: (list(LISTS).index(g["list"]), -g["priority"], list(KINDS).index(g["kind"]),
                                   -len(g["clashes"]), g["clashes"][0]))
        old = {c: (x["id"], len(x["clashes"])) for x in last["problems"] for c in x["clashes"]} if last else {}
        used, n = set(), last["next"] if last else 1
        claims = []
        for i, g in enumerate(groups):  # the group that keeps most of an old problem keeps its ID
            for pid, k in Counter(old[c][0] for c in g["clashes"] if c in old).items():
                claims.append((-k, pid, i))
        for _, pid, i in sorted(claims):
            if pid not in used and "id" not in groups[i]:
                groups[i]["id"] = pid
                used.add(pid)
        for g in groups:
            if "id" not in g:
                g["id"] = f"U-{n:04d}"
                n += 1
        for g in groups:
            g["title"] = self.title(g)
        self._series(groups)
        num = last["n"] + 1 if last else 1
        r = dict(n=num, created=now(), files=files, checks=dict(self.p.cfg["checks"]), rules=RULES, engine=ENGINE, next=n, problems=groups,
                 clashes={c["id"]: [c["ta"], c["a"], c["tb"], c["b"], self._k[c["id"]], self._f[c["id"]], c["depth"], c["gap"]]
                          for c in self.raw.values()})
        path = self.p.dir / "rounds" / f"{num}.json"
        write_json(path, r)
        self.rounds.append(path)
        return r

    def _series(self, groups):
        """Places with the same parts and the same overlaps, for example identical wet rooms."""
        same = defaultdict(list)
        self._k, self._f = {}, {}
        for g in groups:
            for c in g["clashes"]:
                self._k[c] = self.sorter.kind(self.raw[c])
                self._f[c] = g["floor"]
            if g["kind"] in ("slab", "embedded"):
                sig = Counter()
                for c in g["clashes"]:
                    c = self.raw[c]
                    q = self.sorter.part[c["tb"]][c["b"]]
                    sig[(c["tb"], q["cls"], q["name"].split(":")[0], round(c["depth"], 2))] += 1
                same[(g["kind"], tuple(sorted(sig.items())))].append(g)
        for gs in same.values():
            if len(gs) > 1:
                for g in gs:
                    g["series"] = "S-" + min(x["id"] for x in gs)[2:]

    # words -----------------------------------------------------------------------
    def noun(self, trade, guid):
        q = self.sorter.part[trade][guid]
        n, s, c = q["name"].lower(), q["system"].lower(), q["cls"]
        if trade == "plumb":
            if "drain" in n and c not in LINEAR | FITTING or c == "IfcWasteTerminal":
                return "floor drain"
            if c not in LINEAR | FITTING:
                return {"IfcTank": "tank", "IfcPump": "pump"}.get(c, "plumbing fixture")
            return "drain" if is_drain(s) else "cold water pipe" if "cold" in s else "hot water pipe" if "hot" in s else "pipe"
        if trade == "mech":
            if c.startswith("IfcDuct"):
                return "duct"
            if c.startswith("IfcPipe") or c == "IfcValve":
                return "mechanical pipe"
            if c == "IfcSpaceHeater":
                return "radiator" if "radiator" in n else "heater"
            return "diffuser" if c == "IfcAirTerminal" or "diffuser" in n else "damper" if c == "IfcDamper" or "damper" in n else \
                "duct or pipe" if c in LINEAR | FITTING else "air unit"
        if trade == "sprinkle":
            return "sprinkler pipe" if c in LINEAR | FITTING else "sprinkler head"
        if trade == "elec":
            return ("light" if c == "IfcLightFixture" else "cable tray" if "tray" in n else "conduit" if "conduit" in n or c.startswith("IfcCableSegment") else
                    "cable tray" if c.startswith("IfcCableCarrier") else
                    "switch" if c == "IfcSwitchingDevice" else "socket" if c == "IfcOutlet" or "receptacle" in n or "outlet" in n else "electrical part")
        if trade == "fire":
            return "smoke detector" if "smoke" in n else "alarm device"
        return {"IfcBeam": "beam", "IfcColumn": "column", "IfcSlab": "slab", "IfcFooting": "footing", "IfcPile": "pile", "IfcCovering": "ceiling",
                "IfcDoor": "door", "IfcWindow": "window", "IfcRoof": "roof", "IfcRailing": "railing", "IfcStair": "stair", "IfcStairFlight": "stair",
                "IfcFurniture": "furniture", "IfcFurnishingElement": "furniture", "IfcPlate": "steel plate" if trade == "str" else "facade panel",
                "IfcMember": "beam" if trade == "str" else "facade frame"}.get(c, "wall" if "Wall" in c else "part")

    def nouns(self, g):
        side = {"a": Counter(), "b": Counter()}
        for c in g["clashes"]:
            c = self.raw[c]
            side["a"][self.noun(c["ta"], c["a"])] += 1
            side["b"][self.noun(c["tb"], c["b"])] += 1
        return side["a"].most_common(1)[0][0], side["b"].most_common(1)[0][0]

    def size(self, trade, guid):
        """Measured size of a pipe or duct in words, or an empty text."""
        s = self.sorter.runs[trade].size(guid) if trade in self.sorter.runs else None
        return "" if not s else f"{s[0]} mm" if s[0] - s[1] <= 2 else f"{s[0]} x {s[1]} mm"

    def named(self, g, side="b"):
        """The services of a problem in words, the largest first: 'Drain 102 mm, hot water pipe and cold water pipe'."""
        t, runs, big = "t" + side, defaultdict(set), {}
        for c in g["clashes"]:
            c = self.raw[c]
            n, s = self.noun(c[t], c[side]), self.sorter.runs[c[t]].size(c[side]) if c[t] in self.sorter.runs else None
            runs[n].add(self.sorter.run_of(c[t], c[side]))
            if s and s > big.get(n, ((0, 0), ""))[0]:
                big[n] = (s, self.size(c[t], c[side]))
        names = sorted(runs, key=lambda n: (-big.get(n, ((0, 0), ""))[0][0], -len(runs[n]), n))
        words = [n + ("s" if len(runs[n]) > 1 else "") for n in names]
        if names[0] in big:
            words[0] += (" up to " if len(runs[names[0]]) > 1 else " ") + big[names[0]][1]
        if len(words) > 3:
            words = [*words[:2], "other parts"]
        return ", ".join(words[:-1]) + " and " + words[-1] if len(words) > 1 else words[0]

    def title(self, g):
        a, _ = self.nouns(g)
        b = self.named(g)
        B = b[0].upper() + b[1:]
        k, na = g["kind"], len(g["a"])
        if k in ("slab", "slab_edge", "embedded"):
            return f"{B} {'at the edge of an opening in' if k == 'slab_edge' else 'cast into' if k == 'embedded' else 'through'} the {g['floor']} slab"
        if k in ("beam", "column", "footing"):
            return f"{B} through {plural(na, k) if na > 1 else 'a ' + k}"
        if k == "services":
            A = self.named(g, "a")
            return f"{A[0].upper()}{A[1:]} against {b}"
        return f"{B}: {KINDS[k][1].lower()}"

    # reading -----------------------------------------------------------------------
    def get(self, pid):
        if pid not in self.problems:
            raise KeyError(f"There is no problem {pid} in this round")
        return self.problems[pid]

    def clashes_of(self, pid):
        return [self.raw[c] for c in self.get(pid)["clashes"]]

    def status_map(self):
        undone = {e["target"] for e in self.log if e["action"] == "undo"}
        st = {}
        for e in self.log:
            if e["n"] not in undone and e["action"] in ("approve", "reject"):
                for pid in e["problems"]:
                    st[pid] = e
        return st

    def summary(self, pid, st=None):
        g = self.get(pid)
        e = (self.status_map() if st is None else st).get(pid)
        status, stale = "open", False
        if e:
            status = {"approve": "approved", "reject": "rejected"}[e["action"]]
            was = e["basis"].get(pid)
            stale = was is not None and changed(was, self.basis(pid))
        big = self.raw[g["clashes"][0]]
        return dict(id=pid, title=g["title"], kind=g["kind"], list=g["list"], floor=g["floor"], trades=g["trades"],
                    clashes=len(g["clashes"]), depth_mm=mm(g["depth"]), size_mm=[mm(big["hi"][i] - big["lo"][i]) for i in range(3)],
                    priority=g["priority"], level=LEVEL[g["priority"]], status=status, stale=stale, series=g.get("series"),
                    lo=g["lo"], hi=g["hi"], new=self.is_new(pid), zone=self.zone(big))

    # where is it? ------------------------------------------------------------------
    def _plan(self):
        """The plan box of the building, from the structure if there is one."""
        t = "str" if "str" in self.p.trades else next(iter(self.p.trades))
        at = np.array([[p["m"][3], p["m"][7]] for p in self.p.model(t).parts])
        return at.min(0), at.max(0)

    def zone(self, c):
        """Which part of the plan: the box of the building cut in three by three. North is plan north."""
        lo, hi = self.plan
        x, y = (((c["lo"][i] + c["hi"][i]) / 2 - lo[i]) / max(hi[i] - lo[i], 1e-6) for i in (0, 1))
        ns, ew = "north" if y > 2 / 3 else "south" if y < 1 / 3 else "", "east" if x > 2 / 3 else "west" if x < 1 / 3 else ""
        return "-".join(filter(None, (ns, ew))) or "centre"

    def where(self, pid):
        """Location in plain words. Heights are of the deepest overlap."""
        g, c = self.get(pid), self.clashes_of(pid)[0]
        z = dict(self.sorter.floors)[g["floor"]]
        lo, hi = c["lo"][2] - z, c["hi"][2] - z
        if lo >= 0:
            height = f"{lo:.2f} to {hi:.2f} m above {g['floor']}"
        elif hi <= 0:
            height = f"{-hi:.2f} to {-lo:.2f} m below {g['floor']}"
        else:
            height = f"from {-lo:.2f} m below to {hi:.2f} m above {g['floor']}"
        zone = self.zone(c)
        text = f"{g['floor']}, {'in the centre' if zone == 'centre' else zone + ' part'} of the plan, {height}."
        wide = [g["hi"][i] - g["lo"][i] for i in (0, 1)]
        if max(wide) > 10:
            text += f" That is the deepest place. The problem covers {wide[0]:.0f} x {wide[1]:.0f} m of the plan."
        return text

    def elements(self, pid):
        """What clashes: parts of the same sort on one line, with how far they go in."""
        out = {}
        for c in self.clashes_of(pid):
            for side, t, i in (("a", c["ta"], c["a"]), ("b", c["tb"], c["b"])):
                size = self.size(t, i)
                kind = "" if size else self.type_from_file(t, i)
                r = out.setdefault((side, t, self.noun(t, i), size, kind), dict(
                    side=side, trade=t, what=self.noun(t, i), size=size, type_from_file=kind, guids=set(), depth_mm=0, through=False))
                r["guids"].add(i)
                r["depth_mm"] = max(r["depth_mm"], mm(c["depth"]))
                r["through"] |= c["kind"] == "hard" and c["share"] >= 0.9
        return [{k: v for k, v in r.items() if k != "guids"} | dict(count=len(r["guids"])) for r in
                sorted(out.values(), key=lambda r: (r["side"], -r["depth_mm"]))]

    def type_from_file(self, trade, guid):
        """The middle of 'family:type:number', for example 533x210x92UB. It is text from the file."""
        q = self.sorter.part[trade][guid]
        n = q["name"].split(":")
        if q["cls"] in LINEAR | FITTING:  # there it names a way of drawing, not a size
            return ""
        return n[1].strip()[:60] if len(n) == 3 and n[1].strip().lower() not in ("standard", "plain") else ""

    def is_new(self, pid):
        return bool(self.before) and not any(c in self.before["clashes"] for c in self.get(pid)["clashes"])

    def basis(self, pid):
        """What a decision was based on: the depth of each clash and the box of its overlap, in mm. If this changes, the decision needs a new look."""
        return {c["id"]: [mm(x) for x in (c["depth"], *c["lo"], *c["hi"])] for c in self.clashes_of(pid)}

    def part(self, trade, guid):
        q = self.sorter.part[trade][guid]
        return dict(guid=guid, trade=trade, ifc_class=q["cls"], what=self.noun(trade, guid), floor=q["storey"],
                    name_from_file=q["name"][:120], system_from_file=q["system"][:80])

    def options(self, pid, change=None):
        change = clean(change or {})
        key = (pid, json.dumps(change, sort_keys=True))
        if key not in self._options:
            g = self.get(pid)
            if len(g["clashes"]) > 300:
                self._options[key] = []
            else:
                self._options[key] = self.prop.options(g, self.clashes_of(pid), change)
        return self._options[key]

    def detail(self, pid):
        g = self.get(pid)
        s = self.summary(pid)
        cs = self.clashes_of(pid)
        parts = {}
        for c in cs:
            for t, i in ((c["ta"], c["a"]), (c["tb"], c["b"])):
                if len(parts) < 60:
                    parts.setdefault(i, self.part(t, i))
        st = self.status_map()
        e, alike = st.get(pid), [x for x in self.series.get(g.get("series"), []) if x != pid]
        return s | dict(kind_title=KINDS[g["kind"]][1], rule=KINDS[g["kind"]][2], explain=self.explain(pid),
                        where=self.where(pid), elements=self.elements(pid),
                        check=next((x for x in self.explain(pid) if x.startswith("Check first")), None),
                        basis=[dict(text=t, source=SOURCES[k]["name"], url=SOURCES[k]["url"]) for t, k in g["basis"]],
                        raw=[dict(id=c["id"], a=c["a"], b=c["b"], ta=c["ta"], tb=c["tb"], depth_mm=mm(c["depth"]),
                                  gap_mm=None if c["gap"] is None else mm(c["gap"]), volume_cm3=round(c["volume"] * 1e6, 1),
                                  size_mm=[mm(c["hi"][i] - c["lo"][i]) for i in range(3)], lo=c["lo"], hi=c["hi"]) for c in cs[:200]],
                        parts=list(parts.values()), alike=[x for x in alike if x not in st],  # a person can decide these together with this one
                        alike_decided=sum(x in st for x in alike),  # and these keep their own decision
                        decision=e and {k: e[k] for k in ("n", "action", "time", "note")} | {"option": e.get("options", {}).get(pid)})

    def focus(self, pid, clash_id=None):
        g = self.get(pid)
        cs = [c for c in self.clashes_of(pid) if clash_id in (None, c["id"])]
        if not cs:
            raise KeyError(f"{clash_id} is not part of {pid}")
        first = cs[0]
        # A problem can run the length of a building. Look at the deepest place, with what is near it.
        mid = [(first["lo"][i] + first["hi"][i]) / 2 for i in range(3)]
        near = [c for c in cs if max(abs((c["lo"][i] + c["hi"][i]) / 2 - mid[i]) for i in range(3)) < 6][:60]
        o = np.array(self.p.origin())
        lo = np.min([c["lo"] for c in near], 0) - o
        hi = np.max([c["hi"] for c in near], 0) - o
        reach = max(1.2, 0.45 * float((hi - lo).max()))
        cube = mf.Manifold.cube(tuple(hi - lo + 2 * reach)).translate(tuple(lo - reach))
        wide = mf.Manifold.cube(tuple(hi - lo + 5 * reach)).translate(tuple(lo - 2.5 * reach))

        def flat(m):
            m = m.to_mesh()
            return dict(v=np.asarray(m.vert_properties)[:, :3].round(4).reshape(-1).tolist(), f=np.asarray(m.tri_verts).reshape(-1).tolist())

        def solid(t, guid):
            return self.prop.solids[t].solid(self.prop.at[t][guid])

        parts, overlaps = {}, []
        for c in near:
            a, b = solid(c["ta"], c["a"]), solid(c["tb"], c["b"])
            for side, t, guid, s in (("a", c["ta"], c["a"], a), ("b", c["tb"], c["b"], b)):
                if guid not in parts:
                    parts[guid] = dict(guid=guid, trade=t, side=side, what=self.noun(t, guid)) | flat(s ^ (cube if t in ("str", "arc") else wide))
            if c["kind"] == "hard":
                overlaps.append(dict(clash=c["id"], lo=(np.array(c["lo"]) - o).round(4).tolist(), hi=(np.array(c["hi"]) - o).round(4).tolist(),
                                     depth_mm=mm(c["depth"])) | flat(a ^ b))
        ghosts = {}
        for op in self.options(pid):
            for guid in op.get("parts", [])[:120]:
                if guid not in ghosts:
                    s = solid(op["trade"], guid)
                    if s is not None:
                        s = s.simplify(0.004) ^ wide
                        if not s.is_empty():
                            ghosts[guid] = flat(s)
        return dict(problem=pid, lo=lo.tolist(), hi=hi.tolist(), shown=len(near), total=len(cs), parts=list(parts.values()),
                    overlaps=overlaps, ghosts=ghosts)

    def explain(self, pid):
        """Plain words, made by code from measured values."""
        g, cs = self.get(pid), self.clashes_of(pid)
        big = cs[0]
        a, b = self.nouns(g)
        size = " x ".join(str(mm(big["hi"][i] - big["lo"][i])) for i in range(3))
        out = [KINDS[g["kind"]][2],
               f"{plural(len(cs), 'clash')} here, between {plural(len(g['a']), a)} and {plural(len(g['b']), 'service part')}."
               if g["kind"] != "services" else
               f"{plural(len(cs), 'clash')} here, between {plural(len(g['a']), a + ' part')} and {plural(len(g['b']), b + ' part')}.",
               f"The deepest overlap is {mm(big['depth'])} mm. Its size is {size} mm (east-west, north-south, height)."]
        if g["kind"] in ("beam", "column", "footing", "strwall", "strobj", "services"):
            if max(c["share"] for c in cs) >= 0.9:
                out.append("A service goes right through here, so the overlap is only as deep as the thinner part." if g["depth"] < 0.05 else "A service goes right through here.")
            elif g["depth"] < 0.025:
                out.append("The parts only touch at the edge.")
        if big.get("filled"):
            out.append("A shape here is not closed in its file. Unclash closed it, so the size of this overlap is approximate.")
        if g["kind"] in ("slab", "embedded"):
            n = len(self.sorter.openings.get(g["a"][0], []))
            out.append(f"This slab already has {plural(n, 'modelled opening')}. None of them is at these places." if n else
                       "This slab has no modelled openings.")
        if g["kind"] == "slab_edge":
            out.append("An opening is modelled here, but the part is outside its edge.")
        dz = self.height_gap(g["trades"])
        if dz and abs(g["depth"] * 1000 - dz) < 4 or dz and g["depth"] * 1000 < dz + 1:
            out.append(f"Check first: the files of these trades differ by {dz} mm in height. That alone can cause an overlap this size.")
        return out

    def heights(self):
        """{trade: metres above the reference file}. Storeys with the same name tell it best; the site height is the second choice."""
        ref = "str" if "str" in self.p.trades else next(iter(self.p.trades))
        level = {t: {lv["name"]: lv["z"] for lv in self.p.model(t).meta["levels"] if lv["name"]} for t in self.p.trades}
        out = {}
        for t in self.p.trades:
            off = [z - level[ref][n] for n, z in level[t].items() if n in level[ref]]
            mid = float(np.median(off)) if off else 0.0
            if off and sum(abs(x - mid) < 0.002 for x in off) > 0.6 * len(off):  # the whole file is shifted, not one odd storey
                out[t] = mid  # Model has already moved the storeys of a file that a person lined up
            else:
                d = [self.p.model(x).meta["site_z"] + self.p.dz(x) for x in (t, ref)]
                out[t] = d[0] - d[1] if abs(d[0] - d[1]) < 0.5 else 0.0  # more than that is another way to set up a file, not a mistake
        return ref, out

    def height_gap(self, trades=None):
        z = [v for t, v in self.heights()[1].items() if t in (trades or self.p.trades)]
        d = round((max(z) - min(z)) * 1000, 1)
        return d if d >= 1 else 0

    def file_check(self):
        ref, z = self.heights()
        return dict(reference=ref, off_mm={t: round(v * 1000, 1) for t, v in z.items() if abs(v) >= 0.001},
                    lined_up=any(self.p.dz(t) for t in self.p.trades), apart=self.apart)

    def _apart(self):
        """Trades that do not sit on the building at all: their file uses other coordinates, so no clash can be found."""
        box = {}
        for t in self.p.trades:
            at = np.array([[p["m"][3], p["m"][7], p["m"][11]] for p in self.p.model(t).parts])
            box[t] = np.percentile(at, 2, 0), np.percentile(at, 98, 0)
        ref = "str" if "str" in box else "arc" if "arc" in box else next(iter(box))
        gap = lambda t: float(np.max([box[t][0] - box[ref][1], box[ref][0] - box[t][1]]))
        return {t: round(gap(t)) for t in box if gap(t) > 10}

    def counts(self):
        st = self.status_map()
        out = {}
        for l, name in LISTS.items():
            xs = [x for x in self.problems.values() if x["list"] == l]
            folds = {x.get("series") or x["id"] for x in xs}
            out[l] = dict(name=name, raw=sum(len(x["clashes"]) for x in xs), problems=len(xs), rows=len(folds),
                          open=len(self.undecided(xs, st)))
        return out

    def undecided(self, problems, st=None):
        """No decision yet, or the model changed there after the decision."""
        st = self.status_map() if st is None else st
        return [x["id"] for x in problems if x["id"] not in st or self.summary(x["id"], st)["stale"]]

    # comparing rounds ------------------------------------------------------------------
    def compare(self):
        if not self.before:
            return dict(ready=False, text="There is only one round. Load a new version of a file to compare.")
        old, new = self.before["clashes"], self.round["clashes"]
        part = {t: self.sorter.part[t] for t in self.p.trades}
        gone = [c for c in old if c not in new]
        removed = [c for c in gone if old[c][1] not in part[old[c][0]] or old[c][3] not in part[old[c][2]]]
        owner = {c: x["id"] for x in self.before["problems"] for c in x["clashes"]}
        titles = {x["id"]: x for x in self.before["problems"]}
        fixed = sorted({owner[c] for c in gone} - set(self.problems))
        added = [p for p in self.problems if self.is_new(p)]
        fix = lambda ids, src: [i for i in ids if src[i]["list"] == "fix"]
        files = [dict(trade=t, was=self.before["files"].get(t, {}), now=f) for t, f in self.round["files"].items()
                 if self.before["files"].get(t) != f]
        r = dict(ready=True, from_round=self.before["n"], to_round=self.round["n"],
                 same_checks=self.before["checks"] == self.round["checks"] and all(
                     self.before.get(k) == self.round.get(k) for k in ("rules", "engine")),
                 files=[dict(trade=f["trade"], file=f["now"]["file"], version=f["now"]["version"]) for f in files],
                 raw=dict(fixed=len(gone), part_removed=len(removed), new=len(set(new) - set(old)), open=len(set(new) & set(old))),
                 fixed=[dict(id=i, title=titles[i]["title"], floor=titles[i]["floor"]) for i in fix(fixed, titles)],
                 new=fix(added, self.problems), open=len(fix([p for p in self.problems if p not in added], self.problems)))
        r["text"] = (f"Round {r['from_round']} to round {r['to_round']}, structure and services: {plural(len(r['fixed']), 'problem')} fixed, "
                     f"{len(r['new'])} new, {r['open']} still open. Clashes on all lists: {r['raw']['fixed']} gone, "
                     f"{r['raw']['new']} new, {r['raw']['open']} the same.")
        if r["raw"]["part_removed"]:
            r["text"] += f" {r['raw']['part_removed']} went because a part is no longer in the file. Check that this was planned."
        if not r["same_checks"]:
            r["text"] += " The check settings or the rules also changed, so some differences come from that."
        return r

    # deciding: a person only. commands.py enforces it -----------------------------------------
    def _append(self, e):
        with self.lock:
            e = dict(n=len(self.log) + 1, time=now(), round=self.round["n"]) | e
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(e) + "\n")
            self.log.append(e)
            return e

    def decide(self, action, pids, option=0, change=None, note=""):
        opts, basis, change = {}, {}, clean(change or {})
        for pid in pids:
            basis[pid] = self.basis(pid)
            if action == "approve":
                o = self.options(pid, change)
                if not o:
                    raise ValueError(f"{pid} has no proposal to approve")
                opts[pid] = o[min(option, len(o) - 1)]
        return self._append(dict(actor="person", action=action, problems=pids, options=opts, basis=basis,
                                 change=change, note=note[:1000]))

    def undo(self, n=None):
        undone = {e["target"] for e in self.log if e["action"] == "undo"}
        live = [e for e in self.log if e["action"] in ("approve", "reject") and e["n"] not in undone]
        if n is not None:
            live = [e for e in live if e["n"] == n]
        if not live:
            raise ValueError("There is nothing to undo")
        return self._append(dict(actor="person", action="undo", target=live[-1]["n"], problems=live[-1]["problems"]))

    # display files -------------------------------------------------------------------------
    def packs(self):
        out = []
        for t, d in self.p.trades.items():
            folder = self.p.model_dir(t) / f"view-{pack.VERSION}-{mm(self.p.dz(t) * 1000)}"
            out.append(pack.build(self.p, t, self.sorter.floor, folder) | dict(key=f"{d['sha'][:12]}-{mm(self.p.dz(t) * 1000)}", folder=str(folder)))
        return out


RULES = 5  # raise when the sorting rules change
