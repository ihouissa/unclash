"""Paths and the project description. One place, so a second project is a data change."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("UNCLASH_DATA", ROOT / "data"))
MODELS = DATA / "west-riverside-hospital"
INCOMING = DATA / "incoming"  # files that a person dropped in the page and has not used yet
WORK = DATA / "work"          # converted models, results and decisions (never in git)

# order = paint order and list order
TRADES = {
    "str": dict(name="Structure", file="str_ifc4.ifc", code="ST"),
    "arc": dict(name="Architecture", file="arc_ifc4.ifc", code="AR"),
    "mech": dict(name="Mechanical", file="mech_ifc4.ifc", code="ME"),
    "plumb": dict(name="Plumbing", file="plumb_ifc4.ifc", code="PL"),
    "sprinkle": dict(name="Sprinklers", file="sprinkle_ifc4.ifc", code="SP"),
    "elec": dict(name="Electrical", file="elec_ifc4.ifc", code="EL"),
    "fire": dict(name="Fire alarm", file="fire_ifc4.ifc", code="FA"),
}

PROJECT = dict(
    name="Sample Hospital, Doha",
    fictional=True,
    notice="Fictional project. No such hospital exists.",
    credit="Model: West Riverside Hospital by Wawan Solihin, OpenIFC Model Repository, "
           "University of Auckland. CC BY 3.0. Shown under a fictional name.",
    source="https://openifcmodel.cs.auckland.ac.nz/",
)
# The example is downloaded only when a person asks for it.
EXAMPLE = dict(url="https://huggingface.co/datasets/ifc-bench/ifc-bench/resolve/2cf7ed638dda9e2e5ab8ffbf235d66c938ad6bc1/projects/west_riverside_hospital/", mb=224, sha={
    "str_ifc4.ifc": "7eed88eb21dafdc5a5950d9b1ee18df3fd00fcd376a14fd1bae80658e371975e",
    "arc_ifc4.ifc": "230afa4d72a59c9ce18cdd9a7bc7c5c3e409a46078de6e14b19741b4cf92cf09",
    "mech_ifc4.ifc": "04a29bc312fe0b026634ad86390e8b72c1d1c1765255351f787503d3d8ce1c13",
    "plumb_ifc4.ifc": "bb53f0eb8f7295e91e0fb6ec6b79a30022a2e0e248714aab6bb1a8930c4793dd",
    "sprinkle_ifc4.ifc": "0e30c25a77ebcd75b2fc3a6cb87dc3891bd476f60a269e36eb5e0149bcc06ea7",
    "elec_ifc4.ifc": "8e404c4e4c9085338383a89ae57a3a31ebe96ee406214392a1bf69a6775dcecc",
    "fire_ifc4.ifc": "f04e6fb62ad10cd78177d1d390758e912e3ad65881a184cca8ea1da07c59ae23",
})
