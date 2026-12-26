"""How serious is a problem? Published rules, each with its source. No AI.

Severity 1 to 4 as Ashghal (Qatar Public Works Authority) defines it. The size limits come
from the New Zealand BIM Handbook. Where a rule is our own reading, it says so.
"""
SOURCES = {
    "ashghal": dict(name="Ashghal BIM Standards S0301, section 2.2 (Qatar, 2022)", kind="authority",
                    url="https://www.ashghal.gov.qa/en/Services/GIS%20and%20CAD%20Manuals/ASHGHAL%20BIM%20STANDARD/S0301_Clash%20Detection%20Matrix%20Template%20Guide_V1.pdf"),
    "nz": dict(name="New Zealand BIM Handbook, Appendix B, section 5 (2023)", kind="authority",
               url="https://bim-in-nz.squarespace.com/s/BIM-Handbook_APPENDIX_Bv4-kpes.pdf"),
    "huang": dict(name="Applied Sciences 9(24) 5324: rules from two BIM coordinators (2019)", kind="research", url="https://www.mdpi.com/2076-3417/9/24/5324"),
    "yu": dict(name="Yu et al., JCDE 13(4): 14 professionals on sleeves (2026)", kind="research", url="https://doi.org/10.1093/jcde/qwag032"),
    "p355": dict(name="SCI P355, Table 2.1: openings in beam webs (UK)", kind="design guide", url="https://www.steelconstruction.info/images/e/e7/SCI_P355.pdf"),
    "order": dict(name="Common trade practice, for example H2X (not a standard)", kind="practice", url="https://www.h2xengineering.com/blogs/mep-coordination/"),
    "own": dict(name="Unclash's own rule", kind="ours", url=""),
}
BIG_OPENING = 250   # mm, side of a rectangular opening (yu)


def severity(kind, size, graze, gravity, fixture):
    """(level 1 to 4 or 0, [(reason, source key)]). `size` is the width of the service in mm, or None."""
    if kind in ("beam", "column", "footing", "strwall"):
        if graze:
            return 3, [("The service only touches the structure.", "own")]
        why = [("A service through a beam or column is an error to fix, not an accepted crossing.", "huang")]
        if size is not None and size >= 100:
            return 1, why + [("The Level 1 example is a structural beam against a main duct.", "ashghal"),
                             (f"The service is {size} mm wide. From 100 mm it counts as a large service.", "nz")]
        return 2, why + [(f"The service is {size} mm wide, under the 100 mm limit for a large service." if size is not None else
                          "The part is a fitting or fixture, not a main route.", "nz")]
    if kind == "strobj":
        return (3 if graze else 2), [("The service hits a part of the structure that is not a beam, column, slab or wall. A person must look at it.", "own")]
    if kind == "services":
        if size is None:
            return 3, [("The parts have no clear pipe or duct size, so it is set in the middle.", "own")]
        level = 4 if size < 50 else 3 if size < 100 else 2
        why = [(f"The smaller service is {size} mm wide. The limits are 50 mm and 100 mm.", "nz")]
        if graze and level < 4:
            return 4, why + [("The parts only touch.", "own")]
        if gravity and level > 2:
            return level - 1, why + [("A drain needs its fall, so it has fewer ways to move. One level higher.", "order")]
        return level, why
    if kind in ("slab", "slab_edge"):
        why = [("Pipes through a slab are normally planned crossings, but each one needs an opening.", "huang")]
        if size is not None and size + 100 > BIG_OPENING:
            return 2, why + [(f"The opening is wider than {BIG_OPENING} mm, so the slab may need extra steel.", "yu")]
        return 3, why
    if kind == "embedded":
        if fixture:
            return 3, [("A floor fixture sits in the slab. It needs a recess, not a sleeve.", "own")]
        return 2, [("A service that stops inside the slab cannot get a normal sleeve.", "yu")]
    if kind == "facade":
        return 2, [("Hits on doors and windows are high priority.", "nz"), ("The Level 2 example is a door against other parts.", "ashghal")]
    if kind in ("ceiling", "arcobj"):
        return 3, [("Less critical. Resolve it before the final design issue.", "ashghal")]
    if kind == "wall":
        if size is not None and size + 100 > BIG_OPENING:
            return 3, [(f"The opening is wider than {BIG_OPENING} mm, so the wall may need a frame or lintel.", "yu")]
        return 4, [("A pipe through a partition with no modelled hole is a low priority.", "nz")]
    return 0, []
