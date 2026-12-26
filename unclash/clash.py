"""Find and measure clashes. Code only, no AI.

1. Boxes: keep pairs whose bounding boxes come closer than the clearance.
2. Exact: intersect the two closed solids (Manifold). The overlap is itself a solid,
   so its volume, size and position are measured, not guessed.
3. Many files hold shapes with faces that point both ways, or with holes. Those are repaired
   first. If a hole had to be closed, the clash says so, because its size is then approximate.
4. A part that still is not a closed solid cannot be intersected. Those pairs are counted
   and listed as "unmeasured", never dropped in silence.
"""
import hashlib
import time

import manifold3d as mf
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import breadth_first_order, connected_components

from .runs import axis

SKIP = {"IfcOpeningElement"}
MIN_VOLUME = 1e-9  # m3; below this two faces only touch


def clash_id(a, b):
    """Same two parts, same ID, in every version of the models."""
    return "C-" + hashlib.sha1("|".join(sorted((a, b))).encode()).hexdigest()[:10]


class Solids:
    """Lazy world-space solids for one trade. Origin shifted to keep float32 exact to microns."""

    def __init__(self, model, origin, skip=SKIP):
        self.model, self.origin = model, np.asarray(origin, float)
        self.idx = [i for i, p in enumerate(model.parts) if p["cls"] not in skip]
        boxes = {}
        lo, hi = [], []
        for i in self.idx:
            p = model.parts[i]
            s = p["shape"]
            m = np.array(p["m"]).reshape(4, 4)
            if s not in boxes:
                boxes[s] = model.shape(s)[0]
            w = boxes[s] @ m[:3, :3].T + m[:3, 3] - self.origin
            lo.append(w.min(0))
            hi.append(w.max(0))
        self.lo, self.hi = np.array(lo).reshape(-1, 3), np.array(hi).reshape(-1, 3)
        self.cache, self.axes, self.repaired = {}, {}, {}
        self.open, self.filled = set(), set()

    def part(self, k):
        return self.model.parts[self.idx[k]]

    def axis(self, k):
        """Direction and smallest cross size of a part."""
        if k not in self.axes:
            _, d, _, side = axis(self.model.mesh(self.part(k)["guid"])[0])
            self.axes[k] = (d, side[0])
        return self.axes[k]

    def solid(self, k):
        if k not in self.cache:
            p = self.part(k)
            v, f = self.model.mesh(p["guid"])
            s = _one(v - self.origin, f)
            if s is None:  # repair the shape once, then place it
                if p["shape"] not in self.repaired:
                    self.repaired[p["shape"]] = repair(*self.model.shape(p["shape"]))
                s, filled = self.repaired[p["shape"]]
                if s is None:
                    self.open.add(p["guid"])
                else:
                    m = np.array(p["m"]).reshape(4, 4)[:3].copy()
                    m[:, 3] -= self.origin
                    s = s.transform(m)
                    if filled:
                        self.filled.add(p["guid"])
            self.cache[k] = s
        return self.cache[k]


def repair(v, f):
    """(closed solid or None, True if holes were filled). Each separate body is repaired alone, then they are joined."""
    w, g = weld(v, f, 6)
    whole = [_one(*trim(w, x)) for x in touching(w, g)] if len(g) else [None]
    if all(b is not None for b in whole):
        return mf.Manifold.batch_boolean(whole, mf.OpType.Add), False
    v, f = weld(v, f, 5)
    f = f[np.unique(np.sort(f, 1), axis=0, return_index=True)[1]]  # the same face twice says nothing new
    if len(f) == 0:
        return None, False
    bodies, filled = [], False
    for g in turned(f):
        w, g = trim(v, g)
        b = _one(w, g)
        if b is None:
            w, g, n = fill(w, g)
            b = _one(w, g) if n else None
            filled |= b is not None
        if b is not None:
            bodies.append(b)
        elif np.sort(w.max(0) - w.min(0))[1] > 0.05:  # a tiny loose sheet does not matter, a large one does
            return outside(v, f)
    return (mf.Manifold.batch_boolean(bodies, mf.OpType.Add), filled) if bodies else outside(v, f)


