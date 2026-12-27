"""Approved problems as BCF 2.1. One topic for each problem, with a viewpoint and a picture if there is one."""
import io
import zipfile
from uuid import NAMESPACE_URL, uuid5
from xml.etree import ElementTree as ET

import numpy as np

AUTHOR = "Unclash"


def approved(ws, changed=False):
    """Approved problems, ready for the other trades. With `changed`, the ones where the model changed after the approval:
    their proposal can be wrong now, so nothing sends them until a person has looked again."""
    st = ws.status_map()
    return [(pid, e) for pid, e in sorted(st.items()) if e["action"] == "approve" and pid in ws.problems and ws.summary(pid, st)["stale"] == changed]


def text(parent, tag, value):
    e = ET.SubElement(parent, tag)
    e.text = "".join(c for c in str(value) if c.isprintable() or c in "\n\t")
    return e


def xml(root):
    return ET.tostring(root, "utf-8", xml_declaration=True)


def camera(lo, hi):
    """Looks down at the place from the south-west, about 50 degrees wide."""
    lo, hi = np.array(lo), np.array(hi)
    c, r = (lo + hi) / 2, max(1.5, float(np.linalg.norm(hi - lo)))
    d = np.array([0.55, 0.65, -0.52])
    d /= np.linalg.norm(d)
    right = np.cross(d, (0, 0, 1))
    right /= np.linalg.norm(right)
    return c - d * r * 1.7, d, np.cross(right, d)


def export(ws, snapshots=None):
    snapshots = snapshots or {}
    out = io.BytesIO()
    project = ws.p.model(next(iter(ws.p.trades))).meta["project_guid"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        v = ET.Element("Version", VersionId="2.1")
        text(v, "DetailedVersion", "2.1")
        z.writestr("bcf.version", xml(v))
        for pid, e in approved(ws):
            d, o = ws.detail(pid), e["options"][pid]
            # The topic follows the problem, so a later export updates the same topic.
            topic, view = uuid5(NAMESPACE_URL, f"unclash/{project}/{pid}"), uuid5(NAMESPACE_URL, f"unclash/{project}/{pid}/view")
            m = ET.Element("Markup")
            head = ET.SubElement(m, "Header")
            for t in d["trades"]:
                meta = ws.p.model(t).meta
                f = ET.SubElement(head, "File", IfcProject=meta["project_guid"], isExternal="true")
                text(f, "Filename", ws.p.trades[t]["file"])
            tp = ET.SubElement(m, "Topic", Guid=str(topic), TopicType="Clash", TopicStatus="Open")
            text(tp, "Title", f"{pid} {d['title']} ({d['floor']})")
            text(tp, "Priority", d["level"])
            text(tp, "Labels", d["kind_title"])
            text(tp, "CreationDate", e["time"])
            text(tp, "CreationAuthor", AUTHOR)
            text(tp, "AssignedTo", o["who"][0])
            lines = [*d["explain"], f"Where: {d['where']}", "", f"Approved proposal: {o['title']}. {o['text']}", f"Who acts: {', '.join(o['who'])}.",
                     *(f"Opening {i + 1}: {b['size_mm'][0]} x {b['size_mm'][1]} mm, centre x {(b['box'][0][0] + b['box'][1][0]) / 2:.3f}, "
                       f"y {(b['box'][0][1] + b['box'][1][1]) / 2:.3f}, z {(b['box'][0][2] + b['box'][1][2]) / 2:.3f} m." for i, b in enumerate(o["items"])),
                     f"Not known: {'; '.join(o['unknown'])}.", "This is coordination advice, not engineering approval."]
            text(tp, "Description", "\n".join(lines))
            if e["note"]:
                c = ET.SubElement(m, "Comment", Guid=str(uuid5(topic, "note")))
                text(c, "Date", e["time"])
                text(c, "Author", "Reviewer")
                text(c, "Comment", e["note"])
                ET.SubElement(c, "Viewpoint", Guid=str(view))
            vp = ET.SubElement(m, "Viewpoints", Guid=str(view))
            text(vp, "Viewpoint", "viewpoint.bcfv")
            png = snapshots.get(pid)
            if png:
                text(vp, "Snapshot", "snapshot.png")
                z.writestr(f"{topic}/snapshot.png", png)
            z.writestr(f"{topic}/markup.bcf", xml(m))
            z.writestr(f"{topic}/viewpoint.bcfv", viewpoint(ws, pid, d, view))
    return out.getvalue()


def viewpoint(ws, pid, d, view):
    g = ws.get(pid)
    r = ET.Element("VisualizationInfo", Guid=str(view))
    comp = ET.SubElement(r, "Components")
    sel = ET.SubElement(comp, "Selection")
    for guid in [*g["a"], *g["b"]]:
        ET.SubElement(sel, "Component", IfcGuid=guid)
    ET.SubElement(comp, "Visibility", DefaultVisibility="true")
    pos, direction, up = camera(d["lo"], d["hi"])
    cam = ET.SubElement(r, "PerspectiveCamera")
    for name, vec in (("CameraViewPoint", pos), ("CameraDirection", direction), ("CameraUpVector", up)):
        n = ET.SubElement(cam, name)
        for ax, val in zip("XYZ", vec):
            text(n, ax, f"{val:.6f}")
    text(cam, "FieldOfView", 50)
    return xml(r)
