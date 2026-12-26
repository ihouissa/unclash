"""Straight runs: pipes or ducts joined end to end on one line, seen as one thing."""
import numpy as np

LINEAR = {"IfcPipeSegment", "IfcDuctSegment", "IfcCableCarrierSegment", "IfcCableSegment", "IfcFlowSegment"}
FITTING = {"IfcPipeFitting", "IfcDuctFitting", "IfcCableCarrierFitting", "IfcValve", "IfcCableFitting", "IfcFlowFitting"}


class Union:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[max(a, b)] = min(a, b)


def axis(v):
    """Centre, unit direction, length and the two cross sizes of a long part."""
    c = v.mean(0)
    _, _, vt = np.linalg.svd(v - c, full_matrices=False)
    d = (v - c) @ vt.T
    lo, hi = d.min(0), d.max(0)
    size = hi - lo
    k = int(size.argmax())
    side = sorted(float(size[i]) for i in range(3) if i != k)
    return c + ((lo + hi) / 2) @ vt, vt[k], float(size[k]), side


class Runs:
    def __init__(self, model):
        self.model = model
        self.axis, self.sizes = {}, {}
        near = {}
        for a, b in model.meta["connections"]:
            near.setdefault(a, []).append(b)
            near.setdefault(b, []).append(a)
        self.near = near
        cls = {p["guid"]: p["cls"] for p in model.parts}
        for p in model.parts:
            if p["cls"] in LINEAR:
                self.axis[p["guid"]] = axis(model.mesh(p["guid"])[0])
        u = Union()
        for g, c in cls.items():
            if c in LINEAR:
                for n in near.get(g, []):
                    if cls.get(n) in LINEAR and self.collinear(g, n):
                        u.join(g, n)
            elif c in FITTING:
                seg = [n for n in near.get(g, []) if n in self.axis]
                through = [(a, b) for i, a in enumerate(seg) for b in seg[i + 1:] if self.collinear(a, b)]
                for a, b in through:
                    u.join(a, b)
                if through:
                    u.join(g, through[0][0])
                elif seg:  # an elbow or reducer goes with its largest pipe
                    u.join(g, max(seg, key=lambda s: self.axis[s][3][1]))
        self.u = u
        self.members = {}
        for g in cls:
            if g in u.p:
                self.members.setdefault(u.find(g), []).append(g)

    def collinear(self, a, b):
        ca, da, _, _ = self.axis[a]
        cb, db, _, _ = self.axis[b]
        if abs(da @ db) < 0.998:
            return False
        w = cb - ca
        return np.linalg.norm(w - (w @ da) * da) < 0.05

    def run(self, guid):
        return self.u.find(guid)

    def parts(self, guid):
        return self.members.get(self.run(guid), [guid])

    def direction(self, guid):
        """Direction of the run this part belongs to, or None for a loose fitting or fixture."""
        if guid in self.axis:
            return self.axis[guid][1]
        s = [g for g in self.parts(guid) if g in self.axis]
        return self.axis[max(s, key=lambda g: self.axis[g][2])][1] if s else None

    # size to show to a person ---------------------------------------------------
    def size(self, guid):
        """(wide, high) in mm of a pipe or duct, equal for a round one. None if the shape does not make it clear."""
        if guid not in self.sizes:
            self.sizes[guid] = self._size(guid)
        return self.sizes[guid]

    def _size(self, guid):
        if guid not in self.axis:  # a fitting has the size of the largest pipe that joins it
            near = [n for n in self.near.get(guid, []) if n in self.axis]
            return max(filter(None, map(self.size, near)), default=None)
        _, own, length, side = self.axis[guid]
        v = self.model.mesh(guid)[0]
        v = v - (v.max(0) + v.min(0)) / 2
        if length >= 1.5 * side[1]:
            return section(v, own)
        # A short piece can be wider than it is long, so its longest side is not its direction.
        for d in np.linalg.svd(v, full_matrices=False)[2]:
            s = section(v, d)
            if s and s[0] == s[1] and is_round(v, d):
                return s
        long = [g for g in self.parts(guid) if g in self.axis and self.axis[g][2] >= 1.5 * self.axis[g][3][1]]
        return section(v, self.axis[max(long, key=lambda g: self.axis[g][2])][1]) if long else None


def flat(v, d):
    """The points as seen along direction d."""
    x = np.cross(d, (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0))
    x /= np.linalg.norm(x)
    p = v @ np.stack([x, np.cross(d, x)], 1)
    return p - (p.max(0) + p.min(0)) / 2


def is_round(v, d):
    r = np.linalg.norm(flat(v, d), axis=1)
    return len(np.unique(flat(v, d).round(4), axis=0)) > 8 and r.min() > 0.97 * r.max()


def section(v, d):
    p = flat(v, d)
    if is_round(v, d):
        s = [2 * np.linalg.norm(p, axis=1).max()] * 2
    else:  # the smallest box round the points: one of its sides lies on a line between two of them
        q = np.unique(p.round(4), axis=0)
        q = q[np.argsort(np.arctan2(q[:, 1], q[:, 0]))]
        boxes = []
        for e in np.roll(q, -1, 0) - q:
            n = np.linalg.norm(e)
            if n > 1e-3:
                e = e / n
                r = p @ np.array([[e[0], -e[1]], [e[1], e[0]]])
                boxes.append(sorted(r.max(0) - r.min(0), reverse=True))
        if not boxes:
            return None
        s = min(boxes, key=lambda b: b[0] * b[1])
    return tuple(int(round(float(x) * 1000)) for x in s)