SMALL = 1.0  # metres


def outside(v, f):
    """Last try, for small bodies such as fittings and valves only: the tight outer shape of each body."""
    bodies = [v[np.unique(g)] for g in touching(v, f)]
    if max((b.max(0) - b.min(0)).max() for b in bodies) > SMALL:
        return None, False
    bodies = [mf.Manifold.hull_points(b.astype("f4")) for b in bodies if len(b) > 3]
    bodies = [b for b in bodies if not b.is_empty() and b.volume() > 1e-9]
    return (mf.Manifold.batch_boolean(bodies, mf.OpType.Add), True) if bodies else (None, False)


def weld(v, f, places):
    """Join points at the same place and drop faces without area."""
    _, first, inv = np.unique(np.round(v, places), axis=0, return_index=True, return_inverse=True)
    v, f = v[first], inv.reshape(-1)[f]
    return v, f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]


def trim(v, g):
    used, g = np.unique(g, return_inverse=True)
    return v[used], g.reshape(-1, 3)


def touching(v, f):
    """Groups of faces that share a point."""
    n = len(v)
    g = coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(n, n))
    label = connected_components(g, directed=False)[1][f[:, 0]]
    by = np.argsort(label, kind="stable")
    return [f[x] for x in np.split(by, np.flatnonzero(np.diff(label[by])) + 1)]


def turned(f):
    """Split faces into bodies that join over edges with exactly two faces, and turn all faces of a body the same way."""
    n = len(f)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    face = np.tile(np.arange(n), 3)
    ahead = e[:, 0] < e[:, 1]
    _, inv, count = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    order = np.argsort(inv, kind="stable")
    order = order[count[inv[order]] == 2].reshape(-1, 2)
    a, b = face[order[:, 0]], face[order[:, 1]]
    against = ahead[order[:, 0]] == ahead[order[:, 1]]  # two good neighbours walk their shared edge in opposite directions
    g = coo_matrix((np.ones(len(a) * 2), (np.r_[a, b], np.r_[b, a])), shape=(n, n)).tocsr()
    clash_of = dict(zip(zip(np.r_[a, b].tolist(), np.r_[b, a].tolist()), np.r_[against, against].tolist()))
    count, label = connected_components(g, directed=False)
    flip = np.zeros(n, bool)
    out = []
    by = np.argsort(label, kind="stable")
    for faces in np.split(by, np.flatnonzero(np.diff(label[by])) + 1):
        walk, parent = breadth_first_order(g, faces[0], directed=False)
        for x in walk[1:]:
            flip[x] = flip[parent[x]] ^ clash_of[(int(parent[x]), int(x))]
        h = f[faces].copy()
        h[flip[faces]] = h[flip[faces]][:, ::-1]
        out.append(h)
    return out


