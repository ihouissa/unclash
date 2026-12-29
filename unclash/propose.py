"""Propose an opening or a move, and test it against the model. Code only.

A proposal is advice. It never changes a trade's model. Every number in it is measured here.
"""
import math

import manifold3d as mf
import numpy as np

from . import clash, rules
from .runs import FITTING, LINEAR
from .sort import KINDS, SERVICES

AROUND = 0.05       # free space round a service in an opening, m
CLEAR = 0.025       # gap left after a move, m
JOIN = 0.30         # penetrations closer than this share one opening, m
MAX_MOVE = 1.0
EASE = {"fire": 0, "elec": 1, "plumb": 2, "sprinkle": 3, "mech": 4}  # which trade usually moves first
LIMITS = {"distance_mm": ("a distance", 1, 3000), "margin_mm": ("a free space", 0, 1000)}  # what a person or an AI may set, mm
SIDE = {"up": (0, 0, 1), "down": (0, 0, -1)}


def up_to(x, step):
    return math.ceil(round(x / step, 6)) * step


def mm(x):
    return int(round(x * 1000))


def number(value, words, lo, hi):
    """A size in mm that somebody typed. An empty or impossible value is refused with a reason; it never counts as 0."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = math.nan
    if not lo <= v <= hi:
        raise ValueError(f"Give {words} from {lo} to {hi} mm")
    return v


def clean(change):
    """The values that somebody set. A value that makes no sense is refused with a reason; it is never dropped or used as it is."""
    out = {"direction": str(change["direction"])} if change.get("direction") else {}
    for k, limits in LIMITS.items():
        if k in change:
            out[k] = int(round(number(change[k], *limits)))
    return out


class Proposer:
    def __init__(self, project, sorter):
        self.p, self.s = project, sorter
        o = project.origin()
        self.solids = {t: clash.Solids(project.model(t), o) for t in project.trades}
        self.at = {t: {s.part(k)["guid"]: k for k in range(len(s.idx))} for t, s in self.solids.items()}
        self.o = np.array(o)

    def options(self, prob, clashes, change=None):
        """Ranked options. `change` holds values a person set: margin_mm, direction, distance_mm."""
        change = change or {}
        k = prob["kind"]
        if k in ("slab", "slab_edge", "embedded"):
            return [self.openings(prob, clashes, change)]
        if k == "strwall":
            return [self.openings(prob, clashes, change)] + self.moves(prob, clashes, change)
        if k == "wall":
            return [self.openings(prob, clashes, change)]
        if KINDS[k][0] == "aside":
            return []
        out = self.moves(prob, clashes, change)
        if k == "beam":
            w = self.web(prob, clashes)
            if w:
                out.append(w)
        return out

    # openings ------------------------------------------------------------------
    def openings(self, prob, clashes, change):
        margin = change.get("margin_mm", mm(AROUND)) / 1000
        up = 2
        if prob["kind"] in ("wall", "strwall"):
            t = clashes[0]["ta"]
            n = self.s.wall_normal(clashes[0]["a"], t)
            up = int(np.abs(n).argmax()) if n is not None and max(abs(n)) > 0.99 else None
        flat = [i for i in range(3) if i != up]
        groups = []
        for c in clashes:
            lo, hi = np.array(c["lo"]), np.array(c["hi"])
            g = dict(lo=lo, hi=hi, ids=[c["id"]], host=c["a"], th=c["ta"], cut=self.s.cut_opening(c))
            merged = True
            while merged:
                merged = False
                for h in groups:
                    d = [max(0, g["lo"][i] - h["hi"][i], h["lo"][i] - g["hi"][i]) for i in flat]
                    if h["host"] == g["host"] and math.hypot(*d) <= JOIN:
                        groups = [x for x in groups if x is not h]
                        g = dict(g, lo=np.minimum(g["lo"], h["lo"]), hi=np.maximum(g["hi"], h["hi"]),
                                 ids=g["ids"] + h["ids"], cut=g["cut"] or h["cut"])
                        merged = True
                        break
            groups.append(g)
        items, over = [], []
        for g in groups:
            lo, hi = g["lo"].copy(), g["hi"].copy()
            if g["cut"]:
                e = next(o for o in self.s.openings[g["host"]] if o[0] == g["cut"])
                if np.prod((e[2] - e[1])[flat]) > 1.0:
                    g["cut"] = None  # a stair or shaft: cut a notch at its edge, do not rebuild it
                    g["notch"] = True
            if g["cut"]:
                lo[flat], hi[flat] = np.minimum(lo, e[1])[flat], np.maximum(hi, e[2])[flat]
            for i in flat:
                mid, size = (lo[i] + hi[i]) / 2, up_to(hi[i] - lo[i] + 2 * margin, 0.025)
                lo[i], hi[i] = mid - size / 2, mid + size / 2
            if up is not None:
                v = self.p.model(g["th"]).mesh(g["host"])[0]
                lo[up], hi[up] = v[:, up].min(), v[:, up].max()
            size = [mm(hi[i] - lo[i]) for i in flat]
            items.append(dict(box=[lo.round(4).tolist(), hi.round(4).tolist()], size_mm=size, clashes=g["ids"],
                              enlarge=g["cut"], notch=g.get("notch", False)))
            if prob["kind"] in ("slab", "slab_edge", "embedded"):
                over += self.under(lo, hi)
        over = sorted(set(over))
        n = len(items)
        pipes = len(prob["b"])
        big = max(items, key=lambda i: i["size_mm"][0] * i["size_mm"][1])["size_mm"]
        enlarge = sum(bool(i["enlarge"]) for i in items)
        recess = prob["kind"] == "embedded"
        noun = "recess" if recess else "notch" if all(i["notch"] for i in items) else "opening"
        title = (f"Enlarge {enlarge} existing opening{'s' * (enlarge > 1)}" if enlarge == n else
                 f"Plan {n} {noun}{('es' if noun in ('recess', 'notch') else 's') * (n > 1)}")
        text = f"{title} for {pipes} part{'s' * (pipes > 1)}, with {mm(margin)} mm free on each side. Largest: {big[0]} x {big[1]} mm."
        why, sure = [], "high"
        if over:
            sure = "medium"
            text += f" {len(over)} steel beam{'s' * (len(over) > 1)} below overlap{'s' * (len(over) == 1)} the {noun}s in plan."
            why.append("A beam sits under a proposed opening, so the service or the opening must shift.")
        else:
            why.append("No beam in the structure model sits under these places." if up == 2 else "Measured from the wall and the parts that cross it.")
        if not recess and max(big) > rules.BIG_OPENING:
            why.append(f"An opening wider than {rules.BIG_OPENING} mm may need extra steel round it.")
        if recess:
            sure = "low"
            why.append("The part does not go right through, so a recess, a core or a small move could each be right.")
        return dict(action="opening", title=title, text=text, items=items, beams=over, sure=sure, why=why,
                    margin_mm=mm(margin), who=["Structural engineer" if prob["kind"] != "wall" else "Architect"] +
                    [self.p.trades[t]["name"] for t in prob["trades"] if t in SERVICES],
                    unknown=["Slab reinforcement and design loads", "Fire stopping and insulation thickness"])

    def under(self, lo, hi):
        """Beams whose top meets the underside of the slab here."""
        if "str" not in self.solids:
            return []
        s = self.solids["str"]
        l, h = lo - self.o, hi - self.o
        near = (s.lo[:, 0] < h[0]) & (s.hi[:, 0] > l[0]) & (s.lo[:, 1] < h[1]) & (s.hi[:, 1] > l[1]) & \
               (s.hi[:, 2] > l[2] - 0.1) & (s.hi[:, 2] < h[2])
        out = []
        for k in np.flatnonzero(near):
            if s.part(k)["cls"] != "IfcBeam" or s.solid(k) is None:
                continue
            cube = mf.Manifold.cube((h[0] - l[0], h[1] - l[1], h[2] - l[2] + 0.3)).translate((l[0], l[1], l[2] - 0.3))
            if (cube ^ s.solid(k)).volume() > clash.MIN_VOLUME:
                out.append(s.part(k)["guid"])
        return out

    def web(self, prob, clashes):
        """Keep the service and ask for a hole in the beam web, if the size and height fit SCI P355, Table 2.1."""
        rows = []
        for c in clashes:
            part, d = self.s.part[c["tb"]][c["b"]], self.s.runs[c["tb"]].direction(c["b"])
            if part["cls"] not in LINEAR or d is None or abs(d[2]) > 0.2:
                return None
            v = self.p.model("str").mesh(c["a"])[0]
            deep, top = v[:, 2].max() - v[:, 2].min(), v[:, 2].max()
            side = self.s.runs[c["tb"]].axis[c["b"]][3]
            round_ = side[1] < 1.1 * side[0]
            pv = self.p.model(c["tb"]).mesh(c["b"])[0]
            high = min(side[1], float(pv[:, 2].max() - pv[:, 2].min())) + 2 * AROUND
            above = top - (c["hi"][2] + c["lo"][2]) / 2 - high / 2
            below = deep - above - high
            edge = 0.05 if round_ else 0.1 * deep  # flange + 30 mm is not known exactly, so 50 mm
            low, most = (0.5, 3) if round_ else (1, 2)
            if high > (0.8 if round_ else 0.7) * deep or min(above, below) < edge or not low <= below / above <= most:
                return None
            rows.append((mm(high), mm(deep), mm(above), mm(below)))
        h, d, a, b = max(rows)
        return dict(action="web", title="Ask for a hole in the beam web", items=[], sure="low",
                    text=f"A hole {h} mm high in a beam {d} mm deep leaves {a} mm above and {b} mm below. "
                         f"That is inside the usual size limits for holes in steel beams.",
                    why=["The limits are from SCI P355, Table 2.1. They do not replace the engineer's check."],
                    who=["Structural engineer"],
                    unknown=["Shear in the beam at this point", "Distance to supports, loads and other holes", "Whether the steel is already made"])

    # moves -----------------------------------------------------------------------
    def moves(self, prob, clashes, change):
        serv = [t for t in prob["trades"] if t in SERVICES]
        if len(serv) == 2:  # drains stay, then the larger service stays, then the usual trade order (rules.py: order, nz)
            size = {t: max((self.s.service_width(t, c["a"] if c["ta"] == t else c["b"]) or 0 for c in clashes), default=0) for t in serv}
            serv.sort(key=lambda t: (self.gravity(t, clashes), size[t], EASE[t]))
        out = []
        for t in serv[:2]:
            out += self.move(prob, clashes, t, change)
            if any(o["new"] == 0 for o in out):
                break
        out.sort(key=lambda o: (o["left"], o["new"], o["distance_mm"]))
        return out[:3]

    def gravity(self, trade, clashes):
        return any(
            self.s.gravity(trade, g)
            for c in clashes for g in (c["a"], c["b"]) if g in self.s.part[trade])

    def move(self, prob, clashes, trade, change):
        s, run = self.solids[trade], self.s.runs[trade]
        others = {c["id"] for c in clashes if trade not in (c["ta"], c["tb"])}  # clashes of another service with the same part stay
        clashes = [c for c in clashes if c["id"] not in others]
        hits = [(c["b"], c["ta"], c["a"]) if c["tb"] == trade else (c["a"], c["tb"], c["b"]) for c in clashes]
        parts = sorted({g for h, _, _ in hits for g in run.parts(h)})
        d = next((run.direction(h) for h, _, _ in hits if run.direction(h) is not None), None)
        ways = dict(SIDE)
        if d is not None and abs(d[2]) > 0.7:
            ways = {"east": (1, 0, 0), "west": (-1, 0, 0), "north": (0, 1, 0), "south": (0, -1, 0)}
        elif d is not None:
            side = np.cross(d, (0, 0, 1))
            side /= np.linalg.norm(side)
            ways |= {compass(side): tuple(side), compass(-side): tuple(-side)}
        if any(s.part(self.at[trade][h])["cls"] not in LINEAR | FITTING for h, _, _ in hits):
            ways = dict(SIDE)
        if change.get("direction"):
            if change["direction"] not in ways:
                raise ValueError(f"This part can move: {', '.join(ways)}")
            ways = {change["direction"]: ways[change["direction"]]}
        out = []
        moving = set(parts)
        for name, u in ways.items():
            u = np.array(u, float)
            need = 0.0
            for h, ot, og in hits:
                v = self.p.model(trade).mesh(h)[0] @ u
                w = self.p.model(ot).mesh(og)[0] @ u
                need = max(need, w.max() - v.min())
            dist = up_to(need + CLEAR, 0.01)
            if change.get("distance_mm"):
                dist = change["distance_mm"] / 1000
            elif dist > MAX_MOVE:
                continue
            left, new = self.check(trade, parts, moving, u * dist, {(h, og) for h, _, og in hits})
            left += sorted(others)
            out.append(self.move_card(prob, trade, parts, name, u * dist, dist, left, new, clashes))
        return out

    def check(self, trade, parts, moving, vec, old):
        """Repeat the clash test with the parts moved: what is still hit, and what is newly hit?"""
        s, tol = self.solids[trade], self.p.cfg["checks"]["tolerance"]
        left, new = [], []
        for g in parts:
            k = self.at[trade][g]
            if s.solid(k) is None:
                continue
            lo, hi, moved = s.lo[k] + vec, s.hi[k] + vec, s.solid(k).translate(tuple(vec))
            for t, o in self.solids.items():
                if t == trade:
                    continue
                for j in np.flatnonzero(((o.lo < hi) & (o.hi > lo)).all(1)):
                    other = o.part(j)
                    if o.solid(j) is None:
                        continue
                    x = moved ^ o.solid(j)
                    if x.volume() <= clash.MIN_VOLUME or clash.measure(x)["depth"] < tol:
                        continue
                    if (g, other["guid"]) in old:
                        left.append(other["guid"])
                        continue
                    was = s.solid(k) ^ o.solid(j)
                    if was.volume() > clash.MIN_VOLUME:
                        continue  # it was already there before the move
                    m = clash.measure(x)
                    first, second = ((trade, g), (t, other["guid"]))
                    order = list(self.p.trades)
                    if order.index(t) < order.index(trade):
                        first, second = second, first
                    c = dict(ta=first[0], a=first[1], tb=second[0], b=second[1],
                             lo=(m["lo"] + self.o).tolist(), hi=(m["hi"] + self.o).tolist())
                    if KINDS[self.s.kind(c)][0] in ("fix", "arch"):
                        new.append(other["guid"])
        return sorted(set(left)), sorted(set(new))

    def move_card(self, prob, trade, parts, way, vec, dist, left, new, clashes):
        name = self.p.trades[trade]["name"]
        n = len(parts)
        title = f"Move {name.lower()} {mm(dist)} mm {way}"
        text = f"Move {n} part{'s' * (n > 1)} {mm(dist)} mm {way}. "
        why, unknown = [], ["Site and access limits", "Pipe insulation and hangers"]
        if left:
            text += f"{len(left)} of the clashes stay. "
        text += ("The test finds no new service, structure or fixture clash." if not new else
                 f"The test finds {len(new)} new clash{'es' * (len(new) > 1)}.")
        gravity = self.gravity(trade, clashes)
        if new or left:
            sure = "low"
            why.append("The move does not give a clean result in this model.")
        elif gravity or dist > 0.15:
            sure = "medium"
            why.append("The new place is free in this model." + (" But the move is long." if dist > 0.15 else ""))
        else:
            sure = "high"
            why.append("The new place is free in this model, and the move is short.")
        if gravity:
            why.append("This is a drain. A move can change its fall.")
            unknown.insert(0, "The fall that this drain needs")
        unknown.insert(0, "The bends or pipe lengths needed where the moved part joins the rest")
        return dict(action="move", title=title, text=text, trade=trade, parts=parts, direction=way,
                    vector=np.round(vec, 4).tolist(), distance_mm=mm(dist), left=len(left), new=len(new),
                    new_parts=new[:50], items=[], sure=sure, why=why, who=[name], unknown=unknown)


def compass(v):
    names = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]
    return names[int(round(math.atan2(v[1], v[0]) / (math.pi / 4))) % 8]
