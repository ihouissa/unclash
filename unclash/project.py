"""One project folder: which IFC file belongs to which trade, converted models, results.

data/work/<project>/
  project.json      name, trades, current file per trade, check settings
  files/            the IFC files that a person loaded
  models/<sha>/     converted trade, one folder per file version
  pairs/<key>.json  raw clashes for two exact file versions and one tolerance/clearance
  rounds/           finished rounds (problems), used to compare versions
  decisions.jsonl   append-only log
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from itertools import combinations
from pathlib import Path

import numpy as np

from . import clash, config
from .convert import VERSION, Model, convert, file_hash, split_counts
from .intake import NotUsable

ENGINE = 7  # raise when the clash maths changes; old pair results are then ignored


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def source(path):
    path = Path(path).resolve()
    return dict(path=str(path), file=Path(path).name, sha=file_hash(path))


def entry(trade, sources, split=False, version=1):
    """One trade in project.json. One whole file keeps its own hash; several files or a split file get a joined one."""
    sha = sources[0]["sha"]
    if len(sources) > 1 or split:
        sha = hashlib.sha256("|".join([trade if split else "", *(s["sha"] for s in sources)]).encode()).hexdigest()
    name = sources[0]["file"] + (f" and {len(sources) - 1} more" if len(sources) > 1 else "")
    return dict(name=config.TRADES[trade]["name"], code=config.TRADES[trade]["code"], file=name, sha=sha, version=version, split=split, sources=sources)


class Stopped(Exception):
    pass


class Project:
    def __init__(self, folder):
        self.dir = Path(folder).resolve()
        self.cfg = json.loads((self.dir / "project.json").read_text(encoding="utf-8"))
        for t in self.trades.values():
            t.setdefault("split", False)
            t.setdefault("sources", [dict(path=t.get("path", ""), file=t["file"], sha=t["sha"])])
        self._models, self._origin, self._ready = {}, None, set()

    @classmethod
    def create(cls, folder, info, files):
        """`files` is {trade: path or [paths]}. The key "split" holds files with several trades."""
        folder = Path(folder)
        trades = {}
        given = {t: [source(p) for p in ([ps] if isinstance(ps, (str, Path)) else ps)] for t, ps in files.items()}
        seen = {}
        for s in (s for ss in given.values() for s in ss):
            if s["sha"] in seen:
                raise NotUsable(f"{seen[s['sha']]} and {s['file']} are the same file. Choose each file once.")
            seen[s["sha"]] = s["file"]
        whole = {t: ss for t, ss in given.items() if t != "split" and ss}
        found = {}
        for s in given.get("split", []):
            for t in split_counts(s["path"]):
                if t not in whole:  # a trade with its own file wins
                    found.setdefault(t, []).append(s)
        for t in config.TRADES:  # always in this order
            if t in whole:
                trades[t] = entry(t, whole[t])
            elif t in found:
                trades[t] = entry(t, found[t], split=True)
        if len(trades) < 2:
            raise NotUsable("Unclash compares trades with each other, so it needs files for two trades or more.")
        write_json(folder / "project.json", dict(info=info, checks=dict(tolerance=0.01, clearance=0.0), trades=trades))
        return cls(folder)

    def save(self):
        write_json(self.dir / "project.json", self.cfg)

    @property
    def trades(self):
        return self.cfg["trades"]

    def model_dir(self, trade):
        return self.dir / "models" / self.trades[trade]["sha"][:16]

    def convert(self, trade, log=print, say=None):
        t = self.trades[trade]
        return convert([s["path"] for s in t["sources"]], trade, self.model_dir(trade), digest=t["sha"], split=t["split"], log=log, say=say)

    def converted(self, trade):
        f = self.model_dir(trade) / f"{trade}.json"
        if f not in self._ready and f.exists() and json.loads(f.read_text(encoding='utf-8'))["version"] == VERSION:
            self._ready.add(f)
        return f in self._ready

    def model(self, trade):
        key = (trade, self.trades[trade]["sha"], self.dz(trade))
        if key not in self._models:
            self._models = {k: v for k, v in self._models.items() if k[0] != trade}
            self._models[key] = Model(self.model_dir(trade), trade, self.dz(trade))
        return self._models[key]

    def dz(self, trade):
        return float(self.trades[trade].get("dz", 0.0))

    def new_source(self, path):
        """A file that is not in this project yet. Two trades with the same file would share one model folder."""
        s = source(path)
        for d in self.trades.values():
            if any(s["sha"] == x["sha"] for x in d["sources"]):
                raise NotUsable(f"{s['file']} is already in this project, under {d['name']}. Choose another file.")
        return s

    def replace(self, trade, path, index=0):
        """A new version of one file. The old converted model and results stay on disk."""
        old, new = self.trades[trade]["sources"][index]["sha"], self.new_source(path)
        for t, d in list(self.trades.items()):
            if t == trade or d["split"] and any(s["sha"] == old for s in d["sources"]):  # a split file serves several trades
                sources = [new if s["sha"] == old else s for s in d["sources"]]
                self.trades[t] = d | entry(t, sources, d["split"], d["version"] + 1)
        self.save()

    def add(self, trade, path):
        """One more file: for a trade that is new here, or beside the files of a trade that has some."""
        s = self.new_source(path)
        todo = [t for t in split_counts(path) if t not in self.trades] if trade == "split" else [trade]
        if not todo:
            raise NotUsable("Every trade in this file already has its own file in this project.")
        for t in todo:
            d = self.trades.get(t)
            if d and d["split"]:
                raise NotUsable(f"{d['name']} comes from a file with several trades, so it cannot take a second file.")
            self.trades[t] = d | entry(t, [*d["sources"], s], False, d["version"] + 1) if d else entry(t, [s], trade == "split")
        self.cfg["trades"] = {t: self.trades[t] for t in config.TRADES if t in self.trades}
        self.save()

    # raw clashes -------------------------------------------------------------
    def combos(self):
        order = [t for t in config.TRADES if t in self.trades]
        return list(combinations(order, 2))

    def pair_path(self, a, b):
        c = self.cfg["checks"]
        key = f"{ENGINE}|{self.trades[a]['sha']}|{self.trades[b]['sha']}|{c['tolerance']}|{c['clearance']}|{self.dz(a)}|{self.dz(b)}"
        return self.dir / "pairs" / f"{a}-{b}-{hashlib.sha1(key.encode()).hexdigest()[:12]}.json"

    def origin(self):
        """A round point near the model, shared by all trades, so numbers stay small.
        A file with map coordinates can be 500 km from zero, where small sizes get lost in rounding."""
        if self._origin is None:
            at = np.concatenate([[[p["m"][3], p["m"][7], p["m"][11]] for p in self.model(t).parts] for t in self.trades])
            mid = np.median(at, 0)
            xy = [0.0 if abs(v) < 2000 else float(round(v / 100) * 100) for v in mid[:2]]
            z = float(int(min(self.model(t).meta["site_z"] for t in self.trades)))
            self._origin = [*xy, z if abs(mid[2] - z) < 2000 else float(round(mid[2] / 100) * 100)]
        return list(self._origin)

    def run_pairs(self, combos, log=print):
        solids = {}
        c = self.cfg["checks"]
        for a, b in combos:
            path = self.pair_path(a, b)
            if path.exists():
                continue
            for t in (a, b):
                if t not in solids:
                    solids[t] = clash.Solids(self.model(t), self.origin())
            res, stats = clash.run(solids[a], solids[b], c["tolerance"], c["clearance"])
            write_json(path, dict(a=a, b=b, clashes=res, stats=stats))
            log(f"{a} x {b}: {len(res)} clashes, {stats['tested']} pairs tested, "
                f"{len(stats['unmeasured'])} not measured, {stats['seconds']} s")

    def run(self, workers=2, say=None, running=None):
        """Every missing pair, a few processes at a time: this computer is shared.
        `running` collects the processes, so that a person can stop them."""
        todo = [c for c in self.combos() if not self.pair_path(*c).exists()]
        jobs = [todo[i::workers] for i in range(workers)]
        self._watch([["-".join(c) for c in j] for j in jobs if j], running, lambda: say and say(
            f"Checking trades against each other: {sum(self.pair_path(*c).exists() for c in todo)} of {len(todo)} pairs done"))

    def convert_all(self, say=None, running=None):
        """Read the files in separate processes, so that the page stays quick and a person can stop it."""
        todo = [t for t in self.trades if not self.converted(t)]
        self._watch([["--convert", t] for t in todo], running, lambda: say and say(
            f"Reading the files: {sum(self.converted(t) for t in todo)} of {len(todo)} trades done"), at_once=2)

    def _watch(self, calls, running, tick, at_once=99):
        running, left, now = [] if running is None else running, list(calls), []
        try:
            while left or now:
                while left and len(now) < at_once:
                    now.append(start(["-m", "unclash.project", str(self.dir), *left.pop(0)]))
                    running.append(now[-1])
                tick()
                for p in [p for p in now if p.poll() is not None]:
                    now.remove(p)
                    if getattr(p, "asked_to_stop", False):
                        raise Stopped
                    if p.returncode:
                        out = p.stderr.read()
                        told = [x[7:] for x in out.splitlines() if x.startswith("PERSON ")]
                        if told:
                            raise NotUsable(told[-1])
                        raise RuntimeError(f"A run stopped with an error\n{out[-3000:]}")
                time.sleep(0.05)
        finally:
            for p in now:
                p.kill()

    def pair(self, a, b):
        p = self.pair_path(a, b)
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None

    def raw(self):
        for a, b in self.combos():
            r = self.pair(a, b)
            if r:
                yield from r["clashes"]


def start(args):
    """A Python process with low priority. It works the same on Windows, macOS and Linux."""
    kw = dict(creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else {}
    log = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")  # a pipe could fill up and block
    p = subprocess.Popen([*([] if os.name == "nt" else ["nice"]), sys.executable, *args], stdout=subprocess.DEVNULL, stderr=log,
                         cwd=config.ROOT, env=os.environ | dict(PYTHONIOENCODING="utf-8"), **kw)
    p.stderr = Log(log)
    return p


class Log:
    def __init__(self, f):
        self.f = f

    def read(self):
        self.f.seek(0)
        return self.f.read()

    def close(self):
        self.f.close()


if __name__ == "__main__":
    prj = Project(sys.argv[1])
    try:
        if sys.argv[2] == "--convert":
            prj.convert(sys.argv[3])
        else:
            prj.run_pairs([tuple(x.split("-")) for x in sys.argv[2:]])
    except NotUsable as e:
        print("PERSON " + str(e), file=sys.stderr)
        sys.exit(3)