def fill(v, f):
    """Close holes: each loop of open edges gets a fan of faces from its middle. Returns the number of holes, 0 if it cannot."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]).tolist()
    have = set(map(tuple, e))
    after = {}
    for a, b in e:
        if (b, a) not in have:
            if b in after:
                return v, f, 0  # two loops touch here, so the hole is not clear
            after[b] = a
    points, faces, holes = [v], [f], 0
    while after:
        start_, at = next(iter(after.items()))
        loop = [start_]
        while at != start_:
            loop.append(at)
            del after[loop[-2]]
            if at not in after:
                return v, f, 0
            at = after[at]
        del after[loop[-1]]
        if len(loop) < 3:
            return v, f, 0
        mid = len(v) + holes
        points.append(v[loop].mean(0)[None])
        faces.append(np.array([[loop[i], loop[(i + 1) % len(loop)], mid] for i in range(len(loop))]))
        holes += 1
    return np.concatenate(points), np.concatenate(faces), holes


def _one(v, f):
    for faces in (f, f[:, ::-1]):  # some exporters write the faces inside out
        try:
            m = mf.Mesh(vert_properties=v.astype("f4"), tri_verts=np.ascontiguousarray(faces.astype("u4")))
            m.merge()
            s = mf.Manifold(m)
        except mf.ManifoldError:
            return None
        if s.status() != mf.Error.NoError or s.is_empty():
            return None
        if s.volume() > 0:
            return s
    return None


def width(points, normals):
    """Smallest thickness of a point cloud over the given directions."""
    if len(normals) == 0:
        return 0.0
    n = np.unique(np.round(normals, 3), axis=0)
    d = points @ n.T
    return float((d.max(0) - d.min(0)).min())


def measure(x):
    """Size of an overlap solid: depth = its smallest thickness."""
    m = x.to_mesh()
    v = np.asarray(m.vert_properties)[:, :3].astype(float)
    t = np.asarray(m.tri_verts)
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    ln = np.linalg.norm(n, axis=1)
    n = n[ln > 1e-12] / ln[ln > 1e-12][:, None]
    bb = x.bounding_box()
    lo, hi = np.array(bb[:3]), np.array(bb[3:])
    return dict(volume=float(x.volume()), depth=width(v, n), lo=lo, hi=hi, points=v)


ANGLES = np.linspace(0, np.pi, 12, endpoint=False)


def share(points, part_axis):
    """How much of a service is hit: the width of the overlap seen along the service, as a part of
    its own width. A pipe through a thin steel web gives 1. A pipe that only touches gives almost 0."""
    d, width_ = part_axis
    if width_ < 1e-6:
        return 1.0
    u = np.cross(d, (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0))
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    q = points @ np.stack([u, w], 1) @ np.stack([np.cos(ANGLES), np.sin(ANGLES)])
    return min(1.0, float((q.max(0) - q.min(0)).min()) / width_)


def pairs(a, b, gap):
    for i in range(len(a.idx)):
        hit = np.flatnonzero(((b.lo < a.hi[i] + gap) & (b.hi > a.lo[i] - gap)).all(1))
        for j in hit:
            yield i, int(j)


HOSTS = {"str", "arc"}


def run(a, b, tolerance=0.01, clearance=0.0):
    """Clashes between two trades. Returns (results, stats)."""
    t0 = time.time()
    out, tested, small, unmeasured = [], 0, 0, []
    for i, j in pairs(a, b, clearance):
        tested += 1
        sa, sb = a.solid(i), b.solid(j)
        pa, pb = a.part(i), b.part(j)
        if sa is None or sb is None:
            unmeasured.append([pa["guid"], pb["guid"]])
            continue
        x = sa ^ sb
        base = dict(id=clash_id(pa["guid"], pb["guid"]), a=pa["guid"], b=pb["guid"],
                    ta=a.model.trade, tb=b.model.trade)
        if pa["guid"] in a.filled or pb["guid"] in b.filled:
            base["filled"] = True
        if x.volume() > MIN_VOLUME:
            r = measure(x)
            if r["depth"] < tolerance:
                small += 1
                continue
            lo, hi = r["lo"] + a.origin, r["hi"] + a.origin
            hit = max([share(r["points"], s.axis(k)) for s, k in ((a, i), (b, j)) if s.model.trade not in HOSTS], default=1.0)
            out.append(base | dict(kind="hard", share=round(hit, 3), depth=round(r["depth"], 5), gap=None, volume=r["volume"],
                                   lo=lo.round(4).tolist(), hi=hi.round(4).tolist()))
        elif clearance > 0:
            g = sa.min_gap(sb, clearance)
            if g < clearance:
                lo = np.maximum(a.lo[i], b.lo[j])
                hi = np.minimum(a.hi[i], b.hi[j])
                lo, hi = np.minimum(lo, hi) + a.origin, np.maximum(lo, hi) + a.origin
                out.append(base | dict(kind="clearance", share=0.0, depth=0.0, gap=round(float(g), 5), volume=0.0,
                                       lo=lo.round(4).tolist(), hi=hi.round(4).tolist()))
    return out, dict(tested=tested, below_tolerance=small, unmeasured=unmeasured,
                     seconds=round(time.time() - t0, 2))
