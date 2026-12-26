"""What is in an IFC file? A quick look at the text, and a guess of the trade. No AI."""
import mmap
import re
from collections import Counter
from pathlib import Path

GENERIC = {"IfcFlowSegment", "IfcFlowFitting", "IfcFlowTerminal", "IfcFlowController", "IfcFlowMovingDevice", "IfcFlowStorageDevice",
           "IfcFlowTreatmentDevice", "IfcEnergyConversionDevice", "IfcDistributionFlowElement", "IfcDistributionElement"}
SKIP = {"IfcReinforcingBar", "IfcReinforcingMesh", "IfcTendon", "IfcTendonAnchor", "IfcFastener", "IfcMechanicalFastener", "IfcGrid",
        "IfcVirtualElement", "IfcAnnotation"}  # too small or not a real object: they would only add noise

# part of the class name: trade. The first match wins.
CLASS_TRADE = [
    ("FireSuppression", "sprinkle"), ("Alarm", "fire"), ("Sensor", "fire"),
    ("Duct", "mech"), ("AirTerminal", "mech"), ("AirToAir", "mech"), ("Fan", "mech"), ("Damper", "mech"), ("Coil", "mech"), ("Unitary", "mech"),
    ("Chiller", "mech"), ("Boiler", "mech"), ("CoolingTower", "mech"), ("CooledBeam", "mech"), ("Condenser", "mech"), ("Evaporat", "mech"),
    ("Compressor", "mech"), ("HeatExchanger", "mech"), ("Humidifier", "mech"), ("SpaceHeater", "mech"), ("TubeBundle", "mech"), ("Burner", "mech"),
    ("CableCarrier", "elec"), ("CableSegment", "elec"), ("CableFitting", "elec"), ("LightFixture", "elec"), ("Lamp", "elec"), ("Outlet", "elec"),
    ("Switching", "elec"), ("Electric", "elec"), ("JunctionBox", "elec"), ("Transformer", "elec"), ("ProtectiveDevice", "elec"),
    ("AudioVisual", "elec"), ("Communications", "elec"), ("MotorConnection", "elec"), ("SolarDevice", "elec"), ("Controller", "elec"),
    ("Pipe", "plumb"), ("Sanitary", "plumb"), ("Waste", "plumb"), ("StackTerminal", "plumb"), ("Interceptor", "plumb"), ("Tank", "plumb"),
    ("Pump", "plumb"), ("Valve", "plumb"), ("FlowMeter", "plumb"),
    ("Beam", "str"), ("Column", "str"), ("Footing", "str"), ("Pile", "str"), ("Slab", "str"),
]
SYSTEM_TRADE = [  # words in a system, type or part name that say more than "pipe" does
    (r"sprinkler|fire protection|fire suppression|\bfp\b|wet pipe|dry pipe", "sprinkle"),
    (r"hydronic|chilled|heating|cooling|condens|refriger|hvac|\bh_|\bk_|supply air|return air|exhaust|\b(?:sa|ra|exh|hw[sr]|cw[sr]|chw[sr]?)\b|heizung|kaelte|kälte", "mech"),
    (r"conduit|cable|tray", "elec"),
    (r"sanitary|domestic|waste|soil|drain|sewer|rain|storm|\bs_|water", "plumb"),
]
FILE_NAME = [  # a word in the file name: trade. Checked from the top.
    (r"fire ?alarm|detection|\bfa\b", "fire"), (r"sprink|fire ?prot|fire ?fight|\bfp\b|\bff\b", "sprinkle"),
    (r"\bmep\b|\bmepf\b|\bservices\b|\btga\b|building services", "split"),
    (r"struct|\bstr\b|\bst\b|tragwerk|concrete|steel", "str"), (r"archi|\barc\b|\bar\b|\barch\b", "arc"),
    (r"plumb|sanitary|sanit|drain|\bpl\b|\bph\b|\bphe\b|water", "plumb"),
    (r"elec|lighting|\bel\b|\belv\b", "elec"), (r"mech|hvac|vent|duct|heating|cooling|\bme\b|\bac\b", "mech"),
]
PRODUCT = re.compile(rb"=\s*IFC(BEAM|COLUMN|FOOTING|PILE|SLAB|WALL|WALLSTANDARDCASE|DOOR|WINDOW|COVERING|CURTAINWALL|FURNITURE|FURNISHINGELEMENT|RAILING|STAIR|"
                     rb"STAIRFLIGHT|ROOF|PLATE|MEMBER|BUILDINGELEMENTPROXY|FLOW[A-Z]+|ENERGYCONVERSIONDEVICE|DISTRIBUTION[A-Z]*ELEMENT|DUCT[A-Z]+|PIPE[A-Z]+|"
                     rb"CABLE[A-Z]+|AIRTERMINAL[A-Z]*|FAN|DAMPER|COIL|UNITARYEQUIPMENT|CHILLER|BOILER|SPACEHEATER|SANITARYTERMINAL|WASTETERMINAL|VALVE|PUMP|TANK|"
                     rb"FIRESUPPRESSIONTERMINAL|LIGHTFIXTURE|OUTLET|SWITCHINGDEVICE|ELECTRIC[A-Z]+|JUNCTIONBOX|ALARM|SENSOR)\s*\(", re.I)
