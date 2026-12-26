"""IFC to a small cache, once per file version.

Each trade becomes one .npz (unique shapes, stored once) and one .json (parts that
point at a shape and carry a 4x4 placement). Repeated parts share a shape.
"""
import hashlib
import json
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ue
import numpy as np

from . import config
from .intake import GENERIC, SKIP, NotUsable, complete, trade_of

VERSION = 3


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def settings():
    s = ifcopenshell.geom.settings()
    s.set("weld-vertices", True)
    return s


def _storey(e):
    c = ue.get_container(e)
    while c is not None and not c.is_a("IfcBuildingStorey"):
        c = ue.get_aggregate(c)
    return c


def _systems(f):
    out = {}
    for rel in f.by_type("IfcRelAssignsToGroup"):
        g = rel.RelatingGroup
        if g and g.is_a("IfcSystem"):
            for o in rel.RelatedObjects:
                out.setdefault(o.GlobalId, g.Name or "")
    return out


def _connections(f):
    """Pairs of parts joined through ports. Used to walk a pipe run."""
    owner = {}
    for rel in f.by_type("IfcRelConnectsPortToElement"):
        owner[rel.RelatingPort.id()] = rel.RelatedElement.GlobalId
    for rel in f.by_type("IfcRelNests"):
        for o in rel.RelatedObjects:
            if o.is_a("IfcPort"):
                owner[o.id()] = rel.RelatingObject.GlobalId
    pairs = set()
    for rel in f.by_type("IfcRelConnectsPorts"):
        a, b = owner.get(rel.RelatingPort.id()), owner.get(rel.RelatedPort.id())
        if a and b and a != b:
            pairs.add((min(a, b), max(a, b)))
    return sorted(pairs)


def ifc_class(e):
    """The class that says most. Older files (IFC2x3) write IfcFlowSegment and keep 'duct' or 'pipe' in the type."""
    c = e.is_a()
    if c in GENERIC:
        t = ue.get_type(e)
        if t and t.is_a() not in GENERIC and t.is_a().endswith("Type") and not t.is_a().startswith(("IfcDistribution", "IfcElement")):
            return t.is_a()[:-4]
    for end in ("StandardCase", "ElementedCase"):
        if c.endswith(end) and not c.startswith("IfcWall"):
            return c[:-len(end)]
    return c


def splitter(f, systems, voids):
    """A function that gives the trade of each part in a file with several trades."""
    building = sum(len(f.by_type(c)) for c in ("IfcWall", "IfcSlab", "IfcBeam", "IfcColumn", "IfcDoor", "IfcWindow"))
    loose = "mech" if len(f.by_type("IfcDistributionElement")) > building else "arc"

    def which(e):
        e = voids.get(e.GlobalId) or e  # an opening goes with its wall or slab
        t = ue.get_type(e)
        return trade_of(ifc_class(e), " ".join(filter(None, (systems.get(e.GlobalId), e.Name, e.ObjectType, t and t.Name))), loose)
    return which


def _voids(f):
    return {r.RelatedOpeningElement.GlobalId: r.RelatingBuildingElement for r in f.by_type("IfcRelVoidsElement")
            if r.RelatedOpeningElement and r.RelatingBuildingElement}


def open_ifc(path):
    try:
        f = ifcopenshell.open(str(path)) if complete(path) else None  # the reader takes half a file without a word
        if isinstance(f, ifcopenshell.file) and f.by_type("IfcProject"):
            return f
    except Exception:
        traceback.print_exc()
    raise NotUsable(f"{Path(path).name} could not be read. It is damaged, or it is not a complete IFC file.")


def split_counts(path):
    """How many parts each trade has in one file."""
    f = open_ifc(path)
    which = splitter(f, _systems(f), _voids(f))
    return dict(Counter(which(e) for e in f.by_type("IfcElement") if e.Representation and e.is_a() not in SKIP and e.is_a() != "IfcOpeningElement"))


