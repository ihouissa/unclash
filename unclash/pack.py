"""Display files for the browser: one binary per trade and floor.

Layout: uint32 header length, JSON header, then raw arrays, each on a 4-byte boundary.
Repeated parts share a shape. Heavy shapes are lightened by at most 4 mm for display only;
the clash maths always uses the full shape.
"""
import gzip
import json
import struct

import numpy as np

from . import clash

VERSION = 5
LIGHTEN = 0.004


def light(v, f):
    if len(f) < 300:
        return v, f
    s = clash._one(v - v.mean(0), f)
    if s is None:
        return v, f
    m = s.simplify(LIGHTEN).to_mesh()
    t = np.asarray(m.tri_verts)
    if len(t) == 0 or len(t) > 0.85 * len(f):
        return v, f
    return np.asarray(m.vert_properties)[:, :3] + v.mean(0), t


def build(project, trade, floor_of, folder):
    """Write <floor index>.bin for each floor. Returns the manifest."""
    model, origin = project.model(trade), np.array(project.origin())
    folder.mkdir(parents=True, exist_ok=True)
    done = folder / "manifest.json"
    if done.exists():
        return json.loads(done.read_text(encoding='utf-8'))
    floors, shape_light = {}, {}
    for i, p in enumerate(model.parts):
        if p["cls"] == "IfcOpeningElement":
            continue
        m = np.array(p["m"]).reshape(4, 4)
        v = model.shape(p["shape"])[0] @ m[:3, :3].T + m[:3, 3]
        floors.setdefault(floor_of(v[:, 2].min()), []).append((i, v.min(0) - origin, v.max(0) - origin))
    out = dict(trade=trade, floors=[])
    for floor, rows in floors.items():
        shapes, parts, mats, V, F, vo, fo = {}, [], [], [], [], [0], [0]
        for i, _, _ in rows:
            p = model.parts[i]
            s = p["shape"]
            if s not in shapes:
                if s not in shape_light:
                    shape_light[s] = light(*model.shape(s))
                v, f = shape_light[s]
                shapes[s] = len(shapes)
                V.append(v)
                F.append(f)
                vo.append(vo[-1] + len(v))
                fo.append(fo[-1] + len(f) * 3)
            m = np.array(p["m"], dtype=np.float64).reshape(4, 4)
            m[:3, 3] -= origin
            parts.append(shapes[s])
            mats.append(m[:3].reshape(-1))
        lo = np.min([r[1] for r in rows], 0)
        hi = np.max([r[2] for r in rows], 0)
        arrays = dict(vo=np.array(vo, "u4"), fo=np.array(fo, "u4"), shape=np.array(parts, "u4"),
                      mat=np.array(mats, "f4").reshape(-1), v=np.concatenate(V).astype("f4").reshape(-1),
                      f=np.concatenate(F).astype("u4").reshape(-1))
        head = dict(trade=trade, floor=floor, guids=[model.parts[r[0]]["guid"] for r in rows], arrays={})
        at = 0
        for k, a in arrays.items():
            head["arrays"][k] = [a.dtype.str, at, len(a)]
            at += a.nbytes
        h = json.dumps(head).encode()
        h += b" " * (-len(h) % 4)
        name = f"{len(out['floors'])}.bin"
        body = struct.pack("<I", len(h)) + h + b"".join(a.tobytes() for a in arrays.values())
        (folder / name).write_bytes(gzip.compress(body, 5))
        size = (folder / name).stat().st_size
        out["floors"].append(dict(floor=floor, file=name, parts=len(rows), bytes=size,
                                  drawn=int(sum(fo[s + 1] - fo[s] for s in parts) // 3),
                                  lo=lo.round(3).tolist(), hi=hi.round(3).tolist()))
    done.write_text(json.dumps(out), encoding='utf-8')
    return out