CAMEL = {w.upper(): w for w in ("DuctSegment", "DuctFitting", "PipeSegment", "PipeFitting", "AirTerminal", "FireSuppressionTerminal", "SanitaryTerminal", "LightFixture",
                                "CableCarrierSegment", "CableCarrierFitting", "CableSegment", "SwitchingDevice", "Outlet", "Valve", "Damper", "Fan", "SpaceHeater",
                                "ElectricAppliance", "WasteTerminal", "Alarm", "Sensor", "Pump", "Tank", "Coil", "UnitaryEquipment")}
ARCH = {"WALL", "WALLSTANDARDCASE", "DOOR", "WINDOW", "COVERING", "CURTAINWALL", "FURNITURE", "FURNISHINGELEMENT", "RAILING", "STAIR", "STAIRFLIGHT", "ROOF", "PLATE"}
FRAME = {"BEAM", "COLUMN", "FOOTING", "PILE"}
SERVICE = ("mech", "plumb", "sprinkle", "elec", "fire")


class NotUsable(ValueError):
    """A file or a choice that cannot work. The text is for the person."""


def by_class(cls):
    return next((t for word, t in CLASS_TRADE if word in cls), None)


def trade_of(cls, words="", loose="arc"):
    """The trade of one part, for a file that holds several trades. `loose` takes the parts that say nothing about themselves."""
    t = by_class(cls)
    if cls == "IfcBuildingElementProxy":
        return next((x for pattern, x in SYSTEM_TRADE if loose != "arc" and re.search(pattern, words.lower())), loose)
    if t in (None, "plumb") and (cls in GENERIC or cls.startswith(("IfcPipe", "IfcValve", "IfcPump", "IfcTank"))):
        w = words.lower()
        t = next((x for pattern, x in SYSTEM_TRADE if re.search(pattern, w)), t or "mech")
    return t or "arc"


def looks_like_ifc(head):
    return head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"ISO-10303-21")


def complete(path):
    """The last line of an IFC file is fixed. A download or a copy that broke off does not have it."""
    with open(path, "rb") as f:
        f.seek(max(0, Path(path).stat().st_size - 4096))
        return b"END-ISO-10303-21" in f.read()


def scan(path, name=None):
    """Schema, number of parts and the likely trade, without building any shape."""
    path = Path(path)
    if path.stat().st_size < 100:
        raise NotUsable("This is not an IFC file")
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        if not looks_like_ifc(m[:64]):
            raise NotUsable("This is not an IFC file")
        s = re.search(rb"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", m[:20000])
        types = Counter(x.group(1).upper().decode() for x in re.finditer(rb"=\s*IFC([A-Z]+)TYPE\s*\(", m))
        n = Counter(x.group(1).upper().decode() for x in PRODUCT.finditer(m))
    if not complete(path):
        raise NotUsable("The end of this file is missing. Copy or export it again")
    parts = sum(v for k, v in n.items())
    if not parts:
        raise NotUsable("This IFC file has no building parts")
    guess, why = guess_trade(name or path.name, n, types)
    return dict(schema=s.group(1).decode() if s else "", parts=parts, guess=guess, why=why)


def service_counts(n, types):
    """Parts for each service trade. A generic part counts for the trades of the types in the file."""
    out = Counter(fire=n["DISTRIBUTIONCONTROLELEMENT"])
    for k, v in n.items():
        if k in CAMEL and by_class(CAMEL[k]):
            out[by_class(CAMEL[k])] += v
    generic = sum(v for k, v in n.items() if k.startswith("FLOW") or k == "ENERGYCONVERSIONDEVICE")
    ts = Counter()
    for k, v in types.items():
        if k in CAMEL and by_class(CAMEL[k]):
            ts[by_class(CAMEL[k])] += v
    for t, v in ts.items():
        out[t] += generic * v / sum(ts.values())
    if generic and not ts:
        out["mech"] += generic
    return out


def guess_trade(name, n, types):
    words = re.sub(r"[_\-.]+", " ", Path(name).stem.lower())
    named = next((t for pattern, t in FILE_NAME if re.search(pattern, words)), None)
    sv, frame, arch = service_counts(n, types), sum(n[k] for k in FRAME), sum(n[k] for k in ARCH)
    services = sum(sv.values())
    if named:
        return named, "from the file name"
    if services > 20 and frame + arch > 20 and min(services, frame + arch) > 0.1 * max(services, frame + arch):
        return "split", "it holds services and building parts"
    if services > frame + arch:
        big = sv.most_common()
        if len(big) > 1 and big[1][1] > 0.15 * services and {big[0][0], big[1][0]} != {"plumb", "sprinkle"}:
            return "split", "it holds several services"
        return ("sprinkle" if sv["sprinkle"] > 0.05 * services else big[0][0]), "from the parts inside"
    return ("str" if frame > arch else "arc"), "from the parts inside"