def convert(sources, trade, out_dir, digest=None, split=False, threads=4, log=print, say=None):
    """`sources` is one path or several. With `split`, only the parts of this trade are taken from them."""
    sources = [Path(p) for p in ([sources] if isinstance(sources, (str, Path)) else sources)]
    digest, out_dir = digest or file_hash(sources[0]), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / f"{trade}.json"
    if meta_path.exists():
        old = json.loads(meta_path.read_text(encoding='utf-8'))
        if old["sha256"] == digest and old["version"] == VERSION:
            return old
    t0 = time.time()
    verts, faces, parts, levels, connections, no_shape, metas = [], [], [], [], [], [], []
    for n, path in enumerate(sources):
        f = open_ifc(path)
        systems, voids = _systems(f), _voids(f)
        which = splitter(f, systems, voids) if split else lambda e: trade
        els = [e for e in f.by_type("IfcElement") if e.Representation and e.is_a() not in SKIP and which(e) == trade]
        shapes, before = {}, len(parts)
        it = ifcopenshell.geom.iterator(settings(), f, threads, include=els) if els else None
        if it and it.initialize():
            while True:
                s = it.get()
                g = s.geometry
                m = np.array(s.transformation.matrix, dtype=np.float64).reshape(4, 4).T
                if g.id not in shapes:
                    v = np.array(g.verts, dtype=np.float64).reshape(-1, 3)
                    t = np.array(g.faces, dtype=np.uint32).reshape(-1, 3)
                    if len(t):
                        # Some files hold map coordinates in the shape itself. Move them to the placement, where they do no harm.
                        far = np.round(v.mean(0)) if np.abs(v.mean(0)).max() > 1000 else np.zeros(3)
                        shapes[g.id] = len(verts), far
                        verts.append(v - far)
                        faces.append(t)
                if g.id in shapes:
                    idx, far = shapes[g.id]
                    if far.any():
                        m[:3, 3] += m[:3, :3] @ far
                    e = f.by_id(s.id)
                    st = _storey(e)
                    host = voids.get(e.GlobalId)
                    parts.append(dict(
                        guid=e.GlobalId, cls=ifc_class(e), name=e.Name or "", type=e.ObjectType or "",
                        storey=(st.Name or "") if st else "", system=systems.get(e.GlobalId, ""),
                        host=host.GlobalId if host else "", shape=idx, m=m.reshape(-1).tolist()))
                if say:
                    say((n + it.progress() / 100) / len(sources))
                if not it.next():
                    break
        done = {p["guid"] for p in parts[before:]}
        no_shape += [e.GlobalId for e in els if e.GlobalId not in done]
        have = {lv["name"] for lv in levels}
        levels += [dict(guid=s.GlobalId, name=s.Name or "", z=_z(s)) for s in f.by_type("IfcBuildingStorey") if (s.Name or "") not in have]
        connections += _connections(f)
        metas.append(dict(schema=f.schema, project_guid=f.by_type("IfcProject")[0].GlobalId, site_z=_site_z(f)))
    if not verts:
        raise NotUsable(f"{sources[0].name} has no 3D shapes" + (f" for {config.TRADES[trade]['name'].lower()}" if split else "") + ".")
    levels.sort(key=lambda s: s["z"])
    vo = np.cumsum([0] + [len(v) for v in verts])
    fo = np.cumsum([0] + [len(x) for x in faces])
    np.savez(out_dir / f"{trade}.npz", v=np.concatenate(verts), f=np.concatenate(faces), vo=vo, fo=fo)
    meta = dict(version=VERSION, trade=trade, file=sources[0].name, sha256=digest, **metas[0], levels=levels,
                connections=sorted(set(map(tuple, connections))), parts=parts, no_shape=no_shape, seconds=round(time.time() - t0, 1))
    part = meta_path.with_suffix(".part")  # another process waits for this file: it must appear whole
    part.write_text(json.dumps(meta), encoding='utf-8')
    part.replace(meta_path)
    tri = sum(len(faces[p["shape"]]) for p in parts)
    log(f"{trade}: {len(parts)} parts, {len(verts)} shapes, {fo[-1]:,} stored triangles for {tri:,} drawn, "
        f"{len(no_shape)} without shape, {meta['seconds']} s")
    return meta


def _z(product):
    if not product.ObjectPlacement:
        return 0.0
    from ifcopenshell.util.placement import get_local_placement
    from ifcopenshell.util.unit import calculate_unit_scale
    return float(get_local_placement(product.ObjectPlacement)[2, 3]) * calculate_unit_scale(product.file)


def _site_z(f):
    s = f.by_type("IfcSite")
    return _z(s[0]) if s and s[0].ObjectPlacement else 0.0


class Model:
    """A converted trade in memory, in metres, in the coordinates of the file."""

    def __init__(self, folder, trade, dz=0.0):
        self.trade = trade
        self.meta = json.loads((Path(folder) / f"{trade}.json").read_text(encoding='utf-8'))
        z = np.load(Path(folder) / f"{trade}.npz")
        self.v, self.f, self.vo, self.fo = z["v"], z["f"], z["vo"], z["fo"]
        self.parts = self.meta["parts"]
        if dz:  # a person chose to line this file up with the others
            for p in self.parts:
                p["m"][11] += dz
            for lv in self.meta["levels"]:
                lv["z"] += dz
        self.by_guid = {p["guid"]: i for i, p in enumerate(self.parts)}

    def shape(self, i):
        return self.v[self.vo[i]:self.vo[i + 1]], self.f[self.fo[i]:self.fo[i + 1]]

    def mesh(self, guid):
        p = self.parts[self.by_guid[guid]]
        v, f = self.shape(p["shape"])
        m = np.array(p["m"]).reshape(4, 4)
        return v @ m[:3, :3].T + m[:3, 3], f


if __name__ == "__main__":
    for t in sys.argv[1:] or config.TRADES:
        convert(config.MODELS / config.TRADES[t]["file"], t, config.WORK / "models")
